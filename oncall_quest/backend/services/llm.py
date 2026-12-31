"""Cliente do Gemini e exceções de disponibilidade e chave."""

import logging

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

KEY_AUTH_CODES = (401, 403)


class LlmKeyInvalidError(Exception):
    """Chave do Gemini recusada ou revogada pelo provedor."""


class LlmServerDisabledError(Exception):
    """Recurso de LLM desligado neste servidor (sem `LLM_KEY_SECRET`)."""


class LlmUnavailableError(Exception):
    """Falha, timeout ou indisponibilidade do Gemini na comunicação com o provedor."""


class GeminiClient:
    """Cliente fino sobre o SDK oficial `google-genai`, com timeout curto e saída estruturada."""

    def __init__(
        self,
        model: str,
        timeout_seconds: float,
        thinking_level: str = "minimal",
    ) -> None:
        """Guarda modelo, timeout (em segundos) e nível de raciocínio para clientes efêmeros."""
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._thinking_level = self._parse_thinking_level(thinking_level)
        self._thinking_unsupported = False

    def _build_client(self, api_key: str) -> genai.Client:
        """Instancia o cliente `google-genai` com a chave no header e timeout em ms."""
        timeout_ms = max(1, int(self._timeout_seconds * 1000))
        return genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_ms))

    def validate_key(self, api_key: str) -> None:
        """Valida a chave consultando os metadados do modelo; nunca inclui a chave nos erros."""
        if not api_key or not api_key.strip():
            raise LlmKeyInvalidError("Chave do Gemini inválida.")
        client = self._build_client(api_key)
        try:
            client.models.get(model=self._model)
        except genai_errors.APIError as exc:
            raise self._translate_api_error(exc) from None
        except (httpx.HTTPError, TimeoutError, OSError) as exc:
            logger.warning(
                "Falha de rede/timeout ao validar chave no Gemini: %s", type(exc).__name__
            )
            raise LlmUnavailableError("LLM indisponível no momento.") from exc

    def generate_json(
        self,
        api_key: str,
        system: str,
        prompt: str,
        schema: type[BaseModel],
        max_output_tokens: int,
        temperature: float | None = None,
    ) -> BaseModel:
        """Gera saída JSON validada pelo `schema` Pydantic, usando a chave do jogador."""
        if not api_key or not api_key.strip():
            raise LlmKeyInvalidError("Chave do Gemini inválida.")
        client = self._build_client(api_key)
        use_thinking = self._thinking_level is not None and not self._thinking_unsupported
        try:
            response = client.models.generate_content(
                model=self._model,
                contents=prompt,
                config=self._build_config(
                    system=system,
                    schema=schema,
                    max_output_tokens=max_output_tokens,
                    include_thinking=use_thinking,
                    temperature=temperature,
                ),
            )
        except genai_errors.APIError as exc:
            if use_thinking and self._is_thinking_error(exc):
                logger.warning(
                    "Modelo %s rejeitou thinking_level=%s; repetindo sem thinking_config.",
                    self._model,
                    self._thinking_level.value if self._thinking_level else "",
                )
                self._thinking_unsupported = True
                try:
                    response = client.models.generate_content(
                        model=self._model,
                        contents=prompt,
                        config=self._build_config(
                            system=system,
                            schema=schema,
                            max_output_tokens=max_output_tokens,
                            include_thinking=False,
                            temperature=temperature,
                        ),
                    )
                except genai_errors.APIError as retry_exc:
                    raise self._translate_api_error(retry_exc) from None
                except (httpx.HTTPError, TimeoutError, OSError) as retry_exc:
                    logger.warning(
                        "Falha de rede/timeout ao chamar Gemini: %s",
                        type(retry_exc).__name__,
                    )
                    raise LlmUnavailableError("LLM indisponível no momento.") from retry_exc
            else:
                raise self._translate_api_error(exc) from None
        except (httpx.HTTPError, TimeoutError, OSError) as exc:
            logger.warning("Falha de rede/timeout ao chamar Gemini: %s", type(exc).__name__)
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

    def _translate_api_error(self, exc: genai_errors.APIError) -> Exception:
        """Diferencia erro de chave de falha do Gemini e registra aviso sem vazar segredo."""
        if GeminiClient._is_key_error(exc):
            return LlmKeyInvalidError("Chave do Gemini inválida.")
        if exc.code == 404:
            logger.warning(
                "Modelo não encontrado (%s): %s code=%s status=%s",
                self._model,
                type(exc).__name__,
                exc.code,
                exc.status,
            )
        else:
            logger.warning(
                "Falha na chamada ao Gemini: %s code=%s status=%s",
                type(exc).__name__,
                exc.code,
                exc.status,
            )
        return LlmUnavailableError("LLM indisponível no momento.")

    def _build_config(
        self,
        system: str,
        schema: type[BaseModel],
        max_output_tokens: int,
        include_thinking: bool,
        temperature: float | None = None,
    ) -> types.GenerateContentConfig:
        """Monta a configuração de geração estruturada, incluindo `thinking_config` se ativo."""
        thinking_config = (
            types.ThinkingConfig(thinking_level=self._thinking_level)
            if include_thinking and self._thinking_level is not None
            else None
        )
        return types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=schema,
            max_output_tokens=max_output_tokens,
            temperature=temperature,
            thinking_config=thinking_config,
        )

    @staticmethod
    def _parse_thinking_level(raw: str) -> types.ThinkingLevel | None:
        """Converte o texto de `LLM_THINKING_LEVEL` no enum do SDK (`off`/`none` desliga)."""
        normalized = raw.strip().lower()
        if normalized in ("", "off", "none"):
            return None
        return types.ThinkingLevel(normalized.upper())

    @staticmethod
    def _is_thinking_error(exc: genai_errors.APIError) -> bool:
        """Indica se o erro 400 do Gemini rejeitou o `thinking_config` para o modelo."""
        return (
            exc.code == 400 and isinstance(exc.message, str) and "thinking" in exc.message.lower()
        )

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
