"""Classes, infographics, languages, letters, gifts and the settings that go with them."""
from datetime import datetime, timedelta
from io import BytesIO
import re

import pytest

from config import db
from models.Book import Books
from models.Extras import Infographics, Masterclasses, MasterclassSeats
from models.Mailing import ConnectionChecks, MailDeliveries, Mailings
from models.Subscription import Gifts, Plans, Subscriptions
from models.User import Users
from services import mail, mailings
from services.books import TEHRAN, book_service
from tests.conftest import PASSWORD, make_book, sign_up

PICTURE = b'\x89PNG'
MENU = ('برای شما', 'کتاب رایگان امروز', 'کاوش', 'کتابخانهٔ من', 'قفسه‌ها', 'هایلایت‌ها', 'اینفوگرافیک‌ها',
        'مسترکلاس‌ها', 'تنظیمات', 'راهنما و پشتیبانی', 'خروج')


@pytest.fixture()
def post_office(app, monkeypatch):
    """A mail server that keeps what it is given."""
    sent = []
    monkeypatch.setattr(mail, 'send_mail', lambda recipient, subject, body, headers=None: sent.append((recipient, subject, body)))
    app.config.update(MAIL_SERVER='mail.test', SITE_URL='https://varaq.test')
    return sent


def confirm(app):
    with app.app_context():
        for user in Users.query:
            user.email_verified_at = datetime.utcnow()
        db.session.commit()


def test_the_side_menu_keeps_its_order(member):
    text = member.get('/dashboard/').text
    menu = text[text.index('id="side-bar"'):text.index('</aside>')]
    labels = [re.sub(r'<svg.*?</svg>', '', part, flags=re.S).strip() for part in re.findall(r'<(?:a|button type="submit")[^>]*>(.*?)</(?:a|button)>', menu, re.S)]
    assert tuple(label for label in labels if '<img' not in label) == MENU


def test_suggestions_take_turns_and_open_books_continue(app, member, reader):
    from models.Activity import ReadingProgress
    with app.app_context():
        books = [make_book(f'b{number}', title=f'کتاب {number}') for number in range(12)]
        for number in range(5):
            db.session.add(ReadingProgress(user_id=reader, book_id=books[number].id, percent=number * 10))
        db.session.commit()
    text = member.get('/dashboard/').text
    assert text.count('data-hero-slide') == 5 and 'پیشنهاد به شما' in text
    assert '/dashboard/library/started' in text and text.count('role="progressbar"') == 3
    assert member.get('/dashboard/library/started').text.count('role="progressbar"') == 5


# Classes --------------------------------------------------------------------
def class_form(**values):
    day = (datetime.now(TEHRAN) + timedelta(days=3)).date().isoformat()
    return {'title': 'تمرکز', 'subtitle': 'در کار', 'speaker': 'مدرس', 'description': 'شرح', 'day': day, 'clock': '18:30',
            'minutes': 60, 'color': 'mint', 'language': 'fa', 'join-url': 'https://meet.test/room', 'recording-url': '', 'published': 'on', **values}


def test_an_admin_plans_a_class_and_a_member_takes_a_seat(app, admin, member, reader):
    assert admin.post('/admin/masterclasses/add', data=class_form()).status_code == 302
    with app.app_context():
        item = Masterclasses.query.one()
        assert item.starts_at.strftime('%H:%M') == '15:00'
        number = item.id
    assert 'تمرکز: در کار' in member.get('/dashboard/masterclasses').text
    page = f'/dashboard/masterclasses/{number}'
    assert '۱۸:۳۰' in member.get(page).text and 'meet.test' not in member.get(page).text
    for _ in range(2):
        assert member.post(page, data={'action': 'join'}).status_code == 302
    assert 'https://meet.test/room' in member.get(page).text
    assert 'reader@example.com' in admin.get(f'/admin/masterclasses/edit?id={number}').text
    member.post(page, data={'action': 'leave'})
    with app.app_context():
        assert MasterclassSeats.query.count() == 0


