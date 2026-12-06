"""Server-side access to Firebase's email/password authentication API."""
import json
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from flask import current_app


class FirebaseError(Exception):
    def __init__(self, message, status=503, code=None):
        super().__init__(message)
        self.status = status
        self.code = code


def call(method, **payload):
    key = current_app.config.get("FIREBASE_WEB_API_KEY")
    if not key:
        raise FirebaseError("Email verification is not configured yet. Please contact the app administrator.")
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:{method}?" + urlencode({"key": key})
    request = Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=10) as response:
            return json.load(response)
    except HTTPError as exc:
        try:
            code = json.load(exc).get("error", {}).get("message", "").split(" : ")[0]
        except (ValueError, OSError):
            code = ""
        if code in {"INVALID_LOGIN_CREDENTIALS", "INVALID_PASSWORD", "EMAIL_NOT_FOUND", "USER_DISABLED"}:
            raise FirebaseError("Email or password is incorrect.", 400, code) from None
        if code == "EMAIL_EXISTS":
            raise FirebaseError("An account already uses that email address.", 400, code) from None
        if code.startswith(("TOO_MANY_ATTEMPTS", "QUOTA_EXCEEDED")) or exc.code == 429:
            raise FirebaseError("Too many requests. Please try again later.", 429, code) from None
        if code.startswith(("INVALID_EMAIL", "WEAK_PASSWORD", "PASSWORD_DOES_NOT_MEET_REQUIREMENTS")):
            raise FirebaseError("Check your email address and password and try again.", 400, code) from None
        raise FirebaseError("Firebase could not complete the request. Please try again later.") from None
    except (OSError, ValueError):
        raise FirebaseError("Firebase is unavailable. Please try again later.") from None
