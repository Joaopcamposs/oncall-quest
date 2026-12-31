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

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select, update
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from oncall_review.backend.domain.scenario import Difficulty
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


def test_all_scenarios_respect_structure_and_context_limits():
    for scenario in ScenarioLoader(SCENARIOS_ROOT).load_all():
        changed = scenario.total_additions() + scenario.total_deletions()
        paragraphs = [p for p in scenario.context.split("\n\n") if p.strip()]
        assert len(paragraphs) <= 2, f"{scenario.id}: contexto tem {len(paragraphs)} parágrafos"
        assert len(scenario.answer_key.suspicious_correct) >= 5, scenario.id
        if scenario.difficulty == Difficulty.EASY:
            assert 120 <= changed <= 320, f"{scenario.id}: {changed} linhas"
        elif scenario.difficulty == Difficulty.MEDIUM:
            assert 200 <= changed <= 320, f"{scenario.id}: {changed} linhas"
        else:
            assert 300 <= changed <= 450, f"{scenario.id}: {changed} linhas"
        for file in scenario.files:
            if not file.path.endswith(".py"):
                continue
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
                    customer_id=200,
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

        leaked = client.get("/v1/orders/77")
        assert leaked.status_code == 200
        assert leaked.json()["delivery_address"] == "Rua Privada, 999"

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

        resp = client.get("/v1/orders?limit=20")
        assert resp.status_code == 200
        assert len([q for q in queries if "FROM order_items" in q]) == 20

        queries.clear()
        with Session(engine) as session:
            batch_items = list(
                session.scalars(
                    select(models.OrderItem).where(
                        models.OrderItem.order_id.in_(list(range(1, 21)))
                    )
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

        assert client.get("/v1/orders?limit=50000").status_code == 200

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


def _make_coupon_db(tmp_path: Path, models: ModuleType, now: datetime, max_uses: int = 1):
    db_file = tmp_path / "coupon.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    with engine.begin() as conn:
        conn.exec_driver_sql("PRAGMA journal_mode=WAL")
    models.Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as session:
        session.add(
            models.Coupon(
                code="UNICO",
                discount_percent=10,
                max_uses=max_uses,
                used_count=0,
                active=True,
                expires_at=now + timedelta(days=1),
            )
        )
        session.commit()
    return factory


def test_s2_unchecked_rowcount_grants_exhausted_coupon(tmp_path: Path):
    with _import_scenario_head("coupon-checkout") as mods:
        models = mods["models"]
        service_mod = mods["service"]
        gateway_mod = mods["gateway"]

        now = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)
        factory = _make_coupon_db(tmp_path, models, now, max_uses=1)

        class OkGateway(gateway_mod.PaymentGateway):
            def charge(self, amount_cents: int, order_ref: str) -> str:
                return f"pay_{order_ref[:6]}"

        # Simula outra réplica esgotando o cupom exatamente entre o SELECT e o UPDATE.
        orig_execute = Session.execute
        exhausted_once = False

        def interleave_execute(self, statement, *args, **kwargs):
            nonlocal exhausted_once
            text = str(statement)
            if not exhausted_once and "UPDATE coupons" in text:
                exhausted_once = True
                with factory() as other:
                    with other.begin():
                        orig_execute(
                            other,
                            update(models.Coupon)
                            .where(models.Coupon.code == "UNICO")
                            .values(used_count=1),
                        )
            return orig_execute(self, statement, *args, **kwargs)

        service = service_mod.CheckoutService(factory, OkGateway(), clock=lambda: now)
        with patch.object(Session, "execute", interleave_execute):
            res = service.checkout(
                service_mod.CheckoutRequest(customer_id=2, subtotal_cents=2000, coupon_code="UNICO")
            )
        # Bug: mesmo com rowcount == 0, o desconto de 200 centavos foi aplicado!
        assert res.discount_cents == 200
        assert res.total_cents == 1800

        # Correção: checar rowcount == 1 impede o desconto quando esgota entre leitura e UPDATE.
        with factory() as session:
            with session.begin():
                updated = session.execute(
                    update(models.Coupon)
                    .where(
                        models.Coupon.code == "UNICO",
                        models.Coupon.used_count < models.Coupon.max_uses,
                    )
                    .values(used_count=models.Coupon.used_count + 1)
                )
                assert updated.rowcount == 0


def test_s2_random_order_ref_charges_twice_on_concurrent_retry(tmp_path: Path):
    with _import_scenario_head("coupon-checkout") as mods:
        models = mods["models"]
        service_mod = mods["service"]
        gateway_mod = mods["gateway"]

        now = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)
        factory = _make_coupon_db(tmp_path, models, now, max_uses=5)

        barrier = threading.Barrier(2, timeout=5)
        seen_refs: list[str] = []
        billed_refs: set[str] = set()
        lock = threading.Lock()

        class IdempotentGateway(gateway_mod.PaymentGateway):
            def charge(self, amount_cents: int, order_ref: str) -> str:
                barrier.wait()
                with lock:
                    seen_refs.append(order_ref)
                    billed_refs.add(order_ref)
                return f"pay_{order_ref[:6]}"

        service = service_mod.CheckoutService(factory, IdempotentGateway(), clock=lambda: now)
        req = service_mod.CheckoutRequest(
            customer_id=1, subtotal_cents=2000, idempotency_key="retry-concurrent"
        )
        results: list[str] = []

        def run() -> None:
            results.append(service.checkout(req).order_id)

        t1 = threading.Thread(target=run)
        t2 = threading.Thread(target=run)
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        # Bug: UNIQUE barrou segundo pedido, mas o gateway recebeu 2 order_refs (2 cobranças).
        assert results[0] == results[1]
        assert len(seen_refs) == 2
        assert len(billed_refs) == 2

        # Correção: order_ref determinístico derivado da idempotency_key.
        import hashlib

        def derive_ref(key: str) -> str:
            return f"idem-{hashlib.sha256(key.encode('utf-8')).hexdigest()[:24]}"

        assert derive_ref("retry-concurrent") == derive_ref("retry-concurrent")


