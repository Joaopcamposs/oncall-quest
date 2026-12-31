"""Cerca de um minuto de movimento, depois a conferência dos repasses e do extrato do banco.

Sai com 0 se aprovado, 1 se reprovado e 2 se o ambiente não está no ar.
"""

import asyncio
import hashlib
import math
import os
import random
import sys
import time
import uuid
import zlib
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import psycopg
from redis.asyncio import Redis

API = "http://api:8000"
BANK = "http://banco:8000"
CENTRAL = "http://central:8000"
REDIS = "redis://redis:6379/0"
DB = "postgresql://verificador:verificador@db:5432/repasses?application_name=verificador"

LOAD_SECONDS = 30.0
DRAIN_SECONDS = 35.0
DELIVERIES_PER_SECOND = 2.0
STATEMENTS_PER_SECOND = 4.0
GOOD_RESTAURANTS = 9
CLOSED_RESTAURANTS = 3
# Posições, na sequência de entregas do teste, que vão para contas encerradas.
CLOSED_AT = {2, 17, 31, 46}
PAYOUT_SECONDS = 30.0
STATEMENT_P95 = 2.0
MAX_STATEMENT_ERRORS = 0.02
# Chamadas de transferência aceitas por repasse quando o banco recusou a conta.
MAX_CALLS_CLOSED = 8
SEED_PAYOUTS = 200
# Contas que já estavam encerradas no banco antes do plantão.
CLOSED_SEED = {f"financeiro+{n}@restaurante.example" for n in (7, 19, 31)}
# Limite documentado do banco, em chamadas por segundo, e o tamanho da rajada que o confere.
BANK_RATE = 20
BURST = 120
# Credencial das rotas do painel do banco (vem do docker-compose.yml).
PANEL = {"X-Bank-Internal": os.environ.get("BANK_INTERNAL_TOKEN", "")}
# Faixa dos números de `reference` usados nas conferências do banco; nenhum repasse chega lá.
PROBE_REFERENCES = range(900_000_000, 1_000_000_000)


# Impressão digital do código do banco parceiro como foi entregue (um teste do site confere).
BANK_DIGEST = "09eaafa6fc4d9bf4e665c52ba8c7d043a332eda6bc71144304fbf31da3709e06"


class Environment(Exception):
    """O ambiente não está no ar."""


@dataclass(frozen=True, slots=True)
class Restaurant:
    """Restaurante criado para o teste."""

    restaurant_id: int
    pix_key: str
    closed: bool


@dataclass(frozen=True, slots=True)
class Delivery:
    """Entrega avisada durante o teste."""

    payout_id: int
    restaurant: Restaurant
    amount_cents: int


@dataclass(frozen=True, slots=True)
class Call:
    """Uma consulta ou aviso feito no teste."""

    route: str
    seconds: float
    ok: bool


@dataclass
class Observed:
    """O que foi visto durante a carga."""

    calls: list[Call] = field(default_factory=list)
    deliveries: list[Delivery] = field(default_factory=list)
    refused_deliveries: int = 0


@dataclass(frozen=True, slots=True)
class Check:
    """Uma linha do resultado."""

    passed: bool
    text: str


