"""BrightFlame WMS Lite — лёгкая система управления складом (Flask + SQLite)."""
import math
import os
import random
import re
import secrets
import sqlite3
from datetime import date, datetime, timedelta

import click
from flask import (Flask, abort, flash, g, has_request_context, redirect,
                   render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from i18n import lang, tr, tr_data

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
app.jinja_env.globals.update(_=tr, _d=tr_data)
app.config.update(
    SECRET_KEY=load_secret_key(),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("HTTPS") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
)

OP_TYPES = {"in": "Приёмка", "out": "Отгрузка", "move": "Перемещение"}
OP_DONE = {"in": "Приёмка проведена", "out": "Отгрузка проведена", "move": "Перемещение проведено"}
NAV = [
    ("dashboard", "Дашборд", "grid"),
    ("catalog", "Каталог", "box"),
    ("operation", "Приёмка и отгрузка", "move"),
    ("inventory", "В наличии", "layers"),
    ("locations", "Места хранения", "pin"),
    ("history", "История перемещений", "clock"),
    ("staff", "Сотрудники", "users"),
]
ROLES = {"admin": "Администратор", "user": "Кладовщик"}
# Разделы и действия только для администратора; кладовщик их не видит
ADMIN_ONLY = {"history", "staff", "product_delete"}
SHIFTS = ("Дневная", "Ночная")
THEMES = ("light", "dark")
TITLES = {key: label for key, label, _ in NAV}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL DEFAULT 'admin' CHECK (role IN ('admin', 'user')),
    created_at    TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE TABLE IF NOT EXISTS categories (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    icon TEXT NOT NULL DEFAULT 'box'
);
CREATE TABLE IF NOT EXISTS products (
    id          INTEGER PRIMARY KEY,
    sku         TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    category_id INTEGER NOT NULL REFERENCES categories(id),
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
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category_id);
CREATE TABLE IF NOT EXISTS departments (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    icon TEXT NOT NULL DEFAULT 'users'
);
CREATE TABLE IF NOT EXISTS employees (
    id            INTEGER PRIMARY KEY,
    full_name     TEXT NOT NULL,
    position      TEXT NOT NULL,
    phone         TEXT NOT NULL DEFAULT '',
    shift         TEXT NOT NULL DEFAULT 'Дневная' CHECK (shift IN ('Дневная', 'Ночная')),
    department_id INTEGER NOT NULL REFERENCES departments(id),
    hired_at      TEXT NOT NULL DEFAULT (date('now', 'localtime'))
);
"""

# Каталог: 7 категорий по 5 демо-товаров (название, SKU-префикс, иконка, товары)
DEMO_CATALOG = [
    ("Еда", "FD", "food", ["Рис басмати 5 кг", "Масло подсолнечное 1 л", "Макароны спагетти 500 г",
                           "Чай зелёный, 100 пакетиков", "Мёд натуральный 500 г"]),
    ("Электроника", "EL", "chip", ["Ноутбук Lenovo IdeaPad 3", "Монитор Samsung 24\"", "Наушники JBL Tune 510",
                                   "Роутер TP-Link Archer C6", "Флешка Kingston 64 ГБ"]),
    ("Одежда", "CL", "shirt", ["Футболка хлопковая", "Джинсы мужские", "Куртка зимняя",
                               "Кроссовки беговые", "Шапка вязаная"]),
    ("Косметика", "CS", "drop", ["Крем для рук 75 мл", "Шампунь 400 мл", "Зубная паста 100 мл",
                                 "Гель для душа 250 мл", "Солнцезащитный крем SPF 50"]),
    ("Игрушки", "TY", "toy", ["Конструктор, 500 деталей", "Мягкий медведь 40 см", "Машинка на радиоуправлении",
                              "Пазл, 1000 элементов", "Настольная игра для всей семьи"]),
    ("Садовые принадлежности", "GD", "leaf", ["Лопата штыковая", "Шланг поливочный 20 м", "Секатор садовый",
                                               "Семена томатов", "Лейка 10 л"]),
    ("Товары для дома", "HM", "home", ["Набор кастрюль, 3 шт.", "Полотенце банное", "Лампа настольная LED",
                                       "Комплект постельного белья", "Сковорода 28 см"]),
]
# Сотрудники склада по отделам (вымышленные люди и телефоны)
DEMO_STAFF = [
    ("Приёмка", "in", [("Азиз Каримов", "Старший кладовщик", "Дневная"),
                       ("Дилноза Юсупова", "Кладовщик", "Дневная"),
                       ("Сардор Рахимов", "Грузчик", "Ночная")]),
    ("Отгрузка", "out", [("Бобур Турсунов", "Старший комплектовщик", "Дневная"),
                         ("Мадина Исмоилова", "Комплектовщик", "Дневная"),
                         ("Жасур Хамидов", "Грузчик", "Ночная")]),
    ("Складской учёт", "layers", [("Нодира Ахмедова", "Учётчик", "Дневная"),
                                  ("Гулнора Саидова", "Оператор WMS", "Дневная"),
                                  ("Ильхом Назаров", "Оператор WMS", "Ночная")]),
    ("Логистика", "move", [("Тимур Абдуллаев", "Логист", "Дневная"),
                           ("Отабек Эргашев", "Водитель погрузчика", "Дневная"),
                           ("Фаррух Усмонов", "Водитель погрузчика", "Ночная")]),
    ("Администрация", "users", [("Шахзода Мирзаева", "Начальник склада", "Дневная"),
                                ("Камола Рашидова", "Менеджер по персоналу", "Дневная"),
                                ("Севара Холматова", "Бухгалтер", "Дневная")]),
]
DEMO_LOCATIONS = [
    ("A-01-01", "Стеллаж A, полка 1"), ("A-01-02", "Стеллаж A, полка 2"),
    ("A-02-01", "Стеллаж A, секция 2"), ("B-01-01", "Стеллаж B, полка 1"),
    ("B-01-02", "Стеллаж B, полка 2"), ("C-01-01", "Стеллаж C, полка 1"),
    ("C-01-02", "Стеллаж C, полка 2"), ("D-01-01", "Зона крупногабарита"),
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
    cols = [r["name"] for r in db.execute("PRAGMA table_info(products)")]
    if cols and "category_id" not in cols:
        # Старая версия без каталога: в ней были только демо-данные — пересоздаём их.
        # Пользователи сохраняются.
        db.executescript("DROP TABLE operations; DROP TABLE inventory; DROP TABLE products; DROP TABLE locations;")
    db.executescript(SCHEMA)
    if "role" not in [r["name"] for r in db.execute("PRAGMA table_info(users)")]:
        # Версия без ролей: все существующие пользователи становятся администраторами
        db.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'admin'")
        db.commit()
    if not query("SELECT 1 FROM products LIMIT 1", one=True):
        seed_demo()
    if not query("SELECT 1 FROM departments LIMIT 1", one=True):
        seed_staff()


def seed_staff():
    """5 отделов по 3 сотрудника; телефоны заведомо вымышленные (+998 90 000-…)."""
    n = 0
    with get_db() as db:
        for dep_id, (name, icon, people) in enumerate(DEMO_STAFF, start=1):
            db.execute("INSERT INTO departments (id, name, icon) VALUES (?, ?, ?)", (dep_id, name, icon))
            for full_name, position, shift in people:
                n += 1
                hired = (date.today() - timedelta(days=90 + n * 47)).isoformat()
                db.execute("INSERT INTO employees (full_name, position, phone, shift, department_id, hired_at) "
                           "VALUES (?, ?, ?, ?, ?, ?)",
                           (full_name, position, f"+998 90 000-{10 + n:02d}-{n * 7 % 100:02d}", shift, dep_id, hired))


def seed_demo():
    """7 категорий по 5 товаров, 8 мест хранения и операции за последние 14 дней."""
    with get_db() as db:
        for cat_id, (name, prefix, icon, items) in enumerate(DEMO_CATALOG, start=1):
            db.execute("INSERT INTO categories (id, name, icon) VALUES (?, ?, ?)", (cat_id, name, icon))
            db.executemany("INSERT INTO products (sku, name, category_id) VALUES (?, ?, ?)",
                           [(f"{prefix}-{100 + n}", item, cat_id) for n, item in enumerate(items, start=1)])
        db.executemany("INSERT INTO locations (code, note) VALUES (?, ?)", DEMO_LOCATIONS)
    rnd = random.Random(2026)  # одинаковые демо-данные при каждом запуске
    now = datetime.now().replace(second=0, microsecond=0)
    products = len(DEMO_CATALOG) * 5
    places = {}
    for pid in range(1, products + 1):  # первая поставка каждого товара 10–14 дней назад
        places[pid] = rnd.randint(1, len(DEMO_LOCATIONS))
        stock_op("in", pid, rnd.choice([20, 30, 40, 50, 60, 80, 100]), dst=places[pid],
                 at=now - timedelta(days=rnd.randint(10, 14), hours=rnd.randint(0, 8), minutes=rnd.randint(0, 59)))
    events = sorted(timedelta(days=rnd.randint(0, 9), hours=rnd.randint(0, 9), minutes=rnd.randint(0, 59))
                    for _ in range(70))
    for ago in reversed(events):  # дальше — ежедневные приёмки и отгрузки
        pid = rnd.randint(1, products)
        try:
            if rnd.random() < 0.4:
                stock_op("in", pid, rnd.choice([5, 10, 15, 20, 25]), dst=places[pid], at=now - ago)
            else:
                stock_op("out", pid, rnd.randint(1, 12), src=places[pid], at=now - ago)
        except ValueError:
            pass  # товара не хватило — такую отгрузку пропускаем


# ---------- Единая складская операция ----------

def stock_op(kind, product_id, qty, src=None, dst=None, at=None):
    """Приёмка (in), отгрузка (out) или перемещение (move) в одной транзакции.
    При любой ошибке ничего не меняется и выбрасывается ValueError с понятным текстом."""
    if kind not in OP_TYPES:
        raise ValueError(tr("Неизвестный тип операции"))
    src = None if kind == "in" else src
    dst = None if kind == "out" else dst
    if not product_id:
        raise ValueError(tr("Выберите товар"))
    if not qty or qty <= 0 or qty > MAX_QTY:
        raise ValueError(tr("Количество должно быть целым числом больше нуля"))
    if kind != "in" and not src:
        raise ValueError(tr("Выберите место хранения"))
    if kind != "out" and not dst:
        raise ValueError(tr("Выберите место хранения"))
    if src and src == dst:
        raise ValueError(tr("Исходное и целевое место не должны совпадать"))
    user_id = session.get("user_id") if has_request_context() else None
    db = get_db()
    try:
        with db:  # транзакция: commit при успехе, rollback при ошибке
            if not query("SELECT 1 FROM products WHERE id = ?", (product_id,), one=True):
                raise ValueError(tr("Товар не найден"))
            if src:
                cur = db.execute(
                    "UPDATE inventory SET qty = qty - ? "
                    "WHERE product_id = ? AND location_id = ? AND qty >= ?",
                    (qty, product_id, src, qty))
                if cur.rowcount == 0:
                    row = query("SELECT qty FROM inventory WHERE product_id = ? AND location_id = ?",
                                (product_id, src), one=True)
                    raise ValueError(tr("Недостаточно товара на месте хранения: доступно {n} шт.", n=row["qty"] if row else 0))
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
        raise ValueError(tr("Неверный товар или место хранения")) from None


# ---------- Безопасность ----------

@app.before_request
def guard():
    if request.method == "POST":
        token = session.get("csrf", "")
        if not token or not secrets.compare_digest(token, request.form.get("csrf", "")):
            abort(400, tr("Неверный CSRF-токен. Обновите страницу и повторите."))
    if request.endpoint in ("login", "static", "set_pref"):
        return None
    g.user = query("SELECT id, username, role FROM users WHERE id = ?", (session.get("user_id"),), one=True)
    if not g.user:
        session.clear()
        return redirect(url_for("login"))
    if request.endpoint in ADMIN_ONLY and g.user["role"] != "admin":
        abort(403)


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

    theme = request.cookies.get("theme")
    me = g.get("user")
    is_admin = bool(me) and me["role"] == "admin"
    return {"csrf": session["csrf"], "user": session.get("username"), "OP_TYPES": OP_TYPES,
            "NAV": [n for n in NAV if is_admin or n[0] not in ADMIN_ONLY], "is_admin": is_admin,
            "lang": lang(), "theme": theme if theme in THEMES else "light"}


@app.route("/pref/<key>/<value>")
def set_pref(key, value):
    """Язык (ru/uz) и тема (light/dark) запоминаются в cookie на год."""
    nxt = request.args.get("next", "")
    if not nxt.startswith("/") or nxt.startswith("//") or "\\" in nxt:
        nxt = url_for("dashboard")
    resp = redirect(nxt)
    if (key == "lang" and value in ("ru", "uz")) or (key == "theme" and value in THEMES):
        resp.set_cookie(key, value, max_age=365 * 24 * 3600, samesite="Lax", httponly=True,
                        secure=request.is_secure)
    return resp


def to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def render(page, **ctx):
    return render_template("index.html", page=page, title=tr(TITLES[page]), **ctx)


OPS_SQL = """
SELECT o.*, p.name AS product, p.sku, c.name AS category, f.code AS src, t.code AS dst, u.username
FROM operations o
JOIN products p ON p.id = o.product_id
JOIN categories c ON c.id = p.category_id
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
        flash(tr("Неверный логин или пароль"), "error")
    no_users = not query("SELECT 1 FROM users LIMIT 1", one=True)
    return render_template("login.html", title=tr("Вход"), no_users=no_users)


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------- Страницы ----------

def bars(rows):
    """Строки (name, qty) -> данные для горизонтальной диаграммы: ширина полосы в % от максимума."""
    peak = max([1] + [r["qty"] for r in rows])
    return [{"name": r["name"], "qty": r["qty"], "w": round(r["qty"] / peak * 100, 1)} for r in rows]


def donut(rows):
    """Строки (name, qty) -> сегменты кольцевой диаграммы (длина дуги и сдвиг для stroke-dasharray)."""
    total = sum(r["qty"] for r in rows) or 1
    length, offset, parts = 2 * math.pi * 60, 0.0, []
    for n, r in enumerate(rows, start=1):
        arc = r["qty"] / total * length
        parts.append({"name": r["name"], "qty": r["qty"], "pct": round(r["qty"] / total * 100),
                      "dash": f"{arc:.2f} {length - arc:.2f}", "offset": f"{-offset:.2f}", "cls": f"c{n}"})
        offset += arc
    return {"parts": parts, "total": sum(r["qty"] for r in rows)}


@app.route("/")
def dashboard():
    days = 10
    start = (date.today() - timedelta(days=days - 1)).isoformat()
    rows = query("SELECT date(created_at) AS d, type, SUM(qty) AS s FROM operations "
                 "WHERE date(created_at) >= ? AND type IN ('in', 'out') GROUP BY d, type", (start,))
    sums = {(r["d"], r["type"]): r["s"] for r in rows}
    chart = []
    for i in range(days):
        d = date.today() - timedelta(days=days - 1 - i)
        chart.append({"label": d.strftime("%d.%m"), "inbound": sums.get((d.isoformat(), "in"), 0),
                      "outbound": sums.get((d.isoformat(), "out"), 0)})
    peak = max([1] + [c["inbound"] for c in chart] + [c["outbound"] for c in chart])
    step = next(x for x in (5, 10, 15, 20, 25, 30, 40, 50, 60, 75, 100, 150, 200, 250, 300, 400, 500, 750, 1000, 2500, 5000, 10 ** 9) if x * 4 >= peak)
    peak = step * 4  # «красивый» верх шкалы: 4 деления сетки
    totals = {"in": sum(c["inbound"] for c in chart), "out": sum(c["outbound"] for c in chart)}
    by_category = query("""
        SELECT c.name, COALESCE(SUM(i.qty), 0) AS qty FROM categories c
        LEFT JOIN products p ON p.category_id = c.id LEFT JOIN inventory i ON i.product_id = p.id
        GROUP BY c.id ORDER BY qty DESC""")
    shipped = query("""
        SELECT c.name, COALESCE(SUM(o.qty), 0) AS qty FROM categories c
        LEFT JOIN products p ON p.category_id = c.id
        LEFT JOIN operations o ON o.product_id = p.id AND o.type = 'out' AND date(o.created_at) >= ?
        GROUP BY c.id ORDER BY c.id""", (start,))
    top = query("""
        SELECT p.name, SUM(o.qty) AS qty FROM operations o JOIN products p ON p.id = o.product_id
        WHERE o.type = 'out' AND date(o.created_at) >= ? GROUP BY p.id ORDER BY qty DESC LIMIT 5""", (start,))
    places = query("""
        SELECT l.code AS name, COALESCE(SUM(i.qty), 0) AS qty FROM locations l
        LEFT JOIN inventory i ON i.location_id = l.id GROUP BY l.id ORDER BY l.code""")
    staff_rows = query("""
        SELECT d.name, COUNT(e.id) AS qty FROM departments d
        LEFT JOIN employees e ON e.department_id = d.id GROUP BY d.id ORDER BY d.id""")
    return render("dashboard", chart=chart, peak=peak, step=step, totals=totals, days=days, by_category=bars(by_category),
                  shipped=donut(shipped), top=bars(top), places=bars(places), staff=donut(staff_rows))


@app.route("/catalog/<int:pid>/delete", methods=["POST"])
def product_delete(pid):
    """Удаление товара вместе с его остатками и записями в истории."""
    product = query("SELECT * FROM products WHERE id = ?", (pid,), one=True)
    if not product:
        abort(404)
    with get_db() as db:
        db.execute("DELETE FROM inventory WHERE product_id = ?", (pid,))
        db.execute("DELETE FROM operations WHERE product_id = ?", (pid,))
        db.execute("DELETE FROM products WHERE id = ?", (pid,))
    flash(tr("Товар {sku} удалён", sku=product["sku"]), "ok")
    return redirect(url_for("catalog", cat=product["category_id"]))


@app.route("/catalog", methods=["GET", "POST"])
def catalog():
    cat = to_int(request.args.get("cat"))
    search = request.args.get("q", "").strip()
    admin = g.user["role"] == "admin"
    edit = query("SELECT * FROM products WHERE id = ?", (to_int(request.args.get("edit")),), one=True) if admin else None
    if request.method == "POST":
        pid = to_int(request.form.get("id"))
        if pid and not admin:
            abort(403)
        sku = request.form.get("sku", "").strip().upper()
        name = " ".join(request.form.get("name", "").split())
        category = to_int(request.form.get("category"))
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9-]{1,31}", sku) or not 2 <= len(name) <= 120:
            flash(tr("SKU: 2–32 символа (латиница, цифры, дефис). Название: 2–120 символов."), "error")
        elif not query("SELECT 1 FROM categories WHERE id = ?", (category,), one=True):
            flash(tr("Выберите категорию"), "error")
        else:
            try:
                with get_db() as db:
                    if pid:
                        db.execute("UPDATE products SET sku = ?, name = ?, category_id = ? WHERE id = ?",
                                   (sku, name, category, pid))
                    else:
                        db.execute("INSERT INTO products (sku, name, category_id) VALUES (?, ?, ?)",
                                   (sku, name, category))
                flash(tr("Товар сохранён"), "ok")
                return redirect(url_for("catalog", cat=category))
            except sqlite3.IntegrityError:
                flash(tr("Товар с SKU {sku} уже существует", sku=sku), "error")
        edit = request.form
    cats = query("""
        SELECT c.*, COUNT(p.id) AS items, COALESCE(SUM(s.qty), 0) AS stock FROM categories c
        LEFT JOIN products p ON p.category_id = c.id
        LEFT JOIN (SELECT product_id, SUM(qty) AS qty FROM inventory GROUP BY product_id) s ON s.product_id = p.id
        GROUP BY c.id ORDER BY c.id""")
    if not cat and not search and cats:
        cat = cats[0]["id"]  # по умолчанию открыта первая категория
    current = next((c for c in cats if c["id"] == cat), None)
    rows = []
    if current or search:
        cat_id = current["id"] if current else None
        rows = query("""
            SELECT p.*, c.name AS category, COALESCE(SUM(i.qty), 0) AS stock FROM products p
            JOIN categories c ON c.id = p.category_id
            LEFT JOIN inventory i ON i.product_id = p.id
            WHERE (? IS NULL OR p.category_id = ?) AND (p.name LIKE ? OR p.sku LIKE ?)
            GROUP BY p.id ORDER BY p.name""", (cat_id, cat_id, f"%{search}%", f"%{search}%"))
    modal = bool(edit or request.args.get("new"))  # форма товара открывается окном по центру
    return render("catalog", cats=cats, current=current, rows=rows, edit=edit, q=search, modal=modal)


