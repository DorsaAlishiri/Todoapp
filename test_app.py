"""
آزمون‌های خودکار برنامه مدیریت وظایف (Todo App) - فاز دوم درس مهندسی نرم‌افزار

اجرا (از ریشه پروژه):
    python -m unittest -v

هر آزمون با شناسه TC-xx مطابق سند «موارد آزمون» نام‌گذاری شده است.
هر آزمون روی یک پایگاه داده موقت و مستقل اجرا می‌شود و به tasks.db واقعی دست نمی‌زند.
"""
import inspect
import os
import re
import sqlite3
import tempfile
import unittest
from unittest import mock

import app as app_module
import database

# مسیر پیش‌فرض پایگاه داده پیش از آنکه آزمون‌ها آن را تغییر دهند
DEFAULT_DB_PATH = database.DB_PATH

MAX_SQLITE_INT = 2 ** 63 - 1


class TodoTestCase(unittest.TestCase):
    """کلاس پایه: پایگاه داده موقت، کلاینت آزمون و توابع کمکی."""

    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.db_path = handle.name
        self.addCleanup(self._remove_db)
        database.DB_PATH = self.db_path
        database.init_db()
        app_module.app.config["TESTING"] = True
        # خطاهای پیش‌بینی‌نشده به‌صورت پاسخ 500 دیده شوند (مثل اجرای واقعی)
        app_module.app.config["PROPAGATE_EXCEPTIONS"] = False
        self.client = app_module.app.test_client()

    def _remove_db(self):
        database.DB_PATH = DEFAULT_DB_PATH
        try:
            os.unlink(self.db_path)
        except OSError:
            pass

    # ---------- توابع کمکی ----------
    def post(self, url, data=None, follow_redirects=False, csrf=True):
        """ارسال POST؛ توکن CSRF مثل فرم‌های واقعی همراه درخواست می‌شود."""
        payload = dict(data or {})
        if csrf:
            with self.client.session_transaction() as sess:
                token = sess.setdefault("csrf_token", "test-token-123")
            payload["csrf_token"] = token
        return self.client.post(url, data=payload,
                                follow_redirects=follow_redirects)

    def add(self, title="وظیفه نمونه", description="توضیح نمونه"):
        return self.post("/add", {"title": title, "description": description})

    def count(self):
        return len(database.get_all_tasks())

    @staticmethod
    def text(resp):
        return resp.get_data(as_text=True)


