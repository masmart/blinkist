"""Records about the site itself rather than about books or reading."""
from datetime import datetime

from config import db
from models.mixins import TimestampMixin


class RateHits(db.Model):
    """One counted attempt. ``bucket`` is a hash, so no email is kept here."""
    __tablename__ = 'rate_hits'
    __table_args__ = (db.Index('ix_rate_hits_bucket_time', 'bucket', 'created_at'),)

    id = db.Column(db.Integer, primary_key=True)
    bucket = db.Column(db.String(64), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)


class SitePages(TimestampMixin, db.Model):
    """Text of a fixed page. Visitors see it only once an admin publishes it."""
    __tablename__ = 'site_pages'

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(50), nullable=False, unique=True)
    body = db.Column(db.Text, nullable=False)
    published = db.Column(db.Boolean, nullable=False, default=False)


class ContactMessages(TimestampMixin, db.Model):
    __tablename__ = 'contact_messages'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    email = db.Column(db.String(255), nullable=False)
    message = db.Column(db.Text, nullable=False)
    answered_at = db.Column(db.DateTime, nullable=True)


class DailyPicks(TimestampMixin, db.Model):
    """The free book of one day in Tehran: chosen by hand, or kept from the first visit."""
    __tablename__ = 'daily_picks'

    day = db.Column(db.Date, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey('books.id'), nullable=False)
    by_hand = db.Column(db.Boolean, nullable=False)


class SiteSettings(TimestampMixin, db.Model):
    """What an admin set in the panel. It wins over the environment."""
    __tablename__ = 'site_settings'

    name = db.Column(db.String(50), primary_key=True)
    value = db.Column(db.String(255), nullable=False)
