from datetime import datetime
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from cache import BalanceCache
from models import RestaurantBalance
from webhook_service import PayBrWebhookEvent, WebhookService

logger = logging.getLogger("entregai.webhooks")
router = APIRouter(prefix="/v1", tags=["payments"])


class WebhookPayload(BaseModel):
    event_id: str
    event_type: str
    payment_id: str
    restaurant_id: int
    amount_cents: int
    refunded_cents: int | None = None
    occurred_at: datetime


def get_session() -> Session:
    raise NotImplementedError("Configurado na aplicação principal.")


def get_cache() -> BalanceCache:
    raise NotImplementedError("Configurado na aplicação principal.")


def get_webhook_service() -> WebhookService:
    raise NotImplementedError("Configurado na aplicação principal.")


@router.post("/webhooks/paybr")
def receive_paybr_webhook(
    payload: WebhookPayload,
    service: Annotated[WebhookService, Depends(get_webhook_service)],
) -> JSONResponse:
    event = PayBrWebhookEvent(
        event_id=payload.event_id,
        event_type=payload.event_type,
        payment_id=payload.payment_id,
        restaurant_id=payload.restaurant_id,
        amount_cents=payload.amount_cents,
        refunded_cents=payload.refunded_cents,
        occurred_at=payload.occurred_at,
    )
    try:
        status = service.handle_event(event)
    except Exception:
        logger.exception("Falha ao processar webhook PayBr %s", payload.event_id)
        return JSONResponse({"status": "ok"}, status_code=200)
    return JSONResponse({"status": status}, status_code=200)


@router.get("/restaurants/{restaurant_id}/balance")
def get_restaurant_balance(
    restaurant_id: int,
    session: Annotated[Session, Depends(get_session)],
    cache: Annotated[BalanceCache, Depends(get_cache)],
) -> dict[str, object]:
    cached = cache.get(restaurant_id)
    if cached is not None:
        return cached

    balance = session.get(RestaurantBalance, restaurant_id)
    if balance is None:
        raise HTTPException(status_code=404, detail="Restaurante não encontrado.")
    payload: dict[str, object] = {
        "restaurant_id": balance.restaurant_id,
        "available_balance_cents": balance.available_cents,
        "pending_cents": balance.pending_cents,
        "updated_at": balance.updated_at.isoformat(),
    }
    cache.set(restaurant_id, payload)
    return payload
