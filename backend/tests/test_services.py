from datetime import date
from decimal import Decimal
import pytest
from app.models import OrderStatus
from app.services import (AgeVerificationService, BusinessError, CartService, FlatFee, OrderService,
                          StandardFee, can_transition)


def test_age_exactly_18_is_adult():
    s = AgeVerificationService()
    assert s.is_adult(date(2008, 6, 15), today=date(2026, 6, 15))
    assert not s.is_adult(date(2008, 6, 16), today=date(2026, 6, 15))
    assert not s.is_adult(None)


def test_fee_strategies():
    assert StandardFee().fee(Decimal("49.99")) == Decimal("3.99")
    assert StandardFee().fee(Decimal("50")) == Decimal("0.00")
    assert FlatFee("1.50").fee(Decimal("100")) == Decimal("1.50")


def test_status_transitions():
    assert can_transition(OrderStatus.NEW, OrderStatus.CONFIRMED)
    assert not can_transition(OrderStatus.NEW, OrderStatus.DELIVERED)
    assert not can_transition(OrderStatus.DELIVERED, OrderStatus.CANCELLED)


def test_cart_rejects_more_than_stock(db, world):
    with pytest.raises(BusinessError):
        CartService(db).add(world["adult"], world["water"].id, 11)


def test_checkout_totals_and_stock(db, world):
    CartService(db).add(world["adult"], world["water"].id, 3)
    order = OrderService(db).checkout(world["adult"], world["slot"].id, "Brivibas 1, Riga")
    assert order.total == Decimal("3.00") + Decimal("3.99")
    assert world["water"].stock == 7
    assert CartService(db).items(world["adult"]) == []


def test_minor_cannot_buy_alcohol(db, world):
    CartService(db).add(world["minor"], world["beer"].id, 1)
    with pytest.raises(BusinessError, match="18"):
        OrderService(db).checkout(world["minor"], world["slot"].id, "Brivibas 1, Riga")


def test_minor_can_buy_water(db, world):
    CartService(db).add(world["minor"], world["water"].id, 1)
    assert OrderService(db).checkout(world["minor"], world["slot"].id, "Brivibas 1, Riga").id


def test_full_slot_rejected(db, world):
    svc = OrderService(db)
    CartService(db).add(world["adult"], world["water"].id, 1)
    svc.checkout(world["adult"], world["slot"].id, "Brivibas 1, Riga")  # capacity is 1
    CartService(db).add(world["adult"], world["water"].id, 1)
    with pytest.raises(BusinessError, match="full"):
        svc.checkout(world["adult"], world["slot"].id, "Brivibas 1, Riga")


def test_cancel_returns_stock(db, world):
    CartService(db).add(world["adult"], world["water"].id, 4)
    svc = OrderService(db)
    order = svc.checkout(world["adult"], world["slot"].id, "Brivibas 1, Riga")
    svc.set_status(order, OrderStatus.CANCELLED)
    assert world["water"].stock == 10


def test_assign_requires_confirmed_and_courier_role(db, world):
    CartService(db).add(world["adult"], world["water"].id, 1)
    svc = OrderService(db)
    order = svc.checkout(world["adult"], world["slot"].id, "Brivibas 1, Riga")
    with pytest.raises(BusinessError):
        svc.assign_courier(order, world["courier"].id)  # still NEW
    svc.set_status(order, OrderStatus.CONFIRMED)
    with pytest.raises(BusinessError):
        svc.assign_courier(order, world["adult"].id)  # not a courier
    svc.assign_courier(order, world["courier"].id)
    assert order.status == OrderStatus.ASSIGNED


def test_free_delivery_threshold(db, world):
    world["water"].price = 25.0
    db.commit()
    CartService(db).add(world["adult"], world["water"].id, 2)  # subtotal 50.00
    order = OrderService(db).checkout(world["adult"], world["slot"].id, "Brivibas 1, Riga")
    assert order.delivery_fee == Decimal("0.00")


def test_empty_cart_rejected(db, world):
    with pytest.raises(BusinessError, match="empty"):
        OrderService(db).checkout(world["adult"], world["slot"].id, "Brivibas 1, Riga")


def test_unknown_slot_rejected(db, world):
    CartService(db).add(world["adult"], world["water"].id, 1)
    with pytest.raises(BusinessError, match="slot"):
        OrderService(db).checkout(world["adult"], 999, "Brivibas 1, Riga")


def test_flat_fee_strategy_is_used(db, world):
    CartService(db).add(world["adult"], world["water"].id, 1)
    order = OrderService(db, fee_strategy=FlatFee("1.00")).checkout(world["adult"], world["slot"].id, "Brivibas 1, Riga")
    assert order.total == Decimal("2.00")


def test_alcohol_trade_hours_rule():
    from datetime import datetime
    from app.services import alcohol_allowed_in_slot
    mon = datetime(2026, 12, 14)  # Monday
    sun = datetime(2026, 12, 20)  # Sunday
    assert alcohol_allowed_in_slot(mon.replace(hour=18), mon.replace(hour=20))
    assert not alcohol_allowed_in_slot(mon.replace(hour=19), mon.replace(hour=21))
    assert not alcohol_allowed_in_slot(mon.replace(hour=8), mon.replace(hour=10))
    assert alcohol_allowed_in_slot(sun.replace(hour=14), sun.replace(hour=16))
    assert not alcohol_allowed_in_slot(sun.replace(hour=17), sun.replace(hour=19))


def test_evening_slot_blocks_alcohol_but_not_water(db, world):
    from datetime import datetime, timedelta
    from app.models import DeliverySlot
    evening = (datetime.now() + timedelta(days=1)).replace(hour=21, minute=0, second=0, microsecond=0)
    late = DeliverySlot(starts_at=evening, ends_at=evening + timedelta(hours=1), capacity=5)
    db.add(late); db.commit()
    CartService(db).add(world["adult"], world["beer"].id, 1)
    with pytest.raises(BusinessError, match="slot"):
        OrderService(db).checkout(world["adult"], late.id, "Brivibas 1, Riga")
    CartService(db).remove(world["adult"], world["beer"].id)
    CartService(db).add(world["adult"], world["water"].id, 1)
    assert OrderService(db).checkout(world["adult"], late.id, "Brivibas 1, Riga").id
