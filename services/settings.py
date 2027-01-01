"""Settings an admin can change in the panel, with the environment as the default."""
from flask import current_app, g
from sqlalchemy.exc import SQLAlchemyError

from config import db
from models.Site import SiteSettings
from services.unit_of_work import transaction

SOCIALS = (
    ('instagram', 'اینستاگرام'), ('telegram', 'تلگرام'), ('x', 'ایکس (توییتر)'),
    ('linkedin', 'لینکدین'), ('youtube', 'یوتیوب'), ('aparat', 'آپارات'),
)


def _stored():
    """Read all of them once per request."""
    if 'site_settings' not in g:
        try:
            g.site_settings = {row.name: row.value for row in SiteSettings.query}
        except SQLAlchemyError:
            # The error page asks too, also when the database is what failed.
            db.session.rollback()
            g.site_settings = {}
    return g.site_settings


def subscription_required():
    value = _stored().get('subscription_required')
    return current_app.config['SUBSCRIPTION_REQUIRED'] if value is None else value == 'true'


def trial_days():
    value = _stored().get('trial_days')
    return current_app.config['TRIAL_DAYS'] if value is None else int(value)


def socials():
    """The networks that have an address, as (key, label, address)."""
    return [(key, label, _stored()[key]) for key, label in SOCIALS if _stored().get(key)]


def android_app():
    return _stored().get('android_app')


def save(values):
    with transaction() as session:
        for name, value in values.items():
            session.merge(SiteSettings(name=name, value=value))
    g.pop('site_settings', None)
