from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from services.books import book_service
from services.shelves import MAX_BOOKS, MAX_SHELVES, shelf_service
from services.text import fa_digits, safe_next


def _shelf_or_404(shelf_id):
    shelf = shelf_service.find(current_user.id, shelf_id)
    if shelf is None:
        abort(404)
    return shelf


def _book_or_404(slug):
    book = book_service.get_by_slug(slug)
    if book is None:
        abort(404)
    return book


def _created():
    """Make the shelf named in the form, or say why that failed."""
    shelf = shelf_service.create(current_user.id, request.form.get('name'))
    if shelf is None:
        flash(f'برای قفسه یک نام بنویسید. هر حساب تا {fa_digits(MAX_SHELVES)} قفسه دارد.', 'error')
    return shelf


@login_required
def index_view():
    if request.method == 'POST':
        shelf = _created()
        return redirect(url_for('shelf_bp.show_view', shelf_id=shelf.id) if shelf else url_for('shelf_bp.index_view'))
    shelves = [(shelf, shelf_service.books(shelf)) for shelf in shelf_service.of(current_user.id)]
    return render_template('views/shelf/index.html', shelves=shelves)


@login_required
def show_view(shelf_id):
    shelf = _shelf_or_404(shelf_id)
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'rename':
            if not shelf_service.rename(shelf, request.form.get('name')):
                flash('نام قفسه خالی است.', 'error')
        elif action in ('share', 'unshare'):
            shelf_service.share(shelf, action == 'share')
        elif action == 'remove':
            shelf_service.remove(shelf, _book_or_404(request.form.get('book')).id)
        elif action == 'delete':
            shelf_service.delete(shelf)
            flash('قفسه حذف شد.', 'success')
            return redirect(url_for('shelf_bp.index_view'))
        else:
            abort(400)
        return redirect(url_for('shelf_bp.show_view', shelf_id=shelf.id))
    return render_template('views/shelf/show.html', shelf=shelf, books=shelf_service.books(shelf))


@login_required
def pick_view(book_slug):
    """Choose which shelves hold one book."""
    book = _book_or_404(book_slug)
    shelves = shelf_service.of(current_user.id)
    if request.method == 'POST':
        chosen = set(request.form.getlist('shelf', type=int))
        full = False
        for shelf in shelves:
            if shelf.id in chosen:
                full = not shelf_service.add(shelf, book.id) or full
            else:
                shelf_service.remove(shelf, book.id)
        if request.form.get('name', '').strip():
            shelf = _created()
            if shelf:
                shelf_service.add(shelf, book.id)
        if full:
            flash(f'هر قفسه تا {fa_digits(MAX_BOOKS)} کتاب جا دارد.', 'error')
        else:
            flash('قفسه‌های این کتاب ذخیره شد.', 'success')
        return redirect(safe_next('shelf_bp.index_view'))
    return render_template(
        'views/shelf/pick.html', book=book, shelves=shelves, holding=shelf_service.holding(current_user.id, book.id),
    )


def shared_view(token):
    shelf = shelf_service.shared(token)
    if shelf is None:
        abort(404)
    return render_template('views/shelf/shared.html', shelf=shelf, books=shelf_service.books(shelf))
