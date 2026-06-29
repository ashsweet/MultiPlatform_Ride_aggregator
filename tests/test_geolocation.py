import pytest
from unittest.mock import patch
from ride_aggregator.services.geolocation import GeolocationService
from ride_aggregator.core.models import Location


class TestGeolocationService:
    @pytest.fixture
    def service(self):
        return GeolocationService()

    def test_already_resolved_location(self, service):
        loc = Location(
            address="Test",
            latitude=28.6139,
            longitude=77.2090,
            resolved=True,
        )
        result = service.resolve_location(loc)
        assert result.is_resolved()
        assert result.latitude == 28.6139

    def test_resolve_from_known_locations_cache(self, service):
        loc = Location(address="Connaught Place")
        result = service.resolve_location(loc)

        assert result.is_resolved()
        assert result.latitude == 28.6315
        assert result.longitude == 77.2167

    def test_resolve_airport_from_cache(self, service):
        loc = Location(address="airport")
        result = service.resolve_location(loc)

        assert result.is_resolved()
        assert result.latitude == 28.5562

    def test_unknown_location_uses_default(self, service):
        loc = Location(address="Some Random Unknown Place XYZ123")
        result = service.resolve_location(loc)

        assert result.is_resolved()
        assert result.latitude == 28.6139
        assert result.longitude == 77.2090

    def test_resolve_both_locations(self, service):
        pickup = Location(address="Connaught Place")
        dropoff = Location(address="Airport")

        resolved_pickup, resolved_dropoff = service.resolve_locations(pickup, dropoff)

        assert resolved_pickup.is_resolved()
        assert resolved_dropoff.is_resolved()
        assert resolved_pickup.latitude != resolved_dropoff.latitude
