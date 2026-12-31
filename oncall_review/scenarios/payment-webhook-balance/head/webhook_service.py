from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
import logging

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from cache import BalanceCache
from ledger import (
    apply_payment_confirmed,
    apply_payment_refunded,
    load_payment_snapshot,
    lock_restaurant_balance,
)
from models import ProcessedWebhookEvent

logger = logging.getLogger("entregai.webhooks")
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


def _insert_event_if_new(
    session: Session, event_id: str, event_type: str, processed_at: datetime
) -> bool:
    dialect = session.bind.dialect.name if session.bind is not None else "postgresql"
    insert_fn = sqlite_insert if dialect == "sqlite" else pg_insert
    stmt = (
        insert_fn(ProcessedWebhookEvent)
        .values(event_id=event_id, event_type=event_type, processed_at=processed_at)
        .on_conflict_do_nothing(index_elements=["event_id"])
        .returning(ProcessedWebhookEvent.id)
    )
    return session.execute(stmt).scalar_one_or_none() is not None


class WebhookService:
    def __init__(
        self,
        session_factory: Callable[[], Session],
        cache: BalanceCache,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._session_factory = session_factory
        self._cache = cache
        self._clock = clock

    def _record_event_delivery(
        self, event: PayBrWebhookEvent, processed_at: datetime
    ) -> bool:
        with self._session_factory() as session:
            with session.begin():
                return _insert_event_if_new(
                    session, event.event_id, event.event_type, processed_at
                )

    def _apply_event(self, event: PayBrWebhookEvent, processed_at: datetime) -> None:
        with self._session_factory() as session:
            with session.begin():
                if event.event_type == "payment.confirmed":
                    bal = lock_restaurant_balance(session, event.restaurant_id)
                    apply_payment_confirmed(
                        session,
                        bal,
                        event.payment_id,
                        event.amount_cents,
                        event.occurred_at,
                        processed_at,
                    )
                else:
                    payment = load_payment_snapshot(session, event.payment_id)
                    bal = lock_restaurant_balance(session, event.restaurant_id)
                    apply_payment_refunded(
                        session,
                        bal,
                        payment,
                        event.refunded_cents or 0,
                        event.occurred_at,
                        processed_at,
                    )

    def handle_event(self, event: PayBrWebhookEvent) -> str:
        if event.event_type not in HANDLED_EVENTS:
            logger.info(
                "webhook.ignored event_id=%s type=%s", event.event_id, event.event_type
            )
            return "ignored"

        processed_at = self._clock()
        if not self._record_event_delivery(event, processed_at):
            logger.info("webhook.duplicate event_id=%s", event.event_id)
            return "duplicate"

        self._apply_event(event, processed_at)
        self._cache.delete(event.restaurant_id)
        logger.info(
            "webhook.processed event_id=%s restaurant_id=%s",
            event.event_id,
            event.restaurant_id,
        )
        return "processed"
