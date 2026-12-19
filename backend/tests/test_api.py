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
