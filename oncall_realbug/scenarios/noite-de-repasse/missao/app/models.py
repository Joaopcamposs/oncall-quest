"""Tabelas (criadas em db/init.sql)."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, ForeignKey, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class PayoutStatus(StrEnum):
    """Situação de um repasse."""

    PENDING = "pending"
    PAID = "paid"
    REJECTED = "rejected"


class Base(DeclarativeBase):
    """Base das tabelas."""


class Restaurant(Base):
    """Restaurante que recebe repasses."""

    __tablename__ = "restaurants"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    pix_key: Mapped[str]


class Payout(Base):
    """Dinheiro devido a um restaurante por um pedido entregue."""

    __tablename__ = "payouts"

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"))
    order_ref: Mapped[str] = mapped_column(unique=True)
    amount_cents: Mapped[int]
    status: Mapped[str] = mapped_column(default=PayoutStatus.PENDING)
    failure_reason: Mapped[str | None]
    bank_transfer_id: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    paid_at: Mapped[datetime | None]


class PayoutAttempt(Base):
    """Cada vez que o worker tentou pagar um repasse."""

    __tablename__ = "payout_attempts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    payout_id: Mapped[int] = mapped_column(ForeignKey("payouts.id"))
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    error: Mapped[str | None]
