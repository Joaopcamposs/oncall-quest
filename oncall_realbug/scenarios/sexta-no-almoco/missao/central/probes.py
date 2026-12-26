"""Tráfego dos clientes da Entregaí e os números que o painel mostra."""

import asyncio
import random
import time

import httpx
import psycopg
from redis.asyncio import Redis

from central.metrics import Metrics, Sample

API = "http://api:8000"
FREIGHT = "http://frete:8000"
REDIS = "redis://redis:6379/0"
DATABASE = "postgresql://central:central@db:5432/entregai?application_name=central"

ROUTES = ["pedir", "restaurantes", "cardápio", "acompanhar"]
# Requisições por segundo em cada rota, antes e depois do movimento do almoço.
CALM = {"pedir": 1.5, "restaurantes": 2.0, "cardápio": 1.0, "acompanhar": 0.5}
RUSH = {"pedir": 6.0, "restaurantes": 4.0, "cardápio": 2.0, "acompanhar": 1.0}
RUSH_AFTER = 30.0


class Customers:
    """Gera os pedidos e as consultas que os clientes fariam."""

    def __init__(self, metrics: Metrics) -> None:
        """Usa as métricas como destino do que mediu."""
        self.metrics = metrics
        self.client = httpx.AsyncClient(
            base_url=API, timeout=10.0, limits=httpx.Limits(max_connections=200)
        )
        self.menus: dict[int, list[int]] = {}
        self.orders: list[int] = []
        self.tasks: set[asyncio.Task[None]] = set()

    async def request(self, route: str) -> None:
        """Faz uma requisição da rota e registra o resultado."""
        start = time.monotonic()
        ok = False
        try:
            restaurant = random.randint(1, 30)
            if route == "pedir":
                ok = await self.order(restaurant)
            elif route == "restaurantes":
                ok = (await self.client.get("/restaurants")).status_code == 200
            elif route == "cardápio":
                ok = (await self.client.get(f"/restaurants/{restaurant}/menu")).status_code == 200
            elif self.orders:
                order_id = random.choice(self.orders[-50:])
                ok = (await self.client.get(f"/orders/{order_id}")).status_code == 200
            else:
                return
        except httpx.HTTPError:
            ok = False
        self.metrics.add(Sample(time.monotonic(), route, ok, time.monotonic() - start))

    async def order(self, restaurant: int) -> bool:
        """Monta um carrinho com itens do cardápio do restaurante e confirma."""
        # Os ids do cardápio seguem a ordem dos restaurantes: 3 seções de 4 itens cada.
        first = (restaurant - 1) * 12 + 1
        items = [
            {"menu_item_id": item, "quantity": random.randint(1, 2)}
            for item in random.sample(range(first, first + 12), random.randint(1, 3))
        ]
        body = {
            "restaurant_id": restaurant,
            "customer_cep": f"{random.randint(1_000_000, 99_999_999):08d}",
            "items": items,
        }
        response = await self.client.post("/orders", json=body)
        if response.status_code != 201:
            return False
        self.orders.append(response.json()["id"])
        del self.orders[:-200]
        return True

    def fire(self, route: str) -> None:
        """Dispara sem esperar a resposta: cliente não faz fila educada."""
        if len(self.tasks) > 300:
            return
        task = asyncio.create_task(self.request(route))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def run(self, paused: asyncio.Event, started: float) -> None:
        """Mantém o ritmo de cada rota enquanto não estiver em pausa."""
        step = 0.05
        owed = dict.fromkeys(ROUTES, 0.0)
        while True:
            await asyncio.sleep(step)
            if paused.is_set():
                continue
            rates = RUSH if time.monotonic() - started > RUSH_AFTER else CALM
            for route in ROUTES:
                owed[route] += rates[route] * step
                if owed[route] >= 1:
                    owed[route] -= 1
                    self.fire(route)


class Panel:
    """Lê, a cada poucos segundos, o que o painel mostra além das rotas."""

    def __init__(self) -> None:
        """Começa sem leitura."""
        self.connections: int | None = None
        self.queue: int | None = None
        self.freight_seconds: float | None = None
        self.api_started_at: str | None = None
        self.restarts = 0

    async def run(self) -> None:
        """Atualiza as leituras para sempre; o que falhar fica sem valor."""
        redis = Redis.from_url(REDIS)
        async with httpx.AsyncClient(timeout=10.0) as client:
            while True:
                await asyncio.gather(
                    self.read_database(), self.read_queue(redis), self.read_api(client),
                    self.read_freight(client),
                )
                await asyncio.sleep(3)

    async def read_database(self) -> None:
        """Conexões abertas pela aplicação."""
        try:
            async with await psycopg.AsyncConnection.connect(DATABASE, connect_timeout=3) as conn:
                cursor = await conn.execute(
                    "SELECT count(*) FROM pg_stat_activity WHERE usename = 'entregai'"
                )
                row = await cursor.fetchone()
                self.connections = row[0] if row else None
        except psycopg.Error:
            self.connections = None

    async def read_queue(self, redis: Redis) -> None:
        """Pedidos esperando o worker."""
        try:
            self.queue = await redis.llen("orders:confirmed")
        except Exception:
            self.queue = None

    async def read_api(self, client: httpx.AsyncClient) -> None:
        """Percebe quando a API reiniciou."""
        try:
            started = (await client.get(f"{API}/health", timeout=3.0)).json()["started_at"]
        except (httpx.HTTPError, ValueError, KeyError):
            return
        if self.api_started_at and started != self.api_started_at:
            self.restarts += 1
        self.api_started_at = started

    async def read_freight(self, client: httpx.AsyncClient) -> None:
        """Tempo que o provedor de frete leva agora."""
        body = {"origin_cep": "01001000", "destination_cep": "20040002", "weight_grams": 700}
        start = time.monotonic()
        try:
            (await client.post(f"{FREIGHT}/quotes", json=body)).raise_for_status()
            self.freight_seconds = time.monotonic() - start
        except httpx.HTTPError:
            self.freight_seconds = None

    def cards(self) -> list[dict[str, str]]:
        """Cartões do painel, já formatados."""
        def show(value: object) -> str:
            """Traço quando não há leitura."""
            return "sem leitura" if value is None else str(value)

        freight = None
        if self.freight_seconds is not None:
            freight = f"{self.freight_seconds:.1f} s".replace(".", ",")
        return [
            {"label": "Conexões da Entregaí no banco", "value": show(self.connections), "note": "limite combinado: 10"},
            {"label": "Pedidos na fila do worker", "value": show(self.queue), "note": "esperando envio"},
            {"label": "Provedor de frete", "value": show(freight), "note": "uma cotação, agora"},
        ]