def test_s2_subtotal_validated_min_and_before_reservation(tmp_path: Path):
    with _import_scenario_head("coupon-checkout") as mods:
        models = mods["models"]
        pricing = mods["pricing"]
        service_mod = mods["service"]
        gateway_mod = mods["gateway"]

        now = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)
        factory = _make_coupon_db(tmp_path, models, now, max_uses=1)

        class NeverCalledGateway(gateway_mod.PaymentGateway):
            def charge(self, amount_cents: int, order_ref: str) -> str:
                raise AssertionError("gateway não deveria ser chamado")

        service = service_mod.CheckoutService(factory, NeverCalledGateway(), clock=lambda: now)

        # Mínimo de R$ 10,00 (1000) e máximo de R$ 500,00 (50000) validados em pricing.py.
        for bad_subtotal in (0, 999, 50001):
            try:
                pricing.validate_subtotal(bad_subtotal)
                raise AssertionError(f"esperava ValueError para {bad_subtotal}")
            except ValueError:
                pass

            try:
                service.checkout(
                    service_mod.CheckoutRequest(
                        customer_id=1, subtotal_cents=bad_subtotal, coupon_code="UNICO"
                    )
                )
                raise AssertionError(f"esperava ValueError para {bad_subtotal}")
            except ValueError:
                pass

        # Nenhuma tentativa inválida consumiu o cupom.
        with factory() as session:
            coupon = session.get(models.Coupon, "UNICO")
            assert coupon is not None and coupon.used_count == 0


