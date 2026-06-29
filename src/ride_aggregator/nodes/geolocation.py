from typing import TypedDict
from ride_aggregator.core.models import Location, RideRequest
from ride_aggregator.services.geolocation import GeolocationService
from ride_aggregator.core.config import get_config
from ride_aggregator.core.logging import get_logger

logger = get_logger(__name__)


class GeolocationState(TypedDict, total=False):
    request: RideRequest
    pickup_location: Location
    dropoff_location: Location
    errors: list[str]
    current_step: str


def geolocation_node(state: GeolocationState) -> GeolocationState:
    logger.info("geolocation_node_started")

    request = state.get("request")
    if not request:
        return {
            **state,
            "errors": state.get("errors", []) + ["No request provided"],
            "current_step": "geolocation_failed",
        }

    config = get_config()
    geo_service = GeolocationService(google_api_key=config.google_maps_api_key)

    pickup, dropoff = geo_service.resolve_locations(request.pickup, request.dropoff)

    if not pickup.is_resolved():
        return {
            **state,
            "errors": state.get("errors", []) + [f"Failed to resolve pickup: {pickup.address}"],
            "current_step": "geolocation_failed",
        }

    if not dropoff.is_resolved():
        return {
            **state,
            "errors": state.get("errors", []) + [f"Failed to resolve dropoff: {dropoff.address}"],
            "current_step": "geolocation_failed",
        }

    logger.info(
        "geolocation_node_completed",
        pickup_resolved=pickup.is_resolved(),
        dropoff_resolved=dropoff.is_resolved(),
    )

    return {
        **state,
        "pickup_location": pickup,
        "dropoff_location": dropoff,
        "current_step": "geolocation_complete",
    }
