"""Ponto de registro do módulo na shell (contrato em docs/MODULES.md, na raiz do repo)."""

from dataclasses import dataclass

from fastapi import FastAPI

from oncall_review.backend.main import create_app

PREFIX = "/review"


@dataclass(frozen=True, slots=True)
class ModuleCard:
    """O que a home mostra sobre o módulo."""

    path: str
    name: str
    title: str
    summary: str
    duration: str


def register(app: FastAPI) -> ModuleCard:
    """Monta o jogo em `/review` e descreve o cartão da home."""
    app.mount(PREFIX, create_app())
    return ModuleCard(
        path=f"{PREFIX}/",
        name="OnCall Review",
        title="Code review às cegas",
        summary=(
            "Revise um pull request de verdade, marque as linhas com problema e "
            "descubra o que passaria para produção."
        ),
        duration="10 a 20 min por PR",
    )
