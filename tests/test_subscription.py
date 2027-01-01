from datetime import datetime, timedelta
from io import BytesIO

import pytest

from app import create_app
from config import db
from models.Book import Audios, Ideas
from models.Subscription import Orders, Plans, Subscriptions
from services import payments
from services.books import book_service
from services.subscriptions import subscription_service
from services.text import jalali_date
from tests.conftest import make_book, sign_up


@pytest.fixture()
def shop(app):
    """Turn the paywall on, with two books and one plan."""
    app.config.update(SUBSCRIPTION_REQUIRED=True, PAYMENT_GATEWAY='test')
    with app.app_context():
        make_book('one')
        make_book('two')
        db.session.add(Plans(name='یک‌ماهه', description='', days=30, price=100000, on_sale=True))
        db.session.commit()
        free = book_service.daily().slug
    return {'free': free, 'paid': 'two' if free == 'one' else 'one'}


def buy(browser):
    """Open an order and return the token from the bank page address."""
    return browser.post('/subscription/buy/1').headers['Location'].rsplit('/', 1)[-1]


def days_left(app, user_id):
    with app.app_context():
        until = subscription_service.access_until(user_id)
        return round((until - datetime.utcnow()).total_seconds() / 86400) if until else 0


def test_nothing_is_locked_or_sold_by_default(app, member, book):
    app.config['PAYMENT_GATEWAY'] = 'test'
    with app.app_context():
        db.session.add(Plans(name='x', description='', days=30, price=1000, on_sale=True))
        db.session.commit()
    assert member.get('/book/atomic/reader/0').status_code == 200
    assert member.get('/subscription/').status_code == 200
    assert member.post('/subscription/buy/1').status_code == 404


def test_paywall_covers_text_audio_and_actions(app, client, member, admin, shop):
    with app.app_context():
        book_id = book_service.get_by_slug(shop['paid']).id
        idea_id = Ideas.query.filter_by(book_id=book_id).first().id
    admin.post(f'/admin/books/audio/add?book_id={book_id}', data={'idea-id': idea_id, 'audio-file': (BytesIO(b'x'), 'a.mp3')})
    with app.app_context():
        media = f'/upload/media/{Audios.query.one().file}'
    paid = f"/book/{shop['paid']}"
    assert member.get(f'{paid}/reader/0').headers['Location'] == '/subscription/'
    assert client.get(f'{paid}/reader/0').headers['Location'].startswith('/user/login')
    assert member.get(media).status_code == 403
    assert member.post(f'{paid}/finish').status_code == 403
    assert member.post(f'{paid}/highlights', json={'idea_id': idea_id, 'text': 'متن'}).status_code == 403
    assert 'خواندن با اشتراک' in member.get(paid).text
    assert 'خواندن با اشتراک' in client.get(paid).text
    for browser in (client, member):
        assert browser.get(f"/book/{shop['free']}/reader/0").status_code == 200
    # An admin needs a subscription too.
    assert admin.get(f'{paid}/reader/0').headers['Location'] == '/subscription/'
    assert admin.get(media).status_code == 403
    assert 'اشتراک لازم دارد' in admin.get(f'/admin/books/audio/edit?id=1&book_id={book_id}').text
    admin.post('/admin/subscriptions/grant', data={'email': 'boss@example.com', 'days': 7})
    assert admin.get(f'{paid}/reader/0').status_code == 200
    assert admin.get(media).status_code == 302
    assert '<audio' in admin.get(f'/admin/books/audio/edit?id=1&book_id={book_id}').text
    admin.post('/admin/subscriptions/grant', data={'email': 'reader@example.com', 'days': 7})
    assert member.get(f'{paid}/reader/0').status_code == 200
    assert member.get(media).status_code == 302


def test_paid_order_gives_access_once(app, member, reader, shop):
    token = buy(member)
    assert days_left(app, reader) == 0
    for _ in range(3):
        assert app.test_client().post(f'/subscription/callback/{token}', data={'result': 'ok'}).status_code == 303
    assert days_left(app, reader) == 30
    app.test_client().get(f'/subscription/callback/{token}?result=cancel')
    assert 'پرداخت انجام شد' in member.get(f'/subscription/result/{token}').text
    member.get(f'/subscription/callback/{buy(member)}?result=ok')
    assert days_left(app, reader) == 60
    with app.app_context():
        first, second = Subscriptions.query.order_by(Subscriptions.id)
        assert second.starts_at == first.ends_at