def test_drafts_and_past_classes(app, admin, member):
    admin.post('/admin/masterclasses/add', data={key: value for key, value in class_form().items() if key != 'published'})
    assert 'تمرکز' not in member.get('/dashboard/masterclasses').text
    assert member.get('/dashboard/masterclasses/1').status_code == 404
    with app.app_context():
        item = Masterclasses.query.one()
        item.is_draft, item.starts_at = False, datetime.utcnow() - timedelta(days=30)
        db.session.commit()
    assert 'تمرکز' not in member.get('/dashboard/masterclasses').text
    member.post('/dashboard/masterclasses/1', data={'action': 'join'})
    with app.app_context():
        assert MasterclassSeats.query.count() == 0
        Masterclasses.query.one().recording_url = 'https://film.test/1'
        db.session.commit()
    assert 'کلاس‌های برگزارشده' in member.get('/dashboard/masterclasses').text
    assert 'https://film.test/1' in member.get('/dashboard/masterclasses/1').text
    assert admin.get('/admin/masterclasses/edit?id=1').status_code == 200


@pytest.mark.parametrize('wrong', [
    {'title': ''}, {'day': '2001-01-01'}, {'clock': '25:00'}, {'minutes': 0}, {'color': 'x'}, {'join-url': 'javascript:alert(1)'},
])
def test_a_wrong_class_is_refused(app, admin, wrong):
    assert admin.post('/admin/masterclasses/add', data=class_form(**wrong)).status_code == 400
    with app.app_context():
        assert Masterclasses.query.count() == 0


def test_infographics(app, admin, member, book):
    form = {'title': 'نقشهٔ عادت‌ها', 'description': '', 'book': book, 'published': 'on'}
    assert admin.post('/admin/infographics/add', data=form).status_code == 400
    assert admin.post('/admin/infographics/add', data={**form, 'image': (BytesIO(PICTURE), 'a.png')}).status_code == 302
    assert 'نقشهٔ عادت‌ها' in member.get('/dashboard/infographics').text
    assert '/book/atomic' in member.get('/dashboard/infographics/1').text
    admin.post('/admin/infographic/1/delete')
    assert member.get('/dashboard/infographics/1').status_code == 404
    admin.post('/admin/infographic/1/restore')
    assert member.get('/dashboard/infographics/1').status_code == 200


# Languages ------------------------------------------------------------------
def test_only_books_in_the_chosen_languages_are_shown(app, member, client):
    with app.app_context():
        make_book('farsi', title='کتاب فارسی')
        make_book('english', title='An English book', language='en')
    assert 'An English book' in member.get('/dashboard/explore').text
    assert 'نمایش کتاب‌های انگلیسی' in member.get('/user/settings?tab=content').text
    member.post('/user/settings', data={'action': 'languages', 'language': 'fa'})
    for path in ('/dashboard/explore', '/dashboard/', '/dashboard/search?q=English', '/category/psychology'):
        assert 'An English book' not in member.get(path).text, path
    assert 'کتاب فارسی' in member.get('/dashboard/explore').text
    assert member.get('/book/english').status_code == 200
    assert 'An English book' in client.get('/category/psychology').text
    member.post('/user/settings', data={'action': 'languages'})
    with app.app_context():
        assert Users.query.one().languages == 'fa'
    member.post('/user/settings', data={'action': 'languages', 'language': ['fa', 'en']})
    with app.app_context():
        assert Users.query.one().languages is None


def test_a_language_without_books_is_not_offered(member, book):
    assert 'انگلیسی' not in member.get('/user/settings?tab=content').text


# Letters --------------------------------------------------------------------
def morning(day=31):
    return datetime(2026, 12, day, 9, tzinfo=TEHRAN)