class CreateTaskTests(TodoTestCase):
    """ایجاد وظیفه و اعتبارسنجی (Equivalence Partitioning و Boundary Value Analysis)."""

    def test_TC01_add_valid_task(self):
        """TC-01 ثبت وظیفه با عنوان و توضیحات معتبر (EP - کلاس معتبر)"""
        resp = self.post("/add", {"title": "خرید نان", "description": "از نانوایی"},
                         follow_redirects=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("وظیفه با موفقیت ثبت شد", self.text(resp))
        task = database.get_task(1)
        self.assertEqual(task["title"], "خرید نان")
        self.assertEqual(task["description"], "از نانوایی")
        self.assertEqual(task["status"], "pending")
        self.assertRegex(task["created_at"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")

    def test_TC02_add_task_without_description(self):
        """TC-02 ثبت وظیفه بدون توضیحات (EP - فیلد اختیاری خالی)"""
        resp = self.post("/add", {"title": "Buy milk", "description": ""})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.count(), 1)
        self.assertEqual(database.get_task(1)["description"], "")

    def test_TC03_reject_empty_title(self):
        """TC-03 رد عنوان خالی (EP - کلاس نامعتبر: خالی)"""
        resp = self.post("/add", {"title": "", "description": "x"})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("عنوان وظیفه نمی‌تواند خالی باشد", self.text(resp))
        self.assertEqual(self.count(), 0)

    def test_TC04_reject_whitespace_title(self):
        """TC-04 رد عنوان فقط فاصله (EP - کلاس نامعتبر: فاصله)"""
        resp = self.post("/add", {"title": "     ", "description": ""})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(self.count(), 0)

    def test_TC05_reject_symbol_only_title(self):
        """TC-05 رد عنوان فقط علامت (EP - کلاس نامعتبر: بدون حرف و عدد)"""
        for title in ("!!!", "---", "؟؟؟"):
            resp = self.post("/add", {"title": title, "description": ""})
            self.assertEqual(resp.status_code, 400, title)
            self.assertIn("حداقل شامل یک حرف یا عدد", self.text(resp))
        self.assertEqual(self.count(), 0)

    def test_TC06_title_length_1_accepted(self):
        """TC-06 عنوان با ۱ کاراکتر پذیرفته شود (BVA - حد پایین معتبر)"""
        resp = self.post("/add", {"title": "a", "description": ""})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.count(), 1)

    def test_TC07_title_length_100_accepted(self):
        """TC-07 عنوان با ۱۰۰ کاراکتر پذیرفته شود (BVA - حد بالای معتبر)"""
        resp = self.post("/add", {"title": "a" * 100, "description": ""})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(len(database.get_task(1)["title"]), 100)

    def test_TC08_title_length_101_rejected(self):
        """TC-08 عنوان با ۱۰۱ کاراکتر رد شود (BVA - بالاتر از حد مجاز)"""
        resp = self.post("/add", {"title": "a" * 101, "description": ""})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("بیشتر از 100", self.text(resp))
        self.assertEqual(self.count(), 0)

    def test_TC09_description_length_500_accepted(self):
        """TC-09 توضیحات با ۵۰۰ کاراکتر پذیرفته شود (BVA - حد بالای معتبر)"""
        resp = self.post("/add", {"title": "ok", "description": "d" * 500})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(len(database.get_task(1)["description"]), 500)

    def test_TC10_description_length_501_rejected(self):
        """TC-10 توضیحات با ۵۰۱ کاراکتر رد شود (BVA - بالاتر از حد مجاز)"""
        resp = self.post("/add", {"title": "ok", "description": "d" * 501})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("بیشتر از 500", self.text(resp))
        self.assertEqual(self.count(), 0)


class ViewTaskTests(TodoTestCase):
    """مشاهده فهرست وظایف."""

    def test_TC11_empty_list_message(self):
        """TC-11 نمایش پیام مناسب هنگام خالی بودن فهرست"""
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("هنوز وظیفه‌ای ثبت نشده است", self.text(resp))

    def test_TC12_list_shows_all_fields_newest_first(self):
        """TC-12 نمایش چند وظیفه با همه فیلدها و ترتیب جدیدترین‌ها اول"""
        self.add("وظیفه اول", "توضیح اول")
        self.add("وظیفه دوم", "توضیح دوم")
        self.add("وظیفه سوم", "")
        html = self.text(self.client.get("/"))
        for expected in ("وظیفه اول", "توضیح اول", "وظیفه دوم", "وظیفه سوم",
                         "انجام‌نشده", "شناسه: 3", "زمان ایجاد"):
            self.assertIn(expected, html)
        self.assertRegex(html, r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
        self.assertLess(html.index("وظیفه سوم"), html.index("وظیفه دوم"))
        self.assertLess(html.index("وظیفه دوم"), html.index("وظیفه اول"))


class EditToggleDeleteTests(TodoTestCase):
    """ویرایش، تغییر وضعیت و حذف."""

    def test_TC13_edit_valid(self):
        """TC-13 ویرایش معتبر عنوان و توضیحات"""
        self.add("قدیمی", "توضیح قدیمی")
        resp = self.post("/edit/1", {"title": "جدید", "description": "توضیح جدید"},
                         follow_redirects=True)
        self.assertIn("با موفقیت ویرایش شد", self.text(resp))
        task = database.get_task(1)
        self.assertEqual((task["title"], task["description"]), ("جدید", "توضیح جدید"))

    def test_TC14_edit_invalid_keeps_old_data(self):
        """TC-14 ویرایش با عنوان نامعتبر رد شود و داده قبلی حفظ شود"""
        self.add("قدیمی", "توضیح")
        resp = self.post("/edit/1", {"title": "   ", "description": "تغییر"})
        self.assertEqual(resp.status_code, 400)
        task = database.get_task(1)
        self.assertEqual((task["title"], task["description"]), ("قدیمی", "توضیح"))

    def test_TC15_toggle_status_both_directions(self):
        """TC-15 تغییر وضعیت از انجام‌نشده به انجام‌شده و بالعکس"""
        self.add()
        self.post("/toggle/1")
        self.assertEqual(database.get_task(1)["status"], "done")
        self.post("/toggle/1")
        self.assertEqual(database.get_task(1)["status"], "pending")

    def test_TC16_delete_only_target(self):
        """TC-16 حذف موفق یک وظیفه بدون تأثیر بر وظایف دیگر"""
        self.add("اول")
        self.add("دوم")
        resp = self.post("/delete/1", follow_redirects=True)
        self.assertIn("وظیفه حذف شد", self.text(resp))
        self.assertIsNone(database.get_task(1))
        self.assertEqual(database.get_task(2)["title"], "دوم")


class InvalidOperationTests(TodoTestCase):
    """مدیریت عملیات نامعتبر."""

    def test_TC17_nonexistent_ids(self):
        """TC-17 شناسه ناموجود (۰ و ۹۹۹) در ویرایش، تغییر وضعیت و حذف (BVA)"""
        self.add()
        for task_id in (0, 999):
            for method, url in (("get", f"/edit/{task_id}"),
                                ("post", f"/edit/{task_id}"),
                                ("post", f"/toggle/{task_id}"),
                                ("post", f"/delete/{task_id}")):
                if method == "get":
                    resp = self.client.get(url, follow_redirects=True)
                else:
                    resp = self.post(url, {"title": "x", "description": ""},
                                     follow_redirects=True)
                self.assertEqual(resp.status_code, 200, url)
                self.assertIn("وجود ندارد", self.text(resp), url)
        self.assertEqual(self.count(), 1)

    def test_TC18_huge_id_handled(self):
        """TC-18 شناسه بسیار بزرگ (2^63) نباید خطای سرور ایجاد کند (BVA - حد بالا)"""
        huge = MAX_SQLITE_INT + 1
        for method, url in (("get", f"/edit/{huge}"),
                            ("post", f"/toggle/{huge}"),
                            ("post", f"/delete/{huge}")):
            if method == "get":
                resp = self.client.get(url, follow_redirects=True)
            else:
                resp = self.post(url, follow_redirects=True)
            self.assertLess(resp.status_code, 500, f"{url} -> {resp.status_code}")
            self.assertIn("وجود ندارد", self.text(resp), url)

    def test_TC19_get_on_post_only_routes(self):
        """TC-19 درخواست GET به مسیرهای حذف و تغییر وضعیت مجاز نباشد"""
        self.add()
        for url in ("/delete/1", "/toggle/1"):
            resp = self.client.get(url, follow_redirects=True)
            self.assertIn("مجاز نیست", self.text(resp), url)
        self.assertIsNotNone(database.get_task(1))
        self.assertEqual(database.get_task(1)["status"], "pending")


class PersistenceTests(TodoTestCase):
    """ماندگاری اطلاعات."""

    def test_TC20_data_survives_restart(self):
        """TC-20 ماندگاری داده‌ها (افزودن، ویرایش، وضعیت، حذف) پس از اجرای مجدد برنامه"""
        self.add("ماندگار اول", "d1")
        self.add("ماندگار دوم", "d2")
        self.add("حذفی", "")
        self.post("/edit/1", {"title": "ماندگار ویرایش‌شده", "description": "d1x"})
        self.post("/toggle/2")
        self.post("/delete/3")
        # شبیه‌سازی اجرای مجدد: init_db دوباره، کلاینت و نشست جدید
        database.init_db()
        fresh = app_module.app.test_client()
        html = self.text(fresh.get("/"))
        self.assertIn("ماندگار ویرایش‌شده", html)
        self.assertIn("ماندگار دوم", html)
        self.assertNotIn("حذفی", html)
        self.assertEqual(database.get_task(2)["status"], "done")
        self.assertEqual(self.count(), 2)


class SecurityAndRobustnessTests(TodoTestCase):
    """امنیت و پایداری."""

    def test_TC21_html_is_escaped(self):
        """TC-21 عنوان حاوی تگ HTML به‌صورت متن نمایش داده شود (جلوگیری از XSS)"""
        payload = "<script>alert(1)</script>"
        self.post("/add", {"title": payload, "description": "<b>bold</b>"})
        html = self.text(self.client.get("/"))
        self.assertNotIn(payload, html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertNotIn("<b>bold</b>", html)

    def test_TC22_sql_injection_stored_literally(self):
        """TC-22 ورودی حاوی دستور SQL فقط به‌صورت متن ذخیره شود (جلوگیری از SQL Injection)"""
        payload = "x'); DROP TABLE tasks;--"
        self.post("/add", {"title": payload, "description": "' OR '1'='1"})
        self.assertEqual(database.get_task(1)["title"], payload)
        self.add("بعد از حمله")
        self.assertEqual(self.count(), 2)

    def test_TC23_reject_newline_in_title(self):
        """TC-23 عنوان حاوی خط جدید یا تب رد شود (EP - کلاس نامعتبر: کاراکتر کنترلی)"""
        for title in ("خط اول\nخط دوم", "با\tتب"):
            resp = self.post("/add", {"title": title, "description": ""})
            self.assertEqual(resp.status_code, 400, repr(title))
        self.assertEqual(self.count(), 0)

    def test_TC24_unknown_url_has_no_stale_flash(self):
        """TC-24 مسیر ناموجود (مثل favicon.ico) خطای 404 بدهد و پیام باقی‌مانده در نشست نسازد"""
        resp = self.client.get("/favicon.ico")
        self.assertEqual(resp.status_code, 404)
        with self.client.session_transaction() as sess:
            self.assertFalse(sess.get("_flashes"))
        html = self.text(self.client.get("/"))
        self.assertNotIn("صفحه موردنظر پیدا نشد", html)

    def test_TC25_post_without_csrf_token_rejected(self):
        """TC-25 درخواست POST بدون توکن CSRF رد شود و داده تغییر نکند"""
        resp = self.post("/add", {"title": "حمله", "description": ""}, csrf=False)
        self.assertIn(resp.status_code, (400, 403))
        self.assertEqual(self.count(), 0)
        self.add("قانونی")
        resp = self.post("/delete/1", csrf=False)
        self.assertIn(resp.status_code, (400, 403))
        self.assertIsNotNone(database.get_task(1))

    def test_TC26_oversized_request_rejected(self):
        """TC-26 درخواست با حجم بسیار زیاد با کد 413 رد شود"""
        resp = self.post("/add", {"title": "x", "description": "a" * 50000})
        self.assertEqual(resp.status_code, 413)
        self.assertEqual(self.count(), 0)

    def test_TC27_secure_configuration(self):
        """TC-27 کلید محرمانه ثابت در کد نباشد و debug=True در اجرای برنامه فعال نباشد"""
        self.assertNotEqual(app_module.app.secret_key, "change-this-secret-key")
        self.assertGreaterEqual(len(app_module.app.secret_key), 16)
        source = inspect.getsource(app_module)
        self.assertNotIn("debug=True", source.replace(" ", ""))

    def test_TC28_database_path_is_absolute(self):
        """TC-28 مسیر پایگاه داده مستقل از پوشه اجرای برنامه باشد (مسیر مطلق)"""
        self.assertTrue(os.path.isabs(DEFAULT_DB_PATH), DEFAULT_DB_PATH)

    def test_TC29_connections_are_closed(self):
        """TC-29 اتصال‌های پایگاه داده پس از هر عملیات بسته شوند (نشت منبع)"""
        opened = []
        real_connect = sqlite3.connect

        class TrackedConnection(sqlite3.Connection):
            was_closed = False

            def close(self):
                self.was_closed = True
                super().close()

        def tracking_connect(*args, **kwargs):
            conn = real_connect(*args, factory=TrackedConnection, **kwargs)
            opened.append(conn)
            return conn

        with mock.patch("sqlite3.connect", side_effect=tracking_connect):
            task_id = database.add_task("اتصال", "")
            database.get_all_tasks()
            database.get_task(task_id)
            database.update_task(task_id, "اتصال2", "")
            database.toggle_status(task_id)
            database.delete_task(task_id)
        self.assertGreaterEqual(len(opened), 6)
        self.assertTrue(all(c.was_closed for c in opened),
                        "برخی اتصال‌ها بسته نشده‌اند")


class EndToEndTests(TodoTestCase):
    """جریان کامل کاربر از طریق فرم‌های واقعی صفحه (با توکن CSRF داخل HTML)."""

    TOKEN_RE = re.compile(r'name="csrf_token" value="([^"]+)"')

    def test_TC30_full_flow_through_real_forms(self):
        """TC-30 جریان کامل ثبت، ویرایش، تغییر وضعیت و حذف با توکن موجود در فرم‌های صفحه"""
        client = app_module.app.test_client()   # نشست تازه، بدون دستکاری

        def token_from(url):
            match = self.TOKEN_RE.search(client.get(url).get_data(as_text=True))
            self.assertIsNotNone(match, f"فرم {url} توکن CSRF ندارد")
            return match.group(1)

        resp = client.post("/add", data={"title": "جریان کامل", "description": "d",
                                         "csrf_token": token_from("/add")})
        self.assertEqual(resp.status_code, 302)
        resp = client.post("/edit/1", data={"title": "ویرایش‌شده", "description": "",
                                            "csrf_token": token_from("/edit/1")})
        self.assertEqual(resp.status_code, 302)
        resp = client.post("/toggle/1", data={"csrf_token": token_from("/")})
        self.assertEqual(resp.status_code, 302)
        task = database.get_task(1)
        self.assertEqual((task["title"], task["status"]), ("ویرایش‌شده", "done"))
        resp = client.post("/delete/1", data={"csrf_token": token_from("/")})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(self.count(), 0)

class PriorityTests(TodoTestCase):
    """فاز سوم: قابلیت اولویت وظایف (Task Priority) و سازگاری با داده‌های نسخه قبلی."""

    DEFAULT_OPTION_RE = re.compile(r'<option value="([a-z]+)" selected>')
    OLD_SCHEMA = (
        "CREATE TABLE tasks ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, "
        "description TEXT, status TEXT NOT NULL DEFAULT 'pending', "
        "created_at TEXT NOT NULL)"
    )

    def use_old_version_database(self):
        """یک پایگاه داده با ساختار نسخه v1.0.0 (بدون ستون priority) می‌سازد و فعال می‌کند."""
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        conn = sqlite3.connect(handle.name)
        conn.execute(self.OLD_SCHEMA)
        conn.executemany(
            "INSERT INTO tasks (title, description, status, created_at) VALUES (?, ?, ?, ?)",
            [("قدیمی اول", "توضیح اول", "pending", "2026-11-01 10:00:00"),
             ("قدیمی دوم", "", "done", "2026-11-02 11:30:00"),
             ("قدیمی سوم", "توضیح سوم", "pending", "2026-11-03 12:45:00")])
        conn.commit()
        conn.close()
        database.DB_PATH = handle.name
        return handle.name

    def test_TC31_default_priority_is_medium(self):
        """TC-31 ثبت وظیفه با اولویت پیش‌فرض: Medium اختصاص یابد و در دیتابیس ذخیره شود"""
        # فرم افزودن باید Medium را از پیش انتخاب‌شده نشان دهد
        form_html = self.text(self.client.get("/add"))
        selected = self.DEFAULT_OPTION_RE.findall(form_html)
        self.assertEqual(selected, ["medium"])
        # ارسال فرم دقیقاً با مقدار پیش‌فرض همان فرم
        resp = self.post("/add", {"title": "پیش‌فرض", "description": "",
                                  "priority": selected[0]})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(database.get_task(1)["priority"], "medium")
        # اگر فیلد اولویت اصلاً ارسال نشود هم Medium ذخیره شود
        self.post("/add", {"title": "بدون فیلد اولویت", "description": ""})
        self.assertEqual(database.get_task(2)["priority"], "medium")
        self.assertIn("Medium", self.text(self.client.get("/")))

    def test_TC32_edit_priority_medium_to_high(self):
        """TC-32 تغییر اولویت از Medium به High: ذخیره در دیتابیس و نمایش در فهرست"""
        self.add("وظیفه برای ویرایش", "d")
        self.assertEqual(database.get_task(1)["priority"], "medium")
        resp = self.post("/edit/1", {"title": "وظیفه برای ویرایش", "description": "d",
                                     "priority": "high"}, follow_redirects=True)
        self.assertIn("با موفقیت ویرایش شد", self.text(resp))
        self.assertEqual(database.get_task(1)["priority"], "high")
        html = self.text(self.client.get("/"))
        self.assertIn("High", html)
        self.assertNotIn("Medium", html)

    def test_TC33_upgrade_keeps_old_tasks_with_medium_priority(self):
        """TC-33 ارتقا از ساختار نسخه قبلی: وظایف حفظ شوند و اولویت همه‌ی آن‌ها Medium باشد"""
        self.use_old_version_database()
        database.init_db()      # همان کاری که هنگام اجرای نسخه جدید انجام می‌شود
        tasks = {t["id"]: t for t in database.get_all_tasks()}
        self.assertEqual(len(tasks), 3)
        self.assertEqual(tasks[1]["title"], "قدیمی اول")
        self.assertEqual(tasks[1]["description"], "توضیح اول")
        self.assertEqual(tasks[1]["created_at"], "2026-11-01 10:00:00")
        self.assertEqual(tasks[2]["status"], "done")
        self.assertTrue(all(t["priority"] == "medium" for t in tasks.values()))
        html = self.text(self.client.get("/"))
        for title in ("قدیمی اول", "قدیمی دوم", "قدیمی سوم"):
            self.assertIn(title, html)
        self.assertEqual(html.count("Medium"), 3)

    def test_TC34_migration_is_repeatable_and_keeps_new_data(self):
        """TC-34 اجرای مجدد مهاجرت بی‌خطر باشد و اولویت‌های تغییرداده‌شده را برنگرداند"""
        self.use_old_version_database()
        database.init_db()
        database.update_task(1, "قدیمی اول", "توضیح اول", "high")
        database.init_db()
        database.init_db()
        self.assertEqual(len(database.get_all_tasks()), 3)
        self.assertEqual(database.get_task(1)["priority"], "high")
        self.assertEqual(database.get_task(2)["priority"], "medium")
        with database.db_session() as conn:
            columns = [r["name"] for r in conn.execute("PRAGMA table_info(tasks)")]
        self.assertEqual(columns.count("priority"), 1)

    def test_TC35_invalid_priority_rejected(self):
        """TC-35 اولویت نامعتبر (غیر از Low/Medium/High) در ثبت و ویرایش رد شود (EP)"""
        for bad in ("urgent", "HIGH", "", "5"):
            resp = self.post("/add", {"title": "x", "description": "", "priority": bad})
            self.assertEqual(resp.status_code, 400, repr(bad))
            self.assertIn("اولویت نامعتبر", self.text(resp))
        self.assertEqual(self.count(), 0)
        self.add("سالم")
        resp = self.post("/edit/1", {"title": "تغییر", "description": "", "priority": "urgent"})
        self.assertEqual(resp.status_code, 400)
        task = database.get_task(1)
        self.assertEqual((task["title"], task["priority"]), ("سالم", "medium"))
        with self.assertRaises(ValueError):
            database.add_task("x", "", "urgent")
        for value, label in (("low", "Low"), ("medium", "Medium"), ("high", "High")):
            self.post("/add", {"title": label, "description": "", "priority": value})
        self.assertEqual([t["priority"] for t in database.get_all_tasks()][:3],
                         ["high", "medium", "low"])
if __name__ == "__main__":
    unittest.main(verbosity=2)