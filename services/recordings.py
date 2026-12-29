"""Tell which book and idea a recording belongs to, from its folder and file name.

The folder carries the book's address and the file the idea's number:
``deep-work/0.m4a`` is the introduction, ``deep-work/1.m4a`` the first idea and
``deep-work/book.m4a`` one recording of the whole book.
"""
from collections import defaultdict
from html import unescape
from pathlib import PurePosixPath
import re
import unicodedata

from flask import current_app
from itsdangerous import BadSignature, URLSafeSerializer
from sqlalchemy.orm import load_only, selectinload

from models.Author import Authors
from models.Book import Audios, Books, Ideas
from services.storage import AUDIO_EXTENSIONS
from services.text import name_key

WHOLE = 'book'
MAX_FILES = 30_000


class Recording:
    """Where one file goes. ``error`` says why it goes nowhere."""

    def __init__(self, path):
        self.path = path
        self.book = self.idea = self.audio = None
        self.whole = False
        self.error = ''

    @property
    def part(self):
        return 'کل کتاب' if self.whole else self.idea.title if self.idea else ''


def _group(rows):
    found = {}
    for row in rows:
        found.setdefault(row.book_id, []).append(row)
    return found


def title_key(value):
    """Ignore punctuation, accents and spacing, without guessing similar titles."""
    value = unescape(value or '').casefold().replace('&', ' and ')
    value = unicodedata.normalize('NFKD', value).translate(str.maketrans({'ي': 'ی', 'ك': 'ک'}))
    return ''.join(char for char in value if char.isalnum())


def _book_index(books):
    slugs, titles = defaultdict(list), defaultdict(list)
    for book in books:
        slugs[name_key(book.slug)].append(book)
        for key in {title_key(book.title), title_key(book.original_title)} - {''}:
            titles[key].append(book)
    return slugs, titles


def _find_book(folder, slugs, titles):
    direct = slugs.get(name_key(folder), [])
    if direct:
        return direct
    # First try the entire folder as a title (a title may itself contain " - ").
    direct = titles.get(title_key(folder), [])
    if direct:
        return direct
    parts = re.split(r'\s+[-–—]\s+', folder, maxsplit=1)
    if len(parts) != 2:
        return []
    author, title = parts
    candidates = titles.get(title_key(title), [])
    if len(candidates) < 2:
        return candidates
    author_key = title_key(author)
    matching = []
    for book in candidates:
        author_names = {
            title_key(value) for item in book.authors for value in (item.name, item.original_name) if value
        }
        author_names.add(title_key(' and '.join(item.original_name or item.name for item in book.authors)))
        if author_key in author_names:
            matching.append(book)
    return matching or candidates


def _find_part(item, name, ideas):
    stem = name_key(name.stem)
    if stem == WHOLE:
        item.whole = True
        return
    numbered = re.fullmatch(r'(\d+)(?:\s*[-–—]\s*(.+))?', stem)
    title = numbered.group(2) if numbered else stem
    key = title_key(title)
    by_title = [idea for idea in ideas if key and title_key(idea.title) == key]
    if not by_title and len(key) >= 35:
        # The source truncates long file names. Accept only an unambiguous prefix.
        by_title = [idea for idea in ideas if title_key(idea.title).startswith(key)]
    if len(by_title) == 1:
        item.idea = by_title[0]
        return
    if len(by_title) > 1:
        item.error = 'عنوان فایل با چند بلینک مطابقت دارد؛ شماره و عنوان را بررسی کنید.'
        return
    # Full recordings use "01 - English Book Title.m4a". A blink with the same
    # title wins above; later numbered chapters must never become whole books.
    if key and key in {title_key(item.book.title), title_key(item.book.original_title)} and (
        not numbered or int(numbered.group(1)) == 1
    ):
        item.whole = True
        return
    if numbered:
        order = int(numbered.group(1))
        matches = [idea for idea in ideas if idea.order == order]
        if len(matches) == 1:
            idea = matches[0]
            # English titles can be checked directly; Persian titles may be translations.
            english = lambda value: re.search(r'[a-z]', value, re.I) is not None
            introduction = order == 0 and key in ('introduction', 'preface', 'پیشگفتار', 'مقدمه')
            if title and english(title) and english(idea.title) and not introduction:
                item.error = 'عنوان فایل با عنوان بلینک این شماره مطابقت ندارد.'
            else:
                item.idea = idea
            return
        item.error = 'این کتاب بلینکی با این شماره ندارد یا شماره تکراری است.'
        return
    item.error = 'بلینکی با این عنوان پیدا نشد؛ نام فایل باید عنوان بلینک، شماره یا book باشد.'


