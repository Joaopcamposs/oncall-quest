"""API de pedidos da Entregaí."""

import logging
import time
import traceback
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.db import Database
from app.events import OrderEvents
from app.freight import FreightClient, FreightUnavailable
from app.models import Order, Restaurant
from app.orders import OrderService, UnknownRestaurant
from app.pricing import OrderPricing, UnknownMenuItem
from app.restaurants import RestaurantQueries
from app.schemas import MenuSectionOut, NewOrder, OrderOut, RestaurantOut
from app.settings import Settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("entregai.api")

settings = Settings.from_env()
database = Database(settings)
service = OrderService(
    OrderPricing(FreightClient(settings.freight_url)), OrderEvents(settings.redis_url)
)
started_at = datetime.now(UTC).isoformat()

app = FastAPI(title="Entregaí: pedidos")

SessionDep = Annotated[Session, Depends(database.session)]


class ErrorLog:
    """Resumo de uma falha numa linha só: o erro e o último ponto do código da aplicação."""

    @staticmethod
    def describe(error: Exception) -> str:
        """`Tipo: mensagem (arquivo:linha em função)`."""
        own = [f for f in traceback.extract_tb(error.__traceback__) if "/srv/app/" in f.filename]
        where = f" ({own[-1].filename[5:]}:{own[-1].lineno} em {own[-1].name})" if own else ""
        message = str(error).split("\n")[0]
        return f"{type(error).__module__}.{type(error).__name__}: {message}{where}"


@app.middleware("http")
async def access_log(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Uma linha por requisição, com o status e a duração; falha inesperada vira 500."""
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as error:
        logger.error(
            "%s %s falhou: %s", request.method, request.url.path, ErrorLog.describe(error)
        )
        response = JSONResponse({"detail": "Erro interno."}, status_code=500)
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


@app.get("/restaurants", response_model=list[RestaurantOut])
def list_restaurants(session: SessionDep) -> list[Restaurant]:
    """Restaurantes abertos."""
    return RestaurantQueries.list_all(session)


@app.get("/restaurants/{restaurant_id}/menu", response_model=list[MenuSectionOut])
def restaurant_menu(restaurant_id: int, session: SessionDep) -> list[MenuSectionOut]:
    """Cardápio de um restaurante."""
    return RestaurantQueries.menu(session, restaurant_id)


@app.post("/orders", status_code=201, response_model=OrderOut)
def create_order(order: NewOrder, session: SessionDep) -> Order:
    """Confirma um pedido e devolve o total ao cliente."""
    try:
        return service.place(session, order)
    except UnknownRestaurant:
        raise HTTPException(404, "Restaurante não encontrado.") from None
    except UnknownMenuItem:
        raise HTTPException(422, "Item fora do cardápio.") from None
    except FreightUnavailable as error:
        logger.warning("frete indisponível: %s", error)
        raise HTTPException(502, "Não conseguimos cotar o frete.") from None


@app.get("/orders/{order_id}", response_model=OrderOut)
def get_order(order_id: int, session: SessionDep) -> Order:
    """Acompanhamento de um pedido."""
    order = OrderService.find(session, order_id)
    if order is None:
        raise HTTPException(404, "Pedido não encontrado.")
    return order
