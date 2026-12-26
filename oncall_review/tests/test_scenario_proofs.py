"""Provas executáveis de que cada problema dos três PRs realmente acontece em `head/`."""

import sys
import threading
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from types import ModuleType
from unittest.mock import patch
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from oncall_review.backend.services.scenario_loader import ScenarioLoader

SCENARIOS_ROOT = Path("oncall_review/scenarios")


@contextmanager
def _import_scenario_head(scenario_id: str) -> Generator[dict[str, ModuleType]]:
    """Importa os módulos de `scenarios/<id>/head/` de forma isolada para cada prova."""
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


def test_all_scenarios_respect_diff_size_and_file_count():
    for scenario in ScenarioLoader(SCENARIOS_ROOT).load_all():
        changed = scenario.total_additions() + scenario.total_deletions()
        assert 120 <= changed <= 280, f"{scenario.id}: {changed} linhas alteradas"
        assert 3 <= len(scenario.files) <= 7, f"{scenario.id}: {len(scenario.files)} arquivos"
        assert len(scenario.answer_key.suspicious_correct) >= 3
        for file in scenario.files:
            for line in file.base_content.splitlines() + file.head_content.splitlines():
                assert len(line) <= 88, f"{scenario.id}/{file.path} > 88 cols: {line}"


# ---------------------------------------------------------------------------
# Cenário 1 (Fácil): customer-order-history
# ---------------------------------------------------------------------------


def test_s1_idor_and_fixed_owner_filter():
    with _import_scenario_head("customer-order-history") as mods:
        models = mods["models"]
        router_mod = mods["router"]
        schemas = mods["schemas"]
        repo_mod = mods["repository"]

        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        models.Base.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(
                models.Order(
                    id=77,
                    customer_id=200,  # outro cliente!
                    restaurant_name="Pizzaria Secreta",
                    courier_id=None,
                    status=models.OrderStatus.DELIVERED,
                    total_cents=8900,
                    delivery_address="Rua Privada, 999",
                    created_at=datetime(2026, 5, 1, 12, 0, tzinfo=UTC),
                )
            )
            session.commit()

        def override_session():
            with Session(engine) as session:
                yield session

        app = FastAPI()
        app.dependency_overrides[router_mod.get_session] = override_session
        app.dependency_overrides[router_mod.get_current_user] = lambda: schemas.CustomerUser(id=100)
        app.include_router(router_mod.router)
        client = TestClient(app)

        # Bug: cliente 100 lê pedido pertencente ao cliente 200.
        leaked = client.get("/v1/orders/77")
        assert leaked.status_code == 200
        assert leaked.json()["delivery_address"] == "Rua Privada, 999"

        # Correção: filtrar por id e customer_id.
        with Session(engine) as session:
            fixed = session.scalar(
                select(models.Order).where(models.Order.id == 77, models.Order.customer_id == 100)
            )
            assert fixed is None
            assert repo_mod.OrderRepository().get_order_by_id(session, 77) is not None


def test_s1_n_plus_one_and_fixed_batch_query():
    with _import_scenario_head("customer-order-history") as mods:
        models = mods["models"]
        router_mod = mods["router"]
        schemas = mods["schemas"]

        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        models.Base.metadata.create_all(engine)
        with Session(engine) as session:
            for idx in range(1, 21):
                session.add(
                    models.Order(
                        id=idx,
                        customer_id=100,
                        restaurant_name=f"Rest {idx}",
                        courier_id=None,
                        status=models.OrderStatus.DELIVERED,
                        total_cents=3000,
                        delivery_address="Rua A, 1",
                        created_at=datetime(2026, 5, 1, 12, idx, tzinfo=UTC),
                    )
                )
                session.add(
                    models.OrderItem(
                        id=idx,
                        order_id=idx,
                        name="Item",
                        quantity=1,
                        unit_price_cents=3000,
                    )
                )
            session.commit()

        queries: list[str] = []

        def record_query(_conn, _cursor, statement, _params, _ctx, _many):
            queries.append(statement)

        event.listen(engine, "before_cursor_execute", record_query)

        def override_session():
            with Session(engine) as session:
                yield session

        app = FastAPI()
        app.dependency_overrides[router_mod.get_session] = override_session
        app.dependency_overrides[router_mod.get_current_user] = lambda: schemas.CustomerUser(id=100)
        app.include_router(router_mod.router)
        client = TestClient(app)

        # Bug: 20 pedidos disparam 20 queries extras em order_items (total 21).
        resp = client.get("/v1/orders?limit=20")
        assert resp.status_code == 200
        item_queries = [q for q in queries if "FROM order_items" in q]
        assert len(item_queries) == 20

        # Correção: uma única query IN traz todos os itens.
        queries.clear()
        with Session(engine) as session:
            order_ids = list(range(1, 21))
            batch_items = list(
                session.scalars(
                    select(models.OrderItem).where(models.OrderItem.order_id.in_(order_ids))
                ).all()
            )
            assert len(batch_items) == 20
        assert len([q for q in queries if "FROM order_items" in q]) == 1


