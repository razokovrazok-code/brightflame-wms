"""Автотесты BrightFlame WMS Lite.

Запуск:  python tests/test_app.py
Используют временную базу, рабочую database.db не трогают.
Код возврата 0 — все проверки прошли, 1 — есть ошибки.
"""
import os, re, sys, subprocess, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
db_path = os.path.join(tempfile.mkdtemp(), "t.db")
os.environ["WMS_DB"] = db_path
os.environ.setdefault("SECRET_KEY", "test-only-secret")
os.environ.pop("HTTPS", None)
sys.path.insert(0, ROOT)
import app as wms
from werkzeug.security import generate_password_hash

A = wms.app
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m) or (c or fails.append(m))
fails = []
with A.app_context():
    db = wms.get_db()
    ok(db.execute("select count(*) from products").fetchone()[0] == 10, "10 demo products")
    ok(db.execute("select count(*) from locations").fetchone()[0] == 5, "5 demo locations")
    ok(db.execute("select count(*) from operations").fetchone()[0] == 18, "18 demo ops")
    ok(db.execute("select min(qty) from inventory").fetchone()[0] > 0, "no zero/negative stock")
    with db:
        db.execute("insert into users(username,password_hash) values(?,?)", ("admin", generate_password_hash("secret123")))

c = A.test_client()
r = c.get("/")
ok(r.status_code == 302 and "/login" in r.location, "anon redirected to login")
r = c.get("/login"); tok = re.search(r'name="csrf" value="(\w+)"', r.text).group(1)
ok(c.post("/login", data={"username": "admin", "password": "x"}).status_code == 400, "login without csrf rejected")
r = c.post("/login", data={"csrf": tok, "username": "admin", "password": "bad"})
ok("Неверный логин" in r.text, "bad password rejected")
r = c.post("/login", data={"csrf": tok, "username": "admin", "password": "secret123"})
ok(r.status_code == 302, "login ok")
r = c.get("/"); tok = re.search(r'name="csrf" value="(\w+)"', r.text).group(1)
ok(r.status_code == 200 and "Наименований товаров" in r.text and "<rect" in r.text, "dashboard renders with chart")
for p in ["/products", "/locations", "/inventory", "/history", "/inbound", "/outbound", "/transfer",
          "/products?q=BF-1003", "/inventory?q=A-01&loc=1", "/history?type=out&q=Logitech", "/locations?view=1", "/products?edit=2"]:
    r = c.get(p); ok(r.status_code == 200, f"GET {p}")
ok("Клавиатура" in c.get("/products?q=BF-1003").text and "Монитор" not in c.get("/products?q=BF-1003").text, "product search")

def stock(pid, lid):
    with A.app_context():
        r = wms.query("select qty from inventory where product_id=? and location_id=?", (pid, lid), one=True)
        return r["qty"] if r else 0

def post(url, **d):
    d["csrf"] = tok
    return c.post(url, data=d, follow_redirects=True)

before = stock(1, 2)
r = post("/inbound", product=1, dst=2, qty=7)
ok("Приёмка проведена" in r.text and stock(1, 2) == before + 7, "inbound increases stock")
r = post("/outbound", product=1, src=2, qty=3)
ok("Отгрузка проведена" in r.text and stock(1, 2) == before + 4, "outbound decreases stock")
r = post("/outbound", product=1, src=2, qty=99999)
ok("Недостаточно товара" in r.text and stock(1, 2) == before + 4, "outbound over stock blocked")
for q in (0, -5, "abc", ""):
    r = post("/inbound", product=1, dst=2, qty=q)
    ok("больше нуля" in r.text, f"qty={q!r} rejected")
r = post("/transfer", product=1, src=2, dst=2, qty=1)
ok("не должны совпадать" in r.text, "transfer to same cell blocked")
s3 = stock(1, 3)
r = post("/transfer", product=1, src=2, dst=3, qty=4)
ok("Перемещение проведено" in r.text and stock(1, 2) == before and stock(1, 3) == s3 + 4, "transfer moves stock")
r = post("/inbound", product=1, dst=999, qty=1)
ok("Неверный товар или ячейка" in r.text, "bad location rejected")
r = post("/inbound", product=999, dst=1, qty=1)
ok("Товар не найден" in r.text, "bad product rejected")
r = post("/products", sku="bf-2000", name="Тестовый товар")
ok("Товар сохранён" in r.text and "BF-2000" in r.text, "add product (sku uppercased)")
r = post("/products", sku="BF-2000", name="Дубль")
ok("уже существует" in r.text, "duplicate sku rejected")
r = post("/products", id=11, sku="BF-2000", name="Тестовый товар 2")
ok("Тестовый товар 2" in r.text, "edit product")
r = post("/locations", code="c-09-09", note="Новая")
ok("C-09-09 создана" in r.text, "add location")
ok("уже существует" in post("/locations", code="C-09-09").text, "duplicate location rejected")
ok("формате" in post("/locations", code="zzz").text, "bad location code rejected")
h = c.get("/history").text
ok(h.count("admin") >= 4, "history records user")
ok("<script>" not in post("/products", sku="BF-3000", name="<script>x</script>").text, "html escaped")
r = c.get("/")
ok(r.headers.get("Content-Security-Policy", "").startswith("default-src"), "CSP header")
c.post("/logout", data={"csrf": tok})
ok(c.get("/").status_code == 302, "logout works")

# Persistence after restart: new process, same DB
out = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, r'{ROOT}'); import app, flask; "
                      f"ctx=app.app.app_context(); ctx.push(); print(app.query('select qty from inventory where product_id=1 and location_id=3', one=True)['qty'], app.query('select count(*) c from products', one=True)['c'])"],
                     capture_output=True, text=True, env=os.environ)
ok(out.stdout.split() == [str(s3 + 4), "12"], f"data persists after restart ({out.stdout.strip()} {out.stderr[-200:]})")
print("FAILED:" if fails else "ALL PASSED", fails)
sys.exit(1 if fails else 0)
