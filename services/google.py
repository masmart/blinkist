"""Sign-in with Google: the OpenID Connect code flow, without a library.

The answer with the member's address comes straight from Google over HTTPS, so
its signature need not be checked again (OpenID Connect Core, 3.1.3.7).
"""
from base64 import urlsafe_b64decode, urlsafe_b64encode
from hashlib import sha256
import json
from secrets import compare_digest, token_urlsafe
import time
from types import SimpleNamespace
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from flask import current_app

from services.mail import site_url

AUTHORIZE = 'https://accounts.google.com/o/oauth2/v2/auth'
TOKEN = 'https://oauth2.googleapis.com/token'
ISSUERS = ('https://accounts.google.com', 'accounts.google.com')


class GoogleError(Exception):
    """Google did not answer, or answered with something that cannot be trusted."""


def enabled():
    return bool(current_app.config['GOOGLE_CLIENT_ID'] and current_app.config['GOOGLE_CLIENT_SECRET'])


def begin():
    """Return Google's address and what the session must remember until the visitor comes back."""
    kept = {'state': token_urlsafe(24), 'nonce': token_urlsafe(24), 'verifier': token_urlsafe(48)}
    challenge = urlsafe_b64encode(sha256(kept['verifier'].encode()).digest()).rstrip(b'=').decode()
    return AUTHORIZE + '?' + urlencode({
        'client_id': current_app.config['GOOGLE_CLIENT_ID'], 'redirect_uri': site_url('user_bp.google_callback_view'),
        'response_type': 'code', 'scope': 'openid email profile', 'state': kept['state'], 'nonce': kept['nonce'],
        'code_challenge': challenge, 'code_challenge_method': 'S256', 'prompt': 'select_account',
    }), kept


def _ask(fields):
    with urlopen(Request(TOKEN, data=urlencode(fields).encode()), timeout=10) as answer:
        return json.loads(answer.read(100_000))


def finish(kept, state, code):
    """Trade the code for who the visitor is: ``id``, ``email``, ``name`` and ``sure``.

    ``sure`` says that Google itself runs the address; for others it only knows
    that the visitor owned the address once.
    """
    if not kept or not code or not compare_digest(kept['state'].encode(), (state or '').encode()):
        raise GoogleError('the answer does not belong to this visit')
    try:
        token = _ask({
            'client_id': current_app.config['GOOGLE_CLIENT_ID'], 'client_secret': current_app.config['GOOGLE_CLIENT_SECRET'],
            'code': code, 'code_verifier': kept['verifier'], 'grant_type': 'authorization_code',
            'redirect_uri': site_url('user_bp.google_callback_view'),
        })['id_token']
        body = token.split('.')[1]
        who = json.loads(urlsafe_b64decode(body + '=' * (-len(body) % 4)))
        email = who['email'].strip().lower()
        valid = (
            who['iss'] in ISSUERS and who['aud'] == current_app.config['GOOGLE_CLIENT_ID']
            and who['exp'] > time.time() - 60 and compare_digest(who['nonce'], kept['nonce'])
        )
        found = SimpleNamespace(
            id=str(who['sub']), email=email, name=(who.get('name') or '').strip()[:255],
            sure=bool(who.get('hd')) or email.endswith('@gmail.com'),
        )
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:  # HTTP errors are OSErrors
        raise GoogleError(f'{type(error).__name__}: {error}') from error
    if not valid or who.get('email_verified') not in (True, 'true') or len(email) > 255:
        raise GoogleError('the answer is not valid')
    return found
