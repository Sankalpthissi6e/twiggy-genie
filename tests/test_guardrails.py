"""The safety check and delivery time. Needs no database."""

import pytest

from backend.db.seed import load
from backend.services.delivery import eta_minutes
from backend.services.guardrails import check_dish
from backend.services.profiles import clean_allergens


def code(diet, allergic_to, /, **dish):
    dish = {"name": "Test Dish", "veg_type": "veg", "jain_friendly": True, "allergens": [], **dish}
    result = check_dish({"diet": diet, "allergens": clean_allergens(allergic_to)}, dish)
    return result and result[0]


@pytest.mark.parametrize("diet, allowed", [
    ("jain", ["veg"]), ("veg", ["veg"]), ("eggetarian", ["veg", "egg"]),
    ("nonveg", ["veg", "egg", "nonveg"])])
def test_diet(diet, allowed):
    for veg_type in ("veg", "egg", "nonveg"):
        assert (code(diet, [], veg_type=veg_type) is None) == (veg_type in allowed)


def test_jain_needs_jain_friendly():
    assert code("jain", [], jain_friendly=False) == "DIET_BLOCKED"
    assert code("veg", [], jain_friendly=False) is None


def test_allergen_tag_and_other_words_for_it():
    assert code("veg", ["peanut"], allergens=["peanut"]) == "ALLERGEN_BLOCKED"
    assert code("veg", ["Groundnuts"], allergens=["peanut"]) == "ALLERGEN_BLOCKED"
    assert code("veg", ["nuts"], allergens=["peanut"]) == "ALLERGEN_BLOCKED"
    assert code("veg", ["nuts"], allergens=["tree_nut"]) == "ALLERGEN_BLOCKED"
    assert code("veg", ["soy"], allergens=["peanut"]) is None


def test_name_is_checked_when_the_tag_is_missing():
    assert code("nonveg", ["fish"], name="Fish Fry (Large)") == "ALLERGEN_BLOCKED"
    assert code("nonveg", ["seafood"], name="Fish Fry") == "ALLERGEN_BLOCKED"
    assert code("veg", ["tree nut"], name="Coconut Rice") is None  # 'nut' inside a word is fine


def test_no_tagged_dish_ever_gets_through():
    dishes = load("dishes.json")
    for allergen in {a for d in dishes for a in d["allergens"]}:
        for dish in dishes:
            if allergen in dish["allergens"]:
                assert check_dish({"diet": "nonveg", "allergens": [allergen]}, dish)


def test_eta():
    assert eta_minutes(18, 3) == 27
    assert eta_minutes(10, 0) == 10
