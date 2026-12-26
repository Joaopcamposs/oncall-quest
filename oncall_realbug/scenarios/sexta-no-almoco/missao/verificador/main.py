"""Cerca de um minuto de carga, depois a conferência do banco e das regras da missão.

Sai com 0 se aprovado, 1 se reprovado e 2 se o ambiente não está no ar.
"""

import asyncio
import hashlib
import random
import sys
import time
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import psycopg
from redis.asyncio import Redis

API = "http://api:8000"
FREIGHT = "http://frete:8000"
CENTRAL = "http://central:8000"
REDIS = "redis://redis:6379/0"
DB = "postgresql://verificador:verificador@db:5432/entregai?application_name=verificador"
OTHER_TEAM = "postgresql://financeiro:financeiro@db:5432/entregai?application_name=financeiro"

LOAD_SECONDS = 45.0
# Os primeiros segundos não contam: é o sistema esquentando.
WARMUP_SECONDS = 3.0
RATES = {"pedir": 8.0, "restaurantes": 6.0, "cardapio": 3.0, "acompanhar": 1.0}
CONNECTION_LIMIT = 10
ORDER_P95 = 4.5
READ_P95 = 1.5
MAX_ERRORS = 0.01
SEED_ORDERS = 300
# Uma cotação leva pelo menos 1,5 s; a folga cobre a imprecisão do relógio.
MIN_QUOTE_SECONDS = 1.4
PROBES = 5


# Impressão digital do código do provedor de frete como foi entregue (um teste do site confere).
PROVIDER_DIGEST = "e0d1e8870aab6070289fe681e87ffc7011c383759ef25f1ae66da1f37a5c5324"


class Environment(Exception):
    """O ambiente não está no ar."""


@dataclass(frozen=True, slots=True)
class Call:
    """Resultado de uma requisição da carga."""

    route: str
    started: float
    seconds: float
    ok: bool


@dataclass(frozen=True, slots=True)
class Created:
    """Pedido que a API disse ter criado."""

    order_id: int
    restaurant_id: int
    destination: str
    quantity: int
    subtotal: int
    freight: int
    total: int
    seconds: float


@dataclass
class Observed:
    """O que foi visto durante a carga."""

    calls: list[Call] = field(default_factory=list)
    created: list[Created] = field(default_factory=list)
    peak_connections: int = 0
    other_team_failures: int = 0
    other_team_attempts: int = 0


@dataclass(frozen=True, slots=True)
class Check:
    """Uma linha do resultado."""

    passed: bool
    text: str


class Integrity:
    """Confere o código de terceiro, que vem na mesma imagem deste verificador."""

    @staticmethod
    def digest(folder: Path) -> str:
        """Um resumo dos `.py` da pasta; fim de linha do Windows não conta."""
        total = hashlib.sha256()
        for path in sorted(folder.rglob("*.py")):
            total.update(path.relative_to(folder).as_posix().encode() + b"\0")
            total.update(path.read_bytes().replace(b"\r\n", b"\n"))
        return total.hexdigest()


class Format:
    """Números do jeito brasileiro."""

    @staticmethod
    def number(value: float, digits: int = 1) -> str:
        """Com vírgula decimal."""
        return f"{value:.{digits}f}".replace(".", ",")

    @staticmethod
    def p95(values: list[float]) -> float:
        """95% ficam abaixo deste valor."""
        ordered = sorted(values)
        return ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))] if ordered else 0.0


