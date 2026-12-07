from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from flask import Blueprint, abort, g, redirect, render_template, request, url_for

from auth import check_csrf
from training_dates import today_in_new_york

bp = Blueprint("checkins", __name__)
RATINGS = (("energy", "Energy", "Exhausted", "Full of energy"),
           ("sleep", "Sleep quality", "Very poor sleep", "Excellent sleep"),
           ("soreness", "Soreness", "No soreness", "Very sore"))


def current_week():
    today = today_in_new_york()
    return today - timedelta(days=today.weekday())


@bp.route("/dashboard/check-in", methods=["GET", "POST"])
def edit():
    if g.user["role"] != "client":
        abort(403)
    week = current_week().isoformat()
    entry = g.db.execute(
        "SELECT * FROM weekly_checkins WHERE user_id = ? AND week_start = ?",
        (g.user["id"], week),
    ).fetchone()
    values = dict(entry) if entry else {}
    error = None
    if request.method == "POST":
        check_csrf()
        values = {key: request.form.get(key, "") for key, *_ in RATINGS}
        if request.form.get("week_start") != week:
            error = "The week has changed. Review your ratings and save for the current week."
        elif any(value not in ("1", "2", "3", "4", "5") for value in values.values()):
            error = "Choose a rating from 1 to 5 for every question."
        else:
            now = datetime.now(ZoneInfo("America/New_York")).isoformat(timespec="seconds")
            with g.db:
                # Serialize the relationship lookup with disconnection/reassignment.
                g.db.execute("BEGIN IMMEDIATE")
                profile = g.db.execute(
                    "SELECT id FROM clients WHERE client_user_id = ?", (g.user["id"],),
                ).fetchone()
                g.db.execute(
                    "INSERT INTO weekly_checkins "
                    "(user_id, week_start, client_id, energy, sleep, soreness, submitted_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(user_id, week_start) DO UPDATE SET "
                    "client_id = excluded.client_id, energy = excluded.energy, sleep = excluded.sleep, "
                    "soreness = excluded.soreness, updated_at = excluded.updated_at",
                    (g.user["id"], week, profile["id"] if profile else None,
                     *(int(values[key]) for key, *_ in RATINGS), now, now),
                )
            return redirect(url_for("checkins.edit", saved=1))
    return render_template(
        "checkin.html", week=week, week_end=(current_week() + timedelta(days=6)).isoformat(),
        values=values, entry=entry, ratings=RATINGS, error=error,
    ), 400 if error else 200


@bp.get("/clients/check-ins")
def overview():
    if g.user["role"] != "trainer":
        abort(403)
    week = current_week().isoformat()
    clients = g.db.execute(
        "SELECT c.id, c.name, c.client_user_id, w.energy, w.sleep, w.soreness, "
        "w.submitted_at, w.updated_at FROM clients c LEFT JOIN weekly_checkins w "
        "ON w.client_id = c.id AND w.user_id = c.client_user_id AND w.week_start = ? "
        "WHERE c.trainer_id = ? ORDER BY c.name, c.id", (week, g.user["id"]),
    ).fetchall()
    return render_template("checkins.html", clients=clients, week=week)


@bp.after_request
def private_response(response):
    response.headers["Cache-Control"] = "no-store"
    return response
