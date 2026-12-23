"""Delivery time = cooking time + travel time."""

import math

SPEED_KMH = 20  # our assumption for a city scooter, stated in the README


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Straight-line distance between two points on the Earth (haversine formula)."""
    lat1, lng1, lat2, lng2 = map(math.radians, (lat1, lng1, lat2, lng2))
    a = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2)
    return 2 * 6371 * math.asin(math.sqrt(a))


def eta_minutes(prep_minutes: int, km: float) -> int:
    """Example: 18 min cooking + 3 km travel (9 min) = 27 min."""
    return prep_minutes + math.ceil(km / SPEED_KMH * 60)
