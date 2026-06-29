from typing import TypedDict, Optional
from ride_aggregator.core.models import (
    Location,
    RideOption,
    RideRequest,
    RankedOption,
    AgentDecision,
    NegotiationResult,
)
from ride_aggregator.services.decision import DecisionService
from ride_aggregator.core.logging import get_logger

logger = get_logger(__name__)


class DecisionState(TypedDict, total=False):
    request: RideRequest
    pickup_location: Location
    dropoff_location: Location
    ride_options: list[RideOption]
    ranked_options: list[RankedOption]
    decision: Optional[AgentDecision]
    negotiation_result: Optional[NegotiationResult]
    errors: list[str]
    current_step: str


def decision_node(state: DecisionState) -> DecisionState:
    logger.info("decision_node_started")

    ride_options = state.get("ride_options", [])
    request = state.get("request")
    pickup = state.get("pickup_location")
    dropoff = state.get("dropoff_location")
    negotiation_result = state.get("negotiation_result")

    if not ride_options:
        return {
            **state,
            "errors": state.get("errors", []) + ["No ride options to evaluate"],
            "current_step": "decision_failed",
        }

    if not request or not pickup or not dropoff:
        return {
            **state,
            "errors": state.get("errors", []) + ["Missing request or location data"],
            "current_step": "decision_failed",
        }

    decision_service = DecisionService()

    ranked_options = decision_service.rank_options(ride_options, request.preferences)

    if not ranked_options:
        return {
            **state,
            "errors": state.get("errors", []) + ["No options passed ranking criteria"],
            "current_step": "decision_failed",
        }

    decision = decision_service.make_decision(
        ranked_options=ranked_options,
        pickup=pickup,
        dropoff=dropoff,
        negotiation_result=negotiation_result,
    )

    logger.info(
        "decision_node_completed",
        recommended_provider=decision.recommended.option.provider.value if decision else None,
        alternatives_count=len(decision.alternatives) if decision else 0,
    )

    return {
        **state,
        "ranked_options": ranked_options,
        "decision": decision,
        "current_step": "decision_complete",
    }
