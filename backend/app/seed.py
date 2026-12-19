"""Demo data: python -m app.seed"""
from datetime import date, datetime, timedelta
from .database import Base, engine, SessionLocal
from . import models
from .security import hash_password


def run():
    Base.metadata.create_all(engine)
    db = SessionLocal()
    if db.query(models.User).count():
        return
    db.add_all([
        models.User(email="admin@shop.test", password_hash=hash_password("admin12345"), full_name="Admin", role=models.Role.ADMIN),
        models.User(email="courier@shop.test", password_hash=hash_password("courier12345"), full_name="Courier", role=models.Role.COURIER),
        models.User(email="customer@shop.test", password_hash=hash_password("customer12345"), full_name="Customer", birth_date=date(1995, 5, 5)),
    ])
    cats = {n: models.Category(name=n) for n in ["Water", "Juice", "Soft drinks", "Beer", "Wine", "Spirits"]}
    db.add_all(cats.values()); db.flush()
    items = [
        ("Mineral water 1.5L", 0.89, 200, 1500, "Water", 0), ("Sparkling water 0.5L", 0.65, 180, 500, "Water", 0),
        ("Orange juice 1L", 2.19, 80, 1000, "Juice", 0), ("Apple juice 1L", 1.99, 90, 1000, "Juice", 0),
        ("Tomato juice 1L", 2.09, 60, 1000, "Juice", 0), ("Cola 2L", 1.79, 120, 2000, "Soft drinks", 0),
        ("Lemonade 1.5L", 1.49, 100, 1500, "Soft drinks", 0), ("Energy drink 0.25L", 1.19, 150, 250, "Soft drinks", 0),
        ("Lager beer 0.5L", 1.29, 150, 500, "Beer", 5.0), ("Dark beer 0.5L", 1.59, 90, 500, "Beer", 6.5),
        ("Wheat beer 0.5L", 1.69, 70, 500, "Beer", 5.2), ("Red wine 0.75L", 8.99, 40, 750, "Wine", 13.0),
        ("White wine 0.75L", 7.99, 45, 750, "Wine", 12.0), ("Sparkling wine 0.75L", 9.49, 30, 750, "Wine", 11.5),
        ("Vodka 0.5L", 9.99, 50, 500, "Spirits", 40.0), ("Whisky 0.7L", 19.99, 25, 700, "Spirits", 40.0),
    ]
    db.add_all([models.Product(name=n, price=p, stock=st, volume_ml=v, category_id=cats[c].id, is_alcoholic=abv > 0, abv=abv)
                for n, p, st, v, c, abv in items])
    base = datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(days=1)
    for h in (10, 14, 17):
        db.add(models.DeliverySlot(starts_at=base.replace(hour=h), ends_at=base.replace(hour=h) + timedelta(hours=2), capacity=10))
    db.commit(); db.close()


if __name__ == "__main__":
    run()
