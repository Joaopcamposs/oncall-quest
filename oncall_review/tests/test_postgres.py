"""Testes de integração do módulo e provas de concorrência contra Postgres real."""

import os
import sys
import threading
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, inspect, text, update
from sqlalchemy.orm import Session, sessionmaker

from oncall_review.backend.db.database import Database
from oncall_review.backend.domain.scenario import Verdict
from oncall_review.backend.errors import SessionAlreadySubmittedError
from oncall_review.backend.schemas import SubmitReviewRequest
from oncall_review.backend.services.game import ReviewGameService
from oncall_review.backend.services.scenario_loader import ScenarioLoader
from oncall_review.backend.services.scorer import ReviewScorer

SCENARIOS_ROOT = Path("oncall_review/scenarios")


def _pg_url() -> str:
    url = os.getenv("POSTGRES_TEST_URL")
    if not url:
        pytest.skip("POSTGRES_TEST_URL não configurada.")
    return url


@contextmanager
def _temp_schema(url: str) -> Generator[str]:
    schema = f"test_review_{uuid.uuid4().hex[:12]}"
    admin = create_engine(url)
    try:
        yield schema
    finally:
        with admin.begin() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        admin.dispose()


@contextmanager
def _import_scenario_head(scenario_id: str) -> Generator[dict[str, ModuleType]]:
    head_path = str((SCENARIOS_ROOT / scenario_id / "head").resolve())
    module_names = [
        p.stem for p in (SCENARIOS_ROOT / scenario_id / "head").glob("*.py") if p.stem != "__init__"
    ]
    saved_modules = {name: sys.modules.pop(name, None) for name in module_names}
    old_dont_write = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.path.insert(0, head_path)
    loaded: dict[str, ModuleType] = {}
    try:
        for name in module_names:
            loaded[name] = __import__(name)
        yield loaded
    finally:
        sys.path.remove(head_path)
        for name in module_names:
            sys.modules.pop(name, None)
            prev = saved_modules[name]
            if prev is not None:
                sys.modules[name] = prev
        sys.dont_write_bytecode = old_dont_write


@pytest.mark.integration
def test_module_full_flow_isolated_schema_postgres():
    url = _pg_url()
    with _temp_schema(url) as schema:
        db = Database(url, schema=schema)
        try:
            db.create_tables()
            inspector = inspect(db.engine)
            assert inspector.get_table_names(schema=schema) == ["review_sessions"]

            scenarios = ScenarioLoader(SCENARIOS_ROOT).load_all()
            service = ReviewGameService(scenarios, db, ReviewScorer())
            sid = service.create_session("customer-order-history")

            opened = service.get_session(sid)
            assert opened.result is None

            result = service.submit_review(
                sid, SubmitReviewRequest(verdict=Verdict.APPROVE, comments=[])
            )
            assert result.score == 0
            assert service.get_session(sid).result is not None

            with pytest.raises(SessionAlreadySubmittedError):
                service.submit_review(
                    sid, SubmitReviewRequest(verdict=Verdict.REQUEST_CHANGES, comments=[])
                )
        finally:
            db.engine.dispose()


@pytest.mark.integration
def test_s2_unchecked_rowcount_race_postgres():
    url = _pg_url()
    with _temp_schema(url) as schema, _import_scenario_head("coupon-checkout") as mods:
        models = mods["models"]
        service_mod = mods["service"]
        gateway_mod = mods["gateway"]

        engine = create_engine(url, execution_options={"schema_translate_map": {None: schema}})
        with engine.begin() as conn:
            conn.execute(text(f'CREATE SCHEMA "{schema}"'))
        models.Base.metadata.create_all(engine)
        factory = sessionmaker(engine, expire_on_commit=False)
        now = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)

        with factory() as session:
            session.add(
                models.Coupon(
                    code="UNICO",
                    discount_percent=10,
                    max_uses=1,
                    used_count=0,
                    active=True,
                    expires_at=now + timedelta(days=1),
                )
            )
            session.commit()

        class OkGateway(gateway_mod.PaymentGateway):
            def charge(self, amount_cents: int, order_ref: str) -> str:
                return f"pay_{order_ref[:6]}"

        barrier = threading.Barrier(2, timeout=10)
        orig_execute = Session.execute

        def sync_before_update(self, statement, *args, **kwargs):
            if "UPDATE coupons" in str(statement):
                barrier.wait()
            return orig_execute(self, statement, *args, **kwargs)

        service = service_mod.CheckoutService(factory, OkGateway(), clock=lambda: now)
        results: list[int] = []

        def run(cid: int) -> None:
            res = service.checkout(
                service_mod.CheckoutRequest(
                    customer_id=cid, subtotal_cents=2000, coupon_code="UNICO"
                )
            )
            results.append(res.discount_cents)

        try:
            with patch.object(Session, "execute", sync_before_update):
                t1 = threading.Thread(target=run, args=(1,))
                t2 = threading.Thread(target=run, args=(2,))
                t1.start()
                t2.start()
                t1.join()
                t2.join()
            # Ambas passaram no SELECT e nenhuma conferiu rowcount == 0 -> ambas deram desconto!
            assert results == [200, 200]
            with factory() as session:
                coupon = session.get(models.Coupon, "UNICO")
                assert coupon is not None and coupon.used_count == 1
        finally:
            engine.dispose()


