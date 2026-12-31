"""Make many collections at once from an Excel file.

Each row is one new collection. Books are named by their address, their
original title or their title on the site. The whole file is checked first;
one wrong row means that nothing is saved.

The covers come in a zip beside it, or later on their own. A picture belongs
to the collection it is named after; one that fits none is only reported.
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
from models.Category import Categories
from models.Collection import Collections, Curators, collection_books
from services.importer import open_workbook, sheet_rows
from services.images import picture_type, store_picture, zip_entries
from services.links import save_links
from services.storage_errors import StorageFailure
from services.text import fa_digits, loose_key, unique_slug
from services.unit_of_work import transaction

SHEET = 'مجموعه‌ها'
COLUMNS = {
    'نام': 'name', 'نام انگلیسی': 'original_name', 'زیرنویس': 'tagline', 'توضیحات': 'description',
    'گردآورنده': 'curator', 'دسته‌بندی‌ها': 'categories', 'کتاب‌ها': 'books',
    'نام عکس': 'picture',
}
WIDTHS = (32, 32, 44, 70, 20, 32, 70, 24)
LABELS = {field: label for label, field in COLUMNS.items()}
REQUIRED = ('name', 'original_name', 'tagline', 'description', 'books')
SHORT = ('name', 'original_name', 'tagline', 'curator')
CURATOR = 'ورق'
GUIDE = (
    'برگهٔ «مجموعه‌ها» را پر کنید. هر ردیف یک مجموعهٔ تازه است.',
    'نام، نام انگلیسی، زیرنویس، توضیحات و کتاب‌ها لازم‌اند. گردآورنده و دسته‌بندی‌ها اختیاری‌اند.',
    'در خانهٔ «کتاب‌ها» بین کتاب‌ها ؛ بگذارید یا هر کتاب را در یک خط بنویسید. کتاب‌ها با همین ترتیب در مجموعه می‌آیند.',
    'هر کتاب را با عنوان، عنوان اصلی یا نشانی‌اش بنویسید. همه را می‌توانید از برگهٔ «فهرست کتاب‌ها» کپی کنید.',
    'اگر چند کتاب یک عنوان دارند، نشانی کتاب را بنویسید.',
    'بین دسته‌بندی‌ها ؛ یا ، بگذارید. نام‌ها در برگهٔ «فهرست دسته‌بندی‌ها» هست.',
    'اگر گردآورنده خالی بماند، «ورق» نوشته می‌شود.',
    'عکس‌ها را در یک فایل zip کنار همین فایل بفرستید. اسم هر عکس نام یا نام انگلیسی مجموعه‌اش باشد، مثل Focus.jpg یا 001-focus.jpg.',
    'اگر اسم عکس‌ها چیز دیگری است، مثلاً 1.jpg، آن را در ستون «نام عکس» بنویسید.',
)


def template():
    """An empty sheet to fill in, and lists of the names it may use."""
    workbook = Workbook(write_only=True)
    bold, wrap = Font(bold=True), Alignment(vertical='top', wrap_text=True)

    def add(name, rows, widths, header=True):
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

    add(SHEET, [list(COLUMNS)], WIDTHS)
    add('راهنما', [[line] for line in GUIDE], (110,), header=False)
    books = Books.kept().with_entities(Books.title, Books.original_title, Books.slug, Books.is_draft).order_by(Books.title)
    add('فهرست کتاب‌ها', [['عنوان', 'عنوان اصلی', 'نشانی', 'وضعیت']] + [
        [title, original, slug, 'پیش‌نویس' if draft else 'منتشرشده'] for title, original, slug, draft in books
    ], (44, 50, 44, 14))
    add('فهرست دسته‌بندی‌ها', [['نام']] + [[item.name] for item in Categories.active().order_by(Categories.name)], (40,))
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


class _Shelf:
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


def _check(stream, errors):
    workbook = open_workbook(stream, errors)
    if workbook is None:
        return []
    name = SHEET if SHEET in workbook.sheetnames else workbook.sheetnames[0]
    rows = list(sheet_rows(workbook, name, COLUMNS, errors))
    if not rows and not errors:
        errors.append('هیچ ردیفی پر نشده است.')
    if errors:
        return []
    shelf = _Shelf()
    categories = {loose_key(item.name): item for item in Categories.active()}
    taken = {loose_key(item.name) for item in Collections.active()}
    seen, plans = set(), []
    for number, row in rows:
        row = {field: str(value) for field, value in row.items()}

        def wrong(text):
            errors.append(f'ردیف {fa_digits(number)}: {text}')

        missing = [LABELS[field] for field in REQUIRED if field not in row]
        if missing:
            wrong('خالی است: ' + '، '.join(missing))
        for field in SHORT:
            if len(row.get(field, '')) > 255:
                wrong(f'«{LABELS[field]}» بیش از ۲۵۵ نویسه است.')
        if 'name' in row:
            key = loose_key(row['name'])
            if key in taken:
                wrong(f'مجموعهٔ «{row["name"]}» از قبل در سایت هست.')
            elif key in seen:
                wrong(f'مجموعهٔ «{row["name"]}» در این فایل تکراری است.')
            seen.add(key)
        books, chosen = [], []
        for title in shelf.names(row.get('books', '')):
            found = shelf.find(title)
            if not found:
                wrong(f'کتاب «{title}» پیدا نشد.')
            elif len(found) > 1:
                wrong(f'چند کتاب با نام «{title}» هست. نشانی یکی را بنویسید: ' + '، '.join(book.slug for book in found))
            elif found[0] not in books:
                books.append(found[0])
        if 'books' in row and not row['books'].strip('؛; \n'):
            wrong('خالی است: کتاب‌ها')
        for title in filter(None, (part.strip() for part in re.split('[،؛;,\n]', row.get('categories', '')))):
            category = categories.get(loose_key(title))
            if category is None:
                wrong(f'دسته‌بندی «{title}» وجود ندارد.')
            elif category not in chosen:
                chosen.append(category)
        plans.append({**row, 'books': books, 'categories': chosen, 'curator': row.get('curator', CURATOR)})
    return plans


def _store(session, plans):
    curators = {}
    for curator in Curators.active().order_by(Curators.id.desc()):
        curators[curator.name] = curator
    for plan in plans:
        if plan['curator'] not in curators:
            curators[plan['curator']] = Curators(name=plan['curator'], avatar='')
        collection = Collections(
            slug=unique_slug(Collections, plan['name']), curators=curators[plan['curator']], cover_image='',
            categories=plan['categories'],
            **{field: plan[field] for field in ('name', 'original_name', 'tagline', 'description')},
        )
        session.add(collection)
        plan['collection'] = collection
        # Stores the row too, so the next address is compared with this one.
        save_links(collection_books, collection, 'collection_id', plan['books'])


def _isolate(name):
    """Keep a file name in its own direction inside a Persian line."""
    return f'\u2068{name}\u2069'


def _picture_key(name):
    """Compare a file name with a collection's name, whatever its ending."""
    return loose_key(re.sub(r'\.(jpe?g|png|webp)$', '', str(name or ''), flags=re.IGNORECASE).replace('&', ' and '))


