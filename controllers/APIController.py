from flask import jsonify, request, url_for

from services.books import book_service
from services.storage import cover_url
from services.text import fa_digits, format_rating, normalize_query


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
