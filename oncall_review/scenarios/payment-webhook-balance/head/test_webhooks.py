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


class MemoryStore:
    def __init__(self) -> None:
        self._data: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self._data.get(key)

    def setex(self, key: str, ttl_seconds: int, value: str) -> None:
        self._data[key] = value

    def delete(self, key: str) -> None:
        self._data.pop(key, None)


def _env() -> tuple[TestClient, sessionmaker[Session]]:
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(eng)
    fac = sessionmaker(eng, expire_on_commit=False)
    with fac() as s:
        bal_row = RestaurantBalance(
            restaurant_id=7, updated_at=datetime(2026, 5, 10, tzinfo=UTC)
        )
        s.add(bal_row)
        s.commit()
    cache = BalanceCache(MemoryStore())

    def _sess():
        with fac() as s:
            yield s

    app = FastAPI()
    app.dependency_overrides[get_session] = _sess
    app.dependency_overrides[get_cache] = lambda: cache
    app.dependency_overrides[get_webhook_service] = lambda: WebhookService(fac, cache)
    app.include_router(router)
    return TestClient(app), fac


def test_webhook_flow_and_balance() -> None:
    cli, fac = _env()
    base = {"payment_id": "p1", "restaurant_id": 7, "amount_cents": 5000}
    ts = "2026-05-10T15:00:00Z"
    c = {**base, "event_id": "e1", "event_type": "payment.confirmed", "occurred_at": ts}
    assert cli.post("/v1/webhooks/paybr", json=c).json() == {"status": "processed"}
    assert cli.post("/v1/webhooks/paybr", json=c).json() == {"status": "duplicate"}
    bal = cli.get("/v1/restaurants/7/balance").json()
    assert bal["available_balance_cents"] == 5000
    r = {
        **base,
        "event_id": "e2",
        "event_type": "payment.refunded",
        "refunded_cents": 5000,
        "occurred_at": ts,
    }
    assert cli.post("/v1/webhooks/paybr", json=r).status_code == 200
    i = {**base, "event_id": "e3", "event_type": "payout.scheduled", "occurred_at": ts}
    assert cli.post("/v1/webhooks/paybr", json=i).json() == {"status": "ignored"}
    with fac() as s:
        row = s.get(RestaurantBalance, 7)
        assert row is not None and row.available_cents == 0
        assert s.query(DailyLedger).one().settlement_date == date(2026, 5, 10)
