"""Safe storage diagnostics: never include credentials or signed URLs."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import time
import uuid

from flask import current_app


def failure_details(error):
    chain, seen = [], set()
    current = error
    while current is not None and id(current) not in seen and len(chain) < 8:
        seen.add(id(current))
        chain.append(type(current).__name__)
        current = getattr(current, 'reason', None) or current.__cause__ or current.__context__
        if not isinstance(current, BaseException):
            break
    # Exception messages may contain access keys, URLs and signatures. Keep only
    # typed codes needed to correlate with the storage/proxy logs.
    code = getattr(error, 'code', None)
    return {'types': chain, 'code': str(code)[:80] if isinstance(code, (str, int)) else None}


class StorageFailure(RuntimeError):
    def __init__(self, report):
        self.report = report
        super().__init__('فایل‌سرور پاسخ معتبر نداد. شناسهٔ پیگیری: ' + report['id'])


@contextmanager
def storage_operation(stage):
    started = time.monotonic()
    try:
        yield
    except Exception as error:
        report = {
            'id': uuid.uuid4().hex[:12], 'time': datetime.now(timezone.utc).isoformat(),
            'stage': stage, 'elapsed_ms': round((time.monotonic() - started) * 1000),
            **failure_details(error),
        }
        current_app.logger.error('storage_failure %s', json.dumps(report))
        raise StorageFailure(report) from error
