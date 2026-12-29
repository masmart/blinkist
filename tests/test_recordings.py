"""Recordings that find their book by folder and file name."""
from datetime import datetime

from config import db
from models.Author import Authors
from models.Book import Audios, Books, Ideas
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


def test_original_blinks_folder_and_truncated_titles(app, admin):
    title = 'The first habit helps people build a better life through consistent practice every single day'
    with app.app_context():
        book = make_book('زندگی', ideas=0, title='زندگی بهتر')
        book.original_title = 'Better Life!'
        db.session.add_all([
            Ideas(book_id=book.id, order=0, title='پیش‌گفتار', text='متن'),
            Ideas(book_id=book.id, order=1, title=title, text='متن'),
        ])
        db.session.commit()
    folder = 'Blinks/Someone - BETTER LIFE'
    found = check(admin, f'{folder}/00 - Introduction.m4a', f'{folder}/01 - {title[:70]}.m4a')
    assert [row['part'] for row in found] == ['پیش‌گفتار', title]
    assert all(not row['error'] and row['match_token'] for row in found)
    assert check(admin, 'زندگی بهتر/1.m4a')[0]['part'] == title
    assert check(admin, 'Better Life/1.m4a')[0]['part'] == title


def test_title_can_find_a_blink_without_or_with_a_different_number(app, admin, book):
    with app.app_context():
        idea = Ideas.active().filter_by(book_id=book, order=2).one()
        idea.title = 'A distinctive title for the final blink'
        db.session.commit()
    for name in ('A distinctive title for the final blink', '01 - A distinctive title for the final blink'):
        found = check(admin, f'atomic/{name}.m4a')[0]
        assert not found['error'] and found['part'] == 'A distinctive title for the final blink'
    assert check(admin, 'atomic/02 - A completely different English title.m4a')[0]['error']


def test_full_book_recordings_keep_the_original_filename(app, admin, book):
    with app.app_context():
        db.session.get(Books, book).original_title = 'Atomic Habits'
        db.session.commit()
    path = 'Blinks/James Clear - Atomic Habits/01 - Atomic Habits.m4a'
    found = check(admin, path)[0]
    assert found['part'] == 'کل کتاب' and not found['error']
    assert upload(admin, path, match_token=found['match_token']).status_code == 200
    with app.app_context():
        assert Audios.query.one().idea_id is None


def test_a_blink_with_the_book_title_is_not_mistaken_for_the_whole_book(app, admin, book):
    with app.app_context():
        Ideas.active().filter_by(book_id=book, order=2).one().title = 'atomic'
        db.session.commit()
    found = check(admin, 'atomic/02 - atomic.m4a')[0]
    assert not found['error'] and found['part'] == 'atomic'
    assert upload(admin, 'atomic/02 - atomic.m4a', match_token=found['match_token']).status_code == 200
    with app.app_context():
        assert Audios.query.one().idea.order == 2


def test_duplicate_book_titles_use_the_author_and_never_choose_arbitrarily(app, admin):
    with app.app_context():
        for slug, author in (('one', 'First Writer'), ('two', 'Second Writer')):
            book = make_book(slug, title='عنوان مشترک')
            book.original_title = 'Shared Title'
            book.authors = [Authors(name=author, original_name=author, bio='')]
            db.session.commit()
    assert check(admin, 'Shared Title/1.m4a')[0]['error']
    assert check(admin, 'Unknown Writer - Shared Title/1.m4a')[0]['error']
    found = check(admin, 'Blinks/Second Writer - Shared Title/1.m4a')[0]
    assert not found['error']
    assert upload(admin, 'Blinks/Second Writer - Shared Title/1.m4a', match_token=found['match_token']).status_code == 200
    with app.app_context():
        assert Audios.query.one().book_id == Books.query.filter_by(slug='two').one().id


def test_checked_match_is_bound_to_path_and_revalidates_current_destination(app, admin, book, monkeypatch):
    path = 'atomic/1.m4a'
    found = check(admin, path)[0]
    token = found['match_token']
    assert upload(admin, path, match_token=token + 'broken').status_code == 400
    assert upload(admin, 'atomic/2.m4a', match_token=token).status_code == 400
    # Uploads use the checked destination instead of scanning all books for every file.
    monkeypatch.setattr('services.recordings.match', lambda paths: (_ for _ in ()).throw(AssertionError('rescan')))
    assert upload(admin, path, match_token=token).status_code == 200
    assert upload(admin, path, match_token=token).status_code == 409
    with app.app_context():
        Ideas.active().filter_by(book_id=book, order=1).one().deleted_at = datetime.utcnow()
        db.session.commit()
    assert upload(admin, path, match_token=token, replace='1').status_code == 400


def test_legacy_recordings_are_detected_without_new_upload_metadata(app, admin, book, storage):
    with app.app_context():
        idea = Ideas.active().filter_by(book_id=book, order=1).one()
        db.session.add(Audios(book_id=book, idea_id=idea.id, order=1, file='legacy-file.mp3'))
        db.session.add(Audios(book_id=book, idea_id=None, order=0, file='older-whole-book.m4a'))
        db.session.commit()
    found = check(admin, 'Blinks/Original Author - atomic/01.m4a', 'atomic/book.m4a', 'atomic/2.m4a')
    assert [row['exists'] for row in found] == [True, True, False]
    assert all(not row['error'] for row in found)
    assert upload(admin, found[0]['path'], match_token=found[0]['match_token']).status_code == 409
    assert not storage.objects
    with app.app_context():
        assert Audios.query.count() == 2
