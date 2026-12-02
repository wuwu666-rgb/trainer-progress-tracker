"""Slow down password guessing. Failures are stored in the database so that
every server process shares them and a restart does not reset them."""
import math

from flask import g

WINDOW_SECONDS = 15 * 60
# One address guessing one account.
MAX_PER_ACCOUNT = 5
# One address trying many accounts. Higher, because people can share an address.
MAX_PER_ADDRESS = 30


def reserve_attempt(email, address, now):
    """Count a sign-in attempt before checking the password.

    Returns 0 if the attempt may proceed, otherwise the seconds to wait.
    Counting first stops parallel requests from slipping past the limit.
    A successful sign-in removes the count with clear_failures.
    """
    email = email[:320]
    with g.db:
        g.db.execute("BEGIN IMMEDIATE")
        g.db.execute("DELETE FROM login_failures WHERE attempted_at <= ?", (now - WINDOW_SECONDS,))
        wait = 0
        for condition, values, limit in (
            ("email = ? AND address = ?", (email, address), MAX_PER_ACCOUNT),
            ("address = ?", (address,), MAX_PER_ADDRESS),
        ):
            # The attempt that must expire before another one is allowed.
            row = g.db.execute(
                f"SELECT attempted_at FROM login_failures WHERE {condition} "
                "ORDER BY attempted_at DESC LIMIT 1 OFFSET ?",
                (*values, limit - 1),
            ).fetchone()
            if row is not None:
                wait = max(wait, math.ceil(row["attempted_at"] + WINDOW_SECONDS - now))
        if not wait:
            g.db.execute(
                "INSERT INTO login_failures (email, address, attempted_at) VALUES (?, ?, ?)",
                (email, address, now),
            )
    return wait


def clear_failures(email, address):
    with g.db:
        g.db.execute("DELETE FROM login_failures WHERE email = ? AND address = ?", (email[:320], address))
