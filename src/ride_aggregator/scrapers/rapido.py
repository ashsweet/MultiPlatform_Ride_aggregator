import re
from typing import Optional
from ride_aggregator.scrapers.base import BaseScraper
from ride_aggregator.core.models import Location, RideOption, Provider, RideCategory
from ride_aggregator.core.config import get_config
from ride_aggregator.core.logging import get_logger

logger = get_logger(__name__)


class RapidoScraper(BaseScraper):
    provider = Provider.RAPIDO

    CATEGORY_MAP = {
        "bike": RideCategory.BIKE,
        "rapido bike": RideCategory.BIKE,
        "auto": RideCategory.AUTO,
        "rapido auto": RideCategory.AUTO,
        "cab": RideCategory.ECONOMY,
    }

    def __init__(self):
        super().__init__()
        self.base_url = "https://www.rapido.bike/"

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

        base_rates = {
            "Rapido Bike": (15, 5),
            "Rapido Auto": (25, 8),
        }

        options = []
        for vehicle, (base, per_km) in base_rates.items():
            price = base + (distance_km * per_km)
            category = self._determine_category(vehicle)
            options.append(
                RideOption(
                    provider=self.provider,
                    category=category,
                    price=round(price, 0),
                    eta_minutes=2 + len(options),
                    vehicle_type=vehicle,
                    raw_data={"estimated": True, "distance_km": round(distance_km, 1)},
                )
            )

        return options

    def _determine_category(self, vehicle_name: str) -> RideCategory:
        name_lower = vehicle_name.lower()
        for key, category in self.CATEGORY_MAP.items():
            if key in name_lower:
                return category
        return RideCategory.BIKE
