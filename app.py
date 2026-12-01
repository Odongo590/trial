"""CityMart - city foodstuff & grocery ordering app (Flask + SQLite)."""
import os, sqlite3, secrets
from functools import wraps
from flask import (Flask, g, render_template, request, redirect, url_for,
                   session, flash, abort)
from werkzeug.security import generate_password_hash, check_password_hash

DB = os.environ.get("DB_PATH", "citymart.db")
CURRENCY = os.environ.get("CURRENCY", "$")
FREE_OVER = float(os.environ.get("FREE_DELIVERY_OVER", 50))
ZONES = {"Central": 2.0, "North": 3.5, "South": 3.5, "East": 4.0, "West": 4.0}
SLOTS = ["08:00-10:00", "10:00-12:00", "14:00-16:00", "16:00-18:00", "18:00-20:00"]
PAYMENTS = ["Cash on delivery", "Mobile money", "Card on delivery"]
STATUSES = ["Placed", "Packing", "Out for delivery", "Delivered", "Cancelled"]

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE,
  phone TEXT, pw TEXT, is_admin INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT, category TEXT,
  unit TEXT, price REAL, stock INTEGER);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, user_id INTEGER, created TEXT DEFAULT CURRENT_TIMESTAMP,
  status TEXT DEFAULT 'Placed', zone TEXT, address TEXT, phone TEXT, slot TEXT, payment TEXT,
  subtotal REAL, delivery REAL, total REAL, note TEXT);
CREATE TABLE IF NOT EXISTS order_items(id INTEGER PRIMARY KEY, order_id INTEGER, product_id INTEGER,
  name TEXT, unit TEXT, price REAL, qty INTEGER);
