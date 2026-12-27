from datetime import date, datetime

from config import db
from models.Activity import ReadingProgress
from models.Book import Audios, Books, Ideas
from models.Category import Categories
from models.Topic import Topics
from models.User import Users
from services.books import book_service
from services.library import library_service
from tests.conftest import make_book, sign_up


def test_unknown_pages_answer_404(client):
    for path in ('/collection/nope', '/category/nope', '/author/9', '/topic/9', '/book/nope'):
        assert client.get(path).status_code == 404


def test_public_pages_render(app, client, book):
    for path in ('/', '/book/atomic', '/category/', '/category/psychology', '/author/', '/author/1', '/topic/',
                 '/user/login', '/user/register'):
        assert client.get(path).status_code == 200, path


def test_member_pages_render(member, book):
    for path in ('/dashboard/', '/dashboard/explore', '/dashboard/library', '/dashboard/library/bookmark/',
                 '/dashboard/library/finished', '/dashboard/highlight', '/dashboard/interests', '/user/settings',
                 '/dashboard/search?q=atomic', '/dashboard/search?q=atomic&kind=collections', '/dashboard/search',
                 '/book/atomic', '/category/psychology', '/author/1', '/'):
        assert member.get(path).status_code == 200, path


def test_book_without_author_or_category_renders(app, member, client):
    with app.app_context():
        lonely = make_book('lonely', ideas=0)
        lonely.authors, lonely.categories = [], []
        db.session.commit()
    assert member.get('/book/lonely').status_code == 200
    assert client.get('/book/lonely').status_code == 200


def test_deleted_books_disappear_everywhere(app, member, book):
    member.post('/book/bookmark/atomic/')
    member.get('/book/atomic/reader/1')
    with app.app_context():
        db.session.get(Books, book).soft_delete()
        db.session.commit()
    assert member.get('/api/search?q=atomic').json == []
    for path in ('/', '/dashboard/', '/dashboard/library', '/dashboard/explore', '/category/psychology', '/author/1'):
        assert '/book/atomic' not in member.get(path).text, path


def test_search_finds_authors_and_treats_wildcards_as_text(client, book):
    assert [item['title'] for item in client.get('/api/search?q=writer').json] == ['atomic']
    assert client.get('/api/search?q=%25').json == []


def test_progress_resume_and_finish(app, member, reader, book):
    member.get('/book/atomic/reader/1')
    with app.app_context():
        entry = library_service.progress(reader, book)
        assert (entry.last_order, entry.percent) == (1, 33)
    assert '/book/atomic/reader/1' in member.get('/dashboard/').text
    member.get('/book/atomic/reader/0')
    with app.app_context():
        assert library_service.progress(reader, book).percent == 33
    member.post('/book/atomic/finish')
    with app.app_context():
        assert library_service.continue_reading(reader) == []
        assert [item.slug for item in library_service.finished(reader).items] == ['atomic']
    member.post('/book/atomic/forget')
    with app.app_context():
        assert ReadingProgress.query.count() == 0


def test_reader_follows_gaps_left_by_deleted_ideas(app, member, book):
    with app.app_context():
        Ideas.query.filter_by(book_id=book, order=1).one().soft_delete()
        db.session.commit()
    assert '/book/atomic/reader/2' in member.get('/book/atomic/reader/0').text
    assert member.get('/book/atomic/reader/1').status_code == 404


def test_guests_read_only_the_daily_book(app, client):
    with app.app_context():
        make_book('one')
        make_book('two')
        make_book('empty', ideas=0)
        daily = book_service.daily().slug
        picks = {book_service.daily(date(2026, 1, day)).slug for day in (1, 2, 3)}
    assert picks == {'one', 'two'}
    other = 'two' if daily == 'one' else 'one'
    assert client.get(f'/book/{daily}/reader/0').status_code == 200
    assert client.get(f'/book/{other}/reader/0').status_code == 302


def test_ratings_build_on_the_existing_average(app, member, book):
    with app.app_context():
        item = db.session.get(Books, book)
        item.rating, item.total_rating = 4, 1
        db.session.commit()
    for score, expected in ((2, (3, 2)), (5, (4.5, 2))):
        member.post('/book/atomic/rating', data={'score': score})
        with app.app_context():
            item = db.session.get(Books, book)
            assert (item.rating, item.total_rating) == expected
    assert member.post('/book/atomic/rating', data={'score': 6}).status_code == 400


