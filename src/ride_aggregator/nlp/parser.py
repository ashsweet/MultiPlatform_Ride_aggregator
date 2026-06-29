import os
import re
from typing import Optional, Tuple
from pydantic import BaseModel, Field

from ride_aggregator.core.models import (
    RideRequest,
    Location,
    UserPreferences,
    Priority,
    RideCategory,
    Provider,
)
from ride_aggregator.core.config import get_config
from ride_aggregator.core.logging import get_logger

logger = get_logger(__name__)


class ParsedRideRequest(BaseModel):
    pickup_address: str = Field(description="The pickup location address")
    dropoff_address: str = Field(description="The drop-off/destination address")
    priority: str = Field(default="balanced", description="Priority: speed, cost, or balanced")
    max_price: Optional[float] = Field(default=None, description="Maximum price budget in INR")
    max_wait_time: Optional[int] = Field(default=None, description="Maximum wait time in minutes")
    preferred_categories: list[str] = Field(default_factory=list, description="Preferred ride categories")
    excluded_providers: list[str] = Field(default_factory=list, description="Providers to exclude")


SYSTEM_PROMPT = """You are a ride request parser. Extract ride booking details from natural language.

Extract:
- pickup_address: The starting location (look for "from", "at", "pickup", or starting point)
- dropoff_address: The destination (look for "to", "drop", "destination", "going to")
- priority: "speed" if user wants fastest, "cost" if cheapest is mentioned, otherwise "balanced"
- max_price: Budget limit in INR if mentioned (extract the number only)
- max_wait_time: Maximum acceptable wait in minutes if mentioned
- preferred_categories: List of preferred ride types (economy, premium, suv, bike, auto)
- excluded_providers: List of providers to avoid (uber, ola, rapido, indrive)

Common patterns:
- "under 400" or "keep it under 400" means max_price: 400
- "prioritize speed" or "fastest" means priority: "speed"
- "cheapest" or "lowest price" means priority: "cost"
- "no bikes" or "exclude rapido" means excluded_providers

Return a JSON object with these fields."""


def _get_llm():
    provider = os.getenv("LLM_PROVIDER", "regex").lower()

    if provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY")
        if api_key:
            try:
                from langchain_openai import ChatOpenAI
                return ChatOpenAI(
                    model="gpt-4o-mini",
                    api_key=api_key,
                    temperature=0,
                )
            except ImportError:
                logger.warning("langchain-openai not installed, falling back to regex")
                return None
        return None

    elif provider == "ollama":
        try:
            from langchain_ollama import ChatOllama
            model = os.getenv("OLLAMA_MODEL", "llama3.2")
            base_url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
            return ChatOllama(
                model=model,
                base_url=base_url,
                temperature=0,
            )
        except ImportError:
            logger.warning("langchain-ollama not installed, falling back to regex")
            return None
        except Exception as e:
            logger.warning("ollama_connection_failed", error=str(e))
            return None

    return None


