from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from models import DailyLedger, OrderPayment, PaymentStatus, RestaurantBalance

BRT = timezone(timedelta(hours=-3))


@dataclass(frozen=True, slots=True)
class PaymentSnapshot:
    payment_id: str
    restaurant_id: int
    amount_cents: int
    refunded_cents: int
    status: str


def settlement_date_for(instant: datetime) -> date:
    return instant.astimezone(BRT).date()


def load_payment_snapshot(session: Session, payment_id: str) -> PaymentSnapshot:
    pay = session.get(OrderPayment, payment_id)
    if pay is None:
        raise LookupError(f"Pagamento não encontrado: {payment_id}")
    return PaymentSnapshot(
        payment_id=pay.payment_id,
        restaurant_id=pay.restaurant_id,
        amount_cents=pay.amount_cents,
        refunded_cents=pay.refunded_cents,
        status=pay.status,
    )


def lock_restaurant_balance(session: Session, restaurant_id: int) -> RestaurantBalance:
    stmt = (
        select(RestaurantBalance)
        .where(RestaurantBalance.restaurant_id == restaurant_id)
        .with_for_update()
    )
    bal = session.scalar(stmt)
    if bal is None:
        raise LookupError(f"Saldo não encontrado: {restaurant_id}")
    return bal


def _add_daily_delta(session: Session, rid: int, day: date, delta: int) -> None:
    stmt = select(DailyLedger).where(
        DailyLedger.restaurant_id == rid, DailyLedger.settlement_date == day
    )
    entry = session.scalar(stmt)
    if entry is None:
        entry = DailyLedger(restaurant_id=rid, settlement_date=day, net_cents=delta)
        session.add(entry)
    else:
        entry.net_cents += delta


def build_balance_payload(balance: RestaurantBalance) -> dict[str, object]:
    return {
        "restaurant_id": balance.restaurant_id,
        "available_cents": balance.available_cents,
        "pending_cents": balance.pending_cents,
        "updated_at": balance.updated_at.isoformat(),
    }


def apply_payment_confirmed(
    session: Session,
    bal: RestaurantBalance,
    payment_id: str,
    amount_cents: int,
    occurred_at: datetime,
    processed_at: datetime,
) -> None:
    payment = OrderPayment(
        payment_id=payment_id,
        restaurant_id=bal.restaurant_id,
        amount_cents=amount_cents,
        refunded_cents=0,
        status=PaymentStatus.CONFIRMED.value,
        occurred_at=occurred_at,
    )
    session.add(payment)
    bal.available_cents += amount_cents
    bal.updated_at = occurred_at
    day = settlement_date_for(processed_at)
    _add_daily_delta(session, bal.restaurant_id, day, amount_cents)


def apply_payment_refunded(
    session: Session,
    bal: RestaurantBalance,
    payment: PaymentSnapshot,
    refunded_cents: int,
    occurred_at: datetime,
    processed_at: datetime,
) -> None:
    if refunded_cents <= 0:
        raise ValueError("Valor de estorno deve ser positivo.")
    if payment.refunded_cents + refunded_cents > payment.amount_cents:
        raise ValueError("Valor de estorno excede o pagamento.")

    deduct = refunded_cents
    new_refunded = payment.refunded_cents + deduct
    new_status = (
        PaymentStatus.REFUNDED.value
        if new_refunded >= payment.amount_cents
        else PaymentStatus.PARTIALLY_REFUNDED.value
    )
    session.execute(
        update(OrderPayment)
        .where(OrderPayment.payment_id == payment.payment_id)
        .values(refunded_cents=new_refunded, status=new_status)
    )
    bal.available_cents -= deduct
    bal.updated_at = occurred_at
    day = settlement_date_for(processed_at)
    _add_daily_delta(session, bal.restaurant_id, day, -deduct)
