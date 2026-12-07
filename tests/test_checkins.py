from datetime import date
import sqlite3
import unittest
from unittest.mock import patch

import app as app_module
from tests import test_charts


class CheckinTests(unittest.TestCase):
    setUp = test_charts.ChartTests.setUp
    tearDown = test_charts.ChartTests.tearDown
    login = test_charts.ChartTests.login

    def save(self, **changes):
        data = dict(csrf_token="token", week_start="2026-11-30", energy="2", sleep="1", soreness="5")
        data.update(changes)
        return self.client.post("/dashboard/check-in", data=data)

    @patch("checkins.today_in_new_york", return_value=date(2026, 12, 6))
    def test_create_update_and_trainer_flags(self, _today):
        self.login(3)
        self.assertIn(b"2026-11-30", self.client.get("/dashboard/check-in").data)
        self.assertEqual(self.save().status_code, 302)
        entry = self.db.execute("SELECT * FROM weekly_checkins").fetchone()
        self.assertEqual(self.save(energy="1").status_code, 302)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM weekly_checkins").fetchone()[0], 1)
        self.assertEqual(self.db.execute("SELECT submitted_at FROM weekly_checkins").fetchone()[0], entry[-2])
        body = self.client.get("/dashboard/check-in").get_data(as_text=True)
        self.assertIn("Update check-in", body)
        self.assertIn('value="1" selected', body)
        self.login(1)
        response = self.client.get("/clients/check-ins")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        for text in (b"Low energy", b"Poor sleep", b"High soreness", b"Submitted:"):
            self.assertIn(text, response.data)

    @patch("checkins.today_in_new_york", return_value=date(2026, 12, 6))
    def test_validation_and_csrf(self, _today):
        self.login(3)
        for changes in ({"energy": "0"}, {"sleep": "6"}, {"soreness": "1.5"}, {"energy": ""},
                        {"sleep": "abc"}, {"csrf_token": "bad"}, {"week_start": "2026-11-23"}):
            self.assertEqual(self.save(**changes).status_code, 400)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM weekly_checkins").fetchone()[0], 0)
        with self.assertRaises(sqlite3.IntegrityError):
            with self.db:
                self.db.execute("INSERT INTO weekly_checkins VALUES (3, '2026-11-30', 1, 6, 3, 3, 'now', 'now')")

    @patch("checkins.today_in_new_york", return_value=date(2026, 12, 6))
    def test_roles_ownership_and_missing_clients(self, _today):
        for path in ("/dashboard/check-in", "/clients/check-ins"):
            self.assertEqual(self.client.get(path).status_code, 302)
        self.login(3)
        self.save(user_id="4", client_id="2")  # Supplied ownership is ignored.
        self.assertEqual(self.db.execute("SELECT user_id, client_id FROM weekly_checkins").fetchone(), (3, 1))
        self.assertEqual(self.client.get("/clients/check-ins").status_code, 403)
        self.login(4)
        self.assertNotIn(b"Update check-in", self.client.get("/dashboard/check-in").data)
        self.login(2)
        body = self.client.get("/clients/check-ins").get_data(as_text=True)
        self.assertIn("Not checked in this week", body)
        self.assertNotIn("Submitted:", body)
        self.assertEqual(self.client.get("/dashboard/check-in").status_code, 403)
        self.assertEqual(self.save().status_code, 403)

    def test_week_rollover_keeps_previous_week(self):
        self.login(3)
        with patch("checkins.today_in_new_york", return_value=date(2026, 12, 6)):
            self.save()
        with patch("checkins.today_in_new_york", return_value=date(2026, 12, 7)):
            self.assertNotIn(b"Update check-in", self.client.get("/dashboard/check-in").data)
            self.assertEqual(self.save().status_code, 400)
            self.assertEqual(self.save(week_start="2026-12-07").status_code, 302)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM weekly_checkins").fetchone()[0], 2)

    @patch("checkins.today_in_new_york", return_value=date(2026, 12, 6))
    def test_disconnection_and_new_trainer_do_not_expose_old_submission(self, _today):
        self.login(3)
        self.save()
        with self.db:
            self.db.execute("UPDATE clients SET archived_client_user_id = 3, client_user_id = NULL, trainer_id = NULL WHERE id = 1")
            self.db.execute("INSERT INTO clients (id, name, trainer_id, client_user_id) VALUES (3, 'New connection', 2, 3)")
        self.login(1)
        self.assertNotIn(b"Submitted:", self.client.get("/clients/check-ins").data)
        self.login(2)
        self.assertNotIn(b"Submitted:", self.client.get("/clients/check-ins").data)
        self.login(3)
        self.assertIn(b"Update check-in", self.client.get("/dashboard/check-in").data)
        self.save()
        self.login(2)
        self.assertIn(b"Submitted:", self.client.get("/clients/check-ins").data)

    @patch("checkins.today_in_new_york", return_value=date(2026, 12, 6))
    def test_unlinked_client_and_repeated_database_setup(self, _today):
        with self.db:
            self.db.execute("UPDATE clients SET client_user_id = NULL WHERE id = 1")
        self.login(3)
        self.assertEqual(self.save().status_code, 302)
        self.assertIsNone(self.db.execute("SELECT client_id FROM weekly_checkins").fetchone()[0])
        app_module.init_database()
        app_module.init_database()
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM weekly_checkins").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
