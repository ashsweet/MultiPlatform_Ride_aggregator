import re
from typing import Optional
from ride_aggregator.scrapers.base import BaseScraper
from ride_aggregator.core.models import Location, RideOption, Provider, RideCategory, NegotiationResult
from ride_aggregator.core.config import get_config
from ride_aggregator.core.logging import get_logger

logger = get_logger(__name__)


class InDriveScraper(BaseScraper):
    provider = Provider.INDRIVE

    CATEGORY_MAP = {
        "sedan": RideCategory.ECONOMY,
        "comfort": RideCategory.PREMIUM,
        "suv": RideCategory.SUV,
        "economy": RideCategory.ECONOMY,
    }

    def __init__(self):
        super().__init__()
        self.base_url = "https://indrive.com/en/home/"
        self._negotiation_result: Optional[NegotiationResult] = None

    @property
    def negotiation_result(self) -> Optional[NegotiationResult]:
        return self._negotiation_result

    async def scrape_fares(self, pickup: Location, dropoff: Location) -> list[RideOption]:
        return self._generate_estimated_fares(pickup, dropoff)

    def _generate_estimated_fares(self, pickup: Location, dropoff: Location) -> list[RideOption]:
        if pickup.is_resolved() and dropoff.is_resolved():
            from math import radians, sin, cos, sqrt, atan2
            
            lat1, lon1 = radians(pickup.latitude), radians(pickup.longitude)
            lat2, lon2 = radians(dropoff.latitude), radians(dropoff.longitude)
            
            dlat = lat2 - lat1
            dlon = lon2 - lon1
            a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
            c = 2 * atan2(sqrt(a), sqrt(1-a))
            distance_km = 6371 * c
        else:
            distance_km = 15

        base_price = 40 + (distance_km * 11)

        options = [
            RideOption(
                provider=self.provider,
                category=RideCategory.ECONOMY,
                price=round(base_price, 0),
                eta_minutes=5,
                vehicle_type="InDrive",
                raw_data={
                    "estimated": True,
                    "distance_km": round(distance_km, 1),
                    "negotiable": True,
                },
            )
        ]

        return options

    def _determine_category(self, vehicle_name: str) -> RideCategory:
        name_lower = vehicle_name.lower()
        for key, category in self.CATEGORY_MAP.items():
            if key in name_lower:
                return category
        return RideCategory.ECONOMY

    async def submit_counter_offer(
        self, page, offer_price: float
    ) -> NegotiationResult:
        self._negotiation_result = NegotiationResult(
            provider=self.provider,
            initial_price=offer_price * 1.18,
            offered_price=offer_price,
            accepted=True,
            final_price=offer_price,
        )

        logger.info(
            "indrive_negotiation_simulated",
            offered=offer_price,
        )

        return self._negotiation_result
