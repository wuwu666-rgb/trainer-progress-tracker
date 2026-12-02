import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as app_module


class ErrorPageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        app_module.app.config.update(DATABASE=Path(self.tmp.name) / "test.sqlite3", TESTING=True)
        app_module.init_database()
        db = sqlite3.connect(app_module.app.config["DATABASE"])
        with db:
            db.execute(
                "INSERT INTO users (id, name, email, password_hash, role) "
                "VALUES (1, 'Trainer', '1@example.com', 'unused', 'trainer')"
            )
        db.close()
        self.client = app_module.app.test_client()
        with self.client.session_transaction() as session:
            session["user_id"] = 1
            session["csrf_token"] = "token"

    def tearDown(self):
        self.tmp.cleanup()

    def test_oversized_ids_are_not_found(self):
        for huge in (str(2**63), "9" * 5000):
            for path in (
                "/clients/{}/edit", "/clients/{}/history", "/clients/1/history/session/{}/delete",
                "/planning/plans/{}", "/planning/templates/{}/edit", "/planning/templates/{}/delete",
                "/workouts/{}",
            ):
                with self.subTest(path=path, digits=len(huge)):
                    self.assertEqual(self.client.get(path.format(huge)).status_code, 404)

    def test_largest_database_id_is_handled(self):
        self.assertEqual(self.client.get(f"/planning/plans/{2**63 - 1}").status_code, 404)

    def test_error_page_uses_app_layout(self):
        response = self.client.get("/does-not-exist")
        self.assertEqual(response.status_code, 404)
        self.assertIn(b"Page not found", response.data)
        self.assertIn(b"Go to home", response.data)

    def test_signed_out_visitor_gets_error_page(self):
        response = app_module.app.test_client().get("/does-not-exist")
        self.assertEqual(response.status_code, 404)
        self.assertIn(b"Page not found", response.data)

    def test_route_explanation_is_shown(self):
        db = sqlite3.connect(app_module.app.config["DATABASE"])
        with db:
            db.execute("INSERT INTO clients (id, name, trainer_id) VALUES (1, 'C', 1)")
        db.close()
        response = self.client.get("/planning/clients/1/new")
        self.assertEqual(response.status_code, 409)
        self.assertIn(b"Connect this client account before assigning a plan.", response.data)

    def test_rejected_csrf_token(self):
        response = self.client.post("/logout", data={"csrf_token": "wrong"})
        self.assertEqual(response.status_code, 400)
        self.assertIn(b"reload the page", response.data)

    def test_method_not_allowed_keeps_allow_header(self):
        response = self.client.get("/logout")
        self.assertEqual(response.status_code, 405)
        self.assertIn("POST", response.headers["Allow"])
        self.assertTrue(response.content_type.startswith("text/html"))

    def test_unexpected_failure_hides_details(self):
        # TESTING re-raises exceptions; turn that off to see what a visitor sees.
        app_module.app.config["TESTING"] = False
        self.addCleanup(app_module.app.config.update, TESTING=True)
        with patch("app.render_template", side_effect=RuntimeError("secret detail")), \
                self.assertLogs(app_module.app.logger, "ERROR"):
            response = self.client.get("/")
        self.assertEqual(response.status_code, 500)
        self.assertIn(b"Something went wrong", response.data)
        self.assertNotIn(b"secret detail", response.data)


if __name__ == "__main__":
    unittest.main()