def test_s2_declined_payment_leaks_coupon_reservation(tmp_path: Path):
    with _import_scenario_head("coupon-checkout") as mods:
        models = mods["models"]
        service_mod = mods["service"]
        gateway_mod = mods["gateway"]

        now = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)
        factory = _make_coupon_db(tmp_path, models, now, max_uses=1)

        class DecliningGateway(gateway_mod.PaymentGateway):
            def charge(self, amount_cents: int, order_ref: str) -> str:
                raise gateway_mod.PaymentDeclinedError("recusado")

        class OkGateway(gateway_mod.PaymentGateway):
            def charge(self, amount_cents: int, order_ref: str) -> str:
                return "pay_ok"

        declining = service_mod.CheckoutService(factory, DecliningGateway(), clock=lambda: now)
        try:
            declining.checkout(
                service_mod.CheckoutRequest(customer_id=1, subtotal_cents=2000, coupon_code="UNICO")
            )
            raise AssertionError("esperava CheckoutError")
        except service_mod.CheckoutError:
            pass

        # Bug: cupom ficou com used_count == 1 após recusa e bloqueia nova tentativa.
        with factory() as session:
            coupon = session.get(models.Coupon, "UNICO")
            assert coupon is not None and coupon.used_count == 1

        ok_service = service_mod.CheckoutService(factory, OkGateway(), clock=lambda: now)
        try:
            ok_service.checkout(
                service_mod.CheckoutRequest(customer_id=1, subtotal_cents=2000, coupon_code="UNICO")
            )
            raise AssertionError("esperava CouponUnavailableError")
        except service_mod.CouponUnavailableError:
            pass

        # Correção: compensação devolve o uso e permite a nova tentativa.
        with factory() as session:
            with session.begin():
                session.execute(
                    update(models.Coupon)
                    .where(models.Coupon.code == "UNICO", models.Coupon.used_count > 0)
                    .values(used_count=models.Coupon.used_count - 1)
                )
        retry_ok = ok_service.checkout(
            service_mod.CheckoutRequest(customer_id=1, subtotal_cents=2000, coupon_code="UNICO")
        )
        assert retry_ok.discount_cents == 200

        # Também vaza uso quando duas requisições com a mesma chave caem no IntegrityError.
        with factory() as session:
            with session.begin():
                session.execute(
                    update(models.Coupon)
                    .where(models.Coupon.code == "UNICO")
                    .values(max_uses=5, used_count=0)
                )
        barrier = threading.Barrier(2, timeout=5)

        class BarrierOkGateway(gateway_mod.PaymentGateway):
            def charge(self, amount_cents: int, order_ref: str) -> str:
                barrier.wait()
                return f"pay_{order_ref[:6]}"

        concurrent_svc = service_mod.CheckoutService(factory, BarrierOkGateway(), clock=lambda: now)
        req = service_mod.CheckoutRequest(
            customer_id=1,
            subtotal_cents=2000,
            idempotency_key="dup-with-coupon",
            coupon_code="UNICO",
        )
        t1 = threading.Thread(target=lambda: concurrent_svc.checkout(req))
        t2 = threading.Thread(target=lambda: concurrent_svc.checkout(req))
        t1.start()
        t2.start()
        t1.join()
        t2.join()
        with factory() as session:
            coupon = session.get(models.Coupon, "UNICO")
            assert coupon is not None and coupon.used_count == 2
            assert (
                session.query(models.Order).filter_by(idempotency_key="dup-with-coupon").count()
                == 1
            )


def test_s2_integer_floor_division_truncates_cents():
    with _import_scenario_head("coupon-checkout") as mods:
        pricing = mods["pricing"]

        assert pricing.calculate_totals(1999, 10).discount_cents == 199
        assert pricing.calculate_totals(1002, 25).discount_cents == 250

        def fixed_discount(subtotal_cents: int, discount_percent: int) -> int:
            raw = Decimal(subtotal_cents) * Decimal(discount_percent) / Decimal(100)
            return int(raw.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

        assert fixed_discount(1999, 10) == 200
        assert fixed_discount(1002, 25) == 251


def test_s2_analytics_fires_before_commit_rollback(tmp_path: Path):
    with _import_scenario_head("coupon-checkout") as mods:
        models = mods["models"]
        service_mod = mods["service"]
        gateway_mod = mods["gateway"]

        now = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)
        factory = _make_coupon_db(tmp_path, models, now, max_uses=5)

        sent_events: list[tuple[str, str]] = []

        class SpyAnalytics(gateway_mod.AnalyticsClient):
            def notify_coupon_redeemed(self, coupon_code: str, order_id: str) -> None:
                sent_events.append((coupon_code, order_id))

        class OkGateway(gateway_mod.PaymentGateway):
            def charge(self, amount_cents: int, order_ref: str) -> str:
                return "pay_ok"

        def fail_on_order_commit(session: Session) -> None:
            if any(isinstance(obj, models.Order) for obj in session.identity_map.values()):
                raise RuntimeError("falha simulada no commit")

        event.listen(Session, "before_commit", fail_on_order_commit)
        service = service_mod.CheckoutService(
            factory, OkGateway(), clock=lambda: now, analytics=SpyAnalytics()
        )
        try:
            service.checkout(
                service_mod.CheckoutRequest(customer_id=1, subtotal_cents=2000, coupon_code="UNICO")
            )
        except RuntimeError:
            pass
        finally:
            event.remove(Session, "before_commit", fail_on_order_commit)

        # Bug: evento enviado mesmo com rollback do pedido.
        assert len(sent_events) == 1
        with factory() as session:
            assert session.query(models.Order).count() == 0

        # Correção: notificar somente após o commit impede o evento em rollback.
        fixed_events: list[tuple[str, str]] = []
        try:
            with factory() as session:
                with session.begin():
                    session.add(
                        models.Order(
                            id="ord-fixed",
                            customer_id=1,
                            coupon_code="UNICO",
                            subtotal_cents=2000,
                            discount_cents=200,
                            total_cents=1800,
                            status=models.OrderStatus.PAID.value,
                            created_at=now,
                        )
                    )
                    raise RuntimeError("falha simulada antes do commit")
            fixed_events.append(("UNICO", "ord-fixed"))
        except RuntimeError:
            pass
        assert fixed_events == []


