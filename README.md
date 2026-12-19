# Beverage Sales and Delivery System (TSI Group Project, topic 16)

Web application: FastAPI backend (Python, OOP) + React/TypeScript frontend + SQLite.

## Run the backend
```
cd backend
pip install -r requirements.txt
python -m app.seed            # demo data (admin@shop.test / admin12345, courier@shop.test / courier12345, customer@shop.test / customer12345)
uvicorn app.main:app --reload # API docs: http://localhost:8000/docs
python -m pytest              # 25 tests
```
## Run the frontend
```
cd frontend
npm install
npm run dev                   # http://localhost:5173
```
## Structure
- `backend/app/models.py` domain classes; `services.py` business rules (age check, Strategy for delivery fee, order status transitions, cart, checkout); `main.py` REST API.
- Implemented: catalogue with search/filter/sort, auth (JWT, roles), cart, checkout with 18+ check, alcohol trade hours (Latvia) and delivery slots, automatic delivery fee (Strategy pattern), order status flow, courier assignment.
- Frontend views: customer (catalogue, cart, order history), administrator (orders, inventory, delivery slots), courier (assigned deliveries).
