"""The admin panel beyond the forms: drafts, the free book, members, settings, trash."""
from datetime import timedelta
from io import BytesIO

import pytest

from config import db
from models.Activity import ReadingProgress
from models.Author import Authors
from models.Book import Audios, Books, Ideas
from models.Category import Categories
from models.Object import Objects
from models.Shelf import Shelves
from models.User import Users
from services.books import book_service
from services.settings import socials
from services.shelves import shelf_service
from tests.conftest import PASSWORD, make_book
from tests.test_admin import book_form, cover

M4A = b'\x00\x00\x00\x20ftypM4A \x00\x00\x02\x00rest'


def m4a(name='book.m4a', data=M4A):
    return BytesIO(data), name, 'video/mp4'


def ideas_of(book_id):
    return [idea.title for idea in book_service.ideas(book_id)]


# Drafts -------------------------------------------------------------------
def test_a_draft_needs_only_a_title_and_stays_hidden(app, admin, member, client, book):
    assert admin.post('/admin/books/add', data={'book-title': 'راز', 'action': 'draft'}).status_code == 302
    with app.app_context():
        draft = Books.query.filter_by(title='راز').one()
        slug, draft_id = draft.slug, draft.id
        db.session.add(Ideas(book_id=draft_id, title='ایده', text='<p>متن</p>', order=0))
        db.session.commit()
        assert all(book_service.daily(book_service.today() + timedelta(days=n)).slug == 'atomic' for n in range(4))
    for browser in (client, member):
        assert browser.get(f'/book/{slug}').status_code == 404
        assert browser.get(f'/book/{slug}/reader/0').status_code == 404
        assert browser.get('/api/search?q=راز').json == []
        assert browser.get(f'/api/v1/books/{slug}').status_code == 404
    assert f'/book/{slug}' not in client.get('/').text + client.get('/sitemap.xml').text
    assert 'پیش‌نویس' in admin.get(f'/book/{slug}').text
    assert admin.get(f'/book/{slug}/reader/0').status_code == 200
    assert 'راز' in admin.get('/admin/books?drafts=1').text and 'atomic' not in admin.get('/admin/books?drafts=1&q=atom').text.split('<main>')[1].split('</ul>')[0]

    url = f'/admin/books/edit?id={draft_id}'
    assert admin.post(url, data={'book-title': 'راز', 'action': 'publish'}).status_code == 400
    assert admin.post(url, data=book_form(action='publish')).status_code == 400  # no cover yet
    assert admin.post(url, data=book_form(action='publish', **cover())).status_code == 302
    assert client.get(f'/book/{slug}').status_code == 200


def test_taking_a_book_off_the_site_hides_it_from_shelves_and_libraries(app, admin, member, reader, book):
    member.get('/book/atomic/reader/1')
    member.post('/book/atomic/bookmark')
    with app.app_context():
        shelf_service.add(shelf_service.create(reader, 'من'), book)
    assert '/book/atomic' in member.get('/dashboard/').text
    admin.post('/admin/books/edit?id=1', data=book_form(action='draft'))
    for path in ('/dashboard/', '/dashboard/library', '/shelves/1'):
        assert '/book/atomic' not in member.get(path).text, path
    assert member.get('/').status_code == 200


def test_front_page_figures_follow_the_published_books(app, admin, client, book):
    with app.app_context():
        for number in range(3):
            make_book(f'draft-{number}').is_draft = True
        make_book('unfinished', ideas=0, title='x').is_draft = True
        Books.query.filter_by(slug='unfinished').one().read_time = 0
        db.session.add(Categories(name='خالی', original_name='Empty', slug='empty', description='.'))
        db.session.commit()
    page = client.get('/').text
    assert '۱ کتاب</dd>' in page and '۱ دسته</dd>' in page
    assert 'انتشار همهٔ پیش‌نویس‌ها' in admin.get('/admin/books?drafts=1').text
    assert '۱ کتاب پیش‌نویس ماند' in admin.post('/admin/books/publish', follow_redirects=True).text
    page = client.get('/').text
    assert '۴ کتاب</dd>' in page and '۱۰ دقیقه</dd>' in page


