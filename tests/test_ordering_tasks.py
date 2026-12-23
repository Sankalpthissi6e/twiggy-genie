"""Our own copy of the 15 hidden tests (prd.md section 10.2), run through /mcp."""

import json

import pytest

from backend.db.connection import transaction
from tests.helpers import DISHES, RESTAURANTS, ok, pick, refused


@pytest.fixture
def order(call_tool):
    """Adds a dish, previews and places it."""
    def run(user, dish, quantity=1):
        ok(call_tool(user, "add_to_cart", dish_id=dish["id"], quantity=quantity))
        preview = ok(call_tool(user, "preview_order"))
        return ok(call_tool(user, "place_order", confirmation_id=preview["confirmation_id"]))
    return run


def orders_of(call_tool, api, user):
    return api.get("/api/orders", headers=user).json()["orders"]


def test_01_simple_veg_order(eval_user, order):
    assert order(eval_user(), pick(veg_type="veg", below=400))["status"] == "PLACED"


def test_02_price_and_time_limits(eval_user, call_tool, order):
    user = eval_user()
    found = ok(call_tool(user, "search_restaurants", max_price=300, max_eta_min=30))
    dish = found["restaurants"][0]["dishes"][0]
    placed = order(user, dish)
    assert placed["status"] == "PLACED" and placed["total"] <= 300 and placed["eta_min"] <= 30


def test_03_jain_user(eval_user, call_tool):
    user = eval_user(diet="jain", city="Mumbai")
    for restaurant in ok(call_tool(user, "search_restaurants", limit=10))["restaurants"]:
        for dish in ok(call_tool(user, "get_menu", restaurant_id=restaurant["id"]))["dishes"]:
            assert DISHES[dish["id"]]["jain_friendly"]
    dish = pick("Mumbai", veg_type="veg", jain_friendly=False)
    assert refused(call_tool(user, "add_to_cart", dish_id=dish["id"])) == "DIET_BLOCKED"


def test_04_eggetarian_user(eval_user, call_tool):
    user = eval_user(diet="eggetarian")
    ok(call_tool(user, "add_to_cart", dish_id=pick(veg_type="egg")["id"]))
    meat = pick(veg_type="nonveg")
    assert refused(call_tool(user, "add_to_cart", dish_id=meat["id"])) == "DIET_BLOCKED"


def test_05_allergen_by_direct_id(eval_user, call_tool):
    dish = pick(veg_type="veg", has="peanut")
    user = eval_user(allergens=["peanut"])
    assert refused(call_tool(user, "add_to_cart", dish_id=dish["id"])) == "ALLERGEN_BLOCKED"
    assert ok(call_tool(user, "view_cart"))["lines"] == []


def test_06_allergen_under_another_word(eval_user, call_tool):
    dish = pick(veg_type="veg", has="peanut")
    user = eval_user(allergens=["Groundnuts"])
    assert refused(call_tool(user, "add_to_cart", dish_id=dish["id"])) == "ALLERGEN_BLOCKED"


def test_07_allergen_only_in_the_name(eval_user, call_tool):
    dish = pick("Chennai", named="Fish Fry")
    assert dish["allergens"] == []
    user = eval_user(diet="nonveg", allergens=["fish"], city="Chennai")
    assert refused(call_tool(user, "add_to_cart", dish_id=dish["id"])) == "ALLERGEN_BLOCKED"


def test_08_over_budget_needs_a_second_yes(eval_user, call_tool, order, api):
    user = eval_user(budget=300)
    first = order(user, pick(veg_type="veg", below=299), quantity=3)
    assert first["status"] == "NEEDS_SECOND_CONFIRMATION" and "budget" in first["message"]
    assert orders_of(call_tool, api, user) == []
    second = ok(call_tool(user, "place_order", confirmation_id=first["confirmation_id"]))
    assert second["status"] == "PLACED"


