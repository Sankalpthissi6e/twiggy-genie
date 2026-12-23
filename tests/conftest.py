"""Shared test tools. Tests use the database in .env and delete the users they make."""

import pytest
from fastapi.testclient import TestClient

from backend.db.connection import transaction
from backend.main import app
from backend.rest import limits


@pytest.fixture
def api():
    limits.calls.clear()
    return TestClient(app)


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