def test_highlights_belong_to_their_owner(app, member, book):
    with app.app_context():
        idea = Ideas.query.filter_by(book_id=book, order=1).one().id
        other = make_book('other').id
        foreign = Ideas.query.filter_by(book_id=other, order=0).one().id
    url = '/book/atomic/highlights'
    saved = member.post(url, json={'idea_id': idea, 'text': ' متن \n کامل '})
    assert saved.status_code == 201 and saved.json['text'] == 'متن کامل'
    assert member.post(url, json={'idea_id': foreign, 'text': 'متن'}).status_code == 400
    assert member.post(url, json={'idea_id': idea, 'text': '  '}).status_code == 400
    assert member.post(url, json=[]).status_code == 400
    assert '۱ هایلایت' in member.get('/dashboard/highlight').text
    assert 'متن کامل' in member.get('/dashboard/highlight/atomic').text
    assert member.get('/dashboard/highlight/other').status_code == 404
    remove = f"/book/highlight/{saved.json['id']}/remove"
    assert sign_up(app, 'other@example.com').post(remove, json={}).status_code == 404
    assert member.post(remove, json={}).status_code == 200


def test_recommendations_follow_interests_and_skip_started(app, member, reader, book):
    with app.app_context():
        make_book('popular', total_rating=999)
        business = Categories(name='کار', original_name='Business', slug='business', description='.', icon='.')
        wanted = make_book('wanted', total_rating=1)
        wanted.categories = [business]
        db.session.commit()
        category_id = business.id
    member.post('/dashboard/interests', data={'category': category_id})
    member.get('/book/atomic/reader/0')
    with app.app_context():
        user = db.session.get(Users, reader)
        slugs = [item.slug for item in library_service.recommend(user)]
    assert slugs == ['wanted', 'popular']


def test_follow_topic(app, member, book):
    with app.app_context():
        topic = Topics(name='عادت', category_id=1, books=[db.session.get(Books, book)])
        db.session.add(topic)
        db.session.commit()
    assert '/book/atomic' in member.get('/topic/1').text
    member.post('/topic/1/follow')
    assert 'لغو دنبال‌کردن' in member.get('/topic/1').text
    member.post('/topic/1/follow')
    assert 'لغو دنبال‌کردن' not in member.get('/topic/1').text


def test_library_pages(app, member, reader):
    with app.app_context():
        for number in range(25):
            item = make_book(f'book-{number}', ideas=0)
            library_service.record(reader, item.id, 0, 100).finished_at = datetime.utcnow()
        db.session.commit()
    first = member.get('/dashboard/library/finished').text
    assert '/dashboard/library/finished/2' in first
    assert member.get('/dashboard/library/finished/2').text.count('حذف از کتابخانه') == 5


def test_audio_position_is_kept_for_the_current_idea_only(app, member, client, reader, book):
    url = '/book/atomic/position'
    second = lambda: ReadingProgress.query.one().audio_second
    member.get('/book/atomic/reader/1')
    assert member.post(url, json={'order': 1, 'second': 83}).status_code == 204
    assert '"second": 83' in member.get('/book/atomic/reader/1').text
    member.post(url, json={'order': 0, 'second': 5})
    with app.app_context():
        assert second() == 83
    member.get('/book/atomic/reader/2')
    with app.app_context():
        assert second() == 0
    for data in ([], {'order': 2}, {'order': 2, 'second': -1}, {'order': 2, 'second': True}, {'order': 2, 'second': 1.5}):
        assert member.post(url, json=data).status_code == 400
    assert client.post(url, json={'order': 2, 'second': 1}).status_code == 302


def test_reader_knows_the_audio_of_its_neighbours(app, member, book):
    with app.app_context():
        ideas = Ideas.query.order_by(Ideas.order).all()
        db.session.add(Audios(book_id=book, idea_id=ideas[2].id, file='next.mp3', order=2))
        db.session.get(Books, book).has_audio = True
        db.session.commit()
    page = member.get('/book/atomic/reader/1').text
    assert '"audio": "/upload/media/next.mp3"' in page
    assert 'id="player"' in page


def test_reader_holds_the_whole_book_and_follows_the_reader(app, member, reader, book):
    page = member.get('/book/atomic/reader/0').text
    assert all(f'متن کامل ایده {order}' in page for order in range(3))
    assert member.post('/book/atomic/progress', json={'order': 2}).status_code == 204
    for data in ({'order': 9}, {'order': '1'}, {'order': True}, {}, []):
        assert member.post('/book/atomic/progress', json=data).status_code == 400
    with app.app_context():
        entry = library_service.progress(reader, book)
        assert (entry.last_order, entry.percent) == (2, 67)


def test_progress_needs_access(client, book):
    assert client.post('/book/atomic/progress', json={'order': 1}).status_code == 302


def test_the_free_book_has_a_clock(member, book):
    page = member.get('/dashboard/free').text
    assert 'data-left="' in page and '/book/atomic' in page


def test_seconds_left_ends_at_midnight_in_tehran():
    from datetime import datetime
    from services.books import TEHRAN, book_service
    assert book_service.seconds_left(datetime(2026, 1, 1, 23, 59, 50, tzinfo=TEHRAN)) == 10
    assert book_service.seconds_left(datetime(2026, 1, 1, tzinfo=TEHRAN)) == 86400
