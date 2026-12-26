from datetime import UTC, date, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from cache import BalanceCache
from models import Base, DailyLedger, RestaurantBalance
from router import get_cache, get_session, get_webhook_service, router
from webhook_service import WebhookService


class InMemoryStore:
    def __init__(self) -> None:
        self._data: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self._data.get(key)

    def setex(self, key: str, ttl_seconds: int, value: str) -> None:
        self._data[key] = value

    def delete(self, key: str) -> None:
        self._data.pop(key, None)


def _build_env() -> tuple[TestClient, sessionmaker[Session]]:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    cache = BalanceCache(InMemoryStore())
    service = WebhookService(factory, cache)

    def override_session():
        with factory() as session:
            yield session

    app = FastAPI()
    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_cache] = lambda: cache
    app.dependency_overrides[get_webhook_service] = lambda: service
    app.include_router(router)
    return TestClient(app), factory


def test_confirmed_webhook_updates_balance_and_ignores_sequential_duplicate() -> None:
    client, factory = _build_env()
    payload = {"event_id": "evt_100", "event_type": "payment.confirmed", "payment_id": "pay_100", "restaurant_id": 7, "amount_cents": 6000, "occurred_at": datetime(2026, 5, 10, 15, 0, tzinfo=UTC).isoformat()}
    assert client.post("/v1/webhooks/paybr", json=payload).json() == {"status": "processed"}
    assert client.post("/v1/webhooks/paybr", json=payload).json() == {"status": "duplicate"}
    assert client.get("/v1/restaurants/7/balance").json()["available_balance_cents"] == 6000
    with factory() as session:
        assert session.query(DailyLedger).filter_by(restaurant_id=7).one().settlement_date == date(2026, 5, 10)


def test_full_refund_and_ignored_event() -> None:
    client, factory = _build_env()
    base = {"payment_id": "pay_200", "restaurant_id": 8, "amount_cents": 5000}
    assert client.post("/v1/webhooks/paybr", json={**base, "event_id": "evt_200", "event_type": "payment.confirmed", "occurred_at": "2026-05-10T14:00:00Z"}).status_code == 200
    assert client.post("/v1/webhooks/paybr", json={**base, "event_id": "evt_201", "event_type": "payment.refunded", "refunded_cents": 5000, "occurred_at": "2026-05-10T16:00:00Z"}).status_code == 200
    assert client.post("/v1/webhooks/paybr", json={**base, "event_id": "evt_202", "event_type": "payout.scheduled", "occurred_at": "2026-05-10T17:00:00Z"}).json() == {"status": "ignored"}
    with factory() as session:
        bal = session.get(RestaurantBalance, 8)
        assert bal is not None and bal.available_cents == 0
