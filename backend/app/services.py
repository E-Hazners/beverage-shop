"""Business logic in service classes (OOP). Rules are kept free of the web layer so they are easy to unit-test."""
from abc import ABC, abstractmethod
from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import (CartItem, DeliverySlot, DeliveryZone, Order, OrderItem, OrderStatus, PaymentMethod, PaymentStatus,
                     Product, Review, Role, User)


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
# Law on the Circulation of Alcoholic Beverages (likumi.lv/ta/id/88009): no delivery 20:00-10:00 Monday-Saturday and
# 18:00-10:00 on Sunday, and alcohol bought online is delivered no earlier than six hours after the order.
ALCOHOL_OPEN = time(10, 0)
ALCOHOL_CLOSE_WEEKDAY = time(20, 0)
ALCOHOL_CLOSE_SUNDAY = time(18, 0)
ALCOHOL_LEAD_TIME = timedelta(hours=6)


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
ZONE_FEES = {
    DeliveryZone.CENTRE: Decimal("2.99"),
    DeliveryZone.RIGA: Decimal("3.99"),
    DeliveryZone.OUTSIDE: Decimal("6.99"),
}


class ZoneFee(DeliveryFeeStrategy):
    """Fee of the delivery zone; free from FREE_DELIVERY_THRESHOLD."""

    def __init__(self, zone: DeliveryZone):
        self.zone = zone

    def fee(self, subtotal: Decimal) -> Decimal:
        return Decimal("0.00") if subtotal >= FREE_DELIVERY_THRESHOLD else ZONE_FEES[self.zone]


class FlatFee(DeliveryFeeStrategy):
    def __init__(self, amount: str = "2.50"):
        self.amount = Decimal(amount)

    def fee(self, subtotal: Decimal) -> Decimal:
        return self.amount


# ---- Payment (simulated) ------------------------------------------------------
class PaymentService:
    """Stands in for a payment provider. No card data is ever asked for or stored."""

    def charge(self, method: PaymentMethod, simulate_decline: bool = False) -> PaymentStatus:
        if method == PaymentMethod.CASH:
            return PaymentStatus.PENDING  # paid to the courier on delivery
        if simulate_decline:
            raise BusinessError("The card payment was declined. Your order was not placed")
        return PaymentStatus.PAID

    def cancel(self, status: PaymentStatus) -> PaymentStatus:
        return PaymentStatus.REFUNDED if status == PaymentStatus.PAID else PaymentStatus.VOID


# ---- Order status transitions -----------------------------------------------
ALLOWED = {
    OrderStatus.NEW: {OrderStatus.CONFIRMED, OrderStatus.CANCELLED},
    OrderStatus.CONFIRMED: {OrderStatus.ASSIGNED, OrderStatus.CANCELLED},
    OrderStatus.ASSIGNED: {OrderStatus.OUT_FOR_DELIVERY, OrderStatus.CANCELLED},
    OrderStatus.OUT_FOR_DELIVERY: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}
CUSTOMER_CAN_CANCEL = {OrderStatus.NEW, OrderStatus.CONFIRMED}


def can_transition(old: OrderStatus, new: OrderStatus) -> bool:
    return new in ALLOWED[old]


# ---- Delivery slots ------------------------------------------------------------
class SlotService:
    DAYS_AHEAD = 7
    START_HOURS = (10, 12, 14, 16, 18, 20)
    LENGTH = timedelta(hours=2)

    def __init__(self, db: Session):
        self.db = db

    def ensure_upcoming(self, today: date | None = None) -> None:
        """Create the standard slots for each of the next seven days that has no slots yet."""
        first = (today or date.today()) + timedelta(days=1)
        existing = {starts_at.date() for (starts_at,) in self.db.query(DeliverySlot.starts_at)}
        for day in (first + timedelta(days=n) for n in range(self.DAYS_AHEAD)):
            if day not in existing:
                for hour in self.START_HOURS:
                    start = datetime.combine(day, time(hour))
                    self.db.add(DeliverySlot(starts_at=start, ends_at=start + self.LENGTH))
        try:
            self.db.commit()
        except IntegrityError:  # another request created the same slots at the same moment
            self.db.rollback()

    def upcoming(self) -> list[DeliverySlot]:
        return (self.db.query(DeliverySlot).filter(DeliverySlot.starts_at > datetime.now())
                .order_by(DeliverySlot.starts_at).all())


