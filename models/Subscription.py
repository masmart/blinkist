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


class Coupons(TimestampMixin, SoftDeleteMixin, db.Model):
    """A discount code. Each member can pay with it once."""
    __table_args__ = (db.CheckConstraint('percent BETWEEN 1 AND 100', name='ck_coupon_percent'),)

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), nullable=False, unique=True)
    percent = db.Column(db.Integer, nullable=False)
    max_uses = db.Column(db.Integer, nullable=True)
    expires_at = db.Column(db.DateTime, nullable=True)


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
    amount = db.Column(db.Integer, nullable=False)  # toman, after the discount
    discount = db.Column(db.Integer, nullable=False, default=0, server_default='0')
    coupon_id = db.Column(db.Integer, db.ForeignKey('coupons.id', name='fk_orders_coupon'), nullable=True, index=True)
    status = db.Column(db.String(20), nullable=False, default=PENDING, index=True)
    gateway = db.Column(db.String(50), nullable=False)
    authority = db.Column(db.String(255), nullable=True)  # the gateway's id for this payment
    receipt = db.Column(db.String(255), nullable=True)  # the bank's reference once paid
    paid_at = db.Column(db.DateTime, nullable=True)
    # A gift adds no days for its buyer; it makes a code.
    is_gift = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    user = db.relationship('Users', lazy='joined')


class Gifts(TimestampMixin, db.Model):
    """A code that gives days of access once, bought by a member or made by an admin."""

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(20), nullable=False, unique=True)
    name = db.Column(db.String(255), nullable=False)
    days = db.Column(db.Integer, nullable=False)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=True, unique=True)
    buyer_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    redeemed_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    redeemed_at = db.Column(db.DateTime, nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    buyer = db.relationship('Users', foreign_keys=[buyer_id])
    reader = db.relationship('Users', foreign_keys=[redeemed_by])
    order = db.relationship('Orders')

    @property
    def status(self):
        return 'used' if self.redeemed_at else 'cancelled' if self.cancelled_at else 'ready'


class Subscriptions(TimestampMixin, db.Model):
    """A period of access, bought through an order or given by an admin."""

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=True, unique=True)
    gift_id = db.Column(db.Integer, db.ForeignKey('gifts.id', name='fk_subscriptions_gift'), nullable=True, unique=True)
    granted_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    starts_at = db.Column(db.DateTime, nullable=False)
    ends_at = db.Column(db.DateTime, nullable=False, index=True)
    is_trial = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    reminded_at = db.Column(db.DateTime, nullable=True)
    revoked_at = db.Column(db.DateTime, nullable=True)
    user = db.relationship('Users', foreign_keys=[user_id], lazy='joined')
    order = db.relationship('Orders')
