"""What members find beside books: live classes and infographics."""
from datetime import datetime, timedelta

from config import db
from models.mixins import SoftDeleteMixin, TimestampMixin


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
    description = db.Column(db.Text, nullable=False)
    starts_at = db.Column(db.DateTime, nullable=False, index=True)
    minutes = db.Column(db.Integer, nullable=False)
    color = db.Column(db.String(20), nullable=False, default='purple')
    # Where the class meets, for those with a seat, and its film afterwards.
    join_url = db.Column(db.String(2083), nullable=False, default='')
    recording_url = db.Column(db.String(2083), nullable=False, default='')
    is_draft = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())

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
