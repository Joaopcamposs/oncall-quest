from datetime import datetime
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from cache import BalanceCache
from db import get_read_session
from ledger import build_balance_payload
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


def get_cache() -> BalanceCache:
    raise NotImplementedError("Configurado na aplicação principal.")


def get_webhook_service() -> WebhookService:
    raise NotImplementedError("Configurado na aplicação principal.")


def _to_domain_event(payload: WebhookPayload) -> PayBrWebhookEvent:
    return PayBrWebhookEvent(
        event_id=payload.event_id,
        event_type=payload.event_type,
        payment_id=payload.payment_id,
        restaurant_id=payload.restaurant_id,
        amount_cents=payload.amount_cents,
        refunded_cents=payload.refunded_cents,
        occurred_at=payload.occurred_at,
    )


@router.post("/webhooks/paybr")
def receive_paybr_webhook(
    payload: WebhookPayload,
    service: Annotated[WebhookService, Depends(get_webhook_service)],
) -> JSONResponse:
    event = _to_domain_event(payload)
    try:
        status = service.handle_event(event)
    except Exception:
        logger.exception("Falha ao processar webhook PayBr %s", payload.event_id)
        return JSONResponse({"status": "error"}, status_code=500)
    return JSONResponse({"status": status}, status_code=200)


@router.get("/restaurants/{restaurant_id}/balance")
def get_restaurant_balance(
    restaurant_id: int,
    read_session: Annotated[Session, Depends(get_read_session)],
    cache: Annotated[BalanceCache, Depends(get_cache)],
) -> dict[str, object]:
    cached = cache.get(restaurant_id)
    if cached is not None:
        return cached

    balance = read_session.get(RestaurantBalance, restaurant_id)
    if balance is None:
        raise HTTPException(status_code=404, detail="Restaurante não encontrado.")
    payload = build_balance_payload(balance)
    cache.set(restaurant_id, payload)
    return payload
