"""Rotas das missões: lista, detalhe, pacote para baixar e explicação."""

from typing import Any

from fastapi import APIRouter, Response

from oncall_realbug.backend.deps import CatalogDep
from oncall_realbug.backend.schemas import (
    DebriefOut,
    DebriefRequest,
    ErrorResponse,
    MissionDetail,
    MissionSummary,
)
from oncall_realbug.backend.services.missions import LoadedMission

router = APIRouter(prefix="/missions", tags=["missões"])

NOT_FOUND: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorResponse, "description": "Missão inexistente."}
}


class Present:
    """Conteúdo da missão no formato da API, sem nada do gabarito."""

    @staticmethod
    def summary(loaded: LoadedMission) -> MissionSummary:
        """Cartão da tela inicial."""
        mission = loaded.mission
        return MissionSummary(
            id=mission.id,
            title=mission.title,
            summary=mission.summary,
            difficulty=mission.difficulty,
            minutes=mission.minutes,
        )

    @staticmethod
    def detail(loaded: LoadedMission) -> MissionDetail:
        """Página da missão."""
        mission = loaded.mission
        folder = f"oncall-{mission.id}"
        return MissionDetail(
            id=mission.id,
            title=mission.title,
            summary=mission.summary,
            difficulty=mission.difficulty,
            minutes=mission.minutes,
            story=mission.story,
            requirements=mission.requirements,
            rules=mission.rules,
            recovered=mission.recovered,
            ports=mission.ports,
            apply_command=mission.apply_command,
            archive_name=f"{folder}.tar.gz",
            folder_name=folder,
        )


@router.get(
    "",
    summary="Listar missões",
    description="As missões disponíveis, na ordem sugerida.",
)
def list_missions(catalog: CatalogDep) -> list[MissionSummary]:
    """Lista para a tela inicial."""
    return [Present.summary(loaded) for loaded in catalog.all()]


@router.get(
    "/{mission_id}",
    summary="Ver uma missão",
    description="História, regras, requisitos e comandos. Não traz nada da solução.",
    responses=NOT_FOUND,
)
def get_mission(mission_id: str, catalog: CatalogDep) -> MissionDetail:
    """Detalhe de uma missão."""
    return Present.detail(catalog.get(mission_id))


@router.get(
    "/{mission_id}/download",
    summary="Baixar a missão",
    description="`.tar.gz` com a pasta da missão, montado de uma lista de arquivos permitidos.",
    response_class=Response,
    responses={200: {"content": {"application/gzip": {}}}, **NOT_FOUND},
)
def download_mission(mission_id: str, catalog: CatalogDep) -> Response:
    """Pacote para rodar no computador do jogador."""
    loaded = catalog.get(mission_id)
    return Response(
        loaded.archive,
        media_type="application/gzip",
        headers={
            "Content-Disposition": f'attachment; filename="oncall-{loaded.mission.id}.tar.gz"',
            "Cache-Control": "no-cache",
        },
    )


@router.post(
    "/{mission_id}/debrief",
    summary="Abrir a explicação",
    description=(
        "Com o código de encerramento do verificador ou desistindo. O código evita spoiler por "
        "acidente, não é segurança; nada é guardado no servidor."
    ),
    responses={
        **NOT_FOUND,
        422: {"model": ErrorResponse, "description": "Código errado ou pedido inválido."},
    },
)
def open_debrief(mission_id: str, body: DebriefRequest, catalog: CatalogDep) -> DebriefOut:
    """Explicação, linha do tempo, correções e o que cada uma troca."""
    debrief = catalog.debrief(mission_id, body.code)
    return DebriefOut(
        solved=not body.give_up,
        explanation=debrief.explanation,
        timeline=debrief.timeline,
        fixes=debrief.fixes,
        shortcuts=debrief.shortcuts,
        review=debrief.review,
    )
