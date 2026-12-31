"""Regras dos repasses vistas pela API: registrar entregas e montar o extrato."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.bank import BankClient
from app.models import Payout, PayoutAttempt, Restaurant
from app.payout_queue import PayoutQueue
from app.schemas import Delivery, PayoutOut, Statement, StatementLine


class UnknownRestaurant(Exception):
    """Restaurante inexistente."""


class PayoutService:
    """Entregas e extratos."""

    def __init__(self, bank: BankClient, queue: PayoutQueue) -> None:
        """Recebe o banco e a fila."""
        self.bank = bank
        self.queue = queue

    def register(self, session: Session, delivery: Delivery) -> Payout:
        """Cria o repasse do pedido; o mesmo pedido avisado de novo não cria outro."""
        existing = session.scalar(select(Payout).where(Payout.order_ref == delivery.order_ref))
        if existing is not None:
            return existing
        if session.get(Restaurant, delivery.restaurant_id) is None:
            raise UnknownRestaurant(delivery.restaurant_id)
        payout = Payout(
            restaurant_id=delivery.restaurant_id,
            order_ref=delivery.order_ref,
            amount_cents=delivery.amount_cents,
        )
        session.add(payout)
        session.commit()
        self.queue.publish(payout.id)
        return payout

    def statement(self, session: Session, restaurant_id: int) -> Statement:
        """Últimos repasses e a situação da conta no banco."""
        restaurant = session.get(Restaurant, restaurant_id)
        if restaurant is None:
            raise UnknownRestaurant(restaurant_id)
        payouts = session.scalars(
            select(Payout)
            .where(Payout.restaurant_id == restaurant_id)
            .order_by(Payout.id.desc())
            .limit(20)
        ).all()
        lines = []
        for payout in payouts:
            attempts = session.scalar(
                select(func.count())
                .select_from(PayoutAttempt)
                .where(PayoutAttempt.payout_id == payout.id)
            )
            lines.append(
                StatementLine(**PayoutOut.model_validate(payout).model_dump(), attempts=attempts)
            )
        session.commit()
        account = self.bank.account_status(restaurant.pix_key)
        return Statement(restaurant=restaurant.name, account=account, payouts=lines)
