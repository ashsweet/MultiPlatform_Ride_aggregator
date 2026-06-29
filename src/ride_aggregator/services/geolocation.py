from typing import Optional, Tuple
from geopy.geocoders import Nominatim
from geopy.exc import GeocoderTimedOut, GeocoderServiceError
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from ride_aggregator.core.models import Location
from ride_aggregator.core.logging import get_logger

logger = get_logger(__name__)

KNOWN_LOCATIONS = {
    "airport": (28.5562, 77.1000),
    "igi airport": (28.5562, 77.1000),
    "indira gandhi airport": (28.5562, 77.1000),
    "delhi airport": (28.5562, 77.1000),
    "connaught place": (28.6315, 77.2167),
    "cp": (28.6315, 77.2167),
    "rajiv chowk": (28.6328, 77.2197),
    "india gate": (28.6129, 77.2295),
    "red fort": (28.6562, 77.2410),
    "qutub minar": (28.5245, 77.1855),
    "lotus temple": (28.5535, 77.2588),
    "akshardham": (28.6127, 77.2773),
    "nehru place": (28.5491, 77.2533),
    "saket": (28.5244, 77.2090),
    "karol bagh": (28.6514, 77.1907),
    "lajpat nagar": (28.5677, 77.2433),
    "hauz khas": (28.5494, 77.2001),
    "greater kailash": (28.5355, 77.2344),
    "south extension": (28.5693, 77.2227),
    "green park": (28.5596, 77.2066),
    "malviya nagar": (28.5285, 77.2066),
    "vasant kunj": (28.5197, 77.1562),
    "dwarka": (28.5921, 77.0460),
    "janakpuri": (28.6219, 77.0878),
    "rohini": (28.7495, 77.0565),
    "pitampura": (28.7041, 77.1391),
    "cyber hub": (28.4949, 77.0896),
    "cyber city": (28.4949, 77.0896),
    "gurugram": (28.4595, 77.0266),
    "gurgaon": (28.4595, 77.0266),
    "huda city centre": (28.4594, 77.0725),
    "mg road gurgaon": (28.4799, 77.0803),
    "sector 14 gurgaon": (28.4683, 77.0387),
    "noida": (28.5355, 77.3910),
    "sector 18 noida": (28.5707, 77.3219),
    "electronic city": (12.8399, 77.6770),
    "whitefield": (12.9698, 77.7500),
    "koramangala": (12.9352, 77.6245),
    "indiranagar": (12.9784, 77.6408),
    "mg road bangalore": (12.9756, 77.6062),
    "brigade road": (12.9716, 77.6074),
    "jayanagar": (12.9299, 77.5826),
    "btm layout": (12.9166, 77.6101),
    "hsr layout": (12.9081, 77.6476),
    "marathahalli": (12.9591, 77.7009),
    "andheri": (19.1136, 72.8697),
    "bandra": (19.0596, 72.8295),
    "juhu": (19.0883, 72.8261),
    "lower parel": (18.9984, 72.8311),
    "worli": (19.0176, 72.8152),
    "powai": (19.1176, 72.9060),
    "thane": (19.2183, 72.9781),
    "navi mumbai": (19.0330, 73.0297),
}


class GeolocationService:
    def __init__(self, google_api_key: Optional[str] = None):
        self._nominatim = Nominatim(user_agent="ride-aggregator/1.0", timeout=10)

    def _lookup_known_location(self, address: str) -> Optional[Tuple[float, float]]:
        addr_lower = address.lower().strip()
        
        if addr_lower in KNOWN_LOCATIONS:
            return KNOWN_LOCATIONS[addr_lower]
        
        for name, coords in KNOWN_LOCATIONS.items():
            if name in addr_lower or addr_lower in name:
                return coords
        
        return None

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        retry=retry_if_exception_type((GeocoderTimedOut, GeocoderServiceError)),
    )
    def _geocode_nominatim(self, address: str) -> Optional[Tuple[float, float]]:
        search_address = address
        if "india" not in address.lower() and "bangalore" not in address.lower() and "mumbai" not in address.lower():
            search_address = f"{address}, India"
        
        location = self._nominatim.geocode(search_address)
        if location:
            return (location.latitude, location.longitude)
        return None

    def resolve_location(self, location: Location) -> Location:
        if location.is_resolved():
            logger.info("location_already_resolved", address=location.address)
            return location

        logger.info("resolving_location", address=location.address)

        coords = self._lookup_known_location(location.address)
        if coords:
            location.latitude = coords[0]
            location.longitude = coords[1]
            location.resolved = True
            logger.info("location_resolved_from_cache", address=location.address, lat=coords[0], lng=coords[1])
            return location

        try:
            coords = self._geocode_nominatim(location.address)
            if coords:
                location.latitude = coords[0]
                location.longitude = coords[1]
                location.resolved = True
                logger.info("location_resolved_nominatim", address=location.address, lat=coords[0], lng=coords[1])
                return location
        except Exception as e:
            logger.warning("nominatim_geocode_failed", address=location.address, error=str(e))

        logger.warning("location_resolution_failed_using_default", address=location.address)
        location.latitude = 28.6139
        location.longitude = 77.2090
        location.resolved = True
        return location

    def resolve_locations(self, pickup: Location, dropoff: Location) -> Tuple[Location, Location]:
        pickup = self.resolve_location(pickup)
        dropoff = self.resolve_location(dropoff)
        return pickup, dropoff
