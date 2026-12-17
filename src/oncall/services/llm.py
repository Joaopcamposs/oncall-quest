"""Cliente do Gemini e exceções de disponibilidade e validação de chave."""

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError

KEY_AUTH_CODES = (401, 403)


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
            raise self._translate_api_error(exc) from None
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
            raise self._translate_api_error(exc) from None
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

    @staticmethod
    def _translate_api_error(exc: genai_errors.APIError) -> Exception:
        """Diferencia erro de chave (401/403 ou 400 de chave) de falha de serviço/requisição."""
        if GeminiClient._is_key_error(exc):
            return LlmKeyInvalidError("Chave do Gemini inválida.")
        return LlmUnavailableError("LLM indisponível no momento.")

    @staticmethod
    def _is_key_error(exc: genai_errors.APIError) -> bool:
        """Indica se o `APIError` significa chave inválida/revogada e não erro genérico."""
        if exc.code in KEY_AUTH_CODES:
            return True
        if exc.code != 400:
            return False
        if exc.status == "API_KEY_INVALID":
            return True
        if isinstance(exc.message, str) and "api key" in exc.message.lower():
            return True
        if isinstance(exc.details, dict):
            nested = exc.details.get("error")
            nested_details = nested.get("details", []) if isinstance(nested, dict) else []
            for item in [*exc.details.get("details", []), *nested_details]:
                if isinstance(item, dict) and item.get("reason") == "API_KEY_INVALID":
                    return True
        return False
