from fastapi import Depends, FastAPI, HTTPException, Header
from sqlalchemy.orm import Session
from . import models, schemas
from .database import Base, engine, get_db
from .security import create_token, decode_token, hash_password, verify_password
from .services import BusinessError, CartService, OrderService
from .models import Role, OrderStatus

from contextlib import asynccontextmanager
from fastapi.middleware.cors import CORSMiddleware


@asynccontextmanager
async def lifespan(_):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Beverage Sales and Delivery System", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])




@app.exception_handler(BusinessError)
async def _business_error(_, exc: BusinessError):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=400, content={"detail": str(exc)})


# ---- auth helpers ----
def current_user(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> models.User:
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing token")
    try:
        data = decode_token(authorization[7:])
    except Exception:
        raise HTTPException(401, "Invalid token")
    user = db.get(models.User, int(data["sub"]))
    if not user:
        raise HTTPException(401, "User not found")
    return user


def require(*roles: Role):
    def dep(user: models.User = Depends(current_user)):
        if user.role not in roles:
            raise HTTPException(403, "Forbidden")
        return user
    return dep


# ---- auth ----
@app.post("/auth/register", response_model=schemas.UserOut, status_code=201)
def register(body: schemas.RegisterIn, db: Session = Depends(get_db)):
    if db.query(models.User).filter_by(email=body.email).first():
        raise HTTPException(409, "Email already registered")
    user = models.User(email=body.email, password_hash=hash_password(body.password),
                       full_name=body.full_name, birth_date=body.birth_date)
    db.add(user); db.commit(); db.refresh(user)
    return user


@app.post("/auth/login", response_model=schemas.TokenOut)
def login(body: schemas.LoginIn, db: Session = Depends(get_db)):
    user = db.query(models.User).filter_by(email=body.email).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return schemas.TokenOut(access_token=create_token(user.id, user.role.value), role=user.role)


# ---- catalogue ----
@app.get("/categories", response_model=list[schemas.CategoryOut])
def categories(db: Session = Depends(get_db)):
    return db.query(models.Category).order_by(models.Category.name).all()


@app.post("/categories", response_model=schemas.CategoryOut, status_code=201)
def create_category(body: schemas.CategoryIn, db: Session = Depends(get_db), _=Depends(require(Role.ADMIN))):
    c = models.Category(name=body.name); db.add(c); db.commit(); db.refresh(c)
    return c


@app.get("/products", response_model=list[schemas.ProductOut])
def products(q: str | None = None, category_id: int | None = None, alcoholic: bool | None = None,
             min_price: float | None = None, max_price: float | None = None,
             sort: str = "name", db: Session = Depends(get_db)):
    query = db.query(models.Product)
    if q: query = query.filter(models.Product.name.ilike(f"%{q}%"))
    if category_id: query = query.filter(models.Product.category_id == category_id)
    if alcoholic is not None: query = query.filter(models.Product.is_alcoholic == alcoholic)
    if min_price is not None: query = query.filter(models.Product.price >= min_price)
    if max_price is not None: query = query.filter(models.Product.price <= max_price)
    order = {"name": models.Product.name, "price": models.Product.price, "-price": models.Product.price.desc()}
    return query.order_by(order.get(sort, models.Product.name)).all()


@app.get("/products/{pid}", response_model=schemas.ProductOut)
def product(pid: int, db: Session = Depends(get_db)):
    p = db.get(models.Product, pid)
    if not p: raise HTTPException(404, "Product not found")
    return p


@app.post("/products", response_model=schemas.ProductOut, status_code=201)
def create_product(body: schemas.ProductIn, db: Session = Depends(get_db), _=Depends(require(Role.ADMIN))):
    p = models.Product(**body.model_dump()); db.add(p); db.commit(); db.refresh(p)
    return p


@app.put("/products/{pid}", response_model=schemas.ProductOut)
def update_product(pid: int, body: schemas.ProductIn, db: Session = Depends(get_db), _=Depends(require(Role.ADMIN))):
    p = db.get(models.Product, pid)
    if not p: raise HTTPException(404, "Product not found")
    for k, v in body.model_dump().items(): setattr(p, k, v)
    db.commit(); db.refresh(p)
    return p


@app.delete("/products/{pid}", status_code=204)
def delete_product(pid: int, db: Session = Depends(get_db), _=Depends(require(Role.ADMIN))):
    p = db.get(models.Product, pid)
    if not p: raise HTTPException(404, "Product not found")
    db.delete(p); db.commit()


# ---- cart ----
@app.get("/cart", response_model=list[schemas.CartItemOut])
def get_cart(user=Depends(require(Role.CUSTOMER)), db: Session = Depends(get_db)):
    return CartService(db).items(user)


@app.post("/cart", response_model=schemas.CartItemOut)
def add_to_cart(body: schemas.CartAddIn, user=Depends(require(Role.CUSTOMER)), db: Session = Depends(get_db)):
    return CartService(db).add(user, body.product_id, body.quantity)


@app.delete("/cart/{product_id}", status_code=204)
def remove_from_cart(product_id: int, user=Depends(require(Role.CUSTOMER)), db: Session = Depends(get_db)):
    CartService(db).remove(user, product_id)


# ---- delivery slots ----
@app.get("/slots", response_model=list[schemas.SlotOut])
def slots(db: Session = Depends(get_db)):
    return db.query(models.DeliverySlot).order_by(models.DeliverySlot.starts_at).all()


@app.post("/slots", response_model=schemas.SlotOut, status_code=201)
def create_slot(body: schemas.SlotIn, db: Session = Depends(get_db), _=Depends(require(Role.ADMIN))):
    s = models.DeliverySlot(**body.model_dump()); db.add(s); db.commit(); db.refresh(s)
    return s


# ---- orders ----
@app.post("/orders", response_model=schemas.OrderOut, status_code=201)
def checkout(body: schemas.CheckoutIn, user=Depends(require(Role.CUSTOMER)), db: Session = Depends(get_db)):
    return OrderService(db).checkout(user, body.slot_id, body.address)


@app.get("/couriers", response_model=list[schemas.UserOut])
def couriers(db: Session = Depends(get_db), _=Depends(require(Role.ADMIN))):
    return db.query(models.User).filter_by(role=Role.COURIER).all()


@app.get("/orders", response_model=list[schemas.OrderOut])
def list_orders(user=Depends(current_user), db: Session = Depends(get_db)):
    q = db.query(models.Order)
    if user.role == Role.CUSTOMER: q = q.filter_by(customer_id=user.id)
    elif user.role == Role.COURIER: q = q.filter_by(courier_id=user.id)
    return q.order_by(models.Order.id.desc()).all()


@app.patch("/orders/{oid}/status", response_model=schemas.OrderOut)
def change_status(oid: int, body: schemas.StatusIn, user=Depends(require(Role.ADMIN, Role.COURIER)),
                  db: Session = Depends(get_db)):
    order = db.get(models.Order, oid)
    if not order: raise HTTPException(404, "Order not found")
    if user.role == Role.COURIER:
        if order.courier_id != user.id or body.status not in (OrderStatus.OUT_FOR_DELIVERY, OrderStatus.DELIVERED):
            raise HTTPException(403, "Forbidden")
    return OrderService(db).set_status(order, body.status)


@app.post("/orders/{oid}/assign", response_model=schemas.OrderOut)
def assign(oid: int, body: schemas.AssignIn, db: Session = Depends(get_db), _=Depends(require(Role.ADMIN))):
    order = db.get(models.Order, oid)
    if not order: raise HTTPException(404, "Order not found")
    return OrderService(db).assign_courier(order, body.courier_id)
