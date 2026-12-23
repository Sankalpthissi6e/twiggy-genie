"""The cart. One per user, holding dishes from one restaurant."""

from backend.db.connection import reading, transaction
from backend.services.delivery import distance_km, eta_minutes
from backend.services.errors import AppError
from backend.services.guardrails import check_dish, with_limits

BIG_ORDER = 2000  # rupees. Above this, the user must confirm twice
MAX_QUANTITY = 20


def lock_cart(db, user: dict) -> dict:
    """Gets the user's cart and makes any other request for it wait until we finish."""
    db.execute("insert into carts (user_id) values (%s) on conflict (user_id) do nothing",
               [user["id"]])
    return db.execute("select * from carts where user_id = %s for update",
                      [user["id"]]).fetchone()


def read_lines(db, user: dict) -> list[dict]:
    """Every dish in the cart, with today's price and its restaurant."""
    return db.execute(
        """select d.id as dish_id, d.name, d.veg_type, d.jain_friendly, d.allergens, d.price,
                  d.prep_minutes, i.quantity, d.price * i.quantity as line_total,
                  r.id as restaurant_id, r.name as restaurant_name, r.city, r.is_open,
                  r.lat, r.lng
           from carts c
           join cart_items i on i.cart_id = c.id
           join dishes d on d.id = i.dish_id
           join restaurants r on r.id = d.restaurant_id
           where c.user_id = %s order by d.id""", [user["id"]]).fetchall()


def problem(user: dict, dish: dict) -> AppError | None:
    """Why this dish cannot be sold to this user right now. None means it can."""
    unsafe = check_dish(user, dish)
    if unsafe:
        return AppError(*unsafe, "Use get_menu or search_restaurants for safe dishes.")
    if dish["city"] != user["city"]:
        return AppError("OUT_OF_CITY", f"{dish['restaurant_name']} is in {dish['city']}, "
                        f"but you are in {user['city']}.", "Search again in your city.")
    if not dish["is_open"]:
        return AppError("RESTAURANT_CLOSED", f"{dish['restaurant_name']} is closed.",
                        "Choose an open restaurant with search_restaurants.")
    return None


def confirm_twice_reasons(user: dict, total: int) -> list[str]:
    reasons = []
    if total > BIG_ORDER:
        reasons.append(f"The total of ₹{total} is above ₹{BIG_ORDER}.")
    if user["budget"] and total > user["budget"]:
        reasons.append(f"The total of ₹{total} is over your budget of ₹{user['budget']}.")
    return reasons


def summary(user: dict, lines: list[dict]) -> dict:
    if not lines:
        return {"restaurant_id": None, "restaurant_name": None, "lines": [], "total": 0,
                "budget": user["budget"], "eta_min": None, "warnings": []}
    first, total = lines[0], sum(line["line_total"] for line in lines)
    km = distance_km(user["lat"], user["lng"], first["lat"], first["lng"])
    problems = [error.message for line in lines if (error := problem(user, line))]
    return {"restaurant_id": first["restaurant_id"], "restaurant_name": first["restaurant_name"],
            "lines": lines, "total": total, "budget": user["budget"],
            "eta_min": eta_minutes(max(line["prep_minutes"] for line in lines), km),
            "warnings": list(dict.fromkeys(problems)) + confirm_twice_reasons(user, total)}


def view_cart(user: dict) -> dict:
    with reading() as db:
        return summary(user, read_lines(db, user))


def add_to_cart(user: dict, dish_id: str, quantity: int = 1, mode: str = "add",
                avoid_allergens: list[str] = (), veg_only: bool = False) -> dict:
    """mode 'add' adds more, 'set' fixes the quantity (0 removes), 'new_cart' starts again."""
    with transaction() as db:
        cart = lock_cart(db, user)
        dish = db.execute(
            """select d.id, d.name, d.veg_type, d.jain_friendly, d.allergens, d.restaurant_id,
                      r.name as restaurant_name, r.city, r.is_open
               from dishes d join restaurants r on r.id = d.restaurant_id where d.id = %s""",
            [dish_id.strip().upper()]).fetchone()
        if dish is None:
            raise AppError("NOT_FOUND", f"No dish with id {dish_id}.",
                           "Use an id from get_menu or search_restaurants.", 404)

        if mode == "set" and quantity == 0:  # removing is always allowed
            db.execute("delete from cart_items where cart_id = %s and dish_id = %s",
                       [cart["id"], dish["id"]])
        else:
            if quantity < 1:
                raise AppError("INVALID_INPUT", "Quantity must be at least 1.",
                               "To remove a dish, use mode 'set' with quantity 0.", 422)
            error = problem(with_limits(user, avoid_allergens, veg_only), dish)
            if error:
                raise error
            if mode == "new_cart":
                db.execute("delete from cart_items where cart_id = %s", [cart["id"]])
            elif cart["restaurant_id"] not in (None, dish["restaurant_id"]):
                raise AppError("DIFFERENT_RESTAURANT",
                               "Your cart already has dishes from another restaurant.",
                               "Ask the user first. Then use mode 'new_cart' to empty it.", 409)
            old = db.execute("select quantity from cart_items where cart_id = %s and dish_id = %s",
                             [cart["id"], dish["id"]]).fetchone()
            if mode == "add" and old:
                quantity += old["quantity"]
            if quantity > MAX_QUANTITY:
                raise AppError("INVALID_INPUT", f"At most {MAX_QUANTITY} of one dish.", status=422)
            db.execute(
                """insert into cart_items (cart_id, dish_id, quantity) values (%s, %s, %s)
                   on conflict (cart_id, dish_id) do update set quantity = excluded.quantity""",
                [cart["id"], dish["id"], quantity])

        lines = read_lines(db, user)
        db.execute("update carts set restaurant_id = %s, updated_at = now() where id = %s",
                   [lines[0]["restaurant_id"] if lines else None, cart["id"]])
        return summary(user, lines)
