"""The shapes of our replies. Used by both the MCP tools and the REST API."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Status = Literal["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]


class Dish(BaseModel):
    id: str
    name: str
    price: int = Field(description="Rupees")
    veg_type: str
    spice_level: int = Field(description="0 (mild) to 5 (very hot)")
    rating: float
    eta_min: int = Field(description="Minutes until delivery")


class Restaurant(BaseModel):
    id: str
    name: str
    cuisine: str
    rating: float
    distance_km: float
    eta_min: int = Field(description="Fastest delivery among the matching dishes")
    ordered_before: int = Field(description="How many times this user ordered here")
    dishes: list[Dish] = Field(description="Best matching safe dishes, up to 3")


class SearchResult(BaseModel):
    restaurants: list[Restaurant]
    total_found: int
    unsafe_dishes_hidden: int = Field(description="Matches hidden by the user's diet or allergies")


class MenuDish(Dish):
    jain_friendly: bool
    allergens: list[str]


class Menu(BaseModel):
    restaurant_id: str
    restaurant_name: str
    is_open: bool
    delivers_to_you: bool
    dishes: list[MenuDish]
    hidden_count: int = Field(description="Dishes hidden by the user's diet or allergies")


class CartLine(BaseModel):
    dish_id: str
    name: str
    price: int
    quantity: int
    line_total: int


class Cart(BaseModel):
    restaurant_id: str | None
    restaurant_name: str | None
    lines: list[CartLine]
    total: int = Field(description="Rupees")
    budget: int | None
    eta_min: int | None
    warnings: list[str] = Field(description="Tell the user about each of these")


class Preview(Cart):
    address: str
    confirmation_id: str = Field(description="Pass to place_order only after the user says yes")
    expires_at: datetime
    needs_second_confirmation: bool


class PlaceResult(BaseModel):
    status: Literal["PLACED", "NEEDS_SECOND_CONFIRMATION"]
    message: str
    total: int
    order_id: UUID | None = None
    eta_min: int | None = None
    confirmation_id: str | None = Field(
        default=None, description="Only for NEEDS_SECOND_CONFIRMATION: use after a second yes")


class TimelineStep(BaseModel):
    status: Status
    at: datetime


class Order(BaseModel):
    order_id: UUID
    restaurant_name: str
    status: Status
    minutes_left: int
    total: int
    address: str
    lines: list[CartLine]
    timeline: list[TimelineStep]


class OrderList(BaseModel):
    orders: list[Order]