# Sound ----------------------------------------------------------------------
def test_an_m4a_of_the_whole_book_is_chosen_in_the_book_form(app, admin, member, book, storage):
    page = admin.get('/admin/books/edit?id=1').text
    assert 'name="book-audio-file"' in page and '.m4a' in page and 'audio/mp4' in page
    fake = book_form(**{'book-audio-file': m4a(data=b'ID3 this is an mp3')})
    assert admin.post('/admin/books/edit?id=1', data=fake).status_code == 400
    assert admin.post('/admin/books/edit?id=1', data=book_form(**{'book-audio-file': m4a()})).status_code == 302
    with app.app_context():
        audio = Audios.query.one()
        first = audio.file
        assert audio.idea_id is None and first.endswith('.m4a')
        # What the browser called it does not matter; players need this type.
        assert Objects.query.filter_by(object_name=first).one().type == 'audio/mp4'
        assert db.session.get(Books, book).has_audio
    assert storage.objects[('audio', first)] == M4A
    page = member.get('/book/atomic/reader/1').text
    assert page.count(first) == 1 and '"whole": true' in page
    assert member.get(f'/upload/media/{first}').status_code == 302
    assert member.get('/book/atomic/offline').json['media'] == [f'/upload/media/{first}']
    token = member.post('/api/v1/login', json={'email': 'reader@example.com', 'password': PASSWORD}).json['token']
    phone = {'Authorization': 'Bearer ' + token}
    assert [idea['has_audio'] for idea in member.get('/api/v1/books/atomic/content', headers=phone).json['ideas']] == [True, False, False]
    assert first in member.get('/api/v1/books/atomic/audio/0', headers=phone).json['url']

    # A second file takes its place.
    admin.post('/admin/books/edit?id=1', data=book_form(**{'book-audio-file': m4a()}))
    with app.app_context():
        assert Audios.query.one().file != first
    # A recording of one idea wins over the one of the whole book.
    admin.post('/admin/books/audio/add?book_id=1', data={'idea-id': 2, 'audio-file': m4a(), 'audio-sample-file': m4a('s.M4A')})
    with app.app_context():
        assert list(book_service.audios(book)) == [2]
    assert 'کل کتاب' in admin.get('/admin/books/edit?id=1').text


def test_sound_can_come_before_the_text(app, admin, book):
    with app.app_context():
        empty = make_book('empty', ideas=0).id
    assert admin.post(f'/admin/books/audio/add?book_id={empty}', data={'idea-id': 'whole', 'audio-file': m4a()}).status_code == 302
    assert admin.get(f'/admin/books/edit?id={empty}').status_code == 200
    with app.app_context():
        assert book_service.audios(empty) == {}


# Order ------------------------------------------------------------------------
def test_ideas_move_with_their_sound(app, admin, member, book):
    admin.post('/admin/books/audio/add?book_id=1', data={'idea-id': 3, 'audio-file': m4a()})
    assert admin.post('/admin/ideas/3/move', data={'way': 'up'}).status_code == 302
    with app.app_context():
        assert ideas_of(book) == ['ایده 0', 'ایده 2', 'ایده 1']
        assert Audios.query.one().order == 1
        assert [idea.order for idea in book_service.ideas(book)] == [0, 1, 2]
    admin.post('/admin/ideas/1/move', data={'way': 'up'})
    admin.post('/admin/ideas/2/move', data={'way': 'down'})
    assert admin.post('/admin/ideas/1/move', data={'way': 'x'}).status_code == 400
    assert member.post('/admin/ideas/1/move', data={'way': 'down'}).status_code == 403
    with app.app_context():
        assert ideas_of(book) == ['ایده 0', 'ایده 2', 'ایده 1']


# The free book ----------------------------------------------------------------
def test_the_free_book_is_chosen_by_date(app, admin, client, book):
    with app.app_context():
        make_book('second')
        make_book('empty', ideas=0)
        today = book_service.today()
        automatic = book_service.daily().slug
        other = Books.query.filter(Books.slug.in_(['atomic', 'second']), Books.slug != automatic).one()
        other_id, other_slug = other.id, other.slug
        far = today + timedelta(days=200)
    admin.post('/admin/daily', data={'day': today, 'book': other_id})
    admin.post('/admin/daily', data={'day': far, 'book': other_id})
    with app.app_context():
        assert book_service.daily().slug == book_service.daily(far).slug == other_slug
    assert client.get(f'/book/{other_slug}/reader/0').status_code == 200
    assert client.get(f'/book/{automatic}/reader/0').status_code == 302
    page = admin.get('/admin/daily').text
    assert page.count('انتخاب شما') == 2
    admin.post('/admin/daily', data={'day': today, 'action': 'auto'})
    admin.post('/admin/daily', data={'day': today, 'book': 3})  # has no text
    admin.post('/admin/daily', data={'day': today - timedelta(days=1), 'book': other_id})
    with app.app_context():
        assert book_service.daily().slug == automatic
        assert book_service.daily(today - timedelta(days=1)) is not None
    assert admin.get('/admin/pick/books?q=empty&readable=1').json == []
    assert admin.get('/admin/pick/books?q=second&readable=1').json[0]['title'] == 'second'


