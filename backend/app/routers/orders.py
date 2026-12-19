"""Cart, delivery slots, checkout, order processing and the dashboard."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import admin_only, current_user, customer_only, get_or_404, require
from ..models import OrderStatus, Role
from ..services import (FREE_DELIVERY_THRESHOLD, ZONE_FEES, CartService, OrderService, SlotService, StatsService,
                        ZoneFee)

router = APIRouter(tags=["orders"])


# ---- cart ----
@router.get("/cart", response_model=list[schemas.CartItemOut])
def get_cart(user=Depends(customer_only), db: Session = Depends(get_db)):
    return CartService(db).items(user)


@router.post("/cart", response_model=schemas.CartItemOut)
def add_to_cart(body: schemas.CartLineIn, user=Depends(customer_only), db: Session = Depends(get_db)):
    return CartService(db).add(user, body.product_id, body.quantity)


@router.post("/cart/merge", response_model=schemas.ReorderOut)
def merge_guest_cart(body: list[schemas.CartLineIn], user=Depends(customer_only), db: Session = Depends(get_db)):
    """Move the cart a visitor filled before logging in into the customer's account."""
    added, skipped = CartService(db).add_available(
        user, [(db.get(models.Product, line.product_id), line.quantity) for line in body])
    return schemas.ReorderOut(added=added, skipped=skipped)


@router.put("/cart/{product_id}", response_model=schemas.CartItemOut)
def set_cart_quantity(product_id: int, body: schemas.QuantityIn, user=Depends(customer_only),
                      db: Session = Depends(get_db)):
    return CartService(db).set_quantity(user, product_id, body.quantity)


@router.delete("/cart/{product_id}", status_code=204)
def remove_from_cart(product_id: int, user=Depends(customer_only), db: Session = Depends(get_db)):
    CartService(db).remove(user, product_id)


# ---- delivery ----
@router.get("/delivery-options", response_model=schemas.DeliveryOptionsOut)
def delivery_options():
    return {"fees": ZONE_FEES, "free_from": FREE_DELIVERY_THRESHOLD}


@router.get("/slots", response_model=list[schemas.SlotOut])
def slots(db: Session = Depends(get_db)):
    service = SlotService(db)
    service.ensure_upcoming()
    return service.upcoming()


@router.post("/slots", response_model=schemas.SlotOut, status_code=201)
def create_slot(body: schemas.SlotIn, db: Session = Depends(get_db), _=Depends(admin_only)):
    if db.query(models.DeliverySlot).filter_by(starts_at=body.starts_at).first():
        raise HTTPException(409, "There is already a slot that starts at this time")
    slot = models.DeliverySlot(**body.model_dump())
    db.add(slot)
    db.commit()
    return slot


# ---- orders ----
def own_order(oid: int, user=Depends(customer_only), db: Session = Depends(get_db)) -> models.Order:
    order = db.get(models.Order, oid)
    if not order or order.customer_id != user.id:  # do not reveal that someone else's order exists
        raise HTTPException(404, "Order not found")
    return order


@router.post("/orders", response_model=schemas.OrderOut, status_code=201)
def checkout(body: schemas.CheckoutIn, user=Depends(customer_only), db: Session = Depends(get_db)):
    return OrderService(db, fee_strategy=ZoneFee(body.zone)).checkout(user, **body.model_dump())


@router.get("/orders", response_model=list[schemas.OrderOut])
def list_orders(user=Depends(current_user), db: Session = Depends(get_db)):
    query = db.query(models.Order)
    if user.role == Role.CUSTOMER:
        query = query.filter_by(customer_id=user.id)
    elif user.role == Role.COURIER:
        query = query.filter_by(courier_id=user.id)
    return query.order_by(models.Order.id.desc()).all()


@router.post("/orders/{oid}/cancel", response_model=schemas.OrderOut)
def cancel_own_order(order=Depends(own_order), db: Session = Depends(get_db)):
    return OrderService(db).cancel_by_customer(order)


@router.post("/orders/{oid}/reorder", response_model=schemas.ReorderOut)
def reorder(order=Depends(own_order), user=Depends(customer_only), db: Session = Depends(get_db)):
    added, skipped = CartService(db).add_available(user, [(it.product, it.quantity) for it in order.items])
    return schemas.ReorderOut(added=added, skipped=skipped)


@router.patch("/orders/{oid}/status", response_model=schemas.OrderOut)
def change_status(oid: int, body: schemas.StatusIn, user=Depends(require(Role.ADMIN, Role.COURIER)),
                  db: Session = Depends(get_db)):
    order = get_or_404(db, models.Order, oid, "Order")
    if user.role == Role.COURIER:
        if order.courier_id != user.id or body.status not in (OrderStatus.OUT_FOR_DELIVERY, OrderStatus.DELIVERED):
            raise HTTPException(403, "You do not have access to this action")
    return OrderService(db).set_status(order, body.status)


@router.post("/orders/{oid}/assign", response_model=schemas.OrderOut)
def assign(oid: int, body: schemas.AssignIn, db: Session = Depends(get_db), _=Depends(admin_only)):
    return OrderService(db).assign_courier(get_or_404(db, models.Order, oid, "Order"), body.courier_id)


@router.get("/stats", response_model=schemas.StatsOut)
def stats(db: Session = Depends(get_db), _=Depends(admin_only)):
    return StatsService(db).summary()
