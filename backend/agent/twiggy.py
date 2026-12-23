"""Genie's connection to Twiggy. It uses /mcp with the user's own token, like any other client."""

import json
import os
from contextlib import asynccontextmanager

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

# The AI never gets place_order: only our code may call it, after the user's yes.
# view_cart is not needed either, because the cart is always in its instructions.
HIDDEN_FROM_AI = {"place_order", "view_cart"}


def mcp_url() -> str:
    return os.getenv("MCP_URL") or f"http://127.0.0.1:{os.getenv('PORT', '8000')}/mcp"


class Refused(Exception):
    """Twiggy said no. Holds the code, message and suggestion."""

    def __init__(self, body: dict):
        super().__init__(body["message"])
        self.body = body


class Twiggy:
    _tools: list[dict] | None = None  # the same for everybody, so it is asked for only once

    def __init__(self, session: ClientSession):
        self.session = session

    async def call(self, tool: str, **arguments) -> dict:
        result = await self.session.call_tool(tool, arguments)
        if not result.isError:
            return result.structuredContent
        text = result.content[0].text if result.content else ""
        try:
            raise Refused(json.loads(text[text.index("{"):]))
        except ValueError:  # not our own error format, for example a wrong argument
            raise Refused({"code": "INVALID_INPUT", "message": text[:300], "suggestion": ""})

    async def tools_for_ai(self) -> list[dict]:
        if Twiggy._tools is None:
            tools = (await self.session.list_tools()).tools
            Twiggy._tools = [
                {"type": "function", "function": {"name": t.name, "description": t.description,
                                                  "parameters": _simple(t.inputSchema)}}
                for t in tools if t.name not in HIDDEN_FROM_AI]
        return Twiggy._tools


def _simple(schema: dict) -> dict:
    """Rewrites 'a number or nothing' as 'a number', because some models misread the first form."""
    properties = {}
    for name, value in schema.get("properties", {}).items():
        options = [o for o in value.get("anyOf", []) if o.get("type") != "null"]
        value = {**(options[0] if options else value),
                 **({"description": value["description"]} if "description" in value else {})}
        properties[name] = {k: v for k, v in value.items() if k not in ("title", "default")}
    return {"type": "object", "properties": properties, "required": schema.get("required", [])}


@asynccontextmanager
async def connect(token: str):
    async with (
        httpx.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=30) as client,
        streamable_http_client(mcp_url(), http_client=client) as (read, write, _),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        yield Twiggy(session)


async def token_works(token: str) -> bool:
    async with httpx.AsyncClient(timeout=30) as client:
        reply = await client.post(
            mcp_url(), json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
            headers={"Authorization": f"Bearer {token}",
                     "Accept": "application/json, text/event-stream"})
    return reply.status_code != 401
