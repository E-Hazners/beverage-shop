from datetime import date, datetime
from pydantic import BaseModel, EmailStr, Field, ConfigDict
from .models import OrderStatus, Role


class _ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8)
    full_name: str
    birth_date: date | None = None


class LoginIn(BaseModel):
    email: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    role: Role


class UserOut(_ORM):
    id: int
    email: str
    full_name: str
    role: Role


class CategoryIn(BaseModel):
    name: str


class CategoryOut(_ORM):
    id: int
    name: str


class ProductIn(BaseModel):
    name: str
    description: str = ""
    price: float = Field(gt=0)
    stock: int = Field(ge=0)
    volume_ml: int = Field(gt=0, default=500)
    is_alcoholic: bool = False
    abv: float = Field(ge=0, le=100, default=0)
    category_id: int


class ProductOut(_ORM):
    id: int
    name: str
    description: str
    price: float
    stock: int
    volume_ml: int
    is_alcoholic: bool
    abv: float
    category_id: int


class CartAddIn(BaseModel):
    product_id: int
    quantity: int = 1


class CartItemOut(_ORM):
    product_id: int
    quantity: int
    product: ProductOut


class SlotIn(BaseModel):
    starts_at: datetime
    ends_at: datetime
    capacity: int = 10


class SlotOut(_ORM):
    id: int
    starts_at: datetime
    ends_at: datetime
    capacity: int


class CheckoutIn(BaseModel):
    slot_id: int
    address: str = Field(min_length=5)


class OrderItemOut(_ORM):
    product_id: int
    quantity: int
    unit_price: float


class OrderOut(_ORM):
    id: int
    status: OrderStatus
    address: str
    delivery_fee: float
    total: float
    courier_id: int | None
    customer_id: int
    slot_id: int
    items: list[OrderItemOut]


class StatusIn(BaseModel):
    status: OrderStatus


class AssignIn(BaseModel):
    courier_id: int
