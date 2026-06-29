import asyncio
from typing import TypedDict, Optional
from ride_aggregator.core.models import (
    Location,
    RideOption,
    RideRequest,
    NegotiationResult,
    Provider,
)
from ride_aggregator.scrapers.manager import ScraperManager
from ride_aggregator.services.decision import DecisionService
from ride_aggregator.core.logging import get_logger

logger = get_logger(__name__)


class NegotiationState(TypedDict, total=False):
    request: RideRequest
    pickup_location: Location
    dropoff_location: Location
    ride_options: list[RideOption]
    negotiation_result: Optional[NegotiationResult]
    errors: list[str]
    current_step: str


def negotiation_node(state: NegotiationState) -> NegotiationState:
    logger.info("negotiation_node_started")

    ride_options = state.get("ride_options", [])
    pickup = state.get("pickup_location")
    dropoff = state.get("dropoff_location")
    request = state.get("request")

    has_indrive = any(opt.provider == Provider.INDRIVE for opt in ride_options)
    if not has_indrive:
        logger.info("negotiation_skipped_no_indrive")
        return {
            **state,
            "current_step": "negotiation_skipped",
        }

    if not pickup or not dropoff:
        return {
            **state,
            "current_step": "negotiation_skipped",
        }

    decision_service = DecisionService()
    offer_price = decision_service.calculate_negotiation_price(ride_options)

    if offer_price <= 0:
        logger.warning("negotiation_skipped_no_valid_price")
        return {
            **state,
            "current_step": "negotiation_skipped",
        }

    excluded = []
    if request and request.preferences:
        excluded = request.preferences.excluded_providers

    manager = ScraperManager(excluded_providers=excluded)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        result = loop.run_until_complete(
            manager.negotiate_indrive(pickup, dropoff, offer_price)
        )
    finally:
        loop.close()

    if result:
        logger.info(
            "negotiation_completed",
            offered=result.offered_price,
            accepted=result.accepted,
        )

        if result.accepted and result.final_price:
            for opt in ride_options:
                if opt.provider == Provider.INDRIVE:
                    opt.price = result.final_price
                    opt.raw_data["negotiated"] = True
                    break

    return {
        **state,
        "ride_options": ride_options,
        "negotiation_result": result,
        "current_step": "negotiation_complete",
    }
