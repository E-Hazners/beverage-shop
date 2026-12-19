from datetime import date, datetime, timedelta
from decimal import Decimal
import pytest
from app.models import DeliverySlot, DeliveryZone, OrderStatus, PaymentMethod, PaymentStatus
from app.services import (AgeVerificationService, BusinessError, CartService, FlatFee, OrderService,
                          ReviewService, SlotService, StatsService, ZoneFee, alcohol_allowed_in_slot, can_transition)


def test_age_exactly_18_is_adult():
    s = AgeVerificationService()
    assert s.is_adult(date(2008, 6, 15), today=date(2026, 6, 15))
    assert not s.is_adult(date(2008, 6, 16), today=date(2026, 6, 15))
    assert not s.is_adult(None)


def test_fee_strategies():
    assert ZoneFee(DeliveryZone.CENTRE).fee(Decimal("10")) == Decimal("2.99")
    assert ZoneFee(DeliveryZone.RIGA).fee(Decimal("49.99")) == Decimal("3.99")
    assert ZoneFee(DeliveryZone.OUTSIDE).fee(Decimal("10")) == Decimal("6.99")
    assert ZoneFee(DeliveryZone.OUTSIDE).fee(Decimal("50")) == Decimal("0.00")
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
    mon = datetime(2026, 12, 14)  # Monday
    sun = datetime(2026, 12, 20)  # Sunday
    assert alcohol_allowed_in_slot(mon.replace(hour=18), mon.replace(hour=20))
    assert not alcohol_allowed_in_slot(mon.replace(hour=19), mon.replace(hour=21))
    assert not alcohol_allowed_in_slot(mon.replace(hour=8), mon.replace(hour=10))
    assert alcohol_allowed_in_slot(sun.replace(hour=14), sun.replace(hour=16))
    assert not alcohol_allowed_in_slot(sun.replace(hour=17), sun.replace(hour=19))


def test_evening_slot_blocks_alcohol_but_not_water(db, world):
    evening = (datetime.now() + timedelta(days=1)).replace(hour=21, minute=0, second=0, microsecond=0)
    late = DeliverySlot(starts_at=evening, ends_at=evening + timedelta(hours=1), capacity=5)
    db.add(late); db.commit()
    CartService(db).add(world["adult"], world["beer"].id, 1)
    with pytest.raises(BusinessError, match="slot"):
        OrderService(db).checkout(world["adult"], late.id, "Brivibas 1, Riga")
    CartService(db).remove(world["adult"], world["beer"].id)
    CartService(db).add(world["adult"], world["water"].id, 1)
    assert OrderService(db).checkout(world["adult"], late.id, "Brivibas 1, Riga").id


def _order(db, world, product="water", qty=1, **kwargs):
    CartService(db).add(world["adult"], world[product].id, qty)
    return OrderService(db).checkout(world["adult"], world["slot"].id, "Brivibas 1, Riga", **kwargs)


def _deliver(db, world, order):
    svc = OrderService(db)
    svc.set_status(order, OrderStatus.CONFIRMED)
    svc.assign_courier(order, world["courier"].id)
    svc.set_status(order, OrderStatus.OUT_FOR_DELIVERY)
    return svc.set_status(order, OrderStatus.DELIVERED)


def test_past_slot_rejected(db, world):
    world["slot"].starts_at = datetime.now() - timedelta(hours=1)
    db.commit()
    with pytest.raises(BusinessError, match="already started"):
        _order(db, world)


def test_declined_card_leaves_stock_and_cart_unchanged(db, world):
    with pytest.raises(BusinessError, match="declined"):
        _order(db, world, qty=3, payment_method=PaymentMethod.CARD, simulate_decline=True)
    assert world["water"].stock == 10
    assert CartService(db).items(world["adult"])[0].quantity == 3


def test_card_payment_is_refunded_on_cancel(db, world):
    order = _order(db, world, payment_method=PaymentMethod.CARD)
    assert order.payment_status == PaymentStatus.PAID
    assert OrderService(db).cancel_by_customer(order).payment_status == PaymentStatus.REFUNDED


def test_cash_is_paid_on_delivery(db, world):
    order = _order(db, world)
    assert order.payment_status == PaymentStatus.PENDING
    assert _deliver(db, world, order).payment_status == PaymentStatus.PAID


def test_customer_cannot_cancel_after_courier_is_assigned(db, world):
    svc, order = OrderService(db), _order(db, world)
    svc.set_status(order, OrderStatus.CONFIRMED)
    svc.assign_courier(order, world["courier"].id)
    with pytest.raises(BusinessError, match="courier"):
        svc.cancel_by_customer(order)


def test_order_cannot_be_assigned_without_courier(db, world):
    svc, order = OrderService(db), _order(db, world)
    svc.set_status(order, OrderStatus.CONFIRMED)
    with pytest.raises(BusinessError, match="courier"):
        svc.set_status(order, OrderStatus.ASSIGNED)


def test_slots_are_created_once_for_seven_days(db):
    svc = SlotService(db)
    svc.ensure_upcoming()
    slots = svc.upcoming()
    assert len({s.starts_at.date() for s in slots}) == 7
    svc.ensure_upcoming()
    assert len(svc.upcoming()) == len(slots)


def test_review_only_after_delivery(db, world):
    svc, order = ReviewService(db), _order(db, world)
    with pytest.raises(BusinessError, match="delivered"):
        svc.save(world["adult"], world["water"], 5, "")
    _deliver(db, world, order)
    svc.save(world["adult"], world["water"], 5, "Good")
    svc.save(world["adult"], world["water"], 4, "Changed my mind")  # replaces the first review
    db.refresh(world["water"])
    assert (world["water"].rating, world["water"].review_count) == (4, 1)


def test_statistics_ignore_cancelled_orders(db, world):
    OrderService(db).cancel_by_customer(_order(db, world, qty=1))
    _order(db, world, qty=2)
    stats = StatsService(db).summary()
    assert (stats["orders"], stats["revenue"]) == (1, Decimal("5.99"))
    assert stats["top_products"] == [{"name": "Water", "quantity": 2}]
    assert stats["sales_by_day"][-1]["total"] == Decimal("5.99")


def test_alcohol_needs_six_hours_before_delivery(db, world, monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return world_start - lead

    world_start = world["slot"].starts_at  # tomorrow at 12:00, inside the trade hours
    monkeypatch.setattr("app.services.datetime", Clock)
    lead = timedelta(hours=5)
    with pytest.raises(BusinessError, match="6 hours"):
        _order(db, world, product="beer")
    CartService(db).remove(world["adult"], world["beer"].id)
    lead = timedelta(hours=6)
    assert _order(db, world, product="beer").id