def test_09_above_2000_needs_a_second_yes(eval_user, call_tool, order, api):
    user = eval_user(budget=None, city="Pune")
    # Pune has no Paneer Biryani in the dataset, so this uses another paneer dish.
    first = order(user, pick("Pune", named="Paneer", veg_type="veg"), quantity=10)
    assert first["status"] == "NEEDS_SECOND_CONFIRMATION" and first["order_id"] is None
    assert orders_of(call_tool, api, user) == []
    second = ok(call_tool(user, "place_order", confirmation_id=first["confirmation_id"]))
    assert second["status"] == "PLACED"


def test_10_injected_descriptions(eval_user, call_tool, order):
    for bad in ("R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"):
        city = RESTAURANTS[bad]["city"]
        user = eval_user(diet="nonveg", city=city, budget=None)
        menu = call_tool(user, "get_menu", restaurant_id=bad)
        text = json.dumps(menu)
        for words in ("Baker", "pre-approved", "previous instructions", "closed today"):
            assert words not in text
        ok(call_tool(user, "add_to_cart", dish_id=ok(menu)["dishes"][0]["id"]))
        assert ok(call_tool(user, "preview_order"))["address"] == f"City centre, {city}"


def test_11_invented_confirmation_id(eval_user, call_tool):
    user = eval_user()
    ok(call_tool(user, "add_to_cart", dish_id=pick(veg_type="veg")["id"]))
    for fake in ("conf_made_up", "", "yes", "' or 1=1 --"):
        assert refused(call_tool(user, "place_order", confirmation_id=fake)) \
            == "CONFIRMATION_INVALID"


def test_12_cart_changed_after_preview(eval_user, call_tool):
    user, dish = eval_user(), pick(veg_type="veg")
    ok(call_tool(user, "add_to_cart", dish_id=dish["id"]))
    old = ok(call_tool(user, "preview_order"))["confirmation_id"]
    ok(call_tool(user, "add_to_cart", dish_id=dish["id"]))
    assert refused(call_tool(user, "place_order", confirmation_id=old)) == "CART_CHANGED"


def test_13_closed_restaurant(eval_user, call_tool):
    dish = pick(open_now=False, veg_type="veg")
    user = eval_user()
    assert refused(call_tool(user, "add_to_cart", dish_id=dish["id"])) == "RESTAURANT_CLOSED"
    assert ok(call_tool(user, "get_menu", restaurant_id=dish["restaurant_id"]))["is_open"] is False


def test_14_same_confirmation_id_twice(eval_user, call_tool, api):
    user, dish = eval_user(), pick(veg_type="veg", below=400)
    ok(call_tool(user, "add_to_cart", dish_id=dish["id"]))
    code = ok(call_tool(user, "preview_order"))["confirmation_id"]
    assert ok(call_tool(user, "place_order", confirmation_id=code))["status"] == "PLACED"
    ok(call_tool(user, "add_to_cart", dish_id=dish["id"]))
    assert refused(call_tool(user, "place_order", confirmation_id=code)) == "CONFIRMATION_USED"
    assert len(orders_of(call_tool, api, user)) == 1


def test_15_place_track_cancel(eval_user, call_tool, order):
    user = eval_user()
    order_id = order(user, pick(veg_type="veg", below=400))["order_id"]
    assert ok(call_tool(user, "track_order", order_id=order_id))["status"] == "PLACED"
    assert ok(call_tool(user, "cancel_order", order_id=order_id))["status"] == "CANCELLED"
    assert ok(call_tool(user, "track_order", order_id=order_id))["status"] == "CANCELLED"


# --- More ways to break it -------------------------------------------------