def test_cancelled_or_unanswered_payment_gives_nothing(app, member, reader, shop):
    cancelled, silent = buy(member), buy(member)
    member.get(f'/subscription/callback/{cancelled}?result=cancel')
    member.get(f'/subscription/callback/{silent}')
    assert 'پرداخت انجام نشد' in member.get(f'/subscription/result/{cancelled}').text
    assert 'هنوز تأیید نشده' in member.get(f'/subscription/result/{silent}').text
    member.post(f'/subscription/check/{silent}')
    assert days_left(app, reader) == 0
    member.get(f'/subscription/callback/{silent}?result=ok')
    assert days_left(app, reader) == 30


def test_order_keeps_the_price_it_was_opened_with(app, member, admin, reader, shop):
    token = buy(member)
    admin.post('/admin/plans/edit?id=1', data={'name': 'تازه', 'days': 5, 'price': 999000})
    member.get(f'/subscription/callback/{token}?result=ok')
    with app.app_context():
        assert Orders.query.one().amount == 100000
    assert days_left(app, reader) == 30
    assert member.post('/subscription/buy/1').status_code == 404


def test_unreachable_gateway_leaves_a_failed_order(app, member, shop, monkeypatch):
    def down(*_args):
        raise payments.PaymentUnavailable('down')
    monkeypatch.setattr(payments.TestGateway, 'start', down)
    assert member.post('/subscription/buy/1').headers['Location'] == '/subscription/'
    with app.app_context():
        assert Orders.query.one().status == Orders.FAILED


def test_orders_are_private(app, member, shop):
    token = buy(member)
    other = sign_up(app, 'other@example.com')
    assert other.get(f'/subscription/result/{token}').status_code == 404
    assert other.get(f'/subscription/test-gateway/{token}').status_code == 404
    assert other.get('/subscription/callback/unknown').status_code == 404


def test_expired_access_ends(app, member, reader, shop):
    with app.app_context():
        now = datetime.utcnow()
        db.session.add(Subscriptions(user_id=reader, starts_at=now - timedelta(days=30), ends_at=now - timedelta(seconds=1)))
        db.session.commit()
    assert member.get(f"/book/{shop['paid']}/reader/0").status_code == 302


def test_revoking_one_period_keeps_the_next(app, admin, member, reader, shop):
    for days in (30, 10):
        admin.post('/admin/subscriptions/grant', data={'email': 'reader@example.com', 'days': days})
    admin.post('/admin/subscriptions/1/revoke')
    assert days_left(app, reader) == 10
    assert member.get(f"/book/{shop['paid']}/reader/0").status_code == 200
    admin.post('/admin/subscriptions/2/revoke')
    assert member.get(f"/book/{shop['paid']}/reader/0").status_code == 302


def test_subscription_pages_render(app, client, member, admin, shop):
    member.get(f'/subscription/callback/{buy(member)}?result=ok')
    assert '۱۰۰٬۰۰۰ تومان' in client.get('/subscription/').text
    for browser, paths in (
        (member, ('/subscription/', '/user/settings', '/dashboard/')),
        (admin, ('/admin/subscriptions', '/admin/orders', '/admin/plans/add', '/admin/plans/edit?id=1', '/admin/report')),
    ):
        for path in paths:
            assert browser.get(path).status_code == 200, path
    assert admin.post('/admin/plans/add', data={'name': 'x', 'days': 0, 'price': 5}).status_code == 400
    assert member.get('/admin/orders').status_code == 403


