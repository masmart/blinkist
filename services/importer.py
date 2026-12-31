"""Bring books and their key ideas in from an Excel file.

The file has a sheet of books and a sheet of ideas. A row with a known slug
updates that book, and an empty cell leaves the stored value alone. The whole
file is checked first; one wrong row means that nothing is saved.
"""
from datetime import datetime
from html import unescape
from io import BytesIO
import re
from zipfile import BadZipFile, ZipFile

from markupsafe import escape
from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy.orm import selectinload

from models.Author import Authors
from models.Book import Books, Ideas, book_authors, book_categories
from models.Category import Categories
from services.books import book_service
from services.links import save_links
from services.text import fa_digits, loose_key, slugify
from services.unit_of_work import transaction

# Filled rows in one sheet. This many are stored well within the server's time and memory.
MAX_ROWS = 50_000
MAX_ERRORS = 50
# Excel keeps no more characters than this in one cell.
CELL_LIMIT = 32_767

BOOK_SHEET, IDEA_SHEET = 'کتاب‌ها', 'ایده‌ها'
BOOK_COLUMNS = {
    'نشانی': 'slug', 'عنوان': 'title', 'عنوان اصلی': 'original_title', 'نویسنده': 'author',
    'دسته‌بندی': 'category', 'زیرنویس': 'tagline', 'توضیحات': 'description', 'زمان مطالعه': 'read_time',
    'بهترین جمله': 'best_quote', 'لینک خرید': 'purchase_url',
    'نشانی کاور': 'cover_image',
}
IDEA_COLUMNS = {
    'نشانی کتاب': 'slug', 'شماره': 'order', 'عنوان ایده': 'title', 'متن': 'text', 'متن نمونه': 'sample_text',
}
SHORT = ('title', 'original_title', 'tagline', 'best_quote', 'purchase_url', 'author')
REQUIRED = {
    'title': 'عنوان', 'original_title': 'عنوان اصلی', 'author': 'نویسنده', 'category': 'دسته‌بندی',
    'tagline': 'زیرنویس', 'description': 'توضیحات', 'read_time': 'زمان مطالعه',
}
GUIDE = (
    'هر کتاب یک ردیف در برگهٔ «کتاب‌ها» و هر ایده یک ردیف در برگهٔ «ایده‌ها» است.',
    '«نشانی» کتاب را از ایده‌ها به کتاب وصل می‌کند. فقط حرف، عدد و خط تیره.',
    'اگر نشانی از قبل در سایت باشد، همان کتاب به‌روز می‌شود. خانهٔ خالی چیزی را عوض نمی‌کند.',
    'برای کتاب تازه، همهٔ ستون‌ها جز «بهترین جمله»، «لینک خرید» و «نشانی کاور» لازم است.',
    'شمارهٔ ۰ پیش‌گفتار است و ایده‌ها از ۱ شروع می‌شوند.',
    'در متن، یک خط خالی پاراگراف تازه می‌سازد و خطی که با - شروع شود یک مورد فهرست است.',
    'دسته‌بندی باید از قبل ساخته شده باشد. نویسنده اگر نباشد ساخته می‌شود.',
    '«نشانی کاور» نشانی خود عکس است (مثلاً آخرش jpg.)، نه صفحه‌ای که عکس در آن است.',
    'صوت را بعد از ورود، از صفحهٔ هر کتاب اضافه کنید.',
)


def to_html(text):
    """Turn plain text from a cell into safe paragraphs and lists."""
    parts = []
    for block in re.split(r'\n\s*\n', str(text).replace('\r\n', '\n').strip()):
        paragraph, items = [], []

        def close():
            if paragraph:
                parts.append('<p>' + '<br>'.join(paragraph) + '</p>')
            if items:
                parts.append('<ul>' + ''.join(f'<li>{item}</li>' for item in items) + '</ul>')
            paragraph.clear()
            items.clear()

        for line in filter(None, (line.strip() for line in block.split('\n'))):
            bullet = re.match(r'[-•*]\s+(.*)', line)
            if (bullet and paragraph) or (not bullet and items):
                close()
            (items if bullet else paragraph).append(str(escape(bullet.group(1) if bullet else line)))
        close()
    return ''.join(parts)


def _number(value):
    """Read a whole number from a cell, in Latin or Persian digits."""
    if isinstance(value, bool):
        return None
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    try:
        return int(str(value).strip())
    except ValueError:
        return None


