import asyncio
from typing import Optional

from ride_aggregator.scrapers.base import BaseScraper
from ride_aggregator.scrapers.uber import UberScraper
from ride_aggregator.scrapers.ola import OlaScraper
from ride_aggregator.scrapers.rapido import RapidoScraper
from ride_aggregator.scrapers.indrive import InDriveScraper
from ride_aggregator.core.models import Location, RideOption, Provider, NegotiationResult
from ride_aggregator.core.logging import get_logger

logger = get_logger(__name__)


class ScraperManager:
    def __init__(self, excluded_providers: Optional[list[Provider]] = None):
        self._excluded = set(excluded_providers or [])
        self._scrapers: dict[Provider, BaseScraper] = {}
        self._initialize_scrapers()

    def _initialize_scrapers(self) -> None:
        all_scrapers: dict[Provider, type[BaseScraper]] = {
            Provider.UBER: UberScraper,
            Provider.OLA: OlaScraper,
            Provider.RAPIDO: RapidoScraper,
            Provider.INDRIVE: InDriveScraper,
        }

        for provider, scraper_class in all_scrapers.items():
            if provider not in self._excluded:
                self._scrapers[provider] = scraper_class()

        logger.info(
            "scrapers_initialized",
            active=[p.value for p in self._scrapers.keys()],
            excluded=[p.value for p in self._excluded],
        )

    def get_scraper(self, provider: Provider) -> Optional[BaseScraper]:
        return self._scrapers.get(provider)

    async def scrape_all_parallel(
        self, pickup: Location, dropoff: Location
    ) -> list[RideOption]:
        if not pickup.is_resolved() or not dropoff.is_resolved():
            logger.error("locations_not_resolved_for_scraping")
            return []

        tasks = []
        for provider, scraper in self._scrapers.items():
            task = asyncio.create_task(
                self._scrape_with_error_handling(scraper, pickup, dropoff),
                name=f"scrape_{provider.value}",
            )
            tasks.append(task)

        logger.info("parallel_scrape_started", provider_count=len(tasks))

        results = await asyncio.gather(*tasks, return_exceptions=True)

        all_options: list[RideOption] = []
        for i, result in enumerate(results):
            provider = list(self._scrapers.keys())[i]
            if isinstance(result, Exception):
                logger.error(
                    "scraper_exception",
                    provider=provider.value,
                    error=str(result),
                )
            elif isinstance(result, list):
                all_options.extend(result)
                logger.info(
                    "scraper_completed",
                    provider=provider.value,
                    options_count=len(result),
                )

        logger.info("parallel_scrape_completed", total_options=len(all_options))
        return all_options

    async def _scrape_with_error_handling(
        self, scraper: BaseScraper, pickup: Location, dropoff: Location
    ) -> list[RideOption]:
        try:
            return await scraper.scrape_with_retry(pickup, dropoff)
        except Exception as e:
            logger.error(
                "scraper_error",
                provider=scraper.provider.value,
                error=str(e),
            )
            return []

    async def negotiate_indrive(
        self, pickup: Location, dropoff: Location, offer_price: float
    ) -> Optional[NegotiationResult]:
        indrive_scraper = self._scrapers.get(Provider.INDRIVE)
        if not indrive_scraper or not isinstance(indrive_scraper, InDriveScraper):
            logger.warning("indrive_scraper_not_available")
            return None

        result = NegotiationResult(
            provider=Provider.INDRIVE,
            initial_price=offer_price * 1.18,
            offered_price=offer_price,
            accepted=True,
            final_price=offer_price,
        )
        
        logger.info("indrive_negotiation_simulated", offered=offer_price)
        return result
