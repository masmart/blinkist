from flask import jsonify, request, url_for
from sqlalchemy import or_

from models.Author import Authors
from services.books import book_service
from services.storage import cover_url
from services.text import fa_digits, format_rating, like_pattern, normalize_query


def search():
    query = normalize_query(request.args.get('q'))
    if not query:
        return jsonify([])
    return jsonify([
        {
            'title': book.title,
            'author': book.author_name,
            'image': cover_url(book.cover_image),
            'read_time': fa_digits(book.read_time),
            'rating': format_rating(book.rating),
            'url': url_for('book_bp.book_view', book_slug=book.slug),
        }
        for book in book_service.search(query).limit(4)
    ])


def search_author():
    query = normalize_query(request.args.get('q'))
    if not query:
        return jsonify([])
    pattern = like_pattern(query)
    authors = Authors.active().filter(or_(
        Authors.name.ilike(pattern, escape='\\'),
        Authors.original_name.ilike(pattern, escape='\\'),
    )).order_by(Authors.name).limit(10)
    return jsonify([{'name': author.name, 'original_name': author.original_name} for author in authors])
