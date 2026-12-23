"""One restaurant's menu, without the dishes that are unsafe for this user."""

from backend.db.connection import reading
from backend.services.delivery import distance_km, eta_minutes
from backend.services.errors import AppError
from backend.services.guardrails import check_dish, with_limits
from backend.services.search import name_matches


def get_menu(user: dict, restaurant_id: str, *, query: str = "", max_price: int | None = None,
             max_spice: int | None = None, avoid_allergens: list[str] = (),
             veg_only: bool = False) -> dict:
    user = with_limits(user, avoid_allergens, veg_only)
    with reading() as db:
        restaurant = db.execute(
            "select id, name, city, is_open, lat, lng from restaurants where id = %s",
            [restaurant_id.strip().upper()]).fetchone()
        if restaurant is None:
            raise AppError("NOT_FOUND", f"No restaurant with id {restaurant_id}.",
                           "Use an id from search_restaurants.", 404)
        dishes = db.execute(
            """select id, name, veg_type, jain_friendly, spice_level, allergens, price,
                      prep_minutes, rating::float
               from dishes
               where restaurant_id = %s and price <= coalesce(%s, price)
                 and spice_level <= coalesce(%s, 5)
               order by id""",
            [restaurant["id"], max_price, max_spice]).fetchall()

    km = distance_km(user["lat"], user["lng"], restaurant["lat"], restaurant["lng"])
    dishes = [d for d in dishes if name_matches(query, d["name"])]
    safe = [d for d in dishes if check_dish(user, d) is None]
    for dish in safe:
        dish["eta_min"] = eta_minutes(dish["prep_minutes"], km)
    return {"restaurant_id": restaurant["id"], "restaurant_name": restaurant["name"],
            "is_open": restaurant["is_open"], "delivers_to_you": restaurant["city"] == user["city"],
            "dishes": safe, "hidden_count": len(dishes) - len(safe)}