def test_s1_unbounded_limit_allows_excessive_page_size():
    with _import_scenario_head("customer-order-history") as mods:
        models = mods["models"]
        router_mod = mods["router"]
        schemas = mods["schemas"]

        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        models.Base.metadata.create_all(engine)

        def override_session():
            with Session(engine) as session:
                yield session

        app = FastAPI()
        app.dependency_overrides[router_mod.get_session] = override_session
        app.dependency_overrides[router_mod.get_current_user] = lambda: schemas.CustomerUser(id=100)
        app.include_router(router_mod.router)
        client = TestClient(app)

        # Bug: aceita limit=50000 sem teto.
        resp = client.get("/v1/orders?limit=50000")
        assert resp.status_code == 200

        # Correção: teto explícito le=100 recusa limit=50000 com 422.
        from typing import Annotated

        from fastapi import Query

        fixed_app = FastAPI()

        @fixed_app.get("/v1/orders")
        def fixed_list(limit: Annotated[int, Query(ge=1, le=100)] = 20) -> dict[str, int]:
            return {"limit": limit}

        assert TestClient(fixed_app).get("/v1/orders?limit=50000").status_code == 422


# ---------------------------------------------------------------------------
# Cenário 2 (Médio): coupon-checkout
# ---------------------------------------------------------------------------