def test_nobody_gets_letters_without_asking(app, member, book, post_office):
    confirm(app)
    with app.app_context():
        mailings.write_due(morning())
        assert mailings.send_waiting() == 0
        assert Mailings.query.filter_by(finished_at=None).count() == 0
    assert post_office == []


def test_letters_go_once_to_those_who_asked(app, member, book, post_office):
    confirm(app)
    member.post('/user/settings', data={'action': 'letters', 'all': 'on', 'letter': ['daily', 'weekly']})
    with app.app_context():
        mailings.write_due(morning().replace(hour=6))
        assert Mailings.query.count() == 0
        for _ in range(2):
            mailings.write_due(morning())
            mailings.send_waiting()
        assert sorted(item.kind for item in Mailings.query) == ['daily', 'monthly', 'weekly']
        assert len(post_office) == 2 and MailDeliveries.query.count() == 2
    assert 'کتاب رایگان امروز' in post_office[0][1]
    link = re.search(r'https://varaq.test(/user/letters/\S+)', post_office[0][2]).group(1)
    stranger = app.test_client()
    assert stranger.get(link).status_code == 200
    with app.app_context():
        assert Users.query.one().letters == 'daily,weekly'
    assert stranger.post(link).status_code == 200
    with app.app_context():
        assert Users.query.one().letters == ''
    assert stranger.get('/user/letters/wrong').status_code == 404


def test_the_master_switch_turns_all_off(app, member):
    member.post('/user/settings', data={'action': 'letters', 'letter': ['daily']})
    with app.app_context():
        assert Users.query.one().letters == ''


def test_the_week_ahead_is_kept_as_it_was_announced(app):
    with app.app_context():
        for number in range(5):
            make_book(f'b{number}')
        day = book_service.today() + timedelta(days=3)
        told = book_service.settle_day(day).id
        make_book('late')
        assert book_service.daily(day).id == told


def test_an_admin_writes_to_members(app, admin, member, post_office):
    confirm(app)
    form = {'kind': 'news', 'subject': 'خبر', 'body': 'متن خبر'}
    member.post('/user/settings', data={'action': 'letters', 'all': 'on', 'letter': ['news']})
    admin.post('/admin/letters', data={**form, 'action': 'test'})
    assert [item[0] for item in post_office] == ['boss@example.com']
    assert admin.post('/admin/letters', data={**form, 'body': '', 'action': 'send'}).status_code == 400
    assert admin.post('/admin/letters', data={**form, 'kind': 'daily', 'action': 'send'}).status_code == 400
    admin.post('/admin/letters', data={**form, 'action': 'send'})
    result = app.test_cli_runner().invoke(args=['send-mail'])
    assert result.exit_code == 0, result.output
    assert post_office[-1][:2] == ('reader@example.com', 'خبر')
    assert 'به ۱ نفر' in admin.get('/admin/letters').text


def test_a_stopped_letter_stays_home(app, admin, member, post_office):
    confirm(app)
    member.post('/user/settings', data={'action': 'letters', 'all': 'on', 'letter': ['news']})
    admin.post('/admin/letters', data={'kind': 'news', 'subject': 'خبر', 'body': 'متن', 'action': 'send'})
    admin.post('/admin/letters/1/stop')
    with app.app_context():
        assert mailings.send_waiting() == 0


def test_a_refused_address_is_given_up(app, member, post_office, monkeypatch):
    confirm(app)
    member.post('/user/settings', data={'action': 'letters', 'all': 'on', 'letter': ['news']})
    monkeypatch.setattr(mailings, 'try_mail', lambda *message, **extra: False)
    with app.app_context():
        mailings.queue('news', 'خبر', 'متن')
        for _ in range(mailings.MAX_ROUNDS):
            assert Mailings.query.one().finished_at is None
            mailings.send_waiting()
        assert Mailings.query.one().finished_at is not None


