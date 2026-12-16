from __future__ import annotations

import os
import uuid
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.db import GameSession, OpenedArtifact, StoredRoundResult, make_engine
from app.loader import load_all
from app.models import (
    AnswersBody,
    CreateSession,
    PublicArtifact,
    PublicQuestion,
    PublicRound,
    Round,
    RoundRef,
    RoundResult,
    Scenario,
    ScenarioDetail,
    ScenarioSummary,
    SessionCreated,
    SessionState,
    Summary,
)
from app.scorer import RubricScorer, Scorer, grade_for

DEFAULT_SCENARIOS_DIR = Path(__file__).resolve().parents[2] / "scenarios"
CORS_ORIGINS = ["http://localhost:5173"]


class Game:
    """Holds loaded scenarios, DB engine and scorer for one app instance."""

    def __init__(self, scenarios: dict[str, Scenario], engine, scorer: Scorer):
        self.scenarios = scenarios
        self.engine = engine
        self.scorer = scorer

    def scenario(self, sid: str) -> Scenario:
        if sid not in self.scenarios:
            raise HTTPException(404, "Cenário não encontrado")
        return self.scenarios[sid]

    def session(self, db: Session, sid: str) -> GameSession:
        s = db.get(GameSession, sid)
        if s is None:
            raise HTTPException(404, "Sessão não encontrada")
        return s

    def results(self, db: Session, sid: str) -> dict[str, StoredRoundResult]:
        rows = db.exec(select(StoredRoundResult).where(StoredRoundResult.session_id == sid)).all()
        return {r.round_id: r for r in rows}

    @staticmethod
    def current_round(scenario: Scenario, done: set[str]) -> Round | None:
        return next((r for r in scenario.rounds if r.id not in done), None)


