"""Collections made in bulk from the Excel template."""
from io import BytesIO
from zipfile import ZipFile

from openpyxl import load_workbook
import pytest

from config import db
from models.Collection import Collections, Curators
from services.storage_errors import StorageFailure
from tests.conftest import make_book
from tests.test_images import JPG, PNG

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


def pack(**pictures):
    stream = BytesIO()
    with ZipFile(stream, 'w') as files:
        for name, data in pictures.items():
            files.writestr(name, data)
    stream.seek(0)
    return stream, 'p.zip'


def send(admin, *rows, action='save', **more):
    """Fill in the template as it is downloaded."""
    workbook = load_workbook(BytesIO(admin.get(f'{URL}/template').data))
    for row in rows:
        workbook['مجموعه‌ها'].append(row)
    stream = BytesIO()
    workbook.save(stream)
    stream.seek(0)
    return admin.post(URL, data={'file': (stream, 'c.xlsx'), 'action': action, **more})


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
    page = send(admin, GOOD, ['سوم', *GOOD[1:]])
    assert '۱ ردیف از قبل در سایت هست' in page.text and '۱ مجموعه ساخته شد' in page.text
    with app.app_context():
        assert Collections.query.count() == 3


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


ROWS = GOOD, ['خواب خوب', 'Sleep: a guide', *GOOD[2:]], ['سوم', 'Third', *GOOD[2:], '7.PNG'], ['چهارم', 'Fourth', *GOOD[2:]]


def zipped():
    return pack(**{
        'عکس/تمرکز.jpg': JPG, 'عکس/focus.png': PNG, 'Sleep a guide.jpg': PNG, '7.png': PNG, 'fourth.jpg': b'text', 'extra.jpg': JPG,
        '__MACOSX/._7.png': b'', '.DS_Store': b'',
    })


def test_pictures_find_their_collections(app, admin, storage, books):
    assert '۳ عکس مجموعه‌اش را پیدا کرد' in send(admin, *ROWS, action='check', pictures=zipped()).text
    assert storage.objects == {}
    page = send(admin, *ROWS, pictures=zipped()).text
    assert '۳ عکس به مجموعه‌اش وصل شد' in page and page.count('بدون عکس') == 1
    assert all(name in page for name in ('extra.jpg', 'focus.png', 'fourth.jpg')) and 'DS_Store' not in page and '._7' not in page
    with app.app_context():
        covers = {item.name: item.cover_image for item in Collections.query}
    assert storage.objects == {('cover', covers['تمرکز']): JPG, ('cover', covers['خواب خوب']): PNG, ('cover', covers['سوم']): PNG}
    # The real format counts, not the ending.
    assert covers['خواب خوب'].endswith('.png') and covers['چهارم'] == ''


def test_pictures_for_collections_of_the_site(app, admin, member, storage, books):
    url = f'{URL}/pictures'
    assert member.post(url).status_code == 403
    send(admin, GOOD, ROWS[1], pictures=pack(**{'focus.jpg': JPG}))
    both = {'focus.png': PNG, 'خواب خوب.jpg': JPG}
    assert 'خواب خوب' in admin.post(url, data={'pictures': pack(**both), 'action': 'check'}).text and len(storage.objects) == 1
    page = admin.post(url, data={'pictures': pack(**both), 'action': 'save'}).text
    assert '۱ عکس وصل شد' in page and '۱ مجموعه از قبل عکس داشت' in page
    assert '۲ عکس وصل شد' in admin.post(url, data={'pictures': pack(**both), 'action': 'save', 'replace': 'on'}).text
    with app.app_context():
        assert Collections.query.filter_by(name='تمرکز').one().cover_image.endswith('.png')
    assert admin.post(url, data={'pictures': (BytesIO(b'x'), 'a.zip')}).status_code == 400
    assert admin.post(url).status_code == 200


def test_a_broken_zip_or_storage(app, admin, storage, books, monkeypatch):
    assert send(admin, GOOD, pictures=(BytesIO(b'x'), 'a.zip')).status_code == 400
    with app.app_context():
        assert Collections.query.count() == 0

    def refuse(*_, **__):
        raise OSError('down')
    monkeypatch.setattr(storage, 'put_object', refuse)
    page = send(admin, GOOD, pictures=pack(**{'focus.jpg': JPG})).text
    assert '۱ مجموعه ساخته شد' in page and 'بخش ۳ دوباره بفرستید' in page


def test_numbered_pictures(app, admin, storage, books):
    names = ('Building Habits That Stick', 'Notes & the Second Brain', '7 Habits', 'Habits', 'Lonely')
    send(admin, *([f'م{place}', name, *GOOD[2:]] for place, name in enumerate(names)))
    pictures = pack(**{
        '001-building-habits-that-stick.png': PNG, '011-notes-and-the-second-brain.png': PNG, '7-habits.jpg': JPG, '012 habits.png': PNG,
    })
    page = admin.post(f'{URL}/pictures', data={'pictures': pictures, 'action': 'save'}).text
    assert '۴ عکس وصل شد' in page and '۱ مجموعهٔ سایت هنوز بدون عکس' in page and 'Lonely' in page
    with app.app_context():
        covers = {item.original_name: item.cover_image for item in Collections.query}
    assert covers['7 Habits'].endswith('.jpg') and covers['Habits'].endswith('.png') and covers['Lonely'] == ''