def test_an_unconfirmed_address_gets_nothing(app, member, post_office):
    member.post('/user/settings', data={'action': 'letters', 'all': 'on', 'letter': ['news']})
    with app.app_context():
        assert mailings.readers('news').count() == 0


# Gifts ----------------------------------------------------------------------
@pytest.fixture()
def shop(app):
    app.config.update(SUBSCRIPTION_REQUIRED=True, PAYMENT_GATEWAY='test')
    with app.app_context():
        db.session.add_all([Plans(name='ماهانه', days=30, price=50000), Plans(name='رایگان', days=9, price=0)])
        db.session.commit()


def test_a_gift_is_bought_and_used_once(app, member, reader, shop):
    assert 'هدیه دادن' in member.get('/user/settings?tab=gifts').text
    assert '/subscription/checkout/2' not in member.get('/subscription/gift').text
    page = member.get('/subscription/checkout/1?gift=1').text
    assert 'name="gift"' in page
    target = member.post('/subscription/buy/1', data={'gift': '1'}).location
    form = member.get(target).text
    paid = re.search(r'href="([^"]*callback[^"]*result=ok)"', form).group(1).replace('&amp;', '&')
    for _ in range(2):
        member.get(paid)
    with app.app_context():
        gift = Gifts.query.one()
        code, token = gift.code, gift.order.token
        assert Subscriptions.query.count() == 0
    assert code in member.get(f'/subscription/result/{token}').text
    friend, late = sign_up(app, 'friend@example.com'), sign_up(app, 'late@example.com')
    assert friend.get(f'/subscription/result/{token}').status_code == 404
    assert friend.post('/subscription/redeem', data={'code': code.lower().replace('-', ' ')}).status_code == 302
    late.post('/subscription/redeem', data={'code': code})
    with app.app_context():
        period = Subscriptions.query.one()
        assert period.user.email == 'friend@example.com' and (period.ends_at - period.starts_at).days == 30
    assert 'استفاده‌شده' in member.get('/user/settings?tab=gifts').text


def test_an_admin_makes_and_cancels_codes(app, admin, member, shop):
    admin.post('/admin/gifts', data={'name': 'شرکت', 'days': 90, 'count': 3})
    with app.app_context():
        codes = [gift.code for gift in Gifts.query.order_by(Gifts.id)]
    assert len(set(codes)) == 3
    admin.post('/admin/gifts/1/cancel')
    member.post('/subscription/redeem', data={'code': codes[0]})
    with app.app_context():
        assert Subscriptions.query.count() == 0
    member.post('/subscription/redeem', data={'code': codes[1]})
    with app.app_context():
        assert Subscriptions.query.count() == 1
    page = admin.get(f'/admin/gifts?q={codes[1]}').text
    assert 'reader@example.com' in page and codes[2] not in page
    admin.post('/admin/gifts', data={'days': 90, 'count': 5000})
    with app.app_context():
        assert Gifts.query.count() == 3


def test_guessing_codes_is_limited(member, shop):
    answers = [member.post('/subscription/redeem', data={'code': 'AAAA-AAAA-AAAA'}).status_code for _ in range(11)]
    assert answers[-1] == 429


# Account --------------------------------------------------------------------
def test_the_address_changes_after_it_is_confirmed(app, member, post_office):
    confirm(app)
    form = {'action': 'email', 'email': 'new@example.com', 'current_password': 'wrong-password'}
    member.post('/user/settings', data=form)
    assert post_office == []
    member.post('/user/settings', data={**form, 'current_password': PASSWORD})
    assert post_office[0][0] == 'new@example.com'
    with app.app_context():
        assert Users.query.one().email == 'reader@example.com'
    link = re.search(r'https://varaq.test(/user/email/\S+)', post_office[0][2]).group(1)
    member.get(link)
    with app.app_context():
        assert Users.query.one().email == 'new@example.com'
        Users.query.one().email = 'later@example.com'
        db.session.commit()
    member.get(link)
    with app.app_context():
        assert Users.query.one().email == 'later@example.com'


