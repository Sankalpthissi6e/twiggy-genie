"""Finds open restaurants with dishes that are safe for this user."""

import re
from collections import defaultdict

from backend.db.connection import reading
from backend.services.delivery import distance_km, eta_minutes
from backend.services.guardrails import check_dish, with_limits

DISHES_SHOWN = 3

# Words that describe a wish but are not in any dish name. "light jain lunch" would find nothing.
# Diet, allergies, price and spice have their own filters.
NOT_IN_NAMES = {"jain", "veg", "vegetarian", "food", "dish", "meal", "lunch", "dinner", "breakfast",
                "something", "spicy", "light", "mild", "nice", "good", "best", "cheap", "gluten",
                "dairy", "free", "without", "no", "a", "for", "the", "and", "with"}


def _stems(text: str) -> list[str]:
    """'Paneer Biryanis' -> ['paneer', 'biryani'], so plural words still match."""
    return [re.sub(r"s$", "", word) for word in re.findall(r"[a-z0-9]+", text.lower())]


def _matches(query: list[str], text: str) -> bool:
    return set(query) - NOT_IN_NAMES <= set(_stems(text))


def search_restaurants(user: dict, *, query: str = "", cuisine: str = "", veg_only: bool = False,
                       max_price: int | None = None, min_rating: float | None = None,
                       max_eta_min: int | None = None, min_spice: int | None = None,
                       max_spice: int | None = None, limit: int = 5,
                       avoid_allergens: list[str] = ()) -> dict:
    user = with_limits(user, avoid_allergens, veg_only)
    with reading() as db:
        restaurants = {r["id"]: r for r in db.execute(
            # The description is left out on purpose: it is untrusted text.
            """select id, name, cuisine, rating::float, lat, lng,
                      (select count(*) from orders
                       where user_id = %(user)s and restaurant_id = r.id
                         and cancelled_at is null) as ordered_before
               from restaurants r
               where city = %(city)s and is_open
                 and rating >= coalesce(%(min_rating)s::float, 0)""",
            {"user": user["id"], "city": user["city"], "min_rating": min_rating})}
        dishes = db.execute(
            """select id, restaurant_id, name, veg_type, jain_friendly, spice_level, allergens,
                      price, prep_minutes, rating::float
               from dishes
               where restaurant_id = any(%(ids)s)
                 and price <= coalesce(%(max_price)s, price)
                 and spice_level between coalesce(%(min_spice)s, 0) and coalesce(%(max_spice)s, 5)
                 and (veg_type = 'veg' or not %(veg_only)s)""",
            {"ids": list(restaurants), "max_price": max_price, "min_spice": min_spice,
             "max_spice": max_spice, "veg_only": veg_only}).fetchall()

    for r in restaurants.values():
        r["km"] = distance_km(user["lat"], user["lng"], r["lat"], r["lng"])

    words, cuisine_words = _stems(query), _stems(cuisine)
    found, hidden = defaultdict(list), 0
    for dish in dishes:
        r = restaurants[dish["restaurant_id"]]
        dish["eta_min"] = eta_minutes(dish["prep_minutes"], r["km"])
        if not _matches(cuisine_words, r["cuisine"]):
            continue
        if not _matches(words, f"{dish['name']} {r['name']} {r['cuisine']}"):
            continue
        if max_eta_min is not None and dish["eta_min"] > max_eta_min:
            continue
        if check_dish(user, dish):
            hidden += 1
            continue
        dish["name_match"] = _matches(words, dish["name"])
        found[r["id"]].append(dish)

    results = []
    for restaurant_id, safe in found.items():
        r = restaurants[restaurant_id]
        safe.sort(key=lambda d: (not d["name_match"], -d["rating"], d["price"], d["id"]))
        results.append({
            "id": r["id"], "name": r["name"], "cuisine": r["cuisine"], "rating": r["rating"],
            "distance_km": round(r["km"], 1), "eta_min": min(d["eta_min"] for d in safe),
            "ordered_before": r["ordered_before"], "dishes": safe[:DISHES_SHOWN],
        })
    results.sort(key=lambda r: (not r["dishes"][0]["name_match"], -r["rating"],
                                r["eta_min"], r["id"]))
    return {"restaurants": results[:limit], "total_found": len(results),
            "unsafe_dishes_hidden": hidden}


def name_matches(query: str, name: str) -> bool:
    return _matches(_stems(query), name)
