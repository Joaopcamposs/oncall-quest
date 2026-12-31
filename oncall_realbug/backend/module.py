"""Ponto de registro do módulo na shell (contrato em docs/MODULES.md, na raiz do repo)."""

from dataclasses import dataclass

from fastapi import FastAPI

from oncall_realbug.backend.main import create_app

PREFIX = "/realbug"


@dataclass(frozen=True, slots=True)
class ModuleCard:
    """O que a home mostra sobre o módulo."""

    path: str
    name: str
    title: str
    summary: str
    duration: str


def register(app: FastAPI) -> ModuleCard:
    """Monta o jogo em `/realbug` e descreve o cartão da home."""
    app.mount(PREFIX, create_app())
    return ModuleCard(
        path=f"{PREFIX}/",
        name="OnCall Real Bug",
        title="Incidente ao vivo",
        summary=(
            "Um sistema quebrado sobe no seu computador. Investigue, corrija o código e "
            "prove que ele se recuperou."
        ),
        duration="30 a 90 min por missão",
    )