def sheet_rows(workbook, name, columns, errors):
    """Yield ``(row number, {field: value})`` without empty cells."""
    if name not in workbook.sheetnames:
        return
    rows = workbook[name].iter_rows(values_only=True)
    header = [loose_key(cell) for cell in next(rows, ())]
    if loose_key(next(iter(columns))) not in header:
        errors.append(f'برگهٔ «{name}»: ستون «{next(iter(columns))}» پیدا نشد. از فایل قالب استفاده کنید.')
        return
    known = {loose_key(title): field for title, field in columns.items()}
    fields = [known.get(title) for title in header]
    filled = 0
    for number, cells in enumerate(rows, start=2):
        values = {
            field: cell.strip() if isinstance(cell, str) else cell
            for field, cell in zip(fields, cells) if field and cell is not None and str(cell).strip()
        }
        # Excel often keeps thousands of empty rows below the last one.
        if not values:
            continue
        filled += 1
        if filled > MAX_ROWS:
            errors.append(f'برگهٔ «{name}» بیش از {fa_digits(MAX_ROWS)} ردیف پر دارد. فایل را چند بخش کنید.')
            return
        yield number, values


def _slug(value, known):
    """The address as it is stored: older books have marks that a new one may not."""
    value = str(value or '').strip()
    return value if value in known else slugify(value)


def open_workbook(stream, errors):
    try:
        return load_workbook(stream, read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException, KeyError, ValueError, OSError):
        errors.append('این فایل باز نشد. باید یک فایل اکسل با پسوند xlsx باشد.')


def _read(stream):
    errors = []
    workbook = open_workbook(stream, errors)
    if workbook is None:
        return [], [], errors
    books = list(sheet_rows(workbook, BOOK_SHEET, BOOK_COLUMNS, errors))
    ideas = list(sheet_rows(workbook, IDEA_SHEET, IDEA_COLUMNS, errors))
    if not books and not ideas and not errors:
        errors.append('هیچ ردیفی پیدا نشد. از فایل قالب استفاده کنید.')
    return books, ideas, errors


def run(stream, save, as_drafts=False):
    """Check the file and, when ``save`` is true and it is clean, store it.

    With ``as_drafts`` the new books stay hidden until an admin publishes them.
    """
    book_rows, idea_rows, errors = _read(stream)
    known = {book.slug: book for book in Books.query.all()}
    categories = {category.name: category for category in Categories.active()}
    report = {'new_books': 0, 'updated_books': 0, 'ideas': 0, 'saved': False, 'errors': errors}
    seen = set()

    for number, row in book_rows:
        where = f'«{BOOK_SHEET}» ردیف {number}: '
        slug = _slug(row.get('slug'), known)
        row['slug'] = slug
        if not slug:
            errors.append(where + 'نشانی خالی یا نامعتبر است.')
            continue
        if slug in seen:
            errors.append(where + f'نشانی «{slug}» تکراری است.')
        seen.add(slug)
        book = known.get(slug)
        if book is not None and book.deleted_at is not None:
            errors.append(where + f'کتاب «{slug}» قبلاً حذف شده است. نشانی دیگری بگذارید.')
        if book is None:
            missing = [label for field, label in REQUIRED.items() if field not in row]
            if missing:
                errors.append(where + 'برای کتاب تازه لازم است: ' + '، '.join(missing))
        for field in SHORT:
            if field in row:
                row[field] = str(row[field])
                if len(row[field]) > 255:
                    errors.append(where + f'«{field}» بیش از ۲۵۵ نویسه است.')
        if len(slug) > 255:
            errors.append(where + 'نشانی بیش از ۲۵۵ نویسه است.')
        if 'read_time' in row:
            row['read_time'] = _number(row['read_time'])
            if row['read_time'] is None or not 0 < row['read_time'] < 10000:
                errors.append(where + 'زمان مطالعه باید عددی بزرگ‌تر از صفر باشد.')
        if 'category' in row and str(row['category']) not in categories:
            errors.append(where + f'دسته‌بندی «{row["category"]}» وجود ندارد.')
        if 'purchase_url' in row and not row['purchase_url'].startswith(('http://', 'https://')):
            errors.append(where + 'لینک خرید باید با http یا https شروع شود.')
        if 'cover_image' in row:
            row['cover_image'] = str(row['cover_image'])
            if not re.match(r'https?://[^\s/]+/\S+$', row['cover_image']) or len(row['cover_image']) > 2000:
                errors.append(where + 'نشانی کاور باید نشانی کامل یک عکس باشد و با http یا https شروع شود.')
        report['updated_books' if book else 'new_books'] += 1

    taken = {(idea.book_id, idea.order) for idea in Ideas.active()}
    places = set()
    for number, row in idea_rows:
        where = f'«{IDEA_SHEET}» ردیف {number}: '
        slug = row['slug'] = _slug(row.get('slug'), known)
        row['order'] = order = _number(row.get('order'))
        book = known.get(slug)
        if slug not in seen and (book is None or book.deleted_at is not None):
            errors.append(where + f'کتابی با نشانی «{slug}» پیدا نشد.')
        if order is None or not 0 <= order < 1000:
            errors.append(where + 'شماره باید عدد صفر یا بزرگ‌تر باشد.')
        elif (slug, order) in places:
            errors.append(where + f'شمارهٔ {order} برای «{slug}» تکراری است.')
        places.add((slug, order))
        if 'title' in row and len(str(row['title'])) > 255:
            errors.append(where + 'عنوان بیش از ۲۵۵ نویسه است.')
        if (book is None or (book.id, order) not in taken) and not ('title' in row and 'text' in row):
            errors.append(where + 'برای ایدهٔ تازه، عنوان و متن لازم است.')
        report['ideas'] += 1

    if errors or not save:
        return report
    with transaction() as session, session.no_autoflush:
        _store(session, book_rows, idea_rows, known, categories, as_drafts)
    report['saved'] = True
    return report


