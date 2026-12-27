from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from config import db
from models.Book import Books
from models.Object import Objects
from tests.conftest import make_book

JPG, PNG = b'\xff\xd8\xff\xe0photo', b'\x89PNG\r\n\x1a\npicture'


@pytest.fixture()
def site():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = {'/a.jpg': JPG, '/b.jpg': PNG, '/page.jpg': b'<html>blocked</html>'}.get(self.path)
            self.send_response(200 if body else 404)
            self.end_headers()
            self.wfile.write(body or b'')

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{server.server_port}'
    server.shutdown()
    server.server_close()


def test_covers_of_other_sites_are_copied(app, client, storage, site, monkeypatch):
    monkeypatch.setenv('no_proxy', '127.0.0.1')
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
    monkeypatch.setenv('no_proxy', '127.0.0.1')
    monkeypatch.setattr('services.images.BATCH', 2)
    with app.app_context():
        for number in range(5):
            make_book(f'book-{number}', cover_image=f'{site}/{number}.jpg')
    output = app.test_cli_runner().invoke(args=['fetch-covers']).output
    assert '0 covers copied, 2 failed' in output and storage.objects == {}
