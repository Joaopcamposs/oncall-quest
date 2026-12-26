from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from gateway import AnalyticsClient, PaymentDeclinedError, PaymentGateway
from models import Base, Coupon
from service import (
    CheckoutError,
    CheckoutRequest,
    CheckoutService,
    CouponUnavailableError,
)


class FakeGateway(PaymentGateway):
    def __init__(self, should_decline: bool = False) -> None:
        self.should_decline = should_decline
        self.charged_amounts: list[int] = []

    def charge(self, amount_cents: int, order_ref: str) -> str:
        if self.should_decline:
            raise PaymentDeclinedError("recusado")
        self.charged_amounts.append(amount_cents)
        return f"pay_{order_ref[:8]}"


class FakeAnalytics(AnalyticsClient):
    def __init__(self) -> None:
        self.events: list[tuple[str, str]] = []

    def notify_coupon_redeemed(self, coupon_code: str, order_id: str) -> None:
        self.events.append((coupon_code, order_id))


def _make_service(
    decline: bool = False, max_uses: int = 2
) -> tuple[CheckoutService, sessionmaker[Session], FakeGateway, FakeAnalytics]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    now = datetime(2026, 5, 10, 15, 0, tzinfo=UTC)
    with factory() as session:
        session.add(
            Coupon(
                code="BEMVINDO10",
                discount_percent=10,
                max_uses=max_uses,
                used_count=0,
                active=True,
                expires_at=now + timedelta(days=7),
            )
        )
        session.commit()
    gateway = FakeGateway(should_decline=decline)
    analytics = FakeAnalytics()
    service = CheckoutService(factory, gateway, analytics, clock=lambda: now)
    return service, factory, gateway, analytics


def test_checkout_applies_coupon_and_notifies() -> None:
    service, factory, gateway, analytics = _make_service()
    result = service.checkout(
        CheckoutRequest(customer_id=1, subtotal_cents=2000, coupon_code="bemvindo10")
    )
    assert result.discount_cents == 200
    assert result.total_cents == 1800
    assert gateway.charged_amounts == [1800]
    assert analytics.events == [("BEMVINDO10", result.order_id)]
    with factory() as session:
        coupon = session.get(Coupon, "BEMVINDO10")
        assert coupon is not None
        assert coupon.used_count == 1


def test_checkout_rejects_exhausted_coupon() -> None:
    service, _, _, _ = _make_service(max_uses=1)
    service.checkout(
        CheckoutRequest(customer_id=1, subtotal_cents=2000, coupon_code="BEMVINDO10")
    )
    with pytest.raises(CouponUnavailableError):
        service.checkout(
            CheckoutRequest(
                customer_id=2, subtotal_cents=2000, coupon_code="BEMVINDO10"
            )
        )


def test_checkout_declined_does_not_consume_coupon() -> None:
    service, factory, _, analytics = _make_service(decline=True, max_uses=1)
    with pytest.raises(CheckoutError):
        service.checkout(
            CheckoutRequest(
                customer_id=1, subtotal_cents=2000, coupon_code="BEMVINDO10"
            )
        )
    assert analytics.events == []
    with factory() as session:
        coupon = session.get(Coupon, "BEMVINDO10")
        assert coupon is not None
        assert coupon.used_count == 0
