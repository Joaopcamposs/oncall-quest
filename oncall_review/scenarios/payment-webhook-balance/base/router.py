from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from db import get_session
from models import RestaurantBalance

router = APIRouter(prefix="/v1", tags=["payments"])


@router.get("/restaurants/{restaurant_id}/balance")
def get_restaurant_balance(
    restaurant_id: int,
    session: Annotated[Session, Depends(get_session)],
) -> dict[str, object]:
    balance = session.get(RestaurantBalance, restaurant_id)
    if balance is None:
        raise HTTPException(status_code=404, detail="Restaurante não encontrado.")
    return {
        "restaurant_id": balance.restaurant_id,
        "available_cents": balance.available_cents,
        "pending_cents": balance.pending_cents,
        "updated_at": balance.updated_at.isoformat(),
    }
