from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from threading import Thread
import unicodedata
from zipfile import ZipFile

from openpyxl import load_workbook
import pytest

from config import db
from models.Author import Authors
from models.Book import Books
from models.Object import Objects
from services import importer
from services.images import BLINKIST, addresses, read_page
from tests.conftest import make_book

JPG, PNG = b'\xff\xd8\xff\xe0photo', b'\x89PNG\r\n\x1a\npicture'


@pytest.fixture()
def site(monkeypatch):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = {**self.server.pages, '/a.jpg': JPG, '/b.jpg': PNG, '/page.jpg': b'<html>blocked</html>'}.get(self.path)
            self.send_response(200 if body else 404)
            self.end_headers()
            self.wfile.write(body or b'')

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.pages = {}
    Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv('no_proxy', '127.0.0.1')
    monkeypatch.setattr('services.images.PAUSE', 0)
    address = f'http://127.0.0.1:{server.server_port}'
    monkeypatch.setattr('services.images.BLINKIST', address + '/')
    yield address, server.pages
    server.shutdown()
    server.server_close()


def test_covers_of_other_sites_are_copied(app, client, storage, site):
    site = site[0]
    signed = 'http://127.0.0.1:9000/cover/abc-1.png?X-Amz-Signature=old'
    addresses = {
        'one': f'{site}/a.jpg', 'two': f'{site}/b.jpg', 'gone': f'{site}/gone.jpg', 'page': f'{site}/page.jpg',
        'ours': 'mine.png', 'signed': signed, 'none': None,
    }
    with app.app_context():
        for slug, address in addresses.items():
            make_book(slug, cover_image=address)
        Books.query.filter_by(slug='two').one().soft_delete()
        db.session.commit()

    run = app.test_cli_runner().invoke
    assert '1 covers copied' in run(args=['fetch-covers', '--limit', '1']).output
    result = run(args=['fetch-covers'])
    assert result.exit_code == 1 and '1 covers copied, 2 failed' in result.output

    with app.app_context():
        covers = {book.slug: book.cover_image for book in Books.query}
        assert covers['one'].endswith('.jpg') and covers['two'].endswith('.png')
        assert {name: covers[name] for name in ('gone', 'page', 'ours', 'signed', 'none')} == {
            name: addresses[name] for name in ('gone', 'page', 'ours', 'signed', 'none')
        }
        assert Objects.query.filter_by(object_name=covers['two']).one().type == 'image/png'
    assert storage.objects == {('cover', covers['one']): JPG, ('cover', covers['two']): PNG}
    assert client.get(f"/upload/media/{covers['one']}").status_code == 302


def test_it_stops_when_nothing_arrives(app, storage, site, monkeypatch):
    site = site[0]
    monkeypatch.setattr('services.images.BATCH', 2)
    with app.app_context():
        for number in range(5):
            make_book(f'book-{number}', cover_image=f'{site}/{number}.jpg')
    output = app.test_cli_runner().invoke(args=['fetch-covers']).output
    assert '0 covers copied, 2 failed' in output and storage.objects == {}


@pytest.mark.parametrize('title, name', [
    ('The Great Mental Models', 'the-great-mental-models'), ('Don’t Trust Your Gut', 'dont-trust-your-gut'),
    ('The 1% Windfall', 'the-1-percent-windfall'), ('Bringing Up Bébé', 'bringing-up-bebe'),
    ('First, Break all the Rules', 'first-break-all-the-rules'), ('What Color is Your Parachute?', 'what-color-is-your-parachute'),
])
def test_addresses_look_like_blinkists(title, name):
    assert addresses(title) == [f'{BLINKIST}{name}-en']


def test_other_guesses_come_second():
    assert [url[len(BLINKIST):] for url in addresses('Food & Mood: A Story')] == [
        'food-and-mood-a-story-en', 'food-mood-a-story-en', 'food-and-mood-en', 'food-mood-en',
    ]
    assert addresses('کتاب') == []


def page(title, author, cover='/a.jpg', site=''):
    return (
        f'<html><head><title data-x>{title} Summary of Key Ideas and Review | {author} - Blinkist</title>'
        f'<meta content="{site}/images/books/1{cover}" property="og:image"/></head></html>'
    ).encode()


def test_a_page_is_read():
    assert read_page(page('Q&amp;A', 'Ann Lee &amp; Bo').decode()) == ('Q&A', 'Ann Lee & Bo', '/images/books/1/a.jpg')
    assert read_page('<title>Not found</title>')[2] == ''


