"""Which line of the members' menu is lit, also on pages that belong to none."""
from urllib.parse import urlsplit

from flask import current_app, request, session
from werkzeug.exceptions import HTTPException
from werkzeug.routing import RequestRedirect

# Each line of the menu, and the pages inside it.
PLACES = {
    'dashboard_bp.dashboard_view': (),
    'dashboard_bp.free_view': (),
    'dashboard_bp.explore_view': (
        'dashboard_bp.search_view', 'topic_bp.index', 'topic_bp.show', 'author_bp.index', 'author_bp.show',
        'category_bp.category_list_view', 'category_bp.category_view',
    ),
    'dashboard_bp.library_view': ('dashboard_bp.bookmarked_view', 'dashboard_bp.finished_view', 'dashboard_bp.started_view'),
    'shelf_bp.index_view': ('shelf_bp.show_view',),
    'dashboard_bp.highlight_view': ('dashboard_bp.highlight_book_view',),
    'dashboard_bp.infographics_view': ('dashboard_bp.infographic_view',),
    'dashboard_bp.masterclasses_view': ('dashboard_bp.masterclass_view',),
    'user_bp.settings_view': (
        'dashboard_bp.interests_view', 'subscription_bp.plans_view', 'subscription_bp.checkout_view',
        'subscription_bp.result_view', 'subscription_bp.gift_view', 'subscription_bp.redeem_view',
    ),
    'site_bp.contact_view': (),
}
_PLACE_OF = {page: place for place, pages in PLACES.items() for page in (place, *pages)}
# Reached from anywhere: these keep the line the member came from.
THROUGH = ('book_bp.book_view', 'book_bp.reader_view', 'shelf_bp.pick_view')
DEFAULT = 'dashboard_bp.explore_view'


def _came_from():
    """The place of the page whose link was followed, if it has one."""
    address = urlsplit(request.referrer or '')
    if address.netloc != request.host:
        return None
    try:
        endpoint, _ = current_app.create_url_adapter(request).match(address.path, method='GET')
    except (HTTPException, RequestRedirect):
        return None
    return _PLACE_OF.get(endpoint)


def remember():
    """Before a request to a page in between, keep where the member came from.

    The address of the last page comes first, so two tabs do not mix. The
    session is for steps from one such page to the next, and for forms.
    """
    if request.endpoint in THROUGH and request.method == 'GET':
        place = _came_from()
        if place and session.get('place') != place:
            session['place'] = place


def current():
    if request.endpoint in THROUGH:
        place = session.get('place')
        return place if place in PLACES else DEFAULT
    return _PLACE_OF.get(request.endpoint, request.endpoint)
