import hashlib
import hmac
from io import BytesIO

import pytest

from models.User import Users
from services.auth import HASH_METHOD, AuthService
from tests.conftest import PASSWORD, sign_up
from config import db


def test_admin_needs_the_flag_not_a_matching_email(app, client, monkeypatch):
    assert client.get('/admin/').headers['Location'].startswith('/user/login')
    monkeypatch.setenv('ADMIN_EMAILS', 'boss@example.com')
    client.post('/user/register', data={'email': 'boss@example.com', 'password': PASSWORD})
    assert client.get('/admin/').status_code == 403


def test_make_admin_command_grants_and_revokes(app, member):
    runner = app.test_cli_runner()
    assert runner.invoke(args=['make-admin', 'reader@example.com']).exit_code == 0
    assert member.get('/admin/').status_code == 200
    assert runner.invoke(args=['revoke-admin', 'reader@example.com']).exit_code == 0
    assert member.get('/admin/').status_code == 403


def test_old_password_hash_still_works_and_is_replaced(app, client):
    digest = hmac.new(b'salt', PASSWORD.encode(), hashlib.sha256).hexdigest()
    with app.app_context():
        db.session.add(Users(email='Old@Example.com', password=f'SHA256$salt${digest}', creator_ip='::1', updater_ip='::1'))
        db.session.commit()
    response = client.post('/user/login', data={'email': 'old@example.com', 'password': PASSWORD})
    assert response.status_code == 302
    with app.app_context():
        assert Users.query.one().password.startswith(HASH_METHOD)


def test_second_device_does_not_sign_out_the_first(app, member):
    second = app.test_client()
    second.post('/user/login', data={'email': 'reader@example.com', 'password': PASSWORD})
    assert member.get('/dashboard/').status_code == 200
    assert second.get('/dashboard/').status_code == 200
    member.post('/user/settings', data={'action': 'sessions'})
    assert member.get('/dashboard/').status_code == 200
    assert second.get('/dashboard/').status_code == 302


def test_register_rejects_weak_input_and_duplicates(app, client):
    for data in ({'email': 'nope', 'password': PASSWORD}, {'email': 'a@b.co', 'password': 'short'}):
        client.post('/user/register', data=data)
    with app.app_context():
        assert Users.query.count() == 0
    sign_up(app, 'a@b.co')
    client.post('/user/register', data={'email': 'A@B.co', 'password': PASSWORD})
    with app.app_context():
        assert Users.query.count() == 1


@pytest.mark.parametrize('target', ['//evil.test', 'https://evil.test', '/\\evil.test', '/\t/evil.test'])
def test_login_ignores_outside_next(app, target):
    sign_up(app)
    response = app.test_client().post(
        '/user/login', data={'email': 'reader@example.com', 'password': PASSWORD, 'next': target}
    )
    assert response.headers['Location'] == '/dashboard/'


def test_reset_token_works_once(app, member):
    with app.app_context():
        service = AuthService()
        token = service.make_reset_token(service.find_by_email('reader@example.com'))
    browser = app.test_client()
    browser.post(f'/user/reset/{token}', data={'password': 'another-password'})
    assert browser.get(f'/user/reset/{token}').status_code == 302
    assert member.get('/dashboard/').status_code == 302
    with app.app_context():
        assert AuthService().authenticate('reader@example.com', 'another-password')


def test_upload_is_for_admins(app, client, member, admin, storage):
    assert client.get('/upload/file').status_code == 302
    assert member.post('/upload/file', data={'file': (BytesIO(b'x'), 'a.mp3')}).status_code == 403
    assert admin.post('/upload/file', data={'file': (BytesIO(b'x'), 'a.html')}).status_code == 400
    assert admin.post('/upload/file', data={'file': (BytesIO(b'x'), 'a.mp3')}).status_code == 200
    assert list(storage.objects.values()) == [b'x']


def test_bookmark_requires_authentication(client):
    response = client.post('/book/bookmark', data={'book_id': '1'})
    assert response.status_code == 302
    assert response.headers['Location'].startswith('/user/login')
