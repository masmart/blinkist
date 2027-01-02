from flask import Blueprint

from controllers import AdminController as admin, AdminExtrasController as extras, AdminSiteController as site
from services.access import require_admin


admin_bp = Blueprint('admin_bp', __name__)
admin_bp.before_request(require_admin)

FORM = ['GET', 'POST']

admin_bp.route('/')(admin.dashboard_view)
admin_bp.route('/report')(admin.report_view)
admin_bp.route('/books')(admin.books_view)
admin_bp.route('/books/hide-empty', methods=['POST'])(admin.books_hide_empty_view)
admin_bp.route('/books/publish', methods=['POST'])(admin.books_publish_view)
admin_bp.route('/categories')(admin.categories_view)
admin_bp.route('/authors')(admin.authors_view)
admin_bp.route('/collections')(admin.collections_view)
admin_bp.route('/collections/import', methods=['GET', 'POST'])(admin.collections_bulk_view)
admin_bp.route('/collections/import/pictures', methods=['POST'])(admin.collections_pictures_view)
admin_bp.route('/collections/import/template')(admin.collections_template_view)
admin_bp.route('/topics')(admin.topics_view)
admin_bp.route('/subscriptions')(admin.subscriptions_view)
admin_bp.route('/subscriptions/grant', methods=['POST'])(admin.subscription_grant_view)
admin_bp.route('/subscriptions/<int:subscription_id>/revoke', methods=['POST'])(admin.subscription_revoke_view)
admin_bp.route('/coupons/add', methods=['POST'])(admin.coupon_add_view)
admin_bp.route('/import', methods=FORM)(admin.import_view)
admin_bp.route('/import/update', methods=['POST'])(admin.update_books_view)
admin_bp.route('/import/template')(admin.import_template_view)
admin_bp.route('/import/export')(admin.export_details_view)
admin_bp.route('/import/audio')(admin.import_audio_view)
admin_bp.route('/import/audio/check', methods=['POST'])(admin.import_audio_check_view)
admin_bp.route('/import/audio/upload', methods=['POST'])(admin.import_audio_upload_view)
admin_bp.route('/import/audio/diagnostics', methods=['POST'])(admin.storage_diagnostics_view)
admin_bp.route('/pages/<slug>', methods=FORM)(admin.site_page_view)
admin_bp.route('/messages')(admin.messages_view)
admin_bp.route('/messages/<int:message_id>/done', methods=['POST'])(admin.message_done_view)
admin_bp.route('/orders')(admin.orders_view)
admin_bp.route('/orders/<int:order_id>/check', methods=['POST'])(admin.order_check_view)

admin_bp.route('/ideas/<int:idea_id>/move', methods=['POST'])(admin.idea_move_view)
admin_bp.route('/trash')(admin.trash_view)
admin_bp.route('/pick/<kind>')(site.pick_view)
admin_bp.route('/daily', methods=FORM)(site.daily_view)
admin_bp.route('/users')(site.users_view)
admin_bp.route('/users/<int:user_id>', methods=FORM)(site.user_view)
admin_bp.route('/shelves')(site.shelves_view)
admin_bp.route('/shelves/<int:shelf_id>/close', methods=['POST'])(site.shelf_close_view)
admin_bp.route('/settings', methods=FORM)(site.settings_view)
admin_bp.route('/settings/android', methods=['POST'])(site.android_view)

admin_bp.route('/masterclasses')(extras.masterclasses_view)
admin_bp.route('/infographics')(extras.infographics_view)
admin_bp.route('/infographics/import', methods=['GET', 'POST'])(admin.infographics_bulk_view)
admin_bp.route('/infographics/import/pictures', methods=['POST'])(admin.infographics_pictures_view)
admin_bp.route('/infographics/import/template')(admin.infographics_template_view)
admin_bp.route('/gifts', methods=FORM)(extras.gifts_view)
admin_bp.route('/gifts/<int:gift_id>/cancel', methods=['POST'])(extras.gift_cancel_view)
admin_bp.route('/letters', methods=FORM)(extras.letters_view)
admin_bp.route('/letters/<int:mailing_id>/stop', methods=['POST'])(extras.letter_stop_view)
admin_bp.route('/checks')(extras.checks_view)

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
    ('/masterclasses', extras.masterclass_edit_view),
    ('/infographics', extras.infographic_edit_view),
):
    admin_bp.route(f'{path}/edit', methods=FORM)(view)
    admin_bp.route(f'{path}/add', methods=FORM)(view)

admin_bp.route('/<kind>/<int:item_id>/delete', methods=['POST'])(admin.delete_view)
admin_bp.route('/<kind>/<int:item_id>/restore', methods=['POST'])(admin.restore_view)
