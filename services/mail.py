"""Outgoing mail over SMTP. Disabled until MAIL_SERVER is configured."""
from email.message import EmailMessage
import smtplib
import ssl

from flask import current_app


def mail_enabled():
    return bool(current_app.config['MAIL_SERVER'])


def send_mail(recipient, subject, body):
    config = current_app.config
    message = EmailMessage()
    message['From'] = config['MAIL_FROM']
    message['To'] = recipient
    message['Subject'] = subject
    message.set_content(body)
    with smtplib.SMTP(config['MAIL_SERVER'], config['MAIL_PORT'], timeout=10) as server:
        if config['MAIL_USE_TLS']:
            server.starttls(context=ssl.create_default_context())
        if config['MAIL_USERNAME']:
            server.login(config['MAIL_USERNAME'], config['MAIL_PASSWORD'])
        server.send_message(message)
