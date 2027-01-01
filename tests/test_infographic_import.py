"""Infographics made in bulk from the Excel template; the shared parts are in test_collection_import."""
from io import BytesIO

from openpyxl import load_workbook
import pytest

from config import db
from models.Extras import Infographics
from tests.conftest import make_book
from tests.test_collection_import import pack
from tests.test_images import JPG, PNG

URL = '/admin/infographics/import'


@pytest.fixture()
def books(app):
    with app.app_context():
        for slug, title, original in (
            ('tipping', 'نقطهٔ اوج', 'The Tipping Point'), ('never', 'هرگز سازش نکنید', 'Never Split the Difference: Negotiating'),
            ('twin-1', 'دوقلو', 'One'), ('twin-2', 'دوقلو', 'Two'),
        ):
            make_book(slug, title=title).original_title = original
        db.session.commit()


def send(admin, *rows, action='save', **more):
    workbook = load_workbook(BytesIO(admin.get(f'{URL}/template').data))
    for row in rows:
        workbook['اینفوگرافیک‌ها'].append(row)
    stream = BytesIO()
    workbook.save(stream)
    stream.seek(0)
    return admin.post(URL, data={'file': (stream, 'i.xlsx'), 'action': action, **more})


ROWS = ['اوج', 'شرح', 'نقطه اوج'], ['مذاکره', None, 'never'], ['زمان', None, None, '3.png'], ['بی‌عکس']


def test_rows_become_infographics_with_their_pictures(app, admin, member, storage, books):
    workbook = load_workbook(BytesIO(admin.get(f'{URL}/template').data))
    assert workbook['اینفوگرافیک‌ها'].max_row == 1 and workbook['فهرست کتاب‌ها'].max_row == 5
    zipped = lambda: pack(**{'tipping-point.png': PNG, '02-never-split-the-difference.png': PNG, '3.png': JPG, 'extra.jpg': JPG})
    page = send(admin, *ROWS, action='check', pictures=zipped()).text
    assert '۳ عکس اینفوگرافیکش را پیدا کرد' in page and 'extra.jpg' in page and not storage.objects
    page = send(admin, *ROWS, pictures=zipped()).text
    assert '۴ اینفوگرافیک ساخته شد' in page and '۳ عکس به اینفوگرافیکش وصل شد' in page and 'مجموعه‌ای یکی' not in page
    with app.app_context():
        made = {item.title: item for item in Infographics.query}
        assert made['اوج'].book.slug == 'tipping' and made['اوج'].description == 'شرح' and made['زمان'].book is None
        assert {title for title, item in made.items() if item.is_draft} == {'بی‌عکس'} and made['بی‌عکس'].image == ''
        waiting = made['بی‌عکس'].id
    assert 'منتظر عکس' in admin.get('/admin/infographics').text
    assert 'بی‌عکس' not in member.get('/dashboard/infographics').text
    # It cannot be published by hand without a picture either.
    assert admin.post(f'/admin/infographics/edit?id={waiting}', data={'title': 'بی‌عکس', 'published': 'on'}).status_code == 400

    page = admin.post(f'{URL}/pictures', data={'pictures': pack(**{'بی‌عکس.jpg': JPG, 'tipping-point.jpg': JPG}), 'action': 'save'}).text
    assert '۱ عکس وصل شد' in page and '۱ اینفوگرافیک از قبل عکس داشت' in page
    assert 'بی‌عکس' in member.get('/dashboard/infographics').text

    # A longer file goes on past the rows that are there, whatever else is wrong with them.
    page = send(admin, [ROWS[0][0], None, 'نیست'], ['تازه'], pictures=pack(**{'اوج.png': PNG, 'تازه.png': PNG}))
    assert page.status_code == 200 and '۱ اینفوگرافیک ساخته شد' in page.text and '۱ ردیف از قبل در سایت هست' in page.text
    assert '۱ عکس به' in page.text and 'یکی نیست' not in page.text
    with app.app_context():
        assert Infographics.query.count() == 5 and Infographics.query.filter_by(title='اوج').one().book.slug == 'tipping'


def test_a_replaced_picture_does_not_publish_a_draft(app, admin, storage, books):
    with app.app_context():
        db.session.add(Infographics(title='الف', image='old.png', is_draft=True))
        db.session.commit()
    admin.post(f'{URL}/pictures', data={'pictures': pack(**{'الف.png': PNG}), 'action': 'save', 'replace': 'on'})
    with app.app_context():
        item = Infographics.query.one()
        assert item.image != 'old.png' and item.is_draft


@pytest.mark.parametrize('row, message', (
    ([None, 'x'], 'خالی است: عنوان'), (['ب', None, 'نیست'], 'کتاب «نیست» پیدا نشد'), (['ب', None, 'دوقلو'], 'twin-1، twin-2'),
    (['الف'], 'در این فایل تکراری'), (['x' * 256], 'بیش از ۲۵۵'),
))
def test_one_wrong_row_stops_the_file(app, admin, books, row, message):
    page = send(admin, ['الف'], row)
    assert page.status_code == 400 and message in page.text
    with app.app_context():
        assert Infographics.query.count() == 0


def test_only_for_admins(member):
    assert {member.get(URL).status_code, member.get(f'{URL}/template').status_code, member.post(f'{URL}/pictures').status_code} == {403}
