"""Attempt limits, counted in the database so every web worker shares them."""
from datetime import datetime, timedelta
from hashlib import sha256

from models.Site import RateHits
from services.unit_of_work import transaction

# action: (attempts, minutes)
LIMITS = {
    'login-pair': (5, 15),      # one address trying one account
    'login-ip': (50, 15),       # many people can share a mobile operator's address
    'login-account': (50, 60),  # one account tried from many addresses
    'register-ip': (20, 60),
    'google-ip': (50, 15),
    'mail-ip': (20, 60),
    'mail-account': (4, 60),
    'contact-ip': (5, 60),
    'coupon-user': (10, 60),
    'gift-user': (10, 60),
    'check-user': (20, 60),
}


def _bucket(action, key):
    return sha256(f'{action}:{key}'.encode()).hexdigest()


def hit(action, key):
    """Count one attempt and say whether it is still within the limit."""
    attempts, minutes = LIMITS[action]
    bucket = _bucket(action, key)
    with transaction() as session:
        session.add(RateHits(bucket=bucket))
    since = datetime.utcnow() - timedelta(minutes=minutes)
    return RateHits.query.filter(RateHits.bucket == bucket, RateHits.created_at > since).count() <= attempts


def allow(*pairs):
    """Count an attempt against every ``(action, key)`` pair."""
    return all([hit(action, key) for action, key in pairs])


def forgive(action, key):
    """Forget earlier attempts, for example after a correct password."""
    with transaction():
        RateHits.query.filter_by(bucket=_bucket(action, key)).delete()


def forget_old():
    with transaction():
        return RateHits.query.filter(RateHits.created_at < datetime.utcnow() - timedelta(days=1)).delete()
