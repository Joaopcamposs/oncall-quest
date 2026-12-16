"""Regras do jogo: partidas, rodadas liberadas, artefatos abertos e correção das respostas.

Os métodos levantam exceções próprias; quem as traduz em HTTP é `oncall.errors`.
"""

import uuid

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from oncall.db.database import Database
from oncall.db.tables import GameSession, OpenedArtifact, StoredRoundResult
from oncall.domain.scenario import Round, Scenario
from oncall.schemas import AnswersBody, RoundResult, SessionCreated, SessionState, Summary
from oncall.services.scorer import RubricScorer, grade_for


class ScenarioNotFoundError(Exception):
    """O cenário pedido não existe."""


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


class GameService:
    """Casos de uso do jogo sobre os cenários carregados, o banco e o corretor injetados."""

    def __init__(
        self, scenarios: dict[str, Scenario], database: Database, scorer: RubricScorer
    ) -> None:
        """Recebe tudo pronto: nada é lido nem criado aqui."""
        self._scenarios = scenarios
        self._database = database
        self._scorer = scorer

    def list_scenarios(self) -> list[Scenario]:
        """Cenários disponíveis, na ordem em que foram carregados."""
        return list(self._scenarios.values())

    def get_scenario(self, scenario_id: str) -> Scenario:
        """Devolve um cenário ou levanta `ScenarioNotFoundError`."""
        scenario = self._scenarios.get(scenario_id)
        if scenario is None:
            raise ScenarioNotFoundError(scenario_id)
        return scenario

    def create_session(self, scenario_id: str) -> SessionCreated:
        """Abre uma partida na primeira rodada do cenário."""
        scenario = self.get_scenario(scenario_id)
        session_id = uuid.uuid4().hex
        with self._database.session() as db:
            db.add(GameSession(id=session_id, scenario_id=scenario.id))
            db.commit()
        return SessionCreated(session_id=session_id, current_round_id=scenario.rounds[0].id)

    def get_state(self, session_id: str) -> SessionState:
        """Andamento da partida: rodada atual, concluídas e pontos."""
        with self._database.session() as db:
            scenario = self._scenario_of(db, session_id)
            results = self._results(db, session_id)
        current = self._current_round(scenario, set(results))
        return SessionState(
            scenario_id=scenario.id,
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
        """Corrige e guarda as respostas da rodada. Uma submissão por rodada."""
        with self._database.session() as db:
            scenario = self._scenario_of(db, session_id)
            done = set(self._results(db, session_id))
            round = self._find_round(scenario, round_id)
            if round_id in done:
                raise RoundAlreadyAnsweredError(round_id)
            self._accessible_round(scenario, done, round_id)
            self._validate_answers(round, answers)

            opened = {
                row.artifact_id
                for row in db.exec(
                    select(OpenedArtifact).where(col(OpenedArtifact.session_id) == session_id)
                ).all()
            }
            result = self._scorer.score(round, answers, opened)
            index = scenario.rounds.index(round)
            following = scenario.rounds[index + 1] if index + 1 < len(scenario.rounds) else None
            result.next_round_id = following.id if following else None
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
            return result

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
            grade=grade_for(total, total_max),
        )

    def _scenario_of(self, db: Session, session_id: str) -> Scenario:
        """Cenário da partida; 404 de partida vem antes do de cenário."""
        game_session = db.get(GameSession, session_id)
        if game_session is None:
            raise SessionNotFoundError(session_id)
        return self.get_scenario(game_session.scenario_id)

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
