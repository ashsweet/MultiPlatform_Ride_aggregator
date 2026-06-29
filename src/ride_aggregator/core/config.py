import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv


@dataclass
class BrowserConfig:
    headless: bool = True
    timeout_ms: int = 30000
    viewport_width: int = 1280
    viewport_height: int = 720
    user_agent: str = (
        "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
    )


@dataclass
class ScraperConfig:
    max_retries: int = 3
    retry_delay_seconds: float = 2.0
    page_load_timeout_ms: int = 15000
    element_timeout_ms: int = 10000


@dataclass
class ProviderUrls:
    uber_estimate: str = "https://www.uber.com/in/en/price-estimate/"
    ola_estimate: str = "https://www.olacabs.com/"
    rapido_estimate: str = "https://www.rapido.bike/"
    indrive_estimate: str = "https://indrive.com/en/home/"


@dataclass
class DeepLinkTemplates:
    uber: str = "uber://?action=setPickup&pickup[latitude]={pickup_lat}&pickup[longitude]={pickup_lng}&pickup[formatted_address]={pickup_addr}&dropoff[latitude]={dropoff_lat}&dropoff[longitude]={dropoff_lng}&dropoff[formatted_address]={dropoff_addr}"
    ola: str = "olacabs://app/launch?lat={pickup_lat}&lng={pickup_lng}&drop_lat={dropoff_lat}&drop_lng={dropoff_lng}"
    rapido: str = "rapido://book?pickup_lat={pickup_lat}&pickup_lng={pickup_lng}&drop_lat={dropoff_lat}&drop_lng={dropoff_lng}"
    indrive: str = "indrive://ride?from_lat={pickup_lat}&from_lng={pickup_lng}&to_lat={dropoff_lat}&to_lng={dropoff_lng}"


@dataclass
class AppConfig:
    openai_api_key: str = ""
    google_maps_api_key: Optional[str] = None
    log_level: str = "INFO"
    browser: BrowserConfig = field(default_factory=BrowserConfig)
    scraper: ScraperConfig = field(default_factory=ScraperConfig)
    urls: ProviderUrls = field(default_factory=ProviderUrls)
    deep_links: DeepLinkTemplates = field(default_factory=DeepLinkTemplates)

    @classmethod
    def from_env(cls, env_path: Optional[Path] = None) -> "AppConfig":
        if env_path:
            load_dotenv(env_path)
        else:
            load_dotenv()

        browser_config = BrowserConfig(
            headless=os.getenv("HEADLESS_BROWSER", "true").lower() == "true",
            timeout_ms=int(os.getenv("REQUEST_TIMEOUT", "30")) * 1000,
        )

        scraper_config = ScraperConfig(
            max_retries=int(os.getenv("MAX_RETRIES", "3")),
        )

        return cls(
            openai_api_key=os.getenv("OPENAI_API_KEY", ""),
            google_maps_api_key=os.getenv("GOOGLE_MAPS_API_KEY"),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            browser=browser_config,
            scraper=scraper_config,
        )


_config: Optional[AppConfig] = None


def get_config() -> AppConfig:
    global _config
    if _config is None:
        _config = AppConfig.from_env()
    return _config


def set_config(config: AppConfig) -> None:
    global _config
    _config = config
