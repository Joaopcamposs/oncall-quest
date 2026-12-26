from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
import uuid

from sqlalchemy.orm import Session

from gateway import AnalyticsClient, PaymentDeclinedError, PaymentGateway
from models import Coupon, Order, OrderStatus
from pricing import calculate_totals


class CheckoutError(Exception):
    """Erro de negócio no fechamento do pedido."""


class CouponUnavailableError(CheckoutError):
    """Cupom inexistente, inativo, vencido ou esgotado."""


@dataclass(frozen=True, slots=True)
class CheckoutRequest:
    customer_id: int
    subtotal_cents: int
    idempotency_key: str | None = None
    coupon_code: str | None = None


@dataclass(frozen=True, slots=True)
class CheckoutResult:
    order_id: str
    subtotal_cents: int
    discount_cents: int
    total_cents: int
    payment_ref: str | None
    status: str


class CheckoutService:
    def __init__(
        self,
        session_factory: Callable[[], Session],
        gateway: PaymentGateway,
        analytics: AnalyticsClient,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._session_factory = session_factory
        self._gateway = gateway
        self._analytics = analytics
        self._clock = clock

    def checkout(self, request: CheckoutRequest) -> CheckoutResult:
        now = self._clock()
        order_id = uuid.uuid4().hex
        normalized_code = (
            request.coupon_code.strip().upper() if request.coupon_code else None
        )

        with self._session_factory() as session:
            with session.begin():
                coupon: Coupon | None = None
                discount_percent = 0
                if normalized_code is not None:
                    coupon = session.get(Coupon, normalized_code)
                    if coupon is None or not coupon.active or coupon.expires_at < now:
                        raise CouponUnavailableError("Cupom inválido ou expirado.")
                    if coupon.used_count >= coupon.max_uses:
                        raise CouponUnavailableError("Cupom esgotado.")
                    discount_percent = coupon.discount_percent

                totals = calculate_totals(request.subtotal_cents, discount_percent)

                try:
                    payment_ref = self._gateway.charge(totals.total_cents, order_id)
                except PaymentDeclinedError as exc:
                    raise CheckoutError("Pagamento recusado.") from exc

                order = Order(
                    id=order_id,
                    customer_id=request.customer_id,
                    coupon_code=coupon.code if coupon is not None else None,
                    subtotal_cents=totals.subtotal_cents,
                    discount_cents=totals.discount_cents,
                    total_cents=totals.total_cents,
                    status=OrderStatus.PAID.value,
                    created_at=now,
                )
                session.add(order)

                if coupon is not None:
                    coupon.used_count += 1
                    self._analytics.notify_coupon_redeemed(coupon.code, order_id)

        return CheckoutResult(
            order_id=order_id,
            subtotal_cents=totals.subtotal_cents,
            discount_cents=totals.discount_cents,
            total_cents=totals.total_cents,
            payment_ref=payment_ref,
            status=OrderStatus.PAID.value,
        )
