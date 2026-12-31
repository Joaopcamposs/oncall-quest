"""Corpo das requisições e respostas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class Delivery(BaseModel):
    """Pedido entregue, avisado pelo sistema de entregas."""

    restaurant_id: int
    order_ref: str = Field(min_length=1, max_length=64)
    amount_cents: int = Field(gt=0)


class PayoutOut(BaseModel):
    """Repasse como o portal mostra."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    order_ref: str
    amount_cents: int
    status: str
    failure_reason: str | None
    paid_at: datetime | None


class StatementLine(PayoutOut):
    """Repasse no extrato, com o número de tentativas."""

    attempts: int


class Statement(BaseModel):
    """Extrato de um restaurante."""

    restaurant: str
    # "ativa" ou "encerrada", segundo o banco.
    account: str
    payouts: list[StatementLine]
