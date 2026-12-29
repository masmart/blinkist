from datetime import datetime
from io import BytesIO

from openpyxl import load_workbook

from config import db
from models.Book import Ideas
from conftest import make_book


def test_catalog_export_includes_drafts_empty_books_and_ordered_blinks(app, admin):
    with app.app_context():
        book = make_book('first', ideas=0, title='کتاب اول')
        book.original_title = '=English title'
        db.session.add_all([
            Ideas(book_id=book.id, order=2, title='بلینک دوم', text='متن'),
            Ideas(book_id=book.id, order=0, title='=Introduction', text='متن'),
            Ideas(book_id=book.id, order=1, title='حذف‌شده', text='متن', deleted_at=datetime.utcnow()),
        ])
        db.session.commit()
        make_book('draft', ideas=0, title='پیش‌نویس', is_draft=True)
        make_book('deleted', ideas=1, deleted_at=datetime.utcnow())

    response = admin.get('/admin/import/export')
    assert response.status_code == 200
    assert response.mimetype == 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    assert 'attachment' in response.headers['Content-Disposition']
    assert 'ketabch-books-and-blinks.xlsx' in response.headers['Content-Disposition']
    assert response.headers['Cache-Control'] == 'no-store'
    workbook = load_workbook(BytesIO(response.data))
    sheet = workbook.active
    assert list(sheet.values) == [
        ('اسم کتاب', 'اسم انگلیسی کتاب', 'اسم بلینک'),
        ('کتاب اول', '=English title', '=Introduction'),
        ('کتاب اول', '=English title', 'بلینک دوم'),
        ('پیش‌نویس', 'draft', None),
    ]
    assert sheet['B2'].data_type == sheet['C2'].data_type == 's'
    assert sheet.sheet_view.rightToLeft
    assert sheet.freeze_panes == 'A2'
    assert sheet.auto_filter.ref == 'A1:C4'
    assert '/admin/import/export' in admin.get('/admin/import').text


def test_catalog_export_empty_database(admin):
    response = admin.get('/admin/import/export')
    assert response.status_code == 200
    sheet = load_workbook(BytesIO(response.data)).active
    assert list(sheet.values) == [('اسم کتاب', 'اسم انگلیسی کتاب', 'اسم بلینک')]


def test_catalog_export_requires_admin(client, member):
    assert client.get('/admin/import/export').status_code == 302
    assert member.get('/admin/import/export').status_code == 403