def _picture_keys(name):
    """What a file may be named after: all of its name, or the part after a number such as ``001-``."""
    return [key for key in dict.fromkeys((_picture_key(name), _picture_key(re.sub(r'^\s*\d+[\s._-]+', '', name)))) if key]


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


def _match(files, targets, notes):
    """Return ``{place in targets: (entry, file name)}``.

    ``targets`` holds equally many names of each collection, the surest first.
    """
    matched, levels = {}, []
    for level in range(max(map(len, targets), default=0)):
        places = {}
        for place, names in enumerate(targets):
            places.setdefault(_picture_key(names[level]), []).append(place)
        levels.append(places)
    for entry, path in zip_entries(files):
        found = next((places[key] for key in _picture_keys(path.name) for places in levels if key in places), [])
        if not found:
            notes.append(f'عکس «{_isolate(path.name)}» با نام هیچ مجموعه‌ای یکی نیست.')
        elif len(found) > 1:
            notes.append(f'عکس «{_isolate(path.name)}» به بیش از یک مجموعه می‌خورد. نام فارسی مجموعه را روی آن بگذارید.')
        elif found[0] in matched:
            notes.append(f'عکس «{_isolate(path.name)}» کنار گذاشته شد، چون «{_isolate(matched[found[0]][1])}» هم برای همان مجموعه است.')
        else:
            matched[found[0]] = entry, path.name
    for place, (entry, name) in list(matched.items()):
        try:
            usable = picture_type(files, entry)
        except (BadZipFile, zlib.error, RuntimeError, NotImplementedError, OSError):  # broken or locked with a password
            usable = None
        if not usable:
            notes.append(f'«{_isolate(name)}» عکس JPG، PNG یا WebP با حجم حداکثر ۱۵ مگابایت نیست.')
            del matched[place]
    return matched


