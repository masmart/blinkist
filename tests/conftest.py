from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import pytest

from app import create_app
from config import db
from models.Author import Authors
from models.Book import Books, Ideas
from models.Category import Categories
from models.User import Users
from services.auth import AuthService
from services.storage import storage_service

PASSWORD = 'a-long-password'


class FakeStorage:
    """Stands in for MinIO and keeps uploads in memory."""

    def __init__(self):
        self.objects = {}

    def bucket_exists(self, bucket):
        return True

    def put_object(self, bucket, name, data, size, content_type=None):
        self.objects[(bucket, name)] = data.read(size)

    def make_bucket(self, bucket):
        pass

    def fget_object(self, bucket, name, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(self.objects[(bucket, name)])

    def fput_object(self, bucket, name, path, content_type=None):
        self.objects[(bucket, name)] = Path(path).read_bytes()

    def remove_object(self, bucket, name):
        self.objects.pop((bucket, name))

    def presigned_get_object(self, bucket, name, expires=None, response_headers=None):
        extra = ''.join(f'&{key}={quote(value)}' for key, value in (response_headers or {}).items())
        return f'http://storage.test/{bucket}/{name}?X-Amz-Signature=fresh{extra}'


@pytest.fixture()
def storage(monkeypatch):
    fake = FakeStorage()
    monkeypatch.setattr(storage_service, '_client', fake)
    return fake


@pytest.fixture()
def app(tmp_path, storage):
    application = create_app('testing', {'SQLALCHEMY_DATABASE_URI': f'sqlite:///{tmp_path}/test.db'})
    with application.app_context():
        db.create_all()
    yield application


@pytest.fixture()
def client(app):
    return app.test_client()


def make_book(slug, ideas=3, **values):
    """Add a book with its own idea list; call inside an app context."""
    category = Categories.query.first() or Categories(
        name='روان‌شناسی', original_name='Psychology', slug='psychology', description='...', icon='<path/>'
    )
    author = Authors.query.first() or Authors(name='نویسنده', original_name='Writer', bio='<p>زندگی</p>')
    book = Books(
        title=values.pop('title', slug), original_title=slug, slug=slug, tagline='کوتاه', tagline_html='کوتاه',
        read_time=10, ideas=max(0, ideas - 1), type='book', has_audio=False, description='<p>شرح</p>',
        published_at=datetime(2024, 1, 1), authors=[author], categories=[category], **values,
    )
    db.session.add(book)
    db.session.flush()
    for order in range(ideas):
        db.session.add(Ideas(book_id=book.id, title=f'ایده {order}', text=f'<p>متن کامل ایده {order}</p>', order=order))
    db.session.commit()
    return book


@pytest.fixture()
def book(app):
    with app.app_context():
        return make_book('atomic').id


def sign_up(app, email='reader@example.com', admin=False):
    with app.app_context():
        AuthService().register(email, PASSWORD, '127.0.0.1', is_admin=admin)
    browser = app.test_client()
    browser.post('/user/login', data={'email': email, 'password': PASSWORD})
    return browser


@pytest.fixture()
def member(app):
    return sign_up(app)


@pytest.fixture()
def admin(app):
    return sign_up(app, 'boss@example.com', admin=True)


@pytest.fixture()
def reader(app, member):
    with app.app_context():
        return Users.query.filter_by(email='reader@example.com').one().id
