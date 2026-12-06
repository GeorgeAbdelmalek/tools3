# SwiftShip - package tracking system

Business owners hand packages to couriers; customers create and follow orders, couriers
accept and update them, admins manage everything.

| Part | Stack |
|---|---|
| `backend/`  | Python, Flask, JWT cookie auth, PostgreSQL (SQLite for quick local dev) |
| `frontend/` | React + Vite |
| `database/` | PostgreSQL image + schema |
| `compose.yaml` | runs the 3 containers with Podman |

## Features (Phase 1)

| # | Feature | Role |
|---|---|---|
| 1 | Registration | user |
| 2 | Login | user |
| 3 / 4 | Create order (page + API) | user |
| 5 | My Orders | user |
| 6 | Order Details (+ cancel pending order) | user |
| 7 | Assigned Orders (accept / decline) | courier |
| 8 | Update Order Status (`picked_up` -> `in_transit` -> `delivered`) | courier |
| 9 | Manage Orders (table, change status, delete) | admin |
| 10 | Assign Orders to Courier (assign / reassign / remove) | admin |

Order life-cycle: `pending -> accepted -> picked_up -> in_transit -> delivered`
(a customer can cancel while `pending`; an admin can set any status).
Every status change is stored in `order_status_history`.

Roles live in `users.role` (`user` default, `courier`, `admin`). Registration always creates a
`user`; couriers and admins are created with `seed_demo.py`.

## Run locally without containers (SQLite)

```bash
cd backend
python3 -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
python seed_demo.py          # demo users + 3 orders
python app.py                # http://127.0.0.1:5000
# new terminal
cd frontend && npm install && npm run dev            # http://localhost:5173
```

Demo accounts

| Role | Email | Password |
|---|---|---|
| Courier  | courier@swiftship.com  | Courier@123  |
| Customer | customer@swiftship.com | Customer@123 |
| Admin    | admin@swiftship.com    | Admin@123    |

Helpers: `python seed_demo.py assign ORDER_ID courier@swiftship.com`,
`python seed_demo.py make-courier EMAIL`, `python seed_demo.py make-admin EMAIL`.

Tests: `cd backend && python -m unittest test_courier -v`
(set `DB_HOST`, `DB_USER`, `DB_NAME`, `DB_PASSWORD` to run them against PostgreSQL).

## API

Import `postman/swiftship.postman_collection.json` into Postman (log in first; the cookie is kept automatically).

| Method | Endpoint | Role |
|---|---|---|
| POST | `/api/auth/register`, `/api/auth/login`, `/api/auth/logout` | public |
| GET | `/api/auth/me` | any |
| POST / GET | `/api/orders` | user |
| GET | `/api/orders/<id>` | user |
| POST | `/api/orders/<id>/cancel` | user |
| GET | `/api/courier/<courier_id>/orders` | courier (own) / admin |
| GET | `/api/courier/orders/<id>` | courier |
| POST | `/api/courier/orders/<id>/accept`, `/decline` | courier |
| PATCH | `/api/courier/orders/<id>/status` | courier |
| GET | `/api/admin/orders` | admin |
| PATCH / DELETE | `/api/admin/orders/<id>/status`, `/api/admin/orders/<id>` | admin |
| GET | `/api/admin/couriers` | admin |
| PUT / DELETE | `/api/admin/orders/<id>/courier` | admin |

Errors: `401` not logged in, `403` wrong role, `404` not found / not yours, `400` invalid input
(with a `details` object per field), `409` action not allowed in the order's current state.

Containers (Phase 2): see [PHASE2.md](PHASE2.md).