def _store(session, book_rows, idea_rows, known, categories, as_drafts):
    authors = {}
    for author in Authors.active().order_by(Authors.id.desc()):
        authors[author.name] = author
    touched = set()
    for _, row in book_rows:
        book = known.get(row['slug'])
        if book is None:
            book = known[row['slug']] = Books(
                slug=row['slug'], type='book', ideas=0, has_audio=False, published_at=datetime.utcnow(),
                is_draft=as_drafts,
            )
        for field in ('title', 'original_title', 'tagline', 'read_time', 'best_quote', 'purchase_url', 'cover_image'):
            if field in row:
                setattr(book, field, row[field])
        if 'tagline' in row:
            book.tagline_html = row['tagline']
        if 'description' in row:
            book.description = to_html(row['description'])
        session.add(book)
        if 'author' in row:
            name = row['author']
            if name not in authors:
                authors[name] = Authors(name=name, original_name=name, bio='')
                session.add(authors[name])
            save_links(book_authors, book, 'book_id', [authors[name]])
        if 'category' in row:
            category = categories[str(row['category'])]
            others = [item for item in book.categories[1:] if item is not category]
            save_links(book_categories, book, 'book_id', [category] + others)
        touched.add(book.slug)
    session.flush()
    ideas = {(idea.book_id, idea.order): idea for idea in Ideas.active()}
    batch = []
    for place, (_, row) in enumerate(idea_rows, start=1):
        book = known[row['slug']]
        idea = ideas.pop((book.id, row['order']), None) or Ideas(book_id=book.id, order=row['order'])
        if 'title' in row:
            idea.title = str(row['title'])
        for field in ('text', 'sample_text'):
            if field in row:
                setattr(idea, field, to_html(row[field]))
        session.add(idea)
        touched.add(book.slug)
        row.clear()
        batch.append(idea)
        if place % 1000 == 0:
            _let_go(session, batch)
    session.flush()
    for slug in touched:
        book_service.sync_counts(known[slug])


def _let_go(session, ideas):
    """Send finished ideas to the database and free the memory their text takes."""
    session.flush()
    for idea in ideas:
        session.expunge(idea)
    ideas.clear()


def template(books=(), ideas=True):
    """Build the Excel template, listing ``books`` to complete."""
    workbook = Workbook()
    guide = workbook.active
    guide.title = 'راهنما'
    for line in GUIDE:
        guide.append([line])
    guide.column_dimensions['A'].width = 110
    for name, columns in ((BOOK_SHEET, BOOK_COLUMNS), (IDEA_SHEET, IDEA_COLUMNS)):
        sheet = workbook.create_sheet(name)
        sheet.append(list(columns))
        sheet.freeze_panes = 'A2'
        for cell in sheet[1]:
            cell.font = Font(bold=True)
            sheet.column_dimensions[cell.column_letter].width = 26
    for book in books:
        workbook[BOOK_SHEET].append([book.slug, book.title, book.original_title])
        if ideas:
            workbook[IDEA_SHEET].append([book.slug, 0])
    for sheet in workbook:
        sheet.sheet_view.rightToLeft = True
        # A title that begins with "=" must stay text, not become a formula.
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                if cell.data_type == 'f':
                    cell.data_type = 's'
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


