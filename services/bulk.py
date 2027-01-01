"""What every bulk page of the panel shares: the template, finding books by name, and a zip of pictures.

A picture belongs to the row it is named after; one that fits none is only
reported. ``kind`` is the module of the thing being made, such as
``collection_import``. It reads the sheet and stores the rows. Rows that are
on the site already are marked ``present`` and left alone.
"""
from contextlib import contextmanager
from io import BytesIO
import re
from zipfile import BadZipFile, ZipFile
import zlib

from flask import current_app
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from models.Book import Books
from services.images import picture_type, store_picture, zip_entries
from services.storage_errors import StorageFailure
from services.text import fa_digits, loose_key
from services.unit_of_work import transaction


def write_workbook(*sheets):
    """Return an Excel file with ``(name, rows, widths)`` sheets; the first row of each is its header."""
    workbook = Workbook(write_only=True)
    bold, wrap = Font(bold=True), Alignment(vertical='top', wrap_text=True)
    for name, rows, widths, *header in sheets:
        header = not header or header[0]
        sheet = workbook.create_sheet(name)
        sheet.sheet_view.rightToLeft = True
        for number, width in enumerate(widths, start=1):
            sheet.column_dimensions[get_column_letter(number)].width = width
        if header:
            sheet.freeze_panes = 'A2'
        for place, row in enumerate(rows):
            cells = []
            for value in row:
                cell = WriteOnlyCell(sheet, value=ILLEGAL_CHARACTERS_RE.sub('', value or ''))
                # A title that begins with "=" must stay text.
                cell.data_type = 's'
                cell.alignment = wrap
                if header and place == 0:
                    cell.font = bold
                cells.append(cell)
            sheet.append(cells)
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


def guide(lines):
    return 'راهنما', [[line] for line in lines], (110,), False


def book_list():
    books = Books.kept().with_entities(Books.title, Books.original_title, Books.slug, Books.is_draft).order_by(Books.title)
    return 'فهرست کتاب‌ها', [['عنوان', 'عنوان اصلی', 'نشانی', 'وضعیت']] + [
        [title, original, slug, 'پیش‌نویس' if draft else 'منتشرشده'] for title, original, slug, draft in books
    ], (44, 50, 44, 14)


class Shelf:
    """Finds a book by what the file calls it."""

    def __init__(self):
        self.by_slug, self.by_original, self.by_title = {}, {}, {}
        for book in Books.kept().order_by(Books.id):
            self.by_slug[book.slug] = [book]
            self.by_original.setdefault(loose_key(book.original_title), []).append(book)
            self.by_title.setdefault(loose_key(book.title), []).append(book)

    def find(self, name):
        key = loose_key(name)
        if not key:
            return []
        return self.by_slug.get(name) or self.by_original.get(key) or self.by_title.get(key) or []

    def names(self, cell):
        """The names in one cell. A title may itself hold a separator."""
        for line in filter(None, (line.strip() for line in cell.splitlines())):
            if self.find(line):
                yield line
            else:
                yield from filter(None, (name.strip() for name in re.split('[؛;]', line)))


def isolate(name):
    """Keep a file name in its own direction inside a Persian line."""
    return f'\u2068{name}\u2069'


def _picture_key(name):
    """Compare a file name with a name on the site, whatever its ending."""
    return loose_key(re.sub(r'\.(jpe?g|png|webp)$', '', str(name or ''), flags=re.IGNORECASE).replace('&', ' and '))


def _no_article(name):
    """«tipping-point» is «The Tipping Point» as well."""
    return re.sub(r'^\s*(?:the|an?)[\s_-]+', '', str(name or ''), flags=re.IGNORECASE)


def _picture_keys(name):
    """What a file may be named after: all of its name, or the part after a number such as ``001-``."""
    names = name, re.sub(r'^\s*\d+[\s._-]+', '', name)
    return [key for key in dict.fromkeys(_picture_key(way) for way in (*names, *map(_no_article, names))) if key]


@contextmanager
def _open_zip(stream, errors):
    """Open the zip of pictures; without one, or with a broken one, there is None."""
    files = None
    if stream is not None:
        try:
            files = ZipFile(stream)
        except (BadZipFile, OSError, ValueError):
            errors.append('فایل عکس‌ها باز نشد. باید یک فایل zip باشد.')
    try:
        yield files
    finally:
        if files is not None:
            files.close()