# ---- Cart --------------------------------------------------------------------
class CartService:
    def __init__(self, db: Session):
        self.db = db

    def items(self, user: User) -> list[CartItem]:
        return self.db.query(CartItem).filter_by(user_id=user.id).order_by(CartItem.id).all()

    def add(self, user: User, product_id: int, qty: int) -> CartItem:
        item = self._find(user, product_id)
        return self.set_quantity(user, product_id, (item.quantity if item else 0) + qty)

    def set_quantity(self, user: User, product_id: int, qty: int) -> CartItem:
        if qty < 1:
            raise BusinessError("Quantity must be at least 1")
        product = self.db.get(Product, product_id)
        if not product or not product.is_active:
            raise BusinessError("Product not found")
        if qty > product.stock:
            raise BusinessError(f"Not enough stock: only {product.stock} of {product.name} left")
        item = self._find(user, product_id)
        if not item:
            item = CartItem(user_id=user.id, product_id=product_id)
            self.db.add(item)
        item.quantity = qty
        self.db.commit()
        return item

    def add_available(self, user: User, lines: list[tuple[Product | None, int]]) -> tuple[int, list[str]]:
        """Add as much of every line as the stock allows (guest cart, reorder). Returns (added lines, skipped names)."""
        added, skipped = 0, []
        for product, qty in lines:
            if not product:
                continue
            item = self._find(user, product.id)
            possible = min(qty, product.stock - (item.quantity if item else 0)) if product.is_active else 0
            if possible > 0:
                self.add(user, product.id, possible)
                added += 1
            if possible < qty:
                skipped.append(product.name)
        return added, skipped

    def remove(self, user: User, product_id: int) -> None:
        self.db.query(CartItem).filter_by(user_id=user.id, product_id=product_id).delete()
        self.db.commit()

    def _find(self, user: User, product_id: int) -> CartItem | None:
        return self.db.query(CartItem).filter_by(user_id=user.id, product_id=product_id).first()


# ---- Orders ------------------------------------------------------------------
class OrderService:
    def __init__(self, db: Session, fee_strategy: DeliveryFeeStrategy | None = None,
                 age_service: AgeVerificationService | None = None, payments: PaymentService | None = None):
        self.db = db
        self.fee_strategy = fee_strategy or ZoneFee(DeliveryZone.RIGA)
        self.age = age_service or AgeVerificationService()
        self.payments = payments or PaymentService()

    def checkout(self, user: User, slot_id: int, address: str, zone: DeliveryZone = DeliveryZone.RIGA,
                 payment_method: PaymentMethod = PaymentMethod.CASH, simulate_decline: bool = False) -> Order:
        try:
            cart = self._load_cart(user)
            slot = self._load_available_slot(slot_id)
            self._check_age_restriction(user, cart)
            self._check_trade_hours(slot, cart)
            order = self._build_order(user, slot, address, cart)
            order.zone = zone
            order.payment_method = payment_method
            order.payment_status = self.payments.charge(payment_method, simulate_decline)
        except BusinessError:
            self.db.rollback()
            raise
        self.db.add(order)
        for ci in cart:
            self.db.delete(ci)
        self.db.commit()
        return order

    def _load_cart(self, user: User) -> list[CartItem]:
        cart = CartService(self.db).items(user)
        if not cart:
            raise BusinessError("Cart is empty")
        return cart

    def _load_available_slot(self, slot_id: int) -> DeliverySlot:
        slot = self.db.get(DeliverySlot, slot_id)
        if not slot:
            raise BusinessError("Delivery slot not found")
        if slot.starts_at <= datetime.now():
            raise BusinessError("This delivery slot has already started, choose a later one")
        if slot.free < 1:
            raise BusinessError("Delivery slot is full")
        return slot

    def _check_age_restriction(self, user: User, cart: list[CartItem]) -> None:
        if any(ci.product.is_alcoholic for ci in cart) and not self.age.is_adult(user.birth_date):
            raise BusinessError("Alcohol can only be sold to customers aged 18 or over")

    def _check_trade_hours(self, slot: DeliverySlot, cart: list[CartItem]) -> None:
        if not any(ci.product.is_alcoholic for ci in cart):
            return
        if slot.starts_at < datetime.now() + ALCOHOL_LEAD_TIME:
            raise BusinessError("Alcohol can be delivered no earlier than 6 hours after the order, choose a later time slot")
        if not alcohol_allowed_in_slot(slot.starts_at, slot.ends_at):
            raise BusinessError("Alcohol cannot be delivered in this time slot (trade hours 10:00-20:00, Sunday 10:00-18:00)")

    def _build_order(self, user: User, slot: DeliverySlot, address: str, cart: list[CartItem]) -> Order:
        order = Order(customer_id=user.id, slot_id=slot.id, address=address)
        subtotal = Decimal("0")
        for ci in cart:
            if not ci.product.is_active:
                raise BusinessError(f"{ci.product.name} is no longer sold, please remove it from the cart")
            if ci.quantity > ci.product.stock:
                raise BusinessError(f"Not enough stock for {ci.product.name}")
            ci.product.stock -= ci.quantity
            subtotal += ci.product.price * ci.quantity
            order.items.append(OrderItem(product_id=ci.product_id, quantity=ci.quantity, unit_price=ci.product.price))
        order.delivery_fee = self.fee_strategy.fee(subtotal)
        order.total = subtotal + order.delivery_fee
        return order

    def set_status(self, order: Order, new: OrderStatus) -> Order:
        if not can_transition(order.status, new):
            raise BusinessError(f"Cannot change status from {order.status.value} to {new.value}")
        if new == OrderStatus.ASSIGNED and order.courier_id is None:
            raise BusinessError("Choose a courier for the order")
        if new == OrderStatus.CANCELLED:  # return goods to stock and money to the customer
            for it in order.items:
                it.product.stock += it.quantity
            order.payment_status = self.payments.cancel(order.payment_status)
        if new == OrderStatus.DELIVERED:  # cash is collected on delivery
            order.payment_status = PaymentStatus.PAID
        order.status = new
        self.db.commit()
        return order

    def cancel_by_customer(self, order: Order) -> Order:
        if order.status not in CUSTOMER_CAN_CANCEL:
            raise BusinessError("The order can no longer be cancelled, because a courier is already assigned or it is closed")
        return self.set_status(order, OrderStatus.CANCELLED)

    def assign_courier(self, order: Order, courier_id: int) -> Order:
        courier = self.db.get(User, courier_id)
        if not courier or courier.role != Role.COURIER:
            raise BusinessError("Courier not found")
        if order.status != OrderStatus.CONFIRMED:
            raise BusinessError("Only confirmed orders can be assigned")
        order.courier_id = courier_id
        return self.set_status(order, OrderStatus.ASSIGNED)


