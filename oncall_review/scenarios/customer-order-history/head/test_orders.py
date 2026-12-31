from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from models import Base, Courier, Order, OrderItem, OrderStatus
from router import get_current_user, get_session, router
from schemas import CustomerUser


def _make_client() -> TestClient:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    t1 = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)
    t2 = datetime(2026, 5, 2, 19, 30, tzinfo=UTC)
    c_kw = dict(phone="11999990000", document_number="00011122233", internal_rating=48)
    o = dict(
        customer_id=100,
        courier_id=1,
        status=OrderStatus.DELIVERED,
        delivery_address="Rua A, 10",
    )
    with Session(engine) as s:
        s.add(Courier(id=1, first_name="Lucas", vehicle_type="moto", **c_kw))
        s.add(Order(id=10, restaurant_name="A", total_cents=4500, created_at=t1, **o))
        s.add(Order(id=11, restaurant_name="B", total_cents=6200, created_at=t2, **o))
        i = OrderItem(id=1, order_id=10, name="Boa", quantity=1, unit_price_cents=4500)
        s.add(i)
        s.commit()

    def override_session():
        with Session(engine) as s:
            yield s

    app = FastAPI()
    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: CustomerUser(id=100)
    app.include_router(router)
    return TestClient(app)


def test_list_orders_paginates_and_detail() -> None:
    client = _make_client()
    p1 = client.get("/v1/orders?limit=1").json()
    assert p1["orders"][0]["id"] == 11 and p1["has_more"] is True
    params = {
        "limit": 1,
        "before_created_at": p1["next_before_created_at"],
        "before_id": p1["next_before_id"],
    }
    p2 = client.get("/v1/orders", params=params).json()
    assert p2["orders"][0]["id"] == 10 and not p2["has_more"]
    assert p2["orders"][0]["items"][0]["name"] == "Boa"
    assert client.get("/v1/orders/10").json()["restaurant_name"] == "A"