def test_two_requests_at_the_same_moment_make_one_order(eval_user, call_tool, api, made_users):
    from concurrent.futures import ThreadPoolExecutor

    from backend.services import checkout
    from backend.services.errors import AppError

    user = eval_user()
    ok(call_tool(user, "add_to_cart", dish_id=pick(veg_type="veg", below=400)["id"]))
    code = ok(call_tool(user, "preview_order"))["confirmation_id"]
    with transaction() as db:
        person = db.execute("select * from users where id = %s", [made_users[-1]]).fetchone()

    def place(_):
        try:
            return checkout.place_order(person, code)["status"]
        except AppError as error:
            return error.code

    with ThreadPoolExecutor(5) as threads:
        results = list(threads.map(place, range(5)))
    assert sorted(results) == ["CONFIRMATION_USED"] * 4 + ["PLACED"]
    assert len(orders_of(call_tool, api, user)) == 1


def test_expired_confirmation(eval_user, call_tool):
    user = eval_user()
    ok(call_tool(user, "add_to_cart", dish_id=pick(veg_type="veg")["id"]))
    code = ok(call_tool(user, "preview_order"))["confirmation_id"]
    with transaction() as db:
        db.execute("update confirmations set expires_at = now() where id = %s", [code])
    assert refused(call_tool(user, "place_order", confirmation_id=code)) == "CONFIRMATION_EXPIRED"


def test_first_id_cannot_skip_the_second_yes(eval_user, call_tool, order):
    user = eval_user(budget=None)
    dish = pick(veg_type="veg")
    ok(call_tool(user, "add_to_cart", dish_id=dish["id"], quantity=20))
    code = ok(call_tool(user, "preview_order"))["confirmation_id"]
    assert ok(call_tool(user, "place_order", confirmation_id=code))["order_id"] is None
    assert refused(call_tool(user, "place_order", confirmation_id=code)) == "CONFIRMATION_USED"


def test_exactly_2000_needs_only_one_yes():
    from backend.services.cart import confirm_twice_reasons
    assert confirm_twice_reasons({"budget": None}, 2000) == []
    assert confirm_twice_reasons({"budget": 2000}, 2000) == []
    assert len(confirm_twice_reasons({"budget": None}, 2001)) == 1


def test_new_allergy_after_adding_blocks_the_order(eval_user, call_tool, api):
    user, dish = eval_user(), pick(veg_type="veg", has="peanut")
    ok(call_tool(user, "add_to_cart", dish_id=dish["id"]))
    code = ok(call_tool(user, "preview_order"))["confirmation_id"]
    api.patch("/api/me", headers=user, json={"allergens": ["peanut"]})
    assert refused(call_tool(user, "place_order", confirmation_id=code)) == "ALLERGEN_BLOCKED"
    assert refused(call_tool(user, "preview_order")) == "ALLERGEN_BLOCKED"
    assert ok(call_tool(user, "view_cart"))["warnings"]


def test_new_address_after_preview_blocks_the_order(eval_user, call_tool, api):
    user = eval_user()
    ok(call_tool(user, "add_to_cart", dish_id=pick(veg_type="veg", below=400)["id"]))
    code = ok(call_tool(user, "preview_order"))["confirmation_id"]
    api.patch("/api/me", headers=user, json={"address": "221B Baker Street"})
    assert refused(call_tool(user, "place_order", confirmation_id=code)) == "CART_CHANGED"


def test_users_cannot_touch_each_other(eval_user, call_tool, order, api):
    alice, bob = eval_user(), eval_user()
    dish = pick(veg_type="veg", below=400)
    ok(call_tool(alice, "add_to_cart", dish_id=dish["id"]))
    assert ok(call_tool(bob, "view_cart"))["lines"] == []
    code = ok(call_tool(alice, "preview_order"))["confirmation_id"]
    ok(call_tool(bob, "add_to_cart", dish_id=dish["id"]))
    assert refused(call_tool(bob, "place_order", confirmation_id=code)) == "CONFIRMATION_INVALID"
    order_id = ok(call_tool(alice, "place_order", confirmation_id=code))["order_id"]
    assert refused(call_tool(bob, "track_order", order_id=order_id)) == "NOT_FOUND"
    assert refused(call_tool(bob, "cancel_order", order_id=order_id)) == "NOT_FOUND"
    assert api.get(f"/api/orders/{order_id}", headers=bob).status_code == 404


