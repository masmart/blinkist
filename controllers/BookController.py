from flask import abort, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from config import login_manager
from services.auth import AuthService
from services.bookmarks import BookmarkService
from services.books import book_service
from services.library import library_service
from services.storage import cover_url, media_url
from services.subscriptions import subscription_service
from services.text import safe_next

bookmark_service = BookmarkService()


def _book_or_404(slug):
    # An admin can look at a draft before it is published.
    book = book_service.get_by_slug(slug, drafts=current_user.is_authenticated and current_user.is_admin)
    if book is None:
        abort(404)
    return book


def _percent(position, ideas):
    return round(position * 100 / len(ideas))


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
        unverified=AuthService.needs_verification(current_user),
        can_read=subscription_service.can_read(current_user, book.id),
        **context,
    )


def reader_view(book_slug, idea):
    """Open to subscribers; the free title of the day is open to everyone."""
    book = _book_or_404(book_slug)
    guest = not current_user.is_authenticated
    if not subscription_service.can_read(current_user, book.id):
        if guest:
            return login_manager.unauthorized()
        if AuthService.needs_verification(current_user):
            return redirect(url_for('user_bp.verify_notice_view'))
        return redirect(url_for('subscription_bp.plans_view'))
    ideas = book_service.ideas(book.id)
    position = next((index for index, item in enumerate(ideas) if item.order == idea), None)
    if position is None:
        abort(404)
    highlights, files, second = [], {}, 0
    if not guest:
        # The last page counts as read only when the reader finishes the book.
        if 'X-Offline-Copy' not in request.headers:
            # Saving a book for later is not reading it.
            second = library_service.record(current_user.id, book.id, idea, _percent(position, ideas)).audio_second
        highlights = library_service.book_highlights(current_user.id, book.id)
        files = book_service.audios(book.id)

    # One recording of the whole book stands at the first idea.
    whole = {idea_id for idea_id, audio in files.items() if audio.idea_id is None}

    def address(endpoint, **values):
        return url_for(f'book_bp.{endpoint}', book_slug=book.slug, **values)

    return render_template(
        'views/book/reader.html',
        book=book,
        ideas=ideas,
        current=ideas[position],
        state={
            'order': idea,
            'second': second,
            'book': {
                'title': book.title, 'author': book.author_name, 'cover': cover_url(book.cover_image),
                'page': address('book_view'), 'position': address('position_view'),
                'progress': address('progress_view'), 'bookmark': address('bookmark_view'),
                'saved': not guest and bookmark_service.is_bookmarked(current_user.id, book.id),
            },
            # The size of the text stands in for a length that is not known yet.
            'chapters': [{
                'id': item.id, 'order': item.order, 'title': item.title,
                'size': len(item.text) if item.id not in whole else sum(len(idea.text) for idea in ideas),
                'whole': item.id in whole,
                'url': address('reader_view', idea=item.order),
                'audio': media_url(files[item.id].file) if item.id in files else None,
            } for item in ideas],
            'highlights': [{'id': item.id, 'idea': item.idea_id, 'text': item.text} for item in highlights],
        },
    )


@login_required
def offline_view(book_slug):
    """List what a browser must keep to open this book without a connection."""
    book = _book_or_404(book_slug)
    if not subscription_service.can_read(current_user, book.id):
        abort(403)
    ideas = book_service.ideas(book.id)
    if not ideas:
        abort(404)
    audios = book_service.audios(book.id)
    return jsonify({
        'title': book.title, 'author': book.author_name,
        'expires': subscription_service.offline_until(current_user).isoformat() + 'Z',
        'pages': [url_for('book_bp.reader_view', book_slug=book.slug, idea=idea.order) for idea in ideas],
        'media': list(dict.fromkeys(media_url(audio.file) for audio in audios.values())),
    })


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
def progress_view(book_slug):
    """Remember the idea on screen, or the one being played."""
    book = _book_or_404(book_slug)
    if not subscription_service.can_read(current_user, book.id):
        abort(403)
    data = request.get_json(silent=True)
    order = data.get('order') if isinstance(data, dict) else None
    ideas = book_service.ideas(book.id)
    position = next((index for index, item in enumerate(ideas) if item.order == order), None)
    if type(order) is not int or position is None:
        abort(400)
    library_service.record(current_user.id, book.id, order, _percent(position, ideas))
    return '', 204


@login_required
def position_view(book_slug):
    book = _book_or_404(book_slug)
    if not subscription_service.can_read(current_user, book.id):
        abort(403)
    data = request.get_json(silent=True)
    order, second = (data.get('order'), data.get('second')) if isinstance(data, dict) else (None, None)
    if type(order) is not int or type(second) is not int or not 0 <= second <= 86400:
        abort(400)
    library_service.save_audio_second(current_user.id, book.id, order, second)
    return '', 204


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
    return redirect(safe_next('dashboard_bp.highlight_view'))