def _existing(item, audios):
    idea_id = item.idea.id if item.idea else None
    item.audio = next((audio for audio in reversed(audios) if audio.idea_id == idea_id), None)


def match(paths):
    """Return a ``Recording`` for each path such as ``audio/deep-work/1.m4a``."""
    if not paths:
        return []
    catalog = Books.kept().options(
        load_only(Books.id, Books.slug, Books.title, Books.original_title),
        selectinload(Books.authors).load_only(Authors.name, Authors.original_name),
    ).all()
    slugs, titles = _book_index(catalog)
    folders = {PurePosixPath(path).parent.name for path in paths}
    matches = {folder: _find_book(folder, slugs, titles) for folder in folders}
    books = {book.id: book for candidates in matches.values() if len(candidates) == 1 for book in candidates}
    ideas = _group(Ideas.active().options(
        load_only(Ideas.id, Ideas.book_id, Ideas.order, Ideas.title),
    ).filter(Ideas.book_id.in_(books))) if books else {}
    audios = _group(Audios.active().filter(Audios.book_id.in_(books)).order_by(Audios.id)) if books else {}
    found, taken = [], set()
    for path in paths:
        item = Recording(path)
        found.append(item)
        name = PurePosixPath(path)
        candidates = matches.get(name.parent.name, [])
        item.book = candidates[0] if len(candidates) == 1 else None
        if name.suffix.lower().lstrip('.') not in AUDIO_EXTENSIONS:
            item.error = 'فایل صوتی نیست (فقط M4A، MP3 و WAV).'
        elif not name.parent.name:
            item.error = 'داخل پوشهٔ هیچ کتابی نیست.'
        elif len(candidates) > 1:
            item.error = 'چند کتاب با این عنوان پیدا شد؛ نام نویسنده یا نشانی کتاب را در نام پوشه بگذارید.'
        elif item.book is None:
            item.error = f'کتابی با نام یا نشانی «{name.parent.name}» در سایت نیست.'
        else:
            _find_part(item, name, ideas.get(item.book.id, ()))
        if item.error:
            continue
        place = (item.book.id, item.idea.id if item.idea else None)
        if place in taken:
            item.error = 'فایل دیگری هم برای همین بخش انتخاب شده است.'
            continue
        taken.add(place)
        # The newest one is the one being played.
        _existing(item, audios.get(item.book.id, ()))
    return found


def _signer():
    return URLSafeSerializer(current_app.config['SECRET_KEY'], salt='audio-import-match')


def ticket(item):
    """Keep the checked destination across uploads, without rescanning the catalog."""
    return _signer().dumps({'path': item.path, 'book': item.book.id, 'idea': item.idea.id if item.idea else None})


def from_ticket(token, path):
    try:
        data = _signer().loads(token)
    except BadSignature:
        raise ValueError('نتیجهٔ تطبیق معتبر نیست؛ پوشه را دوباره انتخاب کنید.')
    if not isinstance(data, dict) or data.get('path') != path or type(data.get('book')) is not int:
        raise ValueError('مسیر فایل با نتیجهٔ تطبیق یکسان نیست؛ پوشه را دوباره انتخاب کنید.')
    item = Recording(path)
    item.book = Books.kept().filter_by(id=data['book']).first()
    if item.book is None:
        raise ValueError('این کتاب دیگر موجود نیست؛ پوشه را دوباره انتخاب کنید.')
    idea_id = data.get('idea')
    if idea_id is None:
        item.whole = True
    else:
        item.idea = Ideas.active().filter_by(id=idea_id, book_id=item.book.id).first()
        if item.idea is None:
            raise ValueError('این بلینک دیگر موجود نیست؛ پوشه را دوباره انتخاب کنید.')
    _existing(item, Audios.active().filter_by(book_id=item.book.id).order_by(Audios.id).all())
    return item
