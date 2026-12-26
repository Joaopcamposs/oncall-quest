from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from models import Base, Courier, Order, OrderItem, OrderStatus
from router import get_current_user, get_session, router
from schemas import CustomerUser


def _build_client() -> TestClient:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(Courier(id=1, first_name="Lucas", vehicle_type="moto", phone="11999990000", document_number="00011122233", internal_rating=48))
        session.add_all([
            Order(id=10, customer_id=100, restaurant_name="Cantina Boa", courier_id=1, status=OrderStatus.DELIVERED, total_cents=4500, delivery_address="Rua das Flores, 10", created_at=datetime(2026, 5, 1, 12, 0, tzinfo=UTC)),
            Order(id=11, customer_id=100, restaurant_name="Sabor Oriental", courier_id=1, status=OrderStatus.DELIVERED, total_cents=6200, delivery_address="Rua das Flores, 10", created_at=datetime(2026, 5, 2, 19, 30, tzinfo=UTC)),
        ])
        session.add_all([
            OrderItem(id=1, order_id=10, name="Lasanha", quantity=1, unit_price_cents=4500),
            OrderItem(id=2, order_id=11, name="Yakisoba", quantity=1, unit_price_cents=6200),
        ])
        session.commit()

    def override_session():
        with Session(engine) as session:
            yield session

    app = FastAPI()
    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: CustomerUser(id=100)
    app.include_router(router)
    return TestClient(app)


def test_list_orders_paginates_and_includes_items() -> None:
    client = _build_client()
    body = client.get("/v1/orders?limit=1").json()
    assert len(body["orders"]) == 1
    assert body["orders"][0]["id"] == 11
    assert body["orders"][0]["items"][0]["name"] == "Yakisoba"
    assert body["orders"][0]["courier"] == {"first_name": "Lucas", "vehicle_type": "moto"}
    assert body["has_more"] is True

    second = client.get("/v1/orders", params={"limit": 1, "before_created_at": body["next_before_created_at"], "before_id": body["next_before_id"]})
    assert second.json()["orders"][0]["id"] == 10
    assert second.json()["has_more"] is False


def test_get_order_detail_returns_order() -> None:
    resp = _build_client().get("/v1/orders/10")
    assert resp.status_code == 200
    assert resp.json()["restaurant_name"] == "Cantina Boa"