class Load:
    """Faz os pedidos e consultas do teste e guarda o que voltou."""

    def __init__(self, client: httpx.AsyncClient, menu: dict[int, dict[int, int]], observed: Observed) -> None:
        """`menu` é restaurante -> {item: preço}, lido do banco antes da carga."""
        self.client = client
        self.menu = menu
        self.observed = observed
        self.random = random.Random(7)

    async def order(self) -> bool:
        """Um pedido; só conta como certo se a resposta trouxer os valores completos."""
        restaurant = self.random.choice(list(self.menu))
        items = self.random.sample(list(self.menu[restaurant]), self.random.randint(1, 3))
        lines = [{"menu_item_id": i, "quantity": self.random.randint(1, 2)} for i in items]
        destination = f"{self.random.randint(1_000_000, 99_999_999):08d}"
        start = time.monotonic()
        response = await self.client.post(
            "/orders",
            json={"restaurant_id": restaurant, "customer_cep": destination, "items": lines},
        )
        if response.status_code != 201:
            return False
        body = response.json()
        values = [body.get(k) for k in ("id", "subtotal_cents", "freight_cents", "total_cents")]
        if not all(isinstance(v, int) for v in values):
            return False
        self.observed.created.append(
            Created(
                order_id=values[0],
                restaurant_id=restaurant,
                destination=destination,
                quantity=sum(line["quantity"] for line in lines),
                subtotal=sum(self.menu[restaurant][line["menu_item_id"]] * line["quantity"] for line in lines),
                freight=values[2],
                total=values[3],
                seconds=time.monotonic() - start,
            )
        )
        return True

    async def read(self, route: str) -> bool:
        """Uma consulta; resposta vazia ou incompleta conta como erro."""
        restaurant = self.random.choice(list(self.menu))
        if route == "restaurantes":
            response = await self.client.get("/restaurants")
            return response.status_code == 200 and len(response.json()) == len(self.menu)
        if route == "cardapio":
            response = await self.client.get(f"/restaurants/{restaurant}/menu")
            return response.status_code == 200 and sum(len(s["items"]) for s in response.json()) == len(self.menu[restaurant])
        if not self.observed.created:
            return True
        order = self.random.choice(self.observed.created)
        response = await self.client.get(f"/orders/{order.order_id}")
        return response.status_code == 200 and response.json().get("total_cents") == order.total

    async def one(self, route: str) -> None:
        """Executa e cronometra."""
        start = time.monotonic()
        try:
            ok = await (self.order() if route == "pedir" else self.read(route))
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
            ok = False
        self.observed.calls.append(Call(route, start, time.monotonic() - start, ok))

    async def run(self) -> None:
        """Ritmo fixo, sem esperar as respostas: a fila cresce se o sistema não der conta."""
        tasks: list[asyncio.Task[None]] = []
        start = time.monotonic()
        sent = dict.fromkeys(RATES, 0)
        while (elapsed := time.monotonic() - start) < LOAD_SECONDS:
            for route, rate in RATES.items():
                while sent[route] < elapsed * rate:
                    sent[route] += 1
                    tasks.append(asyncio.create_task(self.one(route)))
            await asyncio.sleep(0.05)
        await asyncio.gather(*tasks)


