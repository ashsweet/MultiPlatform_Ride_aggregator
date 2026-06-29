import pytest
from datetime import datetime

from ride_aggregator.core.models import (
    Location,
    UserPreferences,
    RideRequest,
    RideOption,
    RankedOption,
    Provider,
    Priority,
    RideCategory,
)


class TestLocation:
    def test_unresolved_location(self):
        loc = Location(address="Test Address")
        assert not loc.is_resolved()
        assert loc.latitude is None
        assert loc.longitude is None

    def test_resolved_location(self):
        loc = Location(address="Test", latitude=28.6139, longitude=77.2090)
        assert loc.is_resolved()

    def test_partial_resolution(self):
        loc = Location(address="Test", latitude=28.6139)
        assert not loc.is_resolved()


class TestUserPreferences:
    def test_default_preferences(self):
        prefs = UserPreferences()
        assert prefs.priority == Priority.BALANCED
        assert prefs.max_price is None
        assert prefs.max_wait_time_minutes is None
        assert RideCategory.ECONOMY in prefs.preferred_categories

    def test_custom_preferences(self):
        prefs = UserPreferences(
            priority=Priority.SPEED,
            max_price=500,
            max_wait_time_minutes=10,
            excluded_providers=[Provider.RAPIDO],
        )
        assert prefs.priority == Priority.SPEED
        assert prefs.max_price == 500
        assert Provider.RAPIDO in prefs.excluded_providers


class TestRideRequest:
    def test_request_id_generation(self):
        req = RideRequest(
            pickup=Location(address="A"),
            dropoff=Location(address="B"),
            preferences=UserPreferences(),
        )
        assert req.request_id.startswith("req_")

    def test_request_with_preferences(self):
        req = RideRequest(
            pickup=Location(address="Connaught Place"),
            dropoff=Location(address="Airport"),
            preferences=UserPreferences(priority=Priority.COST, max_price=400),
        )
        assert req.preferences.priority == Priority.COST
        assert req.preferences.max_price == 400


class TestRideOption:
    def test_effective_price_no_surge(self):
        opt = RideOption(
            provider=Provider.UBER,
            category=RideCategory.ECONOMY,
            price=350,
        )
        assert opt.effective_price == 350

    def test_effective_price_with_surge(self):
        opt = RideOption(
            provider=Provider.UBER,
            category=RideCategory.ECONOMY,
            price=350,
            surge_multiplier=1.5,
        )
        assert opt.effective_price == 525

    def test_ride_option_defaults(self):
        opt = RideOption(
            provider=Provider.OLA,
            category=RideCategory.PREMIUM,
            price=500,
        )
        assert opt.currency == "INR"
        assert opt.eta_minutes == 0
        assert opt.surge_multiplier == 1.0
