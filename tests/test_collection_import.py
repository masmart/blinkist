"""Collections made in bulk from the Excel template."""
from io import BytesIO

from openpyxl import load_workbook
import pytest

from config import db
from models.Collection import Collections, Curators
from tests.conftest import make_book

URL = '/admin/collections/import'
GOOD = ['تمرکز', 'Focus', 'کوتاه', 'شرح', None, 'روان‌شناسی', 'deep-work؛ عادت‌های اتمی']


@pytest.fixture()
def books(app):
    with app.app_context():
        make_book('atomic', title='عادت‌های اتمی')
        make_book('deep-work', title='کار عمیق')
        make_book('odd', title='بخوان؛ بنویس').is_draft = True
        for slug in ('twin-1', 'twin-2'):
            make_book(slug, title='دوقلو')
        db.session.commit()


def send(admin, *rows, action='save'):
    """Fill in the template as it is downloaded."""
    workbook = load_workbook(BytesIO(admin.get(f'{URL}/template').data))
    for row in rows:
        workbook['مجموعه‌ها'].append(row)
    stream = BytesIO()
    workbook.save(stream)
    stream.seek(0)
    return admin.post(URL, data={'file': (stream, 'c.xlsx'), 'action': action})


def test_the_template_is_empty_and_lists_the_books(admin, books):
    workbook = load_workbook(BytesIO(admin.get(f'{URL}/template').data))
    assert workbook.sheetnames[0] == 'مجموعه‌ها' and workbook['مجموعه‌ها'].max_row == 1
    assert ('کار عمیق', 'deep-work', 'deep-work', 'منتشرشده') in list(workbook['فهرست کتاب‌ها'].values)
    assert ('روان‌شناسی',) in list(workbook['فهرست دسته‌بندی‌ها'].values)
    assert send(admin).status_code == 400


def test_rows_become_collections(app, admin, client, books):
    second = ['خواندن', 'Read', 'کوتاه', 'شرح', 'سارا', None, 'بخوان؛ بنویس\nکار عمیق\nکار عمیق']
    assert 'آمادهٔ ساختن' in send(admin, GOOD, second, action='check').text
    with app.app_context():
        assert Collections.query.count() == 0
    page = send(admin, GOOD, second)
    assert page.status_code == 200 and '۲ مجموعه ساخته شد' in page.text and '۱ کتاب پیش‌نویس' in page.text
    with app.app_context():
        first, other = Collections.query.order_by(Collections.id)
        assert [book.slug for book in first.books] == ['deep-work', 'atomic']
        assert first.curators.name == 'ورق' and [item.name for item in first.categories] == ['روان‌شناسی']
        assert [book.slug for book in other.books] == ['odd', 'deep-work'] and other.curators.name == 'سارا'
        slug = first.slug
    assert 'کار عمیق' in client.get(f'/collection/{slug}').text
    assert 'تمرکز' in admin.get('/admin/collections').text
    # The same file again makes nothing twice.
    assert 'از قبل در سایت هست' in send(admin, GOOD).text


def test_a_deleted_name_can_be_used_again(app, admin, books):
    send(admin, GOOD)
    with app.app_context():
        Collections.query.one().soft_delete()
        db.session.commit()
    assert send(admin, GOOD, ['دیگر', *GOOD[1:]]).status_code == 200
    with app.app_context():
        assert {item.slug for item in Collections.query} == {'تمرکز', 'تمرکز-2', 'دیگر'} and Curators.query.count() == 1


@pytest.mark.parametrize('change, message', (
    ({0: None}, 'خالی است: نام'), ({6: 'نیست'}, 'کتاب «نیست» پیدا نشد'), ({6: 'دوقلو'}, 'twin-1، twin-2'), ({6: '؛'}, 'خالی است: کتاب‌ها'),
    ({5: 'نجوم'}, 'دسته‌بندی «نجوم» وجود ندارد'), ({1: 'x' * 256}, 'بیش از ۲۵۵'), ({}, 'در این فایل تکراری'),
))
def test_one_wrong_row_stops_the_file(app, admin, books, change, message):
    page = send(admin, GOOD, [change.get(place, value) for place, value in enumerate(GOOD if not change else ['دیگر', *GOOD[1:]])])
    assert page.status_code == 400 and message in page.text
    with app.app_context():
        assert Collections.query.count() == 0


def test_only_admins_and_only_excel(admin, member):
    assert member.get(URL).status_code == member.get(f'{URL}/template').status_code == 403
    assert 'xlsx' in admin.post(URL, data={'file': (BytesIO(b'x'), 'a.csv')}).text
    assert admin.post(URL, data={'file': (BytesIO(b'x'), 'a.xlsx')}).status_code == 400
