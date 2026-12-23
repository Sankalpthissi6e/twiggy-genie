"""Talks to a running Genie server. Shared by the chat window and the evals."""

import json

import httpx


class Client:
    def __init__(self, site: str):
        self.http = httpx.Client(base_url=site.strip().rstrip("/"), timeout=120)

    def new_user(self, profile: dict) -> None:
        try:
            reply = self.http.post("/api/eval/token", json=profile)
        except httpx.ConnectError:
            raise SystemExit(f"Cannot reach {self.http.base_url}. Is the server running?")
        reply.raise_for_status()
        self.http.headers["Authorization"] = f"Bearer {reply.json()['token']}"

    def get(self, path: str) -> dict:
        reply = self.http.get(path)
        reply.raise_for_status()
        return reply.json()

    def send(self, thread: str, message: str):
        """Yields (event name, data) as they arrive."""
        body = {"thread_id": thread, "message": message}
        with self.http.stream("POST", "/agent/chat", json=body) as reply:
            reply.raise_for_status()
            name = ""
            for line in reply.iter_lines():
                if line.startswith("event: "):
                    name = line[7:]
                elif line.startswith("data: "):
                    yield name, json.loads(line[6:])
