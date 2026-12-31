"""Outgoing mail over SMTP. Disabled until MAIL_SERVER is configured."""
from email.message import EmailMessage
import smtplib
import ssl

from flask import current_app, url_for


def mail_enabled():
    return bool(current_app.config['MAIL_SERVER'])


def site_url(endpoint, **values):
    """An absolute link. SITE_URL wins over the Host header of the request,
    which a visitor can forge to aim a reset link at another site."""
    base = current_app.config['SITE_URL']
    if base:
        with current_app.test_request_context():
            return base.rstrip('/') + url_for(endpoint, **values)
    return url_for(endpoint, _external=True, **values)


def send_mail(recipient, subject, body, headers=None):
    config = current_app.config
    message = EmailMessage()
    message['From'] = config['MAIL_FROM']
    message['To'] = recipient
    message['Subject'] = subject
    for name, value in (headers or {}).items():
        message[name] = value
    message.set_content(body)
    with smtplib.SMTP(config['MAIL_SERVER'], config['MAIL_PORT'], timeout=10) as server:
        if config['MAIL_USE_TLS']:
            server.starttls(context=ssl.create_default_context())
        if config['MAIL_USERNAME']:
            server.login(config['MAIL_USERNAME'], config['MAIL_PASSWORD'])
        server.send_message(message)


def try_mail(recipient, subject, body, **extra):
    """Send, and say whether it worked instead of raising."""
    if not mail_enabled():
        return False
    try:
        send_mail(recipient, subject, body, **extra)
    except (OSError, ValueError):
        # ValueError: an address that cannot be written into a header.
        current_app.logger.exception('Could not send mail')
        return False
    return True
