from datetime import datetime, timedelta
from io import BytesIO
import re

from openpyxl import Workbook, load_workbook
import pytest

from config import db
from models.Book import Audios, Books, Ideas
from models.Site import ContactMessages, RateHits
from models.Subscription import Coupons, Orders, Plans, Subscriptions
from models.User import Users
from services import importer, mail
from services.auth import AuthService
from services.seo import plain
from services.subscriptions import subscription_service
from tests.conftest import PASSWORD, make_book, sign_up


@pytest.fixture()
def outbox(app, monkeypatch):
    """Turn mail on and collect it instead of sending it."""
    sent = []
    app.config['MAIL_SERVER'] = 'mail.test'
    monkeypatch.setattr(mail, 'send_mail', lambda *message: sent.append(message))
    return sent


@pytest.fixture()
def shop(app):
    app.config.update(SUBSCRIPTION_REQUIRED=True, PAYMENT_GATEWAY='test')
    with app.app_context():
        make_book('one')
        db.session.add(Plans(name='یک‌ماهه', description='', days=30, price=100000, on_sale=True))
        db.session.add(Coupons(code='HALF', percent=50, max_uses=1))
        db.session.add(Coupons(code='FREE100', percent=100))
        db.session.add(Coupons(code='OLD1', percent=10, expires_at=datetime.utcnow() - timedelta(days=1)))
        db.session.commit()


def link_in(message):
    return re.search(r'http://localhost(\S+)', message[2]).group(1)


# Attempt limits -------------------------------------------------------------
def test_password_guessing_is_stopped(app, member, client):
    wrong = lambda email='reader@example.com': client.post('/user/login', data={'email': email, 'password': 'nope'})
    assert [wrong().status_code for _ in range(6)] == [200] * 5 + [429]
    right = {'email': 'reader@example.com', 'password': PASSWORD}
    assert client.post('/user/login', data=right).status_code == 429
    assert wrong('other@example.com').status_code == 200
    # The same person can still sign in from another address.
    elsewhere = app.test_client().post('/user/login', data=right, environ_base={'REMOTE_ADDR': '10.0.0.9'})
    assert elsewhere.status_code == 302
    with app.app_context():
        RateHits.query.update({'created_at': datetime.utcnow() - timedelta(minutes=16)})
        db.session.commit()
    assert client.post('/user/login', data=right).status_code == 302


def test_signing_in_clears_earlier_mistakes(app, member):
    for _ in range(3):
        browser = app.test_client()
        for password in ('no', 'no', 'no', PASSWORD):
            last = browser.post('/user/login', data={'email': 'reader@example.com', 'password': password})
        assert last.status_code == 302


def test_registration_is_limited(app):
    codes = [
        app.test_client().post('/user/register', data={'email': f'u{n}@example.com', 'password': PASSWORD}).status_code
        for n in range(21)
    ]
    assert codes == [302] * 20 + [429]


def test_forwarded_address_counts_only_behind_a_trusted_proxy(app, tmp_path):
    from app import create_app
    trusting = create_app('testing', {'SQLALCHEMY_DATABASE_URI': app.config['SQLALCHEMY_DATABASE_URI'], 'TRUSTED_PROXIES': 1})
    for site, expected in ((app, '127.0.0.1'), (trusting, '10.1.1.1')):
        email = f'{expected}@example.com'
        site.test_client().post(
            '/user/register', data={'email': email, 'password': PASSWORD}, headers={'X-Forwarded-For': '9.9.9.9, 10.1.1.1'}
        )
        with app.app_context():
            assert Users.query.filter_by(email=email).one().creator_ip == expected


# Email ----------------------------------------------------------------------
def test_reading_waits_for_a_confirmed_email(app, client, outbox, book):
    with app.app_context():
        make_book('other')
        from services.books import book_service
        locked = 'other' if book_service.daily().slug == 'atomic' else 'atomic'
    response = client.post('/user/register', data={'email': 'new@example.com', 'password': PASSWORD})
    assert response.headers['Location'] == '/user/verify'
    assert client.get(f'/book/{locked}/reader/0').headers['Location'] == '/user/verify'
    assert 'هنوز تأیید نشده' in client.get('/dashboard/').text
    app.test_client().get(link_in(outbox[0]))
    assert client.get(f'/book/{locked}/reader/0').status_code == 200
    assert 'هنوز تأیید نشده' not in client.get('/dashboard/').text


