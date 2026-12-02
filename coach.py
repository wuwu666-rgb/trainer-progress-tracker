"""'Beat last time': previous results, suggested targets and personal records."""
from decimal import Decimal, InvalidOperation

from flask import g

from history import profile_scope

# Older records store one result with a set count. No real exercise needs more.
MAX_EXPANDED_SETS = 20


def exercise_key(name, unit):
    """Match the same exercise across workouts. Mirrored in static/coach.js."""
    return f"{unit}:{' '.join((name or '').split()).lower()}"


def number(text):
    """A positive finite Decimal, or None."""
    try:
        value = Decimal(str(text).strip())
    except (InvalidOperation, ValueError):
        return None
    return value if value.is_finite() and value > 0 else None


def plain(value):
    """Format a Decimal without exponents or trailing zeros."""
    if value is None:
        return ""
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def completed_sets(client_id=None, before=None, exclude_workout=None):
    """Every completed set, oldest first.

    client_id None means all profiles belonging to the signed-in client.
    """
    scope, profile = profile_scope(client_id)
    rows = g.db.execute(
        "SELECT * FROM ("
        "SELECT w.workout_date AS day, 2 AS source, w.id AS record, e.position AS exercise_position, "
        "s.position AS set_position, e.name, e.unit, s.result, s.weight_lb, 1 AS set_count "
        "FROM workout_sessions AS w "
        "JOIN workout_session_exercises AS e ON e.workout_id = w.id "
        "JOIN workout_session_sets AS s ON s.exercise_id = e.id "
        f"WHERE w.client_id IN ({scope}) AND w.completed_at IS NOT NULL AND w.id IS NOT ? "
        "UNION ALL SELECT workout_date, 0, id, 1, 1, exercise, 'reps', reps, weight_lb, set_count "
        f"FROM workouts WHERE client_id IN ({scope}) "
        "UNION ALL SELECT workout_date, 1, id, 1, 1, exercise, 'minutes', duration_min, NULL, set_count "
        f"FROM cardio_workouts WHERE client_id IN ({scope})"
        ") WHERE ? IS NULL OR day <= ? "
        "ORDER BY day, source, record, exercise_position, set_position",
        (profile, exclude_workout, profile, profile, before, before),
    )
    for row in rows:
        name = " ".join((row["name"] or "").split())
        result = number(row["result"])
        if not name or result is None:
            continue
        # Older single records saved on the same day count as one session.
        session = (row["day"], row["source"], row["record"] if row["source"] == 2 else 0)
        weight = number(row["weight_lb"]) if row["unit"] == "reps" else None
        for _ in range(min(row["set_count"], MAX_EXPANDED_SETS)):
            yield session, name, row["unit"], result, weight


def exercise_history(sets):
    """For each exercise: the sets from its latest session, and its best results."""
    history = {}
    for session, name, unit, result, weight in sets:
        entry = history.setdefault(exercise_key(name, unit), {
            "name": name, "unit": unit, "session": None, "sets": [],
            "weighted": None, "unweighted": None,
        })
        if entry["session"] != session:
            entry["session"], entry["sets"] = session, []
        entry["sets"].append((result, weight))
        # A weighted record is the heaviest weight, then the most reps at it.
        # An unweighted record is the most reps, or the longest set in minutes.
        kind = "weighted" if weight is not None else "unweighted"
        score = (weight, result) if weight is not None else (result,)
        if entry[kind] is None or score > entry[kind][0]:
            entry[kind] = (score, session[0])
    return history


def suggestions(entry, target_sets, target_reps, target_weight, step):
    """A target for each planned set, based on the latest session.

    If every planned set reached the planned reps or minutes, add the weight step,
    or one rep or minute when no weight is used. Otherwise repeat the weight.
    """
    if not step or not target_sets or not target_reps:
        return []
    previous = entry["sets"]
    achieved = len(previous) >= target_sets and all(result >= target_reps for result, _ in previous[:target_sets])
    targets = []
    # Sets beyond the previous session reuse the last suggestion.
    for result, weight in previous[:min(target_sets, MAX_EXPANDED_SETS)]:
        if weight is not None:
            targets.append((Decimal(target_reps), weight + step if achieved else weight))
        else:
            goal = result + 1 if achieved else Decimal(target_reps)
            targets.append((goal, number(target_weight)))
    return targets


def coach_data(workout, client, exercises):
    """JSON-ready data embedded in the recording page, so it also works offline."""
    client_id = None if g.user["role"] == "client" else client["id"]
    history = exercise_history(completed_sets(client_id, before=workout["workout_date"], exclude_workout=workout["id"]))
    step = number(client["progression_step_lb"])
    targets = {}
    for exercise in exercises:
        entry = history.get(exercise_key(exercise["name"], exercise["unit"]))
        if entry is None:
            continue
        planned = suggestions(
            entry, exercise["target_sets"], exercise["target_reps"], exercise["target_weight_lb"], step,
        )
        if planned:
            targets[exercise["key"]] = {
                "exercise": exercise_key(exercise["name"], exercise["unit"]),
                "sets": [[plain(result), plain(weight)] for result, weight in planned],
            }

    def best(record):
        return [plain(value) for value in record[0]] if record else None

    return {
        "history": {
            key: {
                "date": entry["session"][0],
                "sets": [[plain(result), plain(weight)] for result, weight in entry["sets"][:MAX_EXPANDED_SETS]],
                "weighted": best(entry["weighted"]),
                "unweighted": best(entry["unweighted"]),
            }
            for key, entry in history.items()
        },
        "targets": targets,
    }


def personal_records(client_id=None):
    """One record per exercise, most recently set first."""
    records = []
    for entry in exercise_history(completed_sets(client_id)).values():
        best = entry["weighted"] or entry["unweighted"]
        score, day = best
        if entry["weighted"]:
            value = f"{plain(score[0])} lb × {plain(score[1])} reps"
        else:
            value = f"{plain(score[0])} {'min' if entry['unit'] == 'minutes' else 'reps'}"
        records.append({"name": entry["name"], "value": value, "date": day})
    records.sort(key=lambda record: record["name"].lower())
    records.sort(key=lambda record: record["date"], reverse=True)
    return records
