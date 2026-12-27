from flask import Blueprint

from controllers.BookController import (
    book_view, bookmark, bookmark_view, finish_view, forget_view, highlight_add,
    highlight_remove, offline_view, position_view, progress_view, rating_view, reader_view,
)

book_bp = Blueprint('book_bp', __name__)

book_bp.route('/<book_slug>', methods=['GET'])(book_view)
book_bp.route('/<book_slug>/reader/<int:idea>', methods=['GET'])(reader_view)
book_bp.route('/<book_slug>/finish', methods=['POST'])(finish_view)
book_bp.route('/<book_slug>/offline', methods=['GET'])(offline_view)
book_bp.route('/<book_slug>/position', methods=['POST'])(position_view)
book_bp.route('/<book_slug>/progress', methods=['POST'])(progress_view)
book_bp.route('/<book_slug>/forget', methods=['POST'])(forget_view)
book_bp.route('/<book_slug>/rating', methods=['POST'])(rating_view)
book_bp.route('/<book_slug>/highlights', methods=['POST'])(highlight_add)
book_bp.route('/highlight/<int:highlight_id>/remove', methods=['POST'])(highlight_remove)
book_bp.route('/bookmark', methods=['GET', 'POST', 'DELETE'])(bookmark)
book_bp.route('/bookmark/<book_slug>/', methods=['POST'])(bookmark_view)
