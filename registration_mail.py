import os
import smtplib
import ssl
from email.message import EmailMessage


def send_registration_code(email, code):
    host = os.environ.get("ONETRAINER_SMTP_HOST")
    sender = os.environ.get("ONETRAINER_MAIL_FROM")
    if not host or not sender:
        raise ValueError("SMTP host and sender are required")
    port = int(os.environ.get("ONETRAINER_SMTP_PORT", "587"))
    message = EmailMessage()
    message["From"] = sender
    message["To"] = email
    message["Subject"] = "Your OneTrainer registration code"
    message.set_content(f"Your OneTrainer code is {code}. It expires in 10 minutes. "
                        "If you did not request an account, you can ignore this email.")
    context = ssl.create_default_context()
    connection = (smtplib.SMTP_SSL(host, port, timeout=10, context=context) if port == 465
                  else smtplib.SMTP(host, port, timeout=10))
    with connection as smtp:
        if port != 465:
            smtp.starttls(context=context)
        username = os.environ.get("ONETRAINER_SMTP_USER")
        if username:
            smtp.login(username, os.environ.get("ONETRAINER_SMTP_PASSWORD", ""))
        smtp.send_message(message, to_addrs=[email])