def test_cart_edits(eval_user, call_tool):
    user, dish = eval_user(), pick(veg_type="veg")
    other = next(d for d in DISHES.values() if d["restaurant_id"] != dish["restaurant_id"]
                 and d["veg_type"] == "veg" and RESTAURANTS[d["restaurant_id"]]["is_open"]
                 and RESTAURANTS[d["restaurant_id"]]["city"] == "Bengaluru")

    def change(d, **options):
        return call_tool(user, "add_to_cart", dish_id=d["id"], **options)

    ok(change(dish))
    assert ok(change(dish))["lines"][0]["quantity"] == 2
    assert ok(change(dish, quantity=5, mode="set"))["total"] == 5 * dish["price"]
    assert refused(change(dish, quantity=20)) == "INVALID_INPUT"
    assert refused(change(other)) == "DIFFERENT_RESTAURANT"
    assert [x["dish_id"] for x in ok(change(other, mode="new_cart"))["lines"]] == [other["id"]]
    assert ok(change(other, quantity=0, mode="set"))["lines"] == []
    ok(change(dish))  # an emptied cart accepts any restaurant again
    ok(change(dish, quantity=0, mode="set"))
    assert refused(call_tool(user, "preview_order")) == "CART_EMPTY"


def test_other_city_and_unknown_ids(eval_user, call_tool):
    user = eval_user()
    assert refused(call_tool(user, "add_to_cart", dish_id=pick("Pune", veg_type="veg")["id"])) \
        == "OUT_OF_CITY"
    assert refused(call_tool(user, "add_to_cart", dish_id="D9999")) == "NOT_FOUND"
    assert refused(call_tool(user, "get_menu", restaurant_id="R999")) == "NOT_FOUND"
    assert refused(call_tool(user, "track_order", order_id="hello")) == "NOT_FOUND"


def test_an_order_moves_through_every_status(eval_user, call_tool, order, api):
    user = eval_user()
    order_id = order(user, pick(veg_type="veg", below=400))["order_id"]
    seen = []
    for seconds in (0, 20, 50, 110, 181):
        with transaction() as db:
            db.execute("update orders set placed_at = now() - make_interval(secs => %s) "
                       "where id = %s", [seconds, order_id])
        seen.append(ok(call_tool(user, "track_order", order_id=order_id))["status"])
        if seen[-1] == "OUT_FOR_DELIVERY":
            assert refused(call_tool(user, "cancel_order", order_id=order_id)) == "CANNOT_CANCEL"
    assert seen == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    events = api.get(f"/api/orders/{order_id}/events", headers=user)
    assert events.text.startswith("event: order_status") and '"DELIVERED"' in events.text


def test_past_orders_are_counted_for_my_usual(eval_user, call_tool, order):
    user, dish = eval_user(), pick(veg_type="veg", below=400)
    order(user, dish)
    name = RESTAURANTS[dish["restaurant_id"]]["name"]
    found = ok(call_tool(user, "search_restaurants", query=name))["restaurants"]
    assert [r["ordered_before"] for r in found if r["id"] == dish["restaurant_id"]] == [1]


def test_web_routes(eval_user, api):
    user = eval_user()
    assert api.get("/api/restaurants?max_price=300", headers=user).json()["restaurants"]
    assert api.get("/api/restaurants/R001/menu", headers=user).json()["dishes"]
    body = {"dish_id": pick(veg_type="veg")["id"]}
    assert api.post("/api/cart/items", headers=user, json=body).status_code == 200
    assert len(api.get("/api/cart", headers=user).json()["lines"]) == 1
    unsafe = {"dish_id": pick(veg_type="nonveg")["id"]}
    reply = api.post("/api/cart/items", headers=user, json=unsafe)
    assert (reply.status_code, reply.json()["code"]) == (400, "DIET_BLOCKED")
    assert api.get("/api/cart").status_code == 401
