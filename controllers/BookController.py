from flask import abort, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from config import login_manager
from services.bookmarks import BookmarkService
from services.books import book_service
from services.library import library_service
from services.subscriptions import subscription_service
from services.text import safe_next

bookmark_service = BookmarkService()


def _book_or_404(slug):
    book = book_service.get_by_slug(slug)
    if book is None:
        abort(404)
    return book


def book_view(book_slug):
    book = _book_or_404(book_slug)
    category_id = book.primary_category.id if book.primary_category else None
    ideas = book_service.ideas(book.id)
    daily = book_service.daily()
    context = {
        'book': book,
        'ideas': ideas,
        'is_daily': daily is not None and daily.id == book.id,
        'sample': book_service.sample_audio(book.id),
        'similar_books': book_service.similar(category_id, 10, exclude_id=book.id),
        'trending_books': book_service.trending(category_id, 10, exclude_id=book.id),
    }
    if not current_user.is_authenticated:
        return render_template('views/main/book.html', **context)
    progress = library_service.progress(current_user.id, book.id)
    rating = library_service.rating(current_user.id, book.id)
    orders = {idea.order for idea in ideas}
    resume = progress is not None and progress.finished_at is None and progress.last_order in orders
    start = progress.last_order if resume else (ideas[0].order if ideas else 0)
    return render_template(
        'views/book/book.html',
        bookmark=bookmark_service.is_bookmarked(current_user.id, book.id),
        progress=progress,
        score=rating.score if rating else 0,
        start_order=start,
        can_read=subscription_service.can_read(current_user, book.id),
        **context,
    )


def reader_view(book_slug, idea):
    """Open to subscribers; the free title of the day is open to everyone."""
    book = _book_or_404(book_slug)
    guest = not current_user.is_authenticated
    if not subscription_service.can_read(current_user, book.id):
        return login_manager.unauthorized() if guest else redirect(url_for('subscription_bp.plans_view'))
    ideas = book_service.ideas(book.id)
    position = next((index for index, item in enumerate(ideas) if item.order == idea), None)
    if position is None:
        abort(404)
    current = ideas[position]
    highlights = []
    if not guest:
        # The last page counts as read only when the reader finishes the book.
        library_service.record(current_user.id, book.id, current.order, round(position * 100 / len(ideas)))
        highlights = library_service.idea_highlights(current_user.id, current.id)
    return render_template(
        'views/book/reader.html',
        book=book,
        ideas=ideas,
        idea=current,
        position=position,
        previous=ideas[position - 1] if position else None,
        following=ideas[position + 1] if position + 1 < len(ideas) else None,
        audio=None if guest else book_service.audio_for(current.id),
        highlights=[{'id': item.id, 'text': item.text} for item in highlights],
    )


@login_required
def bookmark_view(book_slug):
    book = _book_or_404(book_slug)
    saved = bookmark_service.is_bookmarked(current_user.id, book.id)
    if saved:
        bookmark_service.remove(current_user.id, book.id, request.remote_addr)
    else:
        bookmark_service.add(current_user.id, book.id, request.remote_addr)
    if request.is_json:
        return jsonify({'status': 'success', 'bookmark': not saved})
    if request.values.get('next'):
        return redirect(safe_next())
    return redirect(url_for('book_bp.book_view', book_slug=book_slug))


@login_required
def bookmark():
    book_id = request.values.get('book_id', type=int)
    book = book_service.get_by_id(book_id) if book_id else None
    if book is None:
        abort(404)
    if request.method == 'POST':
        bookmark_service.add(current_user.id, book.id, request.remote_addr)
    elif request.method == 'DELETE':
        bookmark_service.remove(current_user.id, book.id, request.remote_addr)
    return jsonify({
        'status': 'success',
        'bookmark': int(bookmark_service.is_bookmarked(current_user.id, book.id)),
    })


@login_required
def finish_view(book_slug):
    book = _book_or_404(book_slug)
    if not subscription_service.can_read(current_user, book.id):
        abort(403)
    ideas = book_service.ideas(book.id)
    if not ideas:
        abort(404)
    library_service.finish(current_user.id, book.id, ideas[-1].order)
    return redirect(url_for('book_bp.book_view', book_slug=book.slug, finished=1))


@login_required
def forget_view(book_slug):
    book = _book_or_404(book_slug)
    library_service.forget(current_user.id, book.id)
    return redirect(safe_next())


@login_required
def rating_view(book_slug):
    book = _book_or_404(book_slug)
    score = request.form.get('score', type=int)
    if score not in range(1, 6):
        abort(400)
    library_service.rate(current_user.id, book.id, score)
    return redirect(url_for('book_bp.book_view', book_slug=book.slug))


@login_required
def highlight_add(book_slug):
    book = _book_or_404(book_slug)
    if not subscription_service.can_read(current_user, book.id):
        abort(403)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('idea_id'), int) or not isinstance(data.get('text'), str):
        abort(400)
    highlight = library_service.add_highlight(current_user.id, book.id, data['idea_id'], data['text'])
    if highlight is None:
        abort(400)
    return jsonify({'id': highlight.id, 'text': highlight.text}), 201


@login_required
def highlight_remove(highlight_id):
    if not library_service.remove_highlight(current_user.id, highlight_id):
        abort(404)
    if request.is_json:
        return jsonify({'status': 'success'})
    return redirect(url_for('dashboard_bp.highlight_view'))
