import re
from typing import Optional
from ride_aggregator.scrapers.base import BaseScraper
from ride_aggregator.core.models import Location, RideOption, Provider, RideCategory
from ride_aggregator.core.config import get_config
from ride_aggregator.core.logging import get_logger

logger = get_logger(__name__)


class OlaScraper(BaseScraper):
    provider = Provider.OLA

    CATEGORY_MAP = {
        "mini": RideCategory.ECONOMY,
        "micro": RideCategory.ECONOMY,
        "prime": RideCategory.PREMIUM,
        "prime sedan": RideCategory.PREMIUM,
        "sedan": RideCategory.PREMIUM,
        "suv": RideCategory.SUV,
        "prime suv": RideCategory.SUV,
        "auto": RideCategory.AUTO,
        "bike": RideCategory.BIKE,
    }

    def __init__(self):
        super().__init__()
        self.base_url = "https://www.olacabs.com/"

    async def scrape_fares(self, pickup: Location, dropoff: Location) -> list[RideOption]:
        options: list[RideOption] = []

        async with self._get_page() as page:
            try:
                await page.goto(self.base_url, wait_until="networkidle", timeout=20000)
            except Exception as e:
                logger.warning("ola_page_load_timeout", error=str(e))
                return self._generate_estimated_fares(pickup, dropoff)

            await page.wait_for_timeout(2000)

            try:
                close_btns = await page.query_selector_all('[class*="close"], [aria-label*="close"]')
                for btn in close_btns[:2]:
                    try:
                        await btn.click()
                        await page.wait_for_timeout(300)
                    except Exception:
                        pass
            except Exception:
                pass

            input_selectors = [
                'input[placeholder*="pickup"]',
                'input[placeholder*="Pickup"]',
                'input[placeholder*="Pick"]',
                'input[id*="pickup"]',
                'input[name*="pickup"]',
                'input[class*="pickup"]',
                'input:first-of-type',
            ]

            input_found = False
            for selector in input_selectors:
                try:
                    el = await page.query_selector(selector)
                    if el:
                        await el.click()
                        await page.wait_for_timeout(500)
                        await page.keyboard.type(pickup.address, delay=50)
                        input_found = True
                        logger.debug("ola_pickup_entered", selector=selector)
                        break
                except Exception:
                    continue

            if not input_found:
                logger.warning("ola_pickup_input_not_found")
                return self._generate_estimated_fares(pickup, dropoff)

            await page.wait_for_timeout(2000)
            await page.keyboard.press("ArrowDown")
            await page.keyboard.press("Enter")
            await page.wait_for_timeout(1500)

            dropoff_selectors = [
                'input[placeholder*="drop"]',
                'input[placeholder*="Drop"]',
                'input[placeholder*="destination"]',
                'input[placeholder*="Destination"]',
                'input[id*="drop"]',
                'input[name*="drop"]',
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
        ]

        vehicle_types = ["Mini", "Prime Sedan", "Prime SUV", "Auto", "Bike"]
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
            vehicle = vehicle_types[i] if i < len(vehicle_types) else f"Ola {i+1}"
            category = self._determine_category(vehicle)
            options.append(
                RideOption(
                    provider=self.provider,
                    category=category,
                    price=price,
                    eta_minutes=2 + i * 2,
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
            "Mini": (40, 10),
            "Prime Sedan": (70, 14),
            "Prime SUV": (90, 18),
            "Auto": (25, 9),
            "Bike": (15, 5),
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
                    eta_minutes=2 + len(options) * 2,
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
        return RideCategory.ECONOMY