def test_the_picture_itself_will_do():
    html = (
        '<title>One Summary of Key Ideas and Review | A - Blinkist</title><img src="https://x.io/images/books/9/1_1/250.jpg" alt="">'
        '<img src="https://x.io/images/books/1/1_1/470.jpg" alt="One Book Summary - One Book explained in key points">'
    )
    assert read_page(html)[2] == 'https://x.io/images/books/1/1_1/470.jpg'


def test_cover_addresses_come_in_with_excel(app, admin, storage, site):
    with app.app_context():
        make_book('bare')
        make_book('has', cover_image='mine.png')
    data = admin.get('/admin/import/template?covers=1').data
    book = load_workbook(BytesIO(data))
    sheet = book[importer.BOOK_SHEET]
    assert [row[0] for row in sheet.iter_rows(min_row=2, values_only=True)] == ['bare']
    column = list(importer.BOOK_COLUMNS).index('نشانی کاور') + 1

    def send(address):
        sheet.cell(2, column, address)
        stream = BytesIO()
        book.save(stream)
        stream.seek(0)
        return admin.post('/admin/import', data={'file': (stream, 'a.xlsx'), 'action': 'save'}).status_code

    assert send('javascript:x') == 400 and send(f'{site[0]}/a.jpg') == 200
    assert '1 covers copied, 0 failed' in app.test_cli_runner().invoke(args=['fetch-covers']).output
    with app.app_context():
        assert Books.query.filter_by(slug='bare').one().cover_image.endswith('.jpg')
    assert list(storage.objects.values()) == [JPG]


def test_missing_covers_are_found_by_title(app, storage, site):
    address, pages = site
    pages['/images/books/1/a.jpg'] = JPG
    pages['/good-book-en'] = page('Good Book', 'Jane Writer &amp; Co', site=address)
    pages['/same-name-en'] = page('Same Name', 'Somebody Else', site=address)
    pages['/moved-en'] = page('Another Book', 'Jane Writer', site=address)
    with app.app_context():
        for slug in ('Good Book', 'Same Name', 'Moved', 'Nowhere'):
            make_book(slug)
        make_book('Has One', cover_image='mine.png')
        db.session.add(Authors(name='ایرانی', original_name='ایرانی', bio=''))
        Books.query.filter_by(slug='Good Book').one().is_draft = True
        db.session.commit()
    result = app.test_cli_runner().invoke(args=['find-covers'])
    assert '1 covers copied, 3 failed' in result.output and 'Another Book' in result.output
    with app.app_context():
        covers = {book.slug: book.cover_image for book in Books.query}
        assert covers['Good Book'].endswith('.jpg') and covers['Has One'] == 'mine.png'
        assert not covers['Same Name'] and not covers['Moved'] and not covers['Nowhere']
    assert list(storage.objects.values()) == [JPG]


def test_covers_come_from_a_zip(app, storage, tmp_path):
    with app.app_context():
        for slug in ('plain', 'آماده', 'last', 'broken'):
            make_book(slug)
        make_book('has', cover_image='mine.png')
    archive = tmp_path / 'covers.zip'
    # The way a Mac writes it: letters taken apart and no mark for UTF-8.
    mac_name = unicodedata.normalize('NFD', 'covers/آماده.jpg').encode()
    with ZipFile(archive, 'w') as files:
        for name, data in (
            ('covers/plain.jpg', JPG), ('covers/' + 'x' * (len(mac_name) - 11) + '.jpg', JPG), ('covers/last.jpg', JPG),
            ('covers/has.jpg', JPG), ('covers/broken.png', b'<html>'), ('covers/unknown.jpg', JPG),
            ('covers/.addresses.json', b'{}'), ('__MACOSX/covers/._plain.jpg', b'x'),
        ):
            files.writestr(name, data)
    raw = archive.read_bytes()
    archive.write_bytes(raw.replace(b'covers/' + b'x' * (len(mac_name) - 11) + b'.jpg', mac_name))

    def run(*options):
        return app.test_cli_runner().invoke(args=['attach-covers', str(archive), *options]).output

    def covers():
        with app.app_context():
            return {book.slug: book.cover_image for book in Books.query}

    assert '1 covers attached, 1 books already had one' in run('--limit', '1')
    output = run()
    assert '2 covers attached, 2 books already had one, 2 files skipped.' in output
    assert 'SKIPPED unknown.jpg: no book has this address' in output and 'SKIPPED broken.png' in output
    found = covers()
    assert found['has'] == 'mine.png' and not found['broken']
    assert all(found[slug].endswith('.jpg') for slug in ('plain', 'آماده', 'last'))
    assert '4 covers attached' in run('--replace') and covers()['has'] != 'mine.png'
    archive.write_bytes(b'no')
    assert 'This is not a zip file.' in run()
