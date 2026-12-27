"""Bring covers that live on other sites into our own storage."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from urllib.request import Request, urlopen

from werkzeug.datastructures import FileStorage

from models.Book import Books
from models.Collection import Collections
from services.storage import IMAGE_EXTENSIONS, object_name_from, storage_service
from services.unit_of_work import transaction

MAX_SIZE = 15 * 1024 * 1024
BATCH = 40


def _extension(data):
    """Tell the format from the file itself: a site may answer with a page instead."""
    if data.startswith(b'\xff\xd8\xff'):
        return 'jpg'
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'webp'
    return None


def download(url, attempts=3, timeout=30):
    """Return ``(bytes, extension, None)`` or ``(None, None, reason)``."""
    reason = ''
    for _ in range(attempts):
        try:
            with urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=timeout) as answer:
                data = answer.read(MAX_SIZE + 1)
        except (OSError, ValueError) as error:  # URLError and timeouts are OSErrors
            reason = str(error)
            if getattr(error, 'code', 500) < 500:
                break  # Refused or missing: asking again will not help.
            continue
        if len(data) > MAX_SIZE:
            return None, None, 'the file is too large'
        extension = _extension(data)
        return (data, extension, None) if extension else (None, None, 'the answer is not an image')
    return None, None, reason or 'no answer'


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
                name = storage_service.upload(
                    FileStorage(BytesIO(data), filename=f'cover.{extension}', content_type={
                        'jpg': 'image/jpeg', 'png': 'image/png', 'webp': 'image/webp',
                    }[extension]), bucket, '127.0.0.1', IMAGE_EXTENSIONS,
                )
                with transaction():
                    # Only if nobody chose another cover in the meantime.
                    model.query.filter_by(id=key, cover_image=url).update({'cover_image': name}, synchronize_session=False)
            done = start + len(batch)
            report(done, len(rows), len(failed))
            if len(failed) == done:
                # Nothing has come through: the other site is out of reach.
                return 0, failed
    return len(rows) - len(failed), failed
