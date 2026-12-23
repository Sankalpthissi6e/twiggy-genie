"""The safety check. Every feature that shows or sells a dish must call check_dish."""

import re

from backend.services.profiles import ALLERGENS

ALLOWED_VEG_TYPES = {
    "jain": {"veg"},
    "veg": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}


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
                    "which is on your allergy list.")
    if (dish["veg_type"] not in ALLOWED_VEG_TYPES[user["diet"]]
            or (user["diet"] == "jain" and not dish["jain_friendly"])):
        return "DIET_BLOCKED", f"{dish['name']} does not fit your {user['diet']} diet."
    return None
