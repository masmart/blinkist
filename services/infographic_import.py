"""Make many infographics at once from an Excel file; see ``services.bulk``.

Each row is one new infographic. One that has no picture yet waits as a draft
and goes on the site by itself when its picture arrives.
"""
from models.Extras import Infographics
from services import bulk
from services.importer import open_workbook, sheet_rows
from services.text import fa_digits, loose_key

WORDS = {
    'one': 'اینفوگرافیک', 'many': 'اینفوگرافیک‌ها', 'any': 'اینفوگرافیکی', 'its': 'اینفوگرافیکش', 'title': 'عنوان اینفوگرافیک',
    'new': 'یک اینفوگرافیک تازه', 'other': 'اینفوگرافیک دیگر', 'present': 'اینفوگرافیک‌های موجود', 'site': 'اینفوگرافیک سایت',
    'whose': 'اینفوگرافیک‌هایی', 'same': 'اینفوگرافیکی که عنوانش', 'lists': 'فهرست کتاب‌های سایت',
    'naming': 'عنوان اینفوگرافیک یا نام انگلیسی کتابش',
    'shown': 'با «ساختن»، اینفوگرافیک‌هایی که عکس دارند همان لحظه در سایت دیده می‌شوند. بقیه پیش‌نویس می‌مانند و با رسیدن عکسشان منتشر می‌شوند.',
}
SHEET = 'اینفوگرافیک‌ها'
COLUMNS = {'عنوان': 'name', 'توضیح': 'description', 'کتاب': 'book', 'نام عکس': 'picture'}
WIDTHS = (44, 70, 50, 32)
GUIDE = (
    'برگهٔ «اینفوگرافیک‌ها» را پر کنید. هر ردیف یک اینفوگرافیک تازه است.',
    'فقط عنوان لازم است. توضیح، کتاب و نام عکس اختیاری‌اند.',
    'کتاب مربوط را با عنوان، عنوان اصلی یا نشانی‌اش بنویسید. همه را می‌توانید از برگهٔ «فهرست کتاب‌ها» کپی کنید.',
    'اگر چند کتاب یک عنوان دارند، نشانی کتاب را بنویسید.',
    'عکس‌ها را در یک فایل zip کنار همین فایل بفرستید. اسم هر عکس عنوان اینفوگرافیک یا نام انگلیسی کتابش باشد، مثل Focus.jpg یا 001-focus.jpg.',
    'اگر اسم عکس‌ها چیز دیگری است، مثلاً 1.jpg، آن را در ستون «نام عکس» بنویسید.',
    'اینفوگرافیک بدون عکس پیش‌نویس می‌ماند و وقتی عکسش را بفرستید منتشر می‌شود.',
)


def template():
    """An empty sheet to fill in, and the list of books it may name."""
    return bulk.write_workbook((SHEET, [list(COLUMNS)], WIDTHS), bulk.guide(GUIDE), bulk.book_list())


def check(stream, errors):
    workbook = open_workbook(stream, errors)
    if workbook is None:
        return []
    name = SHEET if SHEET in workbook.sheetnames else workbook.sheetnames[0]
    rows = list(sheet_rows(workbook, name, COLUMNS, errors))
    if not rows and not errors:
        errors.append('هیچ ردیفی پر نشده است.')
    if errors:
        return []
    shelf = bulk.Shelf()
    taken = {loose_key(title) for title, in Infographics.kept().with_entities(Infographics.title)}
    seen, plans = set(), []
    for number, row in rows:
        row = {field: str(value) for field, value in row.items()}

        def wrong(text):
            errors.append(f'ردیف {fa_digits(number)}: {text}')

        if loose_key(row.get('name')) in taken:
            found = shelf.find(row['book']) if 'book' in row else []
            plans.append({**row, 'book': found[0] if len(found) == 1 else None, 'present': True})
            continue
        if 'name' not in row:
            wrong('خالی است: عنوان')
        else:
            if len(row['name']) > 255:
                wrong('«عنوان» بیش از ۲۵۵ نویسه است.')
            key = loose_key(row['name'])
            if key in seen:
                wrong(f'اینفوگرافیک «{row["name"]}» در این فایل تکراری است.')
            seen.add(key)
        found = shelf.find(row['book']) if 'book' in row else [None]
        if not found:
            wrong(f'کتاب «{row["book"]}» پیدا نشد.')
        elif len(found) > 1:
            wrong(f'چند کتاب با نام «{row["book"]}» هست. نشانی یکی را بنویسید: ' + '، '.join(book.slug for book in found))
        plans.append({**row, 'book': found[0] if found else None})
    return plans


def store(session, plans):
    for plan in plans:
        plan['row'] = Infographics(
            title=plan['name'], description=plan.get('description', ''), image='', is_draft=True,
            book_id=plan['book'].id if plan['book'] else None,
        )
        session.add(plan['row'])
    session.flush()


def _book_names(book):
    if book is None:
        return None, None, None, None
    # A picture is seldom named after the subtitle too.
    return book.original_title, (book.original_title or '').split(':')[0], book.title, book.slug


def names(plan):
    """What the picture of a row may be named after, the surest first."""
    return plan.get('picture'), plan['name'], *_book_names(plan['book'])


def note(plan):
    return plan['book'].title if plan['book'] else 'بدون کتاب'


def present():
    """Each infographic as ``(id, title, its book, picture, names of its picture)``, drafts too."""
    return [
        (row.id, row.title, row.book.original_title if row.book else '', row.image, (row.title, *_book_names(row.book)))
        for row in Infographics.kept().order_by(Infographics.id)
    ]


def save_picture(key, image, stored):
    values = {'image': stored}
    if not image:
        values['is_draft'] = False  # It was waiting only for this.
    # Only if nobody chose another picture in the meantime.
    return Infographics.query.filter_by(id=key, image=image).update(values, synchronize_session=False)
