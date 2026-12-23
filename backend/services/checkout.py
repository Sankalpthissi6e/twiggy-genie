"""Preview, then place. No order can exist without a preview of exactly the same cart."""

import hashlib
import json
import secrets

from backend.db.connection import transaction
from backend.services.cart import confirm_twice_reasons, lock_cart, problem, read_lines, summary
from backend.services.errors import AppError

CONFIRMATION_MINUTES = 5
PREVIEW_AGAIN = "Call preview_order again and show the user the new preview."


def _fingerprint(user: dict, lines: list[dict]) -> str:
    """Changes if any dish, quantity, price or the address changes."""
    content = [user["address"], [[x["dish_id"], x["quantity"], x["price"]] for x in lines]]
    return hashlib.sha256(json.dumps(content).encode()).hexdigest()


def _checked_lines(db, user: dict) -> list[dict]:
    """The cart, after running every safety rule on every dish again."""
    lines = read_lines(db, user)
    if not lines:
        raise AppError("CART_EMPTY", "Your cart is empty.", "Add a dish first.")
    for line in lines:
        error = problem(user, line)
        if error:
            error.suggestion = "Remove this dish with add_to_cart, mode 'set', quantity 0."
            raise error
    return lines


def _new_confirmation(db, user: dict, lines: list[dict], level: int) -> dict:
    return db.execute(
        """insert into confirmations (id, user_id, cart_hash, total, level, expires_at)
           values (%s, %s, %s, %s, %s, now() + make_interval(mins => %s))
           returning id, expires_at""",
        [f"conf_{secrets.token_urlsafe(18)}", user["id"], _fingerprint(user, lines),
         sum(x["line_total"] for x in lines), level, CONFIRMATION_MINUTES]).fetchone()


def preview_order(user: dict) -> dict:
    with transaction() as db:
        lock_cart(db, user)
        lines = _checked_lines(db, user)
        confirmation = _new_confirmation(db, user, lines, level=1)
    cart = summary(user, lines)
    return {**cart, "address": user["address"], "confirmation_id": confirmation["id"],
            "expires_at": confirmation["expires_at"],
            "needs_second_confirmation": bool(confirm_twice_reasons(user, cart["total"]))}


def place_order(user: dict, confirmation_id: str) -> dict:
    """Everything here happens in one transaction: all of it, or none of it."""
    with transaction() as db:
        # "for update" makes a second request with the same id wait here, so it sees used_at.
        confirmation = db.execute(
            """select *, expires_at <= now() as expired from confirmations
               where id = %s and user_id = %s for update""",
            [confirmation_id.strip(), user["id"]]).fetchone()
        if confirmation is None:
            raise AppError("CONFIRMATION_INVALID", "This confirmation id is not valid.",
                           PREVIEW_AGAIN)
        if confirmation["used_at"]:
            raise AppError("CONFIRMATION_USED", "This confirmation id was already used.",
                           PREVIEW_AGAIN, 409)
        if confirmation["expired"]:
            raise AppError("CONFIRMATION_EXPIRED", "This confirmation has expired.", PREVIEW_AGAIN)

        cart = lock_cart(db, user)
        lines = _checked_lines(db, user)
        if _fingerprint(user, lines) != confirmation["cart_hash"]:
            raise AppError("CART_CHANGED", "The cart or address changed after the preview.",
                           PREVIEW_AGAIN, 409)

        db.execute("update confirmations set used_at = now() where id = %s", [confirmation["id"]])
        total = confirmation["total"]
        reasons = confirm_twice_reasons(user, total)
        if reasons and confirmation["level"] == 1:
            second = _new_confirmation(db, user, lines, level=2)
            return {"status": "NEEDS_SECOND_CONFIRMATION", "total": total,
                    "confirmation_id": second["id"],
                    "message": " ".join(reasons) + " Nothing is ordered yet. Ask the user to "
                               "confirm again, then call place_order with the new id."}

        eta = summary(user, lines)["eta_min"]
        order_id = db.execute(
            """insert into orders (user_id, restaurant_id, confirmation_id, total, address, eta_min)
               values (%s, %s, %s, %s, %s, %s) returning id""",
            [user["id"], lines[0]["restaurant_id"], confirmation["id"], total, user["address"],
             eta]).fetchone()["id"]
        db.cursor().executemany(
            """insert into order_items (order_id, dish_id, name, price, quantity)
               values (%s, %s, %s, %s, %s)""",
            [[order_id, x["dish_id"], x["name"], x["price"], x["quantity"]] for x in lines])
        db.execute("delete from cart_items where cart_id = %s", [cart["id"]])
        db.execute("update carts set restaurant_id = null, updated_at = now() where id = %s",
                   [cart["id"]])
        return {"status": "PLACED", "order_id": order_id, "total": total, "eta_min": eta,
                "message": f"Order placed. It should arrive in about {eta} minutes."}
