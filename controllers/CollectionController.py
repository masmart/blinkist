from flask import render_template

from models.Category import Categories
from models.Collection import Collections


def collection_view(slug):
    collection = Collections.active().filter_by(slug=slug).first_or_404()
    category_ids = [category.id for category in collection.categories]
    similar = []
    if category_ids:
        similar = Collections.active().filter(
            Collections.id != collection.id,
            Collections.categories.any(Categories.id.in_(category_ids)),
        ).order_by(Collections.created_at.desc()).limit(10).all()
    return render_template('views/collection/collection.html', collection=collection, similar_collections=similar)
