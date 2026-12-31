"""Bring covers that live on other sites into our own storage."""
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from http.client import HTTPException
from io import BytesIO
from pathlib import PurePosixPath
import re
import time
import unicodedata
from urllib.request import Request, urlopen
from zipfile import ZipFile

from sqlalchemy import func, or_
from werkzeug.datastructures import FileStorage

from models.Book import Books
from models.Collection import Collections
from services.storage import IMAGE_EXTENSIONS, object_name_from, storage_service
from services.text import name_key
from services.unit_of_work import transaction

MAX_SIZE = 15 * 1024 * 1024
BATCH = 40
PAUSE = 2  # seconds before asking again
TYPES = {'jpg': 'image/jpeg', 'png': 'image/png', 'webp': 'image/webp'}


def _extension(data):
    """Tell the format from the file itself: a site may answer with a page instead."""
    if data.startswith(b'\xff\xd8\xff'):
        return 'jpg'
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'webp'
    return None


def _get(url, attempts=3, timeout=30):
    """Return ``(bytes, status, reason)``; without an answer the bytes are None."""
    status, reason = None, ''
    for attempt in range(attempts):
        if attempt:
            time.sleep(PAUSE * attempt)
        try:
            with urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=timeout) as answer:
                data = answer.read(MAX_SIZE + 1)
        except (OSError, HTTPException, ValueError) as error:  # URLError and timeouts are OSErrors
            status, reason = getattr(error, 'code', None), str(error)
            if status and status < 500 and status != 429:
                break  # Refused or missing: asking again will not help.
            continue
        if len(data) > MAX_SIZE:
            return None, 200, 'the file is too large'
        return data, 200, ''
    return None, status, reason


def download(url):
    """Return ``(bytes, extension, None)`` or ``(None, None, reason)``."""
    data, _, reason = _get(url)
    if data is None:
        return None, None, reason
    extension = _extension(data)
    return (data, extension, None) if extension else (None, None, 'the answer is not an image')


def _store(data, extension, bucket):
    return storage_service.upload(
        FileStorage(BytesIO(data), filename=f'cover.{extension}', content_type=TYPES[extension]),
        bucket, '127.0.0.1', IMAGE_EXTENSIONS,
    )


def outside_covers():
    """List ``(model, id, address)`` of every cover kept elsewhere, deleted rows too."""
    return [
        (model, key, value)
        for model in (Books, Collections)
        for key, value in model.query.with_entities(model.id, model.cover_image).order_by(model.id)
        # Older rows of our own hold a signed link; those are here already.
        if (value or '').startswith(('http://', 'https://')) and object_name_from(value) is None
    ]


def fetch_covers(bucket, limit=None, workers=8, report=lambda *_: None):
    """Copy the covers and point each row to its copy.

    Every row is saved on its own, so the work can stop at any moment and a
    later run goes on with what is left. A failed cover keeps its address.
    It gives up when not one cover of the first batch arrives.
    """
    rows = outside_covers()[:limit]
    failed = []
    with ThreadPoolExecutor(workers) as pool:
        for start in range(0, len(rows), BATCH):
            batch = rows[start:start + BATCH]
            for (model, key, url), (data, extension, reason) in zip(batch, pool.map(download, [row[2] for row in batch])):
                if data is None:
                    failed.append((f'{model.__tablename__} {key}', url, reason))
                    continue
                name = _store(data, extension, bucket)
                with transaction():
                    # Only if nobody chose another cover in the meantime.
                    model.query.filter_by(id=key, cover_image=url).update({'cover_image': name}, synchronize_session=False)
            done = start + len(batch)
            report(done, len(rows), len(failed))
            if len(failed) == done:
                # Nothing has come through: the other site is out of reach.
                return 0, failed
    return len(rows) - len(failed), failed


# Covers found by title ------------------------------------------------------
BLINKIST = 'https://www.blinkist.com/books/'


def _words(text):
    """Lower-case Latin words, the way Blinkist writes a title in an address."""
    text = unicodedata.normalize('NFKD', text or '')
    text = ''.join(letter for letter in text if not unicodedata.combining(letter))
    text = re.sub(r"['’‘`´]", '', text).replace('%', ' percent ')
    return re.findall(r'[a-z0-9]+', text.lower())


def addresses(title):
    """Likely pages of a book, best guess first: ``the-great-mental-models-en``."""
    guesses = []
    for part in (title, re.split(r'[:(–—]', title)[0]):
        for text in (part.replace('&', ' and '), part.replace('&', ' ')):
            words = _words(text)
            if words:
                guesses.append(BLINKIST + '-'.join(words) + '-en')
    return list(dict.fromkeys(guesses))


def read_page(html):
    """Return the title, the author and the cover a Blinkist book page names."""
    def find(pattern):
        found = re.search(pattern, html, re.IGNORECASE | re.DOTALL)
        return unescape(found.group(1)).strip() if found else ''

    heading = find(r'<title[^>]*>(.*?)</title>')
    title, _, author = heading.partition('|')
    title = re.split(r'\s*(?:\[Full Summary\]|Summary of Key Ideas)', title)[0]
    cover = ''
    for tag in re.findall(r'<meta\b[^>]*>', html, re.IGNORECASE):
        if re.search(r'(?:property|name)=["\']og:image["\']', tag, re.IGNORECASE):
            value = re.search(r'content=["\']([^"\']+)', tag, re.IGNORECASE)
            if value and '/images/books/' in value.group(1):
                cover = unescape(value.group(1))
                break
    for tag in [] if cover else re.findall(r'<img\b[^>]*>', html, re.IGNORECASE):
        # The page shows other books too; only the main one is called a summary.
        value = re.search(r'src=["\']([^"\']+/images/books/[^"\']+)', tag, re.IGNORECASE)
        if value and 'Book Summary' in tag:
            cover = unescape(value.group(1))
            break
    return title.strip(), re.sub(r'\s*-\s*Blinkist\s*$', '', author).strip(), cover


