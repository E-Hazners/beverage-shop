from datetime import date, datetime, timedelta

import pytest

from .conftest import auth


def test_register_and_login(client):
    r = client.post("/auth/register", json={"email": "a@b.co", "password": "password123", "full_name": "A", "birth_date": "1990-01-01"})
    assert r.status_code == 201
    assert client.post("/auth/register", json={"email": "a@b.co", "password": "password123", "full_name": "A"}).status_code == 409
    r = client.post("/auth/login", json={"email": "a@b.co", "password": "password123"})
    assert r.status_code == 200 and r.json()["role"] == "customer"
    assert client.post("/auth/login", json={"email": "a@b.co", "password": "wrong"}).status_code == 401


def test_catalogue_search_and_filter(client, world):
    assert len(client.get("/products").json()) == 2
    assert [p["name"] for p in client.get("/products", params={"alcoholic": True}).json()] == ["Beer"]
    assert [p["name"] for p in client.get("/products", params={"q": "wat"}).json()] == ["Water"]
    assert client.get("/products", params={"sort": "-price"}).json()[0]["name"] == "Beer"


def test_only_admin_manages_products(client, world):
    body = {"name": "Cola", "price": 1.5, "stock": 5, "category_id": world["water"].category_id}
    assert client.post("/products", json=body).status_code == 401
    assert client.post("/products", json=body, headers=auth(world["adult"])).status_code == 403
    assert client.post("/products", json=body, headers=auth(world["admin"])).status_code == 201


def test_order_flow_end_to_end(client, world):
    h = auth(world["adult"])
    assert client.post("/cart", json={"product_id": world["water"].id, "quantity": 2}, headers=h).status_code == 200
    r = client.post("/orders", json={"slot_id": world["slot"].id, "address": "Brivibas 1, Riga"}, headers=h)
    assert r.status_code == 201
    oid = r.json()["id"]
    a = auth(world["admin"])
    assert client.patch(f"/orders/{oid}/status", json={"status": "delivered"}, headers=a).status_code == 400
    assert client.patch(f"/orders/{oid}/status", json={"status": "confirmed"}, headers=a).status_code == 200
    assert client.post(f"/orders/{oid}/assign", json={"courier_id": world["courier"].id}, headers=a).status_code == 200
    c = auth(world["courier"])
    assert client.patch(f"/orders/{oid}/status", json={"status": "out_for_delivery"}, headers=c).status_code == 200
    assert client.patch(f"/orders/{oid}/status", json={"status": "delivered"}, headers=c).json()["status"] == "delivered"
    assert client.get("/orders", headers=h).json()[0]["status"] == "delivered"


def test_minor_alcohol_blocked_via_api(client, world):
    h = auth(world["minor"])
    client.post("/cart", json={"product_id": world["beer"].id, "quantity": 1}, headers=h)
    r = client.post("/orders", json={"slot_id": world["slot"].id, "address": "Brivibas 1, Riga"}, headers=h)
    assert r.status_code == 400


def test_couriers_list_admin_only(client, world):
    assert client.get("/couriers", headers=auth(world["adult"])).status_code == 403
    r = client.get("/couriers", headers=auth(world["admin"]))
    assert r.status_code == 200 and r.json()[0]["email"] == "courier@t.test"


def test_courier_cannot_touch_foreign_order(client, world):
    h = auth(world["adult"])
    client.post("/cart", json={"product_id": world["water"].id, "quantity": 1}, headers=h)
    oid = client.post("/orders", json={"slot_id": world["slot"].id, "address": "Brivibas 1, Riga"}, headers=h).json()["id"]
    r = client.patch(f"/orders/{oid}/status", json={"status": "delivered"}, headers=auth(world["courier"]))
    assert r.status_code == 403


def test_cart_requires_login_and_stock(client, world):
    assert client.post("/cart", json={"product_id": world["water"].id}).status_code == 401
    r = client.post("/cart", json={"product_id": world["water"].id, "quantity": 99}, headers=auth(world["adult"]))
    assert r.status_code == 400


def test_product_validation(client, world):
    bad = {"name": "X", "price": -1, "stock": 1, "category_id": world["water"].category_id}
    assert client.post("/products", json=bad, headers=auth(world["admin"])).status_code == 422


ACCOUNT = {"email": "new@t.test", "password": "password123", "full_name": "New User", "birth_date": "1990-01-01"}


@pytest.mark.parametrize("change, message", [
    ({"email": "admin"}, "full email address"),
    ({"password": "short"}, "at least 8 characters"),
    ({"full_name": "  "}, "full name"),
    ({"birth_date": str(date.today() + timedelta(days=2))}, "date of birth"),
])
def test_registration_errors_are_readable(client, change, message):
    r = client.post("/auth/register", json=ACCOUNT | change)
    assert r.status_code == 422
    assert message in r.json()["detail"]  # a sentence, not a list of objects


def test_email_is_case_insensitive(client):
    assert client.post("/auth/register", json=ACCOUNT | {"email": " New@T.test "}).status_code == 201
    assert client.post("/auth/register", json=ACCOUNT).status_code == 409
    assert client.post("/auth/login", json={"email": "NEW@t.test", "password": "password123"}).status_code == 200


def test_registration_cannot_choose_a_role(client):
    assert client.post("/auth/register", json=ACCOUNT | {"role": "admin"}).json()["role"] == "customer"


