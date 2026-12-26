from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from gateway import PaymentDeclinedError, PaymentGateway
from models import Order, OrderStatus


class CheckoutError(Exception):
    """Erro de negócio no fechamento do pedido."""


@dataclass(frozen=True, slots=True)
class CheckoutRequest:
    customer_id: int
    subtotal_cents: int
    idempotency_key: str | None = None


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
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._session_factory = session_factory
        self._gateway = gateway
        self._clock = clock

    def checkout(self, request: CheckoutRequest) -> CheckoutResult:
        if request.idempotency_key is not None:
            with self._session_factory() as session:
                existing = session.scalar(
                    select(Order).where(
                        Order.idempotency_key == request.idempotency_key
                    )
                )
                if existing is not None:
                    return CheckoutResult(
                        order_id=existing.id,
                        subtotal_cents=existing.subtotal_cents,
                        discount_cents=existing.discount_cents,
                        total_cents=existing.total_cents,
                        payment_ref=None,
                        status=existing.status,
                    )

        order_id = uuid.uuid4().hex
        try:
            payment_ref = self._gateway.charge(request.subtotal_cents, order_id)
        except PaymentDeclinedError as exc:
            raise CheckoutError("Pagamento recusado.") from exc

        with self._session_factory() as session:
            with session.begin():
                order = Order(
                    id=order_id,
                    customer_id=request.customer_id,
                    idempotency_key=request.idempotency_key,
                    coupon_code=None,
                    subtotal_cents=request.subtotal_cents,
                    discount_cents=0,
                    total_cents=request.subtotal_cents,
                    status=OrderStatus.PAID.value,
                    created_at=self._clock(),
                )
                session.add(order)

        return CheckoutResult(
            order_id=order_id,
            subtotal_cents=request.subtotal_cents,
            discount_cents=0,
            total_cents=request.subtotal_cents,
            payment_ref=payment_ref,
            status=OrderStatus.PAID.value,
        )
