"""Fila de eventos entre a API e o worker."""

from redis import Redis

CONFIRMED_ORDERS = "orders:confirmed"


class OrderEvents:
    """Publicação e consumo dos pedidos confirmados."""

    def __init__(self, redis_url: str) -> None:
        """Conecta no Redis."""
        self.redis = Redis.from_url(redis_url, decode_responses=True)

    def publish_confirmed(self, order_id: int) -> None:
        """Avisa o worker de que há um pedido para enviar ao restaurante."""
        self.redis.lpush(CONFIRMED_ORDERS, order_id)

    def next_confirmed(self, timeout_seconds: int) -> int | None:
        """Próximo pedido da fila, na ordem de chegada; `None` se não houver."""
        item = self.redis.brpop([CONFIRMED_ORDERS], timeout=timeout_seconds)
        return int(item[1]) if item else None
