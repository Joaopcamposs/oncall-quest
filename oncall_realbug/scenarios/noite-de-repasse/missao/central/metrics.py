"""Medições do ponto de vista de quem usa o sistema, numa janela curta."""

from collections import deque
from dataclasses import dataclass

# Segundos considerados nos números "de agora".
WINDOW = 15.0


@dataclass(frozen=True, slots=True)
class Sample:
    """Uma requisição feita pelos clientes."""

    at: float
    route: str
    ok: bool
    seconds: float


@dataclass(frozen=True, slots=True)
class RouteStats:
    """Resumo de uma rota na janela."""

    route: str
    rps: float
    error_rate: float
    p95: float
    count: int


class Metrics:
    """Guarda as requisições recentes e resume por rota."""

    def __init__(self) -> None:
        """Começa vazio."""
        self.samples: deque[Sample] = deque()

    def add(self, sample: Sample) -> None:
        """Registra uma requisição terminada."""
        self.samples.append(sample)

    def clear(self) -> None:
        """Esquece o que passou (usado quando o tráfego volta de uma pausa)."""
        self.samples.clear()

    def _recent(self, now: float) -> list[Sample]:
        """Descarta o que saiu da janela."""
        while self.samples and self.samples[0].at < now - WINDOW:
            self.samples.popleft()
        return list(self.samples)

    @staticmethod
    def summarize(route: str, samples: list[Sample]) -> RouteStats:
        """Taxa, erros e p95 de um conjunto de requisições."""
        if not samples:
            return RouteStats(route=route, rps=0.0, error_rate=0.0, p95=0.0, count=0)
        ordered = sorted(s.seconds for s in samples)
        failed = sum(1 for s in samples if not s.ok)
        return RouteStats(
            route=route,
            rps=len(samples) / WINDOW,
            error_rate=failed / len(samples),
            p95=ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))],
            count=len(samples),
        )

    def total(self, now: float) -> RouteStats:
        """Resumo de todas as rotas."""
        return Metrics.summarize("tudo", self._recent(now))

    def by_route(self, now: float, routes: list[str]) -> list[RouteStats]:
        """Resumo de cada rota pedida, na ordem dada."""
        recent = self._recent(now)
        return [Metrics.summarize(route, [s for s in recent if s.route == route]) for route in routes]
