"""Regras dos pedidos."""

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.events import OrderEvents
from app.freight import FreightClient
from app.models import MenuItem, Order, OrderItem, Restaurant
from app.schemas import NewOrder

# Peso médio de um item, para a cotação.
ITEM_WEIGHT_GRAMS = 350


class UnknownRestaurant(Exception):
    """Restaurante inexistente."""


class UnknownMenuItem(Exception):
    """Item que não existe no cardápio."""


class OrderService:
    """Criação e consulta de pedidos."""

    def __init__(self, freight: FreightClient, events: OrderEvents) -> None:
        """Recebe o cliente de frete e a fila."""
        self.freight = freight
        self.events = events

    def place(self, session: Session, order: NewOrder) -> Order:
        """Confere o pedido, cota o frete, grava e avisa o worker."""
        restaurant = session.get(Restaurant, order.restaurant_id)
        if restaurant is None:
            raise UnknownRestaurant(order.restaurant_id)

        ids = [line.menu_item_id for line in order.items]
        prices = dict(
            session.execute(
                select(MenuItem.id, MenuItem.price_cents).where(MenuItem.id.in_(ids))
            ).all()
        )
        if missing := set(ids) - set(prices):
            raise UnknownMenuItem(sorted(missing))

        subtotal = sum(prices[line.menu_item_id] * line.quantity for line in order.items)
        weight = sum(line.quantity for line in order.items) * ITEM_WEIGHT_GRAMS
        quote = self.freight.quote(restaurant.cep, order.customer_cep, weight)

        session.execute(
            update(Restaurant)
            .where(Restaurant.id == restaurant.id)
            .values(orders_count=Restaurant.orders_count + 1)
        )
        record = Order(
            restaurant_id=restaurant.id,
            customer_cep=order.customer_cep,
            subtotal_cents=subtotal,
            freight_cents=quote.price_cents,
            total_cents=subtotal + quote.price_cents,
            freight_quote_id=quote.quote_id,
            status="confirmed",
            items=[
                OrderItem(menu_item_id=line.menu_item_id, quantity=line.quantity)
                for line in order.items
            ],
        )
        session.add(record)
        session.commit()
        self.events.publish_confirmed(record.id)
        return record

    @staticmethod
    def find(session: Session, order_id: int) -> Order | None:
        """Pedido pelo número."""
        return session.get(Order, order_id)
