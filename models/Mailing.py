"""Letters to the members who asked for them, and results of connection checks."""
from config import db
from models.mixins import TimestampMixin


class Mailings(TimestampMixin, db.Model):
    """One letter for everyone who turned its kind on."""
    __tablename__ = 'mailings'
    # ``period`` keeps an automatic letter from going out twice.
    __table_args__ = (db.UniqueConstraint('kind', 'period', name='uq_mailing_kind_period'),)

    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(20), nullable=False)
    period = db.Column(db.String(40), nullable=True)
    subject = db.Column(db.String(255), nullable=False)
    body = db.Column(db.Text, nullable=False)
    rounds = db.Column(db.Integer, nullable=False, default=0)
    finished_at = db.Column(db.DateTime, nullable=True, index=True)


class MailDeliveries(TimestampMixin, db.Model):
    __tablename__ = 'mail_deliveries'

    mailing_id = db.Column(db.Integer, db.ForeignKey('mailings.id'), primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), primary_key=True)


class ConnectionChecks(TimestampMixin, db.Model):
    """What a member's browser found when sound or text did not load."""
    __tablename__ = 'connection_checks'

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(12), nullable=False, unique=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    server_ms = db.Column(db.Integer, nullable=True)
    can_read = db.Column(db.Boolean, nullable=False)
    sound = db.Column(db.String(20), nullable=False)
    browser = db.Column(db.String(255), nullable=False, default='')
    user = db.relationship('Users', lazy='joined')