def test_a_mistyped_email_can_be_corrected(app, client, outbox, member):
    client.post('/user/register', data={'email': 'wrong@example.com', 'password': PASSWORD})
    client.post('/user/verify', data={'email': 'reader@example.com'})
    assert len(outbox) == 1
    client.post('/user/verify', data={'email': 'right@example.com'})
    assert outbox[-1][0] == 'right@example.com'
    old = app.test_client().get(link_in(outbox[0]), follow_redirects=True)
    assert 'نامعتبر' in old.text
    app.test_client().get(link_in(outbox[-1]))
    with app.app_context():
        assert Users.query.filter_by(email='right@example.com').one().email_verified_at
    assert client.get('/user/verify').status_code == 302


def test_confirmation_mail_is_limited(client, outbox):
    client.post('/user/register', data={'email': 'new@example.com', 'password': PASSWORD})
    codes = [client.post('/user/verify', data={'email': 'new@example.com'}).status_code for _ in range(4)]
    assert codes == [302, 302, 302, 429]
    assert len(outbox) == 4


def test_nobody_has_to_confirm_without_a_mail_server(client, book):
    client.post('/user/register', data={'email': 'new@example.com', 'password': PASSWORD})
    assert client.get('/book/atomic/reader/0').status_code == 200


def test_links_in_mail_ignore_a_forged_host(app, client, outbox, member):
    app.config['SITE_URL'] = 'https://varaq.example/'
    client.post('/user/forgot', data={'email': 'reader@example.com'}, headers={'Host': 'evil.test'})
    assert 'https://varaq.example/user/reset/' in outbox[0][2]
    assert 'evil.test' not in outbox[0][2]


# Coupons, trial, reminders --------------------------------------------------
def pay(browser, code=''):
    return browser.post('/subscription/buy/1', data={'code': code}).headers['Location']


def test_coupon_lowers_the_price_once_per_member(app, member, shop):
    assert '۵۰٬۰۰۰ تومان' in member.get('/subscription/checkout/1?code=half').text
    token = pay(member, 'half').rsplit('/', 1)[-1]
    with app.app_context():
        order = Orders.query.one()
        assert (order.amount, order.discount) == (50000, 50000)
    other = sign_up(app, 'other@example.com')
    assert pay(other, 'HALF') == '/subscription/checkout/1'
    member.get(f'/subscription/callback/{token}?result=cancel')
    assert pay(other, 'HALF').startswith('/subscription/test-gateway/')
    for code in ('OLD1', 'NOPE'):
        assert 'معتبر نیست' in member.get(f'/subscription/checkout/1?code={code}').text


def test_full_discount_needs_no_payment(app, member, reader, shop):
    assert pay(member, 'FREE100').startswith('/subscription/result/')
    with app.app_context():
        assert subscription_service.is_subscriber(reader)
        assert subscription_service.income() == 0
    assert pay(member, 'FREE100') == '/subscription/checkout/1'


def test_coupon_guessing_is_limited(member, shop):
    for number in range(10):
        member.get(f'/subscription/checkout/1?code=GUESS{number}')
    assert 'معتبر نیست' in member.get('/subscription/checkout/1?code=HALF').text


def test_trial_is_offered_once(app, member, reader, shop):
    assert member.post('/subscription/trial').headers['Location'] == '/subscription/'
    app.config['TRIAL_DAYS'] = 7
    assert 'شروع دورهٔ آزمایشی' in member.get('/subscription/').text
    member.post('/subscription/trial')
    with app.app_context():
        assert subscription_service.is_subscriber(reader)
        Subscriptions.query.update({'ends_at': datetime.utcnow() - timedelta(days=1)})
        db.session.commit()
    assert member.post('/subscription/trial').headers['Location'] == '/subscription/'
    with app.app_context():
        assert not subscription_service.is_subscriber(reader)


