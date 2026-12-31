"""API dos repasses: entregas avisadas e o portal dos restaurantes."""

import logging
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.bank import BankClient, BankError
from app.db import Database
from app.models import Payout
from app.payout_queue import PayoutQueue
from app.payouts import PayoutService, UnknownRestaurant
from app.schemas import Delivery, PayoutOut, Statement
from app.settings import Settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("repasses.api")

settings = Settings.from_env()
database = Database(settings)
service = PayoutService(BankClient(settings.bank_url), PayoutQueue(settings.redis_url))
started_at = datetime.now(UTC).isoformat()

app = FastAPI(title="Entregaí: repasses")

SessionDep = Annotated[Session, Depends(database.session)]


@app.middleware("http")
async def access_log(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Uma linha por requisição, com o status e a duração."""
    start = time.perf_counter()
    response = await call_next(request)
    if request.url.path != "/health":
        elapsed = (time.perf_counter() - start) * 1000
        logger.info(
            "%s %s %s %.0fms", request.method, request.url.path, response.status_code, elapsed
        )
    return response


@app.get("/health")
def health() -> dict[str, str]:
    """O processo está no ar."""
    return {"status": "ok", "started_at": started_at}


@app.post("/deliveries", status_code=201, response_model=PayoutOut)
def register_delivery(delivery: Delivery, session: SessionDep) -> Payout:
    """Aviso de pedido entregue: gera o repasse ao restaurante."""
    try:
        return service.register(session, delivery)
    except UnknownRestaurant:
        raise HTTPException(404, "Restaurante não encontrado.") from None


@app.get("/payouts/{payout_id}", response_model=PayoutOut)
def get_payout(payout_id: int, session: SessionDep) -> Payout:
    """Um repasse."""
    payout = session.get(Payout, payout_id)
    if payout is None:
        raise HTTPException(404, "Repasse não encontrado.")
    return payout


@app.get("/restaurants/{restaurant_id}/statement")
def statement(restaurant_id: int, session: SessionDep) -> Statement:
    """Extrato do portal do restaurante."""
    try:
        return service.statement(session, restaurant_id)
    except UnknownRestaurant:
        raise HTTPException(404, "Restaurante não encontrado.") from None
    except BankError as error:
        logger.error("extrato do restaurante %s sem o banco: %s", restaurant_id, error)
        raise HTTPException(503, "Não conseguimos consultar o banco agora.") from None
