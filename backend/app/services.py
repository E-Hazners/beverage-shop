"""Business logic in service classes (OOP). Pure rules are kept free of the web layer so they are easy to unit-test."""
from abc import ABC, abstractmethod
from datetime import date, datetime, time
from decimal import Decimal
from sqlalchemy.orm import Session
from .models import (CartItem, DeliverySlot, Order, OrderItem, OrderStatus, Product, Role, User)


class BusinessError(Exception):
    """Raised when a business rule is violated; the API maps it to HTTP 400."""


# ---- Age verification --------------------------------------------------------
class AgeVerificationService:
    MIN_AGE = 18

    @staticmethod
    def age_on(birth_date: date, today: date) -> int:
        return today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))

    def is_adult(self, birth_date: date | None, today: date | None = None) -> bool:
        if birth_date is None:
            return False
        return self.age_on(birth_date, today or date.today()) >= self.MIN_AGE


# ---- Alcohol trade hours (Latvia) ---------------------------------------------
# Sale of alcohol is not allowed 20:00-10:00 Monday-Saturday and 18:00-10:00 on Sunday.
ALCOHOL_OPEN = time(10, 0)
ALCOHOL_CLOSE_WEEKDAY = time(20, 0)
ALCOHOL_CLOSE_SUNDAY = time(18, 0)


def alcohol_allowed_in_slot(starts_at: datetime, ends_at: datetime) -> bool:
    """True if the whole delivery slot lies inside the legal alcohol trade hours."""
    if starts_at.date() != ends_at.date():
        return False
    close = ALCOHOL_CLOSE_SUNDAY if starts_at.weekday() == 6 else ALCOHOL_CLOSE_WEEKDAY
    return starts_at.time() >= ALCOHOL_OPEN and ends_at.time() <= close


# ---- Delivery fee: Strategy pattern (GoF) ------------------------------------
class DeliveryFeeStrategy(ABC):
    @abstractmethod
    def fee(self, subtotal: Decimal) -> Decimal: ...


FREE_DELIVERY_THRESHOLD = Decimal("50")
STANDARD_DELIVERY_FEE = Decimal("3.99")


class StandardFee(DeliveryFeeStrategy):
    def fee(self, subtotal: Decimal) -> Decimal:
        return Decimal("0.00") if subtotal >= FREE_DELIVERY_THRESHOLD else STANDARD_DELIVERY_FEE


class FlatFee(DeliveryFeeStrategy):
    def __init__(self, amount: str = "2.50"):
        self.amount = Decimal(amount)

    def fee(self, subtotal: Decimal) -> Decimal:
        return self.amount


# ---- Order status transitions -----------------------------------------------
ALLOWED = {
    OrderStatus.NEW: {OrderStatus.CONFIRMED, OrderStatus.CANCELLED},
    OrderStatus.CONFIRMED: {OrderStatus.ASSIGNED, OrderStatus.CANCELLED},
    OrderStatus.ASSIGNED: {OrderStatus.OUT_FOR_DELIVERY, OrderStatus.CANCELLED},
    OrderStatus.OUT_FOR_DELIVERY: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}


def can_transition(old: OrderStatus, new: OrderStatus) -> bool:
    return new in ALLOWED[old]


# ---- Cart --------------------------------------------------------------------
class CartService:
    def __init__(self, db: Session):
        self.db = db

    def add(self, user: User, product_id: int, qty: int) -> CartItem:
        if qty < 1:
            raise BusinessError("Quantity must be at least 1")
        product = self.db.get(Product, product_id)
        if not product:
            raise BusinessError("Product not found")
        item = self.db.query(CartItem).filter_by(user_id=user.id, product_id=product_id).first()
        new_qty = (item.quantity if item else 0) + qty
        if new_qty > product.stock:
            raise BusinessError("Not enough stock")
        if item:
            item.quantity = new_qty
        else:
            item = CartItem(user_id=user.id, product_id=product_id, quantity=qty)
            self.db.add(item)
        self.db.commit()
        return item

    def remove(self, user: User, product_id: int) -> None:
        self.db.query(CartItem).filter_by(user_id=user.id, product_id=product_id).delete()
        self.db.commit()

    def items(self, user: User) -> list[CartItem]:
        return self.db.query(CartItem).filter_by(user_id=user.id).all()


