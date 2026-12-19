# AllCash: beverage sales and delivery system

TSI group project (module UFCE4X-18-3). A web shop for beverages with home delivery in Riga: FastAPI backend (Python, OOP), React and TypeScript frontend, SQLite database.

## Start

You need Python 3.11+ and Node.js 20.19+ or 22.12+.

**Windows:** double-click `start.bat`. It installs everything, adds demo data and opens the shop.

**Any system, by hand:** in one terminal

```
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS and Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m app.seed
uvicorn app.main:app
```

and in a second one

```
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The API documentation is at http://localhost:8000/docs.

## Demo accounts

| Role | Email | Password |
|---|---|---|
| Customer | customer@shop.test | customer12345 |
| Administrator | admin@shop.test | admin12345 |
| Courier | courier@shop.test | courier12345 |

They are only for the local demo. To start again with fresh data, stop the backend, delete `backend/allcash.db` and run the seed command again.

## What it does

- **Visitors:** catalogue with search, categories and sorting, product pages with reviews, a cart that is kept after logging in.
- **Customers:** checkout with delivery zone, time slot and simulated payment; order tracking, cancelling and reordering; favourites, reviews, profile.
- **Administrators:** dashboard, order processing and courier assignment, products and categories, delivery slots, staff accounts.
- **Couriers:** their own deliveries, customer contact, cash to collect.
- **Rules:** alcohol only for customers aged 18 or over and only in delivery slots within trade hours (10:00-20:00, Sundays until 18:00) and at least 6 hours after ordering; delivery costs €2.99, €3.99 or €6.99 by zone and is free from €50.

## Structure

- `backend/app/models.py`: domain classes. `services.py`: business rules. `schemas.py`: input validation. `routers/`: REST API.
- `frontend/src/`: `shop.tsx`, `account.tsx`, `admin.tsx` and `courier.tsx` are the pages; `ui.tsx` has shared components.

## Tests

```
cd backend
python -m pytest
```

## Settings

Optional environment variables: `DATABASE_URL`, `JWT_SECRET` (otherwise a random one is created in `backend/.jwt_secret`), `API_TARGET` for the address the frontend dev server uses to reach the backend.

## Use of AI

Claude (Anthropic) was used to add code to this GitHub repository and to help test the code.
