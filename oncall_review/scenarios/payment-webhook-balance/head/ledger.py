from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import DailyLedger, OrderPayment, PaymentStatus, RestaurantBalance


def settlement_date_for(occurred_at: datetime) -> date:
    return occurred_at.astimezone(UTC).date()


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


def apply_payment_confirmed(
    session: Session, bal: RestaurantBalance, pid: str, cents: int, at: datetime
) -> None:
    pay = OrderPayment(
        payment_id=pid,
        restaurant_id=bal.restaurant_id,
        amount_cents=cents,
        refunded_cents=0,
        status=PaymentStatus.CONFIRMED.value,
        occurred_at=at,
    )
    session.add(pay)
    bal.available_cents += cents
    bal.updated_at = at
    _add_daily_delta(session, bal.restaurant_id, settlement_date_for(at), cents)


def apply_payment_refunded(
    session: Session, bal: RestaurantBalance, pid: str, refunded: int, at: datetime
) -> None:
    pay = session.get(OrderPayment, pid)
    if pay is None:
        raise LookupError(f"Pagamento não encontrado: {pid}")
    if refunded <= 0 or pay.refunded_cents + refunded > pay.amount_cents:
        raise ValueError("Valor de estorno inválido para este pagamento.")
    deduct = pay.amount_cents
    pay.refunded_cents = pay.amount_cents
    pay.status = PaymentStatus.REFUNDED.value
    bal.available_cents -= deduct
    bal.updated_at = at
    _add_daily_delta(session, bal.restaurant_id, settlement_date_for(at), -deduct)
