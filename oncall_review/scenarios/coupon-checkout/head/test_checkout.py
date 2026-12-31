from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from gateway import AnalyticsClient, PaymentDeclinedError, PaymentGateway
from models import Base, Coupon, Order
from pricing import describe_totals, calculate_totals
from service import (
    CheckoutError,
    CheckoutRequest,
    CheckoutService,
    CouponUnavailableError,
)


class FakeGateway(PaymentGateway):
    def __init__(self, decline: bool = False) -> None:
        self.decline = decline
        self.calls: list[tuple[int, str]] = []

    def charge(self, amount_cents: int, order_ref: str) -> str:
        self.calls.append((amount_cents, order_ref))
        if self.decline:
            raise PaymentDeclinedError("recusado")
        return f"pay_{len(self.calls)}"


class FakeAnalytics(AnalyticsClient):
    def __init__(self) -> None:
        self.events: list[tuple[str, str]] = []

    def notify_coupon_redeemed(self, coupon_code: str, order_id: str) -> None:
        self.events.append((coupon_code, order_id))


def _make_service(
    decline: bool = False,
) -> tuple[CheckoutService, sessionmaker, FakeGateway, FakeAnalytics, datetime]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    gw = FakeGateway(decline=decline)
    analytics = FakeAnalytics()
    now = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)
    with factory() as session:
        session.add(
            Coupon(
                code="BEMVINDO10",
                discount_percent=10,
                max_uses=2,
                used_count=0,
                active=True,
                expires_at=now + timedelta(days=5),
            )
        )
        session.add(
            Coupon(
                code="ESGOTADO",
                discount_percent=20,
                max_uses=1,
                used_count=1,
                active=True,
                expires_at=now + timedelta(days=5),
            )
        )
        session.commit()
    service = CheckoutService(factory, gw, clock=lambda: now, analytics=analytics)
    return service, factory, gw, analytics, now


def test_checkout_with_coupon_and_replay() -> None:
    svc, factory, gw, analytics, _ = _make_service()
    req = CheckoutRequest(
        customer_id=1,
        subtotal_cents=2000,
        idempotency_key="req-001",
        coupon_code="  bemvindo10 ",
    )
    res = svc.checkout(req)
    assert res.discount_cents == 200 and res.total_cents == 1800
    assert gw.calls[0][0] == 1800
    assert analytics.events == [("BEMVINDO10", res.order_id)]

    replay = svc.checkout(req)
    assert replay.order_id == res.order_id
    assert len(gw.calls) == 1
    with factory() as session:
        assert session.query(Order).count() == 1


def test_exhausted_coupon_and_declined_payment() -> None:
    svc, _, _, analytics, _ = _make_service()
    with pytest.raises(CouponUnavailableError):
        svc.checkout(
            CheckoutRequest(customer_id=1, subtotal_cents=3000, coupon_code="ESGOTADO")
        )

    declined_svc, _, _, declined_analytics, _ = _make_service(decline=True)
    with pytest.raises(CheckoutError):
        declined_svc.checkout(
            CheckoutRequest(
                customer_id=1, subtotal_cents=3000, coupon_code="BEMVINDO10"
            )
        )
    assert declined_analytics.events == []


def test_describe_totals_formatting() -> None:
    totals = calculate_totals(2500, 10)
    assert describe_totals(totals) == {
        "subtotal": "R$ 25,00",
        "discount": "R$ 2,50",
        "total": "R$ 22,50",
    }