class RequestParser:
    USER_PROMPT_TEMPLATE = """Parse this ride request:
"{user_input}"

Return valid JSON with pickup_address, dropoff_address, priority, max_price, max_wait_time, preferred_categories, excluded_providers."""

    def __init__(self, use_llm: bool = True):
        self._use_llm = use_llm
        self._llm = None

        if use_llm:
            self._llm = _get_llm()
            if not self._llm:
                logger.info("no_llm_available_using_regex_parser")
                self._use_llm = False

    def parse(self, user_input: str) -> RideRequest:
        logger.info("parsing_user_input", input_length=len(user_input))

        if self._use_llm and self._llm:
            return self._parse_with_llm(user_input)
        return self._parse_with_regex(user_input)

    def _parse_with_llm(self, user_input: str) -> RideRequest:
        from langchain_core.prompts import ChatPromptTemplate
        from langchain_core.output_parsers import JsonOutputParser

        prompt = ChatPromptTemplate.from_messages([
            ("system", SYSTEM_PROMPT),
            ("user", self.USER_PROMPT_TEMPLATE),
        ])

        parser = JsonOutputParser(pydantic_object=ParsedRideRequest)
        chain = prompt | self._llm | parser

        try:
            result = chain.invoke({"user_input": user_input})
            logger.debug("llm_parse_result", result=result)

            parsed = ParsedRideRequest(**result)
            return self._create_ride_request(parsed)
        except Exception as e:
            logger.warning("llm_parse_failed_falling_back", error=str(e))
            return self._parse_with_regex(user_input)

    def _parse_with_regex(self, user_input: str) -> RideRequest:
        pickup, dropoff = self._extract_locations(user_input)
        priority = self._extract_priority(user_input)
        max_price = self._extract_max_price(user_input)
        max_wait = self._extract_max_wait(user_input)
        categories = self._extract_categories(user_input)
        excluded = self._extract_excluded_providers(user_input)

        parsed = ParsedRideRequest(
            pickup_address=pickup,
            dropoff_address=dropoff,
            priority=priority,
            max_price=max_price,
            max_wait_time=max_wait,
            preferred_categories=categories,
            excluded_providers=excluded,
        )

        return self._create_ride_request(parsed)

    def _extract_locations(self, text: str) -> Tuple[str, str]:
        text_lower = text.lower()
        original_text = text

        noise_words = [
            r"get me a ride",
            r"book a (?:ride|cab|taxi)",
            r"i need a (?:ride|cab|taxi)",
            r"i want to go",
            r"take me",
            r"please",
        ]

        for noise in noise_words:
            text_lower = re.sub(noise, "", text_lower, flags=re.IGNORECASE)

        from_to_match = re.search(
            r"from\s+(.+?)\s+to\s+(.+?)(?:\.|,|$|\s+(?:prioritize|keep|under|cheapest|fastest|budget|max))",
            text_lower,
            re.IGNORECASE,
        )
        if from_to_match:
            return from_to_match.group(1).strip(), from_to_match.group(2).strip()

        to_match = re.search(
            r"to\s+(?:the\s+)?(.+?)(?:\.|,|$|\s+(?:prioritize|keep|under|cheapest|fastest|budget|max))",
            text_lower,
        )
        from_match = re.search(
            r"(?:from|at|pickup(?:\s+at)?)\s+(.+?)\s+(?:to\s+|drop|going)",
            text_lower,
        )

        pickup = ""
        dropoff = ""

        if from_match:
            pickup = from_match.group(1).strip()
        if to_match:
            dropoff = to_match.group(1).strip()

        if not pickup or not dropoff:
            if " to " in text_lower:
                parts = text_lower.split(" to ", 1)
                if len(parts) == 2:
                    if not pickup:
                        pickup = parts[0].strip()
                        pickup = re.sub(r"^.*?(?:from|at)\s+", "", pickup).strip()
                    if not dropoff:
                        dropoff = parts[1].strip()
                        dropoff = re.sub(
                            r"\s*(?:prioritize|keep|under|cheapest|fastest|budget|max).*$",
                            "",
                            dropoff,
                        ).strip()

        pickup = re.sub(r"[.!?,;]$", "", pickup).strip()
        dropoff = re.sub(r"[.!?,;]$", "", dropoff).strip()

        pickup = pickup.title() if pickup else "Current Location"
        dropoff = dropoff.title() if dropoff else "Destination"

        return pickup, dropoff

    def _extract_priority(self, text: str) -> str:
        text_lower = text.lower()

        speed_keywords = [
            "prioritize speed",
            "fastest",
            "quick",
            "asap",
            "urgent",
            "hurry",
            "immediately",
            "right now",
            "as fast as",
        ]
        cost_keywords = [
            "cheapest",
            "lowest price",
            "budget",
            "cheap",
            "save money",
            "economical",
            "affordable",
            "low cost",
        ]

        if any(kw in text_lower for kw in speed_keywords):
            return "speed"
        if any(kw in text_lower for kw in cost_keywords):
            return "cost"

        return "balanced"

    def _extract_max_price(self, text: str) -> Optional[float]:
        patterns = [
            r"under\s*(?:rs\.?|inr|₹)?\s*(\d+)",
            r"keep\s+it\s+under\s*(?:rs\.?|inr|₹)?\s*(\d+)",
            r"below\s*(?:rs\.?|inr|₹)?\s*(\d+)",
            r"(?:rs\.?|inr|₹)\s*(\d+)",
            r"(\d+)\s*(?:rs|rupees|inr)",
            r"budget\s*(?:of|is|:)?\s*(?:rs\.?|inr|₹)?\s*(\d+)",
            r"max(?:imum)?\s*(?:price|budget|fare)?\s*(?:rs\.?|inr|₹)?\s*(\d+)",
            r"not\s+(?:more|over)\s+(?:than\s+)?(?:rs\.?|inr|₹)?\s*(\d+)",
        ]

        for pattern in patterns:
            match = re.search(pattern, text.lower())
            if match:
                return float(match.group(1))

        return None

    def _extract_max_wait(self, text: str) -> Optional[int]:
        patterns = [
            r"(\d+)\s*min(?:ute)?s?\s*(?:max|wait|eta)",
            r"wait\s*(?:max|upto|up to|less than)?\s*(\d+)\s*min",
            r"within\s*(\d+)\s*min",
            r"eta\s*(?:under|less than|max)?\s*(\d+)",
        ]

        for pattern in patterns:
            match = re.search(pattern, text.lower())
            if match:
                return int(match.group(1))

        return None

    def _extract_categories(self, text: str) -> list[str]:
        text_lower = text.lower()
        categories = []

        category_keywords = {
            "bike": ["bike", "two wheeler", "2 wheeler", "moto"],
            "auto": ["auto", "autorickshaw", "rickshaw", "tuk tuk"],
            "premium": ["premium", "comfort", "luxury", "executive"],
            "suv": ["suv", "xl", "large"],
            "economy": ["economy", "basic", "mini", "budget", "cheap"],
        }

        for category, keywords in category_keywords.items():
            if any(kw in text_lower for kw in keywords):
                categories.append(category)

        return categories or ["economy"]

    def _extract_excluded_providers(self, text: str) -> list[str]:
        text_lower = text.lower()
        excluded = []

        patterns = [
            r"(?:no|exclude|avoid|skip|without|don'?t use)\s+(uber|ola|rapido|indrive)",
            r"(uber|ola|rapido|indrive)\s+(?:excluded|avoided|not)",
            r"(?:except|but not)\s+(uber|ola|rapido|indrive)",
        ]

        for pattern in patterns:
            matches = re.findall(pattern, text_lower)
            excluded.extend(matches)

        return list(set(excluded))

    def _create_ride_request(self, parsed: ParsedRideRequest) -> RideRequest:
        priority_map = {
            "speed": Priority.SPEED,
            "cost": Priority.COST,
            "balanced": Priority.BALANCED,
        }

        category_map = {
            "economy": RideCategory.ECONOMY,
            "premium": RideCategory.PREMIUM,
            "suv": RideCategory.SUV,
            "bike": RideCategory.BIKE,
            "auto": RideCategory.AUTO,
        }

        provider_map = {
            "uber": Provider.UBER,
            "ola": Provider.OLA,
            "rapido": Provider.RAPIDO,
            "indrive": Provider.INDRIVE,
        }

        preferences = UserPreferences(
            priority=priority_map.get(parsed.priority, Priority.BALANCED),
            max_price=parsed.max_price,
            max_wait_time_minutes=parsed.max_wait_time,
            preferred_categories=[
                category_map[c] for c in parsed.preferred_categories
                if c in category_map
            ] or [RideCategory.ECONOMY],
            excluded_providers=[
                provider_map[p] for p in parsed.excluded_providers
                if p in provider_map
            ],
        )

        return RideRequest(
            pickup=Location(address=parsed.pickup_address),
            dropoff=Location(address=parsed.dropoff_address),
            preferences=preferences,
        )
