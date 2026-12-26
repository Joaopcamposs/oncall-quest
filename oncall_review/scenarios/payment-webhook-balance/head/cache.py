import json
from typing import Protocol

BALANCE_CACHE_TTL_SECONDS = 600


class KeyValueStore(Protocol):
    def get(self, key: str) -> str | None: ...
    def setex(self, key: str, ttl_seconds: int, value: str) -> None: ...
    def delete(self, key: str) -> None: ...


class BalanceCache:
    def __init__(
        self, store: KeyValueStore, ttl_seconds: int = BALANCE_CACHE_TTL_SECONDS
    ) -> None:
        self._store = store
        self._ttl_seconds = ttl_seconds

    @staticmethod
    def key(restaurant_id: int) -> str:
        return f"restaurant:{restaurant_id}:balance"

    def get(self, restaurant_id: int) -> dict[str, object] | None:
        raw = self._store.get(self.key(restaurant_id))
        return None if raw is None else json.loads(raw)

    def set(self, restaurant_id: int, payload: dict[str, object]) -> None:
        self._store.setex(
            self.key(restaurant_id), self._ttl_seconds, json.dumps(payload)
        )

    def delete(self, restaurant_id: int) -> None:
        self._store.delete(self.key(restaurant_id))