# ---- Orders ------------------------------------------------------------------
class OrderService:
    def __init__(self, db: Session, fee_strategy: DeliveryFeeStrategy | None = None,
                 age_service: AgeVerificationService | None = None):
        self.db = db
        self.fee_strategy = fee_strategy or StandardFee()
        self.age = age_service or AgeVerificationService()

    def checkout(self, user: User, slot_id: int, address: str) -> Order:
        cart = self._load_cart(user)
        self._check_slot_available(slot_id)
        self._check_age_restriction(user, cart)
        self._check_trade_hours(slot_id, cart)
        order = self._build_order(user, slot_id, address, cart)
        self.db.add(order)
        for ci in cart:
            self.db.delete(ci)
        self.db.commit()
        return order

    def _load_cart(self, user: User) -> list[CartItem]:
        cart = self.db.query(CartItem).filter_by(user_id=user.id).all()
        if not cart:
            raise BusinessError("Cart is empty")
        return cart

    def _check_slot_available(self, slot_id: int) -> None:
        slot = self.db.get(DeliverySlot, slot_id)
        if not slot:
            raise BusinessError("Delivery slot not found")
        booked = self.db.query(Order).filter(Order.slot_id == slot_id, Order.status != OrderStatus.CANCELLED).count()
        if booked >= slot.capacity:
            raise BusinessError("Delivery slot is full")

    def _check_age_restriction(self, user: User, cart: list[CartItem]) -> None:
        if any(ci.product.is_alcoholic for ci in cart) and not self.age.is_adult(user.birth_date):
            raise BusinessError("Alcohol can only be sold to customers aged 18 or over")

    def _check_trade_hours(self, slot_id: int, cart: list[CartItem]) -> None:
        slot = self.db.get(DeliverySlot, slot_id)
        if any(ci.product.is_alcoholic for ci in cart) and not alcohol_allowed_in_slot(slot.starts_at, slot.ends_at):
            raise BusinessError("Alcohol cannot be delivered in this time slot (trade hours 10:00-20:00, Sunday 10:00-18:00)")

    def _build_order(self, user: User, slot_id: int, address: str, cart: list[CartItem]) -> Order:
        order = Order(customer_id=user.id, slot_id=slot_id, address=address)
        subtotal = Decimal("0")
        for ci in cart:
            if ci.quantity > ci.product.stock:
                raise BusinessError(f"Not enough stock for {ci.product.name}")
            ci.product.stock -= ci.quantity
            unit = Decimal(str(ci.product.price))
            subtotal += unit * ci.quantity
            order.items.append(OrderItem(product_id=ci.product_id, quantity=ci.quantity, unit_price=unit))
        order.delivery_fee = self.fee_strategy.fee(subtotal)
        order.total = subtotal + order.delivery_fee
        return order

    def set_status(self, order: Order, new: OrderStatus) -> Order:
        if not can_transition(order.status, new):
            raise BusinessError(f"Cannot change status from {order.status.value} to {new.value}")
        if new == OrderStatus.CANCELLED:  # return goods to stock
            for it in order.items:
                it.product.stock += it.quantity
        order.status = new
        self.db.commit()
        return order

    def assign_courier(self, order: Order, courier_id: int) -> Order:
        courier = self.db.get(User, courier_id)
        if not courier or courier.role != Role.COURIER:
            raise BusinessError("Courier not found")
        if order.status != OrderStatus.CONFIRMED:
            raise BusinessError("Only confirmed orders can be assigned")
        order.courier_id = courier_id
        return self.set_status(order, OrderStatus.ASSIGNED)
