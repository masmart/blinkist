from flask import Blueprint

from controllers.DashboardController import (
    bookmarked_view, dashboard_view, explore_view, finished_view, free_view, highlight_book_view, highlight_view,
    interests_view, library_view, search_view,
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
dashboard_bp.route('/interests', methods=['GET', 'POST'])(interests_view)
dashboard_bp.route('/highlight', methods=['GET'])(highlight_view)
dashboard_bp.route('/highlight/<book_slug>', methods=['GET'])(highlight_book_view)
dashboard_bp.route('/search', methods=['GET'])(search_view)
