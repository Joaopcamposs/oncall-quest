from datetime import UTC, date, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from cache import BalanceCache
from db import get_read_session
from ledger import settlement_date_for
from models import Base, DailyLedger, RestaurantBalance
from router import get_cache, get_webhook_service, router
from webhook_service import WebhookService


class MemStore:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self.data.get(key)

    def setex(self, key: str, ttl_seconds: int, value: str) -> None:
        self.data[key] = value

    def delete(self, key: str) -> None:
        self.data.pop(key, None)


def _make_app() -> tuple[TestClient, sessionmaker, BalanceCache, datetime]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    now = datetime(2026, 5, 10, 15, 0, tzinfo=UTC)
    with factory() as session:
        session.add(
            RestaurantBalance(
                restaurant_id=7, available_cents=0, pending_cents=0, updated_at=now
            )
        )
        session.commit()

    cache = BalanceCache(MemStore())
    service = WebhookService(factory, cache, clock=lambda: now)

    def override_read_session():
        with factory() as session:
            yield session

    app = FastAPI()
    app.dependency_overrides[get_read_session] = override_read_session
    app.dependency_overrides[get_cache] = lambda: cache
    app.dependency_overrides[get_webhook_service] = lambda: service
    app.include_router(router)
    return TestClient(app), factory, cache, now


def test_confirm_partial_refund_and_duplicate() -> None:
    client, factory, _, now = _make_app()
    base = {
        "payment_id": "pay_1",
        "restaurant_id": 7,
        "amount_cents": 6000,
        "occurred_at": now.isoformat(),
    }
    r1 = client.post(
        "/v1/webhooks/paybr",
        json={**base, "event_id": "evt_1", "event_type": "payment.confirmed"},
    )
    assert r1.status_code == 200 and r1.json() == {"status": "processed"}

    dup = client.post(
        "/v1/webhooks/paybr",
        json={**base, "event_id": "evt_1", "event_type": "payment.confirmed"},
    )
    assert dup.status_code == 200 and dup.json() == {"status": "duplicate"}

    refund = client.post(
        "/v1/webhooks/paybr",
        json={
            **base,
            "event_id": "evt_2",
            "event_type": "payment.refunded",
            "refunded_cents": 1500,
        },
    )
    assert refund.status_code == 200 and refund.json() == {"status": "processed"}

    bal = client.get("/v1/restaurants/7/balance").json()
    assert bal["available_cents"] == 4500

    with factory() as session:
        entry = session.query(DailyLedger).filter_by(restaurant_id=7).one()
        assert entry.settlement_date == date(2026, 5, 10)
        assert entry.net_cents == 4500


def test_ignored_event_and_settlement_date() -> None:
    client, _, _, now = _make_app()
    ignored = client.post(
        "/v1/webhooks/paybr",
        json={
            "event_id": "evt_payout",
            "event_type": "payout.scheduled",
            "payment_id": "pay_na",
            "restaurant_id": 7,
            "amount_cents": 0,
            "occurred_at": now.isoformat(),
        },
    )
    assert ignored.status_code == 200 and ignored.json() == {"status": "ignored"}
    assert settlement_date_for(datetime(2026, 5, 11, 1, 30, tzinfo=UTC)) == date(
        2026, 5, 10
    )
