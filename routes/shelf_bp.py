from flask import Blueprint

from controllers import ShelfController as shelf

shelf_bp = Blueprint('shelf_bp', __name__)

shelf_bp.route('/', methods=['GET', 'POST'])(shelf.index_view)
shelf_bp.route('/<int:shelf_id>', methods=['GET', 'POST'])(shelf.show_view)
shelf_bp.route('/pick/<book_slug>', methods=['GET', 'POST'])(shelf.pick_view)
shelf_bp.route('/shared/<token>')(shelf.shared_view)
