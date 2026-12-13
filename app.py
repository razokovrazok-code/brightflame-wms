"""BrightFlame WMS Lite — лёгкая система управления складом (Flask + SQLite)."""
import os
import re
import secrets
import sqlite3
from datetime import date, datetime, timedelta

import click
from flask import (Flask, abort, flash, g, has_request_context, redirect,
                   render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("WMS_DB", os.path.join(BASE_DIR, "database.db"))
MAX_QTY = 1_000_000


def load_secret_key():
    """SECRET_KEY из переменной окружения или из файла (создаётся один раз)."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = os.path.join(BASE_DIR, ".secret_key")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(secrets.token_hex(32))
    with open(path, encoding="utf-8") as f:
        return f.read().strip()


app = Flask(__name__)
app.config.update(
    SECRET_KEY=load_secret_key(),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("HTTPS") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
)

OP_TYPES = {"in": "Приёмка", "out": "Отгрузка", "move": "Перемещение"}
OP_DONE = {"in": "Приёмка проведена", "out": "Отгрузка проведена", "move": "Перемещение проведено"}
OP_PAGES = {"inbound": "in", "outbound": "out", "transfer": "move"}
NAV = [
    ("dashboard", "Дашборд", "grid"),
    ("products", "Товары", "box"),
    ("inbound", "Приёмка", "in"),
    ("outbound", "Отгрузка", "out"),
    ("transfer", "Перемещение", "move"),
    ("inventory", "Остатки", "layers"),
    ("locations", "Ячейки", "pin"),
    ("history", "История", "clock"),
]
TITLES = {key: label for key, label, _ in NAV}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE TABLE IF NOT EXISTS products (
    id         INTEGER PRIMARY KEY,
    sku        TEXT NOT NULL UNIQUE,
    name       TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE TABLE IF NOT EXISTS locations (
    id   INTEGER PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS inventory (
    id          INTEGER PRIMARY KEY,
    product_id  INTEGER NOT NULL REFERENCES products(id),
    location_id INTEGER NOT NULL REFERENCES locations(id),
    qty         INTEGER NOT NULL CHECK (qty >= 0),
    UNIQUE (product_id, location_id)
);
CREATE TABLE IF NOT EXISTS operations (
    id               INTEGER PRIMARY KEY,
    type             TEXT NOT NULL CHECK (type IN ('in', 'out', 'move')),
    product_id       INTEGER NOT NULL REFERENCES products(id),
    qty              INTEGER NOT NULL CHECK (qty > 0),
    from_location_id INTEGER REFERENCES locations(id),
    to_location_id   INTEGER REFERENCES locations(id),
    user_id          INTEGER REFERENCES users(id),
    created_at       TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CHECK (from_location_id IS NOT to_location_id)
);
CREATE INDEX IF NOT EXISTS idx_operations_created ON operations(created_at);
"""

DEMO_PRODUCTS = [
    ("BF-1001", "Ноутбук Lenovo IdeaPad 3"), ("BF-1002", "Монитор Samsung 24\""),
    ("BF-1003", "Клавиатура Logitech K120"), ("BF-1004", "Мышь Logitech M185"),
    ("BF-1005", "Кабель HDMI 2 м"), ("BF-1006", "Роутер TP-Link Archer C6"),
    ("BF-1007", "Наушники JBL Tune 510"), ("BF-1008", "Флешка Kingston 64 ГБ"),
    ("BF-1009", "Сетевой фильтр 5 розеток"), ("BF-1010", "Веб-камера Logitech C270"),
]
DEMO_LOCATIONS = [
    ("A-01-01", "Стеллаж A, полка 1"), ("A-01-02", "Стеллаж A, полка 2"),
    ("A-02-01", "Стеллаж A, секция 2"), ("B-01-01", "Стеллаж B, полка 1"),
    ("B-01-02", "Стеллаж B, полка 2"),
]


# ---------- База данных ----------

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    return cur.fetchone() if one else cur.fetchall()


def init_db():
    db = get_db()
    db.executescript(SCHEMA)
    if not query("SELECT 1 FROM products LIMIT 1", one=True):
        seed_demo()


def seed_demo():
    """10 товаров, 5 ячеек и операции за последние 7 дней."""
    with get_db() as db:
        db.executemany("INSERT INTO products (sku, name) VALUES (?, ?)", DEMO_PRODUCTS)
        db.executemany("INSERT INTO locations (code, note) VALUES (?, ?)", DEMO_LOCATIONS)
    now = datetime.now().replace(minute=0, second=0, microsecond=0)
    for i in range(10):
        stock_op("in", i + 1, 40 + i * 5, dst=i % 5 + 1, at=now - timedelta(days=6 - i % 7, hours=i))
    for i in range(0, 10, 2):
        stock_op("out", i + 1, 5 + i, src=i % 5 + 1, at=now - timedelta(days=i // 2 % 4))
    for i in (1, 4, 7):
        stock_op("move", i + 1, 10, src=i % 5 + 1, dst=(i + 1) % 5 + 1, at=now - timedelta(days=1, hours=i))


# ---------- Единая складская операция ----------

def stock_op(kind, product_id, qty, src=None, dst=None, at=None):
    """Приёмка (in), отгрузка (out) или перемещение (move) в одной транзакции.
    При любой ошибке ничего не меняется и выбрасывается ValueError с понятным текстом."""
    if kind not in OP_TYPES:
        raise ValueError("Неизвестный тип операции")
    src = None if kind == "in" else src
    dst = None if kind == "out" else dst
    if not product_id:
        raise ValueError("Выберите товар")
    if not qty or qty <= 0 or qty > MAX_QTY:
        raise ValueError("Количество должно быть целым числом больше нуля")
    if kind != "in" and not src:
        raise ValueError("Выберите исходную ячейку")
    if kind != "out" and not dst:
        raise ValueError("Выберите ячейку")
    if src and src == dst:
        raise ValueError("Исходная и целевая ячейки не должны совпадать")
    user_id = session.get("user_id") if has_request_context() else None
    db = get_db()
    try:
        with db:  # транзакция: commit при успехе, rollback при ошибке
            if not query("SELECT 1 FROM products WHERE id = ?", (product_id,), one=True):
                raise ValueError("Товар не найден")
            if src:
                cur = db.execute(
                    "UPDATE inventory SET qty = qty - ? "
                    "WHERE product_id = ? AND location_id = ? AND qty >= ?",
                    (qty, product_id, src, qty))
                if cur.rowcount == 0:
                    row = query("SELECT qty FROM inventory WHERE product_id = ? AND location_id = ?",
                                (product_id, src), one=True)
                    raise ValueError(f"Недостаточно товара в ячейке: доступно {row['qty'] if row else 0} шт.")
                db.execute("DELETE FROM inventory WHERE qty = 0")
            if dst:
                db.execute(
                    "INSERT INTO inventory (product_id, location_id, qty) VALUES (?, ?, ?) "
                    "ON CONFLICT (product_id, location_id) DO UPDATE SET qty = qty + excluded.qty",
                    (product_id, dst, qty))
            db.execute(
                "INSERT INTO operations (type, product_id, qty, from_location_id, to_location_id, "
                "user_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (kind, product_id, qty, src, dst, user_id,
                 (at or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")))
    except sqlite3.IntegrityError:
        raise ValueError("Неверный товар или ячейка") from None


# ---------- Безопасность ----------

@app.before_request
def guard():
    if request.method == "POST":
        token = session.get("csrf", "")
        if not token or not secrets.compare_digest(token, request.form.get("csrf", "")):
            abort(400, "Неверный CSRF-токен. Обновите страницу и повторите.")
    if request.endpoint not in ("login", "static") and "user_id" not in session:
        return redirect(url_for("login"))


@app.after_request
def security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "same-origin"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
        "form-action 'self'; frame-ancestors 'none'")
    return resp


@app.context_processor
def inject():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)

    def link(key):
        return url_for("operation", page=key) if key in OP_PAGES else url_for(key)

    return {"csrf": session["csrf"], "user": session.get("username"), "OP_TYPES": OP_TYPES,
            "NAV": NAV, "link": link}


def to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def render(page, **ctx):
    return render_template("index.html", page=page, title=TITLES[page], **ctx)


OPS_SQL = """
SELECT o.*, p.name AS product, p.sku, f.code AS src, t.code AS dst, u.username
FROM operations o
JOIN products p ON p.id = o.product_id
LEFT JOIN locations f ON f.id = o.from_location_id
LEFT JOIN locations t ON t.id = o.to_location_id
LEFT JOIN users u ON u.id = o.user_id
"""


def operations(kind="", search="", limit=300):
    like = f"%{search}%"
    return query(OPS_SQL + " WHERE (? = '' OR o.type = ?) AND (p.name LIKE ? OR p.sku LIKE ?) "
                 "ORDER BY o.created_at DESC, o.id DESC LIMIT ?", (kind, kind, like, like, limit))


def stock_rows(search="", location_id=None):
    like = f"%{search}%"
    return query("""
        SELECT i.qty, p.id AS product_id, p.name, p.sku, l.id AS location_id, l.code
        FROM inventory i
        JOIN products p ON p.id = i.product_id
        JOIN locations l ON l.id = i.location_id
        WHERE i.qty > 0 AND (p.name LIKE ? OR p.sku LIKE ? OR l.code LIKE ?)
          AND (? IS NULL OR l.id = ?)
        ORDER BY p.name, l.code""", (like, like, like, location_id, location_id))


# ---------- Авторизация ----------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        user = query("SELECT * FROM users WHERE username = ?", (username,), one=True)
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            session.clear()
            session.permanent = True
            session.update(user_id=user["id"], username=user["username"])
            return redirect(url_for("dashboard"))
        flash("Неверный логин или пароль", "error")
    no_users = not query("SELECT 1 FROM users LIMIT 1", one=True)
    return render_template("login.html", title="Вход", no_users=no_users)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------- Страницы ----------

@app.route("/")
def dashboard():
    today = date.today().isoformat()
    stats = query("""
        SELECT (SELECT COUNT(*) FROM products) AS products,
               (SELECT COALESCE(SUM(qty), 0) FROM inventory) AS stock,
               (SELECT COUNT(*) FROM operations WHERE type = 'in' AND date(created_at) = ?) AS inbound,
               (SELECT COUNT(*) FROM operations WHERE type = 'out' AND date(created_at) = ?) AS outbound
        """, (today, today), one=True)
    start = date.today() - timedelta(days=6)
    rows = query("SELECT date(created_at) AS d, type, SUM(qty) AS s FROM operations "
                 "WHERE date(created_at) >= ? AND type IN ('in', 'out') GROUP BY d, type",
                 (start.isoformat(),))
    sums = {(r["d"], r["type"]): r["s"] for r in rows}
    chart = []
    for i in range(7):
        d = start + timedelta(days=i)
        chart.append({"label": d.strftime("%d.%m"), "inbound": sums.get((d.isoformat(), "in"), 0),
                      "outbound": sums.get((d.isoformat(), "out"), 0)})
    peak = max([1] + [c["inbound"] for c in chart] + [c["outbound"] for c in chart])
    return render("dashboard", stats=stats, chart=chart, peak=peak, ops=operations(limit=8))


@app.route("/products", methods=["GET", "POST"])
def products():
    edit = query("SELECT * FROM products WHERE id = ?", (to_int(request.args.get("edit")),), one=True)
    if request.method == "POST":
        pid = to_int(request.form.get("id"))
        sku = request.form.get("sku", "").strip().upper()
        name = " ".join(request.form.get("name", "").split())
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9-]{1,31}", sku) or not 2 <= len(name) <= 120:
            flash("SKU: 2–32 символа (латиница, цифры, дефис). Название: 2–120 символов.", "error")
        else:
            try:
                with get_db() as db:
                    if pid:
                        db.execute("UPDATE products SET sku = ?, name = ? WHERE id = ?", (sku, name, pid))
                    else:
                        db.execute("INSERT INTO products (sku, name) VALUES (?, ?)", (sku, name))
                flash("Товар сохранён", "ok")
                return redirect(url_for("products"))
            except sqlite3.IntegrityError:
                flash(f"Товар с SKU {sku} уже существует", "error")
        edit = request.form
    search = request.args.get("q", "").strip()
    rows = query("""
        SELECT p.*, COALESCE(SUM(i.qty), 0) AS stock FROM products p
        LEFT JOIN inventory i ON i.product_id = p.id
        WHERE p.name LIKE ? OR p.sku LIKE ? GROUP BY p.id ORDER BY p.name""",
                 (f"%{search}%", f"%{search}%"))
    return render("products", rows=rows, edit=edit)


@app.route("/locations", methods=["GET", "POST"])
def locations():
    if request.method == "POST":
        code = request.form.get("code", "").strip().upper()
        note = " ".join(request.form.get("note", "").split())[:80]
        if not re.fullmatch(r"[A-Z]-\d{2}-\d{2}", code):
            flash("Код ячейки должен быть в формате A-01-01", "error")
        else:
            try:
                with get_db() as db:
                    db.execute("INSERT INTO locations (code, note) VALUES (?, ?)", (code, note))
                flash(f"Ячейка {code} создана", "ok")
                return redirect(url_for("locations"))
            except sqlite3.IntegrityError:
                flash(f"Ячейка {code} уже существует", "error")
    rows = query("""
        SELECT l.*, COUNT(i.id) AS items, COALESCE(SUM(i.qty), 0) AS stock FROM locations l
        LEFT JOIN inventory i ON i.location_id = l.id GROUP BY l.id ORDER BY l.code""")
    view = query("SELECT * FROM locations WHERE id = ?", (to_int(request.args.get("view")),), one=True)
    contents = stock_rows(location_id=view["id"]) if view else []
    return render("locations", rows=rows, view=view, contents=contents)


@app.route("/inventory")
def inventory():
    loc = to_int(request.args.get("loc"))
    rows = stock_rows(request.args.get("q", "").strip(), loc)
    return render("inventory", rows=rows, loc=loc, locations=query("SELECT id, code FROM locations ORDER BY code"))


@app.route("/<any(inbound, outbound, transfer):page>", methods=["GET", "POST"])
def operation(page):
    kind = OP_PAGES[page]
    if request.method == "POST":
        f = request.form
        try:
            stock_op(kind, to_int(f.get("product")), to_int(f.get("qty")),
                     src=to_int(f.get("src")), dst=to_int(f.get("dst")))
            flash(OP_DONE[kind], "ok")
            return redirect(url_for("operation", page=page))
        except ValueError as e:
            flash(str(e), "error")
    stock = {f"{r['product_id']}:{r['location_id']}": r["qty"] for r in stock_rows()}
    return render(page, kind=kind, form=request.form, stock=stock,
                  products=query("SELECT id, sku, name FROM products ORDER BY name"),
                  locations=query("SELECT id, code FROM locations ORDER BY code"),
                  ops=operations(kind, limit=10))


@app.route("/history")
def history():
    kind = request.args.get("type", "")
    kind = kind if kind in OP_TYPES else ""
    return render("history", rows=operations(kind, request.args.get("q", "").strip()))


# ---------- Командная строка ----------

@app.cli.command("create-user")
@click.argument("username")
def create_user(username):
    """Создать пользователя: flask --app app create-user admin"""
    password = click.prompt("Пароль", hide_input=True, confirmation_prompt="Повторите пароль")
    if len(password) < 8:
        raise click.ClickException("Пароль должен быть не короче 8 символов")
    try:
        with get_db() as db:
            db.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                       (username.strip(), generate_password_hash(password)))
    except sqlite3.IntegrityError:
        raise click.ClickException(f"Пользователь {username} уже существует") from None
    click.echo(f"Пользователь {username} создан")


with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run(debug=True)
