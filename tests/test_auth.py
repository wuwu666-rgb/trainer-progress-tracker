import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from werkzeug.security import generate_password_hash

import app as app_module
import rate_limit
import registration_mail


class RegistrationMailTests(unittest.TestCase):
    @patch.dict("os.environ", {"ONETRAINER_SMTP_HOST": "smtp.example.com", "ONETRAINER_SMTP_PORT": "587",
                               "ONETRAINER_MAIL_FROM": "sender@example.com", "ONETRAINER_SMTP_USER": "sender",
                               "ONETRAINER_SMTP_PASSWORD": "test-credential"})
    @patch("registration_mail.smtplib.SMTP")
    def test_sends_code_over_authenticated_tls(self, connect):
        registration_mail.send_registration_code("client@example.com", "001234")
        smtp = connect.return_value.__enter__.return_value
        self.assertEqual([call[0] for call in smtp.method_calls], ["starttls", "login", "send_message"])
        message = smtp.send_message.call_args.args[0]
        self.assertEqual(message["To"], "client@example.com")
        self.assertIn("001234", message.get_content())


class AuthTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        app_module.app.config.update(DATABASE=Path(self.tmp.name) / "test.sqlite3", TESTING=True)
        app_module.init_database()
        self.client = app_module.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def post(self, path, data, address="10.0.0.1"):
        with self.client.session_transaction() as session:
            session.clear()
            session["csrf_token"] = "token"
        return self.client.post(
            path, data=dict(data, csrf_token="token"), environ_base={"REMOTE_ADDR": address},
        )


class PasswordRuleTests(AuthTestCase):
    def setUp(self):
        super().setUp()
        sender = patch("auth.send_registration_code")
        self.sender = sender.start()
        self.addCleanup(sender.stop)

    def register(self, password, email="sam.lee@example.com"):
        return self.post("/register", {"name": "Sam", "email": email, "password": password, "role": "client"})

    def test_rejected_passwords(self):
        for password, message in (
            ("", b"8 to 256 characters"),
            ("k9#vQ2x", b"8 to 256 characters"),
            ("v" * 257, b"8 to 256 characters"),
            ("Password123", b"too easy to guess"),
            ("aaaaaaaaaa", b"too easy to guess"),
            ("Sam.Lee@example.com", b"different from your email"),
            ("sam.lee1", None),
        ):
            with self.subTest(password=password[:20]):
                response = self.register(password)
                if message is None:
                    self.assertEqual(response.status_code, 302)
                else:
                    self.assertEqual(response.status_code, 400)
                    self.assertIn(message, response.data)

    def test_email_name_is_rejected(self):
        self.assertIn(b"different from your email", self.register("Sam.Lee99", "sam.lee99@example.com").data)

    def test_eight_characters_is_enough(self):
        self.assertEqual(self.register("k9#vQ2xm").status_code, 302)

    def test_form_states_the_rule(self):
        self.assertIn(b'minlength="8"', self.client.get("/register").data)
        self.assertNotIn(b"minlength", self.client.get("/login").data)

    def verify(self, code):
        return self.client.post("/register/verify", data={"csrf_token": "token", "code": code})

    def user_count(self):
        db = sqlite3.connect(app_module.app.config["DATABASE"])
        try:
            return db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        finally:
            db.close()

    def test_only_verified_email_creates_account(self):
        response = self.register("k9#vQ2xm", " SAM.LEE@example.com ")
        self.assertTrue(response.location.endswith("/register/verify"))
        email, code = self.sender.call_args.args
        self.assertEqual(email, "sam.lee@example.com")
        self.assertRegex(code, r"^[0-9]{6}$")
        self.assertEqual(self.verify("invalid").status_code, 400)
        self.assertEqual(self.user_count(), 0)
        self.assertEqual(self.verify(code).status_code, 302)
        self.assertEqual(self.user_count(), 1)
        self.assertEqual(self.verify(code).status_code, 400)

    def test_expired_code_rejected(self):
        self.register("k9#vQ2xm")
        with patch("auth.time.time", return_value=10**10):
            self.assertEqual(self.verify(self.sender.call_args.args[1]).status_code, 400)
        self.assertEqual(self.user_count(), 0)

    def test_guess_limit_and_send_cooldown(self):
        self.register("k9#vQ2xm")
        for _ in range(5):
            self.assertEqual(self.verify("invalid").status_code, 400)
        self.assertEqual(self.verify(self.sender.call_args.args[1]).status_code, 400)
        self.assertEqual(self.register("k9#vQ2xm").status_code, 429)
        self.assertEqual(self.sender.call_count, 1)
        self.assertEqual(self.user_count(), 0)

    def test_delivery_failure_creates_no_account(self):
        self.sender.side_effect = OSError("mail unavailable")
        self.assertEqual(self.register("k9#vQ2xm").status_code, 503)
        self.assertEqual(self.user_count(), 0)


class LoginLimitTests(AuthTestCase):
    def setUp(self):
        super().setUp()
        db = sqlite3.connect(app_module.app.config["DATABASE"])
        with db:
            # A short password, as an account made before the rules might have.
            for name in ("a", "b"):
                db.execute(
                    "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'client')",
                    (name, f"{name}@example.com", generate_password_hash("pw")),
                )
        db.close()
        self.now = 1_000_000.0
        clock = patch("auth.time.time", side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def login(self, password="wrong", email="a@example.com", address="10.0.0.1"):
        return self.post("/login", {"email": email, "password": password}, address)

    def fail(self, times, **kwargs):
        for _ in range(times):
            self.assertEqual(self.login(**kwargs).status_code, 400)

    def test_existing_short_password_still_signs_in(self):
        self.assertEqual(self.login("pw").status_code, 302)

    def test_blocks_after_repeated_failures_even_with_correct_password(self):
        self.fail(rate_limit.MAX_PER_ACCOUNT)
        response = self.login("pw")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], str(rate_limit.WINDOW_SECONDS))
        self.assertIn(b"Try again in 15 minutes", response.data)

    def test_email_case_does_not_reset_the_count(self):
        self.fail(rate_limit.MAX_PER_ACCOUNT)
        self.assertEqual(self.login(email=" A@Example.com ").status_code, 429)

    def test_block_expires_and_blocked_attempts_do_not_extend_it(self):
        self.fail(rate_limit.MAX_PER_ACCOUNT)
        self.now += rate_limit.WINDOW_SECONDS - 1
        response = self.login("pw")
        self.assertEqual(response.status_code, 429)
        self.assertIn(b"Try again in 1 minute.", response.data)
        self.now += 1
        self.assertEqual(self.login("pw").status_code, 302)

    def test_success_clears_the_count(self):
        self.fail(rate_limit.MAX_PER_ACCOUNT - 1)
        self.assertEqual(self.login("pw").status_code, 302)
        self.fail(rate_limit.MAX_PER_ACCOUNT)

    def test_other_accounts_and_addresses_are_not_blocked(self):
        self.fail(rate_limit.MAX_PER_ACCOUNT)
        self.assertEqual(self.login("pw", email="b@example.com").status_code, 302)
        self.assertEqual(self.login("pw", address="10.0.0.2").status_code, 302)

    def test_one_address_trying_many_accounts_is_blocked(self):
        for number in range(rate_limit.MAX_PER_ADDRESS):
            self.fail(1, email=f"guess{number}@example.com")
        self.assertEqual(self.login("pw").status_code, 429)
        self.assertEqual(self.login("pw", address="10.0.0.2").status_code, 302)


if __name__ == "__main__":
    unittest.main()