def test_another_members_address_is_refused(app, member, admin):
    member.post('/user/settings', data={'action': 'email', 'email': 'BOSS@example.com', 'current_password': PASSWORD})
    with app.app_context():
        assert Users.query.filter_by(email='reader@example.com').count() == 1


def test_the_connection_check_gives_a_code_to_support(app, member, admin):
    assert member.get('/user/check').json == {'sound': None, 'can_read': True}
    code = member.post('/user/check', json={'server_ms': 40, 'sound': '<b>'}).json['code']
    assert member.post('/user/check', json={'server_ms': 'x'}).status_code == 200
    page = admin.get(f'/admin/checks?q={code}').text
    assert code in page and 'reader@example.com' in page and '<b>' not in page
    with app.app_context():
        assert ConnectionChecks.query.count() == 2


def test_analytics_can_be_refused(app, member):
    app.config['CLARITY_ID'] = 'abc'
    assert 'clarity.ms' in member.get('/dashboard/').text
    assert member.post('/cookies', data={'next': '/user/settings'}).location == '/user/settings'
    assert 'clarity.ms' not in member.get('/dashboard/').text
    assert member.post('/cookies', data={'next': '//evil.example', 'analytics': 'on'}).location == '/'
    assert 'clarity.ms' in member.get('/dashboard/').text


def test_the_new_panel_pages_are_for_admins(member, admin):
    for path in ('masterclasses', 'masterclasses/add', 'infographics', 'infographics/add', 'gifts', 'letters', 'checks', 'trash?kind=masterclass'):
        assert member.get(f'/admin/{path}').status_code == 403
        assert admin.get(f'/admin/{path}').status_code == 200


def test_a_book_keeps_its_language(app, admin, book):
    assert 'name="language"' in admin.get(f'/admin/books/edit?id={book}').text
    admin.post(f'/admin/books/edit?id={book}', data={'book-title': 'x', 'language': 'en', 'action': 'draft'})
    with app.app_context():
        assert db.session.get(Books, book).language == 'en'
    admin.post(f'/admin/books/edit?id={book}', data={'book-title': 'x', 'action': 'draft'})
    with app.app_context():
        assert db.session.get(Books, book).language == 'en'


def test_the_page_of_a_book(app, member, book):
    page = member.get('/book/atomic').text
    assert 'class="book-top"' in page and 'data-tint=""' in page
    assert re.search(r'href="/dashboard/explore" aria-current="page"', page)
    assert 'id="rating"' not in page and 'خرید کتاب' not in page
    with app.app_context():
        item = db.session.get(Books, book)
        item.cover_image, item.purchase_url = 'cover.png', 'https://shop.test/1'
        db.session.commit()
    member.get('/book/atomic/reader/0')
    page = member.get('/book/atomic').text
    assert 'data-tint="/upload/media/cover.png"' in page and 'https://shop.test/1' in page
    assert page.index('دربارهٔ نویسنده') < page.index('id="rating"')
    done = member.get('/book/atomic?finished=1').text
    assert done.count('id="rating"') == 1 and done.index('id="rating"') < done.index('این کتاب دربارهٔ چیست؟')


def lit(page):
    menu = page.text[page.text.index('id="side-bar"'):page.text.index('</aside>')]
    return re.findall(r'href="([^"]*)" aria-current="page"', menu)


