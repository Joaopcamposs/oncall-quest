"""Preço de um pedido: itens do cardápio, peso e frete."""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.freight import FreightClient
from app.models import MenuItem, Restaurant
from app.schemas import NewOrder, OrderLine

# Peso médio de um item, para a cotação.
ITEM_WEIGHT_GRAMS = 350


class UnknownMenuItem(Exception):
    """Item que não existe no cardápio."""


@dataclass(frozen=True, slots=True)
class Price:
    """Valores de um pedido, em centavos."""

    subtotal_cents: int
    freight_cents: int
    freight_quote_id: str

    @property
    def total_cents(self) -> int:
        """Itens mais frete."""
        return self.subtotal_cents + self.freight_cents


class OrderPricing:
    """Monta o preço que o cliente vai pagar."""

    def __init__(self, freight: FreightClient) -> None:
        """Recebe o cliente do provedor de frete."""
        self.freight = freight

    def price(self, session: Session, restaurant: Restaurant, order: NewOrder) -> Price:
        """Soma os itens pelo cardápio atual e acrescenta o frete até o cliente."""
        subtotal = self._subtotal(session, order.items)
        quote = self.freight.quote(restaurant.cep, order.customer_cep, self._weight(order.items))
        return Price(
            subtotal_cents=subtotal,
            freight_cents=quote.price_cents,
            freight_quote_id=quote.quote_id,
        )

    @staticmethod
    def _subtotal(session: Session, lines: list[OrderLine]) -> int:
        """Soma dos itens; recusa item fora do cardápio."""
        ids = [line.menu_item_id for line in lines]
        prices = dict(
            session.execute(
                select(MenuItem.id, MenuItem.price_cents).where(MenuItem.id.in_(ids))
            ).all()
        )
        if missing := set(ids) - set(prices):
            raise UnknownMenuItem(sorted(missing))
        return sum(prices[line.menu_item_id] * line.quantity for line in lines)

    @staticmethod
    def _weight(lines: list[OrderLine]) -> int:
        """Peso estimado da entrega, em gramas."""
        return sum(line.quantity for line in lines) * ITEM_WEIGHT_GRAMS
