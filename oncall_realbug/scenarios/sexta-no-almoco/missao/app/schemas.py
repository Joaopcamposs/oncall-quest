"""Corpo das requisições e respostas."""

from pydantic import BaseModel, ConfigDict, Field


class OrderLine(BaseModel):
    """Item escolhido no cardápio."""

    menu_item_id: int
    quantity: int = Field(ge=1, le=20)


class NewOrder(BaseModel):
    """Pedido enviado pelo app do cliente."""

    restaurant_id: int
    customer_cep: str = Field(pattern=r"^\d{8}$")
    items: list[OrderLine] = Field(min_length=1, max_length=20)


class OrderOut(BaseModel):
    """Pedido como o app mostra ao cliente, já com o total."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    restaurant_id: int
    subtotal_cents: int
    freight_cents: int
    total_cents: int
    status: str


class RestaurantOut(BaseModel):
    """Restaurante na listagem."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class MenuItemOut(BaseModel):
    """Item do cardápio."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    price_cents: int


class MenuSectionOut(BaseModel):
    """Seção do cardápio com os itens."""

    name: str
    items: list[MenuItemOut]
