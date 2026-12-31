"""Montagem de snapshots de turno para gravação, sem depender de `GameService`."""

from datetime import datetime

from pydantic import TypeAdapter

from oncall_quest.backend.db.tables import RecordedStep
from oncall_quest.backend.domain.scenario import Action, ActionKind, Round
from oncall_quest.backend.schemas import TranscriptEntry

_TRANSCRIPT_LIST = TypeAdapter(list[TranscriptEntry])
# Para partidas paradas numa pergunta extra que saiu do roteiro: sem ela a rodada não fecharia.
RETIRED_PROBE_QUESTION = "Quer acrescentar alguma coisa antes de a gente fechar?"


class StepSnapshotBuilder:
    """Extrai o que o jogador viu e respondeu em um turno de grafo."""

    @staticmethod
    def shown_since_last_answer(before: list[TranscriptEntry]) -> list[TranscriptEntry]:
        """Devolve as falas exibidas entre a resposta anterior e o turno atual."""
        last_player_idx = -1
        for idx, entry in enumerate(before):
            if entry.kind in ("player", "action"):
                last_player_idx = idx
        return list(before[last_player_idx + 1 :])

    @staticmethod
    def closing_entries(
        before: list[TranscriptEntry], after: list[TranscriptEntry], finished: bool
    ) -> list[TranscriptEntry]:
        """Devolve as falas de desfecho adicionadas após a última resposta da rodada."""
        if not finished:
            return []
        return list(after[len(before) + 1 :])

    @staticmethod
    def answer_text(
        raw_text: str | None,
        action: Action | None,
        is_probe: bool,
    ) -> str:
        """Texto da resposta exibido na gravação: fala digitada, fala da escolha ou rótulo."""
        if is_probe or action is None:
            return raw_text or ""
        if action.kind == ActionKind.REPLY:
            return raw_text or ""
        if action.kind == ActionKind.CHOICE:
            return action.say if action.say is not None else action.label
        return action.label

    @staticmethod
    def prompt_text(round: Round, action: Action | None, probe_criterion_id: str | None) -> str:
        """Pergunta ou rótulo da ação respondida; no probe, usa o texto da pergunta extra."""
        if probe_criterion_id is not None:
            criterion = next((c for c in round.rubric if c.id == probe_criterion_id), None)
            if criterion is not None and criterion.probe is not None:
                return criterion.probe
            return RETIRED_PROBE_QUESTION
        if action is None:
            return ""
        return action.prompt if action.prompt else action.label

    @staticmethod
    def dump_entries(entries: list[TranscriptEntry]) -> str:
        """Serializa entradas da transcrição usando o alias público `from`."""
        return _TRANSCRIPT_LIST.dump_json(entries, by_alias=True).decode("utf-8")

    @staticmethod
    def load_entries(raw: str | None) -> list[TranscriptEntry]:
        """Lê entradas JSON salvas em `RecordedStep`, devolvendo lista vazia se nulo."""
        if not raw:
            return []
        return _TRANSCRIPT_LIST.validate_json(raw)

    @staticmethod
    def build(
        session_id: str,
        round: Round,
        seq: int,
        before_transcript: list[TranscriptEntry],
        after_transcript: list[TranscriptEntry],
        action: Action | None,
        raw_text: str | None,
        probe_criterion_id: str | None,
        content_version: str,
        finished: bool,
        created_at: datetime,
    ) -> RecordedStep:
        """Monta o `RecordedStep` completo a partir da transcrição antes e depois do turno."""
        shown = StepSnapshotBuilder.shown_since_last_answer(before_transcript)
        closing = StepSnapshotBuilder.closing_entries(before_transcript, after_transcript, finished)
        prompt = StepSnapshotBuilder.prompt_text(round, action, probe_criterion_id)
        answer = StepSnapshotBuilder.answer_text(raw_text, action, probe_criterion_id is not None)
        return RecordedStep(
            session_id=session_id,
            round_id=round.id,
            seq=seq,
            shown_json=StepSnapshotBuilder.dump_entries(shown),
            prompt=prompt,
            answer=answer,
            closing_json=StepSnapshotBuilder.dump_entries(closing) if finished else None,
            content_version=content_version,
            created_at=created_at,
        )
