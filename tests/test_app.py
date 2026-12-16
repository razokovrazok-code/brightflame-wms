"""Автотесты BrightFlame WMS Lite.

Запуск:  python tests/test_app.py
Используют временную базу, рабочую database.db не трогают.
Код возврата 0 — все проверки прошли, 1 — есть ошибки.
"""
import os, re, sqlite3, sys, subprocess, tempfile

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
    count = lambda sql: db.execute(sql).fetchone()[0]
    ok(count("select count(*) from categories") == 7, "7 categories")
    ok(count("select count(*) from products") == 35, "35 demo products")
    ok(count("select max(n) from (select count(*) n from products group by category_id)") == 5, "5 products per category")
    ok(count("select count(*) from locations") == 8, "8 storage places")
    ok(count("select count(*) from operations") > 50, "demo operations generated")
    ok(count("select count(*) from operations where created_at >= date('now', '-6 days')") > 10, "demo ops in last 7 days")
    ok(count("select min(qty) from inventory") > 0, "no zero/negative stock")
    ok(count("select count(*) from departments") == 5, "5 departments")
    ok(count("select count(*) from employees") == 15, "15 demo employees")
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
ok(r.status_code == 200 and r.text.count('class="card') >= 6, "dashboard renders")
for title in ["Приёмка и отгрузка за 10 дней", "В наличии по категориям", "Отгрузки по категориям",
              "Топ-5 товаров по отгрузкам", "Заполненность мест хранения", "Сотрудники по отделам"]:
    ok(title in r.text, f"dashboard chart: {title}")
ok(r.text.index("Сотрудники по отделам") < r.text.index("Приёмка и отгрузка за 10 дней"), "flow chart is at the bottom")
ok(r.text.count('<g class="day">') == 10 and "Сегодня" in r.text and "Принято <b>" in r.text, "flow chart has days and totals")
ok( r.text.count('class="hbar"') == 7 + 5 + 8, "dashboard bars drawn")
ok(r.text.count('class="seg c') >= 6 and "Последние операции" not in r.text and "Наименований товаров" not in r.text,
   "dashboard has only charts (no cards/tables)")
nav = r.text
for label in ["Каталог", "Приёмка и отгрузка", "В наличии", "Места хранения", "История перемещений", "Сотрудники"]:
    ok(label in nav, f"menu has {label}")
ok(">Товары<" not in nav and ">Перемещение<" not in nav and ">Остатки<" not in nav, "old menu items removed")
for p in ["/catalog", "/catalog?cat=2", "/catalog?q=FD-1", "/catalog?cat=1&q=Рис", "/catalog?cat=1&edit=2",
          "/operations", "/operations?type=out", "/locations", "/locations?view=1", "/inventory",
          "/inventory?q=A-01&loc=1", "/history", "/history?type=out&q=Рис"]:
    r = c.get(p); ok(r.status_code == 200, f"GET {p}")
for p in ["/products", "/inbound", "/outbound", "/transfer"]:
    ok(c.get(p).status_code == 404, f"old page {p} removed")
cat = c.get("/catalog?cat=2").text
ok("Ноутбук" in cat and "Рис" not in cat and cat.count('class="num">EL-') == 5, "category shows its 5 products")
home = c.get("/catalog").text
ok("Рис басмати" in home and "Ноутбук" not in home, "catalog opens first category by default")
side = home.split("</nav>")[0]
ok(all(n in side for n in ["Главное меню", "Еда", "Электроника", "Садовые принадлежности", "Товары для дома"])
   and "Места хранения" not in side, "catalog sidebar shows categories instead of sections")
ok("Места хранения" in c.get("/inventory").text.split("</nav>")[0], "other pages keep normal sidebar")
ok('class="modal-wrap"' not in home, "no modal by default")
m = c.get("/catalog?cat=1&edit=2").text
ok('class="modal-wrap"' in m and "Редактирование товара" in m and 'value="FD-102"' in m, "edit opens centered modal")
ok('class="modal-wrap"' in c.get("/catalog?cat=1&new=1").text, "new product opens modal")
ok("Рис басмати" in c.get("/catalog?q=FD-101").text, "catalog search")

def stock(pid, lid):
    with A.app_context():
        r = wms.query("select qty from inventory where product_id=? and location_id=?", (pid, lid), one=True)
        return r["qty"] if r else 0

def post(url, **d):
    d["csrf"] = tok
    return c.post(url, data=d, follow_redirects=True)

before = stock(1, 2)
op = c.get("/operations").text
ok(op.count('class="tab ') == 7 and op.count('<label class="pcard') == 5 and "Рис басмати" in op and "Ноутбук" not in op,
   "operations: category tabs, first category cards")
op = c.get("/operations?type=out&cat=2").text
ok(op.count('<label class="pcard') == 5 and "EL-10" in op and "FD-10" not in op and "Провести отгрузку" in op,
   "operations: tab switches category and keeps type")
