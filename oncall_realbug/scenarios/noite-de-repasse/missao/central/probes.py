"""Movimento de entregas e do portal, e os números que o painel mostra."""

import asyncio
import os
import random
import time
from collections import Counter

import httpx
import psycopg
from redis.asyncio import Redis

from central.metrics import Metrics, Sample

API = "http://api:8000"
BANK = "http://banco:8000"
REDIS = "redis://redis:6379/0"
DATABASE = "postgresql://central:central@db:5432/repasses?application_name=central"

ROUTES = ["extrato", "entrega"]
RATES = {"extrato": 3.0, "entrega": 1.0}
# Repasses do lote da noite, enviados de uma vez quando a central sobe.
BATCH = 30
# Com essa fila de pendentes o sistema de entregas segura os avisos novos.
PENDING_CAP = 60


class Traffic:
    """Restaurantes olhando o portal e entregas chegando."""

    def __init__(self, metrics: Metrics) -> None:
        """Usa as métricas como destino do que mediu."""
        self.metrics = metrics
        self.client = httpx.AsyncClient(
            base_url=API, timeout=10.0, limits=httpx.Limits(max_connections=100)
        )
        self.tasks: set[asyncio.Task[None]] = set()
        self.pending = 0
        self.sequence = int(time.time())

    async def deliver(self, order_ref: str, restaurant: int) -> bool:
        """Avisa um pedido entregue."""
        response = await self.client.post(
            "/deliveries",
            json={
                "restaurant_id": restaurant,
                "order_ref": order_ref,
                "amount_cents": random.randint(1500, 9000),
            },
        )
        return response.status_code == 201

    async def batch(self) -> None:
        """O lote da noite; a referência fixa impede duplicar se a central reiniciar."""
        rng = random.Random(3)
        for number in range(BATCH):
            restaurant = 7 if number == 0 else rng.randint(1, 40)
            try:
                await self.deliver(f"lote-{number}", restaurant)
            except httpx.HTTPError:
                return

    async def request(self, route: str) -> None:
        """Faz uma requisição e registra o resultado."""
        start = time.monotonic()
        try:
            if route == "extrato":
                restaurant = random.randint(1, 40)
                response = await self.client.get(f"/restaurants/{restaurant}/statement")
                ok = response.status_code == 200
            else:
                self.sequence += 1
                ok = await self.deliver(f"pedido-{self.sequence}", random.randint(1, 40))
        except httpx.HTTPError:
            ok = False
        self.metrics.add(Sample(time.monotonic(), route, ok, time.monotonic() - start))

    def fire(self, route: str) -> None:
        """Dispara sem esperar a resposta."""
        if len(self.tasks) > 200:
            return
        task = asyncio.create_task(self.request(route))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def run(self, paused: asyncio.Event) -> None:
        """O lote e depois o ritmo normal, parando durante a verificação."""
        await self.batch()
        step = 0.05
        owed = dict.fromkeys(ROUTES, 0.0)
        while True:
            await asyncio.sleep(step)
            if paused.is_set():
                continue
            for route in ROUTES:
                owed[route] += RATES[route] * step
                if owed[route] >= 1:
                    owed[route] -= 1
                    if route == "extrato" or self.pending < PENDING_CAP:
                        self.fire(route)


class Panel:
    """Lê, a cada poucos segundos, o que o painel mostra além das rotas."""

    def __init__(self, traffic: Traffic) -> None:
        """Começa sem leitura."""
        self.traffic = traffic
        self.pending: int | None = None
        self.paid_minute: int | None = None
        self.queue: int | None = None
        self.bank_rate: float | None = None
        self.bank_limited: int | None = None
        self.duplicated = 0

    async def run(self) -> None:
        """Atualiza as leituras para sempre; o que falhar fica sem valor."""
        redis = Redis.from_url(REDIS)
        async with httpx.AsyncClient(timeout=10.0) as client:
            while True:
                await asyncio.gather(
                    self.read_database(), self.read_queue(redis), self.read_bank(client)
                )
                await asyncio.sleep(3)

    async def read_database(self) -> None:
        """Repasses pendentes e pagos no último minuto."""
        try:
            async with await psycopg.AsyncConnection.connect(DATABASE, connect_timeout=3) as conn:
                cursor = await conn.execute(
                    "SELECT count(*) FILTER (WHERE status = 'pending'), "
                    "count(*) FILTER (WHERE paid_at > now() - interval '1 minute') FROM payouts"
                )
                row = await cursor.fetchone()
                self.pending, self.paid_minute = row if row else (None, None)
                self.traffic.pending = self.pending or 0
        except psycopg.Error:
            self.pending = self.paid_minute = None

    async def read_queue(self, redis: Redis) -> None:
        """Mensagens esperando o worker."""
        try:
            self.queue = await redis.llen("payouts:queue")
        except Exception:
            self.queue = None

    async def read_bank(self, client: httpx.AsyncClient) -> None:
        """Uso do limite e repasses transferidos mais de uma vez."""
        try:
            panel = {"X-Bank-Internal": os.environ.get("BANK_INTERNAL_TOKEN", "")}
            stats = (await client.get(f"{BANK}/internal/stats", headers=panel)).raise_for_status().json()
            ledger = (await client.get(f"{BANK}/internal/ledger", headers=panel)).raise_for_status().json()
        except (httpx.HTTPError, ValueError):
            self.bank_rate = self.bank_limited = None
            return
        self.bank_rate = stats["per_second"]
        self.bank_limited = stats["limited"]
        counts = Counter(t["reference"] for t in ledger)
        self.duplicated = sum(1 for n in counts.values() if n > 1)

    def cards(self) -> list[dict[str, str]]:
        """Cartões do painel, já formatados."""
        def show(value: object) -> str:
            """Traço quando não há leitura."""
            return "sem leitura" if value is None else str(value)

        rate = None if self.bank_rate is None else f"{self.bank_rate:.0f}/s"
        return [
            {"label": "Repasses pendentes", "value": show(self.pending), "note": "aguardando pagamento"},
            {"label": "Pagos no último minuto", "value": show(self.paid_minute), "note": "repasses"},
            {"label": "Fila do worker", "value": show(self.queue), "note": "mensagens"},
            {"label": "Chamadas ao banco", "value": show(rate), "note": "limite da empresa: 20/s"},
            {"label": "Recusadas pelo limite", "value": show(self.bank_limited), "note": "desde que o banco subiu"},
        ]
