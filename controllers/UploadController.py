from flask import abort, current_app, jsonify, redirect, render_template, request
from flask_login import current_user

from config import login_manager
from services.access import require_admin
from services.storage import AUDIO_EXTENSIONS, storage_service
from services.subscriptions import subscription_service
from services.storage_errors import StorageFailure


def upload_file_view():
    denied = require_admin()
    if denied is not None:
        return denied
    object_name = None
    if request.method == 'POST':
        uploaded_file = request.files.get('file')
        if not uploaded_file:
            abort(400)
        try:
            object_name = storage_service.upload(
                uploaded_file, current_app.config['MINIO_AUDIO_BUCKET'], request.remote_addr, AUDIO_EXTENSIONS
            )
        except ValueError as error:
            abort(400, description=str(error))
    return render_template('views/upload/file.html', object_name=object_name)


def media(object_name):
    """Redirect to a fresh signed link. Full audio follows its book's access."""
    stored = storage_service.find(object_name)
    if stored is None:
        abort(404)
    if (
        stored.bucket == current_app.config['MINIO_AUDIO_BUCKET']
        and not storage_service.is_sample(object_name)
    ):
        if not current_user.is_authenticated:
            return login_manager.unauthorized()
        if not subscription_service.can_read(current_user, storage_service.audio_book_id(object_name)):
            abort(403)
    try:
        response = redirect(storage_service.signed_url(stored))
    except StorageFailure as error:
        return jsonify(message=str(error), request_id=error.report['id']), 503
    response.headers['Cache-Control'] = 'private, max-age=3600'
    return response
