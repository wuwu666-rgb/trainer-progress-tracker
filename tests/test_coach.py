import json
import re
import sqlite3
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import app as app_module
import coach


class CoachTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        app_module.app.config.update(DATABASE=Path(self.tmp.name) / "test.sqlite3", TESTING=True)
        app_module.init_database()
        self.db = sqlite3.connect(app_module.app.config["DATABASE"])
        self.db.execute("PRAGMA foreign_keys = ON")
        with self.db:
            for uid, role in ((1, "trainer"), (2, "client"), (3, "trainer")):
                self.db.execute(
                    "INSERT INTO users (id, name, email, password_hash, role) VALUES (?, ?, ?, 'unused', ?)",
                    (uid, role, f"{uid}@example.com", role),
                )
            self.db.execute("INSERT INTO clients (id, name, trainer_id, client_user_id) VALUES (1, 'C', 1, 2)")
            # A former connection of the same client with another trainer.
            self.db.execute("INSERT INTO clients (id, name, archived_client_user_id) VALUES (2, 'Old', 2)")
        self.client = app_module.app.test_client()
        self.login(2)

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def login(self, user_id):
        with self.client.session_transaction() as session:
            session["user_id"] = user_id
            session["csrf_token"] = "token"

    def workout(self, workout_id, day, sets, name="Squat", unit="reps", client=1, done=True, targets=(None, None)):
        with self.db:
            self.db.execute(
                "INSERT INTO workout_sessions (id, client_id, recorder_id, workout_date, completed_at) "
                "VALUES (?, ?, 2, ?, ?)", (workout_id, client, day, "done" if done else None),
            )
            exercise = self.db.execute(
                "INSERT INTO workout_session_exercises (workout_id, position, name, unit, target_sets, target_reps) "
                "VALUES (?, 1, ?, ?, ?, ?)", (workout_id, name, unit, *targets),
            ).lastrowid
            self.db.executemany(
                "INSERT INTO workout_session_sets (exercise_id, position, result, weight_lb) VALUES (?, ?, ?, ?)",
                ((exercise, number, *values) for number, values in enumerate(sets, 1)),
            )
        return str(exercise)

    def page_data(self, workout_id=99):
        response = self.client.get(f"/workouts/{workout_id}/record")
        self.assertEqual(response.status_code, 200)
        found = re.search(r'id="coach-data">(.*?)</script>', response.get_data(as_text=True), re.S)
        return json.loads(found.group(1))

    def draft(self, targets=(2, 5), day="2026-03-20", **kwargs):
        return self.workout(99, day, [], done=False, targets=targets, **kwargs)

    def test_adds_weight_after_every_planned_set_was_completed(self):
        self.workout(1, "2026-03-01", [("5", "100"), ("5", "100")])
        self.workout(2, "2026-03-08", [("5", "135"), ("6", "135")])
        key = self.draft()
        data = self.page_data()
        self.assertEqual(data["history"]["reps:squat"]["date"], "2026-03-08")
        self.assertEqual(data["history"]["reps:squat"]["sets"], [["5", "135"], ["6", "135"]])
        self.assertEqual(data["targets"][key]["sets"], [["5", "140"], ["5", "140"]])

    def test_repeats_weight_after_a_missed_rep_or_set(self):
        for sets in ([("5", "135"), ("4", "135")], [("8", "135")]):
            with self.subTest(sets=sets):
                self.workout(1, "2026-03-08", sets)
                key = self.draft()
                self.assertEqual({weight for _, weight in self.page_data()["targets"][key]["sets"]}, {"135"})
                with self.db:
                    self.db.execute("DELETE FROM workout_sessions")

    def test_unweighted_and_timed_exercises_add_one(self):
        self.workout(1, "2026-03-08", [("20", None)], name="Jog", unit="minutes")
        key = self.draft(targets=(1, 20), name="Jog", unit="minutes")
        self.assertEqual(self.page_data()["targets"][key]["sets"], [["21", ""]])

    def test_custom_step_and_turned_off(self):
        self.workout(1, "2026-03-08", [("5", "135"), ("5", "135")])
        key = self.draft()
        for step, expected in (("2.5", "137.5"), ("0", None)):
            with self.subTest(step=step):
                with self.db:
                    self.db.execute("UPDATE clients SET progression_step_lb = ? WHERE id = 1", (step,))
                data = self.page_data()
                if expected is None:
                    self.assertEqual(data["targets"], {})
                    self.assertIn("reps:squat", data["history"])
                else:
                    self.assertEqual(data["targets"][key]["sets"][0], ["5", expected])

    def test_matches_names_ignoring_case_and_spacing_but_not_unit(self):
        self.workout(1, "2026-03-08", [("5", "135")], name="  back   SQUAT ")
        self.workout(2, "2026-03-09", [("10", None)], name="Back squat", unit="minutes")
        self.draft(name="Back Squat")
        self.assertEqual(self.page_data()["history"]["reps:back squat"]["sets"], [["5", "135"]])

    def test_ignores_drafts_and_later_workouts_and_includes_older_records(self):
        with self.db:
            self.db.execute(
                "INSERT INTO workouts (client_id, workout_date, exercise, reps, weight_lb, set_count) "
                "VALUES (1, '2026-03-01', 'Squat', 3, '150', 2)"
            )
        self.workout(1, "2026-03-25", [("5", "300")])
        self.workout(2, "2026-03-10", [("5", "400")], done=False)
        self.draft()
        entry = self.page_data()["history"]["reps:squat"]
        self.assertEqual(entry["sets"], [["3", "150"], ["3", "150"]])
        self.assertEqual(entry["weighted"], ["150", "3"])

    def test_client_sees_former_history_but_new_trainer_does_not(self):
        self.workout(1, "2026-03-01", [("5", "225")], client=2)
        self.draft()
        self.assertIn("reps:squat", self.page_data()["history"])
        self.assertIn(b"225 lb", self.client.get("/dashboard/progress").data)
        self.login(1)
        with self.db:
            self.db.execute("UPDATE workout_sessions SET recorder_id = 1 WHERE id = 99")
        self.assertEqual(self.page_data()["history"], {})
        self.assertNotIn(b"225 lb", self.client.get("/clients/1/history").data)

    def test_records_prefer_weight_then_reps(self):
        self.workout(1, "2026-03-01", [("10", "100"), ("3", "135"), ("20", None)])
        self.workout(2, "2026-03-08", [("5", "135"), ("12", None)], name="squat")
        self.workout(3, "2026-03-09", [("15", None), ("18", None)], name="Push-up")
        with app_module.app.test_request_context():
            from flask import g
            g.db = sqlite3.connect(app_module.app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
            records = coach.personal_records(1)
            g.db.close()
        self.assertEqual(records, [
            {"name": "Push-up", "value": "18 reps", "date": "2026-03-09"},
            {"name": "Squat", "value": "135 lb × 5 reps", "date": "2026-03-08"},
        ])

    def test_edit_page_has_no_coach(self):
        self.workout(1, "2026-03-01", [("5", "100")])
        self.assertNotIn(b"coach-data", self.client.get("/workouts/1/edit").data)

    def test_trainer_sets_the_step(self):
        self.login(1)
        post = lambda step: self.client.post(
            "/clients/1/edit", data={"csrf_token": "token", "name": "C", "progression_step_lb": step},
        )
        self.assertEqual(post("10").status_code, 302)
        self.assertEqual(post("1000").status_code, 400)
        self.assertEqual(self.db.execute("SELECT progression_step_lb FROM clients WHERE id = 1").fetchone()[0], "10")
        self.assertIn(b'value="10" selected', self.client.get("/clients/1/edit").data)

    def test_existing_database_gains_the_setting(self):
        with self.db:
            self.db.execute("ALTER TABLE clients DROP COLUMN progression_step_lb")
        app_module.init_database()
        self.assertEqual(self.db.execute("SELECT progression_step_lb FROM clients WHERE id = 1").fetchone()[0], "5")

    def test_number_formatting(self):
        self.assertEqual([coach.plain(Decimal(v)) for v in ("140.0", "137.50", "1E+2")], ["140", "137.5", "100"])


if __name__ == "__main__":
    unittest.main()
