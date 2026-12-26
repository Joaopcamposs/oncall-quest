"""Fila de repasses a pagar."""

from redis import Redis

QUEUE = "payouts:queue"


class PayoutQueue:
    """Publicação e consumo da fila."""

    def __init__(self, redis_url: str) -> None:
        """Conecta no Redis."""
        self.redis = Redis.from_url(redis_url, decode_responses=True)

    def publish(self, payout_id: int) -> None:
        """Coloca um repasse novo na fila."""
        self.redis.lpush(QUEUE, payout_id)

    def take(self, timeout_seconds: int) -> int | None:
        """Próximo repasse da fila, na ordem de chegada; `None` se não houver."""
        item = self.redis.brpop([QUEUE], timeout=timeout_seconds)
        return int(item[1]) if item else None

    def give_back(self, payout_id: int) -> None:
        """Devolve um repasse que não saiu, para ele não se perder."""
        self.redis.rpush(QUEUE, payout_id)
