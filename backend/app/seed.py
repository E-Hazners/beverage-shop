"""Demo data: python -m app.seed (does nothing if the database already has users)."""
from datetime import date
from decimal import Decimal

from . import models
from .database import Base, SessionLocal, engine
from .models import Role
from .security import hash_password
from .services import SlotService

USERS = [
    ("admin@shop.test", "admin12345", "Anna Admin", Role.ADMIN, None),
    ("courier@shop.test", "courier12345", "Carl Courier", Role.COURIER, None),
    ("customer@shop.test", "customer12345", "Chris Customer", Role.CUSTOMER, date(1995, 5, 5)),
]

# name, price, stock, volume in ml, category, ABV in %, description
PRODUCTS = [
    ("Mineral water 1.5L", "0.89", 200, 1500, "Water", "0", "Still mineral water for every day."),
    ("Sparkling water 0.5L", "0.65", 180, 500, "Water", "0", "Refreshing water with fine bubbles."),
    ("Orange juice 1L", "2.19", 80, 1000, "Juice", "0", "100% orange juice without added sugar."),
    ("Apple juice 1L", "1.99", 90, 1000, "Juice", "0", "Clear apple juice with a mild, sweet taste."),
    ("Tomato juice 1L", "2.09", 60, 1000, "Juice", "0", "Thick tomato juice with a pinch of salt."),
    ("Cola 2L", "1.79", 120, 2000, "Soft drinks", "0", "Classic cola in a family-size bottle."),
    ("Lemonade 1.5L", "1.49", 100, 1500, "Soft drinks", "0", "Sparkling lemonade with lemon juice."),
    ("Energy drink 0.25L", "1.19", 150, 250, "Soft drinks", "0", "Carbonated drink with caffeine and taurine."),
    ("Lager beer 0.5L", "1.29", 150, 500, "Beer", "5.0", "Light, crisp lager."),
    ("Dark beer 0.5L", "1.59", 90, 500, "Beer", "6.5", "Dark beer with notes of roasted malt."),
    ("Wheat beer 0.5L", "1.69", 70, 500, "Beer", "5.2", "Unfiltered wheat beer, cloudy and fruity."),
    ("Red wine 0.75L", "8.99", 40, 750, "Wine", "13.0", "Dry red wine with a ripe berry aroma."),
    ("White wine 0.75L", "7.99", 45, 750, "Wine", "12.0", "Fresh dry white wine with citrus notes."),
    ("Sparkling wine 0.75L", "9.49", 30, 750, "Wine", "11.5", "Semi-dry sparkling wine for celebrations."),
    ("Vodka 0.5L", "9.99", 50, 500, "Spirits", "40.0", "Classic grain vodka."),
    ("Whisky 0.7L", "19.99", 25, 700, "Spirits", "40.0", "Blended whisky with a smooth oak finish."),
]


def run() -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.query(models.User).count():
            print("The database already has data, nothing was changed.")
            return
        db.add_all(models.User(email=email, password_hash=hash_password(password), full_name=name, role=role, birth_date=born)
                   for email, password, name, role, born in USERS)
        categories = {row[4]: models.Category(name=row[4]) for row in PRODUCTS}
        db.add_all(models.Product(name=name, price=Decimal(price), stock=stock, volume_ml=volume, abv=Decimal(abv),
                                  is_alcoholic=Decimal(abv) > 0, category=categories[category], description=description)
                   for name, price, stock, volume, category, abv, description in PRODUCTS)
        db.commit()
        SlotService(db).ensure_upcoming()
    print("Demo data created. Log in as admin@shop.test, courier@shop.test or customer@shop.test.")


if __name__ == "__main__":
    run()
