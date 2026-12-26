import re

from config import db
from models.Book import Books
from models.Category import Categories
from models.User import Bookmarks, Users
from services.onboarding import STEPS, grouped, onboarding_service
from tests.conftest import make_book


def category(name, original):
    item = Categories(name=name, slug=original.lower().replace(' ', '-'), description='-', original_name=original)
    db.session.add(item)
    db.session.commit()
    return item


def test_every_question_is_on_the_page(app, client):
    with app.app_context():
        money = category('پول', 'Money & Investments').id
    text = client.get('/start').text
    assert re.findall('data-step="([^"]+)"', text) == [step['name'] for step in STEPS]
    assert len({step['name'] for step in STEPS}) == len(STEPS)
    assert re.search(f'name="finance" value="no" data-leads="{money}"', text)


def test_a_member_has_no_need_for_the_questions(reader, member):
    assert member.get('/start').headers['Location'].endswith('/dashboard/interests')


def test_books_follow_the_goals(app, client):
    with app.app_context():
        for number in range(7):
            make_book(f'plain-{number}', total_rating=500)
        wanted = category('پول', 'Money & Investments')
        make_book('rich', total_rating=1).categories = [wanted]
        db.session.commit()
        names = [book.slug for book in onboarding_service.books(['money'])]
        assert names[0] == 'rich' and len(names) == 5
    assert client.get('/start/books?goal=money').text.count('data-book=') == 5
    assert client.get('/start/books?goal=nonsense').text.count('data-book=') == 5


def join(client, **values):
    return client.post('/user/register', data={'email': 'new@example.com', 'password': 'long-enough', **values})


def test_the_answers_reach_the_new_account(app, client):
    with app.app_context():
        chosen = category('پول', 'Money & Investments').id
        category('علم', 'Science')
        liked = make_book('liked').id
        gone = make_book('gone')
        gone.soft_delete()
        db.session.commit()
        gone = gone.id
    answer = join(client, **{'from': 'start', 'area': [chosen, 999, 'x'], 'book': [liked, gone, 999]})
    assert answer.headers['Location'].endswith('/dashboard/')
    with app.app_context():
        user = Users.query.filter_by(email='new@example.com').one()
        assert [item.id for item in user.interests] == [chosen]
        assert [row.book_id for row in Bookmarks.query.filter_by(user_id=user.id)] == [liked]


def test_a_mistake_keeps_the_answers(client):
    text = join(client, password='short', area=[3], book=[8], **{'from': 'start'}).text
    assert 'name="area" value="3"' in text and 'name="book" value="8"' in text


def test_the_menu_groups_the_categories(app, client):
    with app.app_context():
        category('بهره‌وری', 'Productivity')
        category('آشپزی', 'Cooking')
        titles = {title: [item.name for item in items] for title, items in grouped(Categories.active().all())}
        assert 'بهره‌وری' in titles['کار و کسب‌وکار'] and 'بهره‌وری' in titles['الهام و رشد شخصی']
        assert 'آشپزی' in titles['دسته‌های دیگر']
        assert 'پول و اقتصاد' not in titles
    text = client.get('/').text
    assert 'data-menu-group' in text and '/category/cooking' in text and 'data-door-dialog' in text


def test_a_member_sees_no_login_window(reader, member):
    assert 'data-door-dialog' not in member.get('/').text