def _same_book(title, authors, page_title, page_author):
    """A wrong cover is worse than none, so the page must name the same book."""
    wanted, found = _words(title.replace('&', ' and ')), _words(page_title.replace('&', ' and '))
    short = _words(re.split(r'[:(–—]', title)[0].replace('&', ' and '))
    if not found or found not in (wanted, short):
        return False
    known = {word for word in _words(authors) if len(word) > 2}
    shared = known & set(_words(page_author))
    # Imported authors may have only a Persian name; then the full title decides.
    return bool(shared) if known and page_author else found == wanted


def find_cover(title, authors):
    """Return ``(bytes, extension, reason, reached)`` for a book known by its English title."""
    reason, reached = 'no page with this title', False
    for url in addresses(title):
        data, status, trouble = _get(url)
        reached = reached or data is not None or status in (404, 410)
        if data is None:
            if status not in (404, 410):
                if status in (401, 403):
                    trouble = f'the site refuses this server ({trouble})'
                return None, None, f'{url}: {trouble}', reached
            continue
        page_title, page_author, cover = read_page(data.decode('utf-8', 'replace'))
        if not _same_book(title, authors, page_title, page_author):
            reason = f'{url} is about "{page_title}" by {page_author or "?"}'
        elif not cover:
            reason = f'{url} shows no cover'
        else:
            image, extension, trouble = download(cover)
            return image, extension, trouble, reached
    return None, None, reason, reached


def find_missing_covers(bucket, limit=None, workers=4, report=lambda *_: None):
    """Give books without a cover the one on Blinkist's page of the same title."""
    books = [
        (book.id, book.original_title, ' '.join(author.original_name for author in book.authors))
        for book in Books.kept().filter(or_(Books.cover_image.is_(None), Books.cover_image == '')).order_by(Books.id)
        if addresses(book.original_title)
    ][:limit]
    failed, answered = [], False
    with ThreadPoolExecutor(workers) as pool:
        for start in range(0, len(books), BATCH):
            batch = books[start:start + BATCH]
            results = pool.map(lambda book: find_cover(book[1], book[2]), batch)
            for (key, title, _), (data, extension, reason, reached) in zip(batch, results):
                answered = answered or reached
                if data is None:
                    failed.append((f'books {key}', title, reason))
                    continue
                name = _store(data, extension, bucket)
                with transaction():
                    Books.query.filter(
                        Books.id == key, or_(Books.cover_image.is_(None), Books.cover_image == '')
                    ).update({'cover_image': name}, synchronize_session=False)
            report(start + len(batch), len(books), len(failed))
            if not answered:
                return 0, failed
    return len(books) - len(failed), failed


def _zip_name(entry):
    """Return the real name of a file in a zip; a Mac does not mark its names as UTF-8."""
    if entry.flag_bits & 0x800:
        return entry.filename
    try:
        return entry.filename.encode('cp437').decode('utf-8')
    except UnicodeError:
        return entry.filename


def zip_entries(files):
    """Yield ``(entry, path)`` of the real files in an open zip, without what a Mac adds."""
    for entry in files.infolist():
        path = PurePosixPath(_zip_name(entry))
        if not (entry.is_dir() or path.name.startswith('.') or '__MACOSX' in path.parts):
            yield entry, path


def picture_type(files, entry):
    """Tell the format of a picture in a zip; None when it cannot be a cover."""
    if entry.file_size > MAX_SIZE:
        return None
    with files.open(entry) as data:
        return _extension(data.read(16))


def store_picture(files, entry, bucket):
    """Send one picture of a zip to the storage and return its name there."""
    data = files.read(entry)
    return _store(data, _extension(data), bucket)


def attach_covers(archive, bucket, limit=None, replace=False, report=lambda *_: None):
    """Give each book the picture in ``archive`` that is named after its address.

    Books that have a cover keep it unless ``replace`` is set, so a later run
    goes on with what is left. Return the number saved, the number of books
    that already had a cover and the failures as ``(file name, reason)``.
    """
    books = {
        name_key(slug): (key, cover or '')
        for key, slug, cover in Books.kept().with_entities(Books.id, Books.slug, Books.cover_image)
    }
    saved, had, failed = 0, 0, []
    with ZipFile(archive) as files:
        pictures = []
        for entry, path in zip_entries(files):
            key, cover = books.get(name_key(path.stem), (None, ''))
            if key is None:
                failed.append((path.name, 'no book has this address'))
            elif cover and not replace:
                had += 1
            else:
                pictures.append((entry, path.name, key, cover))
        pictures = pictures[:limit]
        for done, (entry, name, key, cover) in enumerate(pictures, start=1):
            data = files.read(entry) if entry.file_size <= MAX_SIZE else b''
            extension = _extension(data)
            if extension is None:
                failed.append((name, 'not a JPG, PNG or WebP picture of at most 15 MB'))
            else:
                stored = _store(data, extension, bucket)
                with transaction():
                    # Only if nobody chose another cover in the meantime.
                    saved += Books.query.filter(
                        Books.id == key, func.coalesce(Books.cover_image, '') == cover
                    ).update({'cover_image': stored}, synchronize_session=False)
            if done % 100 == 0 or done == len(pictures):
                report(done, len(pictures))
    return saved, had, failed
