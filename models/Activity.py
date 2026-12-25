"""What a reader does with books: progress, highlights and ratings."""
from config import db
from models.mixins import TimestampMixin


class ReadingProgress(TimestampMixin, db.Model):
    __tablename__ = 'reading_progress'
    __table_args__ = (db.UniqueConstraint('user_id', 'book_id', name='uq_progress_user_book'),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey('books.id'), nullable=False, index=True)
    last_order = db.Column(db.Integer, nullable=False, default=0)
    # Where listening stopped inside the idea named by ``last_order``.
    audio_second = db.Column(db.Integer, nullable=False, default=0, server_default='0')
    percent = db.Column(db.Integer, nullable=False, default=0)
    finished_at = db.Column(db.DateTime, nullable=True)
    book = db.relationship('Books', lazy='joined')


class Highlight(TimestampMixin, db.Model):
    __tablename__ = 'highlights'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    idea_id = db.Column(db.Integer, db.ForeignKey('ideas.id'), nullable=False, index=True)
    text = db.Column(db.Text, nullable=False)
    idea = db.relationship('Ideas', lazy='joined')


class Rating(TimestampMixin, db.Model):
    __tablename__ = 'ratings'
    __table_args__ = (
        db.UniqueConstraint('user_id', 'book_id', name='uq_rating_user_book'),
        db.CheckConstraint('score BETWEEN 1 AND 5', name='ck_rating_score'),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey('books.id'), nullable=False, index=True)
    score = db.Column(db.Integer, nullable=False)