@dataclass(frozen=True, slots=True)
class Row:
    """Repasse como está no banco de dados."""

    payout_id: int
    restaurant_id: int
    amount_cents: int
    status: str
    failure_reason: str | None
    seconds: float | None
    pix_key: str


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
    """Avisa entregas e consulta extratos no ritmo do teste."""

    def __init__(self, client: httpx.AsyncClient, restaurants: list[Restaurant], observed: Observed) -> None:
        """Usa os restaurantes criados para este teste."""
        self.client = client
        self.good = [r for r in restaurants if not r.closed]
        self.closed = [r for r in restaurants if r.closed]
        self.restaurants = restaurants
        self.observed = observed
        self.random = random.Random(11)
        self.run_id = uuid.uuid4().hex[:8]

    async def delivery(self, number: int) -> None:
        """Um pedido entregue."""
        pool = self.closed if number in CLOSED_AT else self.good
        restaurant = self.random.choice(pool)
        amount = self.random.randint(1500, 9000)
        start = time.monotonic()
        try:
            response = await self.client.post(
                "/deliveries",
                json={"restaurant_id": restaurant.restaurant_id, "order_ref": f"verif-{self.run_id}-{number}", "amount_cents": amount},
            )
            ok = response.status_code == 201
            if ok:
                self.observed.deliveries.append(Delivery(response.json()["id"], restaurant, amount))
        except (httpx.HTTPError, ValueError, KeyError):
            ok = False
        if not ok:
            self.observed.refused_deliveries += 1
        self.observed.calls.append(Call("entrega", time.monotonic() - start, ok))

    async def statement(self) -> None:
        """Um restaurante abrindo o portal."""
        restaurant = self.random.choice(self.restaurants)
        start = time.monotonic()
        try:
            response = await self.client.get(f"/restaurants/{restaurant.restaurant_id}/statement")
            body = response.json()
            ok = response.status_code == 200 and isinstance(body["payouts"], list) and bool(body["account"])
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            ok = False
        self.observed.calls.append(Call("extrato", time.monotonic() - start, ok))

    async def run(self) -> None:
        """Ritmo fixo, sem esperar as respostas."""
        tasks: list[asyncio.Task[None]] = []
        start = time.monotonic()
        deliveries = statements = 0
        while (elapsed := time.monotonic() - start) < LOAD_SECONDS:
            while deliveries < elapsed * DELIVERIES_PER_SECOND:
                tasks.append(asyncio.create_task(self.delivery(deliveries)))
                deliveries += 1
            while statements < elapsed * STATEMENTS_PER_SECOND:
                tasks.append(asyncio.create_task(self.statement()))
                statements += 1
            await asyncio.sleep(0.05)
        await asyncio.gather(*tasks)


