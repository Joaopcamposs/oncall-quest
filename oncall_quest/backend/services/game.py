"""Regras do jogo: partidas, rodadas liberadas, artefatos abertos e correção das respostas.

Os métodos levantam exceções próprias; quem as traduz em HTTP é `oncall_quest.backend.errors`.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from oncall_quest.backend.db.database import Database
from oncall_quest.backend.db.tables import (
    GameSession,
    OpenedArtifact,
    PracticeSession,
    SessionPlayer,
    SessionReport,
    StoredRoundResult,
    TurnLog,
    utc_now,
)
from oncall_quest.backend.domain.scenario import (
    Action,
    ActionKind,
    Criterion,
    Ending,
    Node,
    Round,
    RoundMode,
    Scenario,
)
from oncall_quest.backend.schemas import (
    AnswersBody,
    DecidedBy,
    JudgeStatus,
    PlayerReport,
    PublicAction,
    PublicArtifact,
    PublicProbe,
    PublicRound,
    RoundResult,
    SessionCreated,
    SessionState,
    Summary,
    TranscriptEntry,
    TurnState,
    TurnTimer,
)
from oncall_quest.backend.services.graph import DurationParser, GraphNavigator
from oncall_quest.backend.services.llm import LlmKeyInvalidError, LlmUnavailableError
from oncall_quest.backend.services.recording_snapshot import StepSnapshotBuilder
from oncall_quest.backend.services.report import ReportRules, ReportWriter
from oncall_quest.backend.services.scorer import RubricScorer

if TYPE_CHECKING:
    from oncall_quest.backend.services.judge import RubricJudge
    from oncall_quest.backend.services.llm_keys import LlmKeyStore
    from oncall_quest.backend.services.retention import SessionRetention

MAX_TURNS_PER_ROUND = 200
PROBE_MAX_CHARS = 800
PROBE_ACTION_ID = "probe"
PROBE_PREFIX = "probe:"
logger = logging.getLogger(__name__)


class ScenarioNotFoundError(Exception):
    """O cenário pedido não existe."""


class InvalidStackError(Exception):
    """A stack pedida não existe neste cenário."""

    def __init__(self, field: str, message: str) -> None:
        """Guarda o campo (`body.stack` ou `query.stack`) e a mensagem sem ecoar o valor."""
        super().__init__(message)
        self.field = field
        self.message = message


class InvalidRoundError(Exception):
    """A rodada pedida para treino não existe neste cenário."""

    def __init__(self, field: str, message: str) -> None:
        """Guarda o campo (`body.round_id`) e a mensagem sem ecoar o valor."""
        super().__init__(message)
        self.field = field
        self.message = message


class SessionNotFoundError(Exception):
    """A partida pedida não existe."""


class RoundNotFoundError(Exception):
    """A rodada pedida não existe no cenário da partida."""


class ArtifactNotFoundError(Exception):
    """O artefato pedido não existe no cenário da partida."""


class RoundLockedError(Exception):
    """A rodada ainda não foi liberada: só a atual e as concluídas estão abertas."""


class RoundAlreadyAnsweredError(Exception):
    """A rodada já recebeu uma submissão; só se responde uma vez."""


class InvalidAnswerError(Exception):
    """Resposta que o cenário não aceita: pergunta desconhecida ou texto acima de `max_chars`."""

    def __init__(self, question_id: str, message: str) -> None:
        """Guarda a pergunta e o motivo, sem o texto enviado."""
        super().__init__(message)
        self.question_id = question_id
        self.message = message


class ActionNotAvailableError(Exception):
    """Ação ou texto inválido para o turno atual no grafo."""

    def __init__(self, field: str, message: str) -> None:
        """Guarda o campo e o motivo, sem repetir o texto enviado."""
        super().__init__(message)
        self.field = field
        self.message = message


class WrongRoundModeError(Exception):
    """Operação incompatível com o modo (`linear` ou `graph`) da rodada."""


class TurnLimitError(Exception):
    """Número máximo de turnos na rodada excedido."""


class TurnConflictError(Exception):
    """Conflito de concorrência ao gravar um turno com `seq` já existente."""


@dataclass
class _GraphProgress:
    """Estado interno reconstruído do `TurnLog` de uma rodada em grafo."""

    current_node: Node
    clock: str
    visited: set[str]
    revealed: set[str]
    transcript: list[TranscriptEntry]
    replies: list[tuple[str, str]]
    pending_probes: list[str]


class GameService:
    """Casos de uso do jogo sobre os cenários carregados, o banco e o corretor injetados."""

    def __init__(
        self,
        scenarios: dict[str, dict[str, Scenario]],
        database: Database,
        scorer: RubricScorer,
        keys: LlmKeyStore | None = None,
        judge: RubricJudge | None = None,
        default_api_key: str | None = None,
        report_writer: ReportWriter | None = None,
        retention: SessionRetention | None = None,
    ) -> None:
        """Recebe tudo pronto: nada é lido nem criado aqui."""
        self._scenarios = scenarios
        self._database = database
        self._scorer = scorer
        self._keys = keys
        self._judge = judge
        self._default_api_key = default_api_key
        self._report_writer = report_writer
        self._retention = retention

    def list_scenarios(self) -> list[Scenario]:
        """Cenários disponíveis (na stack padrão), na ordem em que foram carregados."""
        return [next(iter(stacks.values())) for stacks in self._scenarios.values()]

    def get_scenario(self, scenario_id: str, stack: str | None = None) -> Scenario:
        """Devolve um cenário na stack pedida (ou na padrão), ou levanta erro."""
        return self._resolve_scenario(scenario_id, stack, "query.stack")

    def create_session(
        self,
        scenario_id: str,
        stack: str | None = None,
        round_id: str | None = None,
        player_name: str | None = None,
    ) -> SessionCreated:
        """Abre uma partida na primeira rodada (ou na rodada de treino) e na stack escolhida."""
        scenario = self._resolve_scenario(scenario_id, stack, "body.stack")
        current_round_id = scenario.rounds[0].id
        if round_id is not None:
            if not any(r.id == round_id for r in scenario.rounds):
                raise InvalidRoundError("body.round_id", "Rodada desconhecida para este cenário.")
            current_round_id = round_id
        if self._retention is not None:
            self._retention.purge_expired()
        session_id = uuid.uuid7().hex
        with self._database.session() as db:
            db.add(GameSession(id=session_id, scenario_id=scenario.id, stack=scenario.stack.id))
            if round_id is not None:
                db.add(PracticeSession(session_id=session_id, round_id=round_id))
            if player_name is not None:
                db.add(SessionPlayer(session_id=session_id, name=player_name))
            db.commit()
        return SessionCreated(session_id=session_id, current_round_id=current_round_id)

    def _resolve_scenario(self, scenario_id: str, stack: str | None, stack_field: str) -> Scenario:
        """Resolve cenário e stack, levantando `ScenarioNotFoundError` ou `InvalidStackError`."""
        stacks_map = self._scenarios.get(scenario_id)
        if stacks_map is None:
            raise ScenarioNotFoundError(scenario_id)
        if stack is None:
            return next(iter(stacks_map.values()))
        resolved = stacks_map.get(stack)
        if resolved is None:
            raise InvalidStackError(stack_field, "Stack desconhecida para este cenário.")
        return resolved

    def get_state(self, session_id: str) -> SessionState:
        """Andamento da partida: rodada atual, concluídas, pontos, treino e nome do jogador."""
        with self._database.session() as db:
            scenario = self._scenario_of(db, session_id)
            results = self._results(db, session_id)
            practice = db.get(PracticeSession, session_id)
            player = db.get(SessionPlayer, session_id)
        current = self._current_round(scenario, set(results))
        return SessionState(
            scenario_id=scenario.id,
            stack=scenario.stack.id,
            current_round_id=current.id if current else None,
            completed_round_ids=[r.id for r in scenario.rounds if r.id in results],
            total_score=sum(r.score for r in results.values()),
            total_max=sum(r.max_points for r in scenario.rounds),
            practice_round_id=practice.round_id if practice is not None else None,
            player_name=player.name if player is not None else None,
        )

    def get_round(self, session_id: str, round_id: str) -> Round:
        """Rodada completa (o router esconde o gabarito); só a atual ou as já concluídas."""
        with self._database.session() as db:
            scenario = self._scenario_of(db, session_id)
            results = self._results(db, session_id)
        return self._accessible_round(scenario, set(results), round_id)

    def get_public_round(self, session_id: str, round_id: str) -> PublicRound:
        """Visão pública da rodada; em grafo, filtra apenas os artefatos já revelados."""
        with self._database.session() as db:
            scenario = self._scenario_of(db, session_id)
            results = self._results(db, session_id)
            round = self._accessible_round(scenario, set(results), round_id)
            if round.mode != RoundMode.GRAPH:
                return PublicRound.from_round(round)
            logs = self._turn_logs(db, session_id, round_id)
        progress = self._reconstruct_graph(round, logs)
        return PublicRound.from_round(round, progress.revealed)

    def open_artifact(self, session_id: str, artifact_id: str) -> None:
        """Registra que o jogador abriu o artefato; abrir de novo não muda nada."""
        with self._database.session() as db:
            scenario = self._scenario_of(db, session_id)
            owner = next(
                (r for r in scenario.rounds if any(a.id == artifact_id for a in r.artifacts)),
                None,
            )
            if owner is None:
                raise ArtifactNotFoundError(artifact_id)
            self._accessible_round(scenario, set(self._results(db, session_id)), owner.id)
            if owner.mode == RoundMode.GRAPH:
                logs = self._turn_logs(db, session_id, owner.id)
                progress = self._reconstruct_graph(owner, logs)
                if artifact_id not in progress.revealed:
                    raise ArtifactNotFoundError(artifact_id)
            if db.get(OpenedArtifact, (session_id, artifact_id)) is None:
                if self._lock_session(db, session_id) is None:
                    raise SessionNotFoundError(session_id)
                db.add(OpenedArtifact(session_id=session_id, artifact_id=artifact_id))
                try:
                    db.commit()
                except IntegrityError:
                    # Outra chamada gravou entre o `get` e o `insert`: já está aberto, e a rota
                    # é idempotente. A chave composta é quem garante uma linha só.
                    db.rollback()

    def submit_answers(
        self, session_id: str, round_id: str, answers: dict[str, str]
    ) -> RoundResult:
        """Corrige e guarda as respostas de uma rodada linear. Uma submissão por rodada."""
        prior_results: dict[str, RoundResult] = {}
        prior_replies: dict[str, list[str]] = {}
        with self._database.session() as db:
            scenario = self._scenario_of(db, session_id)
            prior_results = self._results(db, session_id)
            done = set(prior_results)
            round = self._find_round(scenario, round_id)
            self._accessible_round(scenario, done, round_id)
            if round.mode != RoundMode.LINEAR:
                raise WrongRoundModeError(round_id)
            if round_id in done:
                raise RoundAlreadyAnsweredError(round_id)
            self._validate_answers(round, answers)

            opened = self._opened_artifacts(db, session_id)
            result = self._scorer.score(round, answers, opened)
            result.next_round_id = self._next_round_id(scenario, round)
            if db.get(PracticeSession, session_id) is not None:
                result.next_narrative = None
            if result.next_round_id is None:
                prior_replies = self._collect_replies(db, session_id)

        report: PlayerReport | None = None
        if result.next_round_id is None:
            all_results_map = {**prior_results, round_id: result}
            ordered_results = [
                all_results_map[r.id] for r in scenario.rounds if r.id in all_results_map
            ]
            replies_by_round = {
                **prior_replies,
                round_id: [text for text in answers.values() if text.strip()],
            }
            report = self._build_final_report(
                session_id, scenario, ordered_results, replies_by_round
            )

        with self._database.session() as db:
            if self._lock_session(db, session_id) is None:
                raise SessionNotFoundError(session_id)
            db.add(
                StoredRoundResult(
                    session_id=session_id,
                    round_id=round_id,
                    answers_json=AnswersBody(answers=answers).model_dump_json(),
                    result_json=result.model_dump_json(),
                )
            )
            if report is not None:
                db.add(
                    SessionReport(
                        session_id=session_id,
                        report_json=report.model_dump_json(),
                    )
                )
            try:
                db.commit()
            except IntegrityError:
                # Duas submissões simultâneas: a chave composta deixa passar só a primeira.
                db.rollback()
                raise RoundAlreadyAnsweredError(round_id) from None
        if result.next_round_id is None and self._keys is not None:
            try:
                self._keys.forget(session_id)
            except SessionNotFoundError:
                pass
        return result

    def get_turn(self, session_id: str, round_id: str) -> TurnState:
        """Reconstrói e devolve o estado atual de uma rodada em grafo."""
        with self._database.session() as db:
            scenario = self._scenario_of(db, session_id)
            results = self._results(db, session_id)
            round = self._accessible_round(scenario, set(results), round_id)
            if round.mode != RoundMode.GRAPH:
                raise WrongRoundModeError(round_id)
            logs = self._turn_logs(db, session_id, round_id)
            opened = self._opened_artifacts(db, session_id)
        progress = self._reconstruct_graph(round, logs)
        return self._build_turn_state(round, progress, opened, results.get(round_id))

    def take_turn(
        self, session_id: str, round_id: str, action_id: str, text: str | None
    ) -> TurnState:
        """Executa um turno no grafo, julgando com LLM fora da transação ao fechar a rodada."""
        with self._database.session() as db:
            scenario = self._scenario_of(db, session_id)
            results = self._results(db, session_id)
            round = self._accessible_round(scenario, set(results), round_id)
            if round.mode != RoundMode.GRAPH:
                raise WrongRoundModeError(round_id)
            if round_id in results:
                raise RoundAlreadyAnsweredError(round_id)

            logs = self._turn_logs(db, session_id, round_id)
            opened = self._opened_artifacts(db, session_id)
            progress = self._reconstruct_graph(round, logs)
            is_last_round = self._next_round_id(scenario, round) is None
            is_practice = db.get(PracticeSession, session_id) is not None
            prior_results = dict(results) if is_last_round else {}
            prior_replies = self._collect_replies(db, session_id) if is_last_round else {}
            action: Action | None = None
            probe_criterion_id: str | None = None
            step_created_at = utc_now()

            if progress.pending_probes:
                probe_criterion_id = progress.pending_probes[0]
                log = self._build_probe_log(
                    session_id=session_id,
                    round_id=round_id,
                    seq=len(logs),
                    node_id=progress.current_node.id,
                    criterion_id=probe_criterion_id,
                    action_id=action_id,
                    text=text,
                )
                log.created_at = step_created_at
            else:
                normal_turns = sum(
                    1 for entry in logs if not entry.action_id.startswith(PROBE_PREFIX)
                )
                if normal_turns >= MAX_TURNS_PER_ROUND:
                    raise TurnLimitError(round_id)

                avail = {
                    a.id: a
                    for a in GraphNavigator.available_actions(
                        progress.current_node, opened, progress.visited
                    )
                }
                action = avail.get(action_id)
                if action is None:
                    raise ActionNotAvailableError(
                        "body.action_id", "Ação indisponível neste momento."
                    )

                if action.kind == ActionKind.REPLY:
                    self._validate_free_text(text, action.max_chars)

                target_id, decided_by = self._resolve_route(
                    round=round,
                    scenario=scenario,
                    progress=progress,
                    action=action,
                    text=text,
                    opened=opened,
                )
                probe_ids_json = self._probe_ids_on_entry(
                    round=round,
                    scenario=scenario,
                    progress=progress,
                    action=action,
                    text=text,
                    target_id=target_id,
                )
                log = TurnLog(
                    session_id=session_id,
                    round_id=round_id,
                    seq=len(logs),
                    node_from=progress.current_node.id,
                    action_id=action.id,
                    text=text if action.kind == ActionKind.REPLY else None,
                    node_to=target_id,
                    decided_by=decided_by,
                    probe_ids=probe_ids_json,
                    created_at=step_created_at,
                )

            updated_logs = [*logs, log]
            updated_progress = self._reconstruct_graph(round, updated_logs)
            result: RoundResult | None = None
            if (
                updated_progress.current_node.ending is not None
                and not updated_progress.pending_probes
            ):
                result = self._scorer.score_graph(
                    round,
                    updated_progress.replies,
                    opened,
                    updated_progress.visited,
                    updated_progress.current_node,
                    scenario.stack.terms,
                )
                result.next_round_id = self._next_round_id(scenario, round)
                if is_practice:
                    result.next_narrative = None

            recorded_step = StepSnapshotBuilder.build(
                session_id=session_id,
                round=round,
                seq=log.seq,
                before_transcript=progress.transcript,
                after_transcript=updated_progress.transcript,
                action=action,
                raw_text=log.text,
                probe_criterion_id=probe_criterion_id,
                content_version=scenario.round_versions.get(round.id, ""),
                finished=result is not None,
                created_at=step_created_at,
            )

        report: PlayerReport | None = None
        if result is not None:
            result = self._run_judge(session_id, round, updated_progress, result)
            if is_last_round:
                all_results_map = {**prior_results, round_id: result}
                ordered_results = [
                    all_results_map[r.id] for r in scenario.rounds if r.id in all_results_map
                ]
                replies_by_round = {
                    **prior_replies,
                    round_id: [text for _, text in updated_progress.replies if text.strip()],
                }
                report = self._build_final_report(
                    session_id, scenario, ordered_results, replies_by_round
                )

        with self._database.session() as db:
            if self._lock_session(db, session_id) is None:
                raise SessionNotFoundError(session_id)
            db.add(log)
            db.add(recorded_step)
            if result is not None:
                db.add(
                    StoredRoundResult(
                        session_id=session_id,
                        round_id=round_id,
                        answers_json="{}",
                        result_json=result.model_dump_json(),
                    )
                )
            if report is not None:
                db.add(
                    SessionReport(
                        session_id=session_id,
                        report_json=report.model_dump_json(),
                    )
                )
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                raise TurnConflictError(round_id) from None

        if result is not None and is_last_round and self._keys is not None:
            try:
                self._keys.forget(session_id)
            except SessionNotFoundError:
                pass

        timer: TurnTimer | None = None
        if action is not None and result is None and not updated_progress.pending_probes:
            stayed_in_place = action.kind == ActionKind.INVESTIGATE and action.goto is None
            if not stayed_in_place and updated_progress.current_node.timer_seconds is not None:
                nudge = updated_progress.current_node.timer_nudge
                assert nudge is not None
                player_text = (
                    (text or "") if action.kind == ActionKind.REPLY else (action.say or "")
                )
                parsed = DurationParser.seconds_in(player_text)
                timer = TurnTimer(
                    seconds=parsed
                    if parsed is not None
                    else updated_progress.current_node.timer_seconds,
                    nudge=nudge,
                )
        return self._build_turn_state(round, updated_progress, opened, result, timer)

    def _resolve_api_key(self, session_id: str) -> tuple[str | None, bool]:
        """Escolhe a chave Gemini da partida (jogador antes da padrão) e se veio do jogador."""
        player_key: str | None = None
        if self._keys is not None:
            player_key, _expired = self._keys.check_key(session_id)
        using_player_key = player_key is not None
        api_key = player_key if player_key is not None else self._default_api_key
        return api_key, using_player_key

    def _run_judge(
        self,
        session_id: str,
        round: Round,
        progress: _GraphProgress,
        result: RoundResult,
    ) -> RoundResult:
        """Executa o juiz LLM fora da sessão do banco, mantendo a regex em falha ou ausência."""
        if self._judge is None:
            result.judge = JudgeStatus.OFF
            return result

        api_key, using_player_key = self._resolve_api_key(session_id)
        if api_key is None:
            result.judge = JudgeStatus.OFF
            return result

        criteria = RubricScorer.text_criteria(round)
        if not criteria:
            result.judge = JudgeStatus.OK
            return result

        try:
            verdicts = self._judge.judge(api_key, criteria, progress.transcript)
        except LlmKeyInvalidError:
            logger.warning(
                "Chave Gemini recusada pelo provedor ao julgar rodada %s da sessão %s.",
                round.id,
                session_id,
            )
            if using_player_key and self._keys is not None:
                self._keys.forget(session_id)
            result.judge = JudgeStatus.FAILED
            return result
        except LlmUnavailableError:
            logger.warning(
                "Juiz LLM indisponível ao fechar rodada %s da sessão %s.",
                round.id,
                session_id,
            )
            result.judge = JudgeStatus.FAILED
            return result

        judged = self._scorer.apply_verdicts(
            result,
            round,
            progress.replies,
            progress.visited,
            verdicts,
        )
        judged.judge = JudgeStatus.OK
        return judged

    def _build_final_report(
        self,
        session_id: str,
        scenario: Scenario,
        results: list[RoundResult],
        replies_by_round: dict[str, list[str]],
    ) -> PlayerReport:
        """Gera o relatório final fora do banco, caindo em regras se sem chave ou falha."""
        if self._report_writer is None:
            return ReportRules.build(results)
        api_key, using_player_key = self._resolve_api_key(session_id)
        if api_key is None:
            return ReportRules.build(results)
        try:
            return self._report_writer.write(api_key, scenario, results, replies_by_round)
        except LlmKeyInvalidError:
            logger.warning(
                "Chave Gemini recusada pelo provedor ao gerar relatório da sessão %s.",
                session_id,
            )
            if using_player_key and self._keys is not None:
                self._keys.forget(session_id)
            return ReportRules.build(results)
        except LlmUnavailableError:
            logger.warning(
                "LLM indisponível ao gerar relatório final da sessão %s.",
                session_id,
            )
            return ReportRules.build(results)

    @staticmethod
    def _collect_replies(db: Session, session_id: str) -> dict[str, list[str]]:
        """Coleta as falas do jogador por rodada a partir dos turnos e respostas salvos."""
        by_round: dict[str, list[str]] = {}
        logs = db.exec(
            select(TurnLog).where(col(TurnLog.session_id) == session_id).order_by(col(TurnLog.seq))
        ).all()
        for entry in logs:
            if entry.text is not None and entry.text.strip():
                by_round.setdefault(entry.round_id, []).append(entry.text)
        rows = db.exec(
            select(StoredRoundResult).where(col(StoredRoundResult.session_id) == session_id)
        ).all()
        for row in rows:
            if row.round_id in by_round or row.answers_json == "{}":
                continue
            answers = AnswersBody.model_validate_json(row.answers_json).answers
            texts = [text for text in answers.values() if text.strip()]
            if texts:
                by_round[row.round_id] = texts
        return by_round

    @staticmethod
    def _validate_free_text(text: str | None, max_chars: int) -> None:
        """Valida presença e tamanho máximo de uma fala livre em turno de grafo."""
        if text is None or not text.strip():
            raise ActionNotAvailableError("body.text", "Resposta obrigatória para esta ação.")
        if len(text) > max_chars:
            raise ActionNotAvailableError("body.text", f"Resposta acima de {max_chars} caracteres.")

    @staticmethod
    def _build_probe_log(
        session_id: str,
        round_id: str,
        seq: int,
        node_id: str,
        criterion_id: str,
        action_id: str,
        text: str | None,
    ) -> TurnLog:
        """Valida e constrói o `TurnLog` de resposta a uma pergunta extra do Rafael."""
        if action_id != PROBE_ACTION_ID:
            raise ActionNotAvailableError("body.action_id", "Ação indisponível neste momento.")
        GameService._validate_free_text(text, PROBE_MAX_CHARS)
        return TurnLog(
            session_id=session_id,
            round_id=round_id,
            seq=seq,
            node_from=node_id,
            action_id=f"{PROBE_PREFIX}{criterion_id}",
            text=text,
            node_to=node_id,
            decided_by=DecidedBy.PROBE,
        )

    def _probe_ids_on_entry(
        self,
        round: Round,
        scenario: Scenario,
        progress: _GraphProgress,
        action: Action,
        text: str | None,
        target_id: str,
    ) -> str | None:
        """Calcula os `probe_ids` ao entrar em um nó de fim não-`bad`, ou devolve `None`."""
        target_node = next((n for n in round.nodes if n.id == target_id), None)
        if target_node is None or target_node.ending is None or target_node.ending == Ending.BAD:
            return None
        replies = list(progress.replies)
        if action.kind == ActionKind.CHOICE:
            say_text = action.say if action.say is not None else action.label
            replies.append((action.id, say_text))
        elif action.kind == ActionKind.REPLY:
            replies.append((action.id, text or ""))
        probes = self._scorer.pending_probes(round, replies, scenario.stack.terms)
        if not probes:
            return None
        return json.dumps([criterion.id for criterion in probes])

    @staticmethod
    def _resolve_route(
        round: Round,
        scenario: Scenario,
        progress: _GraphProgress,
        action: Action,
        text: str | None,
        opened: set[str],
    ) -> tuple[str, DecidedBy]:
        """Decide o próximo nó pela regex ou pela rota padrão, sem chamar LLM."""
        if action.kind != ActionKind.REPLY:
            target_id = GraphNavigator.next_node_id(
                progress.current_node, action, text, opened, progress.visited, scenario.stack.terms
            )
            return target_id, DecidedBy.REGEX
        matched = GraphNavigator.regex_route(
            progress.current_node, action, text, opened, progress.visited, scenario.stack.terms
        )
        if matched is not None:
            return matched.goto, DecidedBy.REGEX
        return action.routes[-1].goto, DecidedBy.DEFAULT

    def get_summary(self, session_id: str) -> Summary:
        """Resumo das rodadas concluídas, na ordem do cenário; o máximo soma só elas."""
        with self._database.session() as db:
            scenario = self._scenario_of(db, session_id)
            results = self._results(db, session_id)
            report_row = db.get(SessionReport, session_id)
        rounds = [results[r.id] for r in scenario.rounds if r.id in results]
        total = sum(r.score for r in rounds)
        total_max = sum(r.max for r in rounds)
        report = (
            PlayerReport.model_validate_json(report_row.report_json)
            if report_row is not None
            else None
        )
        return Summary(
            scenario_id=scenario.id,
            rounds=rounds,
            total_score=total,
            total_max=total_max,
            grade=RubricScorer.grade_for(total, total_max),
            report=report,
        )

    @staticmethod
    def _lock_session(db: Session, session_id: str) -> GameSession | None:
        """Busca a partida travando a linha no Postgres (`FOR UPDATE`) durante a escrita."""
        stmt = select(GameSession).where(col(GameSession.id) == session_id)
        if db.get_bind().dialect.name == "postgresql":
            stmt = stmt.with_for_update()
        return db.exec(stmt).first()

    def _scenario_of(self, db: Session, session_id: str) -> Scenario:
        """Cenário e stack da partida (ou só a rodada de treino); 404 de partida vem antes."""
        game_session = db.get(GameSession, session_id)
        if game_session is None:
            raise SessionNotFoundError(session_id)
        stacks_map = self._scenarios.get(game_session.scenario_id)
        if stacks_map is None:
            raise ScenarioNotFoundError(game_session.scenario_id)
        scenario = stacks_map.get(game_session.stack)
        if scenario is None:
            raise SessionNotFoundError(session_id)
        practice = db.get(PracticeSession, session_id)
        if practice is None:
            return scenario
        target = next((r for r in scenario.rounds if r.id == practice.round_id), None)
        if target is None:
            raise SessionNotFoundError(session_id)
        version_map = (
            {target.id: scenario.round_versions[target.id]}
            if target.id in scenario.round_versions
            else {}
        )
        return scenario.model_copy(update={"rounds": [target], "round_versions": version_map})

    @staticmethod
    def _results(db: Session, session_id: str) -> dict[str, RoundResult]:
        """Resultados já guardados da partida, por id de rodada."""
        rows = db.exec(
            select(StoredRoundResult).where(col(StoredRoundResult.session_id) == session_id)
        ).all()
        return {row.round_id: RoundResult.model_validate_json(row.result_json) for row in rows}

    @staticmethod
    def _current_round(scenario: Scenario, done: set[str]) -> Round | None:
        """Primeira rodada ainda sem resposta; `None` quando a partida terminou."""
        return next((r for r in scenario.rounds if r.id not in done), None)

    @staticmethod
    def _find_round(scenario: Scenario, round_id: str) -> Round:
        """Procura a rodada no cenário ou levanta `RoundNotFoundError`."""
        round = next((r for r in scenario.rounds if r.id == round_id), None)
        if round is None:
            raise RoundNotFoundError(round_id)
        return round

    def _accessible_round(self, scenario: Scenario, done: set[str], round_id: str) -> Round:
        """Rodada liberada ao jogador: a atual ou uma já concluída; senão `RoundLockedError`."""
        round = self._find_round(scenario, round_id)
        current = self._current_round(scenario, done)
        if round_id not in done and (current is None or current.id != round_id):
            raise RoundLockedError(round_id)
        return round

    @staticmethod
    def _validate_answers(round: Round, answers: dict[str, str]) -> None:
        """Só perguntas da rodada e respostas dentro do `max_chars` de cada uma."""
        questions = {q.id: q for q in round.questions}
        for question_id, text in answers.items():
            question = questions.get(question_id)
            if question is None:
                raise InvalidAnswerError(question_id, "Pergunta desconhecida.")
            if len(text) > question.max_chars:
                raise InvalidAnswerError(
                    question_id, f"Resposta acima de {question.max_chars} caracteres."
                )

    @staticmethod
    def _opened_artifacts(db: Session, session_id: str) -> set[str]:
        """Ids dos artefatos já abertos pelo jogador na partida."""
        return {
            row.artifact_id
            for row in db.exec(
                select(OpenedArtifact).where(col(OpenedArtifact.session_id) == session_id)
            ).all()
        }

    @staticmethod
    def _turn_logs(db: Session, session_id: str, round_id: str) -> list[TurnLog]:
        """Turnos registrados da rodada, em ordem crescente de `seq`."""
        return list(
            db.exec(
                select(TurnLog)
                .where(col(TurnLog.session_id) == session_id)
                .where(col(TurnLog.round_id) == round_id)
                .order_by(col(TurnLog.seq))
            ).all()
        )

    @staticmethod
    def _next_round_id(scenario: Scenario, round: Round) -> str | None:
        """Id da rodada seguinte no cenário, ou `None` se for a última."""
        index = scenario.rounds.index(round)
        following = scenario.rounds[index + 1] if index + 1 < len(scenario.rounds) else None
        return following.id if following else None

    @staticmethod
    def _reconstruct_graph(round: Round, logs: list[TurnLog]) -> _GraphProgress:
        """Reconstrói nó atual, transcrição, artefatos revelados e falas a partir do `TurnLog`."""
        node_map = {n.id: n for n in round.nodes}
        current_node = node_map.get(round.start or "")
        if current_node is None:
            logger.warning(
                "Rodada %s sem nó inicial %r ao reconstruir histórico.", round.id, round.start
            )
            raise SessionNotFoundError(round.id)
        clock = current_node.clock if current_node.clock is not None else round.clock
        visited: set[str] = {current_node.id}
        revealed: set[str] = set(current_node.reveal)
        transcript: list[TranscriptEntry] = [
            TranscriptEntry(seq=idx, kind="message", sender=msg.sender, text=msg.text)
            for idx, msg in enumerate(current_node.messages)
        ]
        replies: list[tuple[str, str]] = []
        criterion_map = {c.id: c for c in round.rubric}
        triggered_probes: list[str] = []
        answered_probes: set[str] = set()

        for log in logs:
            if log.action_id.startswith(PROBE_PREFIX):
                cid = log.action_id.removeprefix(PROBE_PREFIX)
                answered_probes.add(cid)
                reply_text = log.text or ""
                transcript.append(
                    TranscriptEntry(
                        seq=len(transcript),
                        kind="player",
                        sender="player",
                        text=reply_text,
                    )
                )
                replies.append((log.action_id, reply_text))
                remaining = [p for p in triggered_probes if p not in answered_probes]
                if remaining:
                    question = GameService._probe_question(criterion_map, remaining[0], log)
                    transcript.append(
                        TranscriptEntry(
                            seq=len(transcript),
                            kind="message",
                            sender="rafael",
                            text=question,
                        )
                    )
                else:
                    for msg in current_node.messages:
                        transcript.append(
                            TranscriptEntry(
                                seq=len(transcript),
                                kind="message",
                                sender=msg.sender,
                                text=msg.text,
                            )
                        )
                continue

            node_from = node_map.get(log.node_from)
            if node_from is None:
                logger.warning(
                    "TurnLog obsoleto na sessão %s (rodada %s, seq %d): node_from %r ausente.",
                    log.session_id,
                    log.round_id,
                    log.seq,
                    log.node_from,
                )
                raise SessionNotFoundError(log.session_id)
            action = next((a for a in node_from.actions if a.id == log.action_id), None)
            if action is None:
                logger.warning(
                    "TurnLog obsoleto na sessão %s (rodada %s, seq %d): action_id %r ausente.",
                    log.session_id,
                    log.round_id,
                    log.seq,
                    log.action_id,
                )
                raise SessionNotFoundError(log.session_id)
            revealed.update(action.reveal)

            if action.kind == ActionKind.INVESTIGATE:
                transcript.append(
                    TranscriptEntry(
                        seq=len(transcript),
                        kind="action",
                        sender="player",
                        text=f"Você: {action.label}",
                    )
                )
            elif action.kind == ActionKind.CHOICE:
                say_text = action.say if action.say is not None else action.label
                transcript.append(
                    TranscriptEntry(
                        seq=len(transcript),
                        kind="player",
                        sender="player",
                        text=say_text,
                    )
                )
                replies.append((action.id, say_text))
            else:
                reply_text = log.text or ""
                transcript.append(
                    TranscriptEntry(
                        seq=len(transcript),
                        kind="player",
                        sender="player",
                        text=reply_text,
                    )
                )
                replies.append((action.id, reply_text))

            stayed_in_place = action.kind == ActionKind.INVESTIGATE and action.goto is None
            target_node = node_map.get(log.node_to)
            if target_node is None:
                logger.warning(
                    "TurnLog obsoleto na sessão %s (rodada %s, seq %d): node_to %r ausente.",
                    log.session_id,
                    log.round_id,
                    log.seq,
                    log.node_to,
                )
                raise SessionNotFoundError(log.session_id)
            current_node = target_node
            if not stayed_in_place:
                first_visit = current_node.id not in visited
                visited.add(current_node.id)
                revealed.update(current_node.reveal)
                if current_node.clock is not None:
                    clock = current_node.clock
                if log.probe_ids is not None:
                    triggered_probes = GameService._parse_probe_ids(log)
                    if triggered_probes:
                        question = GameService._probe_question(
                            criterion_map, triggered_probes[0], log
                        )
                        transcript.append(
                            TranscriptEntry(
                                seq=len(transcript),
                                kind="message",
                                sender="rafael",
                                text=question,
                            )
                        )
                else:
                    node_msgs = (
                        current_node.messages if first_visit else current_node.revisit_messages
                    )
                    for msg in node_msgs:
                        transcript.append(
                            TranscriptEntry(
                                seq=len(transcript),
                                kind="message",
                                sender=msg.sender,
                                text=msg.text,
                            )
                        )

        pending_probes = [cid for cid in triggered_probes if cid not in answered_probes]
        return _GraphProgress(
            current_node=current_node,
            clock=clock,
            visited=visited,
            revealed=revealed,
            transcript=transcript,
            replies=replies,
            pending_probes=pending_probes,
        )

    @staticmethod
    def _parse_probe_ids(log: TurnLog) -> list[str]:
        """Lê a lista JSON de `probe_ids` gravada no `TurnLog`."""
        try:
            data = json.loads(log.probe_ids or "[]")
        except json.JSONDecodeError:
            logger.warning(
                "TurnLog obsoleto na sessão %s (rodada %s, seq %d): probe_ids inválido.",
                log.session_id,
                log.round_id,
                log.seq,
            )
            raise SessionNotFoundError(log.session_id) from None
        if not isinstance(data, list) or not all(isinstance(item, str) for item in data):
            logger.warning(
                "TurnLog obsoleto na sessão %s (rodada %s, seq %d): probe_ids inválido.",
                log.session_id,
                log.round_id,
                log.seq,
            )
            raise SessionNotFoundError(log.session_id)
        return data

    @staticmethod
    def _probe_question(criterion_map: dict[str, Criterion], cid: str, log: TurnLog) -> str:
        """Busca a pergunta extra de um critério, ou falha seguro se o cenário mudou."""
        criterion = criterion_map.get(cid)
        if criterion is None or criterion.probe is None:
            logger.warning(
                "TurnLog obsoleto na sessão %s (rodada %s, seq %d): probe %r ausente.",
                log.session_id,
                log.round_id,
                log.seq,
                cid,
            )
            raise SessionNotFoundError(log.session_id)
        return criterion.probe

    @staticmethod
    def _build_turn_state(
        round: Round,
        progress: _GraphProgress,
        opened: set[str],
        result: RoundResult | None,
        timer: TurnTimer | None = None,
    ) -> TurnState:
        """Monta o `TurnState` público sem vazar rotas, nós não visitados nem `red_herring`."""
        artifacts = [
            PublicArtifact.from_artifact(a) for a in round.artifacts if a.id in progress.revealed
        ]
        probe: PublicProbe | None = None
        if progress.pending_probes:
            cid = progress.pending_probes[0]
            criterion = next(c for c in round.rubric if c.id == cid)
            assert criterion.probe is not None
            probe = PublicProbe(criterion_id=cid, question=criterion.probe)
            actions: list[PublicAction] = []
        elif result is not None or progress.current_node.ending is not None:
            actions = []
        else:
            avail = GraphNavigator.available_actions(
                progress.current_node, opened, progress.visited
            )
            actions = [GameService._to_public_action(a) for a in avail]
        return TurnState(
            node_id=progress.current_node.id,
            clock=progress.clock,
            transcript=progress.transcript,
            artifacts=artifacts,
            actions=actions,
            probe=probe,
            timer=timer,
            result=result,
        )

    @staticmethod
    def _to_public_action(action: Action) -> PublicAction:
        """Converte uma ação do cenário para a forma pública entregue ao cliente."""
        return PublicAction(
            id=action.id,
            kind=action.kind,
            label=action.label,
            prompt=action.prompt,
            max_chars=action.max_chars if action.kind == ActionKind.REPLY else None,
        )
