"""POST /agent/chat: send a message, get Genie's answer as a live stream of events."""

import asyncio
import hashlib
import json
import logging
import time
from collections import defaultdict
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from backend.agent.graph import Turn, answer
from backend.agent.models import AllModelsFailed, default_brain
from backend.agent.twiggy import connect, token_works

log = logging.getLogger("genie")
router = APIRouter()
one_at_a_time: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

TURN_SECONDS = 60
BUSY = "My AI models are busy right now. Your cart is safe. Please try again in a minute."
BROKEN = "Something went wrong on my side. Your cart is safe. Please try again."


class ChatMessage(BaseModel):
    thread_id: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=1000)


async def run_turn(token: str, body: ChatMessage, emit) -> None:
    began = time.monotonic()
    # The token is part of the chat's key, so nobody can open another user's chat.
    thread = hashlib.sha256(f"{token}:{body.thread_id}".encode()).hexdigest()
    turn = None
    try:
        async with asyncio.timeout(TURN_SECONDS), one_at_a_time[thread], connect(token) as twiggy:
            turn = Turn(twiggy, default_brain(), await twiggy.tools_for_ai(), emit)
            await answer(body.message, thread, turn)
    except (Exception, BaseExceptionGroup) as error:
        busy = isinstance(error, AllModelsFailed) or (
            isinstance(error, BaseExceptionGroup) and error.subgroup(AllModelsFailed))
        log.warning("turn failed: %s", "all models busy" if busy else repr(error)[:300])
        emit("error", {"code": "AI_BUSY", "message": BUSY} if busy
             else {"code": "FAILED", "message": BROKEN})
    used = {**turn.usage, "tool_calls": turn.tool_calls,
            "tool_seconds": round(turn.tool_seconds, 1)} if turn else {}
    emit("done", {**used, "seconds": round(time.monotonic() - began, 2)})


@router.post("/agent/chat")
async def chat(body: ChatMessage, bearer: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]):
    if bearer is None or not await token_works(bearer.credentials):
        return JSONResponse({"code": "NOT_LOGGED_IN", "message": "Missing or invalid token.",
                             "suggestion": "Log in again."}, 401)

    async def events():
        queue: asyncio.Queue = asyncio.Queue()

        def emit(name: str, data: dict) -> None:
            queue.put_nowait((name, data))

        task = asyncio.create_task(run_turn(bearer.credentials, body, emit))
        try:
            name = ""
            while name != "done":
                name, data = await queue.get()
                yield f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
        finally:
            task.cancel()  # stops the work if the user closes the page

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
