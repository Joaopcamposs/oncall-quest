from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from cache import BalanceCache
from ledger import apply_payment_confirmed, apply_payment_refunded
from models import ProcessedWebhookEvent

HANDLED_EVENTS = frozenset({"payment.confirmed", "payment.refunded"})


@dataclass(frozen=True, slots=True)
class PayBrWebhookEvent:
    event_id: str
    event_type: str
    payment_id: str
    restaurant_id: int
    amount_cents: int
    refunded_cents: int | None
    occurred_at: datetime


class WebhookService:
    def __init__(self, session_factory: Callable[[], Session], cache: BalanceCache) -> None:
        self._session_factory = session_factory
        self._cache = cache

    def handle_event(self, event: PayBrWebhookEvent) -> str:
        if event.event_type not in HANDLED_EVENTS:
            return "ignored"

        with self._session_factory() as session:
            with session.begin():
                already_processed = session.scalar(
                    select(ProcessedWebhookEvent).where(ProcessedWebhookEvent.event_id == event.event_id)
                )
                if already_processed is not None:
                    return "duplicate"

                if event.event_type == "payment.confirmed":
                    apply_payment_confirmed(session, event.payment_id, event.restaurant_id, event.amount_cents, event.occurred_at)
                    restaurant_id = event.restaurant_id
                else:
                    restaurant_id = apply_payment_refunded(session, event.payment_id, event.refunded_cents or 0, event.occurred_at)

                session.add(ProcessedWebhookEvent(event_id=event.event_id, event_type=event.event_type, processed_at=event.occurred_at))
                self._cache.delete(restaurant_id)

        return "processed"