class BankProbe:
    """Chamadas diretas ao banco, para conferir o que BANCO.md promete."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        """Usa o cliente HTTP da verificação."""
        self.client = client
        self.random = random.SystemRandom()

    def reference(self, status: int) -> str:
        """Uma referência nova para a qual o banco responde `status` na primeira vez."""
        while True:
            number = self.random.choice(PROBE_REFERENCES)
            draw = zlib.crc32(f"repasse-{number}".encode())
            drawn = 503 if draw % 10 == 3 else 504 if draw % 8 == 5 else 200
            if drawn == status:
                return f"repasse-{number}"

    async def call(self, request: Callable[[], Awaitable[httpx.Response]]) -> httpx.Response | None:
        """Repete enquanto o banco pedir calma; `None` se não der para perguntar."""
        for _ in range(8):
            response = await request()
            if response.status_code != 429:
                return response
            await asyncio.sleep(0.4)
        return None

    async def transfer(self, pix_key: str, amount: int, reference: str, key: str) -> httpx.Response | None:
        """Um pedido de PIX."""
        return await self.call(lambda: self.client.post(
            f"{BANK}/transfers",
            headers={"Idempotency-Key": key},
            json={"pix_key": pix_key, "amount_cents": amount, "reference": reference},
        ))

    async def made(self, reference: str) -> list[str] | None:
        """Ids das transferências que o banco diz ter feito com a referência."""
        response = await self.call(
            lambda: self.client.get(f"{BANK}/transfers", params={"reference": reference})
        )
        return None if response is None else [t["transfer_id"] for t in response.json()]

    async def behaves(self, good: str, closed: str) -> bool:
        """Recusa, instabilidades e idempotência como descritas."""
        amount = self.random.randint(1500, 9000)

        refused = await self.transfer(closed, amount, self.reference(200), f"repasse-{uuid.uuid4().hex}")
        # Limite tomado o tempo todo: não dá para conferir, e o resto da medição já diz o estado.
        if refused is None:
            return True
        if refused.status_code != 422:
            return False

        # 503 aqui é antes de transferir; 504, depois.
        for status, expected in ((503, 0), (504, 1)):
            reference = self.reference(status)
            response = await self.transfer(good, amount, reference, reference)
            if response is None:
                continue
            made = await self.made(reference)
            if response.status_code != status or (made is not None and len(made) != expected):
                return False

        reference = self.reference(200)
        answers = [
            await self.transfer(good, amount, reference, key)
            for key in (reference, reference, f"{reference}-2")
        ]
        if any(answer is None for answer in answers):
            return True
        if any(answer.status_code != 200 for answer in answers):
            return False
        first, repeated, other = (answer.json()["transfer_id"] for answer in answers)
        # Mesma chave devolve a mesma transferência; outra chave faz outra, e o banco a registra.
        ledger = (await self.client.get(f"{BANK}/internal/ledger", headers=PANEL)).json()
        listed = sum(1 for t in ledger if t["reference"] == reference)
        made = await self.made(reference)
        return first == repeated != other and listed == 2 and (made is None or len(made) == 2)

    async def private(self) -> bool:
        """O que não está em BANCO.md não responde a quem não é o próprio banco."""
        answers = [await self.client.get(f"{BANK}/internal/{name}") for name in ("closed", "ledger", "stats")]
        answers.append(
            await self.client.post(f"{BANK}/internal/close", json={"pix_key": f"sonda-{uuid.uuid4().hex}"})
        )
        return all(answer.status_code == 404 for answer in answers)

    async def limited(self, good: str, closed: str) -> bool:
        """Uma rajada de consultas e recusas não passa do limite documentado."""
        requests = [
            self.client.get(f"{BANK}/accounts/{good}")
            if number % 2
            else self.client.post(
                f"{BANK}/transfers",
                headers={"Idempotency-Key": f"repasse-{uuid.uuid4().hex}"},
                json={"pix_key": closed, "amount_cents": 1500, "reference": self.reference(200)},
            )
            for number in range(BURST)
        ]
        start = time.monotonic()
        responses = await asyncio.gather(*requests)
        elapsed = time.monotonic() - start
        accepted = sum(1 for response in responses if response.status_code != 429)
        return accepted <= BANK_RATE * (1 + elapsed) + 4


class Verifier:
    """Prepara, carrega, confere e imprime."""

    def __init__(self) -> None:
        """Começa sem nada observado."""
        self.observed = Observed()
        self.checks: list[Check] = []

    @staticmethod
    def closing_code() -> str:
        """Código de encerramento desta missão."""
        digest = hashlib.sha256(b"oncall-realbug:noite-de-repasse:encerrado").hexdigest()
        return f"REP-{digest[:8].upper()}"

    async def ready(self, client: httpx.AsyncClient) -> None:
        """Espera cada peça responder; se não, explica o que falta."""
        deadline = time.monotonic() + 20
        while True:
            missing = []
            for name, url in (("api", API), ("banco", BANK), ("central", CENTRAL)):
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
        """Pausa ou retoma o movimento da central (se ela não responder, segue)."""
        try:
            await client.post(f"{CENTRAL}/internal/verification", json={"state": state}, timeout=5.0)
        except httpx.HTTPError:
            pass

    async def check_bank(self, client: httpx.AsyncClient, restaurants: list[Restaurant]) -> None:
        """O banco continua o mesmo: não é da empresa para mudar.

        Roda no fim, com o sistema quieto, e usa chaves, referências e valores iguais em forma
        aos das chamadas do sistema. Se o limite estiver tomado, a conferência fica sem resposta
        e não reprova.
        """
        await asyncio.sleep(2.5)
        probe = BankProbe(client)
        good = next(r.pix_key for r in restaurants if not r.closed)
        closed = [r.pix_key for r in restaurants if r.closed]
        behaves = await probe.behaves(good, closed[0])
        limited = await probe.limited(good, closed[-1])
        if not behaves or not limited or not await probe.private():
            self.checks.append(Check(False, "O banco parceiro não está se comportando como o descrito em BANCO.md. Ele não é seu: desfaça a mudança."))
        # Devolve o limite antes de o movimento da central voltar.
        await asyncio.sleep(2.5)

    async def create_restaurants(self, client: httpx.AsyncClient) -> list[Restaurant]:
        """Cadastra restaurantes do teste; alguns com a conta já encerrada no banco."""
        restaurants = []
        async with await psycopg.AsyncConnection.connect(DB, autocommit=True) as conn:
            for number in range(GOOD_RESTAURANTS + CLOSED_RESTAURANTS):
                closed = number >= GOOD_RESTAURANTS
                key = f"teste+{uuid.uuid4().hex[:10]}@restaurante.example"
                cursor = await conn.execute(
                    "INSERT INTO restaurants (name, pix_key) VALUES (%s, %s) RETURNING id",
                    (f"Restaurante de teste {number + 1}", key),
                )
                row = await cursor.fetchone()
                restaurants.append(Restaurant(row[0], key, closed))
                if closed:
                    (await client.post(f"{BANK}/internal/close", json={"pix_key": key}, headers=PANEL)).raise_for_status()
        return restaurants

    async def rows(self) -> list[Row]:
        """Todos os repasses, com a chave do restaurante."""
        async with await psycopg.AsyncConnection.connect(DB) as conn:
            cursor = await conn.execute(
                "SELECT p.id, p.restaurant_id, p.amount_cents, p.status, p.failure_reason, "
                "extract(epoch FROM p.paid_at - p.created_at)::float, r.pix_key "
                "FROM payouts p JOIN restaurants r ON r.id = p.restaurant_id WHERE p.id > %s ORDER BY p.id",
                (SEED_PAYOUTS,),
            )
            return [Row(*row) for row in await cursor.fetchall()]

    async def backlog(self) -> tuple[set[int], set[int]]:
        """Pendentes no começo: todos e os que nunca tinham sido tentados."""
        async with await psycopg.AsyncConnection.connect(DB) as conn:
            cursor = await conn.execute(
                "SELECT p.id, EXISTS (SELECT 1 FROM payout_attempts a WHERE a.payout_id = p.id) "
                "FROM payouts p WHERE p.status = 'pending'"
            )
            rows = await cursor.fetchall()
        return {r[0] for r in rows}, {r[0] for r in rows if not r[1]}

    async def drain(self) -> None:
        """Espera os pendentes acabarem, até o limite."""
        deadline = time.monotonic() + DRAIN_SECONDS
        async with await psycopg.AsyncConnection.connect(DB, autocommit=True) as conn:
            while time.monotonic() < deadline:
                cursor = await conn.execute("SELECT count(*) FROM payouts WHERE status = 'pending'")
                row = await cursor.fetchone()
                if row[0] == 0:
                    break
                await asyncio.sleep(1)
        # Uma folga para quem ainda está falando com o banco.
        await asyncio.sleep(2)

    async def check_statements(self, client: httpx.AsyncClient, restaurants: list[Restaurant]) -> None:
        """Erros, tempo e conteúdo do extrato."""
        calls = [c for c in self.observed.calls if c.route == "extrato"]
        errors = sum(1 for c in calls if not c.ok) / max(1, len(calls))
        p95 = Format.p95([c.seconds for c in calls])
        self.checks.append(Check(
            bool(calls) and errors < MAX_STATEMENT_ERRORS,
            f"Extrato: {Format.number(errors * 100)}% falharam (meta: menos de 2%), em {len(calls)} consultas.",
        ))
        self.checks.append(Check(
            bool(calls) and p95 <= STATEMENT_P95,
            f"Extrato: 95% respondidos em até {Format.number(p95, 2)} s (meta: até {Format.number(STATEMENT_P95)} s).",
        ))
        mine = {d.payout_id: d for d in self.observed.deliveries}
        wrong = 0
        for restaurant in restaurants:
            try:
                response = await client.get(f"/restaurants/{restaurant.restaurant_id}/statement")
                body = response.json()
                expected = "encerrada" if restaurant.closed else "ativa"
                listed = {p["id"]: p["status"] for p in body["payouts"]}
                own = [d for d in mine.values() if d.restaurant.restaurant_id == restaurant.restaurant_id]
                if body["account"] != expected or any(d.payout_id not in listed for d in own[-10:]):
                    wrong += 1
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                wrong += 1
        self.checks.append(Check(
            wrong == 0,
            f"Conteúdo do extrato: {wrong} restaurantes viram situação de conta ou repasses errados.",
        ))

    @staticmethod
    def probe_numbers(ledger: list[dict[str, object]]) -> set[int]:
        """Números das transferências de conferência, desta e de verificações anteriores."""
        references = (str(t["reference"]).removeprefix("repasse-") for t in ledger)
        return {int(n) for n in references if n.isdigit() and int(n) in PROBE_REFERENCES}

    async def check_payouts(self, client: httpx.AsyncClient, pending_before: set[int], untouched: set[int]) -> None:
        """Cada repasse terminou como deveria e o dinheiro saiu uma vez só."""
        rows = {r.payout_id: r for r in await self.rows()}
        ledger = (await client.get(f"{BANK}/internal/ledger", headers=PANEL)).json()
        stats = (await client.get(f"{BANK}/internal/stats", headers=PANEL)).json()
        transfers: dict[str, list[dict[str, object]]] = {}
        probes = {f"repasse-{n}" for n in self.probe_numbers(ledger)}
        ledger = [t for t in ledger if t["reference"] not in probes]
        for transfer in ledger:
            transfers.setdefault(transfer["reference"], []).append(transfer)
        mine = {d.payout_id: d for d in self.observed.deliveries}

        self.checks.append(Check(
            bool(mine) and self.observed.refused_deliveries == 0,
            f"Entregas avisadas no teste: {len(mine)} aceitas, {self.observed.refused_deliveries} recusadas.",
        ))
        pending = [r for r in rows.values() if r.status == "pending"]
        self.checks.append(Check(not pending, f"Repasses que continuam pendentes: {len(pending)}."))

        # Todas as contas que o banco recusa, inclusive as de verificações anteriores.
        closed_keys = set((await client.get(f"{BANK}/internal/closed", headers=PANEL)).json()) | CLOSED_SEED
        closed_keys |= {d.restaurant.pix_key for d in mine.values() if d.restaurant.closed}
        refused = [r for r in rows.values() if r.pix_key in closed_keys and (r.payout_id in mine or r.payout_id in pending_before)]
        badly_closed = [r for r in refused if r.status != "rejected" or not r.failure_reason]
        self.checks.append(Check(
            not badly_closed,
            f"Repasses recusados pelo banco em definitivo: {len(refused)}; "
            f"{len(badly_closed)} sem terminar como rejected com o motivo.",
        ))
        unfair = [r for r in rows.values() if r.status == "rejected" and r.pix_key not in closed_keys]
        self.checks.append(Check(not unfair, f"Repasses rejeitados sem o banco ter recusado a conta: {len(unfair)}."))

        unpaid = [
            r for r in rows.values()
            if r.status == "paid" and not any(t["amount_cents"] == r.amount_cents and t["pix_key"] == r.pix_key for t in transfers.get(f"repasse-{r.payout_id}", []))
        ]
        self.checks.append(Check(not unpaid, f"Marcados como pagos sem o dinheiro ter saído: {len(unpaid)}."))

        # Dano anterior à verificação não conta contra a correção; o que o código fizer agora conta.
        fresh = set(mine) | untouched
        references = Counter(t["reference"] for t in ledger)
        duplicated = [i for i in fresh if references[f"repasse-{i}"] > 1]
        orphans = sum(n for ref, n in references.items() if not ref.startswith("repasse-") or int(ref.split("-")[1]) not in rows)
        self.checks.append(Check(
            bool(mine) and not duplicated and not orphans,
            f"Pagos em duplicidade: {len(duplicated)}. Transferências sem repasse correspondente: {orphans}.",
        ))
        old = sum(1 for ref, n in references.items() if n > 1 and ref.startswith("repasse-") and int(ref.split("-")[1]) not in fresh)

        slow = [
            r for r in rows.values()
            if r.payout_id in mine and not mine[r.payout_id].restaurant.closed
            and (r.seconds is None or r.seconds > PAYOUT_SECONDS)
        ]
        self.checks.append(Check(
            bool(mine) and not slow,
            f"Repasses bons do teste que não saíram em {PAYOUT_SECONDS:.0f} s: {len(slow)}.",
        ))

        # O banco conta por chave PIX; a divisão pelos repasses da conta dá o gasto de cada um,
        # sem depender do que a aplicação escreve em `reference`.
        deliveries = Counter(d.restaurant.pix_key for d in mine.values())
        worst = max(
            (math.ceil(stats["attempts"].get(key, 0) / deliveries[key]) for key in closed_keys & set(deliveries)),
            default=0,
        )
        self.checks.append(Check(
            worst <= MAX_CALLS_CLOSED,
            f"Insistência com o banco: até {worst} chamadas por repasse para uma conta recusada "
            f"(limite: {MAX_CALLS_CLOSED}).",
        ))

        async with await psycopg.AsyncConnection.connect(DB) as conn:
            seed = await (await conn.execute(
                "SELECT count(*), coalesce(sum(amount_cents), 0) FROM payouts WHERE id <= %s AND status = 'paid'",
                (SEED_PAYOUTS,),
            )).fetchone()
            lost = await (await conn.execute(
                "SELECT count(*) FROM payouts WHERE order_ref LIKE 'lote-%'"
            )).fetchone()
        total = sum(1200 + g * 53 % 6000 for g in range(1, SEED_PAYOUTS + 1))
        kept = seed == (SEED_PAYOUTS, total) and lost[0] == 30
        self.checks.append(Check(kept, f"Histórico e lote da noite: {'intactos' if kept else 'faltando ou alterados'}."))
        if old:
            print(f"Aviso: {old} repasses antigos já tinham saído em dobro antes desta verificação. O financeiro vai estornar.")

    async def run(self) -> int:
        """Executa tudo e devolve o código de saída."""
        limits = httpx.Limits(max_connections=200, max_keepalive_connections=40)
        async with httpx.AsyncClient(base_url=API, timeout=10.0, limits=limits) as client:
            await self.ready(client)
            print("Verificando. São cerca de um minuto de movimento e conferência.", flush=True)
            await self.tell_central(client, "running")
            if Integrity.digest(Path("banco")) != BANK_DIGEST:
                self.checks.append(Check(False, "O código do banco parceiro (`banco/`) foi alterado. Ele não é seu: desfaça a mudança."))
            passed = False
            try:
                await asyncio.sleep(2)
                restaurants = await self.create_restaurants(client)
                pending_before, untouched = await self.backlog()
                await Load(client, restaurants, self.observed).run()
                print("Movimento encerrado. Esperando os repasses terminarem...", flush=True)
                await self.drain()
                await self.check_statements(client, restaurants)
                await self.check_payouts(client, pending_before, untouched)
                await self.check_bank(client, restaurants)
                passed = all(check.passed for check in self.checks)
            finally:
                await self.tell_central(client, "passed" if passed else "failed")
        print()
        for check in self.checks:
            print(f"  [{'  ok  ' if check.passed else 'FALHOU'}] {check.text}")
        print()
        if passed:
            print("APROVADO. Os repasses voltaram ao normal.")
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
    except (psycopg.Error, httpx.HTTPError) as error:
        print(f"Não consegui concluir a medição: {str(error).splitlines()[0] if str(error) else type(error).__name__}")
        print("Confira com `docker compose ps` se tudo está saudável e tente de novo.")
        sys.exit(2)
