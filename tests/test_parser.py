import pytest
from ride_aggregator.nlp.parser import RequestParser
from ride_aggregator.core.models import Priority, Provider


class TestRequestParserRegex:
    @pytest.fixture
    def parser(self):
        return RequestParser(use_llm=False)

    def test_parse_basic_request(self, parser):
        request = parser.parse("Get me a ride from Connaught Place to the airport")
        assert "connaught" in request.pickup.address.lower()
        assert "airport" in request.dropoff.address.lower()

    def test_parse_speed_priority(self, parser):
        request = parser.parse("Ride from A to B. Prioritize speed")
        assert request.preferences.priority == Priority.SPEED

    def test_parse_cost_priority(self, parser):
        request = parser.parse("Cheapest ride from A to B")
        assert request.preferences.priority == Priority.COST

    def test_parse_max_price(self, parser):
        request = parser.parse("Ride from A to B, keep it under 400")
        assert request.preferences.max_price == 400

    def test_parse_max_price_with_currency(self, parser):
        request = parser.parse("Ride from A to B, budget Rs 500")
        assert request.preferences.max_price == 500

    def test_parse_excluded_providers(self, parser):
        request = parser.parse("Ride from A to B, no uber")
        assert Provider.UBER in request.preferences.excluded_providers

    def test_parse_complex_request(self, parser):
        request = parser.parse(
            "Get me a ride from Connaught Place to IGI Airport. "
            "Prioritize speed, but keep it under 400. Exclude rapido."
        )
        assert "connaught" in request.pickup.address.lower()
        assert "airport" in request.dropoff.address.lower()
        assert request.preferences.priority == Priority.SPEED
        assert request.preferences.max_price == 400
        assert Provider.RAPIDO in request.preferences.excluded_providers


class TestLocationExtraction:
    @pytest.fixture
    def parser(self):
        return RequestParser(use_llm=False)

    def test_from_to_pattern(self, parser):
        pickup, dropoff = parser._extract_locations("from Delhi to Mumbai")
        assert "delhi" in pickup.lower()
        assert "mumbai" in dropoff.lower()

    def test_pickup_drop_pattern(self, parser):
        pickup, dropoff = parser._extract_locations("pickup at Central Park drop at Airport")
        assert "central" in pickup.lower() or "park" in pickup.lower()

    def test_handles_missing_locations(self, parser):
        pickup, dropoff = parser._extract_locations("book a ride please")
        assert pickup  # Should have fallback
        assert dropoff  # Should have fallback
