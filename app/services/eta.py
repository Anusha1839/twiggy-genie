"""Delivery ETA calculation using dish prep_minutes and restaurant coordinates."""

import math
from typing import Optional

# Approximate city-center coordinates derived from the 6 competition cities
CITY_CENTROIDS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}

AVERAGE_DELIVERY_SPEED_KMH = 25.0
PICKUP_BUFFER_MINUTES = 5
DEFAULT_TRAVEL_MINUTES = 15


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two lat/lng points."""
    earth_radius_km = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lng / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return earth_radius_km * c


def estimate_travel_minutes(
    restaurant_lat: float,
    restaurant_lng: float,
    user_city: str = "",
    user_lat: Optional[float] = None,
    user_lng: Optional[float] = None,
) -> int:
    """Estimate travel time in minutes from restaurant coordinates to the user."""
    if user_lat is not None and user_lng is not None:
        distance_km = haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng)
    else:
        centroid = CITY_CENTROIDS.get(user_city.strip().lower())
        if centroid is None:
            return DEFAULT_TRAVEL_MINUTES
        distance_km = haversine_km(
            restaurant_lat, restaurant_lng, centroid[0], centroid[1]
        )

    travel = math.ceil((distance_km / AVERAGE_DELIVERY_SPEED_KMH) * 60) + PICKUP_BUFFER_MINUTES
    return max(10, travel)


def calculate_delivery_eta(
    prep_minutes: int,
    restaurant_lat: float,
    restaurant_lng: float,
    user_city: str = "",
    user_lat: Optional[float] = None,
    user_lng: Optional[float] = None,
) -> int:
    """Total delivery ETA = kitchen prep_minutes + estimated travel minutes."""
    travel = estimate_travel_minutes(
        restaurant_lat=restaurant_lat,
        restaurant_lng=restaurant_lng,
        user_city=user_city,
        user_lat=user_lat,
        user_lng=user_lng,
    )
    return int(prep_minutes) + travel