def test_profile_and_password(client, world):
    h = auth(world["minor"])
    body = {"full_name": "Minor", "phone": "+371 20000000", "address": "Brivibas 1, Riga"}
    assert client.put("/me", json=body, headers=h).json()["phone"] == "+371 20000000"
    assert client.put("/me", json=body | {"birth_date": "1990-01-01"}, headers=h).status_code == 400  # no faking the age
    change = {"current_password": "wrong", "new_password": "newpassword1"}
    assert client.put("/me/password", json=change, headers=h).status_code == 400
    assert client.put("/me/password", json=change | {"current_password": "password123"}, headers=h).status_code == 204
    assert client.post("/auth/login", json={"email": "minor@t.test", "password": "newpassword1"}).status_code == 200


def test_only_admin_creates_staff(client, world):
    body = {"email": "c2@t.test", "password": "password123", "full_name": "Second Courier", "role": "courier"}
    assert client.post("/users", json=body, headers=auth(world["adult"])).status_code == 403
    assert client.post("/users", json=body, headers=auth(world["admin"])).json()["role"] == "courier"
    assert len(client.get("/couriers", headers=auth(world["admin"])).json()) == 2


def test_cart_quantity_and_guest_cart_merge(client, world):
    h, water = auth(world["adult"]), world["water"].id
    client.post("/cart", json={"product_id": water, "quantity": 2}, headers=h)
    assert client.put(f"/cart/{water}", json={"quantity": 5}, headers=h).json()["quantity"] == 5
    assert client.put(f"/cart/{water}", json={"quantity": 11}, headers=h).status_code == 400
    r = client.post("/cart/merge", json=[{"product_id": water, "quantity": 8}, {"product_id": 999}], headers=h).json()
    assert r == {"added": 1, "skipped": ["Water"]}  # 5 of the 8 fit into the stock of 10
    assert client.get("/cart", headers=h).json()[0]["quantity"] == 10


def _checkout(client, world, **extra):
    h = auth(world["adult"])
    client.post("/cart", json={"product_id": world["water"].id, "quantity": 2}, headers=h)
    return client.post("/orders", json={"slot_id": world["slot"].id, "address": "Brivibas 1, Riga"} | extra, headers=h)


def test_checkout_uses_zone_and_payment(client, world):
    order = _checkout(client, world, zone="outside", payment_method="card").json()
    assert (order["delivery_fee"], order["total"], order["payment_status"]) == (6.99, 8.99, "paid")
    assert order["items"][0]["product_name"] == "Water"


def test_cancel_and_reorder_own_order_only(client, world):
    oid = _checkout(client, world).json()["id"]
    assert client.post(f"/orders/{oid}/cancel", headers=auth(world["minor"])).status_code == 404
    assert client.post(f"/orders/{oid}/cancel", headers=auth(world["adult"])).json()["status"] == "cancelled"
    assert client.post(f"/orders/{oid}/reorder", headers=auth(world["adult"])).json() == {"added": 1, "skipped": []}


def test_deleted_product_stays_in_old_orders(client, world):
    _checkout(client, world)
    water = world["water"].id
    assert client.delete(f"/products/{water}", headers=auth(world["admin"])).status_code == 204
    assert client.get(f"/products/{water}").status_code == 404
    assert client.get("/orders", headers=auth(world["adult"])).json()[0]["items"][0]["product_name"] == "Water"


def test_duplicate_category_rejected(client, world):
    assert client.post("/categories", json={"name": "misc"}, headers=auth(world["admin"])).status_code == 409


def test_slot_validation(client, world):
    start = (datetime.now() + timedelta(days=20)).replace(microsecond=0)

    def create(begin, end, capacity=5):
        body = {"starts_at": begin.isoformat(), "ends_at": end.isoformat(), "capacity": capacity}
        return client.post("/slots", json=body, headers=auth(world["admin"])).status_code

    assert create(start, start - timedelta(hours=1)) == 422
    assert create(start - timedelta(days=40), start) == 422
    assert create(start, start + timedelta(hours=2), capacity=0) == 422
    assert create(start, start + timedelta(hours=2)) == 201
    assert create(start, start + timedelta(hours=3)) == 409


def test_favourites(client, world):
    h, water = auth(world["adult"]), world["water"].id
    for _ in range(2):  # adding twice is harmless
        assert client.put(f"/favourites/{water}", headers=h).status_code == 204
    assert [p["name"] for p in client.get("/favourites", headers=h).json()] == ["Water"]
    client.delete(f"/favourites/{water}", headers=h)
    assert client.get("/favourites", headers=h).json() == []


def test_review_shows_only_first_name(client, world):
    world["adult"].full_name = "Anna Berzina"
    oid = _checkout(client, world).json()["id"]
    a, c, water = auth(world["admin"]), auth(world["courier"]), world["water"].id
    client.patch(f"/orders/{oid}/status", json={"status": "confirmed"}, headers=a)
    client.post(f"/orders/{oid}/assign", json={"courier_id": world["courier"].id}, headers=a)
    for status in ("out_for_delivery", "delivered"):
        client.patch(f"/orders/{oid}/status", json={"status": status}, headers=c)
    review = client.put(f"/products/{water}/reviews", json={"rating": 5, "comment": "Nice"}, headers=auth(world["adult"]))
    assert review.json()["author"] == "Anna"
    assert client.get(f"/products/{water}/reviews").json()[0]["comment"] == "Nice"


def test_statistics_admin_only(client, world):
    assert client.get("/stats", headers=auth(world["courier"])).status_code == 403
    assert client.get("/stats", headers=auth(world["admin"])).json()["low_stock"][0]["stock"] == 10
