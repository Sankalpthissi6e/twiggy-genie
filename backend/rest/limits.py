"""Slows down anyone who calls too often. Counts live in memory (one server process)."""

import time
from collections import defaultdict, deque

from fastapi import Request

from backend.services.errors import AppError

calls: dict[tuple, deque] = defaultdict(deque)


def per_minute(name: str, limit: int, by_token: bool = False):
    """Counts per internet address, or per logged-in user when by_token is true."""
    def check(request: Request) -> None:
        now = time.monotonic()
        caller = request.client.host if request.client else "unknown"
        if by_token:
            caller = request.headers.get("authorization", caller)
        recent = calls[(name, caller)]
        while recent and recent[0] < now - 60:
            recent.popleft()
        if len(recent) >= limit:
            raise AppError("TOO_MANY_REQUESTS", "Too many tries.", "Wait a minute.", 429)
        recent.append(now)

    return check
