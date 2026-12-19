"""Request and response shapes of the REST API, including input validation."""
from datetime import date, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .models import DeliveryZone, OrderStatus, PaymentMethod, PaymentStatus, Role


class _ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def _check_birth_date(value: date) -> date:
    if not date(1900, 1, 1) <= value <= date.today():
        raise ValueError("enter a real date of birth, not one in the future")
    return value


def _check_local(value: datetime) -> datetime:
    if value.tzinfo:
        raise ValueError("send local time without a time zone")
    return value


def text(min_length: int, max_length: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)]


Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=120,
                                         pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Password = Annotated[str, Field(min_length=8, max_length=128)]
BirthDate = Annotated[date, AfterValidator(_check_birth_date)]
LocalDateTime = Annotated[datetime, AfterValidator(_check_local)]


# ---- accounts ----
class RegisterIn(BaseModel):
    email: Email
    password: Password
    full_name: text(1, 120)
    birth_date: BirthDate | None = None


class StaffIn(BaseModel):
    email: Email
    password: Password
    full_name: text(1, 120)
    role: Role


class LoginIn(BaseModel):
    email: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True)]
    password: str


class TokenOut(BaseModel):
    access_token: str
    role: Role


class ProfileIn(BaseModel):
    full_name: text(1, 120)
    phone: text(0, 30) = ""
    address: text(0, 200) = ""
    birth_date: BirthDate | None = None


class PasswordIn(BaseModel):
    current_password: str
    new_password: Password


class UserOut(_ORM):
    id: int
    email: str
    full_name: str
    phone: str
    address: str
    birth_date: date | None
    role: Role


class ContactOut(_ORM):
    id: int
    full_name: str
    phone: str


# ---- catalogue ----
class CategoryIn(BaseModel):
    name: text(1, 80)


class CategoryOut(_ORM):
    id: int
    name: str


class ProductIn(BaseModel):
    name: text(1, 120)
    description: text(0, 500) = ""
    price: float = Field(gt=0, le=100_000)
    stock: int = Field(ge=0)
    volume_ml: int = Field(gt=0, default=500)
    is_alcoholic: bool = False
    abv: float = Field(ge=0, le=100, default=0)
    category_id: int

    @model_validator(mode="after")
    def _abv_matches_flag(self):
        if self.is_alcoholic and self.abv <= 0:
            raise ValueError("Enter the alcohol content (ABV) of an alcoholic product")
        if not self.is_alcoholic:
            self.abv = 0
        return self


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
    category: CategoryOut
    rating: float | None
    review_count: int


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: text(0, 500) = ""


class ReviewOut(_ORM):
    id: int
    user_id: int
    author: str
    rating: int
    comment: str
    created_at: datetime


# ---- cart ----
class CartLineIn(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=1000, default=1)


class QuantityIn(BaseModel):
    quantity: int = Field(ge=1, le=1000)


class CartItemOut(_ORM):
    product_id: int
    quantity: int
    product: ProductOut


# ---- delivery slots ----
class SlotIn(BaseModel):
    starts_at: LocalDateTime
    ends_at: LocalDateTime
    capacity: int = Field(ge=1, le=1000, default=10)

    @model_validator(mode="after")
    def _valid_period(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("The slot must end after it starts")
        if self.starts_at <= datetime.now():
            raise ValueError("The slot must start in the future")
        return self


class SlotOut(_ORM):
    id: int
    starts_at: datetime
    ends_at: datetime
    capacity: int
    free: int


class SlotPeriodOut(_ORM):
    starts_at: datetime
    ends_at: datetime


# ---- orders ----
class CheckoutIn(BaseModel):
    slot_id: int
    address: text(5, 200)
    zone: DeliveryZone = DeliveryZone.RIGA
    payment_method: PaymentMethod = PaymentMethod.CASH
    simulate_decline: bool = False  # no real payment provider: lets the demo show a declined card


class OrderItemOut(_ORM):
    product_id: int
    product_name: str
    quantity: int
    unit_price: float


class OrderOut(_ORM):
    id: int
    status: OrderStatus
    zone: DeliveryZone
    address: str
    payment_method: PaymentMethod
    payment_status: PaymentStatus
    delivery_fee: float
    total: float
    created_at: datetime
    slot: SlotPeriodOut
    customer: ContactOut
    courier: ContactOut | None
    items: list[OrderItemOut]


class StatusIn(BaseModel):
    status: OrderStatus


class AssignIn(BaseModel):
    courier_id: int


class ReorderOut(BaseModel):
    added: int
    skipped: list[str]


class DeliveryOptionsOut(BaseModel):
    fees: dict[DeliveryZone, float]
    free_from: float


# ---- dashboard ----
class DaySales(BaseModel):
    day: date
    total: float


class TopProduct(BaseModel):
    name: str
    quantity: int


class LowStock(BaseModel):
    id: int
    name: str
    stock: int


class StatsOut(BaseModel):
    revenue: float
    orders: int
    average_order: float
    open_orders: int
    sales_by_day: list[DaySales]
    top_products: list[TopProduct]
    low_stock: list[LowStock]
