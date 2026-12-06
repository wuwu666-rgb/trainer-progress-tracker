"""Start a local OneTrainer session with Gmail delivery enabled."""
import getpass
import os
import re
import smtplib
import ssl
import sys
import webbrowser

from werkzeug.serving import make_server

from app import app, init_database


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Open this launcher in an interactive terminal.")
    print("OneTrainer Gmail setup")
    print("Create an app password at https://myaccount.google.com/apppasswords")
    print("Use that password below. It stays in this local app session.")
    while True:
        sender = input("Sender Gmail address: ").strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", sender):
            print("Enter the full sender email address.")
            continue
        password = getpass.getpass("Google app password (hidden as you type): ").replace(" ", "")
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=10) as smtp:
                smtp.login(sender, password)
        except smtplib.SMTPAuthenticationError:
            print("Google declined the credentials. Check the sender address and its app password.")
            continue
        except (OSError, ValueError):
            print("Could not connect or sign in to Gmail. Check your connection and try again.")
            continue
        break
    os.environ.update(ONETRAINER_SMTP_HOST="smtp.gmail.com", ONETRAINER_SMTP_PORT="465",
                      ONETRAINER_MAIL_FROM=sender, ONETRAINER_SMTP_USER=sender,
                      ONETRAINER_SMTP_PASSWORD=password)
    init_database(seed_demo=True)
    with make_server("127.0.0.1", 0, app, threaded=True) as server:
        url = f"http://127.0.0.1:{server.server_port}/register"
        print(f"Open {url} to register. Keep this window open while using OneTrainer.")
        webbrowser.open(url)
        server.serve_forever()


if __name__ == "__main__":
    main()
