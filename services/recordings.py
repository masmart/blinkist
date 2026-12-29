"""Tell which book and idea a recording belongs to, from its folder and file name.

The folder carries the book's address and the file the idea's number:
``deep-work/0.m4a`` is the introduction, ``deep-work/1.m4a`` the first idea and
``deep-work/book.m4a`` one recording of the whole book.
"""
from pathlib import PurePosixPath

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


def match(paths):
    """Return a ``Recording`` for each path such as ``audio/deep-work/1.m4a``."""
    keys = {name_key(PurePosixPath(path).parent.name) for path in paths}
    ids = {
        name_key(slug): key for key, slug in Books.kept().with_entities(Books.id, Books.slug) if name_key(slug) in keys
    }
    books = {book.id: book for book in Books.kept().filter(Books.id.in_(ids.values()))} if ids else {}
    ideas = _group(Ideas.active().filter(Ideas.book_id.in_(books))) if books else {}
    audios = _group(Audios.active().filter(Audios.book_id.in_(books)).order_by(Audios.id)) if books else {}
    found, taken = [], set()
    for path in paths:
        item = Recording(path)
        found.append(item)
        name = PurePosixPath(path)
        stem = name_key(name.stem)
        item.book = books.get(ids.get(name_key(name.parent.name)))
        if name.suffix.lower().lstrip('.') not in AUDIO_EXTENSIONS:
            item.error = 'فایل صوتی نیست (فقط M4A، MP3 و WAV).'
        elif not name.parent.name:
            item.error = 'داخل پوشهٔ هیچ کتابی نیست.'
        elif item.book is None:
            item.error = f'کتابی با نشانی «{name.parent.name}» در سایت نیست.'
        elif stem == WHOLE:
            item.whole = True
        elif not stem.isdecimal():
            item.error = 'نام فایل باید شمارهٔ ایده یا book باشد.'
        else:
            item.idea = next((idea for idea in ideas.get(item.book.id, ()) if idea.order == int(stem)), None)
            if item.idea is None:
                item.error = 'این کتاب ایده‌ای با این شماره ندارد.'
        if item.error:
            continue
        place = (item.book.id, item.idea.id if item.idea else None)
        if place in taken:
            item.error = 'فایل دیگری هم برای همین بخش انتخاب شده است.'
            continue
        taken.add(place)
        # The newest one is the one being played.
        item.audio = next((audio for audio in reversed(audios.get(item.book.id, ())) if audio.idea_id == place[1]), None)
    return found
