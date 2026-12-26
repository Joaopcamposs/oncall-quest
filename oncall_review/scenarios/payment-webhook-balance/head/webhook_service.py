from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from cache import BalanceCache
from ledger import (
    apply_payment_confirmed,
    apply_payment_refunded,
    lock_restaurant_balance,
)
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
    def __init__(
        self, session_factory: Callable[[], Session], cache: BalanceCache
    ) -> None:
        self._session_factory = session_factory
        self._cache = cache

    def handle_event(self, event: PayBrWebhookEvent) -> str:
        if event.event_type not in HANDLED_EVENTS:
            return "ignored"
        with self._session_factory() as session:
            with session.begin():
                seen = session.scalar(
                    select(ProcessedWebhookEvent).where(
                        ProcessedWebhookEvent.event_id == event.event_id
                    )
                )
                if seen is not None:
                    return "duplicate"
                bal = lock_restaurant_balance(session, event.restaurant_id)
                if event.event_type == "payment.confirmed":
                    apply_payment_confirmed(
                        session,
                        bal,
                        event.payment_id,
                        event.amount_cents,
                        event.occurred_at,
                    )
                else:
                    apply_payment_refunded(
                        session,
                        bal,
                        event.payment_id,
                        event.refunded_cents or 0,
                        event.occurred_at,
                    )
                session.add(
                    ProcessedWebhookEvent(
                        event_id=event.event_id,
                        event_type=event.event_type,
                        processed_at=event.occurred_at,
                    )
                )
                self._cache.delete(event.restaurant_id)
        return "processed"
