from flask import Blueprint

from controllers.StartController import books_view, start_view

start_bp = Blueprint('start_bp', __name__)

start_bp.route('/', methods=['GET'], strict_slashes=False)(start_view)
start_bp.route('/books', methods=['GET'])(books_view)
