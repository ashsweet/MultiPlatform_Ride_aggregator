from typing import TypedDict, Optional, Annotated
from operator import add

from langgraph.graph import StateGraph, END

from ride_aggregator.core.models import (
    RideRequest,
    RideOption,
    RankedOption,
    AgentDecision,
    Location,
    NegotiationResult,
)
from ride_aggregator.nodes.geolocation import geolocation_node
from ride_aggregator.nodes.scraper import parallel_scrape_node
from ride_aggregator.nodes.negotiation import negotiation_node
from ride_aggregator.nodes.decision import decision_node
from ride_aggregator.nodes.notification import notification_node
from ride_aggregator.core.logging import get_logger, configure_logging
from ride_aggregator.core.config import get_config

logger = get_logger(__name__)


class AgentGraphState(TypedDict, total=False):
    request: RideRequest
    pickup_location: Location
    dropoff_location: Location
    ride_options: list[RideOption]
    ranked_options: list[RankedOption]
    decision: Optional[AgentDecision]
    negotiation_result: Optional[NegotiationResult]
    notification_sent: bool
    errors: Annotated[list[str], add]
    current_step: str


def should_continue_after_geolocation(state: AgentGraphState) -> str:
    if state.get("current_step") == "geolocation_failed":
        return "end"
    return "scrape"


def should_continue_after_scrape(state: AgentGraphState) -> str:
    if state.get("current_step") == "scrape_failed":
        return "end"
    if not state.get("ride_options"):
        return "end"
    return "negotiate"


def should_continue_after_negotiation(state: AgentGraphState) -> str:
    return "decide"


def should_continue_after_decision(state: AgentGraphState) -> str:
    if state.get("current_step") == "decision_failed":
        return "end"
    return "notify"


class RideAggregatorAgent:
    def __init__(self):
        config = get_config()
        configure_logging(config.log_level)
        self._graph = self._build_graph()
        self._compiled = self._graph.compile()

    def _build_graph(self) -> StateGraph:
        graph = StateGraph(AgentGraphState)

        graph.add_node("geolocation", geolocation_node)
        graph.add_node("scrape", parallel_scrape_node)
        graph.add_node("negotiate", negotiation_node)
        graph.add_node("decide", decision_node)
        graph.add_node("notify", notification_node)

        graph.set_entry_point("geolocation")

        graph.add_conditional_edges(
            "geolocation",
            should_continue_after_geolocation,
            {
                "scrape": "scrape",
                "end": END,
            },
        )

        graph.add_conditional_edges(
            "scrape",
            should_continue_after_scrape,
            {
                "negotiate": "negotiate",
                "end": END,
            },
        )

        graph.add_conditional_edges(
            "negotiate",
            should_continue_after_negotiation,
            {
                "decide": "decide",
            },
        )

        graph.add_conditional_edges(
            "decide",
            should_continue_after_decision,
            {
                "notify": "notify",
                "end": END,
            },
        )

        graph.add_edge("notify", END)

        return graph

    def run(self, request: RideRequest) -> AgentGraphState:
        logger.info(
            "agent_run_started",
            request_id=request.request_id,
            pickup=request.pickup.address,
            dropoff=request.dropoff.address,
        )

        initial_state: AgentGraphState = {
            "request": request,
            "pickup_location": request.pickup,
            "dropoff_location": request.dropoff,
            "ride_options": [],
            "ranked_options": [],
            "decision": None,
            "negotiation_result": None,
            "notification_sent": False,
            "errors": [],
            "current_step": "init",
        }

        final_state = self._compiled.invoke(initial_state)

        logger.info(
            "agent_run_completed",
            request_id=request.request_id,
            final_step=final_state.get("current_step"),
            errors_count=len(final_state.get("errors", [])),
        )

        return final_state

    def get_graph_image(self) -> bytes:
        try:
            return self._compiled.get_graph().draw_mermaid_png()
        except Exception as e:
            logger.warning("graph_image_generation_failed", error=str(e))
            return b""
