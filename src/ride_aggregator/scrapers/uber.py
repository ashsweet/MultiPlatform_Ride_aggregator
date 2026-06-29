import re
from typing import Optional
from ride_aggregator.scrapers.base import BaseScraper
from ride_aggregator.core.models import Location, RideOption, Provider, RideCategory
from ride_aggregator.core.config import get_config
from ride_aggregator.core.logging import get_logger

logger = get_logger(__name__)


class UberScraper(BaseScraper):
    provider = Provider.UBER

    CATEGORY_MAP = {
        "ubergo": RideCategory.ECONOMY,
        "go": RideCategory.ECONOMY,
        "uberx": RideCategory.ECONOMY,
        "premier": RideCategory.PREMIUM,
        "comfort": RideCategory.PREMIUM,
        "xl": RideCategory.SUV,
        "uberxl": RideCategory.SUV,
        "suv": RideCategory.SUV,
        "auto": RideCategory.AUTO,
        "uberauto": RideCategory.AUTO,
        "moto": RideCategory.BIKE,
        "ubermoto": RideCategory.BIKE,
    }

    def __init__(self):
        super().__init__()
        self.base_url = "https://www.uber.com/global/en/price-estimate/"

    async def scrape_fares(self, pickup: Location, dropoff: Location) -> list[RideOption]:
        options: list[RideOption] = []

        async with self._get_page() as page:
            try:
                await page.goto(self.base_url, wait_until="networkidle", timeout=20000)
            except Exception as e:
                logger.warning("uber_page_load_timeout", error=str(e))
                try:
                    await page.goto(self.base_url, wait_until="domcontentloaded", timeout=15000)
                except Exception:
                    return self._generate_estimated_fares(pickup, dropoff)

            await page.wait_for_timeout(2000)

            input_found = False
            input_selectors = [
                'input[placeholder*="Enter pickup"]',
                'input[placeholder*="pickup"]',
                'input[placeholder*="Pickup"]',
                'input[data-testid="pickup"]',
                'input[aria-label*="pickup"]',
                '#pickup',
                'input:first-of-type',
            ]

            for selector in input_selectors:
                try:
                    el = await page.query_selector(selector)
                    if el:
                        await el.click()
                        await page.wait_for_timeout(500)
                        await page.keyboard.type(pickup.address, delay=50)
                        input_found = True
                        logger.debug("uber_pickup_entered", selector=selector)
                        break
                except Exception:
                    continue

            if not input_found:
                logger.warning("uber_no_input_found")
                return self._generate_estimated_fares(pickup, dropoff)

            await page.wait_for_timeout(2000)
            await page.keyboard.press("ArrowDown")
            await page.keyboard.press("Enter")
            await page.wait_for_timeout(1500)

            dropoff_selectors = [
                'input[placeholder*="Enter destination"]',
                'input[placeholder*="destination"]',
                'input[placeholder*="Destination"]',
                'input[placeholder*="drop"]',
                'input[data-testid="destination"]',
                '#destination',
            ]

            dropoff_found = False
            for selector in dropoff_selectors:
                try:
                    el = await page.query_selector(selector)
                    if el:
                        await el.click()
                        await page.wait_for_timeout(500)
                        await page.keyboard.type(dropoff.address, delay=50)
                        dropoff_found = True
                        break
                except Exception:
                    continue

            if not dropoff_found:
                return self._generate_estimated_fares(pickup, dropoff)

            await page.wait_for_timeout(2000)
            await page.keyboard.press("ArrowDown")
            await page.keyboard.press("Enter")
            await page.wait_for_timeout(4000)

            html = await page.content()
            options = self._parse_prices_from_html(html)

            if not options:
                options = self._generate_estimated_fares(pickup, dropoff)

        return options

    def _parse_prices_from_html(self, html: str) -> list[RideOption]:
        options = []
        
        price_patterns = [
            r'₹\s*(\d+(?:,\d+)?(?:\.\d{2})?)',
            r'Rs\.?\s*(\d+(?:,\d+)?(?:\.\d{2})?)',
            r'INR\s*(\d+(?:,\d+)?(?:\.\d{2})?)',
            r'(\d+(?:,\d+)?)\s*(?:₹|Rs)',
        ]

        vehicle_types = ["UberGo", "Premier", "UberXL", "Auto", "Moto"]
        prices_found = []

        for pattern in price_patterns:
            matches = re.findall(pattern, html)
            for match in matches:
                try:
                    price = float(match.replace(",", ""))
                    if 30 <= price <= 5000 and price not in prices_found:
                        prices_found.append(price)
                except ValueError:
                    continue

        prices_found = sorted(set(prices_found))[:5]

        for i, price in enumerate(prices_found):
            vehicle = vehicle_types[i] if i < len(vehicle_types) else f"Option {i+1}"
            category = self._determine_category(vehicle)
            options.append(
                RideOption(
                    provider=self.provider,
                    category=category,
                    price=price,
                    eta_minutes=3 + i * 2,
                    vehicle_type=vehicle,
                )
            )

        return options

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
            "UberGo": (50, 12),
            "Premier": (80, 16),
            "UberXL": (100, 20),
            "Auto": (30, 10),
            "Moto": (20, 6),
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
                    eta_minutes=3 + len(options) * 2,
                    vehicle_type=vehicle,
                    raw_data={"estimated": True, "distance_km": round(distance_km, 1)},
                )
            )

        return options

    def _determine_category(self, vehicle_name: str) -> RideCategory:
        name_lower = vehicle_name.lower().replace(" ", "")
        for key, category in self.CATEGORY_MAP.items():
            if key in name_lower:
                return category
        return RideCategory.ECONOMY
