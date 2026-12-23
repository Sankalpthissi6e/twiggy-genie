"""Signup, login, tokens and the eval endpoint."""

import uuid

import pytest

from backend.db.connection import transaction


@pytest.fixture
def account(api, made_users):
    details = {"email": f"Test-{uuid.uuid4()}@example.com", "password": "mango-lassi-9",
               "diet": "veg", "allergens": ["Groundnuts"], "city": "Bangalore", "budget": 400}
    reply = api.post("/api/auth/signup", json=details)
    assert reply.status_code == 201, reply.text
    made_users.append(reply.json()["user"]["id"])
    return details, reply.json()


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_health(api):
    assert api.get("/health").json() == {"status": "ok", "dishes": 3000}


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_eval_token_works_for_every_diet(api, eval_user, diet):
    me = api.get("/api/me", headers=eval_user(diet=diet, allergens=["peanut"])).json()
    assert (me["diet"], me["allergens"], me["budget"]) == (diet, ["peanut"], 500)


def test_every_eval_call_makes_a_new_user(api, eval_user):
    first, second = eval_user(), eval_user()
    assert api.get("/api/me", headers=first).json()["id"] != \
           api.get("/api/me", headers=second).json()["id"]


@pytest.mark.parametrize("wrong", [{"city": "Paris"}, {"diet": "carnivore"}, {"budget": -5}])
def test_eval_token_refuses_bad_input(api, wrong):
    body = {"diet": "veg", "allergens": [], "city": "Pune", "budget": 500, **wrong}
    reply = api.post("/api/eval/token", json=body)
    assert reply.status_code == 422
    assert reply.json()["code"] == "INVALID_INPUT"


def test_signup_cleans_the_profile_and_hides_the_password(account):
    user = account[1]["user"]
    assert (user["city"], user["allergens"]) == ("Bengaluru", ["peanut"])
    assert "password" not in str(account[1])


def test_password_and_token_are_stored_only_as_hashes(account):
    details, reply = account
    with transaction() as db:
        user = db.execute("select * from users where id = %s", [reply["user"]["id"]]).fetchone()
        saved = db.execute("select token_hash from api_tokens where user_id = %s",
                           [user["id"]]).fetchone()
    assert user["password_hash"].startswith("$argon2id$")
    assert saved["token_hash"] != reply["token"]


def test_login(api, account):
    details, _ = account
    good = api.post("/api/auth/login", json={"email": details["email"].upper(),
                                             "password": details["password"]})
    bad = api.post("/api/auth/login", json={"email": details["email"], "password": "wrong"})
    unknown = api.post("/api/auth/login", json={"email": "nobody@example.com", "password": "x"})
    assert good.status_code == 200
    assert bad.status_code == unknown.status_code == 401
    assert bad.json() == unknown.json()  # does not reveal which emails exist


def test_same_email_twice_is_refused(api, account):
    assert api.post("/api/auth/signup", json=account[0]).status_code == 409


def test_missing_wrong_expired_and_logged_out_tokens_fail(api, account):
    token = account[1]["token"]
    assert api.get("/api/me").status_code == 401
    assert api.get("/api/me", headers=bearer("made-up")).status_code == 401
    assert api.get("/api/me", headers=bearer(token)).status_code == 200
    assert api.post("/api/auth/logout", headers=bearer(token)).status_code == 204
    assert api.get("/api/me", headers=bearer(token)).status_code == 401


def test_expired_token_fails(api, eval_user, made_users):
    headers = eval_user()
    with transaction() as db:
        db.execute("update api_tokens set expires_at = now() where user_id = %s", [made_users[-1]])
    assert api.get("/api/me", headers=headers).status_code == 401


def test_change_only_what_was_sent(api, eval_user):
    headers = eval_user(allergens=["soy"])
    me = api.patch("/api/me", headers=headers, json={"city": "Bombay", "budget": None}).json()
    assert (me["city"], me["address"], me["budget"]) == ("Mumbai", "City centre, Mumbai", None)
    assert me["allergens"] == ["soy"]
    assert api.patch("/api/me", headers=headers, json={"diet": None}).status_code == 422


def test_login_is_slowed_down_after_10_tries(api):
    body = {"email": "nobody@example.com", "password": "x"}
    codes = [api.post("/api/auth/login", json=body).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]