"""
SEED = [
 ("Tomatoes", "Fresh produce", "kg", 2.2, 80), ("Onions", "Fresh produce", "kg", 1.6, 100),
 ("Spinach", "Fresh produce", "bunch", 0.6, 60), ("Bananas", "Fresh produce", "kg", 1.4, 70),
 ("Potatoes", "Fresh produce", "kg", 1.3, 120), ("Whole milk", "Dairy & eggs", "1 L", 1.2, 90),
 ("Eggs (tray)", "Dairy & eggs", "30 pcs", 5.5, 40), ("Butter", "Dairy & eggs", "250 g", 3.1, 35),
 ("Maize flour", "Grains & staples", "2 kg", 2.4, 150), ("Long-grain rice", "Grains & staples", "2 kg", 4.2, 90),
 ("Dry beans", "Grains & staples", "1 kg", 2.8, 80), ("Cooking oil", "Grains & staples", "1 L", 3.6, 60),
 ("Beef", "Meat & fish", "kg", 7.5, 30), ("Chicken", "Meat & fish", "kg", 6.2, 40),
 ("Tilapia", "Meat & fish", "kg", 6.8, 25), ("Bread loaf", "Bakery", "400 g", 1.0, 50),
 ("Tea leaves", "Pantry", "250 g", 2.0, 70), ("Sugar", "Pantry", "1 kg", 1.7, 100),
 ("Bottled water", "Drinks", "5 L", 1.5, 100), ("Orange juice", "Drinks", "1 L", 2.6, 45),
]

# ---------- db helpers ----------
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d: d.close()

def init_db():
    c = sqlite3.connect(DB)
    c.executescript(SCHEMA)
    if not c.execute("SELECT 1 FROM products").fetchone():
        c.executemany("INSERT INTO products(name,category,unit,price,stock) VALUES(?,?,?,?,?)", SEED)
    if not c.execute("SELECT 1 FROM users WHERE is_admin=1").fetchone():
        c.execute("INSERT INTO users(name,email,phone,pw,is_admin) VALUES(?,?,?,?,1)",
                  ("Admin", "admin@citymart.local", "", generate_password_hash("admin123")))
    c.commit(); c.close()

# ---------- auth / csrf / helpers ----------
def current_user():
    uid = session.get("uid")
    return db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone() if uid else None

def login_required(admin=False):
    def deco(f):
        @wraps(f)
        def w(*a, **k):
            u = current_user()
            if not u:
                flash("Please log in first.", "warn")
                return redirect(url_for("login", next=request.path))
            if admin and not u["is_admin"]: abort(403)
            return f(*a, **k)
        return w
    return deco

@app.before_request
def csrf_protect():
    if request.method == "POST":
        if request.form.get("_csrf") != session.get("_csrf"): abort(400, "Bad CSRF token")

@app.context_processor
def inject():
    session.setdefault("_csrf", secrets.token_hex(16))
    n = sum(session.get("cart", {}).values())
    return dict(csrf=session["_csrf"], user=current_user(), cart_count=n, cur=CURRENCY,
                statuses=STATUSES)

@app.template_filter("money")
def money(v): return f"{CURRENCY}{v:,.2f}"

def cart_lines():
    cart, lines = session.get("cart", {}), []
    for pid, qty in cart.items():
        p = db().execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if p: lines.append(dict(p=p, qty=qty, total=p["price"] * qty))
    return lines

def delivery_fee(sub, zone):
    return 0.0 if sub >= FREE_OVER or not sub else ZONES.get(zone, 4.0)

# ---------- shop ----------
@app.route("/")
def shop():
    q, cat = request.args.get("q", "").strip(), request.args.get("cat", "")
    sql, args = "SELECT * FROM products WHERE 1=1", []
    if q: sql += " AND name LIKE ?"; args.append(f"%{q}%")
    if cat: sql += " AND category=?"; args.append(cat)
    products = db().execute(sql + " ORDER BY category, name", args).fetchall()
    cats = [r[0] for r in db().execute("SELECT DISTINCT category FROM products ORDER BY 1")]
    return render_template("shop.html", products=products, cats=cats, q=q, cat=cat)

@app.post("/cart/add/<int:pid>")
def cart_add(pid):
    p = db().execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone() or abort(404)
    cart = session.setdefault("cart", {})
    new = cart.get(str(pid), 0) + max(1, int(request.form.get("qty", 1)))
    if new > p["stock"]:
        flash(f"Only {p['stock']} {p['name']} in stock.", "warn"); new = p["stock"]
    if new > 0: cart[str(pid)] = new
    session.modified = True
    flash(f"{p['name']} added to your basket.", "ok")
    return redirect(request.referrer or url_for("shop"))

@app.route("/cart", methods=["GET", "POST"])
def cart():
    if request.method == "POST":
        cart = session.setdefault("cart", {})
        for key, val in request.form.items():
            if key.startswith("q_"):
                pid, qty = key[2:], int(val or 0)
                p = db().execute("SELECT stock FROM products WHERE id=?", (pid,)).fetchone()
                if qty <= 0 or not p: cart.pop(pid, None)
                else: cart[pid] = min(qty, p["stock"])
        session.modified = True
        return redirect(url_for("cart"))
    lines = cart_lines()
    sub = sum(l["total"] for l in lines)
    return render_template("cart.html", lines=lines, sub=sub, free_over=FREE_OVER)

@app.route("/checkout", methods=["GET", "POST"])
@login_required()
def checkout():
    lines = cart_lines()
    if not lines:
        flash("Your basket is empty.", "warn"); return redirect(url_for("shop"))
    sub = sum(l["total"] for l in lines)
    if request.method == "POST":
        f = request.form
        zone, slot, pay = f.get("zone"), f.get("slot"), f.get("payment")
        addr, phone = f.get("address", "").strip(), f.get("phone", "").strip()
        if zone not in ZONES or slot not in SLOTS or pay not in PAYMENTS or not addr or not phone:
            flash("Please complete all delivery details.", "warn")
        else:
            d = db(); fee = delivery_fee(sub, zone)
            try:
                cur = d.execute("INSERT INTO orders(user_id,zone,address,phone,slot,payment,subtotal,delivery,total,note)"
                                " VALUES(?,?,?,?,?,?,?,?,?,?)",
                                (session["uid"], zone, addr, phone, slot, pay, sub, fee, sub + fee, f.get("note", "")))
                oid = cur.lastrowid
                for l in lines:
                    p = l["p"]
                    r = d.execute("UPDATE products SET stock=stock-? WHERE id=? AND stock>=?", (l["qty"], p["id"], l["qty"]))
                    if r.rowcount == 0: raise ValueError(f"{p['name']} just ran low on stock.")
                    d.execute("INSERT INTO order_items(order_id,product_id,name,unit,price,qty) VALUES(?,?,?,?,?,?)",
                              (oid, p["id"], p["name"], p["unit"], p["price"], l["qty"]))
                d.commit(); session.pop("cart", None)
                flash("Order placed. We're packing it soon.", "ok")
                return redirect(url_for("order_detail", oid=oid))
            except ValueError as e:
                d.rollback(); flash(str(e) + " Adjust your basket.", "warn")
                return redirect(url_for("cart"))
    return render_template("checkout.html", lines=lines, sub=sub, zones=ZONES, slots=SLOTS,
                           payments=PAYMENTS, free_over=FREE_OVER)

@app.route("/orders")
@login_required()
def orders():
    rows = db().execute("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC", (session["uid"],)).fetchall()
    return render_template("orders.html", orders=rows)

@app.route("/orders/<int:oid>")
@login_required()
def order_detail(oid):
    o = db().execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone() or abort(404)
    if o["user_id"] != session["uid"] and not current_user()["is_admin"]: abort(403)
    items = db().execute("SELECT * FROM order_items WHERE order_id=?", (oid,)).fetchall()
    return render_template("order.html", o=o, items=items)

@app.post("/orders/<int:oid>/cancel")
@login_required()
def order_cancel(oid):
    d = db()
    o = d.execute("SELECT * FROM orders WHERE id=? AND user_id=?", (oid, session["uid"])).fetchone() or abort(404)
    if o["status"] == "Placed":
        restock(oid); d.execute("UPDATE orders SET status='Cancelled' WHERE id=?", (oid,)); d.commit()
        flash("Order cancelled.", "ok")
    else:
        flash("Only orders that haven't started packing can be cancelled.", "warn")
    return redirect(url_for("order_detail", oid=oid))

def restock(oid):
    for it in db().execute("SELECT * FROM order_items WHERE order_id=?", (oid,)):
        db().execute("UPDATE products SET stock=stock+? WHERE id=?", (it["qty"], it["product_id"]))

# ---------- accounts ----------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = request.form
        if len(f.get("password", "")) < 6 or not f.get("email") or not f.get("name"):
            flash("Name, email and a 6+ character password are required.", "warn")
        else:
            try:
                c = db().execute("INSERT INTO users(name,email,phone,pw) VALUES(?,?,?,?)",
                                 (f["name"], f["email"].lower(), f.get("phone", ""), generate_password_hash(f["password"])))
                db().commit(); session["uid"] = c.lastrowid
                return redirect(url_for("shop"))
            except sqlite3.IntegrityError:
                flash("That email is already registered. Try logging in.", "warn")
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = db().execute("SELECT * FROM users WHERE email=?", (request.form.get("email", "").lower(),)).fetchone()
        if u and check_password_hash(u["pw"], request.form.get("password", "")):
            session["uid"] = u["id"]
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/") else url_for("shop"))
        flash("Email or password is incorrect.", "warn")
    return render_template("auth.html", mode="login")

@app.post("/logout")
def logout():
    session.pop("uid", None); return redirect(url_for("shop"))

# ---------- admin ----------
@app.route("/admin")
@login_required(admin=True)
def admin():
    d = db()
    return render_template("admin.html",
        products=d.execute("SELECT * FROM products ORDER BY category,name").fetchall(),
        orders=d.execute("SELECT o.*,u.name AS cname FROM orders o JOIN users u ON u.id=o.user_id ORDER BY o.id DESC LIMIT 50").fetchall(),
        revenue=d.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE status!='Cancelled'").fetchone()[0])

@app.post("/admin/product")
@login_required(admin=True)
def admin_product():
    f, d = request.form, db()
    vals = (f["name"], f["category"], f["unit"], float(f["price"]), int(f["stock"]))
    if f.get("id"):
        d.execute("UPDATE products SET name=?,category=?,unit=?,price=?,stock=? WHERE id=?", vals + (f["id"],))
    else:
        d.execute("INSERT INTO products(name,category,unit,price,stock) VALUES(?,?,?,?,?)", vals)
    d.commit(); flash("Product saved.", "ok")
    return redirect(url_for("admin"))

@app.post("/admin/order/<int:oid>")
@login_required(admin=True)
def admin_order(oid):
    status, d = request.form.get("status"), db()
    o = d.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone() or abort(404)
    if status in STATUSES and status != o["status"]:
        if status == "Cancelled" and o["status"] != "Cancelled": restock(oid)
        d.execute("UPDATE orders SET status=? WHERE id=?", (status, oid)); d.commit()
        flash(f"Order #{oid} is now {status}.", "ok")
    return redirect(url_for("admin"))

init_db()
if __name__ == "__main__":
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", 5000)),
            debug=os.environ.get("DEBUG") == "1")
