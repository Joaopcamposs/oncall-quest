from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from repository import OrderRepository

router = APIRouter(prefix="/v1/orders", tags=["orders"])


def get_session() -> Session:
    raise NotImplementedError("Configurado na aplicação principal.")


def get_current_user_id() -> int:
    raise NotImplementedError("Configurado na aplicação principal.")


@router.get("/{order_id}")
def get_order_detail(
    order_id: int,
    session: Annotated[Session, Depends(get_session)],
    customer_id: Annotated[int, Depends(get_current_user_id)],
) -> dict[str, object]:
    repo = OrderRepository()
    order = repo.get_order_for_customer(session, order_id, customer_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Pedido não encontrado.")
    return {
        "id": order.id,
        "restaurant_name": order.restaurant_name,
        "status": order.status,
        "total_cents": order.total_cents,
        "delivery_address": order.delivery_address,
        "created_at": order.created_at,
    }
