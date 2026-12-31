from flask import render_template, request

from models.Author import Authors
from models.Book import Books
from services.books import shown_books


def index():
    page = request.args.get('page', 1, type=int)
    authors = Authors.active().order_by(Authors.name, Authors.id).paginate(page=page, per_page=48, error_out=False)
    return render_template('views/author/index.html', items=authors)


def show(author_id):
    author = Authors.active().filter_by(id=author_id).first_or_404()
    page = request.args.get('page', 1, type=int)
    books = shown_books().filter(Books.authors.any(Authors.id == author_id)).order_by(
        Books.id.desc()
    ).paginate(page=page, per_page=20, error_out=False)
    return render_template('views/author/show.html', author=author, items=books)
