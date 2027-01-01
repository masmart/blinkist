"""Search that reads names the way people type them.

Spaces, half-spaces, vowel marks, hamza and punctuation make no difference:
«عادت های اتمی» finds «عادت‌های اتمی», and «مولف» finds «مؤلّف». Names are folded
inside the database, so nothing extra has to be stored or kept up to date.
"""
import re
import sqlite3

from sqlalchemy import event, false, func, or_
from sqlalchemy.engine import Engine

from config import db
from services.text import like_pattern

_SAME = {
    'آ': 'ا', 'أ': 'ا', 'إ': 'ا', 'ٱ': 'ا', 'ي': 'ی', 'ى': 'ی', 'ئ': 'ی', 'ك': 'ک', 'ؤ': 'و', 'ة': 'ه', 'ۀ': 'ه', 'ە': 'ه',
    **dict(zip('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')),
}
_IGNORED = ''.join([
    *map(chr, range(0x064B, 0x0660)), '\u0670\u0640\u0621',  # vowel marks, hamza above and below, the long dash, ء
    ' \t\r\n\u00a0\u2009\u202f\u200b\u200c\u200d\u200e\u200f\ufeff',
    '.,:;!?\'"`()[]{}<>/\\|_-+*&%#@~^=$،؛؟٪٫٬٭«»‹›“”‘’…–—·•',
])
_FROM = ''.join(_SAME) + _IGNORED
_TO = ''.join(_SAME.values())
_TABLE = str.maketrans(_FROM[:len(_TO)], _TO, _IGNORED)
# «خلاصه‌ی کتاب» and «خلاصه ی کتاب» are «خلاصهٔ کتاب» as well.
_EZAFE = '[هة][ \u200c][یي]([ \u200c]|$)'


def fold(value):
    return None if value is None else re.sub(_EZAFE, 'ه', value).translate(_TABLE).lower()


@event.listens_for(Engine, 'connect')
def _teach_sqlite(connection, _):
    if isinstance(connection, sqlite3.Connection):
        connection.create_function('varaq_fold', 1, fold, deterministic=True)


def _folded(column):
    if db.engine.dialect.name == 'sqlite':
        return func.varaq_fold(column)
    return func.lower(func.translate(func.regexp_replace(column, _EZAFE, 'ه', 'g'), _FROM, _TO))


def names_match(text, *columns):
    """A condition that one of ``columns`` contains ``text``, however it is written."""
    text = fold(text)
    if not text:
        return false()  # Only signs, such as «؟».
    return or_(*(_folded(column).like(like_pattern(text), escape='\\') for column in columns))