def build_router(game: Game) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/scenarios", response_model=list[ScenarioSummary])
    def list_scenarios():
        return [
            ScenarioSummary(
                **s.meta.model_dump(
                    include={"id", "title", "summary", "difficulty", "estimated_minutes", "tags"}
                ),
                rounds_count=len(s.rounds),
            )
            for s in game.scenarios.values()
        ]

    @router.get("/scenarios/{scenario_id}", response_model=ScenarioDetail)
    def get_scenario(scenario_id: str):
        s = game.scenario(scenario_id)
        m = s.meta
        return ScenarioDetail(
            id=m.id,
            title=m.title,
            summary=m.summary,
            difficulty=m.difficulty,
            estimated_minutes=m.estimated_minutes,
            tags=m.tags,
            characters=m.characters,
            glossary=m.glossary,
            rounds=[RoundRef(id=r.id, order=r.order, title=r.title) for r in s.rounds],
        )

    @router.post("/sessions", response_model=SessionCreated, status_code=201)
    def create_session(body: CreateSession):
        s = game.scenario(body.scenario_id)
        sid = uuid.uuid4().hex
        with Session(game.engine) as db:
            db.add(GameSession(id=sid, scenario_id=s.id))
            db.commit()
        return SessionCreated(session_id=sid, current_round_id=s.rounds[0].id)

    @router.get("/sessions/{sid}", response_model=SessionState)
    def get_session(sid: str):
        with Session(game.engine) as db:
            gs = game.session(db, sid)
            sc = game.scenario(gs.scenario_id)
            results = game.results(db, sid)
            cur = game.current_round(sc, set(results))
            score = sum(
                RoundResult.model_validate_json(r.result_json).score for r in results.values()
            )
            return SessionState(
                scenario_id=sc.id,
                current_round_id=cur.id if cur else None,
                completed_round_ids=[r.id for r in sc.rounds if r.id in results],
                total_score=score,
                total_max=sum(r.max_points for r in sc.rounds),
            )

    def _accessible_round(sc: Scenario, results: dict, rid: str) -> Round:
        rnd = next((r for r in sc.rounds if r.id == rid), None)
        if rnd is None:
            raise HTTPException(404, "Rodada não encontrada")
        cur = game.current_round(sc, set(results))
        if rid not in results and (cur is None or cur.id != rid):
            raise HTTPException(403, "Rodada ainda não liberada")
        return rnd

    @router.get("/sessions/{sid}/rounds/{rid}", response_model=PublicRound)
    def get_round(sid: str, rid: str):
        with Session(game.engine) as db:
            gs = game.session(db, sid)
            sc = game.scenario(gs.scenario_id)
            rnd = _accessible_round(sc, game.results(db, sid), rid)
        return PublicRound(
            id=rnd.id,
            order=rnd.order,
            title=rnd.title,
            clock=rnd.clock,
            narrative=rnd.narrative,
            artifacts=[
                PublicArtifact(
                    id=a.id, type=a.type, title=a.title, language=a.language, content=a.content
                )
                for a in rnd.artifacts
            ],
            questions=[
                PublicQuestion(id=q.id, prompt=q.prompt, max_chars=q.max_chars)
                for q in rnd.questions
            ],
        )

    @router.post("/sessions/{sid}/artifacts/{aid}/open", status_code=204)
    def open_artifact(sid: str, aid: str):
        with Session(game.engine) as db:
            gs = game.session(db, sid)
            sc = game.scenario(gs.scenario_id)
            owner = next((r for r in sc.rounds if any(a.id == aid for a in r.artifacts)), None)
            if owner is None:
                raise HTTPException(404, "Artefato não encontrado")
            _accessible_round(sc, game.results(db, sid), owner.id)
            if db.get(OpenedArtifact, (sid, aid)) is None:
                db.add(OpenedArtifact(session_id=sid, artifact_id=aid))
                db.commit()
        return Response(status_code=204)

    @router.post("/sessions/{sid}/rounds/{rid}/answers", response_model=RoundResult)
    def submit_answers(sid: str, rid: str, body: AnswersBody):
        with Session(game.engine) as db:
            gs = game.session(db, sid)
            sc = game.scenario(gs.scenario_id)
            results = game.results(db, sid)
            rnd = next((r for r in sc.rounds if r.id == rid), None)
            if rnd is None:
                raise HTTPException(404, "Rodada não encontrada")
            if rid in results:
                raise HTTPException(409, "Rodada já respondida")
            _accessible_round(sc, results, rid)

            questions = {q.id: q for q in rnd.questions}
            for qid, text in body.answers.items():
                if qid not in questions:
                    raise HTTPException(422, f"Pergunta desconhecida '{qid}'")
                if len(text) > questions[qid].max_chars:
                    raise HTTPException(
                        422, f"Resposta de '{qid}' excede {questions[qid].max_chars} caracteres"
                    )

            opened = {
                o.artifact_id
                for o in db.exec(
                    select(OpenedArtifact).where(OpenedArtifact.session_id == sid)
                ).all()
            }
            result = game.scorer.score(rnd, body.answers, opened)
            idx = sc.rounds.index(rnd)
            nxt = sc.rounds[idx + 1] if idx + 1 < len(sc.rounds) else None
            result.next_round_id = nxt.id if nxt else None
            db.add(
                StoredRoundResult(
                    session_id=sid,
                    round_id=rid,
                    answers_json=body.model_dump_json(),
                    result_json=result.model_dump_json(),
                )
            )
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                raise HTTPException(409, "Rodada já respondida") from None
            return result

    @router.get("/sessions/{sid}/summary", response_model=Summary)
    def summary(sid: str):
        with Session(game.engine) as db:
            gs = game.session(db, sid)
            sc = game.scenario(gs.scenario_id)
            results = game.results(db, sid)
        rounds = [
            RoundResult.model_validate_json(results[r.id].result_json)
            for r in sc.rounds
            if r.id in results
        ]
        total = sum(r.score for r in rounds)
        total_max = sum(r.max for r in rounds)
        return Summary(
            scenario_id=sc.id,
            rounds=rounds,
            total_score=total,
            total_max=total_max,
            grade=grade_for(total, total_max),
        )

    return router


def create_app(
    scenarios_dir: Path | None = None,
    database_url: str | None = None,
    scorer: Scorer | None = None,
) -> FastAPI:
    scenarios_dir = scenarios_dir or Path(os.environ.get("SCENARIOS_DIR", DEFAULT_SCENARIOS_DIR))
    database_url = database_url or os.environ.get("DATABASE_URL", "sqlite:///./oncall.db")
    game = Game(load_all(scenarios_dir), make_engine(database_url), scorer or RubricScorer())

    app = FastAPI(title="OnCall Quest API", docs_url="/docs")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    app.include_router(build_router(game))
    return app


def __getattr__(name: str):
    # Lazy module-level `app` so `uvicorn app.main:app` works without import-time side effects
    # for tests that only use create_app().
    if name == "app":
        instance = create_app()
        globals()["app"] = instance
        return instance
    raise AttributeError(name)
