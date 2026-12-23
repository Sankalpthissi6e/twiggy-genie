"""Restaurants, cart and orders for the web app. Placing an order is not here on purpose:
that happens only through the MCP tools, so there is one path to protect."""

import asyncio
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.rest.auth_routes import User
from backend.schemas import Cart, Menu, Order, OrderList, SearchResult
from backend.services import cart, menu, orders, search

router = APIRouter(prefix="/api")

EVENT_SECONDS = 2


class CartChange(BaseModel):
    dish_id: str = Field(max_length=20)
    quantity: int = Field(default=1, ge=0, le=20)
    mode: Literal["add", "set", "new_cart"] = "add"


class SearchFilters(BaseModel):
    query: str = Field(default="", max_length=100)
    cuisine: str = Field(default="", max_length=40)
    veg_only: bool = False
    max_price: int | None = Field(default=None, gt=0, le=100_000)
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_eta_min: int | None = Field(default=None, gt=0)
    min_spice: int | None = Field(default=None, ge=0, le=5)
    max_spice: int | None = Field(default=None, ge=0, le=5)
    limit: int = Field(default=5, ge=1, le=20)


@router.get("/restaurants")
def restaurants(user: User, filters: Annotated[SearchFilters, Query()]) -> SearchResult:
    return SearchResult(**search.search_restaurants(user, **filters.model_dump()))


@router.get("/restaurants/{restaurant_id}/menu")
def restaurant_menu(user: User, restaurant_id: str) -> Menu:
    return Menu(**menu.get_menu(user, restaurant_id))


@router.get("/cart")
def read_cart(user: User) -> Cart:
    return Cart(**cart.view_cart(user))


@router.post("/cart/items")
def change_cart(user: User, change: CartChange) -> Cart:
    return Cart(**cart.add_to_cart(user, **change.model_dump()))


@router.get("/orders")
def my_orders(user: User) -> OrderList:
    return OrderList(orders=orders.list_orders(user))


@router.get("/orders/{order_id}")
def one_order(user: User, order_id: str) -> Order:
    return Order(**orders.track_order(user, order_id))


@router.get("/orders/{order_id}/events")
async def order_events(user: User, order_id: str) -> StreamingResponse:
    """Sends a message each time the status changes, until the order is finished."""
    first = await run_in_threadpool(orders.track_order, user, order_id)

    async def events():
        order, last = first, None
        while True:
            if order["status"] != last:
                last = order["status"]
                yield f"event: order_status\ndata: {Order(**order).model_dump_json()}\n\n"
            if last in orders.FINISHED:
                return
            await asyncio.sleep(EVENT_SECONDS)
            order = await run_in_threadpool(orders.track_order, user, order_id)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
