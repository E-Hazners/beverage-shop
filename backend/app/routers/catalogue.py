"""Categories, products, reviews and favourites."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import active_product, admin_only, customer_only, get_or_404
from ..services import ReviewService

router = APIRouter(tags=["catalogue"])
Product = models.Product
SORTING = {"name": Product.name, "price": Product.price, "-price": Product.price.desc()}


@router.get("/categories", response_model=list[schemas.CategoryOut])
def categories(db: Session = Depends(get_db)):
    return db.query(models.Category).order_by(models.Category.name).all()


@router.post("/categories", response_model=schemas.CategoryOut, status_code=201)
def create_category(body: schemas.CategoryIn, db: Session = Depends(get_db), _=Depends(admin_only)):
    if db.query(models.Category).filter(func.lower(models.Category.name) == body.name.lower()).first():
        raise HTTPException(409, "This category already exists")
    category = models.Category(name=body.name)
    db.add(category)
    db.commit()
    return category


@router.get("/products", response_model=list[schemas.ProductOut])
def products(q: str = "", category_id: int | None = None, alcoholic: bool | None = None,
             min_price: float | None = None, max_price: float | None = None,
             sort: str = "name", db: Session = Depends(get_db)):
    query = db.query(Product).filter(Product.is_active)
    if q.strip():
        query = query.filter(Product.name.icontains(q.strip(), autoescape=True))
    if category_id is not None:
        query = query.filter(Product.category_id == category_id)
    if alcoholic is not None:
        query = query.filter(Product.is_alcoholic == alcoholic)
    if min_price is not None:
        query = query.filter(Product.price >= min_price)
    if max_price is not None:
        query = query.filter(Product.price <= max_price)
    return query.order_by(SORTING.get(sort, Product.name)).all()


@router.get("/products/{pid}", response_model=schemas.ProductOut)
def product(found=Depends(active_product)):
    return found


@router.post("/products", response_model=schemas.ProductOut, status_code=201)
def create_product(body: schemas.ProductIn, db: Session = Depends(get_db), _=Depends(admin_only)):
    get_or_404(db, models.Category, body.category_id, "Category")
    created = Product(**body.model_dump())
    db.add(created)
    db.commit()
    return created


@router.put("/products/{pid}", response_model=schemas.ProductOut)
def update_product(body: schemas.ProductIn, found=Depends(active_product), db: Session = Depends(get_db),
                   _=Depends(admin_only)):
    get_or_404(db, models.Category, body.category_id, "Category")
    for key, value in body.model_dump().items():
        setattr(found, key, value)
    db.commit()
    return found


@router.delete("/products/{pid}", status_code=204)
def delete_product(found=Depends(active_product), db: Session = Depends(get_db), _=Depends(admin_only)):
    """Hide the product from the shop. The row stays, because old orders refer to it."""
    found.is_active = False
    db.query(models.CartItem).filter_by(product_id=found.id).delete()
    db.query(models.Favourite).filter_by(product_id=found.id).delete()
    db.commit()


# ---- reviews ----
@router.get("/products/{pid}/reviews", response_model=list[schemas.ReviewOut])
def reviews(found=Depends(active_product)):
    return sorted(found.reviews, key=lambda r: r.created_at, reverse=True)


@router.put("/products/{pid}/reviews", response_model=schemas.ReviewOut)
def save_review(body: schemas.ReviewIn, found=Depends(active_product), user=Depends(customer_only),
                db: Session = Depends(get_db)):
    return ReviewService(db).save(user, found, body.rating, body.comment)


@router.delete("/reviews/{rid}", status_code=204)
def delete_review(rid: int, db: Session = Depends(get_db), _=Depends(admin_only)):
    db.delete(get_or_404(db, models.Review, rid, "Review"))
    db.commit()


# ---- favourites ----
@router.get("/favourites", response_model=list[schemas.ProductOut])
def favourites(user=Depends(customer_only), db: Session = Depends(get_db)):
    return [f.product for f in db.query(models.Favourite).filter_by(user_id=user.id)]


@router.put("/favourites/{pid}", status_code=204)
def add_favourite(found=Depends(active_product), user=Depends(customer_only), db: Session = Depends(get_db)):
    db.merge(models.Favourite(user_id=user.id, product_id=found.id))
    db.commit()


@router.delete("/favourites/{pid}", status_code=204)
def remove_favourite(pid: int, user=Depends(customer_only), db: Session = Depends(get_db)):
    db.query(models.Favourite).filter_by(user_id=user.id, product_id=pid).delete()
    db.commit()
