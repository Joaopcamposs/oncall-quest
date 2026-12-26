"""Cliente do banco parceiro (documentação em BANCO.md)."""

import time
from dataclasses import dataclass

import httpx


class BankError(Exception):
    """O banco não confirmou a operação."""

    def __init__(self, message: str, status: int | None = None) -> None:
        """Guarda o status HTTP, quando houve resposta."""
        super().__init__(message)
        self.status = status


@dataclass(frozen=True, slots=True)
class Transfer:
    """Transferência feita pelo banco."""

    transfer_id: str


class BankClient:
    """Chamadas HTTP ao banco."""

    def __init__(self, base_url: str) -> None:
        """Mantém um cliente HTTP com conexões reaproveitadas."""
        self.http = httpx.Client(base_url=base_url, timeout=5.0)

    @staticmethod
    def _error(response: httpx.Response) -> BankError:
        """Erro com o motivo informado pelo banco."""
        try:
            reason = response.json()["error"]
        except (ValueError, KeyError):
            reason = response.reason_phrase
        return BankError(f"{response.status_code} {reason}", response.status_code)

    def transfer(
        self, pix_key: str, amount_cents: int, reference: str, idempotency_key: str
    ) -> Transfer:
        """Pede um PIX."""
        try:
            response = self.http.post(
                "/transfers",
                headers={"Idempotency-Key": idempotency_key},
                json={"pix_key": pix_key, "amount_cents": amount_cents, "reference": reference},
            )
        except httpx.HTTPError as error:
            raise BankError(f"sem resposta do banco ({type(error).__name__})") from error
        if response.is_error:
            raise self._error(response)
        return Transfer(transfer_id=response.json()["transfer_id"])

    def account_status(self, pix_key: str) -> str:
        """Situação da conta da chave; insiste um pouco se o banco pedir calma."""
        for attempt in (1, 2, 3):
            try:
                response = self.http.get(f"/accounts/{pix_key}")
            except httpx.HTTPError as error:
                raise BankError(f"sem resposta do banco ({type(error).__name__})") from error
            if response.status_code != 429 or attempt == 3:
                break
            time.sleep(0.3 * attempt)
        if response.is_error:
            raise self._error(response)
        return response.json()["status"]
