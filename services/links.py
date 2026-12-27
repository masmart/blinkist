"""Lists whose order matters, such as the authors of a book."""
from config import db


def save_links(table, owner, key, items):
    """Link ``owner`` to exactly these rows, in this order.

    SQLAlchemy only adds and removes links, so it cannot make another author
    the first one. ``key`` is the column that names the owner.
    """
    db.session.flush()
    other = next(column.name for column in table.primary_key if column.name != key)
    db.session.execute(table.delete().where(table.c[key] == owner.id))
    if items:
        db.session.execute(table.insert(), [
            {key: owner.id, other: item.id, 'position': place} for place, item in enumerate(items)
        ])
    db.session.expire(owner)
