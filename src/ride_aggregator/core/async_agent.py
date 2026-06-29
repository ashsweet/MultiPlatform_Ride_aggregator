import asyncio
from typing import Optional

from ride_aggregator.core.models import (
    RideRequest,
    RideOption,
    RankedOption,
    AgentDecision,
    Location,
    NegotiationResult,
    Provider,
)
from ride_aggregator.services.geolocation import GeolocationService
from ride_aggregator.services.decision import DecisionService
from ride_aggregator.services.notification import NotificationService
from ride_aggregator.scrapers.manager import ScraperManager
from ride_aggregator.core.logging import get_logger, configure_logging
from ride_aggregator.core.config import get_config

logger = get_logger(__name__)


class AsyncRideAggregatorAgent:
    def __init__(self):
        config = get_config()
        configure_logging(config.log_level)
        self._geo_service = GeolocationService(google_api_key=config.google_maps_api_key)
        self._decision_service = DecisionService()
        self._notification_service = NotificationService()

    async def run(self, request: RideRequest) -> dict:
        logger.info(
            "async_agent_run_started",
            request_id=request.request_id,
            pickup=request.pickup.address,
            dropoff=request.dropoff.address,
        )

        result = {
            "request": request,
            "pickup_location": None,
            "dropoff_location": None,
            "ride_options": [],
            "ranked_options": [],
            "decision": None,
            "negotiation_result": None,
            "notification_sent": False,
            "errors": [],
        }

        pickup, dropoff = self._geo_service.resolve_locations(
            request.pickup, request.dropoff
        )
        result["pickup_location"] = pickup
        result["dropoff_location"] = dropoff

        if not pickup.is_resolved():
            result["errors"].append(f"Failed to resolve pickup: {pickup.address}")
            return result

        if not dropoff.is_resolved():
            result["errors"].append(f"Failed to resolve dropoff: {dropoff.address}")
            return result

        manager = ScraperManager(
            excluded_providers=request.preferences.excluded_providers
        )
        ride_options = await manager.scrape_all_parallel(pickup, dropoff)
        result["ride_options"] = ride_options

        if not ride_options:
            result["errors"].append("No ride options found from any provider")
            return result

        negotiation_result = None
        has_indrive = any(opt.provider == Provider.INDRIVE for opt in ride_options)

        if has_indrive:
            offer_price = self._decision_service.calculate_negotiation_price(ride_options)
            if offer_price > 0:
                negotiation_result = await manager.negotiate_indrive(
                    pickup, dropoff, offer_price
                )
                result["negotiation_result"] = negotiation_result

                if negotiation_result and negotiation_result.accepted:
                    for opt in ride_options:
                        if opt.provider == Provider.INDRIVE:
                            opt.price = negotiation_result.final_price or opt.price
                            break

        ranked_options = self._decision_service.rank_options(
            ride_options, request.preferences
        )
        result["ranked_options"] = ranked_options

        if not ranked_options:
            result["errors"].append("No options passed ranking criteria")
            return result

        decision = self._decision_service.make_decision(
            ranked_options=ranked_options,
            pickup=pickup,
            dropoff=dropoff,
            negotiation_result=negotiation_result,
        )
        result["decision"] = decision

        if decision:
            sent = await self._notification_service.send_push_notification(decision)
            result["notification_sent"] = sent

        logger.info(
            "async_agent_run_completed",
            request_id=request.request_id,
            options_found=len(ride_options),
            recommended=decision.recommended.option.provider.value if decision else None,
        )

        return result


async def run_async_agent(request: RideRequest) -> dict:
    agent = AsyncRideAggregatorAgent()
    return await agent.run(request)