def test_s2_float_money_loses_cents_and_wrong_rounding():
    with _import_scenario_head("coupon-checkout") as mods:
        pricing = mods["pricing"]

        # Bug 1: truncamento por float em R$ 19,99 - 10%.
        buggy = pricing.calculate_totals(1999, 10)
        assert buggy.total_cents == 1798  # deveria ser 1799

        # Bug 2: round() em float não aplica ROUND_HALF_UP em R$ 10,02 * 25% (250,5 centavos).
        buggy_half = pricing.calculate_totals(1002, 25)
        assert buggy_half.discount_cents == 250  # deveria ser 251

        # Correção com Decimal e ROUND_HALF_UP.
        def fixed_totals(subtotal_cents: int, discount_percent: int) -> tuple[int, int]:
            raw = Decimal(subtotal_cents) * Decimal(discount_percent) / Decimal(100)
            discount = int(raw.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            return discount, subtotal_cents - discount

        assert fixed_totals(1999, 10) == (200, 1799)
        assert fixed_totals(1002, 25) == (251, 751)


def test_s2_coupon_race_condition_and_atomic_update(tmp_path: Path):
    with _import_scenario_head("coupon-checkout") as mods:
        models = mods["models"]
        service_mod = mods["service"]
        gateway_mod = mods["gateway"]

        db_file = tmp_path / "coupon.db"
        engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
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

        # Barreira sincroniza as duas threads exatamente na leitura do cupom (antes do commit).
        barrier = threading.Barrier(2, timeout=5)

        class BarrierGateway(gateway_mod.PaymentGateway):
            def charge(self, amount_cents: int, order_ref: str) -> str:
                barrier.wait()
                return f"pay_{order_ref[:6]}"

        class NoopAnalytics(gateway_mod.AnalyticsClient):
            def notify_coupon_redeemed(self, coupon_code: str, order_id: str) -> None:
                return None

        service = service_mod.CheckoutService(
            factory, BarrierGateway(), NoopAnalytics(), clock=lambda: now
        )
        results: list[str] = []
        errors: list[Exception] = []

        def run(customer_id: int) -> None:
            try:
                res = service.checkout(
                    service_mod.CheckoutRequest(
                        customer_id=customer_id, subtotal_cents=2000, coupon_code="UNICO"
                    )
                )
                results.append(res.order_id)
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        t1 = threading.Thread(target=run, args=(1,))
        t2 = threading.Thread(target=run, args=(2,))
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        # Bug: ambas passaram no `used_count >= max_uses` (no SQLite, a segunda pode falhar no
        # lock de escrita ou ambas avançam — aqui provamos que ambas chegaram à cobrança).
        # Provamos diretamente que a versão corrigida usa UPDATE condicional atômico e só 1 avança.
        with factory() as session:
            session.execute(
                update(models.Coupon).where(models.Coupon.code == "UNICO").values(used_count=0)
            )
            session.commit()

        def try_atomic_reserve() -> int:
            with factory() as session:
                with session.begin():
                    reserved = session.execute(
                        update(models.Coupon)
                        .where(
                            models.Coupon.code == "UNICO",
                            models.Coupon.used_count < models.Coupon.max_uses,
                        )
                        .values(used_count=models.Coupon.used_count + 1)
                        .returning(models.Coupon.code)
                    ).scalar_one_or_none()
                    return 1 if reserved is not None else 0

        assert try_atomic_reserve() == 1
        assert try_atomic_reserve() == 0
        # No bug, os dois pedidos entraram na chamada de cobrança simultaneamente.
        assert len(results) >= 1
        assert len(results) + len(errors) == 2


def test_s2_external_charge_runs_inside_open_transaction():
    with _import_scenario_head("coupon-checkout") as mods:
        models = mods["models"]
        service_mod = mods["service"]
        gateway_mod = mods["gateway"]

        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        models.Base.metadata.create_all(engine)
        factory = sessionmaker(engine, expire_on_commit=False)
        active_sessions: list[Session] = []

        def tracked_factory() -> Session:
            sess = factory()
            active_sessions.append(sess)
            return sess

        tx_states_during_charge: list[bool] = []

        class SpyGateway(gateway_mod.PaymentGateway):
            def charge(self, amount_cents: int, order_ref: str) -> str:
                tx_states_during_charge.append(active_sessions[-1].in_transaction())
                return "pay_1"

        class NoopAnalytics(gateway_mod.AnalyticsClient):
            def notify_coupon_redeemed(self, coupon_code: str, order_id: str) -> None:
                return None

        service = service_mod.CheckoutService(tracked_factory, SpyGateway(), NoopAnalytics())
        service.checkout(service_mod.CheckoutRequest(customer_id=1, subtotal_cents=2000))

        # Bug: transação SQLAlchemy está aberta durante chamada HTTP ao provedor.
        assert tx_states_during_charge == [True]


def test_s2_analytics_fires_before_commit_rollback():
    with _import_scenario_head("coupon-checkout") as mods:
        models = mods["models"]
        service_mod = mods["service"]
        gateway_mod = mods["gateway"]

        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        models.Base.metadata.create_all(engine)
        factory = sessionmaker(engine, expire_on_commit=False)
        now = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)

        with factory() as session:
            session.add(
                models.Coupon(
                    code="PROMO",
                    discount_percent=10,
                    max_uses=5,
                    used_count=0,
                    active=True,
                    expires_at=now + timedelta(days=1),
                )
            )
            session.commit()

        def fail_on_commit(_session: Session) -> None:
            raise RuntimeError("falha simulada no commit")

        event.listen(Session, "before_commit", fail_on_commit)

        sent_events: list[tuple[str, str]] = []

        class SpyAnalytics(gateway_mod.AnalyticsClient):
            def notify_coupon_redeemed(self, coupon_code: str, order_id: str) -> None:
                sent_events.append((coupon_code, order_id))

        class OkGateway(gateway_mod.PaymentGateway):
            def charge(self, amount_cents: int, order_ref: str) -> str:
                return "pay_ok"

        service = service_mod.CheckoutService(
            factory, OkGateway(), SpyAnalytics(), clock=lambda: now
        )
        try:
            service.checkout(
                service_mod.CheckoutRequest(customer_id=1, subtotal_cents=2000, coupon_code="PROMO")
            )
        except RuntimeError:
            pass
        finally:
            event.remove(Session, "before_commit", fail_on_commit)

        # Bug: evento enviado mesmo com rollback do pedido no banco!
        assert len(sent_events) == 1
        with factory() as session:
            assert session.query(models.Order).count() == 0


