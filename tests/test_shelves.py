import re

from config import db
from models.Shelf import ShelfBooks, Shelves
from models.User import Users
from tests.conftest import PASSWORD, sign_up


def make_shelf(member, name='برای تعطیلات'):
    return member.post('/shelves/', data={'name': name}).headers['Location']


def test_a_shelf_holds_books(app, member, book):
    address = make_shelf(member)
    shelf = address.rsplit('/', 1)[1]
    member.post('/shelves/pick/atomic', data={'shelf': shelf})
    assert 'value="atomic"' in member.get(address).text
    assert 'checked' in member.get('/shelves/pick/atomic').text
    member.post(address, data={'action': 'rename', 'name': ' نام   تازه '})
    assert 'نام تازه' in member.get('/shelves/').text
    member.post(address, data={'action': 'remove', 'book': 'atomic'})
    assert 'این قفسه خالی است' in member.get(address).text
    # Naming a new shelf puts the book in it at once.
    member.post('/shelves/pick/atomic', data={'name': 'دومی'})
    member.post(address, data={'action': 'delete'})
    assert member.get(address).status_code == 404
    with app.app_context():
        assert ShelfBooks.query.count() == 1
        assert [item.name for item in Shelves.query] == ['دومی']


def test_a_shelf_belongs_to_its_member(app, member, book, client):
    address = make_shelf(member)
    other = sign_up(app, 'other@example.com')
    assert other.get(address).status_code == 404
    assert other.post(address, data={'action': 'delete'}).status_code == 404
    other.post('/shelves/pick/atomic', data={'shelf': address.rsplit('/', 1)[1]})
    with app.app_context():
        assert ShelfBooks.query.count() == 0
    assert client.get('/shelves/').status_code == 302


def test_sharing_opens_a_link_and_closing_kills_it(app, member, client, book):
    address = make_shelf(member, '<b>قفسه</b>')
    member.post('/shelves/pick/atomic', data={'shelf': address.rsplit('/', 1)[1]})
    assert '/shelves/shared/' not in member.get(address).text
    member.post(address, data={'action': 'share'})
    link = re.search(r'/shelves/shared/[\w-]+', member.get(address).text).group()
    page = client.get(link).text
    assert '/book/atomic' in page and '<b>' not in page and 'reader@example.com' not in page and 'noindex' in page
    member.post(address, data={'action': 'unshare'})
    assert client.get(link).status_code == 404
    member.post(address, data={'action': 'share'})
    assert link not in member.get(address).text


def test_empty_names_make_no_shelf(app, member):
    member.post('/shelves/', data={'name': '   '})
    with app.app_context():
        assert Shelves.query.count() == 0


def test_closing_an_account_from_settings(app, member, reader, book):
    make_shelf(member)
    member.post('/shelves/pick/atomic', data={'name': 'دومی'})
    member.post('/user/settings', data={'action': 'close', 'current_password': 'wrong'})
    assert member.get('/dashboard/').status_code == 200
    member.post('/user/settings', data={'action': 'close', 'current_password': PASSWORD})
    assert member.get('/dashboard/').status_code == 302
    with app.app_context():
        assert Shelves.query.count() == ShelfBooks.query.count() == 0
        assert db.session.get(Users, reader).email.startswith('closed-')


def test_an_admin_account_stays(admin):
    admin.post('/user/settings', data={'action': 'close', 'current_password': PASSWORD})
    assert admin.get('/dashboard/').status_code == 200
    assert 'حذف حساب' not in admin.get('/user/settings').text
