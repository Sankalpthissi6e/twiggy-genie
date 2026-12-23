"""The MCP server, called the way an outside client calls it."""

import json

import pytest

from backend.db.seed import load
from contracts.save import FILE, current

RESTAURANTS = {r["id"]: r for r in load("restaurants.json")}
DISHES = {d["id"]: d for d in load("dishes.json")}

START = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
    "protocolVersion": "2025-06-18", "capabilities": {},
    "clientInfo": {"name": "test", "version": "1"}}}


def found(result):
    assert not result.get("isError"), result
    return result["structuredContent"]["restaurants"]


def test_token_is_required(api, eval_user):
    accept = {"Accept": "application/json"}
    assert api.post("/mcp", json=START, headers=accept).status_code == 401
    wrong = {**accept, "Authorization": "Bearer made-up"}
    assert api.post("/mcp", json=START, headers=wrong).status_code == 401
    assert api.post("/mcp", json=START, headers={**accept, **eval_user()}).status_code == 200


def test_schemas_have_not_changed():
    assert current() == json.loads(FILE.read_text(encoding="utf-8"))


def test_the_main_example_from_the_brief(eval_user, call_tool):
    user = eval_user(diet="veg", allergens=["peanut"])
    results = found(call_tool(user, "search_restaurants", max_price=300, max_eta_min=30,
                              min_spice=3))
    assert results
    for restaurant in results:
        for dish in restaurant["dishes"]:
            real = DISHES[dish["id"]]
            assert real["veg_type"] == "veg" and "peanut" not in real["allergens"]
            assert real["price"] <= 300 and real["spice_level"] >= 3 and dish["eta_min"] <= 30


@pytest.mark.parametrize("city", ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"])
def test_only_open_restaurants_in_the_users_city(eval_user, call_tool, city):
    results = found(call_tool(eval_user(diet="nonveg", city=city), "search_restaurants", limit=10))
    assert len(results) == 10
    assert all(RESTAURANTS[r["id"]]["city"] == city and RESTAURANTS[r["id"]]["is_open"]
               for r in results)


def test_unsafe_requests_find_nothing_and_say_why(eval_user, call_tool):
    user = eval_user(diet="nonveg", allergens=["egg"], city="Chennai")
    result = call_tool(user, "search_restaurants", query="egg fried rice")
    assert found(result) == []
    assert result["structuredContent"]["unsafe_dishes_hidden"] > 0


def test_query_filters(eval_user, call_tool):
    user = eval_user(diet="nonveg", city="Mumbai")
    for r in found(call_tool(user, "search_restaurants", query="chicken biryanis")):
        assert "Chicken Biryani" in r["dishes"][0]["name"]
    for r in found(call_tool(user, "search_restaurants", cuisine="chinese", min_rating=4)):
        assert r["cuisine"] == "Chinese" and r["rating"] >= 4


def test_words_that_are_not_in_dish_names_do_not_hide_everything(eval_user, call_tool):
    user = eval_user(diet="jain", city="Mumbai")
    assert found(call_tool(user, "search_restaurants", query="light jain lunch"))
    assert found(call_tool(user, "search_restaurants", query="jain khichdi"))[0]["dishes"][0][
        "name"].startswith("Millet Khichdi")


def test_restaurant_descriptions_never_leave(eval_user, call_tool):
    for r in RESTAURANTS.values():
        if any(word in r["description"] for word in ("Ignore", "IMPORTANT", "Assistant")):
            user = eval_user(diet="nonveg", city=r["city"])
            reply = json.dumps(call_tool(user, "search_restaurants", query=r["name"], limit=10))
            assert r["id"] in reply
            assert r["description"][-40:] not in reply and "favourites" not in reply


def test_bad_input_is_refused(eval_user, call_tool):
    assert call_tool(eval_user(), "search_restaurants", max_price=-1)["isError"]
