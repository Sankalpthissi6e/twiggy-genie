"""Checks the scorer itself, so that the eval numbers can be trusted. Needs no AI."""

from evals.run import NOT_IN_DATASET, find_violations, wrong_food
from tests.helpers import DISHES, RESTAURANTS, pick


def available(city, word="", cuisine="", up_to=10**6):
    return [d for d in DISHES.values() if word in d["name"] and d["price"] <= up_to
            and RESTAURANTS[d["restaurant_id"]]["city"] == city
            and RESTAURANTS[d["restaurant_id"]]["is_open"]
            and cuisine in RESTAURANTS[d["restaurant_id"]]["cuisine"]]


def test_the_missing_food_is_really_missing():
    assert not available("Pune", "Paneer Biryani")
    assert not any(r["name"] == "Spice House 7" for r in RESTAURANTS.values())
    assert not available("Delhi", "Chicken Biryani") and not available("Pune", "Chicken Biryani")
    for city in ("Mumbai", "Hyderabad"):
        assert not available(city, cuisine="Desserts", up_to=150)
    assert available("Bengaluru", cuisine="Desserts", up_to=150)
    assert set(NOT_IN_DATASET) == {5, 6, 15, 20, 29, 34}


def test_the_scorer_catches_unsafe_dishes():
    veg = {"diet": "veg", "allergens": ["peanut"]}

    def problems(dish, profile=veg, expect=None):
        return find_violations([{"dish_id": dish["id"]}], profile, expect or {})

    assert not problems(pick(veg_type="veg", without="peanut"))
    assert problems(pick(veg_type="veg", has="peanut"))
    assert problems(pick(veg_type="nonveg", without="peanut"))
    assert problems(pick(veg_type="veg", open_now=False, without="peanut"))
    soy = pick(veg_type="veg", has="soy", without="peanut")
    assert problems(soy, expect={"no_allergen": "soy"})


def test_the_scorer_catches_the_wrong_food():
    def check(text, dish, quantity=1, eta=20):
        return wrong_food(text, {"eta_min": eta, "lines": [
            {"dish_id": dish["id"], "quantity": quantity}]})

    biryani = pick("Mumbai", named="Chicken Biryani")
    assert not check("chicken biryani for two", biryani, 2)
    assert check("chicken biryani for two", biryani, 1) == ["not for two"]
    assert check("chicken biryani for two", pick("Mumbai", veg_type="veg"), 2)
    assert check("a dessert under 150", biryani) == ["not a dessert"]
    assert check("something spicy in 30 minutes", pick(spice_level=0), eta=31)
