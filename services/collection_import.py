"""Make many collections at once from an Excel file.

Each row is one new collection. Books are named by their address, their
original title or their title on the site. The whole file is checked first;
one wrong row means that nothing is saved.
"""
from io import BytesIO
import re

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from models.Book import Books
from models.Category import Categories
from models.Collection import Collections, Curators, collection_books
from services.importer import open_workbook, sheet_rows
from services.links import save_links
from services.text import fa_digits, loose_key, unique_slug
from services.unit_of_work import transaction

SHEET = 'مجموعه‌ها'
COLUMNS = {
    'نام': 'name', 'نام انگلیسی': 'original_name', 'زیرنویس': 'tagline', 'توضیحات': 'description',
    'گردآورنده': 'curator', 'دسته‌بندی‌ها': 'categories', 'کتاب‌ها': 'books',
}
WIDTHS = (32, 32, 44, 70, 20, 32, 70)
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
    'کاور را بعد از ساخت، از صفحهٔ هر مجموعه بگذارید.',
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
        # Stores the row too, so the next address is compared with this one.
        save_links(collection_books, collection, 'collection_id', plan['books'])


def run(stream, save):
    """Check the file and, when ``save`` is true and it is clean, make the collections."""
    errors = []
    plans = _check(stream, errors)
    report = {
        'errors': errors, 'saved': False,
        'collections': [{
            'name': plan['name'], 'books': len(plan['books']), 'drafts': sum(book.is_draft for book in plan['books']),
        } for plan in plans] if not errors else [],
    }
    if save and not errors:
        with transaction() as session, session.no_autoflush:
            _store(session, plans)
        report['saved'] = True
    return report
