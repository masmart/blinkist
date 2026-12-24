"""Small text helpers shared by controllers and templates."""
import re
from urllib.parse import urlsplit

from flask import request, url_for

_FA_DIGITS = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')
_ARABIC_TO_PERSIAN = str.maketrans({'ي': 'ی', 'ك': 'ک'})


def fa_digits(value):
    """Render a number with Persian digits; missing values become empty."""
    return '' if value is None else str(value).translate(_FA_DIGITS)


def format_rating(value):
    return '—' if not value else fa_digits(f'{value:.1f}'.replace('.0', '').replace('.', '٫'))


def normalize_query(value):
    return (value or '').strip().translate(_ARABIC_TO_PERSIAN)


def like_pattern(value):
    """Build a LIKE pattern (escape='\\\\') that treats % and _ literally."""
    escaped = value.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    return f'%{escaped}%'


def slugify(value):
    return re.sub(r'[^\w\u200c]+', '-', (value or '').strip()).strip('-').lower()


def unique_slug(model, value, current_id=None):
    """Return a slug no other row uses, including soft-deleted rows."""
    base = slugify(value)[:240] or 'item'
    slug, number = base, 2
    while True:
        query = model.query.filter(model.slug == slug)
        if current_id is not None:
            query = query.filter(model.id != current_id)
        if query.first() is None:
            return slug
        slug, number = f'{base}-{number}', number + 1


def safe_next(default_endpoint='dashboard_bp.dashboard_view'):
    """Return the requested ``next`` path only when it stays on this site."""
    target = request.values.get('next', '')
    parts = urlsplit(target)
    if (
        target.startswith('/')
        and not target.startswith('//')
        and '\\' not in target
        and not re.search(r'[\x00-\x1f]', target)
        and not parts.netloc
        and not parts.scheme
    ):
        return target
    return url_for(default_endpoint)
