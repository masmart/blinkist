from flask import render_template, url_for
from flask_login import current_user

from models.Book import Books
from models.Category import Categories
from models.Collection import Collections
from models.Topic import Topics
from services.books import book_service


def category_list_view():
    categories = Categories.active().order_by(Categories.name).all()
    return render_template('views/category/categories.html', items=categories)


def category_view(category_slug):
    category = Categories.active().filter_by(slug=category_slug).first_or_404()
    books = book_service.in_category(category.id)
    popular = book_service.in_demand(8, category.id)
    template = 'views/category/category.html' if current_user.is_authenticated else 'views/main/category.html'
    return render_template(
        template,
        category=category,
        root_dir=url_for('category_bp.category_list_view'),
        popular=popular,
        classics=book_service.trending(category.id, 20, exclude=[book.id for book in popular]),
        newest=books.order_by(Books.id.desc()).limit(8).all(),
        topics=Topics.active().filter_by(category_id=category.id).order_by(Topics.name).all(),
        collections=Collections.active().filter(
            Collections.categories.any(Categories.id == category.id)
        ).order_by(Collections.created_at.desc()).limit(10).all(),
    )