# ---------------------------------------------------------------------------
# Cenário 3 (Difícil): payment-webhook-balance
# ---------------------------------------------------------------------------


class _MemStore:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}
        self.ttls: dict[str, int] = {}

    def get(self, key: str) -> str | None:
        return self.data.get(key)

    def setex(self, key: str, ttl_seconds: int, value: str) -> None:
        self.data[key] = value
        self.ttls[key] = ttl_seconds

    def delete(self, key: str) -> None:
        self.data.pop(key, None)


def _make_webhook_db(tmp_path: Path, models: ModuleType, now: datetime, name: str = "wh.db"):
    db_file = tmp_path / name
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    with engine.begin() as conn:
        conn.exec_driver_sql("PRAGMA journal_mode=WAL")
    models.Base.metadata.create_all(engine)
    factory = sessionmaker(engine, expire_on_commit=False)
    with factory() as session:
        session.add(
            models.RestaurantBalance(
                restaurant_id=1, available_cents=0, pending_cents=0, updated_at=now
            )
        )
        session.commit()
    return factory


def test_s3_event_committed_before_apply_loses_event_on_retry(tmp_path: Path):
    with _import_scenario_head("payment-webhook-balance") as mods:
        models = mods["models"]
        cache_mod = mods["cache"]
        ws_mod = mods["webhook_service"]
        router_mod = mods["router"]

        now = datetime(2026, 5, 10, 15, 0, tzinfo=UTC)
        factory = _make_webhook_db(tmp_path, models, now)
        service = ws_mod.WebhookService(
            factory, cache_mod.BalanceCache(_MemStore()), clock=lambda: now
        )

        app = FastAPI()
        app.dependency_overrides[router_mod.get_webhook_service] = lambda: service
        app.include_router(router_mod.router)
        client = TestClient(app)

        payload = {
            "event_id": "evt_lost",
            "event_type": "payment.confirmed",
            "payment_id": "pay_lost",
            "restaurant_id": 1,
            "amount_cents": 6000,
            "occurred_at": now.isoformat(),
        }
        with patch.object(
            ws_mod, "apply_payment_confirmed", side_effect=RuntimeError("falha transitória")
        ):
            first = client.post("/v1/webhooks/paybr", json=payload)
        assert first.status_code == 500

        # Retry do PayBr: event_id já foi comitado antes da falha -> 200 duplicate e evento perdido!
        retry = client.post("/v1/webhooks/paybr", json=payload)
        assert retry.status_code == 200
        assert retry.json() == {"status": "duplicate"}

        with factory() as session:
            bal = session.get(models.RestaurantBalance, 1)
            assert bal is not None and bal.available_cents == 0
            assert session.get(models.OrderPayment, "pay_lost") is None


def test_s3_cumulative_refund_double_deducts_first_refund(tmp_path: Path):
    with _import_scenario_head("payment-webhook-balance") as mods:
        models = mods["models"]
        cache_mod = mods["cache"]
        ws_mod = mods["webhook_service"]

        now = datetime(2026, 5, 10, 15, 0, tzinfo=UTC)
        factory = _make_webhook_db(tmp_path, models, now)
        service = ws_mod.WebhookService(
            factory, cache_mod.BalanceCache(_MemStore()), clock=lambda: now
        )

        service.handle_event(
            ws_mod.PayBrWebhookEvent("e1", "payment.confirmed", "p1", 1, 6000, None, now)
        )
        service.handle_event(
            ws_mod.PayBrWebhookEvent("e2", "payment.refunded", "p1", 1, 6000, 1500, now)
        )
        service.handle_event(
            ws_mod.PayBrWebhookEvent("e3", "payment.refunded", "p1", 1, 6000, 3500, now)
        )

        # Bug: debitou 1500 + 3500 = 5000 (saldo 1000) em vez de 3500 acumulado (saldo 2500).
        with factory() as session:
            bal = session.get(models.RestaurantBalance, 1)
            pay = session.get(models.OrderPayment, "p1")
            assert bal is not None and pay is not None
            assert bal.available_cents == 1000
            assert pay.refunded_cents == 5000

        # Correção: delta = acumulado - ja_estornado => 1500 + (3500 - 1500) = 3500 (saldo 2500).
        refunded_so_far = 0
        available = 6000
        for cum in (1500, 3500):
            delta = cum - refunded_so_far
            refunded_so_far = cum
            available -= delta
        assert refunded_so_far == 3500 and available == 2500


