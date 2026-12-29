"""Read from the database and the storage, and say where they are."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app  # noqa: E402
from config import db  # noqa: E402
from models.Book import Books  # noqa: E402
from services.storage import storage_service  # noqa: E402

app = create_app()
with app.app_context():
    print(f'Database at {db.engine.url.host}: {Books.query.count()} books')
    client = storage_service.client
    for bucket in client.list_buckets():
        first = next(iter(client.list_objects(bucket.name, recursive=True)), None)
        if first is not None:
            response = client.get_object(bucket.name, first.object_name)
            size = len(response.read())
            response.close()
            print(f"Files at {app.config['MINIO_ENDPOINT']}: read {size} bytes from {bucket.name}")
