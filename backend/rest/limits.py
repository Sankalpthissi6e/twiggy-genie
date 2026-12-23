"""Slows down anyone who calls too often. Counts live in memory (one server process)."""

import time
from collections import defaultdict, deque

from fastapi import Request

from backend.services.errors import AppError

calls: dict[tuple, deque] = defaultdict(deque)


def per_minute(name: str, limit: int):
    def check(request: Request) -> None:
        now = time.monotonic()
        recent = calls[(name, request.client.host if request.client else "unknown")]
        while recent and recent[0] < now - 60:
            recent.popleft()
        if len(recent) >= limit:
            raise AppError("TOO_MANY_REQUESTS", "Too many tries.", "Wait a minute.", 429)
        recent.append(now)

    return check