ok(c.get("/operations?cat=999").status_code == 200, "operations: bad category falls back")
r = post("/operations", type="in", product=1, dst=2, qty=7)
ok("Приёмка проведена" in r.text and stock(1, 2) == before + 7, "inbound increases stock")
r = post("/operations", type="out", product=1, src=2, qty=3)
ok("Отгрузка проведена" in r.text and stock(1, 2) == before + 4, "outbound decreases stock")
r = post("/operations", type="out", product=1, src=2, qty=99999)
ok("Недостаточно товара" in r.text and stock(1, 2) == before + 4, "outbound over stock blocked")
for q in (0, -5, "abc", ""):
    r = post("/operations", type="in", product=1, dst=2, qty=q)
    ok("больше нуля" in r.text, f"qty={q!r} rejected")
r = post("/operations", type="move", product=1, src=2, dst=3, qty=1)
ok("Приёмка проведена" in r.text and stock(1, 2) == before + 4, "unknown type falls back to inbound, no transfer")
with A.test_request_context():
    try:
        wms.stock_op("move", 1, 1, src=2, dst=2); ok(False, "same place blocked")
    except ValueError as e:
        ok("не должны совпадать" in str(e), "same place blocked")
r = post("/operations", type="in", product=1, dst=999, qty=1)
ok("Неверный товар или место хранения" in r.text, "bad location rejected")
r = post("/operations", type="in", product=999, dst=1, qty=1)
ok("Товар не найден" in r.text, "bad product rejected")
r = post("/catalog", sku="ts-2000", name="Тестовый товар", category=3)
ok("Товар сохранён" in r.text and "TS-2000" in r.text and "Одежда" in r.text, "add product to category (sku uppercased)")
r = post("/catalog", sku="TS-2000", name="Дубль", category=3)
ok("уже существует" in r.text, "duplicate sku rejected")
r = post("/catalog", sku="TS-2001", name="Без категории", category=99)
ok('class="modal-wrap"' in r.text and r.text.index("Выберите категорию") > r.text.index('class="modal-wrap"'),
   "validation error shown inside the modal")
ok("Выберите категорию" in r.text, "bad category rejected")
with A.app_context():
    new_id = wms.query("select id from products where sku='TS-2000'", one=True)["id"]
r = post("/catalog", id=new_id, sku="TS-2000", name="Тестовый товар 2", category=4)
ok("Тестовый товар 2" in r.text and "Косметика" in r.text, "edit product and move to another category")
r = post("/locations", code="c-09-09", note="Новая")
ok("Место C-09-09 создано" in r.text, "add storage place")
ok("уже существует" in post("/locations", code="C-09-09").text, "duplicate place rejected")
ok("формате" in post("/locations", code="zzz").text, "bad place code rejected")
h = c.get("/history").text
ok(h.count("admin") >= 3, "history records user")
ok(">Перемещение<" not in c.get("/history").text.split("<tbody>")[0], "history filter has only in/out")
ok("<script>" not in post("/catalog", sku="TS-3000", name="<script>x</script>", category=1).text, "html escaped")
for p in ["/staff", "/staff?dep=1", "/staff?q=Оператор", "/staff?dep=5&edit=13"]:
    ok(c.get(p).status_code == 200, f"GET {p}")
ok("Выберите отдел" in c.get("/staff").text, "staff asks to pick department")
st = c.get("/staff?dep=1").text
ok("Азиз Каримов" in st and "Бобур Турсунов" not in st, "department shows its employees")
ok(c.get("/staff?q=Оператор").text.count("Оператор WMS") == 2, "staff search")
r = post("/staff", full_name="Тест  Тестов", position="Кладовщик", phone="+998 90 000-99-99", shift="Ночная", department=2)
ok("Сотрудник сохранён" in r.text and "Тест Тестов" in r.text, "add employee")
with A.app_context():
    emp = wms.query("select id from employees where full_name='Тест Тестов'", one=True)["id"]
r = post("/staff", id=emp, full_name="Тест Тестов", position="Логист", phone="", shift="Дневная", department=4)
ok("Логист" in r.text and "Логистика" in r.text, "edit employee and move to another department")
ok("ФИО" in post("/staff", full_name="X", position="Кладовщик", shift="Дневная", department=1).text, "short name rejected")
ok("Телефон: только цифры" in post("/staff", full_name="Иван Иванов", position="Кладовщик", phone="abc<>", shift="Дневная", department=1).text, "bad phone rejected")
ok("Выберите смену" in post("/staff", full_name="Иван Иванов", position="Кладовщик", shift="Утренняя", department=1).text, "bad shift rejected")
ok("Выберите отдел" in post("/staff", full_name="Иван Иванов", position="Кладовщик", shift="Дневная", department=77).text, "bad department rejected")
ok("<script>" not in post("/staff", full_name="<script>x</script>", position="Кладовщик", shift="Дневная", department=1).text, "staff html escaped")
r = c.get("/")
ok(r.headers.get("Content-Security-Policy", "").startswith("default-src"), "CSP header")
# Удаление товара вместе с остатками и историей
def q1(sql):
    with A.app_context():
        return wms.get_db().execute(sql).fetchone()[0]