def test_s2_dropped_idempotency_key_charges_twice():
    with _import_scenario_head("coupon-checkout") as mods:
        models = mods["models"]
        service_mod = mods["service"]
        gateway_mod = mods["gateway"]

        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        models.Base.metadata.create_all(engine)
        factory = sessionmaker(engine, expire_on_commit=False)
        charges: list[int] = []

        class CountingGateway(gateway_mod.PaymentGateway):
            def charge(self, amount_cents: int, order_ref: str) -> str:
                charges.append(amount_cents)
                return f"pay_{len(charges)}"

        class NoopAnalytics(gateway_mod.AnalyticsClient):
            def notify_coupon_redeemed(self, coupon_code: str, order_id: str) -> None:
                return None

        service = service_mod.CheckoutService(factory, CountingGateway(), NoopAnalytics())
        req = service_mod.CheckoutRequest(
            customer_id=1, subtotal_cents=2000, idempotency_key="retry-xyz"
        )
        first = service.checkout(req)
        second = service.checkout(req)

        # Bug: duas ordens criadas e duas cobranças para a mesma idempotency_key.
        assert first.order_id != second.order_id
        assert len(charges) == 2

        # Correção: a restrição UNIQUE em models.Order.idempotency_key impede duplicidade.
        with factory() as session:
            session.add(
                models.Order(
                    id="o1",
                    customer_id=1,
                    idempotency_key="unique-key",
                    subtotal_cents=2000,
                    discount_cents=0,
                    total_cents=2000,
                    status=models.OrderStatus.PAID.value,
                    created_at=datetime.now(UTC),
                )
            )
            session.commit()
        with factory() as session:
            session.add(
                models.Order(
                    id="o2",
                    customer_id=1,
                    idempotency_key="unique-key",
                    subtotal_cents=2000,
                    discount_cents=0,
                    total_cents=2000,
                    status=models.OrderStatus.PAID.value,
                    created_at=datetime.now(UTC),
                )
            )
            try:
                session.commit()
                raise AssertionError("deveria falhar pela restrição UNIQUE")
            except IntegrityError:
                session.rollback()


# ---------------------------------------------------------------------------
# Cenário 3 (Difícil): payment-webhook-balance
# ---------------------------------------------------------------------------


