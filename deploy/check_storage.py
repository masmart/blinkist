"""Upload a small file and print its public link. Used by the automated tests."""
from io import BytesIO
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from werkzeug.datastructures import FileStorage  # noqa: E402

from app import create_app  # noqa: E402
from services.storage import storage_service  # noqa: E402

with create_app().app_context():
    upload = FileStorage(BytesIO(b'works'), filename='check.mp3', content_type='audio/mpeg')
    name = storage_service.upload(upload, 'audio', '127.0.0.1')
    print(storage_service.signed_url(storage_service.find(name)))