r = post("/catalog", sku="DEL-1", name="Удаляемый товар", category=2)
did = q1("select id from products where sku = 'DEL-1'")
post("/operations", type="in", product=did, dst=3, qty=5)
m = c.get(f"/catalog?cat=2&edit={did}").text
ok("Удалить товар DEL-1?" in m and f"/catalog/{did}/delete" in m, "edit modal has delete button")
ok("/delete" not in c.get("/catalog?cat=2&new=1").text, "no delete button for a new product")
r = post(f"/catalog/{did}/delete")
ok("Товар DEL-1 удалён" in r.text and "Удаляемый товар" not in r.text, "product deleted")
ok(q1(f"select count(*) from inventory where product_id = {did}") == 0
   and q1(f"select count(*) from operations where product_id = {did}") == 0, "its stock and history deleted")
ok(post("/catalog/99999/delete").status_code == 404, "delete unknown product -> 404")
ok(c.post(f"/catalog/1/delete").status_code == 400 and q1("select count(*) from products where id = 1") == 1,
   "delete without CSRF rejected")

# Язык и тема
ok('lang="ru" data-theme="light"' in c.get("/").text, "default: russian, light theme")
r = c.get("/pref/lang/uz?next=/catalog?cat=1")
ok(r.status_code == 302 and r.headers["Location"].endswith("/catalog?cat=1") and "lang=uz" in r.headers.get("Set-Cookie", ""),
   "switch to uzbek and go back")
uz = c.get("/catalog?cat=1").text
ok('lang="uz"' in uz and "Asosiy menyu" in uz and "Oziq-ovqat" in uz and "Basmati guruch 5 kg" in uz
   and "Главное меню" not in uz, "catalog in uzbek")
for url, words in [("/", ["Toifalar boʻyicha mavjud", "Bugun", "Boʻlimlar boʻyicha xodimlar"]),
                   ("/operations?type=out", ["Tovarni ombordan joʻnatish", "Soʻnggi joʻnatishlar", "Joʻnatish"]),
                   ("/inventory", ["Jami mavjud:", "Barcha joylar"]),
                   ("/locations", ["Yangi saqlash joyi", "A tokcha, 1-polka"]),
                   ("/history", ["Amal turi", "Qabul va joʻnatish"]),
                   ("/staff?dep=1", ["Xodimlar", "Aziz Karimov", "Katta omborchi", "Kunduzgi"])]:
    t = c.get(url).text
    ok(all(w in t for w in words), f"uzbek page {url}")
ok("Saqlash joyida tovar yetarli emas" in post("/operations", type="out", product=1, src=2, qty=99999).text,
   "uzbek error message")
ok("Tovar saqlandi" in post("/catalog", sku="UZ-1", name="Test", category=1).text, "uzbek flash")
ok("Xodim saqlandi" in post("/staff", full_name="Ali Valiyev", position="Omborchi", shift="Ночная", department=1).text,
   "staff form with translated shift label still saves")
c.get("/pref/lang/ru?next=/")
ok("Главное меню" in c.get("/catalog").text, "back to russian")
ok("lang=xx" not in c.get("/pref/lang/xx").headers.get("Set-Cookie", ""), "unknown language ignored")
ok(c.get("/pref/lang/uz?next=//evil.example").headers["Location"].endswith("/"), "no open redirect")
c.get("/pref/lang/ru")
r = c.get("/pref/theme/dark?next=/inventory")
ok("theme=dark" in r.headers.get("Set-Cookie", ""), "dark theme cookie")
ok('data-theme="dark"' in c.get("/").text and "#i-sun" in c.get("/").text, "dark theme applied, sun toggle shown")
c.get("/pref/theme/light")
ok('data-theme="light"' in c.get("/").text, "back to light theme")
# Роли по логину: admin — администратор, остальные логины — кладовщики
ok("Пользователи" not in c.get("/").text and c.get("/users").status_code == 404, "no users page")
cli = A.test_cli_runner()
res = cli.invoke(args=["create-user", "kassir"], input="longpass1\nlongpass1\n")
ok("Кладовщик" in res.output and q1("select role from users where username='kassir'") == "user",
   f"create-user with another login makes a storekeeper ({res.output.strip()[-80:]})")
