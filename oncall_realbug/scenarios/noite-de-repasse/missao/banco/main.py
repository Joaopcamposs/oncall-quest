"""PIX de um banco parceiro simulado. Terceiro: nada para corrigir aqui (ver BANCO.md)."""

import asyncio
import json
import os
import secrets
import time
import uuid
import zlib
from collections import Counter
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Header, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

LEDGER = Path("/dados/extrato.jsonl")
RATE = 20.0
# Credencial das rotas do painel do banco, que não fazem parte do contrato.
INTERNAL_TOKEN = os.environ.get("BANK_INTERNAL_TOKEN", "")
# Contas encerradas antes do plantão.
CLOSED_SEED = {f"financeiro+{n}@restaurante.example" for n in (7, 19, 31)}


class TransferRequest(BaseModel):
    """Pedido de PIX."""

    pix_key: str
    amount_cents: int
    reference: str


class CloseAccount(BaseModel):
    """Encerramento de conta (uso interno do banco)."""

    pix_key: str


class Bank:
    """Extrato em disco, contas encerradas e o limite de chamadas."""

    def __init__(self) -> None:
        """Recarrega o que já aconteceu."""
        self.transfers: list[dict[str, object]] = []
        self.by_key: dict[str, dict[str, object]] = {}
        self.seen: set[str] = set()
        self.closed = set(CLOSED_SEED)
        self.tokens = RATE
        self.refilled = time.monotonic()
        self.calls = 0
        self.limited = 0
        # Tentativas de transferência por chave.
        self.attempts: Counter[str] = Counter()
        self.recent: list[float] = []
        LEDGER.parent.mkdir(parents=True, exist_ok=True)
        if LEDGER.exists():
            for line in LEDGER.read_text().splitlines():
                self.load(json.loads(line))

    def load(self, entry: dict[str, object]) -> None:
        """Aplica uma linha do arquivo."""
        if "closed" in entry:
            self.closed.add(str(entry["closed"]))
            return
        self.transfers.append(entry)
        self.by_key[str(entry["idempotency_key"])] = entry
        self.seen.add(str(entry["reference"]))

    def save(self, entry: dict[str, object]) -> None:
        """Grava e aplica."""
        with LEDGER.open("a") as file:
            file.write(json.dumps(entry) + "\n")
        self.load(entry)

    def allow(self) -> bool:
        """Balde de fichas: 20 chamadas por segundo; as recusadas também contam."""
        now = time.monotonic()
        self.tokens = min(RATE, self.tokens + (now - self.refilled) * RATE)
        self.refilled = now
        self.calls += 1
        self.recent.append(now)
        del self.recent[: -2000]
        allowed = self.tokens >= 1
        self.tokens = max(self.tokens - 1, -RATE)
        if not allowed:
            self.limited += 1
        return allowed

    def per_second(self) -> float:
        """Chamadas por segundo nos últimos 10 segundos."""
        since = time.monotonic() - 10
        return sum(1 for at in self.recent if at >= since) / 10


class Errors:
    """Respostas de erro do banco."""

    @staticmethod
    def reply(status: int, reason: str) -> JSONResponse:
        """`{"error": ...}`."""
        headers = {"Retry-After": "1"} if status == 429 else None
        return JSONResponse({"error": reason}, status_code=status, headers=headers)


bank = Bank()
app = FastAPI(title="Banco parceiro")


@app.middleware("http")
async def panel_only(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Sem a credencial, `/internal/*` é como uma rota que não existe."""
    if request.url.path.startswith("/internal"):
        given = request.headers.get("x-bank-internal", "").encode()
        if not INTERNAL_TOKEN or not secrets.compare_digest(given, INTERNAL_TOKEN.encode()):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
    return await call_next(request)


@app.get("/health")
def health() -> dict[str, str]:
    """No ar."""
    return {"status": "ok"}


@app.post("/transfers", response_model=None)
async def create_transfer(
    request: TransferRequest, idempotency_key: str = Header()
) -> dict[str, object] | JSONResponse:
    """Faz um PIX."""
    bank.attempts[request.pix_key] += 1
    if not bank.allow():
        await asyncio.sleep(0.015)
        return Errors.reply(429, "limite de chamadas excedido")
    if request.pix_key in bank.closed:
        return Errors.reply(422, "conta encerrada")
    previous = bank.by_key.get(idempotency_key)
    if previous is not None:
        if previous["amount_cents"] != request.amount_cents or previous["pix_key"] != request.pix_key:
            return Errors.reply(409, "Idempotency-Key usada com outros dados")
        return previous
    draw = zlib.crc32(request.reference.encode())
    first = request.reference not in bank.seen
    bank.seen.add(request.reference)
    # Instabilidades do banco, sorteadas pela referência: uma por transferência, na primeira vez.
    if first and draw % 10 == 3:
        return Errors.reply(503, "serviço indisponível")
    await asyncio.sleep(0.09)
    entry: dict[str, object] = {
        "transfer_id": uuid.uuid4().hex,
        "idempotency_key": idempotency_key,
        "reference": request.reference,
        "pix_key": request.pix_key,
        "amount_cents": request.amount_cents,
    }
    bank.save(entry)
    if first and draw % 8 == 5:
        return Errors.reply(504, "tempo esgotado")
    return entry


@app.get("/transfers", response_model=None)
def list_transfers(reference: str) -> list[dict[str, object]] | JSONResponse:
    """Transferências de uma referência."""
    if not bank.allow():
        return Errors.reply(429, "limite de chamadas excedido")
    return [t for t in bank.transfers if t["reference"] == reference]


@app.get("/accounts/{pix_key}", response_model=None)
async def account(pix_key: str) -> dict[str, str] | JSONResponse:
    """Situação da conta."""
    if not bank.allow():
        return Errors.reply(429, "limite de chamadas excedido")
    await asyncio.sleep(0.03)
    return {"status": "encerrada" if pix_key in bank.closed else "ativa"}


# Rotas internas do banco (painel dele). Não fazem parte da API contratada.


@app.post("/internal/close", include_in_schema=False)
def close_account(body: CloseAccount) -> dict[str, str]:
    """Encerra uma conta."""
    bank.save({"closed": body.pix_key})
    return {"status": "ok"}


@app.get("/internal/closed", include_in_schema=False)
def closed_accounts() -> list[str]:
    """Chaves de contas encerradas."""
    return sorted(bank.closed)


@app.get("/internal/ledger", include_in_schema=False)
def ledger() -> list[dict[str, object]]:
    """Tudo o que foi transferido."""
    return bank.transfers


@app.get("/internal/stats", include_in_schema=False)
def stats() -> dict[str, object]:
    """Uso do limite e tentativas por chave."""
    return {
        "calls": bank.calls,
        "limited": bank.limited,
        "per_second": bank.per_second(),
        "attempts": dict(bank.attempts),
    }