def _attach(files, pictures, notes):
    """Give each ``(collection id, cover it has now, entry, name)`` its picture. Each is saved on its own."""
    bucket, saved = current_app.config['MINIO_BOOK_COVER_BUCKET'], 0
    for place, (key, cover, entry, name) in enumerate(pictures):
        try:
            stored = store_picture(files, entry, bucket)
        except StorageFailure:
            notes.append(f'فضای ذخیره‌سازی جواب نداد و {fa_digits(len(pictures) - place)} عکس ذخیره نشد. همین zip را در بخش ۳ دوباره بفرستید.')
            break
        except (BadZipFile, zlib.error, RuntimeError, NotImplementedError, OSError):
            notes.append(f'عکس «{_isolate(name)}» خراب است و خوانده نشد.')
            continue
        with transaction():
            # Only if nobody chose another cover in the meantime.
            saved += Collections.query.filter_by(id=key, cover_image=cover).update(
                {'cover_image': stored}, synchronize_session=False,
            )
    return saved


def run(stream, save, archive=None):
    """Check the file and, when ``save`` is true and it is clean, make the collections."""
    errors, notes = [], []
    with _open_zip(archive, errors) as files:
        plans = _check(stream, errors)
        matched = {}
        if files is not None and not errors:
            targets = [(plan.get('picture'), plan['name'], plan['original_name']) for plan in plans]
            matched = _match(files, targets, notes)
        report = {
            'errors': errors, 'notes': notes, 'saved': False, 'pictures': len(matched), 'with_zip': files is not None,
            'collections': [{
                'name': plan['name'], 'books': len(plan['books']), 'drafts': sum(book.is_draft for book in plan['books']),
                'picture': place in matched,
            } for place, plan in enumerate(plans)] if not errors else [],
        }
        if save and not errors:
            with transaction() as session, session.no_autoflush:
                _store(session, plans)
            report['saved'] = True
            pictures = [(plans[place]['collection'].id, '', entry, name) for place, (entry, name) in sorted(matched.items())]
            report['pictures'] = _attach(files, pictures, notes) if pictures else 0
    return report


def attach(archive, save, replace=False):
    """Give collections of the site the pictures named after them."""
    errors, notes = [], []
    report = {'errors': errors, 'notes': notes, 'saved': False, 'names': [], 'without': [], 'had': 0, 'pictures': 0}
    with _open_zip(archive, errors) as files:
        if files is None:
            return report
        rows = Collections.active().with_entities(
            Collections.id, Collections.name, Collections.original_name, Collections.slug, Collections.cover_image,
        ).order_by(Collections.id).all()
        matched = _match(files, [(row.name, row.original_name, row.slug) for row in rows], notes)
        report['without'] = [
            (row.name, row.original_name) for place, row in enumerate(rows) if not row.cover_image and place not in matched
        ]
        pictures = []
        for place, (entry, name) in sorted(matched.items()):
            row = rows[place]
            if row.cover_image and not replace:
                report['had'] += 1
            else:
                pictures.append((row.id, row.cover_image, entry, name))
                report['names'].append(row.name)
        report['pictures'] = len(pictures)
        if save:
            report['pictures'] = _attach(files, pictures, notes)
            report['saved'] = True
    return report
