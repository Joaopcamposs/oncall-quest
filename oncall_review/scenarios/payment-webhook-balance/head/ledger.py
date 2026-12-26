from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import DailyLedger, OrderPayment, PaymentStatus, RestaurantBalance


def settlement_date_for(occurred_at: datetime) -> date:
    return occurred_at.astimezone(UTC).date()


def _add_daily_delta(session: Session, restaurant_id: int, day: date, delta_cents: int) -> None:
    entry = session.scalar(
        select(DailyLedger).where(
            DailyLedger.restaurant_id == restaurant_id,
            DailyLedger.settlement_date == day,
        )
    )
    if entry is None:
        session.add(DailyLedger(restaurant_id=restaurant_id, settlement_date=day, net_cents=delta_cents))
    else:
        entry.net_cents += delta_cents


def _get_or_create_balance(session: Session, restaurant_id: int, now: datetime) -> RestaurantBalance:
    balance = session.get(RestaurantBalance, restaurant_id)
    if balance is None:
        balance = RestaurantBalance(restaurant_id=restaurant_id, available_cents=0, pending_cents=0, updated_at=now)
        session.add(balance)
    return balance


def apply_payment_confirmed(
    session: Session, payment_id: str, restaurant_id: int, amount_cents: int, occurred_at: datetime
) -> None:
    session.add(OrderPayment(
        payment_id=payment_id, restaurant_id=restaurant_id, amount_cents=amount_cents,
        refunded_cents=0, status=PaymentStatus.CONFIRMED.value, occurred_at=occurred_at,
    ))
    balance = _get_or_create_balance(session, restaurant_id, occurred_at)
    balance.available_cents += amount_cents
    balance.updated_at = occurred_at
    _add_daily_delta(session, restaurant_id, settlement_date_for(occurred_at), amount_cents)


def apply_payment_refunded(session: Session, payment_id: str, refunded_cents: int, occurred_at: datetime) -> int:
    payment = session.get(OrderPayment, payment_id)
    if payment is None:
        raise LookupError(f"Pagamento não encontrado: {payment_id}")
    if refunded_cents <= 0 or payment.refunded_cents + refunded_cents > payment.amount_cents:
        raise ValueError("Valor de estorno inválido para este pagamento.")

    amount_to_deduct = payment.amount_cents
    payment.refunded_cents = payment.amount_cents
    payment.status = PaymentStatus.REFUNDED.value

    balance = _get_or_create_balance(session, payment.restaurant_id, occurred_at)
    balance.available_cents -= amount_to_deduct
    balance.updated_at = occurred_at
    _add_daily_delta(session, payment.restaurant_id, settlement_date_for(occurred_at), -amount_to_deduct)
    return payment.restaurant_id
