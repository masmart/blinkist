import pytest

from config import db
from models.Book import Audios, Books, Ideas
from models.Object import Objects
from models.User import Bookmarks, Users
from services import settings
from services.books import book_service
from tests.conftest import PASSWORD, make_book


class Phone:
    """A client that sends JSON and a token, like the app does."""

    def __init__(self, app, token=None):
        self.client, self.token = app.test_client(), token

    def __call__(self, method, path, data=None):
        headers = {'Authorization': f'Bearer {self.token}'} if self.token else {}
        return self.client.open('/api/v1' + path, method=method, json=data, headers=headers)


@pytest.fixture()
def guest(app):
    app.config['WTF_CSRF_ENABLED'] = True
    return Phone(app)


@pytest.fixture()
def phone(app, guest):
    made = guest('POST', '/register', {'email': 'Phone@Example.com', 'password': PASSWORD})
    assert made.status_code == 201
    return Phone(app, made.json['token'])


def test_sign_in_and_bad_tokens(app, guest, phone):
    assert phone('GET', '/me').json['email'] == 'phone@example.com'
    assert guest('POST', '/login', {'email': 'phone@example.com', 'password': PASSWORD}).json['user']['can_read_all']
    wrong = guest('POST', '/login', {'email': 'phone@example.com', 'password': 'no'})
    assert (wrong.status_code, wrong.json['code']) == (400, 'wrong_login')
    for data in (None, [], {'email': 1, 'password': 'x'}, {'email': 'x'}):
        assert guest('POST', '/login', data).status_code == 400
    assert guest('GET', '/me').status_code == 401
    assert Phone(app, 'forged')('GET', '/home').status_code == 401
    for _ in range(5):
        last = guest('POST', '/login', {'email': 'phone@example.com', 'password': 'no'})
    assert last.status_code == 429


def test_changing_the_password_replaces_the_token(app, phone):
    assert phone('PUT', '/me/password', {'password': 'no', 'new_password': 'another-password'}).status_code == 400
    assert phone('PUT', '/me/password', {'password': PASSWORD, 'new_password': 'short'}).status_code == 400
    made = phone('PUT', '/me/password', {'password': PASSWORD, 'new_password': 'another-password'})
    assert phone('GET', '/me').status_code == 401
    assert Phone(app, made.json['token'])('GET', '/me').status_code == 200


def test_the_website_cookie_does_not_work_here(app, member):
    assert member.get('/dashboard/').status_code == 200
    assert member.get('/api/v1/me').status_code == 401


def test_signing_out_everywhere_ends_the_token(app, phone):
    from services.auth import AuthService
    with app.app_context():
        AuthService().end_all_sessions(Users.query.one())
    assert phone('GET', '/me').json['code'] == 'signed_out'


def test_home_and_lists(app, guest, phone, book):
    with app.app_context():
        for number in range(30):
            make_book(f'b{number}', ideas=0)
    assert guest('GET', '/home').json['daily']['slug'] == 'atomic'
    assert guest('GET', '/home').json['recommended'] == []
    assert phone('GET', '/home').json['recommended']
    home = guest('GET', '/home').json
    assert home['daily_until'].endswith('Z')
    assert {item['id'] for group in home['groups'] for item in group['categories']} == {item['id'] for item in home['categories']}
    first = guest('GET', '/books?category=1').json
    assert (first['total'], len(first['items']), first['next']) == (31, 24, 2)
    assert guest('GET', '/books?category=1&page=2').json['next'] is None
    assert guest('GET', '/books?category=9').json['total'] == 0
    assert guest('GET', '/books?q=atomic').json['total'] == 1
    assert guest('GET', '/nope').json['code'] == 'not_found'


def test_book_details(app, guest, book):
    data = guest('GET', '/books/atomic').json
    assert data['can_read'] and data['cover'] is None and len(data['outline']) == 3
    assert data['writer']['name'] == 'نویسنده'
    assert guest('GET', '/books/none').status_code == 404


