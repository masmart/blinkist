"""Paid access: plans on sale, orders for them, and periods of access."""
from config import db
from models.mixins import SoftDeleteMixin, TimestampMixin


class Plans(TimestampMixin, SoftDeleteMixin, db.Model):

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.String(255), nullable=False, default='')
    days = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Integer, nullable=False)  # toman
    on_sale = db.Column(db.Boolean, nullable=False, default=True)


class Orders(TimestampMixin, db.Model):
    """One attempt to buy a plan. Name, days and amount are copied from the
    plan, so later edits to it never change what was bought."""
    __table_args__ = (db.UniqueConstraint('gateway', 'authority', name='uq_order_gateway_authority'),)

    PENDING, PAID, FAILED = 'pending', 'paid', 'failed'

    id = db.Column(db.Integer, primary_key=True)
    token = db.Column(db.String(64), nullable=False, unique=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    plan_id = db.Column(db.Integer, db.ForeignKey('plans.id'), nullable=False)
    plan_name = db.Column(db.String(255), nullable=False)
    days = db.Column(db.Integer, nullable=False)
    amount = db.Column(db.Integer, nullable=False)  # toman
    status = db.Column(db.String(20), nullable=False, default=PENDING, index=True)
    gateway = db.Column(db.String(50), nullable=False)
    authority = db.Column(db.String(255), nullable=True)  # the gateway's id for this payment
    receipt = db.Column(db.String(255), nullable=True)  # the bank's reference once paid
    paid_at = db.Column(db.DateTime, nullable=True)
    user = db.relationship('Users', lazy='joined')


class Subscriptions(TimestampMixin, db.Model):
    """A period of access, bought through an order or given by an admin."""

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=True, unique=True)
    granted_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    starts_at = db.Column(db.DateTime, nullable=False)
    ends_at = db.Column(db.DateTime, nullable=False, index=True)
    revoked_at = db.Column(db.DateTime, nullable=True)
    user = db.relationship('Users', foreign_keys=[user_id], lazy='joined')
    order = db.relationship('Orders')
