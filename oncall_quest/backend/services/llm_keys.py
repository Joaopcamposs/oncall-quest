"""Armazenamento cifrado (Fernet) e prazo de expiração da chave Gemini por partida."""

import base64
import hashlib
from datetime import UTC, datetime, timedelta

from cryptography.fernet import Fernet, InvalidToken
from sqlmodel import col, select

from oncall_quest.backend.db.database import Database
from oncall_quest.backend.db.tables import GameSession, SessionLlmKey, utc_now
from oncall_quest.backend.schemas import LlmKeyStatus
from oncall_quest.backend.services.game import SessionNotFoundError

DEFAULT_LLM_KEY_TTL_SECONDS = 7200


class LlmKeyStore:
    """Cifra, grava, lê, expira e apaga chaves Gemini vinculadas a uma partida."""

    def __init__(
        self,
        database: Database,
        secret: str,
        ttl_seconds: int = DEFAULT_LLM_KEY_TTL_SECONDS,
    ) -> None:
        """Deriva a chave Fernet via SHA-256 do segredo do servidor e guarda o prazo em segundos."""
        digest = hashlib.sha256(secret.encode("utf-8")).digest()
        self._fernet = Fernet(base64.urlsafe_b64encode(digest))
        self._database = database
        self._ttl_seconds = ttl_seconds

    def ensure_session(self, session_id: str) -> None:
        """Garante que a partida existe antes de validar ou gravar uma chave."""
        with self._database.session() as db:
            if db.get(GameSession, session_id) is None:
                raise SessionNotFoundError(session_id)

    def save(self, session_id: str, api_key: str) -> LlmKeyStatus:
        """Cifra e grava a chave na sessão, retornando apenas o status mascarado e o prazo."""
        masked = self._mask_key(api_key)
        ciphertext = self._fernet.encrypt(api_key.encode("utf-8")).decode("ascii")
        expires_at = utc_now() + timedelta(seconds=self._ttl_seconds)

        with self._database.session() as db:
            stmt = select(GameSession).where(col(GameSession.id) == session_id)
            if db.get_bind().dialect.name == "postgresql":
                stmt = stmt.with_for_update()
            if db.exec(stmt).first() is None:
                raise SessionNotFoundError(session_id)
            existing = db.get(SessionLlmKey, session_id)
            if existing is None:
                db.add(
                    SessionLlmKey(
                        session_id=session_id,
                        ciphertext=ciphertext,
                        masked=masked,
                        expires_at=expires_at,
                    )
                )
            else:
                existing.ciphertext = ciphertext
                existing.masked = masked
                existing.expires_at = expires_at
            db.commit()

        return LlmKeyStatus(
            enabled=True,
            masked=masked,
            expires_at=self._format_utc(expires_at),
        )

    def status(self, session_id: str) -> LlmKeyStatus:
        """Devolve o status da chave da partida, apagando-a se já tiver expirado."""
        with self._database.session() as db:
            if db.get(GameSession, session_id) is None:
                raise SessionNotFoundError(session_id)
            row = db.get(SessionLlmKey, session_id)
            if row is None:
                return LlmKeyStatus(enabled=False)
            if self._is_expired(row.expires_at):
                db.delete(row)
                db.commit()
                return LlmKeyStatus(enabled=False)
            try:
                self._fernet.decrypt(row.ciphertext.encode("ascii"))
            except InvalidToken:
                db.delete(row)
                db.commit()
                return LlmKeyStatus(enabled=False)
            return LlmKeyStatus(
                enabled=True,
                masked=row.masked,
                expires_at=self._format_utc(row.expires_at),
            )

    def get_key(self, session_id: str) -> str | None:
        """Decifra a chave ativa em memória; devolve None se ausente ou expirada."""
        api_key, _expired = self.check_key(session_id)
        return api_key

    def check_key(self, session_id: str) -> tuple[str | None, bool]:
        """Decifra a chave ativa; devolve `(chave, expirada)` e apaga se vencida."""
        with self._database.session() as db:
            row = db.get(SessionLlmKey, session_id)
            if row is None:
                return None, False
            if self._is_expired(row.expires_at):
                db.delete(row)
                db.commit()
                return None, True
            try:
                return self._fernet.decrypt(row.ciphertext.encode("ascii")).decode("utf-8"), False
            except InvalidToken:
                db.delete(row)
                db.commit()
                return None, True

    def forget(self, session_id: str) -> None:
        """Remove a chave da partida, se existir."""
        with self._database.session() as db:
            if db.get(GameSession, session_id) is None:
                raise SessionNotFoundError(session_id)
            row = db.get(SessionLlmKey, session_id)
            if row is not None:
                db.delete(row)
                db.commit()

    @staticmethod
    def _mask_key(api_key: str) -> str:
        """Mascara a chave mantendo apenas os 4 primeiros e os 3 últimos caracteres."""
        if len(api_key) <= 7:
            return "…"
        return f"{api_key[:4]}…{api_key[-3:]}"

    @staticmethod
    def _as_utc(dt: datetime) -> datetime:
        """Normaliza datetimes ingênuos (vindos do SQLite) para UTC."""
        return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)

    @staticmethod
    def _is_expired(expires_at: datetime) -> bool:
        """Indica se o prazo da chave já venceu."""
        return utc_now() >= LlmKeyStore._as_utc(expires_at)

    @staticmethod
    def _format_utc(dt: datetime) -> str:
        """Formata o instante em ISO-8601 UTC (`...Z`) conforme o contrato."""
        return LlmKeyStore._as_utc(dt).strftime("%Y-%m-%dT%H:%M:%SZ")