def test_reading_and_progress(app, phone, book):
    data = phone('GET', '/books/atomic/content').json
    assert [idea['order'] for idea in data['ideas']] == [0, 1, 2]
    assert data['progress'] is None
    put = lambda **values: phone('PUT', '/books/atomic/progress', values)
    assert put(order=1, second=42).json['percent'] == 33
    # An old report from an offline phone changes nothing.
    assert put(order=0, second=0, age=60).json['order'] == 1
    assert put(order=2, second=5, age=0).json['second'] == 5
    for bad in ({'order': 9, 'second': 0}, {'order': True, 'second': 0}, {'order': 1, 'second': -1}, {'order': 1}):
        assert phone('PUT', '/books/atomic/progress', bad).status_code == 400
    assert phone('GET', '/library').json['reading'][0]['progress']['order'] == 2
    assert put(order=2, second=0, finished=True).json['finished']
    assert [item['slug'] for item in phone('GET', '/library').json['finished']] == ['atomic']
    assert phone('DELETE', '/books/atomic/progress').status_code == 204
    assert phone('GET', '/library').json['finished'] == []


def test_paywall(app, guest, phone):
    with app.app_context():
        make_book('one')
        make_book('two')
        free = book_service.daily().slug
    app.config['SUBSCRIPTION_REQUIRED'] = True
    paid = 'two' if free == 'one' else 'one'
    assert guest('GET', f'/books/{free}/content').status_code == 200
    assert guest('GET', f'/books/{paid}/content').status_code == 401
    assert phone('GET', f'/books/{paid}/content').json['code'] == 'subscription'
    assert phone('PUT', f'/books/{paid}/progress', {'order': 0, 'second': 0}).status_code == 403
    assert not phone('GET', f'/books/{paid}').json['can_read']
    assert guest('GET', '/home').json['trial_days'] == 0
    app.config['TRIAL_DAYS'] = 3
    assert guest('GET', '/home').json['trial_days'] == 3
    assert phone('GET', '/home').json['trial_days'] == 0
    assert phone('GET', '/me').json['trial_days'] == 3
    assert phone('POST', '/me/trial').json['can_read_all']
    assert phone('GET', f'/books/{paid}/content').status_code == 200
    assert phone('POST', '/me/trial').status_code == 400


def test_audio_link(app, guest, phone, book):
    with app.app_context():
        idea = Ideas.query.filter_by(order=1).one().id
        db.session.add(Objects(name='a', object_name='a-1.mp3', bucket='audio', type='audio/mpeg', creator_ip='x', updater_ip='x'))
        db.session.add(Audios(book_id=book, idea_id=idea, file='a-1.mp3', order=1))
        db.session.commit()
    assert [idea['has_audio'] for idea in phone('GET', '/books/atomic/content').json['ideas']] == [False, True, False]
    assert phone('GET', '/books/atomic/audio/1').json['url'].startswith('http://storage.test/audio/a-1.mp3')
    assert phone('GET', '/books/atomic/audio/2').json['code'] == 'no_audio'
    assert guest('GET', '/books/atomic/audio/1').status_code == 401


def test_saving_rating_and_highlights(app, phone, book):
    assert phone('PUT', '/books/atomic/saved').status_code == 204
    assert phone('GET', '/books/atomic').json['saved']
    assert phone('DELETE', '/books/atomic/saved').status_code == 204
    assert phone('PUT', '/books/atomic/rating', {'score': 4}).json == {'rating': 4.0, 'ratings': 1}
    assert phone('PUT', '/books/atomic/rating', {'score': 9}).status_code == 400
    made = phone('POST', '/books/atomic/highlights', {'idea_id': 1, 'text': 'متن'})
    assert made.status_code == 201
    assert phone('GET', '/highlights').json[0]['items'][0]['text'] == 'متن'
    path = f"/highlights/{made.json['id']}"
    assert phone('DELETE', path).status_code == 204
    assert phone('DELETE', path).status_code == 404


def test_shelves(app, guest, phone, book):
    assert guest('GET', '/shelves').status_code == 401
    assert phone('POST', '/shelves', {'name': '  '}).status_code == 400
    made = phone('POST', '/shelves', {'name': ' سفر '})
    assert (made.status_code, made.json['name'], made.json['link']) == (201, 'سفر', None)
    path = f"/shelves/{made.json['id']}"
    assert phone('PUT', path + '/books/atomic').status_code == 204
    assert phone('PUT', path + '/books/none').status_code == 404
    assert phone('GET', '/books/atomic/shelves').json == [made.json['id']]
    assert phone('GET', path).json['books'][0]['slug'] == 'atomic'
    assert phone('GET', '/library').json['shelves'][0]['count'] == 1
    changed = phone('PUT', path, {'name': 'کار', 'shared': True}).json
    assert changed['name'] == 'کار'
    assert guest.client.get('/' + changed['link'].split('/', 3)[3]).status_code == 200
    assert phone('PUT', path, {'shared': False}).json['link'] is None
    assert phone('PUT', path, {'name': ' '}).status_code == 400
    other = Phone(app, guest('POST', '/register', {'email': 'other@example.com', 'password': PASSWORD}).json['token'])
    for method, address, data in (('GET', path, None), ('PUT', path, {'name': 'x'}), ('DELETE', path, None),
                                  ('PUT', path + '/books/atomic', None)):
        assert other(method, address, data).status_code == 404
    assert phone('DELETE', path + '/books/atomic').status_code == 204
    assert phone('GET', path).json['books'] == []
    assert phone('DELETE', path).status_code == 204
    assert phone('GET', '/shelves').json == []


