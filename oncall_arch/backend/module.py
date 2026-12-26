"""Ponto de registro do módulo na shell (contrato em docs/MODULES.md, na raiz do repo)."""

from dataclasses import dataclass

from fastapi import FastAPI

from oncall_arch.backend.main import create_app

PREFIX = "/arch"


@dataclass(frozen=True, slots=True)
class ModuleCard:
    """O que a home mostra sobre o módulo."""

    path: str
    name: str
    title: str
    summary: str
    duration: str


def register(app: FastAPI) -> ModuleCard:
    """Monta o jogo em `/arch` e descreve o cartão da home."""
    app.mount(PREFIX, create_app())
    return ModuleCard(
        path=f"{PREFIX}/",
        name="OnCall Arch",
        title="Arquitetura sob pressão",
        summary=(
            "Desenhe um sistema, veja os requisitos mudarem e conviva com as decisões "
            "que você já tomou."
        ),
        duration="15 a 25 min por cenário",
    )
