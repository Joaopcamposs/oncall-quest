"""Provedor de frete simulado: terceiro, lento por natureza. Nada para corrigir aqui."""

import asyncio
import random
import uuid
import zlib
from collections import OrderedDict

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# Cotações emitidas que o provedor ainda lembra.
MEMORY = 50_000


class QuoteRequest(BaseModel):
    """Pedido de cotação."""

    origin_cep: str
    destination_cep: str
    weight_grams: int


class QuoteResponse(BaseModel):
    """Cotação emitida."""

    quote_id: str
    price_cents: int


class Provider:
    """Calcula o preço e demora como o provedor de verdade."""

    def __init__(self) -> None:
        """Começa sem chamadas em andamento."""
        self.busy = 0
        self.issued: OrderedDict[str, int] = OrderedDict()

    async def quote(self, request: QuoteRequest) -> QuoteResponse:
        """Cotação com a latência do provedor: pior com mais chamadas ao mesmo tempo."""
        self.busy += 1
        try:
            delay = 1.5 + random.random() * 0.4 + 0.02 * self.busy
            await asyncio.sleep(min(delay, 3.0))
        finally:
            self.busy -= 1
        key = f"{request.origin_cep}:{request.destination_cep}:{request.weight_grams}"
        result = QuoteResponse(quote_id=uuid.uuid4().hex, price_cents=500 + zlib.crc32(key.encode()) % 1500)
        self.issued[result.quote_id] = result.price_cents
        if len(self.issued) > MEMORY:
            self.issued.popitem(last=False)
        return result


provider = Provider()
app = FastAPI(title="Provedor de frete")


@app.get("/health")
def health() -> dict[str, str]:
    """No ar."""
    return {"status": "ok"}


@app.post("/quotes")
async def create_quote(request: QuoteRequest) -> QuoteResponse:
    """Emite uma cotação."""
    return await provider.quote(request)


@app.get("/quotes/{quote_id}")
def read_quote(quote_id: str) -> QuoteResponse:
    """Cotação emitida antes (conferência de fatura)."""
    price = provider.issued.get(quote_id)
    if price is None:
        raise HTTPException(404, "Cotação desconhecida.")
    return QuoteResponse(quote_id=quote_id, price_cents=price)