def test_links_come_from_the_panel(app, guest):
    assert guest('GET', '/links').json == []
    with app.app_context():
        settings.save({'telegram': 'https://t.me/varaq'})
    assert guest('GET', '/links').json[0]['url'] == 'https://t.me/varaq'


def test_interests(phone, book):
    assert not phone('GET', '/me/interests').json['categories'][0]['chosen']
    assert phone('PUT', '/me/interests', {'categories': [1, 99], 'topics': []}).json['categories'][0]['chosen']


def test_closing_an_account_erases_it(app, guest, phone, book):
    phone('PUT', '/me/name', {'name': 'سارا'})
    phone('PUT', '/books/atomic/saved')
    assert phone('POST', '/me/close', {'password': 'no'}).status_code == 400
    assert phone('POST', '/me/close', {'password': PASSWORD}).status_code == 204
    assert phone('GET', '/me').status_code == 401
    with app.app_context():
        user = Users.query.one()
        assert 'phone' not in user.email and user.full_name is None and user.deleted_at
        assert Bookmarks.query.count() == 0
        assert db.session.get(Books, book)
    assert guest('POST', '/register', {'email': 'phone@example.com', 'password': PASSWORD}).status_code == 201


def test_shorts(app, guest, phone, book):
    with app.app_context():
        for name in ('one', 'two', 'three'):
            make_book(name, ideas=0, who_should_read_1='کسی که وقت کم دارد')
        idea = Ideas.query.filter_by(book_id=book, order=1).one()
        idea.sample_text = '<p>چند <b>کلمه</b> از متن.</p>'
        db.session.add(Audios(book_id=book, idea_id=idea.id, file='a.mp3', sample_file='https://example.com/a.mp3', order=1))
        db.session.commit()
    found = guest('GET', '/shorts').json
    assert found['free'] == 0
    assert found == guest('GET', '/shorts').json, 'the order holds all day'
    first = found['items'][0]
    assert (first['book']['slug'], first['kind'], first['headline'], first['about']) == ('atomic', 'today', 'کوتاه', 'شرح')
    assert first['speech'] == {'audio': 'https://example.com/a.mp3', 'text': 'چند کلمه از متن.'}
    assert first['takeaways'] == {'title': 'نکته‌های کلیدی', 'points': ['ایده 1', 'ایده 2']}
    question = first['question']
    assert len(set(question['options'])) == 3 and question['options'][question['answer']] == 'atomic'
    other = found['items'][1]
    assert other['speech'] is None and other['takeaways']['points'] == ['کسی که وقت کم دارد']
    assert len({item['book']['slug'] for item in phone('GET', '/shorts').json['items']}) == 4


def test_shorts_are_counted_without_access_and_never_give_the_answer_away(app, guest, phone):
    with app.app_context():
        for name in ('one', 'two', 'three'):
            made = make_book(name)
            made.description = '<p>کتاب one را نویسنده نوشته است.</p>' if name == 'one' else made.description
        db.session.commit()
    app.config.update(SUBSCRIPTION_REQUIRED=True, TRIAL_DAYS=7)
    found = guest('GET', '/shorts').json
    assert found['free'] == 6 == phone('GET', '/shorts').json['free']
    assert next(item for item in found['items'] if item['book']['slug'] == 'one')['question'] is None
    phone('POST', '/me/trial')
    assert phone('GET', '/shorts').json['free'] == 0


def test_trial_letter_is_announced_only_when_it_is_sent(app, guest):
    app.config.update(SUBSCRIPTION_REQUIRED=True, TRIAL_DAYS=7)
    assert guest('GET', '/home').json['trial_reminder'] is None
    app.config['MAIL_SERVER'] = 'mail.example.com'
    assert guest('GET', '/home').json['trial_reminder'] == 4
    app.config['TRIAL_DAYS'] = 1
    assert guest('GET', '/home').json['trial_reminder'] is None
