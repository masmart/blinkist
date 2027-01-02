from config import db
from models.Book import Audios, Books, Ideas
from tests.conftest import make_book


def test_books_without_ideas_and_sound_become_drafts(app, client, member, admin):
    with app.app_context():
        make_book('read')
        heard, gone, _ = make_book('heard', ideas=0), make_book('gone', ideas=1), make_book('empty', ideas=0)
        db.session.add(Audios(book_id=heard.id, file='a.mp3', order=0))
        # The figures of an old row say nothing about what is really there.
        gone.ideas, gone.has_audio = 7, True
        Ideas.query.filter_by(book_id=gone.id).one().soft_delete()
        db.session.commit()
    assert '۲ کتاب در سایت هست که نه ایده دارد نه صدا' in admin.get('/admin/books').text
    page = admin.get('/admin/books?empty=1').text
    assert 'gone' in page and 'empty' in page and 'heard' not in page
    assert member.post('/admin/books/hide-empty').status_code == 403
    assert '۲ کتاب بدون ایده و صدا' in admin.post('/admin/books/hide-empty', follow_redirects=True).text
    with app.app_context():
        assert {book.slug for book in Books.active()} == {'read', 'heard'}
    assert client.get('/book/empty').status_code == 404
    assert 'نه ایده دارد نه صدا' not in admin.get('/admin/books').text
    # Publishing all drafts does not bring them back until they have something.
    admin.post('/admin/books/publish')
    with app.app_context():
        assert Books.query.filter_by(slug='empty').one().is_draft
        db.session.add(Ideas(book_id=Books.query.filter_by(slug='empty').one().id, title='x', text='x', order=1))
        db.session.commit()
    admin.post('/admin/books/publish')
    with app.app_context():
        assert not Books.query.filter_by(slug='empty').one().is_draft
