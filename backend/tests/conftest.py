import os
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "only-for-the-tests-0123456789abcdef"
from datetime import date, datetime, timedelta
import pytest
from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient
from app import models, security
from app.database import Base, get_db
from app.main import app
from app.security import hash_password, create_token

security.PBKDF2_ITERATIONS = 1_000  # fast hashing for the tests only


@pytest.fixture()
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    s = sessionmaker(bind=engine, autoflush=False)()
    yield s
    s.close()


@pytest.fixture()
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def _user(db, email, role, birth=None):
    u = models.User(email=email, password_hash=hash_password("password123"), full_name=email, role=role, birth_date=birth)
    db.add(u); db.commit()
    return u


@pytest.fixture()
def world(db):
    cat = models.Category(name="Misc"); db.add(cat); db.flush()
    water = models.Product(name="Water", price=1.0, stock=10, category_id=cat.id)
    beer = models.Product(name="Beer", price=2.0, stock=10, is_alcoholic=True, abv=5, category_id=cat.id)
    noon = (datetime.now() + timedelta(days=1)).replace(hour=12, minute=0, second=0, microsecond=0)
    slot = models.DeliverySlot(starts_at=noon, ends_at=noon + timedelta(hours=2), capacity=1)
    db.add_all([water, beer, slot]); db.commit()
    return dict(
        water=water, beer=beer, slot=slot,
        adult=_user(db, "adult@t.test", models.Role.CUSTOMER, date(1990, 1, 1)),
        minor=_user(db, "minor@t.test", models.Role.CUSTOMER, date.today().replace(year=date.today().year - 16)),
        admin=_user(db, "admin@t.test", models.Role.ADMIN),
        courier=_user(db, "courier@t.test", models.Role.COURIER),
    )


def auth(user):
    return {"Authorization": "Bearer " + create_token(user.id, user.role.value)}
