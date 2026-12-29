"""Correlate unexpected import errors without logging SQL values or credentials."""
from datetime import datetime, timezone
from functools import wraps
import json
from pathlib import PurePath
import time
import traceback
import uuid

from flask import current_app, g, jsonify
from werkzeug.exceptions import HTTPException

from config import db
from services.storage_errors import failure_details

DATABASE_ERRORS = {
    '22001': 'value_too_long', '23505': 'duplicate_value', '23503': 'foreign_key',
    '23502': 'missing_required_value', '40P01': 'deadlock', '40001': 'serialization_failure',
    '08006': 'database_connection_failure', '53300': 'database_connection_limit',
}


def report_failure(error, elapsed_ms):
    original = getattr(error, 'orig', None)
    sqlstate = getattr(original, 'pgcode', None) or getattr(original, 'sqlstate', None)
    if not isinstance(sqlstate, str) or len(sqlstate) != 5 or not sqlstate.isalnum():
        sqlstate = None
    def identifier(name):
        value = getattr(getattr(original, 'diag', None), name, None)
        return value if isinstance(value, str) and len(value) <= 128 and value.replace('_', '').isalnum() else None
    frames = traceback.extract_tb(error.__traceback__)[-15:]
    return {
        'id': uuid.uuid4().hex[:12], 'time': datetime.now(timezone.utc).isoformat(),
        'stage': getattr(g, 'audio_import_stage', 'request'), 'elapsed_ms': elapsed_ms,
        'path': getattr(g, 'audio_import_path', ''),
        'book_id': getattr(g, 'audio_import_book_id', None),
        'idea_id': getattr(g, 'audio_import_idea_id', None),
        **failure_details(error),
        'sqlstate': sqlstate, 'database_error': DATABASE_ERRORS.get(sqlstate),
        'database_constraint': identifier('constraint_name'), 'database_column': identifier('column_name'),
        'frames': [{'file': PurePath(frame.filename).name, 'line': frame.lineno, 'function': frame.name} for frame in frames],
    }


def trace_audio_import(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        started = time.monotonic()
        g.audio_import_stage = 'request'
        try:
            return view(*args, **kwargs)
        except HTTPException:
            raise
        except Exception as error:
            report = report_failure(error, round((time.monotonic() - started) * 1000))
            # Do not log the exception string/locals: SQLAlchemy errors include
            # SQL parameters and SDK exceptions can contain signed URLs.
            current_app.logger.error('audio_import_failure %s', json.dumps(report, ensure_ascii=False))
            try:
                db.session.rollback()
            except Exception:
                db.session.remove()
            response = jsonify(
                message='آپلود این فایل انجام نشد. شناسهٔ پیگیری: ' + report['id'],
                diagnostic=report,
            )
            response.status_code = 500
            response.headers['X-Request-ID'] = report['id']
            response.headers['Cache-Control'] = 'no-store'
            return response
    return wrapped
