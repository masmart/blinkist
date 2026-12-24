from flask import Blueprint

from controllers.UploadController import media, upload_file_view


upload_bp = Blueprint('upload_bp', __name__)

upload_bp.route('/file', methods=['GET', 'POST'])(upload_file_view)
upload_bp.route('/media/<object_name>', methods=['GET'])(media)
