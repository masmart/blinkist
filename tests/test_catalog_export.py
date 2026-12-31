from datetime import datetime
from io import BytesIO

from zipfile import ZipFile

from openpyxl import load_workbook

from config import db
from models.Book import Books, Ideas
from models.Category import Categories
from conftest import make_book

HEADER = (
    'عنوان', 'عنوان اصلی', 'دسته‌بندی‌های دیگر (اختیاری)', 'زیرنویس', 'نویسنده', 'توضیحات', 'بهترین جملهٔ کتاب',
    'مناسب چه کسی است؟ (۱)', 'مناسب چه کسی است؟ (۲)', 'مناسب چه کسی است؟ (۳)', 'عنوان ایده‌های کتاب', 'متن ایده کتاب',
)


def exported(admin):
    """The Excel files inside the zip, in order."""
    with ZipFile(BytesIO(admin.get('/admin/import/export').data)) as archive:
        assert archive.namelist() == [f'varaq-books-{number:03}.xlsx' for number in range(1, len(archive.namelist()) + 1)]
        return [archive.read(name) for name in archive.namelist()]


def test_export_has_a_row_for_every_idea(app, admin):
    with app.app_context():
        book = make_book('first', ideas=0, title='کتاب اول', who_should_read_1='یک', who_should_read_3='سه')
        book.original_title = '=English title'
        book.description = '<p>بند یک &amp; دو</p><p>بند سوم</p><ul><li>الف</li><li>ب</li></ul>'
        book.best_quote = '=جمله'
        db.session.flush()
        for name in ('پول', 'علم'):
            book.categories.append(Categories(name=name, original_name=name, slug=name, description='-'))
            db.session.flush()
        db.session.add_all([
            Ideas(book_id=book.id, order=1, title='ایدهٔ یک', text='<p>متن\x07 یک</p>'),
            Ideas(book_id=book.id, order=0, title='=پیش‌گفتار', text='<p>' + 'آ' * 40_000 + '</p>'),
            Ideas(book_id=book.id, order=2, title='حذف‌شده', text='متن', deleted_at=datetime.utcnow()),
        ])
        db.session.commit()
        make_book('draft', ideas=0, title='پیش‌نویس', is_draft=True)
        make_book('deleted', ideas=1, deleted_at=datetime.utcnow())

    response = admin.get('/admin/import/export')
    assert response.mimetype == 'application/zip'
    assert 'varaq-books-and-ideas.zip' in response.headers['Content-Disposition']
    assert response.headers['Cache-Control'] == 'no-store'
    file, = exported(admin)
    workbook = load_workbook(BytesIO(file))
    assert len(workbook.worksheets) == 1
    sheet = workbook.active
    header, long, rest, one, draft = sheet.values
    assert header == HEADER
    own = (
        'کتاب اول', '=English title', 'پول، علم', 'کوتاه', 'نویسنده', 'بند یک & دو\n\nبند سوم\n\n- الف\n- ب', '=جمله',
        'یک', None, 'سه',
    )
    assert long[:10] == rest[:10] == one[:10] == own
    assert long[10] == rest[10] == '=پیش‌گفتار' and long[11] + rest[11] == 'آ' * 40_000
    assert one[10:] == ('ایدهٔ یک', 'متن یک')
    assert draft[0] == 'پیش‌نویس' and draft[10:] == (None, None)
    assert sheet['B2'].data_type == sheet['K2'].data_type == 's'
    assert sheet.sheet_view.rightToLeft and sheet.freeze_panes == 'A2' and sheet.auto_filter.ref == 'A1:L5'


def test_the_page_offers_this_export_alone(admin):
    page = admin.get('/admin/import').text
    assert 'عملیات گروهی' in page and page.count('/admin/import/export') == 1
    assert 'خروجی تمام کتاب‌ها و بلینک‌ها' not in page


def test_export_of_an_empty_database(admin):
    file, = exported(admin)
    assert list(load_workbook(BytesIO(file)).active.values) == [HEADER]


def test_every_hundred_books_get_a_file(app, admin):
    with app.app_context():
        for number in range(201):
            make_book(f'book-{number}', ideas=2 if number % 100 == 0 else 0)
        Books.query.filter_by(slug='book-3').one().deleted_at = datetime.utcnow()
        db.session.commit()
    files = [[row[1] for row in list(load_workbook(BytesIO(file)).active.values)[1:]] for file in exported(admin)]
    assert [len(set(names)) for names in files] == [100, 100]
    assert [name for names in files for name in dict.fromkeys(names)] == [f'book-{n}' for n in range(201) if n != 3]
    assert files[0][:3] == ['book-0', 'book-0', 'book-1']


def test_export_requires_admin(client, member):
    assert client.get('/admin/import/export').status_code == 302
    assert member.get('/admin/import/export').status_code == 403
