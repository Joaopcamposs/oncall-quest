"""Cliente do provedor de frete (serviço de terceiro)."""

from dataclasses import dataclass

import httpx


class FreightUnavailable(Exception):
    """O provedor não respondeu."""


@dataclass(frozen=True, slots=True)
class Quote:
    """Cotação emitida pelo provedor."""

    quote_id: str
    price_cents: int


class FreightClient:
    """Cotações de frete por HTTP."""

    def __init__(self, base_url: str) -> None:
        """Mantém um cliente HTTP com conexões reaproveitadas."""
        self.http = httpx.Client(base_url=base_url, timeout=10.0)

    def quote(self, origin_cep: str, destination_cep: str, weight_grams: int) -> Quote:
        """Cotação para um pedido; tenta de novo uma vez se a conexão falhar."""
        body = {
            "origin_cep": origin_cep,
            "destination_cep": destination_cep,
            "weight_grams": weight_grams,
        }
        for attempt in (1, 2):
            try:
                response = self.http.post("/quotes", json=body)
                response.raise_for_status()
                data = response.json()
                return Quote(quote_id=data["quote_id"], price_cents=data["price_cents"])
            except httpx.ConnectError as error:
                if attempt == 2:
                    raise FreightUnavailable(str(error)) from error
            except httpx.HTTPError as error:
                raise FreightUnavailable(str(error)) from error
        raise FreightUnavailable("sem resposta do provedor")
