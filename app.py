"""برنامه تحت وب مدیریت وظایف (Todo App) با Flask و SQLite."""
import os
import secrets
import unicodedata

from flask import (
    Flask, render_template, request, redirect, url_for, flash, session, abort
)

import database

app = Flask(__name__)

# کلید محرمانه از متغیر محیطی SECRET_KEY خوانده می‌شود؛
# اگر تعریف نشده باشد، در هر اجرا یک کلید تصادفی ساخته می‌شود.
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
# جلوگیری از پردازش درخواست‌های بسیار حجیم (۱۶ کیلوبایت کافی است)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

MAX_TITLE_LEN = 100
MAX_DESC_LEN = 500

STATUS_LABELS = {
    database.STATUS_PENDING: "انجام‌نشده",
    database.STATUS_DONE: "انجام‌شده",
}

PRIORITY_LABELS = {
    database.PRIORITY_LOW: "Low",
    database.PRIORITY_MEDIUM: "Medium",
    database.PRIORITY_HIGH: "High",
}


# ----------------------------------------------------------------- امنیت
def get_csrf_token():
    """توکن CSRF نشست جاری را برمی‌گرداند (در صورت نبودن می‌سازد)."""
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


app.jinja_env.globals["csrf_token"] = get_csrf_token


@app.before_request
def protect_from_csrf():
    """هر درخواست POST باید توکن CSRF معتبر همراه داشته باشد."""
    if request.method != "POST":
        return
    sent = request.form.get("csrf_token", "")
    expected = session.get("csrf_token", "")
    if not expected or not secrets.compare_digest(
            sent.encode("utf-8"), expected.encode("utf-8")):
        abort(403)


# ------------------------------------------------------------ اعتبارسنجی
def has_control_chars(text, allow_newlines=False):
    """وجود کاراکتر کنترلی نامرئی را بررسی می‌کند."""
    allowed = ("\n", "\r", "\t") if allow_newlines else ()
    return any(
        unicodedata.category(ch) == "Cc" and ch not in allowed
        for ch in text
    )


def validate_task(title, description, priority=None):
    """لیست خطاها را برمی‌گرداند؛ اگر خالی بود یعنی ورودی معتبر است."""
    errors = []
    if not title:
        errors.append("عنوان وظیفه نمی‌تواند خالی باشد.")
    elif not any(ch.isalnum() for ch in title):
        errors.append("عنوان باید حداقل شامل یک حرف یا عدد باشد.")
    elif len(title) > MAX_TITLE_LEN:
        errors.append(f"عنوان نباید بیشتر از {MAX_TITLE_LEN} کاراکتر باشد.")
    elif has_control_chars(title):
        errors.append("عنوان نباید شامل خط جدید، تب یا کاراکتر کنترلی باشد.")

    if len(description) > MAX_DESC_LEN:
        errors.append(f"توضیحات نباید بیشتر از {MAX_DESC_LEN} کاراکتر باشد.")
    elif has_control_chars(description, allow_newlines=True):
        errors.append("توضیحات شامل کاراکتر نامعتبر است.")

    if priority is not None and priority not in database.PRIORITIES:
        errors.append("اولویت نامعتبر است؛ یکی از Low، Medium یا High را انتخاب کنید.")
    return errors


def read_form():
    """
    عنوان، توضیحات و اولویت فرم را برمی‌گرداند.
    اگر فیلد اولویت در فرم نباشد، اولویت None است (یعنی «تعیین‌نشده»).
    """
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    priority = request.form.get("priority")
    return title, description, priority


def form_context(title, description, priority):
    """متغیرهای مشترک قالب فرم‌ها (اولویت انتخاب‌شده و فهرست گزینه‌ها)."""
    selected = priority if priority in database.PRIORITIES else database.DEFAULT_PRIORITY
    return {
        "title": title,
        "description": description,
        "selected_priority": selected,
        "priority_labels": PRIORITY_LABELS,
    }


# ---------------------------------------------------------------- مسیرها
@app.route("/")
def index():
    tasks = database.get_all_tasks()
    return render_template("index.html", tasks=tasks, labels=STATUS_LABELS,
                           priority_labels=PRIORITY_LABELS)


@app.route("/add", methods=["GET", "POST"])
def add():
    if request.method == "POST":
        title, description, priority = read_form()
        errors = validate_task(title, description, priority)
        if errors:
            for error in errors:
                flash(error, "error")
            return (
                render_template("add.html",
                                **form_context(title, description, priority)),
                400,
            )

        database.add_task(title, description,
                          priority or database.DEFAULT_PRIORITY)
        flash("وظیفه با موفقیت ثبت شد.", "success")
        return redirect(url_for("index"))

    return render_template("add.html", **form_context("", "", None))


@app.route("/edit/<int:task_id>", methods=["GET", "POST"])
def edit(task_id):
    task = database.get_task(task_id)
    if task is None:
        flash("وظیفه موردنظر وجود ندارد.", "error")
        return redirect(url_for("index"))

    if request.method == "POST":
        title, description, priority = read_form()
        errors = validate_task(title, description, priority)
        if errors:
            for error in errors:
                flash(error, "error")
            return (
                render_template(
                    "edit.html", task_id=task_id,
                    **form_context(title, description, priority or task["priority"])
                ),
                400,
            )

        # priority=None یعنی اولویت فعلی وظیفه حفظ شود
        if database.update_task(task_id, title, description, priority):
            flash("وظیفه با موفقیت ویرایش شد.", "success")
        else:
            flash("وظیفه موردنظر وجود ندارد.", "error")
        return redirect(url_for("index"))

    return render_template(
        "edit.html",
        task_id=task_id,
        **form_context(task["title"], task["description"] or "", task["priority"]),
    )


@app.route("/toggle/<int:task_id>", methods=["POST"])
def toggle(task_id):
    if database.toggle_status(task_id):
        flash("وضعیت وظیفه تغییر کرد.", "success")
    else:
        flash("وظیفه موردنظر وجود ندارد.", "error")
    return redirect(url_for("index"))


@app.route("/delete/<int:task_id>", methods=["POST"])
def delete(task_id):
    if database.delete_task(task_id):
        flash("وظیفه حذف شد.", "success")
    else:
        flash("وظیفه موردنظر وجود ندارد.", "error")
    return redirect(url_for("index"))


# ------------------------------------------------------------ مدیریت خطا
ERROR_MESSAGES = {
    403: "درخواست نامعتبر است (توکن امنیتی صحیح نیست). صفحه را دوباره باز کنید.",
    404: "صفحه موردنظر پیدا نشد.",
    405: "این عملیات مجاز نیست.",
    413: "حجم درخواست بیش از حد مجاز است.",
}


def error_page(code):
    """صفحه خطای ساده با کد وضعیت واقعی HTTP (بدون پیام ماندگار در نشست)."""
    return render_template("error.html", code=code,
                           message=ERROR_MESSAGES[code]), code


@app.errorhandler(403)
def forbidden(error):
    return error_page(403)


@app.errorhandler(404)
def not_found(error):
    return error_page(404)


@app.errorhandler(405)
def method_not_allowed(error):
    flash(ERROR_MESSAGES[405], "error")
    return redirect(url_for("index"))


@app.errorhandler(413)
def too_large(error):
    return error_page(413)


if __name__ == "__main__":
    database.init_db()
    # حالت debug فقط با تنظیم صریح FLASK_DEBUG=1 فعال می‌شود
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")