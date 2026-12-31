from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
import logging
import uuid

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from gateway import AnalyticsClient, PaymentDeclinedError, PaymentGateway
from models import Coupon, Order, OrderStatus
from pricing import (
    CheckoutTotals,
    calculate_totals,
    describe_totals,
    validate_subtotal,
)

logger = logging.getLogger("entregai.checkout")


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


def _normalize_coupon_code(raw_code: str | None) -> str | None:
    if raw_code is None:
        return None
    cleaned = raw_code.strip().upper()
    return cleaned or None


def _result_from_order(order: Order, payment_ref: str | None = None) -> CheckoutResult:
    return CheckoutResult(
        order_id=order.id,
        subtotal_cents=order.subtotal_cents,
        discount_cents=order.discount_cents,
        total_cents=order.total_cents,
        payment_ref=payment_ref,
        status=order.status,
    )


class CheckoutService:
    def __init__(
        self,
        session_factory: Callable[[], Session],
        gateway: PaymentGateway,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        analytics: AnalyticsClient | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._gateway = gateway
        self._clock = clock
        self._analytics = analytics

    def _find_existing_order(
        self, session: Session, idempotency_key: str | None
    ) -> Order | None:
        if idempotency_key is None:
            return None
        return session.scalar(
            select(Order).where(Order.idempotency_key == idempotency_key)
        )

    def _reserve_coupon(
        self, session: Session, code: str, now: datetime
    ) -> int:
        coupon = session.get(Coupon, code)
        if coupon is None or not coupon.active or coupon.expires_at < now:
            raise CouponUnavailableError("Cupom inválido ou expirado.")
        if coupon.used_count >= coupon.max_uses:
            raise CouponUnavailableError("Cupom esgotado.")

        stmt = (
            update(Coupon)
            .where(Coupon.code == coupon.code, Coupon.used_count < Coupon.max_uses)
            .values(used_count=Coupon.used_count + 1)
        )
        session.execute(stmt)
        return coupon.discount_percent

    def _log_totals(self, order_id: str, totals: CheckoutTotals) -> None:
        formatted = describe_totals(totals)
        if totals.total_cents == 0:
            logger.info("checkout.zero_total order_id=%s", order_id)
        logger.info(
            "checkout.totals order_id=%s subtotal=%s discount=%s total=%s",
            order_id,
            formatted["subtotal"],
            formatted["discount"],
            formatted["total"],
        )

    def checkout(self, request: CheckoutRequest) -> CheckoutResult:
        validate_subtotal(request.subtotal_cents)
        now = self._clock()
        coupon_code = _normalize_coupon_code(request.coupon_code)

        # Transação 1: consulta idempotência e reserva o cupom antes da cobrança.
        discount_percent = 0
        with self._session_factory() as session:
            with session.begin():
                existing = self._find_existing_order(session, request.idempotency_key)
                if existing is not None:
                    return _result_from_order(existing)
                if coupon_code is not None:
                    discount_percent = self._reserve_coupon(session, coupon_code, now)

        totals = calculate_totals(request.subtotal_cents, discount_percent)
        order_id = uuid.uuid4().hex
        order_ref = f"pay-{uuid.uuid4().hex}"
        self._log_totals(order_id, totals)

        # Chamada externa fora de transação para não segurar conexão do pool.
        try:
            payment_ref = self._gateway.charge(totals.total_cents, order_ref)
        except PaymentDeclinedError as exc:
            logger.warning(
                "checkout.declined order_id=%s customer_id=%s coupon=%s",
                order_id,
                request.customer_id,
                coupon_code,
            )
            raise CheckoutError("Pagamento recusado.") from exc

        # Transação 2: registra o pedido pago e envia o evento de resgate.
        with self._session_factory() as session:
            try:
                with session.begin():
                    order = Order(
                        id=order_id,
                        customer_id=request.customer_id,
                        idempotency_key=request.idempotency_key,
                        coupon_code=coupon_code,
                        subtotal_cents=totals.subtotal_cents,
                        discount_cents=totals.discount_cents,
                        total_cents=totals.total_cents,
                        status=OrderStatus.PAID.value,
                        created_at=now,
                    )
                    session.add(order)
                    session.flush()
                    if coupon_code is not None and self._analytics is not None:
                        self._analytics.notify_coupon_redeemed(coupon_code, order_id)
            except IntegrityError:
                session.rollback()
                existing = self._find_existing_order(session, request.idempotency_key)
                if existing is None:
                    raise
                return _result_from_order(existing)

        return CheckoutResult(
            order_id=order_id,
            subtotal_cents=totals.subtotal_cents,
            discount_cents=totals.discount_cents,
            total_cents=totals.total_cents,
            payment_ref=payment_ref,
            status=OrderStatus.PAID.value,
        )