@pytest.mark.integration
def test_s3_payment_read_before_lock_race_postgres():
    url = _pg_url()
    with _temp_schema(url) as schema, _import_scenario_head("payment-webhook-balance") as mods:
        models = mods["models"]
        cache_mod = mods["cache"]
        ws_mod = mods["webhook_service"]

        engine = create_engine(url, execution_options={"schema_translate_map": {None: schema}})
        with engine.begin() as conn:
            conn.execute(text(f'CREATE SCHEMA "{schema}"'))
        models.Base.metadata.create_all(engine)
        factory = sessionmaker(engine, expire_on_commit=False)
        now = datetime(2026, 5, 10, 15, 0, tzinfo=UTC)

        with factory() as session:
            session.add(
                models.RestaurantBalance(
                    restaurant_id=1, available_cents=0, pending_cents=0, updated_at=now
                )
            )
            session.commit()

        class MemStore:
            def __init__(self) -> None:
                self.data: dict[str, str] = {}

            def get(self, key: str) -> str | None:
                return self.data.get(key)

            def setex(self, key: str, ttl_seconds: int, value: str) -> None:
                self.data[key] = value

            def delete(self, key: str) -> None:
                self.data.pop(key, None)

        service = ws_mod.WebhookService(
            factory, cache_mod.BalanceCache(MemStore()), clock=lambda: now
        )
        service.handle_event(
            ws_mod.PayBrWebhookEvent("e1", "payment.confirmed", "p_pg", 1, 6000, None, now)
        )

        # Defeito 2 corrigido: calcula delta a partir do snapshot lido antes da trava.
        def fixed_cumulative_refund(
            session: Session,
            bal,
            payment,
            refunded_cents: int,
            occurred_at: datetime,
            processed_at: datetime,
        ) -> None:
            delta = refunded_cents - payment.refunded_cents
            session.execute(
                update(models.OrderPayment)
                .where(models.OrderPayment.payment_id == payment.payment_id)
                .values(refunded_cents=refunded_cents)
            )
            bal.available_cents -= delta
            bal.updated_at = occurred_at

        barrier = threading.Barrier(2, timeout=10)
        original_lock = ws_mod.lock_restaurant_balance

        def synced_lock(session: Session, restaurant_id: int):
            barrier.wait()
            return original_lock(session, restaurant_id)

        def run(event_id: str, cumulative: int) -> None:
            service.handle_event(
                ws_mod.PayBrWebhookEvent(
                    event_id, "payment.refunded", "p_pg", 1, 6000, cumulative, now
                )
            )

        try:
            with (
                patch.object(ws_mod, "apply_payment_refunded", fixed_cumulative_refund),
                patch.object(ws_mod, "lock_restaurant_balance", synced_lock),
            ):
                t1 = threading.Thread(target=run, args=("pg_r1", 1500))
                t2 = threading.Thread(target=run, args=("pg_r2", 3500))
                t1.start()
                t2.start()
                t1.join()
                t2.join()
            # Mesmo com FOR UPDATE real no Postgres, ambas usaram refunded_cents=0 -> saldo 1000!
            with factory() as session:
                bal = session.get(models.RestaurantBalance, 1)
                assert bal is not None and bal.available_cents == 1000
        finally:
            engine.dispose()
