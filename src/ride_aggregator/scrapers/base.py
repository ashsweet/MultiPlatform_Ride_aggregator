from abc import ABC, abstractmethod
from typing import Optional
from contextlib import asynccontextmanager
from playwright.async_api import async_playwright, Browser, BrowserContext, Page

from ride_aggregator.core.models import Location, RideOption, Provider
from ride_aggregator.core.config import BrowserConfig, ScraperConfig, get_config
from ride_aggregator.core.logging import get_logger

logger = get_logger(__name__)


class BaseScraper(ABC):
    provider: Provider
    base_url: str

    def __init__(
        self,
        browser_config: Optional[BrowserConfig] = None,
        scraper_config: Optional[ScraperConfig] = None,
    ):
        config = get_config()
        self._browser_config = browser_config or config.browser
        self._scraper_config = scraper_config or config.scraper
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None

    @asynccontextmanager
    async def _get_page(self):
        playwright = await async_playwright().start()
        try:
            browser = await playwright.chromium.launch(
                headless=self._browser_config.headless,
            )
            context = await browser.new_context(
                viewport={
                    "width": self._browser_config.viewport_width,
                    "height": self._browser_config.viewport_height,
                },
                user_agent=self._browser_config.user_agent,
            )
            page = await context.new_page()
            page.set_default_timeout(self._browser_config.timeout_ms)

            logger.debug("browser_page_created", provider=self.provider.value)
            yield page
        finally:
            await context.close()
            await browser.close()
            await playwright.stop()
            logger.debug("browser_closed", provider=self.provider.value)

    async def _navigate_to_page(self, page: Page, url: str) -> bool:
        try:
            await page.goto(url, wait_until="domcontentloaded")
            logger.debug("navigated_to_url", url=url, provider=self.provider.value)
            return True
        except Exception as e:
            logger.error("navigation_failed", url=url, error=str(e))
            return False

    async def _type_with_delay(self, page: Page, selector: str, text: str, delay: int = 50) -> bool:
        try:
            await page.wait_for_selector(selector, timeout=self._scraper_config.element_timeout_ms)
            await page.fill(selector, "")
            await page.type(selector, text, delay=delay)
            return True
        except Exception as e:
            logger.error("type_failed", selector=selector, error=str(e))
            return False

    async def _click_element(self, page: Page, selector: str) -> bool:
        try:
            await page.wait_for_selector(selector, timeout=self._scraper_config.element_timeout_ms)
            await page.click(selector)
            return True
        except Exception as e:
            logger.error("click_failed", selector=selector, error=str(e))
            return False

    async def _wait_for_content(self, page: Page, selector: str, timeout: Optional[int] = None) -> bool:
        try:
            await page.wait_for_selector(
                selector,
                timeout=timeout or self._scraper_config.page_load_timeout_ms,
            )
            return True
        except Exception as e:
            logger.warning("wait_for_content_timeout", selector=selector, error=str(e))
            return False

    async def _extract_text(self, page: Page, selector: str) -> Optional[str]:
        try:
            element = await page.query_selector(selector)
            if element:
                return await element.text_content()
            return None
        except Exception as e:
            logger.warning("extract_text_failed", selector=selector, error=str(e))
            return None

    async def _extract_all_text(self, page: Page, selector: str) -> list[str]:
        try:
            elements = await page.query_selector_all(selector)
            texts = []
            for el in elements:
                text = await el.text_content()
                if text:
                    texts.append(text.strip())
            return texts
        except Exception as e:
            logger.warning("extract_all_text_failed", selector=selector, error=str(e))
            return []

    def _parse_price(self, price_text: str) -> Optional[float]:
        if not price_text:
            return None
        import re
        cleaned = re.sub(r"[^\d.]", "", price_text)
        try:
            return float(cleaned)
        except ValueError:
            return None

    def _parse_eta(self, eta_text: str) -> int:
        if not eta_text:
            return 0
        import re
        match = re.search(r"(\d+)", eta_text)
        if match:
            return int(match.group(1))
        return 0

    @abstractmethod
    async def scrape_fares(
        self, pickup: Location, dropoff: Location
    ) -> list[RideOption]:
        pass

    async def scrape_with_retry(
        self, pickup: Location, dropoff: Location
    ) -> list[RideOption]:
        last_error: Optional[Exception] = None

        for attempt in range(self._scraper_config.max_retries):
            try:
                logger.info(
                    "scrape_attempt",
                    provider=self.provider.value,
                    attempt=attempt + 1,
                    max_retries=self._scraper_config.max_retries,
                )
                options = await self.scrape_fares(pickup, dropoff)
                if options:
                    logger.info(
                        "scrape_success",
                        provider=self.provider.value,
                        options_count=len(options),
                    )
                    return options
            except Exception as e:
                last_error = e
                logger.warning(
                    "scrape_attempt_failed",
                    provider=self.provider.value,
                    attempt=attempt + 1,
                    error=str(e),
                )
                if attempt < self._scraper_config.max_retries - 1:
                    import asyncio
                    await asyncio.sleep(self._scraper_config.retry_delay_seconds)

        logger.error(
            "scrape_all_retries_failed",
            provider=self.provider.value,
            last_error=str(last_error) if last_error else "unknown",
        )
        return []
