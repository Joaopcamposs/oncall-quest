"""Regras dos pedidos."""

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.events import OrderEvents
from app.models import Order, OrderItem, Restaurant
from app.pricing import OrderPricing
from app.schemas import NewOrder


class UnknownRestaurant(Exception):
    """Restaurante inexistente."""


class OrderService:
    """Criação e consulta de pedidos."""

    def __init__(self, pricing: OrderPricing, events: OrderEvents) -> None:
        """Recebe o cálculo de preço e a fila."""
        self.pricing = pricing
        self.events = events

    def place(self, session: Session, order: NewOrder) -> Order:
        """Confere o pedido, calcula o preço, grava e avisa o worker."""
        restaurant = session.get(Restaurant, order.restaurant_id)
        if restaurant is None:
            raise UnknownRestaurant(order.restaurant_id)

        price = self.pricing.price(session, restaurant, order)

        session.execute(
            update(Restaurant)
            .where(Restaurant.id == restaurant.id)
            .values(orders_count=Restaurant.orders_count + 1)
        )
        record = Order(
            restaurant_id=restaurant.id,
            customer_cep=order.customer_cep,
            subtotal_cents=price.subtotal_cents,
            freight_cents=price.freight_cents,
            total_cents=price.total_cents,
            freight_quote_id=price.freight_quote_id,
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
