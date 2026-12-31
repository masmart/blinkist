"""What members find beside books: live classes and infographics."""
from datetime import datetime, timedelta

from config import db
from models.mixins import SoftDeleteMixin, TimestampMixin


def _books_of_class(name):
    return db.Table(
        name,
        db.Column('masterclass_id', db.Integer, db.ForeignKey('masterclasses.id'), primary_key=True),
        db.Column('book_id', db.Integer, db.ForeignKey('books.id'), primary_key=True),
        db.Column('position', db.Integer, nullable=False, default=0, server_default='0'),
    )


masterclass_before = _books_of_class('masterclass_before')
masterclass_after = _books_of_class('masterclass_after')


class Masterclasses(TimestampMixin, SoftDeleteMixin, db.Model):
    __tablename__ = 'masterclasses'
    COLORS = {
        'purple': 'بنفش پررنگ', 'green': 'سبز', 'mint': 'سبز روشن',
        'blue': 'آبی', 'lilac': 'بنفش روشن', 'yellow': 'زرد',
    }

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    subtitle = db.Column(db.String(255), nullable=False, default='')
    speaker = db.Column(db.String(255), nullable=False)
    speaker_image = db.Column(db.String(2083), nullable=True)
    speaker_bio = db.Column(db.Text, nullable=False, default='', server_default='')
    speaker_url = db.Column(db.String(2083), nullable=False, default='', server_default='')
    description = db.Column(db.Text, nullable=False)
    language = db.Column(db.String(5), nullable=False, default='fa', server_default='fa')
    starts_at = db.Column(db.DateTime, nullable=False, index=True)
    minutes = db.Column(db.Integer, nullable=False)
    color = db.Column(db.String(20), nullable=False, default='purple')
    # Where the class meets, for those with a seat, and its film afterwards.
    join_url = db.Column(db.String(2083), nullable=False, default='')
    recording_url = db.Column(db.String(2083), nullable=False, default='')
    is_draft = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

    # Books to read before the class, and after it.
    books_before = db.relationship('Books', secondary=masterclass_before, order_by=masterclass_before.c.position)
    books_after = db.relationship('Books', secondary=masterclass_after, order_by=masterclass_after.c.position)

    @classmethod
    def active(cls):
        return cls.kept().filter(cls.is_draft.is_(False))

    @property
    def ends_at(self):
        return self.starts_at + timedelta(minutes=self.minutes)

    @property
    def is_over(self):
        return self.ends_at <= datetime.utcnow()

    @property
    def full_title(self):
        return f'{self.title}: {self.subtitle}' if self.subtitle else self.title


class MasterclassSeats(TimestampMixin, db.Model):
    __tablename__ = 'masterclass_seats'

    masterclass_id = db.Column(db.Integer, db.ForeignKey('masterclasses.id'), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), primary_key=True, index=True)
    user = db.relationship('Users', lazy='joined')


class Infographics(TimestampMixin, SoftDeleteMixin, db.Model):
    __tablename__ = 'infographics'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=False, default='')
    image = db.Column(db.String(2083), nullable=False)
    book_id = db.Column(db.Integer, db.ForeignKey('books.id'), nullable=True, index=True)
    is_draft = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    book = db.relationship('Books')

    @classmethod
    def active(cls):
        return cls.kept().filter(cls.is_draft.is_(False))