def test_reminder_goes_out_once_and_only_when_access_really_ends(app, member, reader, shop, outbox):
    def period(start, end):
        now = datetime.utcnow()
        db.session.add(Subscriptions(user_id=reader, starts_at=now + timedelta(days=start), ends_at=now + timedelta(days=end)))
        db.session.commit()

    with app.app_context():
        period(-28, 2)
        period(2, 32)
        assert subscription_service.send_reminders() == 0
        Subscriptions.query.filter(Subscriptions.starts_at > datetime.utcnow()).delete()
        db.session.commit()
    runner = app.test_cli_runner()
    assert runner.invoke(args=['daily']).exit_code == 1
    app.config['SITE_URL'] = 'https://varaq.example'
    assert '1 reminders' in runner.invoke(args=['daily']).output
    assert '0 reminders' in runner.invoke(args=['daily']).output
    assert outbox[0][0] == 'reader@example.com'
    assert 'تمام می‌شود' in member.get('/dashboard/').text


# Pages, contact, search engines ----------------------------------------------
def test_terms_stay_hidden_until_the_blanks_are_filled(client, admin):
    assert client.get('/terms').status_code == 404
    assert '[[' in admin.get('/admin/pages/terms').text
    admin.post('/admin/pages/terms', data={'body': '<p>[[نام]]</p>', 'action': 'publish'})
    assert client.get('/terms').status_code == 404
    admin.post('/admin/pages/terms', data={'body': '<p>متن نهایی</p>', 'action': 'publish'})
    assert 'متن نهایی' in client.get('/terms').text
    assert '/terms' in client.get('/user/register').text
    admin.post('/admin/pages/terms', data={'body': '<p>متن نهایی</p>', 'action': 'draft'})
    assert client.get('/terms').status_code == 404
    assert admin.get('/admin/pages/nope').status_code == 404


def test_the_last_line_of_the_footer(client, admin):
    page = client.get('/').text
    assert 'href="/sitemap"' in page and 'data-dialog="cookies"' in page and 'href="/accessibility"' in page
    assert 'href="/legal"' not in page and 'href="/my-data"' not in page
    assert client.get('/accessibility').status_code == 200 and client.get('/my-data').status_code == 404
    admin.post('/admin/pages/my-data', data={'body': '<p>متن</p>', 'action': 'publish'})
    assert 'data-dialog="cookies" class' in client.get('/my-data').text
    assert 'href="/my-data"' in client.get('/').text
    # A page that shows without having been published can still be taken down.
    admin.post('/admin/pages/accessibility', data={'body': '<p>متن</p>', 'action': 'draft'})
    assert client.get('/accessibility').status_code == 404


def test_the_site_map_lists_books_by_letter(app, client, book):
    with app.app_context():
        for slug, title in (('a', 'آب'), ('p', '«پول»'), ('b', 'باران'), ('n', '۱۵ راز'), ('z', 'Zen'), ('k', 'كار')):
            make_book(slug, title=title)
        make_book('hidden', title='پنهان').is_draft = True
        db.session.commit()
    page = client.get('/sitemap').text
    letters = re.findall(r'<h3>(.)</h3>', page)
    assert letters[0] == '#' and letters[-1] == 'Z' and letters[1:4] == ['ا', 'ب', 'پ'] and 'ک' in letters
    assert '/book/p"' in page and '/category/psychology' in page and 'پنهان' not in page
    assert 'noindex' not in page


def test_contact_form(app, client, admin):
    good = {'name': 'سارا', 'email': 'sara@example.com', 'message': '<b>سلام</b> یک سؤال دارم'}
    assert client.post('/contact', data={**good, 'message': 'کم'}).status_code == 400
    assert client.post('/contact', data={**good, 'email': 'x'}).status_code == 400
    assert [client.post('/contact', data=good).status_code for _ in range(6)] == [302] * 5 + [429]
    page = admin.get('/admin/messages').text
    assert '&lt;b&gt;سلام' in page
    admin.post('/admin/messages/1/done')
    with app.app_context():
        assert ContactMessages.query.filter(ContactMessages.answered_at.isnot(None)).count() == 1


