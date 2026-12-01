# CityMart – City Foodstuff & Grocery Ordering App

A complete grocery-delivery web app built with **Python, Flask and SQLite**. No external services needed.

## Features
**Customers**
- Browse, search and filter products by category (20 starter items included)
- Basket with live stock limits and quantity editing
- Registration/login (hashed passwords), checkout with delivery zone, time slot and payment method
- Delivery fee by zone, free above a threshold
- Order history, order tracking and self-service cancellation (while status is *Placed*)

**Admin** (`/admin`)
- Add and edit products, prices and stock
- Update order status (Placed → Packing → Out for delivery → Delivered, or Cancelled)
- Cancelling restores stock automatically; revenue summary

**Safety & quality:** CSRF protection on every form, atomic stock checks at checkout (no overselling), responsive layout, dark mode, keyboard focus styles.

## Project structure
```
citymart/
├── app.py            # routes, database, business logic
├── requirements.txt
├── static/style.css
└── templates/        # base, shop, cart, checkout, orders, order, auth, admin
```

## How to run
Requires Python 3.9+.

```bash
cd citymart
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Open **http://127.0.0.1:5000**. The SQLite file `citymart.db` and sample products are created on first start.

**Admin login:** `admin@citymart.local` / `admin123` — change this immediately (see below).

## Configuration (environment variables)
| Variable | Default | Purpose |
|---|---|---|
| `SECRET_KEY` | dev value | **Set a long random value in production** |
| `CURRENCY` | `$` | Currency symbol, e.g. `KES ` |
| `FREE_DELIVERY_OVER` | `50` | Subtotal for free delivery |
| `DB_PATH` | `citymart.db` | Database file location |
| `HOST` / `PORT` | `127.0.0.1` / `5000` | Bind address (use `0.0.0.0` for LAN) |
| `DEBUG` | off | `1` enables auto-reload |

Example: `SECRET_KEY=$(python -c "import secrets;print(secrets.token_hex(32))") CURRENCY="KES " python app.py`

Delivery zones, fees, time slots and payment methods are constants at the top of `app.py`; edit them for your city.

## Changing the admin password
```bash
python - <<'PY'
import sqlite3
from werkzeug.security import generate_password_hash
c = sqlite3.connect("citymart.db")
c.execute("UPDATE users SET pw=? WHERE email='admin@citymart.local'", (generate_password_hash("NEW-STRONG-PASSWORD"),))
c.commit()
PY
```
To reset everything, stop the app and delete `citymart.db`.

## Production deployment
```bash
pip install gunicorn
SECRET_KEY=... gunicorn -w 3 -b 0.0.0.0:8000 app:app
```
Put it behind HTTPS (nginx/Caddy). For production scale, consider PostgreSQL.

## Notes & next steps
- "Mobile money" and "Card on delivery" are recorded as payment choices; no real payment gateway is integrated. Add M-Pesa/Stripe in `checkout()`.
- Ideas: product images, coupons, rider assignment, email/SMS notifications, multi-vendor shops.
