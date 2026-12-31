from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from models.Category import Categories
from models.Collection import Collections
from models.Topic import Topics
from services.books import SORTS, book_service
from services.library import library_service
from services.subscriptions import subscription_service
from services.text import normalize_query
from services.unit_of_work import transaction


def _collections():
    return Collections.active().order_by(Collections.created_at.desc()).limit(10).all()


@login_required
def dashboard_view():
    recommended = library_service.recommend(current_user, 25)
    return render_template(
        'views/dashboard/dashboard.html',
        last_reads=library_service.started(current_user.id, size=3),
        picked=recommended[:5],
        recommended=recommended[5:],
        collections=_collections(),
    )


@login_required
def free_view():
    """The free title of the day, with the time left until the next one."""
    book = book_service.daily()
    category = book.primary_category if book else None
    return render_template(
        'views/dashboard/free.html', book=book, category=category, left=book_service.seconds_left(),
        locks=not subscription_service.is_subscriber(current_user.id) and subscription_service.required(),
        popular=book_service.trending(category.id, 8, exclude=[book.id]) if category else [],
    )


@login_required
def explore_view():
    return render_template(
        'views/dashboard/explore.html',
        trending=book_service.popular(20),
        categories=Categories.active().order_by(Categories.name).all(),
        topics=Topics.active().order_by(Topics.name).limit(20).all(),
        latest=book_service.newest(20),
        collections=_collections(),
    )


@login_required
def library_view():
    return render_template(
        'views/dashboard/library.html',
        last_reads=library_service.started(current_user.id, size=3),
        bookmarked=library_service.bookmarked(current_user.id, size=12),
        finished=library_service.finished(current_user.id, size=12),
    )


@login_required
def highlight_view():
    return render_template(
        'views/dashboard/highlight.html', groups=library_service.highlights_by_book(current_user.id)
    )


@login_required
def highlight_book_view(book_slug):
    book = book_service.get_by_slug(book_slug)
    highlights = library_service.book_highlights(current_user.id, book.id) if book else []
    if not highlights:
        abort(404)
    return render_template('views/dashboard/highlight_book.html', book=book, highlights=highlights)


@login_required
def bookmarked_view(page=1):
    return render_template(
        'views/dashboard/serp.html', view='bookmark',
        items=library_service.bookmarked(current_user.id, page), root_dir=url_for('dashboard_bp.library_view'),
    )


@login_required
def finished_view(page=1):
    return render_template(
        'views/dashboard/serp.html', view='finished',
        items=library_service.finished(current_user.id, page), root_dir=url_for('dashboard_bp.library_view'),
    )


@login_required
def started_view(page=1):
    return render_template(
        'views/dashboard/started.html', items=library_service.started(current_user.id, page),
        root_dir=url_for('dashboard_bp.library_view'),
    )


@login_required
def search_view():
    keyword = normalize_query(request.args.get('q'))
    sort = request.args.get('sort') if request.args.get('sort') in SORTS else 'relevant'
    kind = 'collections' if request.args.get('kind') == 'collections' else 'books'
    items = None
    if len(keyword) >= 2:
        query = book_service.search_collections(keyword) if kind == 'collections' else book_service.search(keyword, sort)
        items = query.paginate(page=request.args.get('page', 1, type=int), per_page=20, error_out=False)
    return render_template('views/dashboard/search.html', keyword=keyword, sort=sort, kind=kind, items=items)


@login_required
def interests_view():
    categories = Categories.active().order_by(Categories.name).all()
    topics = Topics.active().order_by(Topics.name).all()
    if request.method == 'POST':
        chosen_categories = set(request.form.getlist('category', type=int))
        chosen_topics = set(request.form.getlist('topic', type=int))
        with transaction():
            current_user.interests = [item for item in categories if item.id in chosen_categories]
            current_user.followed_topics = [item for item in topics if item.id in chosen_topics]
        flash('علاقه‌مندی‌های شما ذخیره شد.', 'success')
        return redirect(url_for('dashboard_bp.dashboard_view'))
    return render_template(
        'views/dashboard/interests.html', categories=categories, topics=topics,
        chosen_categories={item.id for item in current_user.interests},
        chosen_topics={item.id for item in current_user.followed_topics},
    )