def test_s3_payment_read_before_lock_fails_even_with_cumulative_fix(tmp_path: Path):
    with _import_scenario_head("payment-webhook-balance") as mods:
        models = mods["models"]
        cache_mod = mods["cache"]
        ws_mod = mods["webhook_service"]

        now = datetime(2026, 5, 10, 15, 0, tzinfo=UTC)
        factory = _make_webhook_db(tmp_path, models, now)
        service = ws_mod.WebhookService(
            factory, cache_mod.BalanceCache(_MemStore()), clock=lambda: now
        )
        service.handle_event(
            ws_mod.PayBrWebhookEvent("e1", "payment.confirmed", "p_race", 1, 6000, None, now)
        )

        # Aplica a correção do defeito 2 (delta = acumulado - payment.refunded_cents),
        # mas mantém a leitura de `payment` antes do lock do saldo.
        def fixed_cumulative_refund(
            session: Session,
            bal,
            payment,
            refunded_cents: int,
            occurred_at: datetime,
            processed_at: datetime,
        ) -> None:
            delta = refunded_cents - payment.refunded_cents
            if delta <= 0 or refunded_cents > payment.amount_cents:
                raise ValueError("estorno inválido")
            session.execute(
                update(models.OrderPayment)
                .where(models.OrderPayment.payment_id == payment.payment_id)
                .values(refunded_cents=refunded_cents)
            )
            bal.available_cents -= delta
            bal.updated_at = occurred_at

        barrier = threading.Barrier(2, timeout=5)
        original_lock = ws_mod.lock_restaurant_balance
        serialize = threading.Lock()

        def synced_lock(session: Session, restaurant_id: int):
            barrier.wait()
            serialize.acquire()
            return original_lock(session, restaurant_id)

        errors: list[Exception] = []

        def run(event_id: str, cumulative: int) -> None:
            try:
                service.handle_event(
                    ws_mod.PayBrWebhookEvent(
                        event_id, "payment.refunded", "p_race", 1, 6000, cumulative, now
                    )
                )
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)
            finally:
                if serialize.locked():
                    try:
                        serialize.release()
                    except RuntimeError:
                        pass

        with (
            patch.object(ws_mod, "apply_payment_refunded", fixed_cumulative_refund),
            patch.object(ws_mod, "lock_restaurant_balance", synced_lock),
        ):
            t1 = threading.Thread(target=run, args=("er1", 1500))
            t2 = threading.Thread(target=run, args=("er2", 3500))
            t1.start()
            t2.start()
            t1.join()
            t2.join()

        assert errors == []
        # Bug: ambos leram refunded_cents=0 antes da trava -> descontaram 1500 + 3500 = 5000!
        with factory() as session:
            bal = session.get(models.RestaurantBalance, 1)
            assert bal is not None and bal.available_cents == 1000


def test_s3_balance_caches_stale_read_replica(tmp_path: Path):
    with _import_scenario_head("payment-webhook-balance") as mods:
        models = mods["models"]
        cache_mod = mods["cache"]
        ws_mod = mods["webhook_service"]
        router_mod = mods["router"]
        db_mod = mods["db"]

        now = datetime(2026, 5, 10, 15, 0, tzinfo=UTC)
        primary_factory = _make_webhook_db(tmp_path, models, now, name="primary.db")
        replica_factory = _make_webhook_db(tmp_path, models, now, name="replica.db")

        store = _MemStore()
        cache = cache_mod.BalanceCache(store)
        service = ws_mod.WebhookService(primary_factory, cache, clock=lambda: now)

        def override_read_session():
            with replica_factory() as session:
                yield session

        app = FastAPI()
        app.dependency_overrides[db_mod.get_read_session] = override_read_session
        app.dependency_overrides[router_mod.get_cache] = lambda: cache
        app.dependency_overrides[router_mod.get_webhook_service] = lambda: service
        app.include_router(router_mod.router)
        client = TestClient(app)

        # Webhook grava 6000 no primário e invalida o cache; réplica ainda está em 0.
        service.handle_event(
            ws_mod.PayBrWebhookEvent("e1", "payment.confirmed", "p1", 1, 6000, None, now)
        )
        miss = client.get("/v1/restaurants/1/balance")
        assert miss.status_code == 200
        assert miss.json()["available_cents"] == 0
        assert store.ttls[cache_mod.BalanceCache.key(1)] == 600

        # Mesmo após a réplica alcançar o primário, o valor velho segue no cache por 10 min.
        with replica_factory() as session:
            with session.begin():
                row = session.get(models.RestaurantBalance, 1)
                assert row is not None
                row.available_cents = 6000
        still_stale = client.get("/v1/restaurants/1/balance")
        assert still_stale.json()["available_cents"] == 0


