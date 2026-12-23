import pytest

from app.delivery import distance_km, travel_minutes


def test_distance_matches_a_known_value():
    # One degree of latitude is about 111.2 km everywhere.
    assert distance_km(12.0, 77.0, 13.0, 77.0) == pytest.approx(111.2, abs=0.1)


def test_travel_time_uses_road_factor_and_speed():
    # 111.19 km * 1.3 / 25 km/h * 60 = 346.9 minutes
    assert travel_minutes(12.0, 77.0, 13.0, 77.0) == 347
    assert travel_minutes(12.0, 77.0, 12.0, 77.0) == 0
