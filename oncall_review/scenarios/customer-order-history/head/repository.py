from datetime import datetime

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from models import Courier, Order, OrderItem


class OrderRepository:
    def get_order_by_id(self, session: Session, order_id: int) -> Order | None:
        stmt = select(Order).where(Order.id == order_id)
        return session.scalar(stmt)

    def list_by_customer(
        self,
        session: Session,
        customer_id: int,
        limit: int,
        before_created_at: datetime | None,
        before_id: int | None,
    ) -> list[Order]:
        stmt = select(Order).where(Order.customer_id == customer_id)
        if before_created_at is not None and before_id is not None:
            stmt = stmt.where(
                or_(
                    Order.created_at < before_created_at,
                    and_(
                        Order.created_at == before_created_at,
                        Order.id < before_id,
                    ),
                )
            )
        stmt = stmt.order_by(Order.created_at.desc(), Order.id.desc()).limit(limit + 1)
        return list(session.scalars(stmt).all())

    def list_items_for_order(self, session: Session, order_id: int) -> list[OrderItem]:
        stmt = (
            select(OrderItem)
            .where(OrderItem.order_id == order_id)
            .order_by(OrderItem.id.asc())
        )
        return list(session.scalars(stmt).all())

    def get_couriers_by_ids(
        self, session: Session, courier_ids: set[int]
    ) -> dict[int, Courier]:
        if not courier_ids:
            return {}
        stmt = select(Courier).where(Courier.id.in_(courier_ids))
        couriers = session.scalars(stmt).all()
        return {courier.id: courier for courier in couriers}
