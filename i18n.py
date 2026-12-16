"""Переводы интерфейса: русский (основной) и узбекский (латиница).

Ключ — русская фраза из шаблона или кода, значение — узбекский перевод.
Фразы с {переменными} подставляются через str.format.
"""
from flask import has_request_context, request

LANGS = ("ru", "uz")

UZ = {
    # Меню и заголовки
    "Дашборд": "Dashbord",
    "Каталог": "Katalog",
    "Приёмка и отгрузка": "Qabul va joʻnatish",
    "В наличии": "Omborda mavjud",
    "Места хранения": "Saqlash joylari",
    "История перемещений": "Harakatlar tarixi",
    "Сотрудники": "Xodimlar",
    "Вход": "Kirish",
    "Главное меню": "Asosiy menyu",
    "Каталог товаров": "Tovarlar katalogi",
    "Меню": "Menyu",
    "Выйти": "Chiqish",
    "Язык": "Til",
    "Ночной режим": "Tungi rejim",
    "Дневной режим": "Kunduzgi rejim",

    # Операции
    "Приёмка": "Qabul",
    "Отгрузка": "Joʻnatish",
    "Перемещение": "Koʻchirish",
    "Приёмка проведена": "Qabul qilindi",
    "Отгрузка проведена": "Joʻnatildi",
    "Перемещение проведено": "Koʻchirildi",

    # Сообщения об ошибках и успехе
    "Неизвестный тип операции": "Nomaʼlum amal turi",
    "Выберите товар": "Tovarni tanlang",
    "Количество должно быть целым числом больше нуля": "Miqdor noldan katta butun son boʻlishi kerak",
    "Выберите место хранения": "Saqlash joyini tanlang",
    "Исходное и целевое место не должны совпадать": "Boshlangʻich va manzil joyi bir xil boʻlmasligi kerak",
    "Товар не найден": "Tovar topilmadi",
    "Недостаточно товара на месте хранения: доступно {n} шт.": "Saqlash joyida tovar yetarli emas: {n} dona mavjud",
    "Неверный товар или место хранения": "Notoʻgʻri tovar yoki saqlash joyi",
    "Неверный CSRF-токен. Обновите страницу и повторите.": "CSRF-token notoʻgʻri. Sahifani yangilab, qayta urinib koʻring.",
    "Неверный логин или пароль": "Login yoki parol notoʻgʻri",
    "SKU: 2–32 символа (латиница, цифры, дефис). Название: 2–120 символов.":
        "SKU: 2–32 belgi (lotin harflari, raqamlar, defis). Nomi: 2–120 belgi.",
    "Выберите категорию": "Toifani tanlang",
    "Товар сохранён": "Tovar saqlandi",
    "Товар {sku} удалён": "{sku} tovari oʻchirildi",
    "Удалить": "Oʻchirish",
    "Удалить товар {sku}? Остатки и записи в истории по нему тоже удалятся.":
        "{sku} tovarini oʻchirasizmi? Uning qoldiqlari va tarixdagi yozuvlari ham oʻchiriladi.",
    "Товар с SKU {sku} уже существует": "{sku} SKU kodli tovar allaqachon mavjud",
    "Код места должен быть в формате A-01-01": "Joy kodi A-01-01 formatida boʻlishi kerak",
    "Место {code} создано": "{code} joyi yaratildi",
    "Место {code} уже существует": "{code} joyi allaqachon mavjud",
    "ФИО: 3–80 символов. Должность: 2–60 символов.": "F.I.Sh.: 3–80 belgi. Lavozim: 2–60 belgi.",
    "Телефон: только цифры, пробелы, скобки и дефис, например +998 90 123-45-67":
        "Telefon: faqat raqamlar, boʻsh joy, qavslar va defis, masalan +998 90 123-45-67",
    "Выберите смену": "Smenani tanlang",
    "Выберите отдел": "Boʻlimni tanlang",
    "Сотрудник сохранён": "Xodim saqlandi",

    # Вход
    "Вход в систему склада": "Ombor tizimiga kirish",
    "Логин": "Login",
    "Пароль": "Parol",
    "Войти": "Kirish",
    "Пользователей ещё нет. Создайте первого в терминале:": "Hali foydalanuvchilar yoʻq. Birinchisini terminalda yarating:",

    # Общие
    "Найти": "Qidirish",
    "Операций пока нет": "Hozircha amallar yoʻq",
    "Дата": "Sana",
    "Операция": "Amal",
    "Товар": "Tovar",
    "Категория": "Toifa",
    "Кол-во": "Soni",
    "Откуда": "Qayerdan",
    "Куда": "Qayerga",
    "Пользователь": "Foydalanuvchi",
    "система": "tizim",
    "Место хранения": "Saqlash joyi",
    "В наличии, шт.": "Mavjud, dona",
    "Ничего нет в наличии": "Hech narsa mavjud emas",
    "— выберите место —": "— joyni tanlang —",
    "Нет данных": "Maʼlumot yoʻq",
    "Кольцевая диаграмма": "Halqa diagramma",
    "шт.": "dona",
    "чел.": "kishi",
    "Изменить": "Tahrirlash",
    "Сохранить": "Saqlash",
    "Отмена": "Bekor qilish",
    "Результаты поиска": "Qidiruv natijalari",
    "Название": "Nomi",

    # Дашборд
    "В наличии по категориям, шт.": "Toifalar boʻyicha mavjud, dona",
    "Отгрузки по категориям за {n} дней": "Toifalar boʻyicha joʻnatishlar, {n} kun",
    "Топ-5 товаров по отгрузкам, шт.": "Joʻnatish boʻyicha top-5 tovar, dona",
    "Заполненность мест хранения, шт.": "Saqlash joylarining bandligi, dona",
    "Сотрудники по отделам": "Boʻlimlar boʻyicha xodimlar",
    "Приёмка и отгрузка за {n} дней": "Soʻnggi {n} kundagi qabul va joʻnatish",
    "Сколько штук принято и отгружено по дням": "Kunlar boʻyicha qabul qilingan va joʻnatilgan tovarlar soni",
    "Принято": "Qabul qilindi",
    "Отгружено": "Joʻnatildi",
    "Баланс": "Balans",
    "Приёмка и отгрузка по дням": "Kunlar boʻyicha qabul va joʻnatish",
    "Сегодня": "Bugun",

    # Каталог
    "{items} товаров · {stock} шт. в наличии": "{items} ta tovar · {stock} dona mavjud",
    "Новый товар": "Yangi tovar",
    "Поиск по названию или SKU в категории «{name}»": "«{name}» toifasida nomi yoki SKU boʻyicha qidirish",
    "Поиск по названию или SKU во всём каталоге": "Butun katalogda nomi yoki SKU boʻyicha qidirish",
    "Товары не найдены": "Tovarlar topilmadi",
    "Закрыть окно": "Oynani yopish",
    "Закрыть": "Yopish",
    "Редактирование товара": "Tovarni tahrirlash",
    "— выберите категорию —": "— toifani tanlang —",
    "Количество меняется через «Приёмка и отгрузка», чтобы каждое изменение попало в историю.":
        "Miqdor «Qabul va joʻnatish» orqali oʻzgartiriladi — har bir oʻzgarish tarixga yoziladi.",

    # Места хранения и остатки
    "Код": "Kod",
    "Описание": "Tavsif",
    "Позиций": "Pozitsiyalar",
    "Содержимое": "Tarkibi",
    "Новое место хранения": "Yangi saqlash joyi",
    "Код места": "Joy kodi",
    "Стеллаж A, полка 1": "A tokcha, 1-polka",
    "Создать место": "Joy yaratish",
    "Что лежит на месте {code}": "{code} joyida nima bor",
    "Товар, SKU или место хранения": "Tovar, SKU yoki saqlash joyi",
    "Все места": "Barcha joylar",
    "Итого в наличии:": "Jami mavjud:",
    "шт. в {k} позициях": "dona, {k} ta pozitsiyada",

    # История
    "Товар или SKU": "Tovar yoki SKU",
    "Тип операции": "Amal turi",
    "Ничего не найдено": "Hech narsa topilmadi",

    # Сотрудники
    "{n} сотрудн.": "{n} xodim",
    "Поиск по ФИО, должности или телефону": "F.I.Sh., lavozim yoki telefon boʻyicha qidirish",
    "Поиск по ФИО, должности или телефону в отделе «{name}»": "«{name}» boʻlimida F.I.Sh., lavozim yoki telefon boʻyicha qidirish",
    "Все отделы": "Barcha boʻlimlar",
    "ФИО": "F.I.Sh.",
    "Должность": "Lavozim",
    "Отдел": "Boʻlim",
    "Телефон": "Telefon",
    "Смена": "Smena",
    "Работает с": "Ishga kirgan",
    "Сотрудники не найдены": "Xodimlar topilmadi",
    "Выберите отдел, чтобы увидеть его сотрудников": "Xodimlarini koʻrish uchun boʻlimni tanlang",
    "Редактирование сотрудника": "Xodimni tahrirlash",
    "Новый сотрудник": "Yangi xodim",
    "— выберите отдел —": "— boʻlimni tanlang —",
    "Кладовщик": "Omborchi",

    # Приёмка и отгрузка
    "Выберите товар, место и количество — товар поступит на склад.":
        "Tovar, joy va miqdorni tanlang — tovar omborga qabul qilinadi.",
    "Выберите товар, место и количество — товар уйдёт со склада.":
        "Tovar, joy va miqdorni tanlang — tovar ombordan joʻnatiladi.",
    "Категории товаров": "Tovar toifalari",
    "{n} шт. в наличии": "{n} dona mavjud",
    "В этой категории нет товаров": "Bu toifada tovarlar yoʻq",
    "Приёмка товара на склад": "Tovarni omborga qabul qilish",
    "Отгрузка товара со склада": "Tovarni ombordan joʻnatish",
    "Выберите товар слева": "Chapdan tovarni tanlang",
    "Куда положить": "Qayerga qoʻyish",
    "Откуда взять": "Qayerdan olish",
    "Количество, шт.": "Miqdor, dona",
    "Меньше": "Kamroq",
    "Больше": "Koʻproq",
    "Выберите товар и место — покажем, сколько в наличии": "Tovar va joyni tanlang — qancha mavjudligini koʻrsatamiz",
    "Провести приёмку": "Qabul qilish",
    "Провести отгрузку": "Joʻnatish",
    "Последние приёмки": "Soʻnggi qabullar",
    "Последние отгрузки": "Soʻnggi joʻnatishlar",
    "Вся история": "Butun tarix",
    "В наличии на этом месте: {n} шт.": "Bu joyda mavjud: {n} dona",
    "Подтвердить операцию?": "Amalni tasdiqlaysizmi?",
}

