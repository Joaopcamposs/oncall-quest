from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CustomerUser(BaseModel):
    id: int


class CourierSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    first_name: str
    vehicle_type: str


class OrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    quantity: int
    unit_price_cents: int


class OrderSummaryResponse(BaseModel):
    id: int
    restaurant_name: str
    status: str
    total_cents: int
    created_at: datetime
    courier: CourierSummary | None
    items: list[OrderItemResponse]


class OrderDetailResponse(BaseModel):
    id: int
    restaurant_name: str
    status: str
    total_cents: int
    delivery_address: str
    created_at: datetime
    courier: CourierSummary | None
    items: list[OrderItemResponse]


class OrderListResponse(BaseModel):
    orders: list[OrderSummaryResponse]
    has_more: bool
    next_before_created_at: datetime | None
    next_before_id: int | None
