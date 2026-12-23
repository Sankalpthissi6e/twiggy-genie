"""The safety check. Every feature that shows or sells a dish must call check_dish."""

import re

from backend.services.profiles import ALLERGENS, clean_allergens

ALLOWED_VEG_TYPES = {
    "jain": {"veg"},
    "veg": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}


def with_limits(user: dict, avoid_allergens: list[str], veg_only: bool) -> dict:
    """Adds limits said in the chat to the profile. They can only make it stricter."""
    diet = "veg" if veg_only and user["diet"] in ("eggetarian", "nonveg") else user["diet"]
    allergens = sorted({*user["allergens"], *clean_allergens(avoid_allergens)})
    return {**user, "diet": diet, "allergens": allergens}


def _name_mentions(name: str, allergen: str) -> bool:
    """Backup for missing tags: 'Fish Fry' mentions fish even though no tag says so."""
    words = [w.replace("_", " ") for w in [allergen, *ALLERGENS.get(allergen, [])]]
    return re.search(rf"\b({'|'.join(map(re.escape, words))})\b", name.lower()) is not None


def check_dish(user: dict, dish: dict) -> tuple[str, str] | None:
    """None means safe. Otherwise returns (error code, reason)."""
    for allergen in user["allergens"]:
        if allergen in dish["allergens"] or _name_mentions(dish["name"], allergen):
            return ("ALLERGEN_BLOCKED",
                    f"{dish['name']} may contain {allergen.replace('_', ' ')}, "
                    "which you need to avoid.")
    if (dish["veg_type"] not in ALLOWED_VEG_TYPES[user["diet"]]
            or (user["diet"] == "jain" and not dish["jain_friendly"])):
        return "DIET_BLOCKED", f"{dish['name']} does not fit a {user['diet']} diet."
    return None