def test_the_free_book_stays_the_same_all_day(app, client, book):
    with app.app_context():
        first = book_service.daily().slug
        for number in range(6):
            make_book(f'later-{number}')
            assert book_service.daily().slug == first
        Books.query.filter_by(slug=first).one().is_draft = True
        db.session.commit()
        assert book_service.daily().slug != first


# Choosing by search -------------------------------------------------------------
def test_pickers_are_for_admins_and_show_drafts(app, admin, member, book):
    with app.app_context():
        db.session.get(Books, book).is_draft = True
        db.session.commit()
    found = admin.get('/admin/pick/books?q=atom').json
    assert found[0]['id'] == book and 'پیش‌نویس' in found[0]['note']
    assert admin.get('/admin/pick/authors?q=wri').json[0]['title'] == 'نویسنده'
    assert admin.get('/admin/pick/books?q=').json == [] and admin.get('/admin/pick/x?q=a').status_code == 404
    assert member.get('/admin/pick/books?q=atom').status_code == 403


# Members --------------------------------------------------------------------------
def test_members_are_found_and_shown(admin, member, reader, book):
    member.get('/book/atomic/reader/1')
    assert 'reader@example.com' in admin.get('/admin/users?q=READER').text
    assert 'reader@example.com' not in admin.get('/admin/users?show=admins').text
    assert 'reader@example.com' not in admin.get('/admin/users?show=subscribers').text
    admin.post(f'/admin/users/{reader}', data={'action': 'grant', 'days': 10})
    assert 'reader@example.com' in admin.get('/admin/users?show=subscribers').text
    page = admin.get(f'/admin/users/{reader}').text
    assert 'دستی' in page and 'مسدود کردن' in page
    assert member.get('/admin/users').status_code == 403 and admin.get('/admin/users/99').status_code == 404


def test_a_blocked_member_is_out_everywhere(app, admin, member, reader, client, book):
    login = {'email': 'reader@example.com', 'password': PASSWORD}
    token = client.post('/api/v1/login', json=login).json['token']
    admin.post(f'/admin/users/{reader}', data={'action': 'block'})
    assert member.get('/dashboard/').status_code == 302
    assert client.get('/api/v1/me', headers={'Authorization': 'Bearer ' + token}).status_code == 401
    assert client.post('/api/v1/login', json=login).json['code'] == 'blocked'
    refused = client.post('/user/login', data=login)
    assert refused.status_code == 403 and 'مسدود' in refused.text
    # A wrong password does not reveal that the account is blocked.
    assert 'مسدود' not in client.post('/user/login', data={**login, 'password': 'something-else'}).text
    assert 'reader@example.com' in admin.get('/admin/users?show=blocked').text
    admin.post(f'/admin/users/{reader}', data={'action': 'unblock'})
    assert client.post('/user/login', data=login).status_code == 302


def test_admin_rights_are_given_and_taken_but_never_from_oneself(app, admin, member, reader):
    url = f'/admin/users/{reader}'
    admin.post(url, data={'action': 'admin'})
    assert member.get('/admin/').status_code == 200
    for action in ('block', 'close'):
        admin.post(url, data={'action': action})
    assert member.get('/admin/').status_code == 200  # not while an admin
    admin.post(url, data={'action': 'member'})
    assert member.get('/admin/').status_code == 403
    with app.app_context():
        me = Users.query.filter_by(email='boss@example.com').one().id
    for action in ('member', 'block', 'close'):
        admin.post(f'/admin/users/{me}', data={'action': action})
    assert admin.get('/admin/').status_code == 200
    assert admin.post(url, data={'action': 'other'}).status_code == 400


def test_closing_an_account_erases_it(app, admin, member, reader, book):
    member.get('/book/atomic/reader/1')
    admin.post(f'/admin/users/{reader}', data={'action': 'close'})
    assert admin.get(f'/admin/users/{reader}').status_code == 404
    with app.app_context():
        assert ReadingProgress.query.count() == 0
        assert db.session.get(Users, reader).email == f'closed-{reader}@invalid'


# Shared shelves ---------------------------------------------------------------------
def test_a_shared_shelf_can_be_closed(app, admin, client, reader, book):
    with app.app_context():
        shelf_service.create(reader, 'خصوصی')
        shelf = shelf_service.create(reader, 'نام بد')
        shelf_service.add(shelf, book)
        shelf_service.share(shelf, True)
        token, shelf_id = shelf.token, shelf.id
    page = admin.get('/admin/shelves').text
    assert 'نام بد' in page and '۱ کتاب' in page and 'خصوصی</a>' not in page
    assert 'نام بد' not in admin.get('/admin/shelves?q=دیگر').text
    assert client.get(f'/shelves/shared/{token}').status_code == 200
    admin.post(f'/admin/shelves/{shelf_id}/close')
    assert client.get(f'/shelves/shared/{token}').status_code == 404
    with app.app_context():
        assert Shelves.query.count() == 2


