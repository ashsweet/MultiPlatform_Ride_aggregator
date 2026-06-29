from typing import Optional
from ride_aggregator.core.models import (
    RideOption,
    RankedOption,
    AgentDecision,
    UserPreferences,
    Priority,
    Location,
    Provider,
    NegotiationResult,
)
from ride_aggregator.core.config import get_config
from ride_aggregator.core.logging import get_logger

logger = get_logger(__name__)


class DecisionService:
    SPEED_WEIGHT = {"speed": 0.7, "cost": 0.2, "balanced": 0.5}
    COST_WEIGHT = {"speed": 0.2, "cost": 0.7, "balanced": 0.5}

    def __init__(self) -> None:
        self._config = get_config()

    def _calculate_score(self, option: RideOption, preferences: UserPreferences) -> float:
        priority_key = preferences.priority.value
        speed_weight = self.SPEED_WEIGHT[priority_key]
        cost_weight = self.COST_WEIGHT[priority_key]

        max_eta = 30
        max_price = preferences.max_price or 1000

        eta_score = max(0, 1 - (option.eta_minutes / max_eta))
        price_score = max(0, 1 - (option.effective_price / max_price))

        base_score = (speed_weight * eta_score) + (cost_weight * price_score)

        if preferences.max_price and option.effective_price > preferences.max_price:
            base_score *= 0.3

        if preferences.max_wait_time_minutes and option.eta_minutes > preferences.max_wait_time_minutes:
            base_score *= 0.5

        if option.surge_multiplier > 1.5:
            base_score *= 0.8

        return round(base_score, 4)

    def _generate_reasons(self, option: RideOption, preferences: UserPreferences) -> list[str]:
        reasons = []

        if option.eta_minutes <= 5:
            reasons.append(f"Fast arrival: {option.eta_minutes} minutes")
        elif option.eta_minutes <= 10:
            reasons.append(f"Reasonable wait: {option.eta_minutes} minutes")

        if preferences.max_price:
            if option.effective_price <= preferences.max_price * 0.8:
                reasons.append(f"Well under budget at {option.currency} {option.effective_price}")
            elif option.effective_price <= preferences.max_price:
                reasons.append(f"Within budget at {option.currency} {option.effective_price}")
            else:
                reasons.append(f"Over budget by {option.currency} {option.effective_price - preferences.max_price}")

        if option.surge_multiplier > 1.0:
            reasons.append(f"Surge pricing active: {option.surge_multiplier}x")

        return reasons

    def rank_options(
        self, options: list[RideOption], preferences: UserPreferences
    ) -> list[RankedOption]:
        if not options:
            logger.warning("no_options_to_rank")
            return []

        filtered = [
            opt for opt in options
            if opt.provider not in preferences.excluded_providers
        ]

        ranked = []
        for option in filtered:
            score = self._calculate_score(option, preferences)
            reasons = self._generate_reasons(option, preferences)
            ranked.append(RankedOption(option=option, score=score, reasons=reasons))

        ranked.sort(key=lambda x: x.score, reverse=True)
        logger.info("options_ranked", count=len(ranked), top_score=ranked[0].score if ranked else 0)

        return ranked

    def calculate_negotiation_price(self, options: list[RideOption]) -> float:
        non_indrive = [opt for opt in options if opt.provider != Provider.INDRIVE]
        if not non_indrive:
            return 0

        avg_price = sum(opt.effective_price for opt in non_indrive) / len(non_indrive)
        offer_price = avg_price * 0.85
        return round(offer_price, 0)

    def generate_deep_link(
        self,
        provider: Provider,
        pickup: Location,
        dropoff: Location,
    ) -> str:
        if not pickup.is_resolved() or not dropoff.is_resolved():
            logger.warning("cannot_generate_deep_link_unresolved_locations")
            return ""

        templates = self._config.deep_links
        template_map = {
            Provider.UBER: templates.uber,
            Provider.OLA: templates.ola,
            Provider.RAPIDO: templates.rapido,
            Provider.INDRIVE: templates.indrive,
        }

        template = template_map.get(provider, "")
        if not template:
            return ""

        from urllib.parse import quote
        return template.format(
            pickup_lat=pickup.latitude,
            pickup_lng=pickup.longitude,
            pickup_addr=quote(pickup.address),
            dropoff_lat=dropoff.latitude,
            dropoff_lng=dropoff.longitude,
            dropoff_addr=quote(dropoff.address),
        )

    def make_decision(
        self,
        ranked_options: list[RankedOption],
        pickup: Location,
        dropoff: Location,
        negotiation_result: Optional[NegotiationResult] = None,
    ) -> Optional[AgentDecision]:
        if not ranked_options:
            logger.error("no_ranked_options_for_decision")
            return None

        recommended = ranked_options[0]
        alternatives = ranked_options[1:4]

        deep_link = self.generate_deep_link(
            recommended.option.provider,
            pickup,
            dropoff,
        )

        explanation = self._generate_explanation(recommended, alternatives, negotiation_result)

        decision = AgentDecision(
            recommended=recommended,
            alternatives=alternatives,
            negotiation_result=negotiation_result,
            explanation=explanation,
            deep_link=deep_link,
        )

        logger.info(
            "decision_made",
            provider=recommended.option.provider.value,
            price=recommended.option.effective_price,
            eta=recommended.option.eta_minutes,
        )

        return decision

    def _generate_explanation(
        self,
        recommended: RankedOption,
        alternatives: list[RankedOption],
        negotiation: Optional[NegotiationResult],
    ) -> str:
        opt = recommended.option
        parts = [
            f"Recommended: {opt.provider.value.title()} {opt.vehicle_type}",
            f"Price: {opt.currency} {opt.effective_price}",
            f"ETA: {opt.eta_minutes} minutes",
        ]

        if recommended.reasons:
            parts.append(f"Reasons: {'; '.join(recommended.reasons)}")

        if negotiation and negotiation.accepted:
            parts.append(
                f"InDrive negotiation successful: {opt.currency} {negotiation.final_price} "
                f"(originally {opt.currency} {negotiation.initial_price})"
            )

        if alternatives:
            alt_summary = [
                f"{a.option.provider.value.title()}: {a.option.currency} {a.option.effective_price}, "
                f"{a.option.eta_minutes} min"
                for a in alternatives[:2]
            ]
            parts.append(f"Alternatives: {' | '.join(alt_summary)}")

        return "\n".join(parts)
