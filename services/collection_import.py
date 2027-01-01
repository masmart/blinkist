"""Make many collections at once from an Excel file.

Each row is one new collection. Books are named by their address, their
original title or their title on the site. The whole file is checked first;
one wrong row means that nothing is saved.

The covers come in a zip beside it, or later on their own. A picture belongs
to the collection it is named after; one that fits none is only reported.
"""
import re

from models.Category import Categories
from models.Collection import Collections, Curators, collection_books
from services import bulk
from services.importer import open_workbook, sheet_rows
from services.links import save_links
from services.text import fa_digits, loose_key, unique_slug
from services.unit_of_work import transaction

WORDS = {
    'one': 'مجموعه', 'many': 'مجموعه‌ها', 'any': 'مجموعه‌ای', 'its': 'مجموعه‌اش', 'title': 'نام فارسی مجموعه',
    'new': 'یک مجموعهٔ تازه', 'other': 'مجموعهٔ دیگر', 'present': 'مجموعه‌های موجود', 'site': 'مجموعهٔ سایت', 'whose': 'مجموعه‌هایی',
    'same': 'مجموعه‌ای که نامش', 'lists': 'فهرست کتاب‌ها و دسته‌بندی‌های سایت', 'naming': 'نام یا نام انگلیسی مجموعه‌اش',
    'shown': 'با «ساختن»، مجموعه‌ها همان لحظه در سایت دیده می‌شوند.',
}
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
    return bulk.write_workbook(
        (SHEET, [list(COLUMNS)], WIDTHS), bulk.guide(GUIDE), bulk.book_list(),
        ('فهرست دسته‌بندی‌ها', [['نام']] + [[item.name] for item in Categories.active().order_by(Categories.name)], (40,)),
    )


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
    categories = {loose_key(item.name): item for item in Categories.active()}
    taken = {loose_key(item.name) for item in Collections.active()}
    seen, plans = set(), []
    for number, row in rows:
        row = {field: str(value) for field, value in row.items()}

        def wrong(text):
            errors.append(f'ردیف {fa_digits(number)}: {text}')

        if loose_key(row.get('name')) in taken:
            plans.append({**row, 'present': True})
            continue
        missing = [LABELS[field] for field in REQUIRED if field not in row]
        if missing:
            wrong('خالی است: ' + '، '.join(missing))
        for field in SHORT:
            if len(row.get(field, '')) > 255:
                wrong(f'«{LABELS[field]}» بیش از ۲۵۵ نویسه است.')
        if 'name' in row:
            key = loose_key(row['name'])
            if key in seen:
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


def store(session, plans):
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
        plan['row'] = collection
        # Stores the row too, so the next address is compared with this one.
        save_links(collection_books, collection, 'collection_id', plan['books'])


def names(plan):
    """What the picture of a row may be named after, the surest first."""
    return plan.get('picture'), plan['name'], plan.get('original_name')


def note(plan):
    drafts = sum(book.is_draft for book in plan['books'])
    return f"{fa_digits(len(plan['books']))} کتاب" + (
        f' ({fa_digits(drafts)} کتاب پیش‌نویس است و تا انتشار دیده نمی‌شود)' if drafts else '')


def present():
    """Each collection of the site as ``(id, name, second name, cover, names of its picture)``."""
    return [
        (row.id, row.name, row.original_name, row.cover_image, (row.name, row.original_name, row.slug))
        for row in Collections.active().order_by(Collections.id)
    ]


def save_picture(key, cover, stored):
    # Only if nobody chose another cover in the meantime.
    return Collections.query.filter_by(id=key, cover_image=cover).update({'cover_image': stored}, synchronize_session=False)
