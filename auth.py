import re
import secrets
import time

from flask import Blueprint, abort, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH, password_problem
from rate_limit import clear_failures, reserve_attempt
import firebase_auth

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
    status = 400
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
            if g.db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone():
                error = "An account already uses that email address."
            else:
                try:
                    send_registration_link(name, email, password, role)
                except firebase_auth.FirebaseError as exc:
                    error, status = str(exc), exc.status
                else:
                    session["verification_email"] = email
                    return redirect(url_for("auth.check_email"))

    return render_template(
        "auth.html", registering=True, error=error, min_password=MIN_PASSWORD_LENGTH,
    ), status if error else 200


def send_registration_link(name, email, password, role):
    credentials = dict(email=email, password=password, returnSecureToken=True)
    try:
        account = firebase_auth.call("signUp", **credentials)
    except firebase_auth.FirebaseError as exc:
        if exc.code != "EMAIL_EXISTS":
            raise
        # Reauthenticate before retrying a registration or resending its link.
        account = firebase_auth.call("signInWithPassword", **credentials)
    with g.db:
        g.db.execute(
            "INSERT INTO firebase_registrations (email, uid, name, role) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(email) DO NOTHING", (email, account["localId"], name, role),
        )
        bound = g.db.execute("SELECT uid FROM firebase_registrations WHERE email = ?", (email,)).fetchone()
        if bound["uid"] != account["localId"]:
            raise firebase_auth.FirebaseError("This registration could not be matched. Contact the administrator.", 409)
    firebase_auth.call("sendOobCode", requestType="VERIFY_EMAIL", idToken=account["idToken"])


@bp.get("/register/check-email")
def check_email():
    email = session.get("verification_email")
    if not email:
        return redirect(url_for("auth.register"))
    return render_template("check_email.html", email=email)


def verified_firebase_user(registration, email, password):
    account = firebase_auth.call("signInWithPassword", email=email, password=password, returnSecureToken=True)
    records = firebase_auth.call("lookup", idToken=account["idToken"]).get("users", [])
    if (len(records) != 1 or records[0].get("localId") != registration["uid"]
            or records[0].get("email", "").lower() != email):
        raise firebase_auth.FirebaseError("Account details could not be verified.", 403)
    if records[0].get("emailVerified") is not True:
        raise firebase_auth.FirebaseError("Confirm the link in your email before logging in. "
                                         "To request another link, repeat registration with the same password.", 403)
    with g.db:
        # Firebase owns the password. Local user IDs keep all existing training relationships intact.
        g.db.execute("INSERT INTO users (email, name, role, password_hash) VALUES (?, ?, ?, '!') "
                     "ON CONFLICT(email) DO NOTHING", (email, registration["name"], registration["role"]))
        return g.db.execute("SELECT id FROM users WHERE email = ? AND password_hash = '!'", (email,)).fetchone()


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
        authenticated = None
        if len(password) <= MAX_PASSWORD_LENGTH:
            if user and user["password_hash"] != "!":
                if check_password_hash(user["password_hash"], password):
                    authenticated = user
            else:
                registration = g.db.execute("SELECT * FROM firebase_registrations WHERE email = ?", (email,)).fetchone()
                if registration:
                    try:
                        authenticated = verified_firebase_user(registration, email, password)
                    except firebase_auth.FirebaseError as exc:
                        return render_template("auth.html", registering=False, error=str(exc)), exc.status
        if authenticated:
            clear_failures(email, address)
            session.clear()
            session["user_id"] = authenticated["id"]
            return redirect(url_for("home"))
        error = "Email or password is incorrect."

    return render_template("auth.html", registering=False, error=error), 400 if error else 200


@bp.post("/logout")
def logout():
    check_csrf()
    session.clear()
    return redirect(url_for("auth.login"))
