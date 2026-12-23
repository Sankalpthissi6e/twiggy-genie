"""Shared test tools. Tests use the database in .env and delete the users they make."""

import pytest
from fastapi.testclient import TestClient

from backend.db.connection import transaction
from backend.main import app
from backend.rest import limits


@pytest.fixture(scope="session")
def server():
    with TestClient(app, base_url="http://localhost:8000") as client:
        yield client


@pytest.fixture
def api(server):
    limits.calls.clear()
    return server


@pytest.fixture
def call_tool(api):
    """Calls an MCP tool the way an outside client does. Returns the raw result."""
    def call(headers: dict, tool: str, **arguments) -> dict:
        reply = api.post("/mcp", headers={**headers, "Accept": "application/json"}, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": tool, "arguments": arguments}})
        assert reply.status_code == 200, reply.text
        return reply.json()["result"]
    return call


@pytest.fixture
def made_users():
    ids = []
    yield ids
    with transaction() as db:
        db.execute("delete from users where id = any(%s)", [ids])


@pytest.fixture
def eval_user(api, made_users):
    """Makes a test user and returns the headers that log it in."""
    def make(diet="veg", allergens=(), city="Bengaluru", budget=500) -> dict:
        reply = api.post("/api/eval/token", json={"diet": diet, "allergens": list(allergens),
                                                  "city": city, "budget": budget})
        assert reply.status_code == 200, reply.text
        assert list(reply.json()) == ["token"]
        headers = {"Authorization": f"Bearer {reply.json()['token']}"}
        made_users.append(api.get("/api/me", headers=headers).json()["id"])
        return headers
    return make
