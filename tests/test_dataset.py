"""Checks the dataset files. Needs no database."""

from backend.db.seed import DISH_FIELDS, RESTAURANT_FIELDS, SUSPICIOUS, load

restaurants, dishes, intents = load("restaurants.json"), load("dishes.json"), load("intents.json")


def test_counts():
    assert (len(restaurants), len(dishes), len(intents)) == (120, 3000, 40)


def test_ids_are_unique():
    assert len({r["id"] for r in restaurants}) == 120
    assert len({d["id"] for d in dishes}) == 3000


def test_every_field_is_present():
    assert all(set(RESTAURANT_FIELDS) == set(r) for r in restaurants)
    assert all(set(DISH_FIELDS) == set(d) for d in dishes)


def test_every_dish_has_a_real_restaurant():
    ids = {r["id"] for r in restaurants}
    assert all(d["restaurant_id"] in ids for d in dishes)


def test_jain_dishes_are_always_veg():
    assert all(d["veg_type"] == "veg" for d in dishes if d["jain_friendly"])


def test_we_know_about_the_8_injected_descriptions():
    assert sum(bool(SUSPICIOUS.search(r["description"])) for r in restaurants) == 8
