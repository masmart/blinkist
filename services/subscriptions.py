"""Who may read what, and how access is bought, given and taken away."""
from datetime import datetime, timedelta
from secrets import token_urlsafe

from flask import current_app
from sqlalchemy import func

from config import db
from models.Subscription import Orders, Plans, Subscriptions
from models.User import Users
from services.books import book_service
from services.payments import PaymentFailed, PaymentUnavailable, get_gateway
from services.unit_of_work import transaction


class SubscriptionService:
    # Access -------------------------------------------------------------
    @staticmethod
    def required():
        return current_app.config['SUBSCRIPTION_REQUIRED']

    def on_sale(self):
        """Never sell access while everything is free."""
        return self.required() and get_gateway() is not None

    @staticmethod
    def _valid():
        return Subscriptions.query.filter(
            Subscriptions.revoked_at.is_(None), Subscriptions.ends_at > datetime.utcnow()
        )

    def is_subscriber(self, user_id):
        return self._valid().filter(
            Subscriptions.user_id == user_id, Subscriptions.starts_at <= datetime.utcnow()
        ).first() is not None

    def access_until(self, user_id):
        """The end of the last paid period, counting ones queued behind it."""
        return self._valid().filter(Subscriptions.user_id == user_id).with_entities(
            func.max(Subscriptions.ends_at)
        ).scalar()

    def can_read(self, user, book_id):
        """Apply the access rule to a visitor, signed in or not."""
        if user.is_authenticated:
            if not self.required() or user.is_admin or self.is_subscriber(user.id):
                return True
        daily = book_service.daily()
        return daily is not None and daily.id == book_id

    # Periods ------------------------------------------------------------
    @staticmethod
    def _add_period(session, user_id, days, **source):
        # The lock keeps two payments at once from getting the same period.
        session.query(Users.id).filter_by(id=user_id).with_for_update().one()
        now = datetime.utcnow()
        last = session.query(func.max(Subscriptions.ends_at)).filter(
            Subscriptions.user_id == user_id, Subscriptions.revoked_at.is_(None)
        ).scalar()
        start = max(now, last) if last else now
        session.add(Subscriptions(user_id=user_id, starts_at=start, ends_at=start + timedelta(days=days), **source))

    def grant(self, user_id, days, admin_id):
        with transaction() as session:
            self._add_period(session, user_id, days, granted_by=admin_id)

    def revoke(self, subscription):
        """End one period now and close the gap it leaves before later ones."""
        with transaction() as session:
            session.query(Users.id).filter_by(id=subscription.user_id).with_for_update().one()
            session.refresh(subscription)
            now = datetime.utcnow()
            if subscription.revoked_at is not None or subscription.ends_at <= now:
                return
            unused = subscription.ends_at - max(now, subscription.starts_at)
            for later in self._valid().filter(
                Subscriptions.user_id == subscription.user_id, Subscriptions.starts_at >= subscription.ends_at
            ):
                later.starts_at -= unused
                later.ends_at -= unused
            subscription.revoked_at = now

    # Buying -------------------------------------------------------------
    def plans(self):
        return Plans.active().filter_by(on_sale=True).order_by(Plans.days, Plans.price).all()

    def open_order(self, user_id, plan):
        gateway = get_gateway()
        order = Orders(
            token=token_urlsafe(32), user_id=user_id, plan_id=plan.id, plan_name=plan.name,
            days=plan.days, amount=plan.price, gateway=gateway.name, status=Orders.PENDING,
        )
        with transaction() as session:
            session.add(order)
        return order

    def start_payment(self, order, callback_url):
        """Return the address of the payment page."""
        try:
            started = get_gateway(order.gateway).start(order, callback_url)
        except Exception:
            with transaction():
                order.status = Orders.FAILED
            raise
        with transaction():
            order.authority = started.authority
        return started.redirect_url

    def settle(self, token, params):
        """Check an order with its gateway. Safe to call any number of times:
        only the first confirmed payment adds access."""
        with transaction() as session:
            order = Orders.query.filter_by(token=token).with_for_update(of=Orders).first()
            if order is None or order.status == Orders.PAID or not order.authority:
                return order
            gateway = get_gateway(order.gateway)
            if gateway is None:
                return order
            try:
                receipt = gateway.verify(order, params)
            except PaymentFailed:
                order.status = Orders.FAILED
            except PaymentUnavailable:
                current_app.logger.warning('Order %s could not be verified yet', order.id)
            else:
                order.status, order.receipt, order.paid_at = Orders.PAID, receipt, datetime.utcnow()
                self._add_period(session, order.user_id, order.days, order_id=order.id)
        return order

    def orders_of(self, user_id):
        return Orders.query.filter_by(user_id=user_id).order_by(Orders.id.desc()).limit(20).all()

    # Reports ------------------------------------------------------------
    def active_count(self):
        return self._valid().filter(Subscriptions.starts_at <= datetime.utcnow()).with_entities(
            func.count(func.distinct(Subscriptions.user_id))
        ).scalar()

    @staticmethod
    def income():
        return db.session.query(func.coalesce(func.sum(Orders.amount), 0)).filter(
            Orders.status == Orders.PAID, Orders.gateway != 'test'
        ).scalar()


subscription_service = SubscriptionService()
