"""Registration, login, profile, and staff accounts."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import admin_only, current_user
from ..models import Role
from ..security import create_token, hash_password, verify_password

router = APIRouter(tags=["accounts"])


def _create(db: Session, body: schemas.RegisterIn | schemas.StaffIn) -> models.User:
    if db.query(models.User).filter_by(email=body.email).first():
        raise HTTPException(409, "This email is already registered")
    user = models.User(password_hash=hash_password(body.password), **body.model_dump(exclude={"password"}))
    db.add(user)
    db.commit()
    return user


@router.post("/auth/register", response_model=schemas.UserOut, status_code=201)
def register(body: schemas.RegisterIn, db: Session = Depends(get_db)):
    return _create(db, body)


@router.post("/auth/login", response_model=schemas.TokenOut)
def login(body: schemas.LoginIn, db: Session = Depends(get_db)):
    user = db.query(models.User).filter_by(email=body.email).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return schemas.TokenOut(access_token=create_token(user.id, user.role.value), role=user.role)


@router.get("/me", response_model=schemas.UserOut)
def profile(user=Depends(current_user)):
    return user


@router.put("/me", response_model=schemas.UserOut)
def update_profile(body: schemas.ProfileIn, user=Depends(current_user), db: Session = Depends(get_db)):
    if user.birth_date and body.birth_date and body.birth_date != user.birth_date:
        raise HTTPException(400, "The date of birth cannot be changed once it is set")
    user.full_name, user.phone, user.address = body.full_name, body.phone, body.address
    user.birth_date = user.birth_date or body.birth_date
    db.commit()
    return user


@router.put("/me/password", status_code=204)
def change_password(body: schemas.PasswordIn, user=Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "The current password is wrong")
    user.password_hash = hash_password(body.new_password)
    db.commit()


@router.get("/users", response_model=list[schemas.UserOut])
def users(db: Session = Depends(get_db), _=Depends(admin_only)):
    return db.query(models.User).order_by(models.User.id).all()


@router.post("/users", response_model=schemas.UserOut, status_code=201)
def create_account(body: schemas.StaffIn, db: Session = Depends(get_db), _=Depends(admin_only)):
    return _create(db, body)


@router.get("/couriers", response_model=list[schemas.UserOut])
def couriers(db: Session = Depends(get_db), _=Depends(admin_only)):
    return db.query(models.User).filter_by(role=Role.COURIER).order_by(models.User.full_name).all()
