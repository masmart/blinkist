"""Lists of books that members put together and may share by link."""
from config import db
from models.mixins import TimestampMixin


class ShelfBooks(TimestampMixin, db.Model):
    __tablename__ = 'shelf_books'

    shelf_id = db.Column(db.Integer, db.ForeignKey('shelves.id', ondelete='CASCADE'), primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey('books.id'), primary_key=True, index=True)


class Shelves(TimestampMixin, db.Model):
    __tablename__ = 'shelves'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False)
    # Set while the shelf is shared; whoever has the link can see its books.
    token = db.Column(db.String(64), nullable=True, unique=True)
