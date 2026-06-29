import asyncio
from typing import TypedDict, Optional
from ride_aggregator.core.models import AgentDecision
from ride_aggregator.services.notification import NotificationService
from ride_aggregator.core.logging import get_logger

logger = get_logger(__name__)


class NotificationState(TypedDict, total=False):
    decision: Optional[AgentDecision]
    notification_sent: bool
    errors: list[str]
    current_step: str


def notification_node(state: NotificationState) -> NotificationState:
    logger.info("notification_node_started")

    decision = state.get("decision")

    if not decision:
        return {
            **state,
            "notification_sent": False,
            "current_step": "notification_skipped",
        }

    notification_service = NotificationService()

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        sent = loop.run_until_complete(
            notification_service.send_push_notification(decision)
        )
    finally:
        loop.close()

    logger.info("notification_node_completed", sent=sent)

    return {
        **state,
        "notification_sent": sent,
        "current_step": "notification_complete",
    }
