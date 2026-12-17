"""Cliente do Gemini e exceções de disponibilidade e validação de chave."""

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError

KEY_ERROR_CODES = (400, 401, 403)


class LlmKeyInvalidError(Exception):
    """Chave do Gemini recusada ou revogada pelo provedor."""


class LlmUnavailableError(Exception):
    """Falha, timeout ou indisponibilidade do Gemini ou da configuração no servidor."""


class GeminiClient:
    """Cliente fino sobre o SDK oficial `google-genai`, com timeout curto e saída estruturada."""

    def __init__(self, model: str, timeout_seconds: float) -> None:
        """Guarda modelo e timeout (em segundos) para criar clientes efêmeros por chamada."""
        self._model = model
        self._timeout_seconds = timeout_seconds

    def _build_client(self, api_key: str) -> genai.Client:
        """Instancia o cliente `google-genai` com a chave no header e timeout em ms."""
        timeout_ms = max(1, int(self._timeout_seconds * 1000))
        return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_ms))

    def validate_key(self, api_key: str) -> None:
        """Valida a chave com uma chamada mínima ao modelo; nunca inclui a chave nos erros."""
        if not api_key or not api_key.strip():
            raise LlmKeyInvalidError("Chave do Gemini inválida.")
        client = self._build_client(api_key)
        try:
            client.models.generate_content(
                model=self._model,
                contents="ok",
                config=types.GenerateContentConfig(max_output_tokens=1),
            )
        except genai_errors.APIError as exc:
            if exc.code in KEY_ERROR_CODES:
                raise LlmKeyInvalidError("Chave do Gemini inválida.") from None
            raise LlmUnavailableError("LLM indisponível no momento.") from exc
        except (httpx.HTTPError, TimeoutError, OSError) as exc:
            raise LlmUnavailableError("LLM indisponível no momento.") from exc

    def generate_json(
        self,
        api_key: str,
        system: str,
        prompt: str,
        schema: type[BaseModel],
        max_output_tokens: int,
    ) -> BaseModel:
        """Gera saída JSON validada pelo `schema` Pydantic, usando a chave do jogador."""
        if not api_key or not api_key.strip():
            raise LlmKeyInvalidError("Chave do Gemini inválida.")
        client = self._build_client(api_key)
        try:
            response = client.models.generate_content(
                model=self._model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    response_schema=schema,
                    max_output_tokens=max_output_tokens,
                ),
            )
        except genai_errors.APIError as exc:
            if exc.code in KEY_ERROR_CODES:
                raise LlmKeyInvalidError("Chave do Gemini inválida.") from None
            raise LlmUnavailableError("LLM indisponível no momento.") from exc
        except (httpx.HTTPError, TimeoutError, OSError) as exc:
            raise LlmUnavailableError("LLM indisponível no momento.") from exc

        parsed = response.parsed
        if isinstance(parsed, schema):
            return parsed
        if response.text is not None:
            try:
                return schema.model_validate_json(response.text)
            except (ValidationError, ValueError, TypeError) as exc:
                raise LlmUnavailableError("Resposta do LLM fora do formato esperado.") from exc
        raise LlmUnavailableError("Resposta vazia do LLM.")
