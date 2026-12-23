"""Order status. It is worked out from the time since the order was placed, so there is
no background job, and a server restart loses nothing."""

import math
import os
from datetime import datetime, timedelta
from uuid import UUID

from backend.db.connection import reading, transaction
from backend.services.errors import AppError

# A whole delivery is squeezed into this many real seconds, so a demo is quick to watch.
DEMO_SECONDS = float(os.getenv("DEMO_DELIVERY_SECONDS", "180"))

# Each status starts after this share of the delivery.
STAGES = [("PLACED", 0.0), ("ACCEPTED", 0.1), ("PREPARING", 0.25),
          ("OUT_FOR_DELIVERY", 0.6), ("DELIVERED", 1.0)]
FINISHED = ("DELIVERED", "CANCELLED")

ORDER_SQL = """
    select o.*, r.name as restaurant_name, now() as now,
           (select json_agg(json_build_object('dish_id', dish_id, 'name', name, 'price', price,
                            'quantity', quantity, 'line_total', price * quantity) order by dish_id)
            from order_items where order_id = o.id) as lines
    from orders o join restaurants r on r.id = o.restaurant_id
    where o.user_id = %s"""


def timeline(placed_at: datetime, until: datetime) -> list[dict]:
    """The statuses reached so far. Example: after 60 of 180 seconds, the last is PREPARING."""
    steps = [{"status": name, "at": placed_at + timedelta(seconds=share * DEMO_SECONDS)}
             for name, share in STAGES]
    return [step for step in steps if step["at"] <= until]


def _describe(order: dict) -> dict:
    cancelled = order["cancelled_at"]
    steps = timeline(order["placed_at"], cancelled or order["now"])
    if cancelled:
        steps.append({"status": "CANCELLED", "at": cancelled})
    status = steps[-1]["status"]
    done = (order["now"] - order["placed_at"]).total_seconds() / DEMO_SECONDS
    left = 0 if status in FINISHED else max(1, math.ceil(order["eta_min"] * (1 - done)))
    return {"order_id": order["id"], "restaurant_name": order["restaurant_name"],
            "status": status, "minutes_left": left, "total": order["total"],
            "address": order["address"], "lines": order["lines"], "timeline": steps}


def _find(db, user: dict, order_id: str, lock: bool = False) -> dict:
    """Another user's order looks exactly like one that does not exist."""
    order = None
    try:
        order = db.execute(ORDER_SQL + " and o.id = %s" + (" for update of o" if lock else ""),
                           [user["id"], UUID(order_id.strip())]).fetchone()
    except ValueError:
        pass  # not even shaped like an order id
    if order is None:
        raise AppError("NOT_FOUND", "No such order.", "Check the order id.", 404)
    return order


def track_order(user: dict, order_id: str) -> dict:
    with reading() as db:
        return _describe(_find(db, user, order_id))


def list_orders(user: dict) -> list[dict]:
    with reading() as db:
        rows = db.execute(ORDER_SQL + " order by o.placed_at desc limit 20", [user["id"]])
        return [_describe(row) for row in rows]


def cancel_order(user: dict, order_id: str) -> dict:
    with transaction() as db:
        status = _describe(_find(db, user, order_id, lock=True))["status"]
        if status in ("OUT_FOR_DELIVERY", "DELIVERED"):
            raise AppError("CANNOT_CANCEL", f"The order is already {status}.",
                           "Orders can be cancelled only before they leave the restaurant.", 409)
        if status != "CANCELLED":
            db.execute("update orders set cancelled_at = now() where id = %s and user_id = %s",
                       [UUID(order_id.strip()), user["id"]])
        return _describe(_find(db, user, order_id))