ok(q1("select role from users where username='admin'") == "admin", "admin login is administrator")
res = cli.invoke(args=["create-user", "boss2", "--role", "admin"], input="longpass1\nlongpass1\n")
ok(q1("select role from users where username='boss2'") == "admin", "--role admin works")
ok(q1("select password_hash from users where username='kassir'") != "longpass1", "password stored hashed")

u = A.test_client()
t = re.search(r'name="csrf" value="(\w+)"', u.get("/login").text).group(1)
ok(u.post("/login", data={"csrf": t, "username": "kassir", "password": "longpass1"}).status_code == 302, "regular user logs in")
home = u.get("/")
t = re.search(r'name="csrf" value="(\w+)"', home.text).group(1)
menu = home.text.split("</nav>")[0]
ok(all(x in menu for x in ["Каталог", "Приёмка и отгрузка", "В наличии", "Места хранения"])
   and not any(x in menu for x in ["История перемещений", ">Сотрудники"]), "storekeeper menu has no history/staff")
ok("Сотрудники по отделам" not in home.text, "user dashboard has no staff chart")
for url in ["/history", "/staff"]:
    ok(u.get(url).status_code == 403, f"user blocked from {url}")
cat_page = u.get("/catalog?cat=1&edit=1").text
ok("Изменить" not in cat_page and 'class="modal-wrap"' not in cat_page and "Новый товар" in cat_page, "user: no edit links, edit ignored")
ok("Вся история" not in u.get("/operations").text, "user: no history link on operations")
r = u.post("/catalog?cat=1", data={"csrf": t, "sku": "USR-1", "name": "Товар пользователя", "category": 1}, follow_redirects=True)
ok("Товар сохранён" in r.text and q1("select count(*) from products where sku='USR-1'") == 1, "user can add a product")
ok(u.post("/catalog", data={"csrf": t, "id": 1, "sku": "FD-101", "name": "Взлом", "category": 1}).status_code == 403
   and q1("select name from products where id=1") != "Взлом", "user cannot edit a product")
ok(u.post("/catalog/1/delete", data={"csrf": t}).status_code == 403 and q1("select count(*) from products where id=1") == 1,
   "user cannot delete a product")
ok(u.post("/operations", data={"csrf": t, "type": "in", "product": 1, "dst": 2, "qty": 1}, follow_redirects=True).status_code == 200,
   "user can receive goods")

c.post("/logout", data={"csrf": tok})
ok(c.get("/").status_code == 302, "logout works")
ok(c.get("/pref/lang/uz?next=/login").status_code == 302 and "Ombor tizimiga kirish" in c.get("/login").text,
   "language switch works on login page")
c.get("/pref/lang/ru")

# Persistence after restart: new process, same DB
out = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, r'{ROOT}'); import app, flask; "
                      f"ctx=app.app.app_context(); ctx.push(); print(app.query('select qty from inventory where product_id=1 and location_id=2', one=True)['qty'], app.query('select count(*) c from products', one=True)['c'])"],
                     capture_output=True, text=True, env=os.environ)
ok(out.stdout.split() == [str(before + 5), "39"], f"data persists after restart ({out.stdout.strip()} {out.stderr[-200:]})")

# Upgrade of an old database (no catalog): demo data recreated, users kept
old = os.path.join(tempfile.mkdtemp(), "old.db")
con = sqlite3.connect(old)
con.executescript("""
CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL, created_at TEXT);
CREATE TABLE products (id INTEGER PRIMARY KEY, sku TEXT NOT NULL UNIQUE, name TEXT NOT NULL, created_at TEXT);
CREATE TABLE locations (id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, note TEXT NOT NULL DEFAULT '');
CREATE TABLE inventory (id INTEGER PRIMARY KEY, product_id INTEGER, location_id INTEGER, qty INTEGER);
CREATE TABLE operations (id INTEGER PRIMARY KEY, type TEXT, product_id INTEGER, qty INTEGER, from_location_id INTEGER, to_location_id INTEGER, user_id INTEGER, created_at TEXT);
INSERT INTO users (username, password_hash) VALUES ('boss', 'x');
INSERT INTO products (sku, name) VALUES ('BF-1001', 'Старый товар');
""")
con.commit(); con.close()
env = dict(os.environ, WMS_DB=old)
out = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, r'{ROOT}'); import app; "
                      f"ctx=app.app.app_context(); ctx.push(); q=lambda s: app.query(s, one=True)[0]; "
                      f"print(q('select count(*) from categories'), q('select count(*) from products'), q('select username || char(58) || role from users'), q('select count(*) from employees'))"],
                     capture_output=True, text=True, env=env)
ok(out.stdout.split() == ["7", "35", "boss:admin", "15"], f"old database upgraded, users kept as admins ({out.stdout.strip()} {out.stderr[-200:]})")
print("FAILED:" if fails else "ALL PASSED", fails)
sys.exit(1 if fails else 0)
