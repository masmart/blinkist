from datetime import timedelta
import os
from pathlib import Path
import re
from urllib.parse import parse_qs, unquote, urlsplit
import uuid

from flask import current_app, url_for
from minio import Minio
from sqlalchemy import or_
from werkzeug.utils import secure_filename

from models.Book import Audios
from models.Object import Objects
from services.unit_of_work import transaction
from services.storage_errors import storage_operation

IMAGE_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp'}
AUDIO_EXTENSIONS = {'mp3', 'm4a', 'wav'}
# Browsers disagree on these: some call an M4A file video, or nothing at all.
AUDIO_TYPES = {'mp3': 'audio/mpeg', 'm4a': 'audio/mp4', 'wav': 'audio/wav'}
# For the file chooser. Phones go by the type, computers by the name.
AUDIO_ACCEPT = '.m4a,.mp3,.wav,audio/mp4,audio/x-m4a,audio/mpeg,audio/wav'
URL_LIFETIME = timedelta(hours=6)
_OBJECT_NAME = re.compile(r'^[\w-]+\.\w+$')


def object_name_from(value):
    """Return the stored object name behind a database value, if there is one.

    Older rows hold a presigned URL, which expires after seven days. The object
    name is still its last path segment, so those rows keep working.
    """
    if not value:
        return None
    if _OBJECT_NAME.match(value):
        return value
    parts = urlsplit(value)
    if 'X-Amz-Signature' in parse_qs(parts.query):
        name = unquote(parts.path.rsplit('/', 1)[-1])
        return name if _OBJECT_NAME.match(name) else None
    return None


def media_url(value):
    """Turn a stored file reference into a link that never expires."""
    name = object_name_from(value)
    if name:
        return url_for('upload_bp.media', object_name=name)
    return value or ''


def cover_url(value):
    return media_url(value) or url_for('static', filename='images/cover-placeholder.svg')


class StorageService:
    allowed_extensions = IMAGE_EXTENSIONS | AUDIO_EXTENSIONS

    def __init__(self, client=None):
        self._client = client

    @property
    def client(self):
        if self._client is None:
            self._client = Minio(
                current_app.config['MINIO_ENDPOINT'],
                access_key=current_app.config['MINIO_ACCESS_KEY'],
                secret_key=current_app.config['MINIO_SECRET_KEY'],
                secure=current_app.config['MINIO_SECURE'],
            )
        return self._client

    def ensure_bucket(self, bucket):
        if not self.client.bucket_exists(bucket):
            self.client.make_bucket(bucket)

    @staticmethod
    def check(uploaded_file, extensions):
        """Return the file extension, or raise ValueError when not allowed."""
        name = uploaded_file.filename or ''
        extension = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
        if extension not in extensions:
            raise ValueError('فرمت فایل پشتیبانی نمی‌شود. فرمت‌های مجاز: ' + '، '.join(sorted(extensions)))
        if extension == 'm4a':
            head = uploaded_file.stream.read(12)
            uploaded_file.stream.seek(0)
            if head[4:8] != b'ftyp':
                raise ValueError('این فایل M4A واقعی نیست. شاید فقط پسوندش عوض شده باشد؛ دوباره با فرمت M4A خروجی بگیرید.')
        return extension

    def upload(self, uploaded_file, bucket, client_ip, extensions=None):
        """Store the file and return its object name."""
        extension = self.check(uploaded_file, extensions or self.allowed_extensions)
        object_name = f'{uuid.uuid4()}.{extension}'
        uploaded_file.seek(0, os.SEEK_END)
        size = uploaded_file.tell()
        uploaded_file.seek(0)
        content_type = AUDIO_TYPES.get(extension) or uploaded_file.content_type or 'application/octet-stream'
        with storage_operation('upload_bucket'):
            self.ensure_bucket(bucket)
        with storage_operation('upload_write'):
            self.client.put_object(bucket, object_name, uploaded_file, size, content_type=content_type)
        stored = Objects(
            name=(secure_filename(uploaded_file.filename) or object_name)[:255],
            object_name=object_name,
            bucket=bucket,
            type=content_type[:255],
            creator_ip=client_ip,
            updater_ip=client_ip,
        )
        try:
            with transaction() as session:
                session.add(stored)
        except Exception:
            self.client.remove_object(bucket, object_name)
            raise
        return object_name

    def find(self, object_name):
        return Objects.active().filter_by(object_name=object_name).first()

    def backup(self, folder):
        """Copy every stored file that ``folder`` lacks; files never change."""
        copied = 0
        for stored in Objects.active().order_by(Objects.id):
            target = Path(folder) / stored.bucket / stored.object_name
            if not target.exists():
                # fget_object writes under another name until it is complete.
                self.client.fget_object(stored.bucket, stored.object_name, str(target))
                copied += 1
        return copied

    def restore(self, folder):
        """Put files from a backup back into the storage."""
        restored = 0
        for stored in Objects.active().order_by(Objects.id):
            source = Path(folder) / stored.bucket / stored.object_name
            if source.exists():
                self.ensure_bucket(stored.bucket)
                self.client.fput_object(stored.bucket, stored.object_name, str(source), content_type=stored.type)
                restored += 1
        return restored

    def signed_url(self, stored, save_as=None):
        """Link to the file itself; ``save_as`` makes the browser save it under that name."""
        client = self.client
        if current_app.config['MINIO_PUBLIC_ENDPOINT'] and isinstance(client, Minio):
            # The signature covers the host name, so sign for the public one.
            # Naming the region keeps this from calling the server.
            client = Minio(
                current_app.config['MINIO_PUBLIC_ENDPOINT'],
                access_key=current_app.config['MINIO_ACCESS_KEY'],
                secret_key=current_app.config['MINIO_SECRET_KEY'],
                secure=current_app.config['MINIO_PUBLIC_SECURE'],
                region=current_app.config['MINIO_REGION'],
            )
        with storage_operation('download_link'):
            return client.presigned_get_object(
                stored.bucket, stored.object_name, expires=URL_LIFETIME,
                response_headers={
                    'response-content-disposition': f'attachment; filename="{save_as}"',
                    'response-content-type': stored.type,
                } if save_as else None,
            )

    @staticmethod
    def audio_book_id(object_name):
        """The book a full recording belongs to, if it is attached to one."""
        audio = Audios.active().filter(or_(
            Audios.file == object_name, Audios.file.contains(f'/{object_name}?', autoescape=True),
        )).first()
        return audio.book_id if audio else None

    @staticmethod
    def is_sample(object_name):
        """Samples are public; older rows hold the name inside a URL."""
        return Audios.active().filter(or_(
            Audios.sample_file == object_name,
            Audios.sample_file.contains(f'/{object_name}?', autoescape=True),
        )).first() is not None


storage_service = StorageService()
