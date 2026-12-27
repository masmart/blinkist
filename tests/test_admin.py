from io import BytesIO

from config import db
from models.Author import Authors
from models.Book import Audios, Books, Ideas
from models.Category import Categories
from models.Collection import Collections
from models.Object import Objects
from tests.conftest import make_book


def book_form(**changes):
    form = {
        'book-title': 'کتاب تازه', 'book-original-title': 'New', 'tagline': 'کوتاه', 'read-time': '12',
        'book-description': '<p>شرح</p>', 'author': '1', 'book-category': '1',
    }
    form.update(changes)
    return form


def cover(name='cover.png'):
    return {'book-cover-file': (BytesIO(b'image'), name)}


def test_every_admin_page_renders(admin, book):
    for path in ('/', '/report', '/books', '/books?q=atomic', '/authors', '/categories', '/collections', '/topics',
                 '/books/add', '/books/edit?id=1', '/books/idea/add?book_id=1', '/books/idea/edit?book_id=1&id=1',
                 '/books/audio/add?book_id=1', '/categories/add', '/categories/edit?id=1', '/authors/add',
                 '/authors/edit?id=1', '/collections/add', '/topics/add'):
        assert admin.get('/admin' + path).status_code == 200, path
    assert admin.get('/admin/books/edit?id=99').status_code == 404


def test_incomplete_forms_keep_what_was_typed(admin, book):
    response = admin.post('/admin/books/add', data=book_form(tagline='', author=['1', '99']))
    assert response.status_code == 400
    assert 'کتاب تازه' in response.text and 'data-title="نویسنده"' in response.text and 'دیگر وجود ندارد' in response.text
    for path in ('/books/idea/add?book_id=1', '/books/audio/add?book_id=1', '/categories/add', '/authors/add',
                 '/collections/add', '/topics/add', '/books/edit?id=1'):
        assert admin.post('/admin' + path, data={}).status_code == 400, path


def test_new_book_stores_a_file_name_not_an_expiring_link(app, admin, client, book):
    for _ in range(2):
        assert admin.post('/admin/books/add', data=book_form(**cover())).status_code == 302
    with app.app_context():
        first, second = Books.query.filter_by(title='کتاب تازه').order_by(Books.id)
        assert first.slug != second.slug
        name = first.cover_image
        assert 'http' not in name
    assert f'/upload/media/{name}' in client.get('/').text
    assert client.get(f'/upload/media/{name}').headers['Location'].endswith('X-Amz-Signature=fresh')


def test_imported_relative_buy_link_is_hidden_and_does_not_block_editing(app, admin, client, book):
    with app.app_context():
        db.session.get(Books, book).purchase_url = '/en/books/atomic/purchase'
        db.session.commit()
    assert '/en/books/' not in client.get('/book/atomic').text
    assert '/en/books/' not in admin.get('/admin/books/edit?id=1').text
    assert admin.post('/admin/books/edit?id=1', data=book_form(**{'purchase-url': 'javascript:x'})).status_code == 400
    assert admin.post('/admin/books/edit?id=1', data=book_form()).status_code == 302


def test_a_book_has_several_authors_and_categories_in_order(app, admin, book):
    with app.app_context():
        db.session.add(Authors(name='دوم', original_name='Second', bio='.'))
        db.session.add(Categories(name='کار', original_name='Business', slug='business', description='.'))
        db.session.commit()
    for authors, main, more in (('12', 1, 2), ('21', 2, 1), ('2', 2, [])):
        admin.post('/admin/books/edit?id=1', data=book_form(
            author=list(authors), **{'book-category': main, 'more-category': more}
        ))
        with app.app_context():
            item = db.session.get(Books, book)
            assert ''.join(str(author.id) for author in item.authors) == authors
            assert item.primary_category.id == main and len(item.categories) == (2 if more else 1)


def test_links_saved_by_the_old_version_still_open(app, client, book):
    with app.app_context():
        db.session.add(Objects(name='a', object_name='abc-1.png', bucket='cover', type='image/png', creator_ip='x', updater_ip='x'))
        db.session.get(Books, book).cover_image = 'http://127.0.0.1:9000/cover/abc-1.png?X-Amz-Expires=604800&X-Amz-Signature=old'
        db.session.commit()
    assert '/upload/media/abc-1.png' in client.get('/').text
    assert client.get('/upload/media/abc-1.png').status_code == 302


def test_audio_can_be_added_edited_and_deleted(app, admin, client, member, book):
    with app.app_context():
        ideas = [item.id for item in Ideas.query.order_by(Ideas.order)]
    files = {'audio-file': (BytesIO(b'full'), 'a.mp3'), 'audio-sample-file': (BytesIO(b'part'), 'b.mp3')}
    admin.post('/admin/books/audio/add?book_id=1', data={'idea-id': ideas[0], **files})
    admin.post('/admin/books/audio/edit?book_id=1&id=1', data={'idea-id': ideas[1]})
    with app.app_context():
        audio = Audios.query.one()
        full, sample = audio.file, audio.sample_file
        assert (audio.idea_id, audio.order) == (ideas[1], 1)
        assert db.session.get(Books, book).has_audio
    assert full in member.get('/book/atomic/reader/1').text
    assert member.get(f'/upload/media/{full}').headers['Location'].startswith('http://storage.test')
    assert client.get(f'/upload/media/{full}').headers['Location'].startswith('/user/login')
    assert client.get(f'/upload/media/{sample}').headers['Location'].startswith('http://storage.test')
    admin.post('/admin/audio/1/delete')
    with app.app_context():
        assert not db.session.get(Books, book).has_audio


def test_ideas_keep_the_book_count_current(app, admin, book):
    admin.post('/admin/books/idea/add?book_id=1', data={'idea-title': 'تازه', 'idea-text': '<p>متن</p>'})
    with app.app_context():
        assert db.session.get(Books, book).ideas == 3
        assert Ideas.query.filter_by(title='تازه').one().order == 3
    admin.post('/admin/idea/1/delete')
    admin.post('/admin/idea/2/delete')
    with app.app_context():
        assert db.session.get(Books, book).ideas == 2


def test_author_in_use_cannot_be_deleted(app, admin, book):
    admin.post('/admin/author/1/delete')
    with app.app_context():
        assert db.session.get(Authors, 1).deleted_at is None
    admin.post('/admin/book/1/delete')
    admin.post('/admin/author/1/delete')
    with app.app_context():
        assert db.session.get(Authors, 1).deleted_at is not None


def test_collections_and_topics(app, admin, client, book):
    with app.app_context():
        make_book('second')
    form = {
        'name': 'برگزیده', 'original-name': 'Picks', 'tagline': 'کوتاه', 'description': 'شرح', 'curator': 'تیم',
        'category': 1, 'book': [2, 1, 99],
    }
    image = lambda: {'cover-file': (BytesIO(b'x'), 'c.png')}
    assert admin.post('/admin/collections/add', data={**form, **image()}).status_code == 400
    form['book'] = [2, 1]
    assert admin.post('/admin/collections/add', data={**form, **image()}).status_code == 302
    with app.app_context():
        slug = Collections.query.one().slug
    page = client.get(f'/collection/{slug}').text
    assert -1 < page.index('/book/second') < page.index('/book/atomic')
    admin.post('/admin/topics/add', data={'name': 'عادت', 'category': 1, 'book': 1})
    assert '/book/atomic' in client.get('/topic/1').text
    assert admin.get('/admin/collections/edit?id=1').status_code == admin.get('/admin/topics/edit?id=1').status_code == 200
