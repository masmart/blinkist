"""Small text helpers shared by controllers and templates."""
from datetime import datetime, timedelta
import re
import unicodedata
from urllib.parse import urlsplit

from flask import request, url_for

_FA_DIGITS = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')
_LATIN_DIGITS = str.maketrans('۰۱۲۳۴۵۶۷۸۹', '0123456789')
_ARABIC_TO_PERSIAN = str.maketrans({'ي': 'ی', 'ك': 'ک'})


def name_key(name):
    """Compare file names and book addresses alike: a Mac takes letters such as آ apart."""
    return unicodedata.normalize('NFC', name).strip().casefold()


def loose_key(value):
    """Compare names whatever their spaces, half-spaces, marks and digits."""
    value = normalize_query(str(value or '')).translate(_LATIN_DIGITS)
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKD', value)).casefold()


def fa_digits(value):
    """Render a number with Persian digits; missing values become empty."""
    return '' if value is None else str(value).translate(_FA_DIGITS)


def format_rating(value):
    return '—' if not value else fa_digits(f'{value:.1f}'.replace('.0', '').replace('.', '٫'))


def format_toman(value):
    return fa_digits(f'{value:,}'.replace(',', '٬')) + ' تومان'


_JALALI_MONTHS = (
    'فروردین', 'اردیبهشت', 'خرداد', 'تیر', 'مرداد', 'شهریور', 'مهر', 'آبان', 'آذر', 'دی', 'بهمن', 'اسفند',
)


def jalali_date(value):
    """Write a UTC datetime as a Persian calendar date in Tehran."""
    if value is None:
        return ''
    # Day 1 is 1 Farvardin 979 (20 March 1600); leap years repeat every 33.
    days = (value + timedelta(hours=3, minutes=30)).toordinal() - 584102
    year = 979 + 33 * (days // 12053)
    days %= 12053
    year += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        year += (days - 1) // 365
        days = (days - 1) % 365
    month, day = divmod(days, 31) if days < 186 else divmod(days - 186, 30)
    if days >= 186:
        month += 6
    return f'{fa_digits(day + 1)} {_JALALI_MONTHS[month]} {fa_digits(year)}'


WEEKDAYS = ('دوشنبه', 'سه‌شنبه', 'چهارشنبه', 'پنجشنبه', 'جمعه', 'شنبه', 'یکشنبه')


def day_name(day):
    """A date with its weekday, such as «شنبه ۱۲ دی ۱۴۰۵»."""
    return f'{WEEKDAYS[day.weekday()]} {jalali_date(datetime(day.year, day.month, day.day, 12))}'


def tehran_day(value):
    return day_name(value + timedelta(hours=3, minutes=30))


def tehran_clock(value):
    return fa_digits((value + timedelta(hours=3, minutes=30)).strftime('%H:%M'))


def day_and_hour(value):
    """Write a UTC moment as a day and hour in Tehran."""
    return f'{tehran_day(value)}، ساعت {tehran_clock(value)}'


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
