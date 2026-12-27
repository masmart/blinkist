"""The list of books and subjects at the foot of every page."""
from flask import url_for

from models.Category import Categories
from models.Collection import Collections
from models.Topic import Topics
from services.books import book_service

LENGTH = 10


def catalogue():
    """Titled columns of (label, address) pairs."""
    popular = book_service.popular(2 * LENGTH)
    # Books are ordered by popularity, so their authors are too.
    authors = list({book.primary_author.id: book.primary_author for book in popular if book.primary_author}.values())

    def books(items):
        return [(item.title, url_for('book_bp.book_view', book_slug=item.slug)) for item in items]

    return (
        ('پرطرفدارترین کتاب‌ها', books(popular[:LENGTH])),
        ('دسته‌بندی‌ها', [
            (item.name, url_for('category_bp.category_view', category_slug=item.slug))
            for item in Categories.active().order_by(Categories.name).limit(LENGTH)
        ]),
        ('نویسنده‌ها', [(item.name, url_for('author_bp.show', author_id=item.id)) for item in authors[:LENGTH]]),
        ('تازه‌ترین کتاب‌ها', books(book_service.newest(LENGTH))),
        ('موضوع‌ها', [
            (item.name, url_for('topic_bp.show', topic_id=item.id))
            for item in Topics.active().order_by(Topics.name).limit(LENGTH)
        ]),
        ('مجموعه‌ها', [
            (item.name, url_for('collection_bp.collection_view', slug=item.slug))
            for item in Collections.active().order_by(Collections.created_at.desc()).limit(LENGTH)
        ]),
    )