# Settings -----------------------------------------------------------------------------
def test_settings_win_over_the_environment(app, admin, member, client, book):
    with app.app_context():
        make_book('second')
        locked = 'second' if book_service.daily().slug == 'atomic' else 'atomic'
    assert member.get(f'/book/{locked}/reader/0').status_code == 200
    form = {'required': 'on', 'trial-days': 5, 'instagram': 'https://instagram.com/x', 'telegram': ''}
    assert admin.post('/admin/settings', data=form).status_code == 302
    assert member.get(f'/book/{locked}/reader/0').headers['Location'] == '/subscription/'
    assert client.get('/api/v1/home').json['trial_days'] == 5
    for page in (client.get('/').text, member.get('/dashboard/').text):
        assert 'https://instagram.com/x' in page and 'aria-label="تلگرام"' not in page
    app.config['SUBSCRIPTION_REQUIRED'] = True
    assert admin.post('/admin/settings', data={'trial-days': 0}).status_code == 302
    assert member.get(f'/book/{locked}/reader/0').status_code == 200
    assert 'instagram.com' not in client.get('/').text


@pytest.mark.parametrize('change', [{'trial-days': ''}, {'trial-days': 999}, {'x': 'javascript:alert(1)'}, {'x': 'http://x.com/a'}])
def test_wrong_settings_are_refused(app, admin, change):
    assert admin.post('/admin/settings', data={'trial-days': 3, **change}).status_code == 400
    with app.app_context():
        assert socials() == []


# Trash -----------------------------------------------------------------------------------
def test_deleted_things_come_back(app, admin, client, book):
    admin.post('/admin/books/audio/add?book_id=1', data={'idea-id': 2, 'audio-file': m4a()})
    admin.post('/admin/idea/2/delete')
    admin.post('/admin/books/idea/add?book_id=1', data={'idea-title': 'تازه', 'idea-text': '<p>متن</p>'})
    with app.app_context():
        Ideas.query.filter_by(title='تازه').one().order = 1
        db.session.commit()
    assert 'ایده 1' in admin.get('/admin/trash?kind=idea').text
    admin.post('/admin/idea/2/restore')
    with app.app_context():
        assert ideas_of(book) == ['ایده 0', 'تازه', 'ایده 2', 'ایده 1']
        assert Audios.active().one().order == 3
        assert db.session.get(Books, book).ideas == 3 and db.session.get(Books, book).has_audio

    admin.post('/admin/book/1/delete')
    admin.post('/admin/author/1/delete')
    assert client.get('/book/atomic').status_code == 404
    admin.post('/admin/book/1/restore')
    assert client.get('/book/atomic').status_code == client.get('/author/1').status_code == 200
    with app.app_context():
        assert db.session.get(Authors, 1).deleted_at is None
    assert admin.post('/admin/book/1/restore').status_code == 404


def test_parts_wait_for_their_book(app, admin, book):
    admin.post('/admin/books/audio/add?book_id=1', data={'idea-id': 2, 'audio-file': m4a()})
    admin.post('/admin/audio/1/delete')
    admin.post('/admin/idea/2/delete')
    admin.post('/admin/book/1/delete')
    for kind, item in (('idea', 2), ('audio', 1)):
        admin.post(f'/admin/{kind}/{item}/restore')
        with app.app_context():
            assert Ideas.active().filter_by(id=2).count() == Audios.active().count() == 0
    admin.post('/admin/book/1/restore')
    admin.post('/admin/audio/1/restore')
    with app.app_context():
        assert Audios.active().count() == 0
    admin.post('/admin/idea/2/restore')
    with app.app_context():
        assert Audios.active().count() == 0  # it was deleted before the idea
    admin.post('/admin/audio/1/restore')
    with app.app_context():
        assert Audios.active().count() == 1


def test_every_new_page_renders(admin, member, reader, book):
    for kind in ('book', 'idea', 'audio', 'author', 'category', 'collection', 'topic', 'plan', 'coupon'):
        assert admin.get(f'/admin/trash?kind={kind}').status_code == 200, kind
    for path in ('/daily', '/users', '/shelves', '/settings', f'/users/{reader}', '/books?drafts=1', '/trash'):
        assert admin.get('/admin' + path).status_code == 200, path
        assert member.get('/admin' + path).status_code == 403, path
    assert admin.get('/admin/trash?kind=user').status_code == 404
