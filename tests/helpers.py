"""Small tools for the ordering tests."""

import json

from backend.db.seed import load

RESTAURANTS = {r["id"]: r for r in load("restaurants.json")}
DISHES = {d["id"]: d for d in load("dishes.json")}


def pick(city="Bengaluru", open_now=True, **wanted) -> dict:
    """The first real dish that fits. Example: pick(veg_type="veg", without="peanut")."""
    without, below, named = wanted.pop("without", None), wanted.pop("below", 10**6), \
        wanted.pop("named", "")
    has = wanted.pop("has", None)
    for dish in DISHES.values():
        place = RESTAURANTS[dish["restaurant_id"]]
        if (place["city"] == city and place["is_open"] == open_now and dish["price"] <= below
                and without not in dish["allergens"] and (not has or has in dish["allergens"])
                and named in dish["name"] and all(dish[k] == v for k, v in wanted.items())):
            return dish
    raise AssertionError("no such dish in the dataset")


def ok(result: dict) -> dict:
    assert not result.get("isError"), result["content"]
    return result["structuredContent"]


def refused(result: dict) -> str:
    """The error code of a refused call. Fails if the call was allowed."""
    assert result.get("isError"), result
    text = result["content"][0]["text"]
    return json.loads(text[text.index("{"):])["code"]