def test_search_engine_files(app, client, book):
    app.config['SITE_URL'] = 'https://varaq.example'
    assert 'Sitemap: https://varaq.example/sitemap.xml' in client.get('/robots.txt').text
    sitemap = client.get('/sitemap.xml').text
    for path in ('/book/atomic', '/category/psychology', '/author/1'):
        assert f'<loc>https://varaq.example{path}</loc>' in sitemap
    page = client.get('/book/atomic').text
    assert '<link rel="canonical" href="https://varaq.example/book/atomic">' in page
    assert '<meta name="description" content="کوتاه. شرح">' in page
    assert '"@type": "Book"' in page
    assert client.get('/healthz').json == {'status': 'ok'}
    assert client.get('/manifest.webmanifest').json['start_url'] == '/dashboard/'
    assert client.get('/sw.js').headers['Cache-Control'] == 'no-cache'
    assert client.get('/offline').status_code == 200


def test_plain_text_for_descriptions():
    assert plain('<p>سلام&nbsp;<b>دنیا</b></p><p>خوبی</p>') == 'سلام دنیا خوبی'
    assert plain('کلمه ' * 100).endswith('کلمه…')


# Excel import -----------------------------------------------------------------
BOOK = ['deep', 'کار عمیق', 'Deep Work', 'کال نیوپورت', 'روان‌شناسی', 'تمرکز', 'خط اول\n\nخط دوم', '۱۵', None, None]


def sheet(books=(), ideas=()):
    workbook = Workbook()
    for name, columns, rows in (
        (importer.BOOK_SHEET, importer.BOOK_COLUMNS, books), (importer.IDEA_SHEET, importer.IDEA_COLUMNS, ideas),
    ):
        page = workbook.create_sheet(name)
        page.append(list(columns))
        for row in rows:
            page.append(row)
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


def upload(admin, stream, action='save'):
    return admin.post('/admin/import', data={'file': (stream, 'b.xlsx'), 'action': action})


def test_import_adds_and_updates(app, admin, client, book):
    ideas = [
        ['deep', 0, 'پیش‌گفتار', 'سلام <script>', None], ['deep', '۱', 'یک', '- الف\n- ب', 'نمونه'],
        ['atomic', 1, None, 'متن تازه', None],
    ]
    assert upload(admin, sheet([BOOK], ideas), 'check').status_code == 200
    with app.app_context():
        assert Books.query.count() == 1
    assert 'وارد شد' in upload(admin, sheet([BOOK], ideas)).text
    with app.app_context():
        new = Books.query.filter_by(slug='deep').one()
        assert (new.read_time, new.ideas, new.author_name) == (15, 1, 'کال نیوپورت')
        assert new.description == '<p>خط اول</p><p>خط دوم</p>'
        texts = [idea.text for idea in Ideas.query.filter_by(book_id=new.id).order_by(Ideas.order)]
        assert texts == ['<p>سلام &lt;script&gt;</p>', '<ul><li>الف</li><li>ب</li></ul>']
        changed = Ideas.query.filter_by(book_id=book, order=1).one()
        assert (changed.title, changed.text) == ('ایده 1', '<p>متن تازه</p>')
    upload(admin, sheet([BOOK], ideas))
    with app.app_context():
        assert Books.query.count() == 2 and Ideas.query.count() == 5
    assert client.get('/book/deep').status_code == 200


def test_one_bad_row_stops_the_whole_import(app, admin, book):
    bad = BOOK.copy()
    bad[0], bad[4], bad[7], bad[9] = 'bad', 'ناشناس', 'زیاد', 'javascript:x'
    response = upload(admin, sheet([BOOK, bad, ['half', 'فقط عنوان']], [['ghost', 1, 'x', 'y'], ['atomic', 9, 'x', None]]))
    assert response.status_code == 400
    for part in ('ناشناس', 'زمان مطالعه', 'لینک خرید', 'برای کتاب تازه لازم است', 'ghost', 'عنوان و متن لازم'):
        assert part in response.text
    with app.app_context():
        assert Books.query.count() == 1


def test_import_counts_only_filled_rows(app, admin, book, monkeypatch):
    monkeypatch.setattr(importer, 'MAX_ROWS', 3)
    rows = [['atomic', order, 'عنوان', 'متن'] for order in (1, 2, 3)]
    blank = [[None, ' ', None, None]] * 10
    assert 'وارد شد' in upload(admin, sheet(ideas=rows[:1] + blank + rows[1:] + blank)).text
    assert 'بیش از ۳ ردیف' in upload(admin, sheet(ideas=rows + [['atomic', 4, 'عنوان', 'متن']])).text