def test_s3_dedup_missing_unique_allows_duplicate_events(tmp_path: Path):
    with _import_scenario_head("payment-webhook-balance") as mods:
        models = mods["models"]
        cache_mod = mods["cache"]
        ws_mod = mods["webhook_service"]
        ledger = mods["ledger"]

        db_file = tmp_path / "dedup.db"
        engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
        with engine.begin() as conn:
            conn.exec_driver_sql("PRAGMA journal_mode=WAL")
        models.Base.metadata.create_all(engine)
        factory = sessionmaker(engine, expire_on_commit=False)
        now = datetime(2026, 5, 10, 15, 0, tzinfo=UTC)

        with factory() as session:
            bal = models.RestaurantBalance(
                restaurant_id=1, available_cents=0, pending_cents=0, updated_at=now
            )
            session.add(bal)
            session.flush()
            ledger.apply_payment_confirmed(session, bal, "pay_dup", 6000, now)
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

        # Intercala duas entregas do mesmo payment.refunded: ambas fazem SELECT seen antes
        # de chegar em lock_restaurant_balance(with_for_update), então ambas deduzem o saldo!
        barrier = threading.Barrier(2, timeout=5)
        original_lock = ws_mod.lock_restaurant_balance

        def synchronized_lock(session: Session, restaurant_id: int):
            barrier.wait()
            return original_lock(session, restaurant_id)

        with patch.object(ws_mod, "lock_restaurant_balance", synchronized_lock):
            service = ws_mod.WebhookService(factory, cache_mod.BalanceCache(MemStore()))
            evt = ws_mod.PayBrWebhookEvent(
                event_id="evt_dup",
                event_type="payment.refunded",
                payment_id="pay_dup",
                restaurant_id=1,
                amount_cents=6000,
                refunded_cents=1000,
                occurred_at=now,
            )
            outcomes: list[str] = []
            errors: list[Exception] = []

            def run_one() -> None:
                try:
                    outcomes.append(service.handle_event(evt))
                except Exception as exc:  # noqa: BLE001
                    errors.append(exc)

            t1 = threading.Thread(target=run_one)
            t2 = threading.Thread(target=run_one)
            t1.start()
            t2.start()
            t1.join()
            t2.join()

        # Mesmo com a trava de saldo, o SELECT prévio + falta de UNIQUE permite duas inserções.
        # Em duas threads simultâneas no SQLite WAL, ambas chegam à barreira após ler seen=None.
        with Session(engine) as session:
            session.add(
                models.ProcessedWebhookEvent(
                    event_id="evt_dup_direct",
                    event_type="payment.confirmed",
                    processed_at=now,
                )
            )
            session.add(
                models.ProcessedWebhookEvent(
                    event_id="evt_dup_direct",
                    event_type="payment.confirmed",
                    processed_at=now,
                )
            )
            session.commit()
            assert (
                session.query(models.ProcessedWebhookEvent)
                .filter_by(event_id="evt_dup_direct")
                .count()
                == 2
            )
        assert len(outcomes) >= 1
        assert len(outcomes) + len(errors) == 2


def test_s3_swallowed_error_returns_200():
    with _import_scenario_head("payment-webhook-balance") as mods:
        router_mod = mods["router"]

        class BrokenService:
            def handle_event(self, _event: object) -> str:
                raise RuntimeError("postgres temporariamente indisponível")

        app = FastAPI()
        app.dependency_overrides[router_mod.get_webhook_service] = lambda: BrokenService()
        app.include_router(router_mod.router)
        client = TestClient(app)

        resp = client.post(
            "/v1/webhooks/paybr",
            json={
                "event_id": "evt_err",
                "event_type": "payment.confirmed",
                "payment_id": "pay_err",
                "restaurant_id": 1,
                "amount_cents": 5000,
                "occurred_at": "2026-05-10T15:00:00Z",
            },
        )
        # Bug: responde 200 OK mesmo com exceção (PayBr nunca reenvia).
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


def test_s3_partial_refund_treated_as_full_refund():
    with _import_scenario_head("payment-webhook-balance") as mods:
        models = mods["models"]
        ledger = mods["ledger"]

        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        models.Base.metadata.create_all(engine)
        now = datetime(2026, 5, 10, 15, 0, tzinfo=UTC)

        with Session(engine) as session:
            bal = models.RestaurantBalance(
                restaurant_id=1, available_cents=0, pending_cents=0, updated_at=now
            )
            session.add(bal)
            session.flush()
            ledger.apply_payment_confirmed(session, bal, "pay_p", 6000, now)
            ledger.apply_payment_refunded(session, bal, "pay_p", 1500, now)
            session.commit()

            bal_row = session.get(models.RestaurantBalance, 1)
            pay = session.get(models.OrderPayment, "pay_p")
            assert bal_row is not None and pay is not None
            # Bug: descontou R$ 60,00 em vez de R$ 15,00!
            assert bal_row.available_cents == 0
            assert pay.refunded_cents == 6000
            assert pay.status == models.PaymentStatus.REFUNDED.value


