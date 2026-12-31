import pytest

from config import db
from tests.conftest import make_book

PUBLIC = ('/', '/category/', '/topic/', '/author/', '/contact', '/subscription/', '/user/login', '/user/register', '/nothing-here')
MEMBER = ('/dashboard/', '/dashboard/library', '/dashboard/explore', '/dashboard/search?q=book', '/dashboard/interests',
          '/dashboard/highlight', '/user/settings', '/user/settings?tab=device', '/dashboard/free', '/shelves/',
          '/contact', '/category/', '/category/psychology', '/book/shown', '/nothing-here')


def frame(page):
    return page.count('class="site-header"'), page.count('فهرست ورق را ببینید')


def small_frame(page):
    return page.count('class="site-header"') + page.count('class="shell-bar"'), page.count('small-footer'), page.count('فهرست ورق را ببینید')


@pytest.mark.parametrize('path', PUBLIC + ('/book/shown', '/category/psychology'))
def test_every_public_page_has_the_header_and_footer(app, client, path):
    with app.app_context():
        make_book('shown')
        db.session.commit()
    text = client.get(path, follow_redirects=True).text
    assert frame(text) == (1, 1)
    assert 'data-door-dialog' in text


@pytest.mark.parametrize('path', MEMBER)
def test_every_member_page_has_the_header_and_the_small_footer(app, reader, member, path):
    with app.app_context():
        make_book('shown')
        db.session.commit()
    text = member.get(path, follow_redirects=True).text
    assert small_frame(text) == (1, 1, 0)
    assert 'data-door-dialog' not in text and 'کتابخانهٔ من' in text


def test_the_panel_has_them_too(admin):
    page = admin.get('/admin/').text
    assert small_frame(page) == (1, 1, 0)
    bar = page[page.index('class="site-header"'):page.index('aria-label="مدیریت"')]
    assert 'varaq-logo.svg' in bar and bar.count('<a ') == 1 and '<input' not in bar and '<button' not in bar


def test_a_member_still_sees_the_large_footer_on_the_home_page(reader, member):
    assert frame(member.get('/').text) == (1, 1)


def test_the_offline_page_says_nothing_about_its_reader(reader, member):
    text = member.get('/offline').text
    assert frame(text) == (1, 0)
    assert 'کتابخانهٔ من' not in text and 'هایلایت‌ها' not in text


def test_a_failure_still_shows_the_frame(app, client):
    @app.route('/broken')
    def broken():
        raise RuntimeError
    app.config['PROPAGATE_EXCEPTIONS'] = False
    page = client.get('/broken')
    assert page.status_code == 500 and frame(page.text) == (1, 0)
