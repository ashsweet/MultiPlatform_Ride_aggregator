from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
from datetime import datetime


class Provider(str, Enum):
    UBER = "uber"
    OLA = "ola"
    RAPIDO = "rapido"
    INDRIVE = "indrive"


class Priority(str, Enum):
    SPEED = "speed"
    COST = "cost"
    BALANCED = "balanced"


class RideCategory(str, Enum):
    ECONOMY = "economy"
    PREMIUM = "premium"
    SUV = "suv"
    BIKE = "bike"
    AUTO = "auto"


@dataclass
class Location:
    address: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    resolved: bool = False

    def is_resolved(self) -> bool:
        return self.latitude is not None and self.longitude is not None


@dataclass
class UserPreferences:
    priority: Priority = Priority.BALANCED
    max_price: Optional[float] = None
    max_wait_time_minutes: Optional[int] = None
    preferred_categories: list[RideCategory] = field(default_factory=lambda: [RideCategory.ECONOMY])
    excluded_providers: list[Provider] = field(default_factory=list)


@dataclass
class RideRequest:
    pickup: Location
    dropoff: Location
    preferences: UserPreferences
    request_time: datetime = field(default_factory=datetime.now)
    request_id: str = ""

    def __post_init__(self) -> None:
        if not self.request_id:
            self.request_id = f"req_{int(self.request_time.timestamp() * 1000)}"


@dataclass
class RideOption:
    provider: Provider
    category: RideCategory
    price: float
    currency: str = "INR"
    eta_minutes: int = 0
    surge_multiplier: float = 1.0
    vehicle_type: str = ""
    deep_link: str = ""
    scraped_at: datetime = field(default_factory=datetime.now)
    raw_data: dict = field(default_factory=dict)

    @property
    def effective_price(self) -> float:
        return self.price * self.surge_multiplier


@dataclass
class NegotiationResult:
    provider: Provider
    initial_price: float
    offered_price: float
    accepted: bool
    final_price: Optional[float] = None


@dataclass
class RankedOption:
    option: RideOption
    score: float
    reasons: list[str] = field(default_factory=list)


@dataclass
class AgentDecision:
    recommended: RankedOption
    alternatives: list[RankedOption]
    negotiation_result: Optional[NegotiationResult] = None
    explanation: str = ""
    deep_link: str = ""


@dataclass
class AgentState:
    request: Optional[RideRequest] = None
    pickup_location: Optional[Location] = None
    dropoff_location: Optional[Location] = None
    ride_options: list[RideOption] = field(default_factory=list)
    ranked_options: list[RankedOption] = field(default_factory=list)
    decision: Optional[AgentDecision] = None
    errors: list[str] = field(default_factory=list)
    current_step: str = "init"