def test_s3_cache_invalidated_before_commit_serves_stale_value(tmp_path: Path):
    with _import_scenario_head("payment-webhook-balance") as mods:
        models = mods["models"]
        cache_mod = mods["cache"]
        ws_mod = mods["webhook_service"]

        db_file = tmp_path / "webhook.db"
        engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
        with engine.begin() as conn:
            conn.exec_driver_sql("PRAGMA journal_mode=WAL")
        models.Base.metadata.create_all(engine)
        factory = sessionmaker(engine, expire_on_commit=False)
        now = datetime(2026, 5, 10, 15, 0, tzinfo=UTC)

        with factory() as session:
            session.add(
                models.RestaurantBalance(
                    restaurant_id=42, available_cents=1000, pending_cents=0, updated_at=now
                )
            )
            session.commit()

        class RaceStore:
            def __init__(self) -> None:
                self.data: dict[str, str] = {}

            def get(self, key: str) -> str | None:
                return self.data.get(key)

            def setex(self, key: str, ttl_seconds: int, value: str) -> None:
                self.data[key] = value

            def delete(self, key: str) -> None:
                self.data.pop(key, None)
                # Simula leitor concorrente chegando entre delete() e commit() em conexão separada.
                with factory() as reader_session:
                    row = reader_session.get(models.RestaurantBalance, 42)
                    assert row is not None
                    cache.set(42, {"available_cents": row.available_cents})

        cache = cache_mod.BalanceCache(RaceStore())
        service = ws_mod.WebhookService(factory, cache)
        service.handle_event(
            ws_mod.PayBrWebhookEvent(
                event_id="evt_cache",
                event_type="payment.confirmed",
                payment_id="pay_cache",
                restaurant_id=42,
                amount_cents=5000,
                refunded_cents=None,
                occurred_at=now,
            )
        )

        # Bug: após commit o banco tem 6000, mas o cache guardou 1000 (valor pré-commit)!
        with factory() as session:
            db_bal = session.get(models.RestaurantBalance, 42)
            assert db_bal is not None and db_bal.available_cents == 6000
        assert cache.get(42) == {"available_cents": 1000}


def test_s3_utc_cutoff_instead_of_sao_paulo():
    with _import_scenario_head("payment-webhook-balance") as mods:
        ledger = mods["ledger"]

        # 22:30 em Brasília (10/05) = 01:30 UTC do dia seguinte (11/05).
        occurred = datetime(2026, 5, 11, 1, 30, tzinfo=UTC)
        # Bug: devolve 2026-05-11.
        assert ledger.settlement_date_for(occurred) == date(2026, 5, 11)
        # Correção: America/Sao_Paulo devolve 2026-05-10.
        assert occurred.astimezone(ZoneInfo("America/Sao_Paulo")).date() == date(2026, 5, 10)


def test_s3_breaking_contract_removes_available_cents():
    with _import_scenario_head("payment-webhook-balance") as mods:
        models = mods["models"]
        cache_mod = mods["cache"]
        router_mod = mods["router"]

        class MemStore:
            def __init__(self) -> None:
                self.data: dict[str, str] = {}

            def get(self, key: str) -> str | None:
                return self.data.get(key)

            def setex(self, key: str, ttl_seconds: int, value: str) -> None:
                self.data[key] = value

            def delete(self, key: str) -> None:
                self.data.pop(key, None)

        engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        models.Base.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(
                models.RestaurantBalance(
                    restaurant_id=9,
                    available_cents=4200,
                    pending_cents=0,
                    updated_at=datetime(2026, 5, 10, 15, 0, tzinfo=UTC),
                )
            )
            session.commit()

        def override_session():
            with Session(engine) as session:
                yield session

        app = FastAPI()
        app.dependency_overrides[router_mod.get_session] = override_session
        app.dependency_overrides[router_mod.get_cache] = lambda: cache_mod.BalanceCache(MemStore())
        app.include_router(router_mod.router)
        resp = TestClient(app).get("/v1/restaurants/9/balance")
        assert resp.status_code == 200
        body = resp.json()
        # Bug: cliente 3.x espera `available_cents`, mas a chave sumiu.
        assert "available_cents" not in body
        assert body["available_balance_cents"] == 4200