def test_s3_ledger_uses_processing_clock_instead_of_occurred_at(tmp_path: Path):
    with _import_scenario_head("payment-webhook-balance") as mods:
        models = mods["models"]
        cache_mod = mods["cache"]
        ws_mod = mods["webhook_service"]

        # Evento ocorreu às 22:50 BRT do dia 10/05; retry chegou às 00:10 BRT do dia 11/05.
        occurred = datetime(2026, 5, 11, 1, 50, tzinfo=UTC)
        processed = datetime(2026, 5, 11, 3, 10, tzinfo=UTC)
        factory = _make_webhook_db(tmp_path, models, occurred)
        service = ws_mod.WebhookService(
            factory, cache_mod.BalanceCache(_MemStore()), clock=lambda: processed
        )
        service.handle_event(
            ws_mod.PayBrWebhookEvent("e1", "payment.confirmed", "p1", 1, 6000, None, occurred)
        )

        with factory() as session:
            entry = session.query(models.DailyLedger).filter_by(restaurant_id=1).one()
            # Bug: caiu em 2026-05-11 (relógio) em vez de 2026-05-10 (ocorrência em BRT).
            assert entry.settlement_date == date(2026, 5, 11)
        assert mods["ledger"].settlement_date_for(occurred) == date(2026, 5, 10)


def test_s3_payout_scheduled_without_payment_fields_returns_422(tmp_path: Path):
    with _import_scenario_head("payment-webhook-balance") as mods:
        models = mods["models"]
        cache_mod = mods["cache"]
        ws_mod = mods["webhook_service"]
        router_mod = mods["router"]

        now = datetime(2026, 5, 10, 15, 0, tzinfo=UTC)
        factory = _make_webhook_db(tmp_path, models, now)
        service = ws_mod.WebhookService(
            factory, cache_mod.BalanceCache(_MemStore()), clock=lambda: now
        )
        app = FastAPI()
        app.dependency_overrides[router_mod.get_webhook_service] = lambda: service
        app.include_router(router_mod.router)
        client = TestClient(app)

        resp = client.post(
            "/v1/webhooks/paybr",
            json={
                "event_id": "evt_payout_real",
                "event_type": "payout.scheduled",
                "restaurant_id": 1,
                "payout_id": "po_99",
                "scheduled_for": "2026-05-13",
                "occurred_at": now.isoformat(),
            },
        )
        assert resp.status_code == 422

        # Correção: campos opcionais permitem confirmar payout.scheduled com 200 ignored.
        from pydantic import BaseModel

        class FixedPayload(BaseModel):
            event_id: str
            event_type: str
            restaurant_id: int
            occurred_at: datetime
            payment_id: str | None = None
            amount_cents: int | None = None
            refunded_cents: int | None = None

        fixed_app = FastAPI()

        @fixed_app.post("/v1/webhooks/paybr")
        def fixed_receive(body: FixedPayload) -> dict[str, str]:
            if body.event_type not in ws_mod.HANDLED_EVENTS:
                return {"status": "ignored"}
            return {"status": "processed"}

        fixed_resp = TestClient(fixed_app).post(
            "/v1/webhooks/paybr",
            json={
                "event_id": "evt_payout_real",
                "event_type": "payout.scheduled",
                "restaurant_id": 1,
                "payout_id": "po_99",
                "scheduled_for": "2026-05-13",
                "occurred_at": now.isoformat(),
            },
        )
        assert fixed_resp.status_code == 200
        assert fixed_resp.json() == {"status": "ignored"}