@app.route("/locations", methods=["GET", "POST"])
def locations():
    if request.method == "POST":
        code = request.form.get("code", "").strip().upper()
        note = " ".join(request.form.get("note", "").split())[:80]
        if not re.fullmatch(r"[A-Z]-\d{2}-\d{2}", code):
            flash(tr("Код места должен быть в формате A-01-01"), "error")
        else:
            try:
                with get_db() as db:
                    db.execute("INSERT INTO locations (code, note) VALUES (?, ?)", (code, note))
                flash(tr("Место {code} создано", code=code), "ok")
                return redirect(url_for("locations"))
            except sqlite3.IntegrityError:
                flash(tr("Место {code} уже существует", code=code), "error")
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


@app.route("/operations", methods=["GET", "POST"])
def operation():
    """Приёмка и отгрузка на одной странице: ?type=in|out, ?cat=<категория> — вкладка с товарами."""
    kind = request.values.get("type")
    kind = kind if kind in ("in", "out") else "in"
    cats = query("SELECT id, name, icon FROM categories ORDER BY id")
    cat = to_int(request.args.get("cat"))
    cat = cat if any(c["id"] == cat for c in cats) else (cats[0]["id"] if cats else None)
    if request.method == "POST":
        f = request.form
        try:
            stock_op(kind, to_int(f.get("product")), to_int(f.get("qty")),
                     src=to_int(f.get("src")), dst=to_int(f.get("dst")))
            flash(tr(OP_DONE[kind]), "ok")
            return redirect(url_for("operation", type=kind, cat=cat))
        except ValueError as e:
            flash(str(e), "error")
    stock = {f"{r['product_id']}:{r['location_id']}": r["qty"] for r in stock_rows()}
    products = query("""
        SELECT p.id, p.sku, p.name, COALESCE(SUM(i.qty), 0) AS stock FROM products p
        LEFT JOIN inventory i ON i.product_id = p.id
        WHERE p.category_id = ? GROUP BY p.id ORDER BY p.name""", (cat,))
    return render("operation", kind=kind, form=request.form, stock=stock, cats=cats, cat=cat,
                  current=next((c for c in cats if c["id"] == cat), None), products=products,
                  locations=query("SELECT id, code, note FROM locations ORDER BY code"),
                  ops=operations(kind, limit=8))


