import os
import sys
from pathlib import Path
from typing import Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from ride_aggregator.core.models import (
    RideRequest,
    Location,
    UserPreferences,
    Priority,
    Provider,
)
from ride_aggregator.core.async_agent import AsyncRideAggregatorAgent
from ride_aggregator.nlp.parser import RequestParser
from ride_aggregator.core.config import get_config
from ride_aggregator.core.logging import configure_logging, get_logger

logger = get_logger(__name__)

STATIC_DIR = Path(__file__).parent / "static"
TEMPLATES_DIR = Path(__file__).parent / "templates"


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = get_config()
    configure_logging(config.log_level)
    logger.info("server_starting")
    yield
    logger.info("server_stopping")


app = FastAPI(
    title="Ride Aggregator",
    description="Multi-platform ride booking aggregator",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


class NaturalLanguageRequest(BaseModel):
    query: str


class StructuredRequest(BaseModel):
    pickup: str
    dropoff: str
    priority: str = "balanced"
    max_price: Optional[float] = None
    excluded_providers: list[str] = []


class RideOptionResponse(BaseModel):
    provider: str
    vehicle_type: str
    price: float
    currency: str
    eta_minutes: int
    score: float
    reasons: list[str]
    deep_link: str
    is_negotiated: bool = False


class SearchResponse(BaseModel):
    success: bool
    pickup: str
    dropoff: str
    recommended: Optional[RideOptionResponse] = None
    alternatives: list[RideOptionResponse] = []
    all_options: list[RideOptionResponse] = []
    negotiation_savings: Optional[float] = None
    error: Optional[str] = None


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse(request=request, name="index.html")


@app.post("/api/search/natural", response_model=SearchResponse)
async def search_natural_language(req: NaturalLanguageRequest):
    try:
        parser = RequestParser(use_llm=True)
        ride_request = parser.parse(req.query)
        return await _process_request(ride_request)
    except Exception as e:
        logger.error("search_natural_error", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/search/structured", response_model=SearchResponse)
async def search_structured(req: StructuredRequest):
    try:
        priority_map = {
            "speed": Priority.SPEED,
            "cost": Priority.COST,
            "balanced": Priority.BALANCED,
        }
        provider_map = {
            "uber": Provider.UBER,
            "ola": Provider.OLA,
            "rapido": Provider.RAPIDO,
            "indrive": Provider.INDRIVE,
        }

        excluded = [provider_map[p] for p in req.excluded_providers if p in provider_map]

        ride_request = RideRequest(
            pickup=Location(address=req.pickup),
            dropoff=Location(address=req.dropoff),
            preferences=UserPreferences(
                priority=priority_map.get(req.priority, Priority.BALANCED),
                max_price=req.max_price,
                excluded_providers=excluded,
            ),
        )

        return await _process_request(ride_request)
    except Exception as e:
        logger.error("search_structured_error", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))


async def _process_request(ride_request: RideRequest) -> SearchResponse:
    agent = AsyncRideAggregatorAgent()
    result = await agent.run(ride_request)

    if result.get("errors") and not result.get("decision"):
        return SearchResponse(
            success=False,
            pickup=ride_request.pickup.address,
            dropoff=ride_request.dropoff.address,
            error="; ".join(result["errors"]),
        )

    decision = result.get("decision")
    ranked_options = result.get("ranked_options", [])
    negotiation = result.get("negotiation_result")

    all_options = []
    for ranked in ranked_options:
        opt = ranked.option
        pickup = result.get("pickup_location")
        dropoff = result.get("dropoff_location")

        from ride_aggregator.services.decision import DecisionService
        ds = DecisionService()
        deep_link = ds.generate_deep_link(opt.provider, pickup, dropoff) if pickup and dropoff else ""

        is_negotiated = opt.raw_data.get("negotiated", False)

        all_options.append(RideOptionResponse(
            provider=opt.provider.value,
            vehicle_type=opt.vehicle_type,
            price=opt.effective_price,
            currency=opt.currency,
            eta_minutes=opt.eta_minutes,
            score=ranked.score,
            reasons=ranked.reasons,
            deep_link=deep_link,
            is_negotiated=is_negotiated,
        ))

    recommended = all_options[0] if all_options else None
    alternatives = all_options[1:4] if len(all_options) > 1 else []

    savings = None
    if negotiation and negotiation.accepted and negotiation.final_price:
        savings = round(negotiation.initial_price - negotiation.final_price, 0)

    return SearchResponse(
        success=True,
        pickup=ride_request.pickup.address,
        dropoff=ride_request.dropoff.address,
        recommended=recommended,
        alternatives=alternatives,
        all_options=all_options,
        negotiation_savings=savings,
    )


@app.get("/api/health")
async def health():
    return {"status": "healthy"}


def main():
    import uvicorn
    
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    
    print(f"\nStarting Ride Aggregator Server at http://{host}:{port}")
    print(f"Open http://localhost:{port} in your browser\n")
    
    uvicorn.run(
        "ride_aggregator.web.server:app",
        host=host,
        port=port,
        reload=True,
    )


if __name__ == "__main__":
    main()
