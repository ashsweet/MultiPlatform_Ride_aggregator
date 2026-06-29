import asyncio
from typing import TypedDict
from ride_aggregator.core.models import Location, RideOption, RideRequest
from ride_aggregator.scrapers.manager import ScraperManager
from ride_aggregator.core.logging import get_logger

logger = get_logger(__name__)


class ScraperState(TypedDict, total=False):
    request: RideRequest
    pickup_location: Location
    dropoff_location: Location
    ride_options: list[RideOption]
    errors: list[str]
    current_step: str


def parallel_scrape_node(state: ScraperState) -> ScraperState:
    logger.info("parallel_scrape_node_started")

    pickup = state.get("pickup_location")
    dropoff = state.get("dropoff_location")
    request = state.get("request")

    if not pickup or not dropoff:
        return {
            **state,
            "errors": state.get("errors", []) + ["Locations not resolved"],
            "current_step": "scrape_failed",
        }

    excluded_providers = []
    if request and request.preferences:
        excluded_providers = request.preferences.excluded_providers

    manager = ScraperManager(excluded_providers=excluded_providers)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        options = loop.run_until_complete(
            manager.scrape_all_parallel(pickup, dropoff)
        )
    finally:
        loop.close()

    if not options:
        return {
            **state,
            "ride_options": [],
            "errors": state.get("errors", []) + ["No ride options found from any provider"],
            "current_step": "scrape_empty",
        }

    logger.info("parallel_scrape_node_completed", options_count=len(options))

    return {
        **state,
        "ride_options": options,
        "current_step": "scrape_complete",
    }
