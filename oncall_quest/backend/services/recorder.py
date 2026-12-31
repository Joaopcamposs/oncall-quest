"""Leitura e exportação pública das gravações de partidas."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlmodel import Session, col, select

from oncall_quest.backend.db.database import Database
from oncall_quest.backend.db.tables import (
    GameSession,
    OpenedArtifact,
    PracticeSession,
    RecordedStep,
    SessionPlayer,
    StoredRoundResult,
    TurnLog,
)
from oncall_quest.backend.domain.scenario import Round, RoundMode, Scenario
from oncall_quest.backend.schemas import (
    OpenedRef,
    RecordedRoundView,
    RecordedStepView,
    RoundResult,
    SessionRecording,
    TranscriptEntry,
)
from oncall_quest.backend.services.game import (
    PROBE_PREFIX,
    GameService,
    ScenarioNotFoundError,
    SessionNotFoundError,
)
from oncall_quest.backend.services.recording_snapshot import StepSnapshotBuilder


class SessionRecorder:
    """Lê snapshots de turno gravados, remonta passos antigos e exporta para o playtest."""

    def __init__(self, scenarios: dict[str, dict[str, Scenario]], database: Database) -> None:
        """Recebe os cenários carregados e o banco; nada é criado aqui."""
        self._scenarios = scenarios
        self._database = database

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        """Normaliza timestamps vindos do SQLite (sem fuso) para UTC."""
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

    @staticmethod
    def _iso_utc(value: datetime) -> str:
        """Formata um instante em UTC como ISO-8601 terminado em `Z`."""
        return SessionRecorder._as_utc(value).strftime("%Y-%m-%dT%H:%M:%SZ")

    def get_recording(self, session_id: str) -> SessionRecording:
        """Devolve a gravação pública da partida, sem ids de nó, rotas ou `decided_by`."""
        with self._database.session() as db:
            recording, _ = self._load_recording(db, session_id, include_debug=False)
            return recording

    def export_session(self, db: Session, session_id: str) -> dict[str, Any]:
        """Exporta a gravação no formato do contrato com bloco `debug` por passo."""
        recording, debug_by_round = self._load_recording(db, session_id, include_debug=True)
        payload = recording.model_dump(mode="json", by_alias=True)
        for round_payload in payload["rounds"]:
            debug_steps = debug_by_round.get(round_payload["round_id"], [])
            for step_payload, debug_info in zip(round_payload["steps"], debug_steps, strict=True):
                step_payload["debug"] = debug_info
        return payload

    def _resolve_scenario(
        self, db: Session, game_session: GameSession
    ) -> tuple[Scenario, str | None]:
        """Resolve cenário, stack e eventual `practice_round_id` da partida."""
        stacks_map = self._scenarios.get(game_session.scenario_id)
        if stacks_map is None:
            raise ScenarioNotFoundError(game_session.scenario_id)
        scenario = stacks_map.get(game_session.stack)
        if scenario is None:
            raise SessionNotFoundError(game_session.id)
        practice = db.get(PracticeSession, game_session.id)
        if practice is not None:
            target = next((r for r in scenario.rounds if r.id == practice.round_id), None)
            if target is None:
                raise SessionNotFoundError(game_session.id)
            version_map = (
                {target.id: scenario.round_versions[target.id]}
                if target.id in scenario.round_versions
                else {}
            )
            scenario = scenario.model_copy(
                update={"rounds": [target], "round_versions": version_map}
            )
            return scenario, practice.round_id
        return scenario, None

    def _load_recording(
        self, db: Session, session_id: str, include_debug: bool
    ) -> tuple[SessionRecording, dict[str, list[dict[str, str | None]]]]:
        """Carrega os dados da partida e monta `SessionRecording` e debug opcional."""
        game_session = db.get(GameSession, session_id)
        if game_session is None:
            raise SessionNotFoundError(session_id)
        scenario, practice_round_id = self._resolve_scenario(db, game_session)

        result_rows = {
            row.round_id: row
            for row in db.exec(
                select(StoredRoundResult).where(col(StoredRoundResult.session_id) == session_id)
            ).all()
        }
        all_logs = list(
            db.exec(
                select(TurnLog)
                .where(col(TurnLog.session_id) == session_id)
                .order_by(col(TurnLog.seq))
            ).all()
        )
        logs_by_round: dict[str, list[TurnLog]] = {}
        for log in all_logs:
            logs_by_round.setdefault(log.round_id, []).append(log)

        all_recorded = list(
            db.exec(
                select(RecordedStep)
                .where(col(RecordedStep.session_id) == session_id)
                .order_by(col(RecordedStep.seq))
            ).all()
        )
        recorded_by_round: dict[str, dict[int, RecordedStep]] = {}
        for rec in all_recorded:
            recorded_by_round.setdefault(rec.round_id, {})[rec.seq] = rec

        opened_rows = sorted(
            db.exec(
                select(OpenedArtifact).where(col(OpenedArtifact.session_id) == session_id)
            ).all(),
            key=lambda row: (self._as_utc(row.opened_at), row.artifact_id),
        )

        prev_time = self._as_utc(game_session.created_at)
        rounds_view: list[RecordedRoundView] = []
        debug_by_round: dict[str, list[dict[str, str | None]]] = {}

        for current_round in scenario.rounds:
            logs = logs_by_round.get(current_round.id)
            if not logs:
                continue
            stored_result = result_rows.get(current_round.id)
            round_result = (
                RoundResult.model_validate_json(stored_result.result_json)
                if stored_result is not None
                else None
            )
            round_view, prev_time, debug_steps = self._build_round_view(
                current_round=current_round,
                logs=logs,
                recorded=recorded_by_round.get(current_round.id, {}),
                opened_rows=opened_rows,
                round_result=round_result,
                prev_time=prev_time,
                include_debug=include_debug,
            )
            if stored_result is not None:
                submitted_at = self._as_utc(stored_result.submitted_at)
                if submitted_at > prev_time:
                    prev_time = submitted_at
            rounds_view.append(round_view)
            if include_debug:
                debug_by_round[current_round.id] = debug_steps

        player = db.get(SessionPlayer, session_id)
        recording = SessionRecording(
            session_id=game_session.id,
            scenario_id=scenario.id,
            stack=scenario.stack.id,
            created_at=self._iso_utc(game_session.created_at),
            practice_round_id=practice_round_id,
            player_name=player.name if player is not None else None,
            rounds=rounds_view,
        )
        return recording, debug_by_round

    def _build_round_view(
        self,
        current_round: Round,
        logs: list[TurnLog],
        recorded: dict[int, RecordedStep],
        opened_rows: list[OpenedArtifact],
        round_result: RoundResult | None,
        prev_time: datetime,
        include_debug: bool,
    ) -> tuple[RecordedRoundView, datetime, list[dict[str, str | None]]]:
        """Monta uma rodada gravada; usa cada `RecordedStep` disponível e remonta só os demais."""
        exact = all(log.seq in recorded for log in logs)
        artifact_titles = {a.id: a.title for a in current_round.artifacts}
        seen_opened: set[str] = set()

        rebuilt_steps: list[tuple[list[TranscriptEntry], str, str, list[TranscriptEntry]]] = []
        if not exact and current_round.mode == RoundMode.GRAPH:
            rebuilt_steps = self._rebuild_from_script(current_round, logs, round_result is not None)

        steps: list[RecordedStepView] = []
        debug_steps: list[dict[str, str | None]] = []
        closing: list[TranscriptEntry] = []

        for idx, log in enumerate(logs):
            rec = recorded.get(log.seq)
            step_time = self._as_utc(rec.created_at if rec is not None else log.created_at)
            seconds = max(0, round((step_time - prev_time).total_seconds()))
            prev_time = step_time

            is_last = idx == len(logs) - 1
            if rec is not None:
                shown = StepSnapshotBuilder.load_entries(rec.shown_json)
                prompt = rec.prompt
                answer = rec.answer
                if is_last and round_result is not None and rec.closing_json is not None:
                    closing = StepSnapshotBuilder.load_entries(rec.closing_json)
            else:
                shown, prompt, answer, step_closing = rebuilt_steps[idx]
                if is_last and round_result is not None:
                    closing = step_closing

            opened_now: list[OpenedRef] = []
            for row in opened_rows:
                if row.artifact_id in seen_opened:
                    continue
                if row.artifact_id not in artifact_titles:
                    continue
                if self._as_utc(row.opened_at) <= step_time:
                    seen_opened.add(row.artifact_id)
                    opened_now.append(
                        OpenedRef(id=row.artifact_id, title=artifact_titles[row.artifact_id])
                    )

            steps.append(
                RecordedStepView(
                    seq=log.seq,
                    answered_at=self._iso_utc(step_time),
                    seconds=seconds,
                    shown=shown,
                    prompt=prompt,
                    answer=answer,
                    opened=opened_now,
                )
            )
            if include_debug:
                debug_steps.append(
                    {
                        "node_from": log.node_from,
                        "node_to": log.node_to,
                        "decided_by": log.decided_by,
                        "content_version": rec.content_version if rec is not None else None,
                    }
                )

        view = RecordedRoundView(
            round_id=current_round.id,
            title=current_round.title,
            exact=exact,
            steps=steps,
            closing=closing,
            result=round_result,
        )
        return view, prev_time, debug_steps

    @staticmethod
    def _rebuild_from_script(
        round: Round, logs: list[TurnLog], finished: bool
    ) -> list[tuple[list[TranscriptEntry], str, str, list[TranscriptEntry]]]:
        """Remonta falas usando o roteiro atual; se incompatível, omite falas sem falhar."""
        action_map = {a.id: a for node in round.nodes for a in node.actions}
        try:
            items: list[tuple[list[TranscriptEntry], str, str, list[TranscriptEntry]]] = []
            for idx, log in enumerate(logs):
                before = GameService._reconstruct_graph(round, logs[:idx])
                after = GameService._reconstruct_graph(round, logs[: idx + 1])
                shown = StepSnapshotBuilder.shown_since_last_answer(before.transcript)
                is_last = idx == len(logs) - 1
                closing = StepSnapshotBuilder.closing_entries(
                    before.transcript, after.transcript, finished and is_last
                )
                probe_cid = (
                    log.action_id.removeprefix(PROBE_PREFIX)
                    if log.action_id.startswith(PROBE_PREFIX)
                    else None
                )
                action = None if probe_cid is not None else action_map.get(log.action_id)
                prompt = StepSnapshotBuilder.prompt_text(round, action, probe_cid)
                answer = StepSnapshotBuilder.answer_text(log.text, action, probe_cid is not None)
                items.append((shown, prompt, answer, closing))
            return items
        except SessionNotFoundError:
            return [([], "", log.text or "", []) for log in logs]
