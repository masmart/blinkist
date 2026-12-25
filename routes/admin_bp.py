from flask import Blueprint

from controllers import AdminController as admin
from services.access import require_admin


admin_bp = Blueprint('admin_bp', __name__)
admin_bp.before_request(require_admin)

FORM = ['GET', 'POST']

admin_bp.route('/')(admin.dashboard_view)
admin_bp.route('/report')(admin.report_view)
admin_bp.route('/books')(admin.books_view)
admin_bp.route('/categories')(admin.categories_view)
admin_bp.route('/authors')(admin.authors_view)
admin_bp.route('/collections')(admin.collections_view)
admin_bp.route('/topics')(admin.topics_view)
admin_bp.route('/subscriptions')(admin.subscriptions_view)
admin_bp.route('/subscriptions/grant', methods=['POST'])(admin.subscription_grant_view)
admin_bp.route('/subscriptions/<int:subscription_id>/revoke', methods=['POST'])(admin.subscription_revoke_view)
admin_bp.route('/orders')(admin.orders_view)
admin_bp.route('/orders/<int:order_id>/check', methods=['POST'])(admin.order_check_view)

# The same view adds and edits: without an ``id`` it creates a new row.
for path, view in (
    ('/books', admin.book_edit_view),
    ('/books/idea', admin.idea_edit_view),
    ('/books/audio', admin.audio_edit_view),
    ('/categories', admin.category_edit_view),
    ('/authors', admin.author_edit_view),
    ('/collections', admin.collection_edit_view),
    ('/topics', admin.topic_edit_view),
    ('/plans', admin.plan_edit_view),
):
    admin_bp.route(f'{path}/edit', methods=FORM)(view)
    admin_bp.route(f'{path}/add', methods=FORM)(view)

admin_bp.route('/<kind>/<int:item_id>/delete', methods=['POST'])(admin.delete_view)
