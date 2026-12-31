from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from repository import OrderRepository
from schemas import (
    CourierSummary,
    CustomerUser,
    OrderDetailResponse,
    OrderItemResponse,
    OrderListResponse,
    OrderSummaryResponse,
)

router = APIRouter(prefix="/v1/orders", tags=["orders"])


def get_session() -> Session:
    raise NotImplementedError("Configurado na aplicação principal.")


def get_current_user() -> CustomerUser:
    raise NotImplementedError("Configurado na aplicação principal.")


@router.get("", response_model=OrderListResponse)
def list_orders(
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[CustomerUser, Depends(get_current_user)],
    limit: Annotated[int, Query(ge=1)] = 20,
    before_created_at: Annotated[datetime | None, Query()] = None,
    before_id: Annotated[int | None, Query(ge=1)] = None,
) -> OrderListResponse:
    if (before_created_at is None) != (before_id is None):
        raise HTTPException(
            status_code=422,
            detail="Informe before_created_at e before_id juntos para paginar.",
        )

    repo = OrderRepository()
    rows = repo.list_by_customer(
        session,
        customer_id=current_user.id,
        limit=limit,
        before_created_at=before_created_at,
        before_id=before_id,
    )
    has_more = len(rows) > limit
    page = rows[:limit]

    courier_ids = {order.courier_id for order in page if order.courier_id is not None}
    couriers_by_id = repo.get_couriers_by_ids(session, courier_ids)

    orders: list[OrderSummaryResponse] = []
    for order in page:
        items = repo.list_items_for_order(session, order.id)
        courier = (
            couriers_by_id.get(order.courier_id)
            if order.courier_id is not None
            else None
        )
        orders.append(
            OrderSummaryResponse(
                id=order.id,
                restaurant_name=order.restaurant_name,
                status=order.status,
                total_cents=order.total_cents,
                created_at=order.created_at,
                courier=CourierSummary.model_validate(courier) if courier else None,
                items=[OrderItemResponse.model_validate(item) for item in items],
            )
        )

    last = page[-1] if has_more and page else None
    return OrderListResponse(
        orders=orders,
        has_more=has_more,
        next_before_created_at=last.created_at if last else None,
        next_before_id=last.id if last else None,
    )


@router.get("/{order_id}", response_model=OrderDetailResponse)
def get_order_detail(
    order_id: int,
    session: Annotated[Session, Depends(get_session)],
    current_user: Annotated[CustomerUser, Depends(get_current_user)],
) -> OrderDetailResponse:
    repo = OrderRepository()
    order = repo.get_order_by_id(session, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Pedido não encontrado.")

    items = repo.list_items_for_order(session, order.id)
    courier = None
    if order.courier_id is not None:
        courier = repo.get_couriers_by_ids(session, {order.courier_id}).get(
            order.courier_id
        )

    return OrderDetailResponse(
        id=order.id,
        restaurant_name=order.restaurant_name,
        status=order.status,
        total_cents=order.total_cents,
        delivery_address=order.delivery_address,
        created_at=order.created_at,
        courier=CourierSummary.model_validate(courier) if courier else None,
        items=[OrderItemResponse.model_validate(item) for item in items],
    )
