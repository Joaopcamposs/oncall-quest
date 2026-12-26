from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Order


class OrderRepository:
    def get_order_for_customer(
        self, session: Session, order_id: int, customer_id: int
    ) -> Order | None:
        stmt = select(Order).where(
            Order.id == order_id,
            Order.customer_id == customer_id,
        )
        return session.scalar(stmt)
