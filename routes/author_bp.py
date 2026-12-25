from flask import Blueprint

from controllers.AuthorController import index, show

author_bp = Blueprint('author_bp', __name__)

author_bp.route('/', methods=['GET'])(index)
author_bp.route('/<int:author_id>', methods=['GET'])(show)