@pytest.mark.parametrize('start, place', [
    ('/dashboard/', '/dashboard/'), ('/dashboard/free', '/dashboard/free'), ('/dashboard/library', '/dashboard/library'),
    ('/dashboard/library/finished', '/dashboard/library'), ('/shelves/', '/shelves/'), ('/dashboard/highlight/atomic', '/dashboard/highlight'),
    ('/author/1', '/dashboard/explore'),
])
def test_a_book_keeps_the_menu_line_it_was_opened_from(app, member, book, start, place):
    with app.app_context():
        make_book('other')
    home = 'http://localhost'
    assert lit(member.get('/book/atomic', headers={'Referer': home + start})) == [place]
    # Saving it, another book, the reader and the shelves all keep the line.
    member.post('/book/atomic/bookmark', headers={'Referer': f'{home}/book/atomic'})
    for path in ('/book/atomic', '/book/other', '/shelves/pick/atomic'):
        assert lit(member.get(path, headers={'Referer': f'{home}/book/atomic'})) == [place], path
    member.get('/book/atomic/reader/0', headers={'Referer': f'{home}/dashboard/library'})
    assert lit(member.get('/book/atomic', headers={'Referer': f'{home}/book/atomic/reader/0'})) == ['/dashboard/library']


def test_a_book_opened_from_outside_is_under_explore(member, book):
    for source in ('https://other.test/dashboard/library', 'http://localhost/nothing/here', 'http://localhost/dashboard'):
        page = member.get('/book/atomic', headers={'Referer': source})
        assert page.status_code == 200 and lit(page) == ['/dashboard/explore']


def test_the_page_of_a_class_has_its_books_and_host(app, admin, member, book):
    with app.app_context():
        second = make_book('second', title='کتاب دوم').id
        draft = make_book('hidden', title='کتاب پنهان', is_draft=True).id
    host = {'speaker-bio': 'مربی گفت‌وگو', 'speaker-url': 'https://www.linkedin.com/in/x'}
    form = class_form(language='en', before=[second, book, draft], after=[book], **host)
    assert admin.post('/admin/masterclasses/add', data=form).status_code == 302
    page = member.get('/dashboard/masterclasses/1').text
    assert page.index('/book/second') < page.index('/book/atomic') and 'کتاب پنهان' not in page
    assert 'انگلیسی' in page and 'مربی گفت‌وگو' in page and 'دنبال کردن در لینکدین' in page
    assert page.count('role="tab"') == 2 and 'مرور کنید' in page
    # The form keeps them, also after a mistake.
    assert admin.get('/admin/masterclasses/edit?id=1').text.count('data-note') == 4
    assert admin.post('/admin/masterclasses/edit?id=1', data={**form, 'title': ''}).text.count('data-note') == 4
    assert admin.post('/admin/masterclasses/edit?id=1', data={**form, 'speaker-url': 'javascript:1'}).status_code == 400
    admin.post('/admin/masterclasses/edit?id=1', data=class_form(before=[book]))
    page = member.get('/dashboard/masterclasses/1').text
    assert page.count('role="tab"') == 1 and '/book/second' not in page and 'با مدرس آشنا شوید' not in page


def test_a_class_on_more_days(app, admin, member):
    admin.post('/admin/masterclasses/add', data={**class_form(), 'speaker-image': (BytesIO(PICTURE), 'a.png')})
    copy = admin.get('/admin/masterclasses/add?copy=1').text
    assert 'value="تمرکز"' in copy
    day = (datetime.now(TEHRAN) + timedelta(days=9)).date().isoformat()
    admin.post('/admin/masterclasses/add?copy=1', data=class_form(day=day))
    admin.post('/admin/masterclasses/add', data=class_form(title='دیگر'))
    with app.app_context():
        first, again = Masterclasses.query.filter_by(title='تمرکز').order_by(Masterclasses.id)
        assert again.speaker_image == first.speaker_image and again.id != first.id
        number = again.id
    page = member.get('/dashboard/masterclasses/1').text
    assert page.count('value="join"') == 2
    member.post(f'/dashboard/masterclasses/{number}', data={'action': 'join'})
    page = member.get('/dashboard/masterclasses/1').text
    assert page.count('value="join"') == 1 and page.count('value="leave"') == 1
    assert admin.get('/admin/masterclasses/add?copy=99').status_code == 404
