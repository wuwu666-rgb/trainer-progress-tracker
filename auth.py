import hmac
import re
import secrets
import time

from flask import Blueprint, abort, current_app, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, password_problem
from rate_limit import clear_failures, reserve_attempt
from registration_mail import send_registration_code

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

        if (not name or len(email) > 254 or not email.isascii()
                or not re.fullmatch(r"[\w.+%'-]+@[\w.-]+\.[a-z]{2,}", email)):
            error = "Enter a name and a valid email address."
        elif role not in ("trainer", "client"):
            error = "Select a role."
        else:
            error = password_problem(password, email)
        if error is None:
            if g.db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
                error = "An account already uses that email address."
            else:
                return begin_registration(name, email, password, role)

    return render_template(
        "auth.html", registering=True, error=error, min_password=MIN_PASSWORD_LENGTH,
    ), 400 if error else 200


def code_digest(token, code):
    key = current_app.secret_key
    return hmac.new(key.encode() if isinstance(key, str) else key,
                    f"{token}:{code}".encode(), "sha256").hexdigest()


def begin_registration(name, email, password, role):
    now = int(time.time())
    address = request.remote_addr or ""
    token = secrets.token_urlsafe(32)
    code = f"{secrets.randbelow(1_000_000):06d}"
    with g.db:
        g.db.execute("BEGIN IMMEDIATE")
        g.db.execute("DELETE FROM pending_registrations WHERE sent_at <= ?", (now - 600,))
        sends = g.db.execute(
            "SELECT MAX(CASE WHEN email = ? THEN sent_at END) AS last_sent, "
            "COUNT(CASE WHEN address = ? THEN 1 END) AS address_count "
            "FROM pending_registrations", (email, address),
        ).fetchone()
        if (sends["last_sent"] is not None and now - sends["last_sent"] < 60) or sends["address_count"] >= 10:
            return render_template("auth.html", registering=True, min_password=MIN_PASSWORD_LENGTH,
                                   error="Too many code requests. Please try again later."), 429
        g.db.execute(
            "INSERT INTO pending_registrations (token,email,name,password_hash,role,code_digest,sent_at,address) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (token, email, name, generate_password_hash(password), role, code_digest(token, code), now, address),
        )
    try:
        send_registration_code(email, code)
    except (OSError, ValueError):
        with g.db:
            g.db.execute("DELETE FROM pending_registrations WHERE token = ?", (token,))
        return render_template("auth.html", registering=True, min_password=MIN_PASSWORD_LENGTH,
                               error="We could not send the verification email. Please try again later."), 503
    session["registration_token"] = token
    return redirect(url_for("auth.verify_registration"))


@bp.route("/register/verify", methods=["GET", "POST"])
def verify_registration():
    if g.user is not None:
        return redirect(url_for("home"))
    token = session.get("registration_token")
    error = None
    with g.db:
        if request.method == "POST":
            check_csrf()
            g.db.execute("BEGIN IMMEDIATE")
        pending = g.db.execute("SELECT * FROM pending_registrations WHERE token = ?", (token,)).fetchone()
        if not pending or pending["sent_at"] <= time.time() - 600 or pending["attempts"] >= 5:
            session.pop("registration_token", None)
            return render_template("verify_registration.html", email=None,
                                   error="Request a new code to continue."), 400
        if request.method == "POST":
            code = request.form.get("code", "").strip()
            if re.fullmatch(r"[0-9]{6}", code) and hmac.compare_digest(pending["code_digest"], code_digest(token, code)):
                result = g.db.execute(
                    "INSERT INTO users (name,email,password_hash,role) VALUES (?,?,?,?) ON CONFLICT(email) DO NOTHING",
                    (pending["name"], pending["email"], pending["password_hash"], pending["role"]),
                )
                g.db.execute("DELETE FROM pending_registrations WHERE email = ?", (pending["email"],))
                session.pop("registration_token", None)
                return redirect(url_for("auth.login", registered=1) if result.rowcount else url_for("auth.login"))
            g.db.execute("UPDATE pending_registrations SET attempts = attempts + 1 WHERE token = ?", (token,))
            error = "Incorrect code. Check the six digits in your email."
    return render_template("verify_registration.html", email=pending["email"], error=error), 400 if error else 200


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
