"""Delivery time: cooking time plus an estimate of the ride."""

from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_KM = 6371
ROAD_FACTOR = 1.3  # roads are longer than the straight line between two points
SPEED_KMPH = 25


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Straight-line distance over the Earth's surface (haversine formula)."""
    lat1, lng1, lat2, lng2 = map(radians, (lat1, lng1, lat2, lng2))
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(a))


def travel_minutes(lat1: float, lng1: float, lat2: float, lng2: float) -> int:
    return round(distance_km(lat1, lng1, lat2, lng2) * ROAD_FACTOR / SPEED_KMPH * 60)
