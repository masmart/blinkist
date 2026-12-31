from flask import Blueprint

from controllers.DashboardController import (
    bookmarked_view, dashboard_view, explore_view, finished_view, free_view, highlight_book_view, highlight_view,
    interests_view, library_view, search_view, started_view,
)
from controllers.ExtrasController import (
    infographic_view, infographics_view, masterclass_view, masterclasses_view,
)

dashboard_bp = Blueprint('dashboard_bp', __name__)

dashboard_bp.route('/', methods=['GET'])(dashboard_view)
dashboard_bp.route('/explore', methods=['GET'])(explore_view)
dashboard_bp.route('/free', methods=['GET'])(free_view)
dashboard_bp.route('/library', methods=['GET'])(library_view)
dashboard_bp.route('/library/bookmark/', methods=['GET'])(bookmarked_view)
dashboard_bp.route('/library/bookmark/<int:page>', methods=['GET'])(bookmarked_view)
dashboard_bp.route('/library/finished', methods=['GET'])(finished_view)
dashboard_bp.route('/library/finished/<int:page>', methods=['GET'])(finished_view)
dashboard_bp.route('/library/started', methods=['GET'])(started_view)
dashboard_bp.route('/library/started/<int:page>', methods=['GET'])(started_view)
dashboard_bp.route('/masterclasses', methods=['GET'])(masterclasses_view)
dashboard_bp.route('/masterclasses/<int:masterclass_id>', methods=['GET', 'POST'])(masterclass_view)
dashboard_bp.route('/infographics', methods=['GET'])(infographics_view)
dashboard_bp.route('/infographics/<int:infographic_id>', methods=['GET'])(infographic_view)
dashboard_bp.route('/interests', methods=['GET', 'POST'])(interests_view)
dashboard_bp.route('/highlight', methods=['GET'])(highlight_view)
dashboard_bp.route('/highlight/<book_slug>', methods=['GET'])(highlight_book_view)
dashboard_bp.route('/search', methods=['GET'])(search_view)