@app.route("/history")
def history():
    kind = request.args.get("type", "")
    kind = kind if kind in OP_TYPES else ""
    return render("history", rows=operations(kind, request.args.get("q", "").strip()))


@app.route("/staff", methods=["GET", "POST"])
def staff():
    dep = to_int(request.args.get("dep"))
    edit = query("SELECT * FROM employees WHERE id = ?", (to_int(request.args.get("edit")),), one=True)
    if request.method == "POST":
        f = request.form
        eid = to_int(f.get("id"))
        full_name = " ".join(f.get("full_name", "").split())
        position = " ".join(f.get("position", "").split())
        phone = f.get("phone", "").strip()
        shift = f.get("shift")
        department = to_int(f.get("department"))
        if not 3 <= len(full_name) <= 80 or not 2 <= len(position) <= 60:
            flash(tr("ФИО: 3–80 символов. Должность: 2–60 символов."), "error")
        elif phone and not re.fullmatch(r"\+?[\d\s()-]{7,20}", phone):
            flash(tr("Телефон: только цифры, пробелы, скобки и дефис, например +998 90 123-45-67"), "error")
        elif shift not in SHIFTS:
            flash(tr("Выберите смену"), "error")
        elif not query("SELECT 1 FROM departments WHERE id = ?", (department,), one=True):
            flash(tr("Выберите отдел"), "error")
        else:
            with get_db() as db:
                if eid:
                    db.execute("UPDATE employees SET full_name = ?, position = ?, phone = ?, shift = ?, "
                               "department_id = ? WHERE id = ?", (full_name, position, phone, shift, department, eid))
                else:
                    db.execute("INSERT INTO employees (full_name, position, phone, shift, department_id) "
                               "VALUES (?, ?, ?, ?, ?)", (full_name, position, phone, shift, department))
            flash(tr("Сотрудник сохранён"), "ok")
            return redirect(url_for("staff", dep=department))
        edit = f
    deps = query("""
        SELECT d.*, COUNT(e.id) AS people FROM departments d
        LEFT JOIN employees e ON e.department_id = d.id GROUP BY d.id ORDER BY d.id""")
    current = next((d for d in deps if d["id"] == dep), None)
    search = request.args.get("q", "").strip()
    rows = []
    if current or search:
        dep_id = current["id"] if current else None
        rows = query("""
            SELECT e.*, d.name AS department FROM employees e JOIN departments d ON d.id = e.department_id
            WHERE (? IS NULL OR e.department_id = ?) AND (e.full_name LIKE ? OR e.position LIKE ? OR e.phone LIKE ?)
            ORDER BY e.full_name""", (dep_id, dep_id, *[f"%{search}%"] * 3))
    return render("staff", deps=deps, current=current, rows=rows, edit=edit, q=search, shifts=SHIFTS)


# ---------- Командная строка ----------

@app.cli.command("create-user")
@click.argument("username")
@click.option("--role", type=click.Choice(list(ROLES)), default=None,
              help="admin или user; по умолчанию логин admin — администратор, остальные — кладовщики")
def create_user(username, role):
    """Создать пользователя: flask --app app create-user admin | create-user sklad"""
    role = role or ("admin" if username.strip() == "admin" else "user")
    password = click.prompt("Пароль", hide_input=True, confirmation_prompt="Повторите пароль")
    if len(password) < 8:
        raise click.ClickException("Пароль должен быть не короче 8 символов")
    try:
        with get_db() as db:
            db.execute("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                       (username.strip(), generate_password_hash(password), role))
    except sqlite3.IntegrityError:
        raise click.ClickException(f"Пользователь {username} уже существует") from None
    click.echo(f"Пользователь {username} создан ({ROLES[role]})")


with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run(debug=True)
