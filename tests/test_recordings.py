"""Recordings that find their book by folder and file name."""
from config import db
from models.Book import Audios, Books
from services.books import book_service
from services.recordings import MAX_FILES
from tests.conftest import make_book
from tests.test_panel import M4A, m4a

CHECK, UPLOAD = '/admin/import/audio/check', '/admin/import/audio/upload'


def check(admin, *paths):
    return admin.post(CHECK, json={'paths': paths}).json['files']


def upload(admin, path, data=M4A, **more):
    return admin.post(UPLOAD, data={'path': path, 'file': m4a(path.rsplit('/', 1)[-1], data), **more})


def test_names_tell_the_book_and_the_idea(app, admin, book):
    with app.app_context():
        make_book('آرامش')
        titles = [idea.title for idea in book_service.ideas(book)]
    found = check(
        admin, 'all/atomic/0.m4a', 'atomic/01.mp3', 'Atomic/۲.wav', 'atomic/book.m4a', 'آرامش/1.m4a',
        'atomic/1.m4a', 'atomic/9.m4a', 'atomic/first.m4a', 'atomic/notes.txt', 'other/1.m4a', '1.m4a',
    )
    assert [row['part'] for row in found[:4]] == [*titles[:3], 'کل کتاب']
    assert not any(row['error'] or row['exists'] for row in found[:5]) and found[4]['book']
    assert all(row['error'] for row in found[5:])
    assert 'همین بخش' in found[5]['error'] and '«other»' in found[9]['error']


def test_a_recording_is_joined_to_its_idea(app, admin, book, storage):
    assert upload(admin, 'x/atomic/1.m4a').json == {'status': 'ok'}
    with app.app_context():
        audio = Audios.query.one()
        first = audio.file
        assert audio.idea.order == audio.order == 1 and db.session.get(Books, book).has_audio
    assert storage.objects[('audio', first)] == M4A
    assert check(admin, 'atomic/1.m4a')[0]['exists']
    assert upload(admin, 'atomic/1.m4a').status_code == 409
    assert upload(admin, 'atomic/1.m4a', replace='1').status_code == 200
    assert upload(admin, 'atomic/book.m4a').status_code == 200
    with app.app_context():
        assert [(row.order, row.idea_id is None) for row in Audios.query.order_by(Audios.id)] == [(1, False), (0, True)]
        assert Audios.query.order_by(Audios.id).first().file != first


def test_wrong_files_are_refused(admin, member, client, book, storage):
    assert upload(admin, 'atomic/2.m4a', b'not a sound at all').status_code == 400
    assert upload(admin, 'nothing/2.m4a').status_code == 400
    assert admin.post(UPLOAD, data={'path': 'atomic/2.m4a'}).status_code == 400
    assert not storage.objects
    for wrong in ({}, [], {'paths': 'x'}, {'paths': [1]}, {'paths': ['a/1.m4a'] * (MAX_FILES + 1)}):
        assert admin.post(CHECK, json=wrong).status_code == 400
    assert check(admin) == []
    assert admin.get('/admin/import/audio').status_code == 200 and '/admin/import/audio' in admin.get('/admin/import').text
    assert member.get('/admin/import/audio').status_code == member.post(CHECK, json={'paths': []}).status_code == 403
    assert client.post(UPLOAD).status_code in (302, 401, 403)
