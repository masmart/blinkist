"""Members' own shelves: a named list of books, private until it is shared."""
from secrets import token_urlsafe

from sqlalchemy.exc import IntegrityError

from models.Book import Books
from models.Shelf import ShelfBooks, Shelves
from services.unit_of_work import transaction

MAX_SHELVES = 50
MAX_BOOKS = 200


def clean_name(value):
    return ' '.join((value or '').split())[:80]


class ShelfService:
    def of(self, user_id):
        return Shelves.query.filter_by(user_id=user_id).order_by(Shelves.updated_at.desc(), Shelves.id.desc()).all()

    def find(self, user_id, shelf_id):
        return Shelves.query.filter_by(id=shelf_id, user_id=user_id).first()

    def shared(self, token):
        return Shelves.query.filter_by(token=token).first()

    def books(self, shelf):
        return Books.active().join(ShelfBooks, ShelfBooks.book_id == Books.id).filter(
            ShelfBooks.shelf_id == shelf.id
        ).order_by(ShelfBooks.created_at.desc(), Books.id.desc()).all()

    def holding(self, user_id, book_id):
        """Ids of this member's shelves that have the book already."""
        rows = ShelfBooks.query.join(Shelves, Shelves.id == ShelfBooks.shelf_id).filter(
            Shelves.user_id == user_id, ShelfBooks.book_id == book_id
        )
        return {row.shelf_id for row in rows}

    def create(self, user_id, name):
        """Return the new shelf, or None when the name is empty or there are too many."""
        name = clean_name(name)
        if not name or Shelves.query.filter_by(user_id=user_id).count() >= MAX_SHELVES:
            return None
        with transaction() as session:
            shelf = Shelves(user_id=user_id, name=name)
            session.add(shelf)
        return shelf

    def rename(self, shelf, name):
        name = clean_name(name)
        if name:
            with transaction():
                shelf.name = name
        return bool(name)

    def delete(self, shelf):
        with transaction() as session:
            ShelfBooks.query.filter_by(shelf_id=shelf.id).delete()
            session.delete(shelf)

    def share(self, shelf, on):
        """A shelf shared again gets a new link, so an old one stays dead."""
        with transaction():
            shelf.token = (shelf.token or token_urlsafe(16)) if on else None

    def add(self, shelf, book_id):
        """Return False when the shelf is full."""
        rows = ShelfBooks.query.filter_by(shelf_id=shelf.id)
        if rows.filter_by(book_id=book_id).first():
            return True
        if rows.count() >= MAX_BOOKS:
            return False
        try:
            with transaction() as session:
                session.add(ShelfBooks(shelf_id=shelf.id, book_id=book_id))
        except IntegrityError:
            pass  # Another tab added it first.
        return True

    def remove(self, shelf, book_id):
        with transaction():
            ShelfBooks.query.filter_by(shelf_id=shelf.id, book_id=book_id).delete()


shelf_service = ShelfService()
