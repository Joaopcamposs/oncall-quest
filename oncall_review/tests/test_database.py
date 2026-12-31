"""Isolamento do `MetaData`, prefixo `review_*`, limites de pool e envio único concorrente."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sqlmodel import SQLModel

from oncall_review.backend.db.database import MAX_OVERFLOW, POOL_SIZE, Database
from oncall_review.backend.db.tables import metadata
from oncall_review.backend.domain.scenario import Verdict
from oncall_review.backend.errors import SessionAlreadySubmittedError
from oncall_review.backend.schemas import SubmitReviewRequest
from oncall_review.backend.services.game import ReviewGameService
from oncall_review.backend.services.retention import RetentionService
from oncall_review.backend.services.scenario_loader import ScenarioLoader
from oncall_review.backend.services.scorer import ReviewScorer


def test_metadata_is_isolated_and_prefixed():
    assert metadata is not SQLModel.metadata
    assert set(metadata.tables.keys()) == {"review_sessions"}
    assert all(name.startswith("review_") for name in metadata.tables)
    assert POOL_SIZE + MAX_OVERFLOW <= 3


def test_concurrent_review_submission_allows_only_one(tmp_path: Path):
    db_file = tmp_path / "review.db"
    database = Database(f"sqlite:///{db_file}")
    database.create_tables()
    scenarios = ScenarioLoader(Path("oncall_review/scenarios")).load_all()
    service = ReviewGameService(scenarios, database, ReviewScorer(), RetentionService(database))
    sid = service.create_session("customer-order-history")

    def attempt(_: int) -> str:
        try:
            service.submit_review(sid, SubmitReviewRequest(verdict=Verdict.APPROVE, comments=[]))
            return "ok"
        except SessionAlreadySubmittedError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(attempt, range(4)))

    assert outcomes.count("ok") == 1
    assert outcomes.count("conflict") == 3
