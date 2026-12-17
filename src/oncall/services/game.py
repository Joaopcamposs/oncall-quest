"""Regras do jogo: partidas, rodadas liberadas, artefatos abertos e correção das respostas.

Os métodos levantam exceções próprias; quem as traduz em HTTP é `oncall.errors`.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic import TypeAdapter
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from oncall.db.database import Database
from oncall.db.tables import GameSession, OpenedArtifact, StoredRoundResult, TurnLog
from oncall.domain.scenario import (
    Action,
    ActionKind,
    Node,
    NodeMessage,
    Round,
    RoundMode,
    Route,
    Scenario,
)
from oncall.schemas import (
    AnswersBody,
    DecidedBy,
    LlmStatus,
    PublicAction,
    PublicArtifact,
    PublicRound,
    RoundResult,
    SessionCreated,
    SessionState,
    Summary,
    TranscriptEntry,
    TurnState,
    TurnTimer,
)
from oncall.services.graph import DurationParser, GraphNavigator
from oncall.services.llm import (
    VOICE_SENDERS,
    LlmKeyInvalidError,
    LlmUnavailableError,
    RafaelDirector,
)
from oncall.services.scorer import RubricScorer
from oncall.settings import DEFAULT_LLM_MAX_CALLS_PER_SESSION

if TYPE_CHECKING:
    from oncall.services.llm_keys import LlmKeyStore

MAX_TURNS_PER_ROUND = 200
MAX_CONSECUTIVE_STAYS = 2
NODE_MESSAGE_LIST = TypeAdapter(list[NodeMessage])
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


class GameService:
    """Casos de uso do jogo sobre os cenários carregados, o banco e o corretor injetados."""

    def __init__(
        self,
        scenarios: dict[str, dict[str, Scenario]],
        database: Database,
        scorer: RubricScorer,
        director: RafaelDirector | None = None,
        keys: LlmKeyStore | None = None,
        max_llm_calls: int = DEFAULT_LLM_MAX_CALLS_PER_SESSION,
    ) -> None:
        """Recebe tudo pronto: nada é lido nem criado aqui."""
        self._scenarios = scenarios
        self._database = database
        self._scorer = scorer
        self._director = director
        self._keys = keys
        self._max_llm_calls = max_llm_calls

    def list_scenarios(self) -> list[Scenario]:
        """Cenários disponíveis (na stack padrão), na ordem em que foram carregados."""
        return [next(iter(stacks.values())) for stacks in self._scenarios.values()]

    def get_scenario(self, scenario_id: str, stack: str | None = None) -> Scenario:
        """Devolve um cenário na stack pedida (ou na padrão), ou levanta erro."""
        return self._resolve_scenario(scenario_id, stack, "query.stack")

    def create_session(self, scenario_id: str, stack: str | None = None) -> SessionCreated:
        """Abre uma partida na primeira rodada do cenário e na stack escolhida."""
        scenario = self._resolve_scenario(scenario_id, stack, "body.stack")
        session_id = uuid.uuid4().hex
        with self._database.session() as db:
            db.add(GameSession(id=session_id, scenario_id=scenario.id, stack=scenario.stack.id))
            db.commit()
        return SessionCreated(session_id=session_id, current_round_id=scenario.rounds[0].id)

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
        """Andamento da partida: rodada atual, concluídas e pontos."""
        with self._database.session() as db:
            scenario = self._scenario_of(db, session_id)
            results = self._results(db, session_id)
        current = self._current_round(scenario, set(results))
        return SessionState(
            scenario_id=scenario.id,
            stack=scenario.stack.id,
            current_round_id=current.id if current else None,
            completed_round_ids=[r.id for r in scenario.rounds if r.id in results],
            total_score=sum(r.score for r in results.values()),
            total_max=sum(r.max_points for r in scenario.rounds),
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
        with self._database.session() as db:
            scenario = self._scenario_of(db, session_id)
            done = set(self._results(db, session_id))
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
            db.add(
                StoredRoundResult(
                    session_id=session_id,
                    round_id=round_id,
                    answers_json=AnswersBody(answers=answers).model_dump_json(),
                    result_json=result.model_dump_json(),
                )
            )
            try:
                db.commit()
            except IntegrityError:
                # Duas submissões simultâneas: a chave composta deixa passar só a primeira.
                db.rollback()
                raise RoundAlreadyAnsweredError(round_id) from None
        if result.next_round_id is None and self._keys is not None:
            self._keys.forget(session_id)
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
        llm_status = self._read_key_status(session_id)
        return self._build_turn_state(
            round, progress, opened, results.get(round_id), llm_status=llm_status
        )

    def take_turn(
        self, session_id: str, round_id: str, action_id: str, text: str | None
    ) -> TurnState:
        """Executa um turno no grafo em duas fases (sem segurar o banco durante o LLM)."""
        with self._database.session() as db:
            session_row = db.get(GameSession, session_id)
            if session_row is None:
                raise SessionNotFoundError(session_id)
            scenario = self._scenario_of(db, session_id)
            results = self._results(db, session_id)
            round = self._accessible_round(scenario, set(results), round_id)
            if round.mode != RoundMode.GRAPH:
                raise WrongRoundModeError(round_id)
            if round_id in results:
                raise RoundAlreadyAnsweredError(round_id)

            logs = self._turn_logs(db, session_id, round_id)
            if len(logs) >= MAX_TURNS_PER_ROUND:
                raise TurnLimitError(round_id)

            opened = self._opened_artifacts(db, session_id)
            progress = self._reconstruct_graph(round, logs)
            avail = {
                a.id: a
                for a in GraphNavigator.available_actions(
                    progress.current_node, opened, progress.visited
                )
            }
            action = avail.get(action_id)
            if action is None:
                raise ActionNotAvailableError("body.action_id", "Ação indisponível neste momento.")

            if action.kind == ActionKind.REPLY:
                if text is None or not text.strip():
                    raise ActionNotAvailableError(
                        "body.text", "Resposta obrigatória para esta ação."
                    )
                if len(text) > action.max_chars:
                    raise ActionNotAvailableError(
                        "body.text", f"Resposta acima de {action.max_chars} caracteres."
                    )
            expected_seq = len(logs)
            llm_calls_used = session_row.llm_calls
            is_last_round = self._next_round_id(scenario, round) is None

        api_key, key_expired = (
            self._keys.check_key(session_id)
            if self._director is not None and self._keys is not None
            else (None, False)
        )
        (
            target_id,
            decided_by,
            is_stay,
            messages_json,
            llm_status,
            llm_calls_delta,
            should_forget_key,
        ) = self._resolve_turn_phase2(
            round=round,
            scenario=scenario,
            progress=progress,
            logs=logs,
            action=action,
            text=text,
            opened=opened,
            api_key=api_key,
            key_expired=key_expired,
            llm_calls_used=llm_calls_used,
        )

        with self._database.session() as db:
            if llm_calls_delta > 0:
                session_row = db.get(GameSession, session_id)
                if session_row is not None:
                    session_row.llm_calls += llm_calls_delta
            log = TurnLog(
                session_id=session_id,
                round_id=round_id,
                seq=expected_seq,
                node_from=progress.current_node.id,
                action_id=action.id,
                text=text if action.kind == ActionKind.REPLY else None,
                node_to=target_id,
                messages_json=messages_json,
                decided_by=decided_by,
            )
            db.add(log)

            updated_logs = [*logs, log]
            updated_progress = self._reconstruct_graph(round, updated_logs)
            result: RoundResult | None = None
            if updated_progress.current_node.ending is not None:
                result = self._scorer.score_graph(
                    round,
                    updated_progress.replies,
                    opened,
                    updated_progress.visited,
                    updated_progress.current_node,
                    scenario.stack.terms,
                )
                result.next_round_id = self._next_round_id(scenario, round)
                db.add(
                    StoredRoundResult(
                        session_id=session_id,
                        round_id=round_id,
                        answers_json="{}",
                        result_json=result.model_dump_json(),
                    )
                )

            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                raise TurnConflictError(round_id) from None

        if (should_forget_key or (result is not None and is_last_round)) and self._keys is not None:
            self._keys.forget(session_id)

        stayed_in_place = (action.kind == ActionKind.INVESTIGATE and action.goto is None) or is_stay
        timer: TurnTimer | None = None
        if (
            not stayed_in_place
            and updated_progress.current_node.timer_seconds is not None
            and result is None
        ):
            nudge = updated_progress.current_node.timer_nudge
            assert nudge is not None
            player_text = (text or "") if action.kind == ActionKind.REPLY else (action.say or "")
            parsed = DurationParser.seconds_in(player_text)
            timer = TurnTimer(
                seconds=parsed
                if parsed is not None
                else updated_progress.current_node.timer_seconds,
                nudge=nudge,
            )
        return self._build_turn_state(round, updated_progress, opened, result, timer, llm_status)

    def _read_key_status(self, session_id: str) -> LlmStatus:
        """Consulta o estado da chave LLM da sessão para `GET .../turn`."""
        if self._director is None or self._keys is None:
            return LlmStatus.OFF
        api_key, key_expired = self._keys.check_key(session_id)
        if key_expired:
            return LlmStatus.KEY_EXPIRED
        return LlmStatus.OK if api_key is not None else LlmStatus.OFF

    def _resolve_turn_phase2(
        self,
        round: Round,
        scenario: Scenario,
        progress: _GraphProgress,
        logs: list[TurnLog],
        action: Action,
        text: str | None,
        opened: set[str],
        api_key: str | None,
        key_expired: bool,
        llm_calls_used: int,
    ) -> tuple[str, DecidedBy, bool, str | None, LlmStatus, int, bool]:
        """Decide rota e gera falas fora da transação do banco."""
        node_map = {n.id: n for n in round.nodes}
        llm_calls_delta = 0
        llm_status = LlmStatus.KEY_EXPIRED if key_expired else LlmStatus.OFF
        should_forget_key = False
        is_stay = False

        if action.kind != ActionKind.REPLY:
            target_id = GraphNavigator.next_node_id(
                progress.current_node, action, text, opened, progress.visited, scenario.stack.terms
            )
            decided_by = DecidedBy.REGEX
        else:
            matched = GraphNavigator.regex_route(
                progress.current_node, action, text, opened, progress.visited, scenario.stack.terms
            )
            if matched is not None:
                target_id = matched.goto
                decided_by = DecidedBy.REGEX
            else:
                default_target = action.routes[-1].goto
                target_id = default_target
                decided_by = DecidedBy.DEFAULT
                if api_key is not None and self._director is not None:
                    if llm_calls_used + llm_calls_delta >= self._max_llm_calls:
                        llm_status = LlmStatus.FALLBACK
                    else:
                        eligible = GraphNavigator.eligible_routes(action, opened, progress.visited)
                        previews = [self._route_preview(r, node_map) for r in eligible]
                        allow_stay = (
                            self._consecutive_stays(logs, progress.current_node.id)
                            < MAX_CONSECUTIVE_STAYS
                        )
                        llm_calls_delta += 1
                        try:
                            choice = self._director.choose_route(
                                api_key,
                                progress.current_node,
                                eligible,
                                previews,
                                text or "",
                                allow_stay,
                            )
                        except LlmKeyInvalidError:
                            llm_status = LlmStatus.KEY_INVALID
                            should_forget_key = True
                        except LlmUnavailableError:
                            llm_status = LlmStatus.FALLBACK
                        else:
                            llm_status = LlmStatus.OK
                            if choice == "stay":
                                target_id = progress.current_node.id
                                decided_by = DecidedBy.STAY
                                is_stay = True
                            elif isinstance(choice, int):
                                target_id = eligible[choice].goto
                                decided_by = DecidedBy.LLM

        if api_key is None or self._director is None:
            return (
                target_id,
                decided_by,
                is_stay,
                None,
                llm_status,
                llm_calls_delta,
                should_forget_key,
            )

        if llm_status in (LlmStatus.FALLBACK, LlmStatus.KEY_INVALID, LlmStatus.KEY_EXPIRED):
            return (
                target_id,
                decided_by,
                is_stay,
                None,
                llm_status,
                llm_calls_delta,
                should_forget_key,
            )

        target_node = node_map[target_id]
        if target_node.ending is not None:
            return (
                target_id,
                decided_by,
                is_stay,
                None,
                LlmStatus.OK,
                llm_calls_delta,
                should_forget_key,
            )

        if action.kind == ActionKind.INVESTIGATE and action.goto is None:
            return (
                target_id,
                decided_by,
                is_stay,
                None,
                LlmStatus.OK,
                llm_calls_delta,
                should_forget_key,
            )

        if is_stay:
            if llm_calls_used + llm_calls_delta >= self._max_llm_calls:
                return (
                    action.routes[-1].goto,
                    DecidedBy.DEFAULT,
                    False,
                    None,
                    LlmStatus.FALLBACK,
                    llm_calls_delta,
                    should_forget_key,
                )
            llm_calls_delta += 1
            try:
                generated = self._director.improvise(
                    api_key,
                    progress.current_node,
                    text or "",
                    progress.transcript,
                    narrative=round.narrative,
                )
            except LlmKeyInvalidError:
                return (
                    action.routes[-1].goto,
                    DecidedBy.DEFAULT,
                    False,
                    None,
                    LlmStatus.KEY_INVALID,
                    llm_calls_delta,
                    True,
                )
            except LlmUnavailableError:
                return (
                    action.routes[-1].goto,
                    DecidedBy.DEFAULT,
                    False,
                    None,
                    LlmStatus.FALLBACK,
                    llm_calls_delta,
                    False,
                )
            return (
                target_id,
                decided_by,
                True,
                self._serialize_messages(generated),
                LlmStatus.OK,
                llm_calls_delta,
                False,
            )

        first_visit = target_id not in progress.visited
        canonical_msgs = target_node.messages if first_visit else target_node.revisit_messages
        if not canonical_msgs or not any(m.sender in VOICE_SENDERS for m in canonical_msgs):
            return (
                target_id,
                decided_by,
                False,
                None,
                LlmStatus.OK,
                llm_calls_delta,
                should_forget_key,
            )

        if llm_calls_used + llm_calls_delta >= self._max_llm_calls:
            return (
                target_id,
                decided_by,
                False,
                None,
                LlmStatus.FALLBACK,
                llm_calls_delta,
                should_forget_key,
            )

        player_utterance = (
            text
            if action.kind == ActionKind.REPLY
            else (action.say if action.kind == ActionKind.CHOICE else None)
        )
        llm_calls_delta += 1
        try:
            generated = self._director.voice(
                api_key,
                canonical_msgs,
                player_utterance,
                progress.transcript,
                narrative=round.narrative,
                node_objective=RafaelDirector.summarize_node_objective(target_node),
            )
        except LlmKeyInvalidError:
            return (
                target_id,
                decided_by,
                False,
                None,
                LlmStatus.KEY_INVALID,
                llm_calls_delta,
                True,
            )
        except LlmUnavailableError:
            return (
                target_id,
                decided_by,
                False,
                None,
                LlmStatus.FALLBACK,
                llm_calls_delta,
                False,
            )
        return (
            target_id,
            decided_by,
            False,
            self._serialize_messages(generated),
            LlmStatus.OK,
            llm_calls_delta,
            False,
        )

    @staticmethod
    def _route_preview(route: Route, node_map: dict[str, Node]) -> str:
        """Descrição curta da rota para o classificador: `intent` ou 1ª fala do destino."""
        if route.intent:
            return route.intent
        target = node_map.get(route.goto)
        if target is None:
            return route.goto
        for msg in target.messages:
            if msg.sender in VOICE_SENDERS:
                return f"{msg.sender}: {msg.text}"
        return target.messages[0].text if target.messages else route.goto

    @staticmethod
    def _consecutive_stays(logs: list[TurnLog], node_id: str) -> int:
        """Conta quantos `stay` seguidos já ocorreram no nó atual."""
        count = 0
        for log in reversed(logs):
            if log.decided_by == DecidedBy.STAY and log.node_from == node_id:
                count += 1
            else:
                break
        return count

    @staticmethod
    def _serialize_messages(messages: list[NodeMessage]) -> str:
        """Serializa falas geradas para persistir em `TurnLog.messages_json`."""
        return json.dumps([m.model_dump(by_alias=True) for m in messages], ensure_ascii=False)

    @staticmethod
    def _deserialize_messages(raw: str) -> list[NodeMessage]:
        """Reconstrói `list[NodeMessage]` a partir de `TurnLog.messages_json`."""
        return NODE_MESSAGE_LIST.validate_json(raw)

    def get_summary(self, session_id: str) -> Summary:
        """Resumo das rodadas concluídas, na ordem do cenário; o máximo soma só elas."""
        with self._database.session() as db:
            scenario = self._scenario_of(db, session_id)
            results = self._results(db, session_id)
        rounds = [results[r.id] for r in scenario.rounds if r.id in results]
        total = sum(r.score for r in rounds)
        total_max = sum(r.max for r in rounds)
        return Summary(
            scenario_id=scenario.id,
            rounds=rounds,
            total_score=total,
            total_max=total_max,
            grade=RubricScorer.grade_for(total, total_max),
        )

    def _scenario_of(self, db: Session, session_id: str) -> Scenario:
        """Cenário e stack da partida; 404 de partida vem antes do de cenário."""
        game_session = db.get(GameSession, session_id)
        if game_session is None:
            raise SessionNotFoundError(session_id)
        stacks_map = self._scenarios.get(game_session.scenario_id)
        if stacks_map is None:
            raise ScenarioNotFoundError(game_session.scenario_id)
        scenario = stacks_map.get(game_session.stack)
        if scenario is None:
            raise SessionNotFoundError(session_id)
        return scenario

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

        for log in logs:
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

            is_stay = log.decided_by == DecidedBy.STAY
            stayed_in_place = (
                action.kind == ActionKind.INVESTIGATE and action.goto is None
            ) or is_stay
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
            if is_stay:
                if log.messages_json is not None:
                    for msg in GameService._deserialize_messages(log.messages_json):
                        transcript.append(
                            TranscriptEntry(
                                seq=len(transcript),
                                kind="message",
                                sender=msg.sender,
                                text=msg.text,
                            )
                        )
            elif not stayed_in_place:
                first_visit = current_node.id not in visited
                visited.add(current_node.id)
                revealed.update(current_node.reveal)
                if current_node.clock is not None:
                    clock = current_node.clock
                if log.messages_json is not None:
                    node_msgs = GameService._deserialize_messages(log.messages_json)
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

        return _GraphProgress(
            current_node=current_node,
            clock=clock,
            visited=visited,
            revealed=revealed,
            transcript=transcript,
            replies=replies,
        )

    @staticmethod
    def _build_turn_state(
        round: Round,
        progress: _GraphProgress,
        opened: set[str],
        result: RoundResult | None,
        timer: TurnTimer | None = None,
        llm_status: LlmStatus = LlmStatus.OFF,
    ) -> TurnState:
        """Monta o `TurnState` público sem vazar rotas, nós não visitados nem `red_herring`."""
        artifacts = [
            PublicArtifact.from_artifact(a) for a in round.artifacts if a.id in progress.revealed
        ]
        if result is not None or progress.current_node.ending is not None:
            actions: list[PublicAction] = []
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
            timer=timer,
            llm_status=llm_status,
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