# ---- Reviews -------------------------------------------------------------------
class ReviewService:
    def __init__(self, db: Session):
        self.db = db

    def save(self, user: User, product: Product, rating: int, comment: str) -> Review:
        """Create the customer's review of a product, or replace the previous one."""
        if not self.has_received(user, product):
            raise BusinessError("You can review a product after it has been delivered to you")
        review = self.db.query(Review).filter_by(user_id=user.id, product_id=product.id).first()
        if not review:
            review = Review(user_id=user.id, product_id=product.id)
            self.db.add(review)
        review.rating, review.comment, review.created_at = rating, comment, datetime.now()
        self.db.commit()
        return review

    def has_received(self, user: User, product: Product) -> bool:
        return self.db.query(OrderItem).join(Order).filter(
            Order.customer_id == user.id, Order.status == OrderStatus.DELIVERED,
            OrderItem.product_id == product.id).first() is not None


# ---- Dashboard -----------------------------------------------------------------
class StatsService:
    LOW_STOCK = 30
    DAYS = 7
    TOP = 5

    def __init__(self, db: Session):
        self.db = db

    def summary(self, today: date | None = None) -> dict:
        today = today or date.today()
        orders = self.db.query(Order).filter(Order.status != OrderStatus.CANCELLED).all()
        revenue = sum((o.total for o in orders), Decimal("0"))
        by_day, quantities = Counter(), Counter()
        for o in orders:
            by_day[o.created_at.date()] += o.total
            for it in o.items:
                quantities[it.product_name] += it.quantity
        days = [today - timedelta(days=n) for n in reversed(range(self.DAYS))]
        low = (self.db.query(Product).filter(Product.is_active, Product.stock <= self.LOW_STOCK)
               .order_by(Product.stock, Product.name).all())
        return {
            "revenue": revenue,
            "orders": len(orders),
            "average_order": round(revenue / len(orders), 2) if orders else 0,
            "open_orders": sum(o.status != OrderStatus.DELIVERED for o in orders),
            "sales_by_day": [{"day": d, "total": by_day[d]} for d in days],
            "top_products": [{"name": n, "quantity": q} for n, q in quantities.most_common(self.TOP)],
            "low_stock": [{"id": p.id, "name": p.name, "stock": p.stock} for p in low],
        }
