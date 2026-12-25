import re

from config import db
from models.Book import Audios, Books, Ideas
from models.Category import Categories
from tests.conftest import make_book


def test_the_landing_page_opens_with_no_books(client):
    page = client.get('/')
    assert page.status_code == 200
    assert 'data-carousel' not in page.text


def test_the_landing_page_counts_what_is_really_there(app, client):
    with app.app_context():
        for number in range(3):
            make_book(f'book-{number}')
        make_book('gone')
        Books.query.filter_by(slug='gone').one().soft_delete()
        db.session.commit()
    text = client.get('/').text
    assert '۳ کتاب' in text and '۱۰ دقیقه' in text and '۱ دسته' in text
    assert len(re.findall('data-card>', text)) == 3
    assert '/book/gone' not in text


def test_the_shelf_changes_with_the_category(app, client):
    with app.app_context():
        make_book('inside')
        make_book('outside').categories = [Categories(
            name='تاریخ', original_name='History', slug='history', description='...', icon='<path/>'
        )]
        db.session.commit()
    shelf = client.get('/shelf?category=history').text
    assert '/book/outside' in shelf and '/book/inside' not in shelf
    assert '/book/inside' in client.get('/shelf').text
    assert client.get('/shelf?category=missing').status_code == 404


def test_only_a_book_with_a_public_sample_can_be_played(app, client, book):
    assert 'data-play' not in client.get('/').text
    with app.app_context():
        idea = Ideas.query.first()
        db.session.add(Audios(book_id=book, idea_id=idea.id, file='full.mp3', sample_file='sample.mp3', order=1))
        db.session.commit()
    text = client.get('/').text
    assert 'data-play' in text and 'sample.mp3' in text and 'full.mp3' not in text


def test_a_member_is_sent_to_the_library_instead_of_registering(member):
    text = member.get('/').text
    assert 'رفتن به کتابخانه' in text and 'شروع رایگان' not in text
