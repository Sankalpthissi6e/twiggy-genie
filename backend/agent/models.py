"""Talks to the AI models. If one fails or is busy, the next one takes over."""

import asyncio
import logging
import os
import time
from functools import lru_cache

from langchain_core.messages import AIMessage, AIMessageChunk

log = logging.getLogger("genie")

# Groq is first because it answered in under 1 second in our evals, while Gemini often hung.
DEFAULT_MODELS = "groq:openai/gpt-oss-120b,google:gemini-3.1-flash-lite,google:gemini-2.5-flash"
FIRST_WORD_SECONDS = 6  # a model that stays silent this long is skipped
CALL_SECONDS = 25
REST_SECONDS = 30  # how long a busy or silent model is left alone

# US dollars per million tokens (input, output), from the public price pages, December 2026.
PRICES = {
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-3.5-flash": (1.50, 9.00),
    "openai/gpt-oss-120b": (0.33, 0.71),
    "openai/gpt-oss-20b": (0.17, 0.36),
}


class AllModelsFailed(Exception):
    pass


def _build(spec: str):
    provider, _, model = spec.strip().partition(":")
    if provider == "google" and os.getenv("GEMINI_API_KEY"):
        from langchain_google_genai import ChatGoogleGenerativeAI
        return model, ChatGoogleGenerativeAI(model=model, temperature=0, max_retries=1,
                                             api_key=os.environ["GEMINI_API_KEY"])
    if provider == "groq" and os.getenv("GROQ_API_KEY"):
        from langchain_groq import ChatGroq
        effort = {"reasoning_effort": "low"} if "gpt-oss" in model else {}
        return model, ChatGroq(model=model, temperature=0, max_retries=0, **effort)
    return None


def _is_busy(error: Exception) -> bool:
    text = str(error).lower()
    return "429" in text or "rate limit" in text or "resource_exhausted" in text or "quota" in text


async def _with_first_word_limit(stream):
    async with asyncio.timeout(FIRST_WORD_SECONDS):
        first = await anext(stream, None)
    if first is not None:
        yield first
        async for part in stream:
            yield part


class Brain:
    def __init__(self, models: list[tuple]):
        self.models = models
        self.resting_until: dict[str, float] = {}

    async def think(self, messages: list, tools: list[dict], on_text,
                    attempts: list[dict] | None = None) -> tuple[AIMessage, dict]:
        """Returns the model's message and what it cost. Sends text to on_text as it arrives.
        Every try is added to attempts, so we can see where the time went."""
        now = time.monotonic()
        awake = [m for m in self.models if self.resting_until.get(m[0], 0) <= now]
        for name, model in awake or self.models:
            for attempt in (1, 2):
                began, problem = time.monotonic(), "ok"
                try:
                    async with asyncio.timeout(CALL_SECONDS):
                        return await self._call(name, model, messages, tools, on_text)
                except Exception as error:
                    problem = "busy" if _is_busy(error) else type(error).__name__
                    # The message can hold private text, so only its kind is logged.
                    log.warning("model %s failed (try %s): %s", name, attempt, type(error).__name__)
                    if _is_busy(error) or isinstance(error, TimeoutError):
                        self.resting_until[name] = time.monotonic() + REST_SECONDS
                        break
                finally:
                    if attempts is not None:
                        attempts.append({"model": name, "result": problem,
                                         "seconds": round(time.monotonic() - began, 1)})
        raise AllModelsFailed

    async def _call(self, name, model, messages, tools, on_text) -> tuple[AIMessage, dict]:
        whole: AIMessageChunk | None = None
        stream = (model.bind_tools(tools) if tools else model).astream(messages)
        async for part in _with_first_word_limit(stream):
            whole = part if whole is None else whole + part
            if part.text:
                on_text(str(part.text))
        if whole is None or not (whole.text or whole.tool_calls):
            raise ValueError("empty answer")
        used = whole.usage_metadata or {}
        tokens_in, tokens_out = used.get("input_tokens", 0), used.get("output_tokens", 0)
        price_in, price_out = PRICES.get(name, (0, 0))
        message = AIMessage(content=whole.content, tool_calls=whole.tool_calls,
                            additional_kwargs=whole.additional_kwargs)
        return message, {"model": name, "tokens": tokens_in + tokens_out,
                         "cost_usd": (tokens_in * price_in + tokens_out * price_out) / 1e6}


@lru_cache
def default_brain() -> Brain:
    specs = (os.getenv("GENIE_MODELS") or DEFAULT_MODELS).split(",")
    return Brain([built for spec in specs if (built := _build(spec))])