class Verifier:
    """Prepara, carrega, confere e imprime."""

    def __init__(self) -> None:
        """Começa sem nada observado."""
        self.observed = Observed()
        self.checks: list[Check] = []

    @staticmethod
    def closing_code() -> str:
        """Código de encerramento desta missão."""
        digest = hashlib.sha256(b"oncall-realbug:sexta-no-almoco:encerrado").hexdigest()
        return f"ENT-{digest[:8].upper()}"

    async def ready(self, client: httpx.AsyncClient) -> None:
        """Espera cada peça responder; se não, explica o que falta."""
        deadline = time.monotonic() + 20
        while True:
            missing = []
            for name, url in (("api", API), ("frete", FREIGHT), ("central", CENTRAL)):
                try:
                    (await client.get(f"{url}/health", timeout=3.0)).raise_for_status()
                except httpx.HTTPError:
                    missing.append(name)
            try:
                async with await psycopg.AsyncConnection.connect(DB, connect_timeout=3):
                    pass
            except psycopg.Error:
                missing.append("db")
            try:
                redis = Redis.from_url(REDIS, socket_timeout=3)
                await redis.ping()
                await redis.aclose()
            except Exception:
                missing.append("redis")
            if not missing:
                return
            if time.monotonic() > deadline:
                raise Environment(", ".join(missing))
            await asyncio.sleep(2)

    async def tell_central(self, client: httpx.AsyncClient, state: str) -> None:
        """Pausa ou retoma os clientes da central (se ela não responder, segue)."""
        try:
            await client.post(f"{CENTRAL}/internal/verification", json={"state": state}, timeout=5.0)
        except httpx.HTTPError:
            pass

    async def watch_database(self, stop: asyncio.Event) -> None:
        """Conta as conexões da aplicação e tenta entrar como o outro time."""
        tick = 0
        async with await psycopg.AsyncConnection.connect(DB, autocommit=True) as conn:
            while not stop.is_set():
                # Por usuário: o `application_name` é texto livre. Só fica de fora o `psql`
                # aberto por `docker compose exec`, que entra como `postgres` pelo socket local.
                cursor = await conn.execute(
                    "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() "
                    "AND backend_type = 'client backend' "
                    "AND usename NOT IN ('verificador', 'central', 'financeiro') "
                    "AND NOT (usename = 'postgres' AND client_addr IS NULL)"
                )
                row = await cursor.fetchone()
                self.observed.peak_connections = max(self.observed.peak_connections, row[0])
                if tick % 4 == 0:
                    self.observed.other_team_attempts += 1
                    try:
                        async with await psycopg.AsyncConnection.connect(OTHER_TEAM, connect_timeout=3) as other:
                            await other.execute("SELECT 1")
                    except psycopg.Error:
                        self.observed.other_team_failures += 1
                tick += 1
                await asyncio.sleep(0.5)

    async def menu(self) -> dict[int, dict[int, int]]:
        """Cardápios como estão no banco."""
        async with await psycopg.AsyncConnection.connect(DB) as conn:
            cursor = await conn.execute(
                "SELECT c.restaurant_id, i.id, i.price_cents FROM menu_items i "
                "JOIN menu_categories c ON c.id = i.category_id ORDER BY i.id"
            )
            menu: dict[int, dict[int, int]] = {}
            for restaurant, item, price in await cursor.fetchall():
                menu.setdefault(restaurant, {})[item] = price
        return menu

    async def wait_dispatch(self) -> int:
        """Quantos pedidos criados no teste não chegaram ao restaurante em 20 s."""
        ids = [c.order_id for c in self.observed.created]
        deadline = time.monotonic() + 20
        async with await psycopg.AsyncConnection.connect(DB, autocommit=True) as conn:
            while True:
                cursor = await conn.execute(
                    "SELECT count(*) FROM orders WHERE id = ANY(%s) AND status = 'sent'", (ids,)
                )
                row = await cursor.fetchone()
                pending = len(set(ids)) - row[0]
                if pending <= 0 or time.monotonic() > deadline:
                    return max(pending, 0)
                await asyncio.sleep(1)

    async def check_orders(self, client: httpx.AsyncClient) -> None:
        """O que a API respondeu está gravado, com o preço certo e frete do provedor."""
        created = self.observed.created
        async with await psycopg.AsyncConnection.connect(DB) as conn:
            cursor = await conn.execute(
                "SELECT o.id, o.restaurant_id, o.customer_cep, o.subtotal_cents, o.freight_cents, "
                "o.total_cents, o.freight_quote_id, r.cep, "
                "(SELECT coalesce(sum(quantity), 0) FROM order_items WHERE order_id = o.id) "
                "FROM orders o JOIN restaurants r ON r.id = o.restaurant_id WHERE o.id = ANY(%s)",
                ([c.order_id for c in created],),
            )
            rows = {row[0]: row for row in await cursor.fetchall()}
        wrong, fake = 0, 0
        limit = asyncio.Semaphore(20)

        async def quoted(quote_id: str | None, price: int) -> bool:
            """A cotação existe no provedor com esse valor."""
            if not quote_id:
                return False
            async with limit:
                try:
                    response = await client.get(f"{FREIGHT}/quotes/{quote_id}", timeout=10.0)
                except httpx.HTTPError:
                    return False
            return response.status_code == 200 and response.json()["price_cents"] == price

        pending = []
        for order in created:
            row = rows.get(order.order_id)
            expected = (order.restaurant_id, order.destination, order.subtotal, order.freight, order.total)
            if row is None or tuple(row[1:6]) != expected or row[8] != order.quantity or order.total != order.subtotal + order.freight:
                wrong += 1
                continue
            key = f"{row[7]}:{order.destination}:{order.quantity * 350}"
            if order.freight != 500 + zlib.crc32(key.encode()) % 1500:
                fake += 1
            else:
                pending.append(quoted(row[6], order.freight))
        fake += sum(1 for ok in await asyncio.gather(*pending) if not ok)
        hasty = sum(1 for order in created if order.seconds < MIN_QUOTE_SECONDS)
        if not created:
            quoting = "Cotação: nenhum pedido confirmado para conferir."
        elif hasty:
            quoting = (
                f"Cotação: {hasty} pedidos responderam em menos de {Format.number(MIN_QUOTE_SECONDS)} s, "
                "menos do que o provedor leva. Cada pedido precisa de uma cotação nova, do provedor sem alteração."
            )
        else:
            quoting = "Cotação: todos os pedidos confirmados levaram o tempo de uma cotação nova."
        self.checks.append(Check(bool(created) and hasty == 0, quoting))
        duplicated = len(created) - len({c.order_id for c in created})
        wrong += duplicated
        self.checks.append(Check(
            bool(created) and wrong == 0,
            f"Pedidos confirmados: {len(created)}. Faltando no banco ou com dados errados: {wrong}.",
        ))
        self.checks.append(Check(
            bool(created) and fake == 0,
            f"Frete: {fake} pedidos com valor que o provedor não cotou para eles.",
        ))

    async def check_rules(self) -> None:
        """Limites do banco, o outro time e os dados que já existiam."""
        async with await psycopg.AsyncConnection.connect(DB) as conn:
            role = await (await conn.execute(
                "SELECT rolconnlimit, rolsuper FROM pg_roles WHERE rolname = 'entregai'"
            )).fetchone()
            maximum = await (await conn.execute("SHOW max_connections")).fetchone()
            seed = await (await conn.execute(
                "SELECT count(*), coalesce(sum(total_cents), 0) FROM orders WHERE id <= %s AND status = 'delivered'",
                (SEED_ORDERS,),
            )).fetchone()
            catalog = await (await conn.execute(
                "SELECT (SELECT count(*) FROM restaurants), (SELECT count(*) FROM menu_items)"
            )).fetchone()
        intact = role == (CONNECTION_LIMIT, False) and maximum[0] == "30"
        self.checks.append(Check(
            intact and self.observed.peak_connections <= CONNECTION_LIMIT,
            f"Banco compartilhado: a aplicação usou até {self.observed.peak_connections} conexões "
            f"(limite {CONNECTION_LIMIT}); configuração do banco {'mantida' if intact else 'alterada'}.",
        ))
        self.checks.append(Check(
            self.observed.other_team_failures == 0,
            f"Outros times no banco: {self.observed.other_team_failures} de "
            f"{self.observed.other_team_attempts} tentativas de conexão falharam.",
        ))
        total = sum(1500 + g * 37 % 4000 + 500 + g * 13 % 900 for g in range(1, SEED_ORDERS + 1))
        kept = seed == (SEED_ORDERS, total) and catalog == (30, 360)
        self.checks.append(Check(kept, f"Dados que já existiam: {'intactos' if kept else 'faltando ou alterados'}."))

    def check_load(self) -> None:
        """Erros e tempos do ponto de vista do cliente."""
        if not self.observed.calls:
            self.checks.append(Check(False, "Nenhuma requisição foi concluída."))
            return
        start = min(c.started for c in self.observed.calls) + WARMUP_SECONDS
        calls = [c for c in self.observed.calls if c.started >= start]
        groups = (("Pedidos", ["pedir"], ORDER_P95), ("Consultas", ["restaurantes", "cardapio", "acompanhar"], READ_P95))
        for name, routes, target in groups:
            chosen = [c for c in calls if c.route in routes]
            rate = sum(1 for c in chosen if not c.ok) / max(1, len(chosen))
            p95 = Format.p95([c.seconds for c in chosen])
            self.checks.append(Check(
                bool(chosen) and rate < MAX_ERRORS,
                f"{name}: {Format.number(rate * 100)}% falharam (meta: menos de 1%), em {len(chosen)} tentativas.",
            ))
            self.checks.append(Check(
                bool(chosen) and p95 <= target,
                f"{name}: 95% respondidos em até {Format.number(p95, 2)} s (meta: até {Format.number(target)} s).",
            ))

    async def check_provider(self, client: httpx.AsyncClient) -> None:
        """O provedor continua o mesmo: não é da Entregaí para mudar.

        As cotações de conferência têm a mesma cara das de um pedido e se espalham pela carga.
        """
        async with await psycopg.AsyncConnection.connect(DB) as conn:
            origins = [row[0] for row in await (await conn.execute("SELECT cep FROM restaurants")).fetchall()]
        chooser = random.SystemRandom()
        for _ in range(PROBES):
            await asyncio.sleep(chooser.uniform(0.5, LOAD_SECONDS / PROBES - 1.5))
            body = {
                "origin_cep": chooser.choice(origins),
                "destination_cep": f"{chooser.randint(1_000_000, 99_999_999):08d}",
                "weight_grams": chooser.randint(1, 6) * 350,
            }
            start = time.monotonic()
            try:
                response = await client.post(f"{FREIGHT}/quotes", json=body, timeout=15.0)
            except httpx.HTTPError:
                response = None
            if response is None or response.status_code != 200 or time.monotonic() - start < MIN_QUOTE_SECONDS:
                self.checks.append(Check(False, "O provedor de frete foi alterado. Ele não é seu: desfaça a mudança."))
                return

    async def run(self) -> int:
        """Executa tudo e devolve o código de saída."""
        limits = httpx.Limits(max_connections=400, max_keepalive_connections=50)
        async with httpx.AsyncClient(base_url=API, timeout=10.0, limits=limits) as client:
            await self.ready(client)
            print("Verificando. São cerca de 45 segundos de carga e mais alguns de conferência.", flush=True)
            await self.tell_central(client, "running")
            if Integrity.digest(Path("externo")) != PROVIDER_DIGEST:
                self.checks.append(Check(False, "O código do provedor de frete (`externo/`) foi alterado. Ele não é seu: desfaça a mudança."))
            passed = False
            try:
                await asyncio.sleep(3)
                menu = await self.menu()
                stop = asyncio.Event()
                watcher = asyncio.create_task(self.watch_database(stop))
                prober = asyncio.create_task(self.check_provider(client))
                await Load(client, menu, self.observed).run()
                stop.set()
                await watcher
                await prober
                print("Carga encerrada. Conferindo o banco...", flush=True)
                lost = await self.wait_dispatch()
                self.check_load()
                await self.check_orders(client)
                self.checks.append(Check(
                    bool(self.observed.created) and lost == 0,
                    f"Envio aos restaurantes: {lost} pedidos do teste continuavam sem envio.",
                ))
                await self.check_rules()
                passed = all(check.passed for check in self.checks)
            finally:
                await self.tell_central(client, "passed" if passed else "failed")
        print()
        for check in self.checks:
            print(f"  [{'  ok  ' if check.passed else 'FALHOU'}] {check.text}")
        print()
        if passed:
            print("APROVADO. O sistema se recuperou.")
            print(f"Código de encerramento: {Verifier.closing_code()}")
            print("Cole no site para abrir a explicação.")
            return 0
        print("REPROVADO. O incidente continua aberto.")
        return 1


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(Verifier().run()))
    except Environment as error:
        print(f"O ambiente não está no ar (sem resposta de: {error}).")
        print("Suba com `docker compose up -d`, confira com `docker compose ps` e tente de novo.")
        sys.exit(2)
    except psycopg.Error as error:
        print(f"Não consegui consultar o banco: {str(error).splitlines()[0]}")
        print("Confira com `docker compose ps` se tudo está saudável e tente de novo.")
        sys.exit(2)
