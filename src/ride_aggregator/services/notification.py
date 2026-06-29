import os
from typing import Optional
import httpx
from ride_aggregator.core.models import AgentDecision
from ride_aggregator.core.logging import get_logger

logger = get_logger(__name__)


class NotificationService:
    def __init__(self, webhook_url: Optional[str] = None):
        self._webhook_url = webhook_url or os.getenv("NOTIFICATION_WEBHOOK_URL")

    def format_notification(self, decision: AgentDecision) -> dict:
        opt = decision.recommended.option
        return {
            "title": f"{opt.provider.value.title()} - Best Option",
            "body": (
                f"{opt.provider.value.title()} is {'fastest' if opt.eta_minutes <= 5 else 'recommended'} "
                f"({opt.eta_minutes} mins, {opt.currency} {opt.effective_price}). "
                f"Click to book."
            ),
            "deep_link": decision.deep_link,
            "data": {
                "provider": opt.provider.value,
                "price": opt.effective_price,
                "currency": opt.currency,
                "eta_minutes": opt.eta_minutes,
                "vehicle_type": opt.vehicle_type,
            },
        }

    async def send_push_notification(self, decision: AgentDecision) -> bool:
        notification = self.format_notification(decision)

        if not self._webhook_url:
            self._print_local_notification(notification)
            return True

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    self._webhook_url,
                    json=notification,
                    timeout=10.0,
                )
                response.raise_for_status()
                logger.info("notification_sent", status=response.status_code)
                return True
        except httpx.HTTPError as e:
            logger.error("notification_failed", error=str(e))
            self._print_local_notification(notification)
            return True

    def _print_local_notification(self, notification: dict) -> None:
        print("\n" + "=" * 60)
        print(f"RIDE RECOMMENDATION")
        print("=" * 60)
        print(f"\n{notification['title']}")
        print(f"{notification['body']}")
        print(f"\nDeep Link: {notification['deep_link']}")
        print("\nDetails:")
        for key, value in notification['data'].items():
            print(f"  {key}: {value}")
        print("=" * 60 + "\n")