def test_import_finds_books_whose_address_has_other_marks(app, admin, book):
    with app.app_context():
        make_book('1%-بهتر!', ideas=0)
    template = load_workbook(BytesIO(admin.get('/admin/import/template?books=1').data))
    template[importer.IDEA_SHEET].cell(2, 3, 'عنوان')
    template[importer.IDEA_SHEET].cell(2, 4, 'متن')
    stream = BytesIO()
    template.save(stream)
    stream.seek(0)
    assert 'وارد شد' in upload(admin, stream).text
    with app.app_context():
        assert Books.query.count() == 2
        assert Ideas.query.filter_by(book_id=Books.query.filter_by(slug='1%-بهتر!').one().id).count() == 1


def test_import_rejects_other_files(admin):
    assert upload(admin, BytesIO(b'not excel')).status_code == 400
    assert 'xlsx' in admin.post('/admin/import', data={'file': (BytesIO(b'x'), 'a.csv')}).text


def test_template_lists_books_without_text(app, admin, book):
    with app.app_context():
        make_book('empty', ideas=0, title='=1+1')
    data = admin.get('/admin/import/template?books=1').data
    rows = list(load_workbook(BytesIO(data))[importer.BOOK_SHEET].iter_rows(values_only=True))
    assert [row[:2] for row in rows[1:]] == [('empty', '=1+1')]
    assert 'هیچ ردیفی' not in upload(admin, BytesIO(data), 'check').text


# Offline copies ----------------------------------------------------------------
def test_offline_list_follows_access_and_leaves_no_progress(app, member, reader, book):
    with app.app_context():
        idea = Ideas.query.filter_by(book_id=book, order=1).one()
        db.session.add(Audios(book_id=book, idea_id=idea.id, file='a.mp3', order=1))
        db.session.commit()
    plan = member.get('/book/atomic/offline').json
    assert plan['media'] == ['/upload/media/a.mp3'] and len(plan['pages']) == 3
    assert member.get(plan['pages'][2], headers={'X-Offline-Copy': '1'}).status_code == 200
    from services.library import library_service
    with app.app_context():
        assert library_service.progress(reader, book) is None
        make_book('second')
        from services.books import book_service
        paid = 'second' if book_service.daily().slug == 'atomic' else 'atomic'
    app.config['SUBSCRIPTION_REQUIRED'] = True
    assert member.get(f'/book/{paid}/offline').status_code == 403
    with app.app_context():
        subscription_service.grant(reader, 5, None)
    ends = datetime.fromisoformat(member.get(f'/book/{paid}/offline').json['expires'].rstrip('Z'))
    assert ends < datetime.utcnow() + timedelta(days=5, minutes=1)


def test_admin_screens_render(app, admin, shop):
    for path in ('/import', '/messages', '/pages/privacy', '/pages/contact', '/subscriptions', '/'):
        assert admin.get('/admin' + path).status_code == 200, path
    admin.post('/admin/coupons/add', data={'code': 'nowruz-1405', 'percent': 30})
    admin.post('/admin/coupons/add', data={'code': 'x', 'percent': 30})
    admin.post('/admin/coupons/add', data={'code': 'TOOMUCH', 'percent': 101})
    with app.app_context():
        assert Coupons.query.count() == 4
        assert AuthService.needs_verification(Users.query.first()) is False


def test_media_backup_copies_new_files_and_restores(app, admin, storage, tmp_path):
    folder = str(tmp_path / 'media')
    admin.post('/upload/file', data={'file': (BytesIO(b'sound'), 'a.mp3')})
    runner = app.test_cli_runner()
    assert '1 files' in runner.invoke(args=['backup-media', folder]).output
    assert '0 files' in runner.invoke(args=['backup-media', folder]).output
    storage.objects.clear()
    assert '1 files' in runner.invoke(args=['restore-media', folder]).output
    assert list(storage.objects.values()) == [b'sound']


def test_the_free_page_says_the_book_will_lock(app, member, reader, shop, book):
    from services.subscriptions import subscription_service
    assert 'قفل می‌شود' in member.get('/dashboard/free').text
    with app.app_context():
        subscription_service.grant(reader, 5, None)
    assert 'قفل می‌شود' not in member.get('/dashboard/free').text