# Справочные данные из базы (категории, отделы, должности, демо-товары и т. п.).
# Показываются по-узбекски; в базе и в формах редактирования хранятся как есть.
DATA_UZ = {
    # Категории
    "Еда": "Oziq-ovqat", "Электроника": "Elektronika", "Одежда": "Kiyim-kechak", "Косметика": "Kosmetika",
    "Игрушки": "Oʻyinchoqlar", "Садовые принадлежности": "Bogʻ anjomlari", "Товары для дома": "Uy-roʻzgʻor buyumlari",
    # Отделы
    "Приёмка": "Qabul", "Отгрузка": "Joʻnatish", "Складской учёт": "Ombor hisobi",
    "Логистика": "Logistika", "Администрация": "Maʼmuriyat",
    # Смены
    "Дневная": "Kunduzgi", "Ночная": "Tungi",
    # Должности
    "Старший кладовщик": "Katta omborchi", "Кладовщик": "Omborchi", "Грузчик": "Yuk tashuvchi",
    "Старший комплектовщик": "Katta komplektlovchi", "Комплектовщик": "Komplektlovchi", "Учётчик": "Hisobchi",
    "Оператор WMS": "WMS operatori", "Логист": "Logist", "Водитель погрузчика": "Yuklagich haydovchisi",
    "Начальник склада": "Ombor mudiri", "Менеджер по персоналу": "Kadrlar menejeri", "Бухгалтер": "Buxgalter",
    # Демо-сотрудники
    "Азиз Каримов": "Aziz Karimov", "Дилноза Юсупова": "Dilnoza Yusupova", "Сардор Рахимов": "Sardor Rahimov",
    "Бобур Турсунов": "Bobur Tursunov", "Мадина Исмоилова": "Madina Ismoilova", "Жасур Хамидов": "Jasur Hamidov",
    "Нодира Ахмедова": "Nodira Axmedova", "Гулнора Саидова": "Gulnora Saidova", "Ильхом Назаров": "Ilhom Nazarov",
    "Тимур Абдуллаев": "Timur Abdullayev", "Отабек Эргашев": "Otabek Ergashev", "Фаррух Усмонов": "Farrux Usmonov",
    "Шахзода Мирзаева": "Shahzoda Mirzayeva", "Камола Рашидова": "Kamola Rashidova", "Севара Холматова": "Sevara Xolmatova",
    # Демо-товары
    "Рис басмати 5 кг": "Basmati guruch 5 kg", "Масло подсолнечное 1 л": "Kungaboqar yogʻi 1 l",
    "Макароны спагетти 500 г": "Spagetti makaron 500 g", "Чай зелёный, 100 пакетиков": "Koʻk choy, 100 paket",
    "Мёд натуральный 500 г": "Tabiiy asal 500 g",
    "Ноутбук Lenovo IdeaPad 3": "Lenovo IdeaPad 3 noutbuki", "Монитор Samsung 24\"": "Samsung 24\" monitori",
    "Наушники JBL Tune 510": "JBL Tune 510 quloqchinlari", "Роутер TP-Link Archer C6": "TP-Link Archer C6 routeri",
    "Флешка Kingston 64 ГБ": "Kingston 64 GB fleshka",
    "Футболка хлопковая": "Paxta futbolka", "Джинсы мужские": "Erkaklar jinsi shimi", "Куртка зимняя": "Qishki kurtka",
    "Кроссовки беговые": "Yugurish krossovkalari", "Шапка вязаная": "Toʻqilgan shapka",
    "Крем для рук 75 мл": "Qoʻl kremi 75 ml", "Шампунь 400 мл": "Shampun 400 ml", "Зубная паста 100 мл": "Tish pastasi 100 ml",
    "Гель для душа 250 мл": "Dush geli 250 ml", "Солнцезащитный крем SPF 50": "Quyoshdan himoya kremi SPF 50",
    "Конструктор, 500 деталей": "Konstruktor, 500 detal", "Мягкий медведь 40 см": "Yumshoq ayiqcha 40 sm",
    "Машинка на радиоуправлении": "Radio boshqariladigan mashinka", "Пазл, 1000 элементов": "Pazl, 1000 boʻlak",
    "Настольная игра для всей семьи": "Butun oila uchun stol oʻyini",
    "Лопата штыковая": "Bel kurak", "Шланг поливочный 20 м": "Sugʻorish shlangi 20 m", "Секатор садовый": "Bogʻ sekatori",
    "Семена томатов": "Pomidor urugʻlari", "Лейка 10 л": "Suv sepgich 10 l",
    "Набор кастрюль, 3 шт.": "Qozonlar toʻplami, 3 dona", "Полотенце банное": "Hammom sochigʻi",
    "Лампа настольная LED": "LED stol chirogʻi", "Комплект постельного белья": "Choyshab toʻplami", "Сковорода 28 см": "Tova 28 sm",
    # Описания мест хранения
    "Стеллаж A, полка 1": "A tokcha, 1-polka", "Стеллаж A, полка 2": "A tokcha, 2-polka",
    "Стеллаж A, секция 2": "A tokcha, 2-seksiya", "Стеллаж B, полка 1": "B tokcha, 1-polka",
    "Стеллаж B, полка 2": "B tokcha, 2-polka", "Стеллаж C, полка 1": "C tokcha, 1-polka",
    "Стеллаж C, полка 2": "C tokcha, 2-polka", "Зона крупногабарита": "Yirik yuklar zonasi",
}


def lang():
    """Язык из cookie; по умолчанию русский."""
    value = request.cookies.get("lang") if has_request_context() else None
    return value if value in LANGS else "ru"


def tr(text, **kw):
    """Перевод фразы интерфейса."""
    if lang() == "uz":
        text = UZ.get(text, text)
    return text.format(**kw) if kw else text


def tr_data(value):
    """Перевод справочного значения из базы; неизвестное показывается как есть."""
    if value and lang() == "uz":
        return DATA_UZ.get(value, value)
    return value
