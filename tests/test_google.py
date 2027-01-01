"""Sign-in with Google. ``services.google._ask`` is the only part that leaves the server."""
from base64 import urlsafe_b64encode
import json
import time
from urllib.parse import parse_qs, urlsplit

import pytest

from config import db
from models.Category import Categories
from models.User import Users
from services import google
from services.accounts import close_account
from tests.conftest import PASSWORD, make_book, sign_up


@pytest.fixture()
def visit(app, monkeypatch):
    """Go to Google and come back as ``who``."""
    app.config.update(GOOGLE_CLIENT_ID='id', GOOGLE_CLIENT_SECRET='secret', SITE_URL='https://varaq.online')

    def run(browser, start='/user/google', form=None, state=None, **who):
        away = browser.post(start, data=form) if form else browser.get(start)
        asked = {key: values[0] for key, values in parse_qs(urlsplit(away.location).query).items()}
        assert away.location.startswith('https://accounts.google.com/') and 'secret' not in away.location
        assert asked['redirect_uri'] == 'https://varaq.online/user/google/callback'
        who = {
            'iss': 'https://accounts.google.com', 'aud': 'id', 'exp': time.time() + 60, 'nonce': asked['nonce'], 'sub': '77',
            'email': 'Sara@gmail.com', 'email_verified': True, 'name': 'سارا', **who,
        }

        def ask(fields):
            assert fields['code'] == 'c' and fields['client_secret'] == 'secret' and fields['code_verifier']
            return {'id_token': 'h.' + urlsafe_b64encode(json.dumps(who).encode()).decode().rstrip('=') + '.s'}
        monkeypatch.setattr(google, '_ask', ask)
        return browser.get('/user/google/callback', query_string={'state': state or asked['state'], 'code': 'c'})
    return run


def is_in(browser):
    return browser.get('/dashboard/').status_code == 200


def test_it_is_off_without_keys(client):
    assert client.get('/user/google').status_code == client.get('/user/google/callback').status_code == 404
    assert '/user/google' not in client.get('/user/login').text


def test_a_new_member(app, client, visit):
    with app.app_context():
        make_book('atomic')
        area = Categories.query.one().id
    for path in ('/', '/user/login', '/user/register', '/start'):
        assert 'ادامه با گوگل' in client.get(path, follow_redirects=True).text
    back = visit(client, form={'from': 'start', 'area': area})
    assert back.location == '/dashboard/' and is_in(client)
    with app.app_context():
        user = Users.query.one()
        assert (user.email, user.full_name, user.google_id) == ('sara@gmail.com', 'سارا', '77')
        assert user.email_verified_at and not user.has_password and [item.id for item in user.interests] == [area]
    # The same person again, even with another address, and back where they were.
    other = app.test_client()
    assert visit(other, '/user/google?next=/dashboard/library', email='new@gmail.com').location == '/dashboard/library'
    with app.app_context():
        assert Users.query.count() == 1
    # Nobody gets in with a password that was never set.
    assert other.post('/user/logout').status_code == 302
    other.post('/user/login', data={'email': 'sara@gmail.com', 'password': '!'})
    assert not is_in(other)


def test_answers_that_cannot_be_trusted(app, client, visit):
    for wrong in ({'state': 'x'}, {'nonce': 'x'}, {'aud': 'x'}, {'iss': 'x'}, {'exp': 1}, {'email_verified': False}, {'email': None}):
        assert visit(client, **wrong).location == '/user/login'
        assert not is_in(client)
    assert client.get('/user/google/callback?state=&code=c').location == '/user/login'
    assert client.get('/user/google/callback?error=access_denied').location == '/user/login'
    with app.app_context():
        assert Users.query.count() == 0


def test_google_out_of_reach(client, visit, monkeypatch):
    visit(client, state='x')
    address = client.get('/user/google').location

    def refuse(fields):
        raise OSError('down')
    monkeypatch.setattr(google, '_ask', refuse)
    state = parse_qs(urlsplit(address).query)['state'][0]
    client.get('/user/google/callback', query_string={'state': state, 'code': 'c'})
    assert 'ورود با گوگل انجام نشد' in client.get('/user/login').text


def test_an_account_that_is_there_already(app, client, visit):
    owner = sign_up(app, 'sara@gmail.com')
    with app.app_context():
        Users.query.one().email_verified_at = None
        db.session.commit()
    # Whoever opened it never proved the address, so they are signed out.
    visit(client)
    assert is_in(client) and not is_in(owner)
    with app.app_context():
        user = Users.query.one()
        assert user.google_id == '77' and not user.has_password and user.email_verified_at


def test_a_confirmed_account_keeps_its_password(app, client, visit):
    owner = sign_up(app, 'sara@gmail.com', admin=True)
    visit(client)
    assert is_in(client) and is_in(owner)
    with app.app_context():
        assert Users.query.one().has_password


def test_an_outside_address_needs_the_password(app, client, visit):
    sign_up(app, 'sara@work.ir', admin=True)
    assert visit(client, email='sara@work.ir').location == '/user/login' and not is_in(client)
    # A company that runs its mail at Google vouches for its addresses.
    visit(client, email='sara@work.ir', hd='work.ir')
    assert is_in(client)
    # A second Google account does not take it over.
    other = app.test_client()
    visit(other, email='sara@work.ir', hd='work.ir', sub='88')
    assert not is_in(other)


def test_blocked_and_closed_accounts(app, client, visit):
    visit(client)
    with app.app_context():
        user = Users.query.one()
        user.blocked_at = user.created_at
        db.session.commit()
    other = app.test_client()
    visit(other)
    assert not is_in(other)
    with app.app_context():
        user = Users.query.one()
        user.blocked_at = None
        close_account(user)
    visit(other)
    with app.app_context():
        assert Users.query.count() == 2


def test_setting_a_first_password(app, client, visit):
    visit(client)
    page = client.get('/user/settings').text
    assert 'name="new_password"' in page and page.count('name="current_password"') == 0
    with client.session_transaction() as session:
        session['google_at'] = 0
    assert 'ورود دوباره با گوگل' in client.get('/user/settings').text
    new = {'action': 'password', 'new_password': PASSWORD}
    client.post('/user/settings', data=new)
    with app.app_context():
        assert not Users.query.one().has_password
    assert visit(client, '/user/google?next=/user/settings').location == '/user/settings'
    client.post('/user/settings', data=new)
    assert client.get('/user/settings').text.count('name="current_password"') == 3
    other = app.test_client()
    other.post('/user/login', data={'email': 'sara@gmail.com', 'password': PASSWORD})
    assert is_in(other)
    # Another Google account cannot slip into the open session.
    assert visit(client, sub='99', email='x@gmail.com').location == '/user/settings'
