"""Servidor da central: página, estado em JSON e o relógio da missão."""

import asyncio
import logging
import time
from collections import deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from central.chat import Chat
from central.metrics import Metrics
from central.probes import ROUTES, Panel, Traffic
from central.story import SCRIPT, START_MINUTES

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
STATIC = Path("central/static")
TITLE = "Entregaí: noite de repasse"
# Pausa máxima pedida pelo verificador, caso ele morra no meio.
PAUSE_LIMIT = 150.0


class Verification(BaseModel):
    """Aviso do verificador."""

    state: Literal["running", "passed", "failed"]


class War:
    """Estado vivo da sala de guerra."""

    def __init__(self) -> None:
        """Prepara conversa, métricas e tráfego."""
        self.started = time.monotonic()
        self.metrics = Metrics()
        self.traffic = Traffic(self.metrics)
        self.panel = Panel(self.traffic)
        self.chat = Chat(SCRIPT, START_MINUTES)
        self.paused = asyncio.Event()
        self.paused_at = 0.0
        self.verification: str | None = None
        self.was_bad = False
        self.history: deque[dict[str, float]] = deque(maxlen=120)

    def states(self, now: float) -> set[str]:
        """O que está acontecendo agora, para a conversa reagir."""
        total = self.metrics.total(now)
        bad = total.count >= 10 and (total.error_rate >= 0.08 or total.p95 >= 2.0)
        stuck = (self.panel.pending or 0) >= 10 and self.panel.paid_minute == 0
        good = total.count >= 40 and total.error_rate < 0.01 and (self.panel.pending or 99) < 10
        self.was_bad = self.was_bad or bad or stuck
        if self.verification == "running":
            return {"verificando"}
        states: set[str] = set()
        if self.verification == "passed":
            states.add("aprovado")
        if self.verification == "failed":
            states.add("reprovado")
        if bad:
            states.add("ruim")
        if stuck:
            states.add("parado")
        if self.panel.duplicated:
            states.add("dobrado")
        if good and self.was_bad:
            states.add("melhorou")
        return states

    def set_verification(self, state: str) -> None:
        """Pausa o movimento enquanto o verificador mede e retoma depois."""
        self.verification = state
        if state == "running":
            self.paused.set()
            self.paused_at = time.monotonic()
        else:
            self.paused.clear()
            self.metrics.clear()

    async def clockwork(self) -> None:
        """Um passo por segundo: conversa, histórico e fim de pausa esquecida."""
        step = 0
        while True:
            now = time.monotonic()
            if self.paused.is_set() and now - self.paused_at > PAUSE_LIMIT:
                self.set_verification("failed")
            self.chat.tick(now, now - self.started, self.states(now))
            step += 1
            if step % 3 == 0 and not self.paused.is_set():
                total = self.metrics.total(now)
                self.history.append(
                    {"rps": total.rps, "errors": total.error_rate * 100, "p95": total.p95}
                )
            await asyncio.sleep(1)

    def snapshot(self) -> dict[str, object]:
        """Tudo que a página precisa."""
        now = time.monotonic()
        return {
            "title": TITLE,
            "board_title": "O que o portal está vendo",
            "p95_limit": 2.0,
            "clock": self.chat.clock(now - self.started),
            "paused": self.paused.is_set(),
            "messages": [asdict(m) for m in self.chat.messages],
            "routes": [asdict(r) for r in self.metrics.by_route(now, ROUTES)],
            "history": list(self.history),
            "cards": self.panel.cards(),
        }


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Liga o relógio, o movimento e o painel."""
    war = War()
    app.state.war = war
    tasks = [
        asyncio.create_task(war.clockwork()),
        asyncio.create_task(war.traffic.run(war.paused)),
        asyncio.create_task(war.panel.run()),
    ]
    yield
    for task in tasks:
        task.cancel()


app = FastAPI(title="Central", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC))


@app.get("/")
def page() -> FileResponse:
    """A sala de guerra."""
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    """No ar."""
    return {"status": "ok"}


@app.get("/api/state")
async def state() -> dict[str, object]:
    """Estado atual."""
    return app.state.war.snapshot()


@app.post("/internal/verification")
async def verification(body: Verification) -> dict[str, str]:
    """Usado só pelo verificador."""
    app.state.war.set_verification(body.state)
    return {"status": "ok"}
