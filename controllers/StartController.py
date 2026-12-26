from flask import redirect, render_template, request, url_for
from flask_login import current_user

from models.Category import Categories
from services.books import book_service
from services.onboarding import STAGES, STEPS, onboarding_service
from services.pages import published_slugs


def start_view():
    """The welcome questions, ending in a new account."""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard_bp.interests_view'))
    categories = Categories.active().order_by(Categories.name).all()
    return render_template(
        'views/start/start.html', steps=STEPS, stages=STAGES, categories=categories,
        leads=onboarding_service.leads(categories), totals=book_service.totals(),
        daily=book_service.daily(), ready_pages=published_slugs(),
    )


def books_view():
    """Books to like or pass, fitting the goals chosen a moment ago."""
    return render_template('views/start/books.html', books=onboarding_service.books(request.args.getlist('goal')))