def test_a_free_plan_needs_no_gateway_and_is_taken_once(app, client, member, admin, reader, shop):
    app.config['PAYMENT_GATEWAY'] = ''
    assert admin.post('/admin/plans/add', data={'name': 'هدیه', 'days': 180, 'price': 0, 'on-sale': 'on'}).status_code == 302
    assert admin.post('/admin/plans/add', data={'name': 'x', 'days': 5, 'price': 500}).status_code == 400
    assert 'value="0"' in admin.get('/admin/plans/edit?id=2').text
    assert 'اگر قفل را روشن کنید' not in admin.get('/admin/settings').text
    assert 'ورود و فعال کردن رایگان' in client.get('/subscription/').text
    assert client.post('/subscription/buy/2').headers['Location'].startswith('/user/login')
    assert 'فعال کردن رایگان' in member.get('/subscription/').text
    assert 'کد تخفیف' not in member.get('/subscription/checkout/2').text
    # The plan that costs something still waits for a gateway.
    assert member.post('/subscription/buy/1').status_code == 404

    result = member.post('/subscription/buy/2', data={'code': 'NOTHING'}).headers['Location']
    assert result.startswith('/subscription/result/')
    assert 'اشتراک فعال شد' in member.get(result).text
    assert days_left(app, reader) == 180
    assert member.get(f"/book/{shop['paid']}/reader/0").status_code == 200

    assert member.post('/subscription/buy/2').headers['Location'] == '/subscription/'
    assert member.get('/subscription/checkout/2').headers['Location'] == '/subscription/'
    assert 'قبلاً فعال کرده‌اید' in member.get('/subscription/').text
    assert days_left(app, reader) == 180
    assert admin.get('/admin/orders').status_code == 200


def join(app, email='new@example.com'):
    browser = app.test_client()
    page = browser.post('/user/register', data={'email': email, 'password': 'long-enough'}, follow_redirects=True).text
    return browser, page


def test_a_new_member_is_offered_the_plans_once(app, admin, shop):
    browser, page = join(app)
    assert 'data-offer ' in page and '/subscription/checkout/1' in page and 'رد کردن' in page
    assert 'data-offer ' not in browser.get('/dashboard/').text
    assert browser.get(f"/book/{shop['paid']}/reader/0").status_code == 302
    assert browser.get(f"/book/{shop['free']}/reader/0").status_code == 200


def test_nothing_is_offered_without_a_plan_to_get(app, admin, shop):
    app.config['PAYMENT_GATEWAY'] = ''
    assert 'data-offer ' not in join(app)[1]
    app.config.update(PAYMENT_GATEWAY='test', SUBSCRIPTION_REQUIRED=False)
    assert 'data-offer ' not in join(app, 'second@example.com')[1]


def test_the_offer_waits_for_the_confirmed_address(app, shop, monkeypatch):
    from services.auth import AuthService
    monkeypatch.setattr(AuthService, 'needs_verification', staticmethod(lambda user: True))
    browser, page = join(app)
    assert 'data-offer ' not in page
    monkeypatch.setattr(AuthService, 'needs_verification', staticmethod(lambda user: False))
    assert 'data-offer ' in browser.get('/dashboard/').text


def test_visitors_and_members_can_find_the_plans(app, client, member, shop):
    assert client.get('/').text.count('طرح‌ها و قیمت‌ها') == 2
    # Members' short footer has no menu; their settings lead to the plans.
    assert 'href="/subscription/"' in member.get('/user/settings').text
    app.config['SUBSCRIPTION_REQUIRED'] = False
    assert 'طرح‌ها و قیمت‌ها' not in client.get('/').text


def test_production_refuses_the_test_gateway():
    settings = {'SECRET_KEY': 'x', 'ALLOW_TEST_GATEWAY': False}
    for name in ('test', 'missing'):
        with pytest.raises(RuntimeError):
            create_app('testing', {**settings, 'PAYMENT_GATEWAY': name})


def test_callback_works_without_a_csrf_token(app, member, shop):
    token = buy(member)
    app.config['WTF_CSRF_ENABLED'] = True
    assert app.test_client().post(f'/subscription/callback/{token}', data={'result': 'ok'}).status_code == 303
    assert member.post('/subscription/buy/1').status_code == 400


@pytest.mark.parametrize('moment, expected', [
    (datetime(2026, 12, 25), '۴ دی ۱۴۰۵'), (datetime(2024, 3, 20), '۱ فروردین ۱۴۰۳'),
    (datetime(2025, 3, 20), '۳۰ اسفند ۱۴۰۳'), (datetime(2025, 3, 20, 21), '۱ فروردین ۱۴۰۴'),
    (datetime(2025, 9, 22), '۳۱ شهریور ۱۴۰۴'), (datetime(2025, 9, 23), '۱ مهر ۱۴۰۴'),
    (datetime(2021, 3, 20), '۳۰ اسفند ۱۳۹۹'), (datetime(2030, 3, 21), '۱ فروردین ۱۴۰۹'),
])
def test_jalali_dates(moment, expected):
    assert jalali_date(moment) == expected
