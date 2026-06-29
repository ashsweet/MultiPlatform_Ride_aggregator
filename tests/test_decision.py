import pytest
from ride_aggregator.services.decision import DecisionService
from ride_aggregator.core.models import (
    RideOption,
    UserPreferences,
    Location,
    Provider,
    Priority,
    RideCategory,
)


class TestDecisionService:
    @pytest.fixture
    def service(self):
        return DecisionService()

    @pytest.fixture
    def sample_options(self):
        return [
            RideOption(
                provider=Provider.UBER,
                category=RideCategory.ECONOMY,
                price=350,
                eta_minutes=5,
                vehicle_type="UberGo",
            ),
            RideOption(
                provider=Provider.OLA,
                category=RideCategory.ECONOMY,
                price=320,
                eta_minutes=12,
                vehicle_type="Ola Mini",
            ),
            RideOption(
                provider=Provider.RAPIDO,
                category=RideCategory.AUTO,
                price=180,
                eta_minutes=3,
                vehicle_type="Auto",
            ),
            RideOption(
                provider=Provider.INDRIVE,
                category=RideCategory.ECONOMY,
                price=300,
                eta_minutes=8,
                vehicle_type="InDrive",
            ),
        ]

    def test_rank_speed_priority(self, service, sample_options):
        prefs = UserPreferences(priority=Priority.SPEED)
        ranked = service.rank_options(sample_options, prefs)

        assert len(ranked) == 4
        assert ranked[0].option.provider == Provider.RAPIDO

    def test_rank_cost_priority(self, service, sample_options):
        prefs = UserPreferences(priority=Priority.COST, max_price=500)
        ranked = service.rank_options(sample_options, prefs)

        assert len(ranked) == 4
        assert ranked[0].option.provider == Provider.RAPIDO

    def test_rank_with_max_price_filter(self, service, sample_options):
        prefs = UserPreferences(priority=Priority.BALANCED, max_price=200)
        ranked = service.rank_options(sample_options, prefs)

        over_budget = [r for r in ranked if r.option.price > 200]
        under_budget = [r for r in ranked if r.option.price <= 200]

        if under_budget:
            assert under_budget[0].score > over_budget[0].score if over_budget else True

    def test_rank_excludes_providers(self, service, sample_options):
        prefs = UserPreferences(
            priority=Priority.BALANCED,
            excluded_providers=[Provider.RAPIDO, Provider.INDRIVE],
        )
        ranked = service.rank_options(sample_options, prefs)

        providers = [r.option.provider for r in ranked]
        assert Provider.RAPIDO not in providers
        assert Provider.INDRIVE not in providers

    def test_calculate_negotiation_price(self, service, sample_options):
        offer = service.calculate_negotiation_price(sample_options)

        non_indrive_avg = (350 + 320 + 180) / 3
        expected = non_indrive_avg * 0.85

        assert offer == round(expected, 0)

    def test_generate_deep_link(self, service):
        pickup = Location(address="A", latitude=28.6, longitude=77.2, resolved=True)
        dropoff = Location(address="B", latitude=28.5, longitude=77.1, resolved=True)

        link = service.generate_deep_link(Provider.UBER, pickup, dropoff)

        assert "uber://" in link
        assert "28.6" in link
        assert "77.2" in link

    def test_make_decision(self, service, sample_options):
        prefs = UserPreferences(priority=Priority.SPEED)
        ranked = service.rank_options(sample_options, prefs)

        pickup = Location(address="A", latitude=28.6, longitude=77.2, resolved=True)
        dropoff = Location(address="B", latitude=28.5, longitude=77.1, resolved=True)

        decision = service.make_decision(ranked, pickup, dropoff)

        assert decision is not None
        assert decision.recommended is not None
        assert len(decision.alternatives) <= 3
        assert decision.deep_link
        assert decision.explanation