def to_plain(html):
    """Turn stored paragraphs and lists back into text that a cell can show."""
    text = re.sub(r'\s+', ' ', str(html or ''))
    text = re.sub(r'<li\b[^>]*>', '\n- ', text)
    text = re.sub(r'<br\b[^>]*>|</?(?:ul|ol)\b[^>]*>', '\n', text)
    text = re.sub(r'</?(?:p|div|h[1-6]|blockquote)\b[^>]*>', '\n\n', text)
    text = unescape(re.sub(r'<[^>]+>', '', text))
    text = '\n'.join(line.strip() for line in text.split('\n'))
    return re.sub(r'\n{3,}', '\n\n', text).strip()


EXPORT_COLUMNS = (
    ('عنوان', 36), ('عنوان اصلی', 40), ('دسته‌بندی‌های دیگر (اختیاری)', 32), ('زیرنویس', 44), ('نویسنده', 26),
    ('توضیحات', 80), ('بهترین جملهٔ کتاب', 50), ('مناسب چه کسی است؟ (۱)', 40), ('مناسب چه کسی است؟ (۲)', 40),
    ('مناسب چه کسی است؟ (۳)', 40), ('عنوان ایده‌های کتاب', 50), ('متن ایده کتاب', 120),
)


EXPORT_BOOKS = 100  # in one Excel file


def export_details():
    """Zip up every kept book, including drafts, with 100 books in each Excel file."""
    keys = [key for key, in Books.kept().with_entities(Books.id).order_by(Books.id)]
    output = BytesIO()
    # An Excel file is compressed already.
    with ZipFile(output, 'w') as archive:
        # With no books at all there is still one file, with the headings.
        for number, start in enumerate(range(0, len(keys) or 1, EXPORT_BOOKS), start=1):
            archive.writestr(f'varaq-books-{number:03}.xlsx', _export_file(keys[start:start + EXPORT_BOOKS]))
    output.seek(0)
    return output


def _export_file(keys):
    """Build one Excel file of the books with these ids, with one row for each idea.

    The book's own columns are the same in all its rows, so sorting and
    filtering keep working. A book without ideas has one row.
    """
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet(BOOK_SHEET)
    sheet.sheet_view.rightToLeft = True
    sheet.freeze_panes = 'A2'
    for number, (_, width) in enumerate(EXPORT_COLUMNS, start=1):
        sheet.column_dimensions[get_column_letter(number)].width = width
    plain, bold = Font(), Font(bold=True)
    alignment = Alignment(vertical='top', wrap_text=True)
    count = 0

    def append(values, font=plain):
        nonlocal count
        cells = []
        for value in values:
            cell = WriteOnlyCell(sheet, value=ILLEGAL_CHARACTERS_RE.sub('', value or '')[:CELL_LIMIT])
            # Everything is text, even when it begins with "=".
            cell.data_type = 's'
            cell.font = font
            cell.alignment = alignment
            cells.append(cell)
        sheet.append(cells)
        count += 1

    append([title for title, _ in EXPORT_COLUMNS], bold)
    books = {book.id: (
        book.title, book.original_title, '، '.join(category.name for category in book.categories[1:]), book.tagline,
        book.author_name, to_plain(book.description), book.best_quote,
        book.who_should_read_1, book.who_should_read_2, book.who_should_read_3,
    ) for book in Books.query.filter(Books.id.in_(keys)).options(selectinload(Books.categories), selectinload(Books.authors))}
    rows = Books.query.with_entities(Books.id, Ideas.title, Ideas.text).outerjoin(
        Ideas, (Ideas.book_id == Books.id) & Ideas.deleted_at.is_(None),
    ).filter(Books.id.in_(keys)).order_by(Books.id, Ideas.order, Ideas.id)
    for book_id, title, text in rows:
        text = to_plain(text)
        # Text too long for one cell goes on in the next row.
        for start in range(0, len(text) or 1, CELL_LIMIT):
            append(books[book_id] + (title, text[start:start + CELL_LIMIT]))
    sheet.auto_filter.ref = f'A1:{get_column_letter(len(EXPORT_COLUMNS))}{count}'
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()