def _match(files, targets, notes, words):
    """Return ``{place in targets: (entry, file name)}``.

    ``targets`` holds equally many names of each row, the surest first.
    """
    matched, levels = {}, []
    for change in (str, _no_article):
        for level in range(max(map(len, targets), default=0)):
            places = {}
            for place, names in enumerate(targets):
                places.setdefault(_picture_key(change(names[level] or '')), []).append(place)
            levels.append(places)
    for entry, path in zip_entries(files):
        found = next((places[key] for key in _picture_keys(path.name) for places in levels if key in places), [])
        if not found:
            notes.append(f'عکس «{isolate(path.name)}» با نام هیچ {words["any"]} یکی نیست.')
        elif len(found) > 1:
            notes.append(f'عکس «{isolate(path.name)}» به بیش از یک {words["one"]} می‌خورد. {words["title"]} را روی آن بگذارید.')
        elif found[0] in matched:
            notes.append(f'عکس «{isolate(path.name)}» کنار گذاشته شد، چون «{isolate(matched[found[0]][1])}» هم برای همان {words["one"]} است.')
        else:
            matched[found[0]] = entry, path.name
    for place, (entry, name) in list(matched.items()):
        try:
            usable = picture_type(files, entry)
        except (BadZipFile, zlib.error, RuntimeError, NotImplementedError, OSError):  # broken or locked with a password
            usable = None
        if not usable:
            notes.append(f'«{isolate(name)}» عکس JPG، PNG یا WebP با حجم حداکثر ۱۵ مگابایت نیست.')
            del matched[place]
    return matched


def _keep(files, pictures, notes, save):
    """Store each ``(id, picture it has now, entry, name)`` and hand it to ``save(id, picture it has now, new one)``."""
    bucket, saved = current_app.config['MINIO_BOOK_COVER_BUCKET'], 0
    for place, (key, cover, entry, name) in enumerate(pictures):
        try:
            stored = store_picture(files, entry, bucket)
        except StorageFailure:
            notes.append(f'فضای ذخیره‌سازی جواب نداد و {fa_digits(len(pictures) - place)} عکس ذخیره نشد. همین zip را در بخش ۳ دوباره بفرستید.')
            break
        except (BadZipFile, zlib.error, RuntimeError, NotImplementedError, OSError):
            notes.append(f'عکس «{isolate(name)}» خراب است و خوانده نشد.')
            continue
        with transaction():
            saved += save(key, cover, stored)
    return saved


def run(kind, stream, save, archive=None):
    """Check the file and, when ``save`` is true and it is clean, make its rows."""
    errors, notes = [], []
    with _open_zip(archive, errors) as files:
        plans = kind.check(stream, errors)
        matched = {}
        if files is not None and not errors:
            matched = _match(files, [kind.names(plan) for plan in plans], notes, kind.WORDS)
        # Their pictures were matched too, so that these are not reported as strangers.
        matched = {place: found for place, found in matched.items() if 'present' not in plans[place]}
        report = {
            'errors': errors, 'notes': notes, 'saved': False, 'pictures': len(matched), 'with_zip': files is not None,
            'skipped': [plan['name'] for plan in plans if 'present' in plan] if not errors else [],
            'items': [
                {'name': plan['name'], 'note': kind.note(plan), 'picture': place in matched} for place, plan in enumerate(plans)
                if 'present' not in plan
            ] if not errors else [],
        }
        if save and not errors:
            with transaction() as session, session.no_autoflush:
                kind.store(session, [plan for plan in plans if 'present' not in plan])
            report['saved'] = True
            pictures = [(plans[place]['row'].id, '', entry, name) for place, (entry, name) in sorted(matched.items())]
            report['pictures'] = _keep(files, pictures, notes, kind.save_picture) if pictures else 0
    return report


def attach(kind, archive, save, replace=False):
    """Give what is on the site already the pictures named after it."""
    errors, notes = [], []
    report = {'errors': errors, 'notes': notes, 'saved': False, 'names': [], 'without': [], 'had': 0, 'pictures': 0}
    with _open_zip(archive, errors) as files:
        if files is None:
            return report
        rows = kind.present()
        matched = _match(files, [names for *_, names in rows], notes, kind.WORDS)
        report['without'] = [
            (name, second) for place, (_, name, second, picture, _) in enumerate(rows) if not picture and place not in matched
        ]
        pictures = []
        for place, (entry, file_name) in sorted(matched.items()):
            key, name, _, picture, _ = rows[place]
            if picture and not replace:
                report['had'] += 1
            else:
                pictures.append((key, picture, entry, file_name))
                report['names'].append(name)
        report['pictures'] = len(pictures)
        if save:
            report['pictures'] = _keep(files, pictures, notes, kind.save_picture)
            report['saved'] = True
    return report
