"""Shared dependencies of the API endpoints: the logged-in user, role checks, lookups."""
import jwt
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from . import models
from .database import get_db
from .models import Role
from .security import decode_token


def current_user(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> models.User:
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Please log in")
    try:
        user_id = int(decode_token(authorization[7:])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Your session has expired, please log in again")
    user = db.get(models.User, user_id)
    if not user:
        raise HTTPException(401, "User not found")
    return user


def require(*roles: Role):
    def dep(user: models.User = Depends(current_user)):
        if user.role not in roles:
            raise HTTPException(403, "You do not have access to this action")
        return user
    return dep


customer_only = require(Role.CUSTOMER)
admin_only = require(Role.ADMIN)


def get_or_404(db: Session, model, key, name: str):
    found = db.get(model, key)
    if not found:
        raise HTTPException(404, f"{name} not found")
    return found


def active_product(pid: int, db: Session = Depends(get_db)) -> models.Product:
    product = get_or_404(db, models.Product, pid, "Product")
    if not product.is_active:
        raise HTTPException(404, "Product not found")
    return product
