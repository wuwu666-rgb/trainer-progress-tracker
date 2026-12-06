import re
import secrets
import time

from flask import Blueprint, abort, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, password_problem
from rate_limit import clear_failures, reserve_attempt

bp = Blueprint("auth", __name__)


def load_user():
    user_id = session.get("user_id")
    g.user = None
    if user_id is not None:
        g.user = g.db.execute(
            "SELECT id, name, role FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if g.user is None:
            session.clear()


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def check_csrf():
    expected = session.get("csrf_token", "")
    supplied = request.form.get("csrf_token", "") or request.headers.get("X-CSRF-Token", "")
    if not expected or not secrets.compare_digest(expected.encode(), supplied.encode()):
        abort(400)


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return redirect(url_for("home"))

    error = None
    if request.method == "POST":
        check_csrf()
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "")

        if not name or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            error = "Enter a name and a valid email address."
        elif role not in ("trainer", "client"):
            error = "Select a role."
        else:
            error = password_problem(password, email)
        if error is None:
            with g.db:
                result = g.db.execute(
                    "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(email) DO NOTHING",
                    (name, email, generate_password_hash(password), role),
                )
            if result.rowcount:
                return redirect(url_for("auth.login", registered=1))
            error = "An account already uses that email address."

    return render_template(
        "auth.html", registering=True, error=error, min_password=MIN_PASSWORD_LENGTH,
    ), 400 if error else 200


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for("home"))

    error = None
    if request.method == "POST":
        check_csrf()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        address = request.remote_addr or ""
        wait = reserve_attempt(email, address, time.time())
        if wait:
            minutes = -(-wait // 60)
            error = f"Too many failed sign-ins. Try again in {minutes} minute{'' if minutes == 1 else 's'}."
            return render_template("auth.html", registering=False, error=error), 429, {"Retry-After": str(wait)}
        user = g.db.execute(
            "SELECT id, password_hash FROM users WHERE email = ?", (email,)
        ).fetchone()
        if user and len(password) <= MAX_PASSWORD_LENGTH and check_password_hash(user["password_hash"], password):
            clear_failures(email, address)
            session.clear()
            session["user_id"] = user["id"]
            return redirect(url_for("home"))
        error = "Email or password is incorrect."

    return render_template("auth.html", registering=False, error=error), 400 if error else 200


@bp.post("/logout")
def logout():
    check_csrf()
    session.clear()
    return redirect(url_for("auth.login"))
