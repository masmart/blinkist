"""Who may read what, and how access is bought, given and taken away."""
from datetime import datetime, timedelta
from secrets import choice, token_urlsafe

from flask import current_app
from sqlalchemy import func, or_

from config import db
from models.Subscription import Coupons, Gifts, Orders, Plans, Subscriptions
from models.User import Users
from services import settings
from services.auth import AuthService
from services.books import book_service
from services.mail import mail_enabled, site_url, try_mail
from services.payments import PaymentFailed, PaymentUnavailable, get_gateway
from services.text import jalali_date
from services.unit_of_work import transaction


# An unfinished order holds its coupon for this long.
RESERVED_FOR = timedelta(hours=1)
# Gateways refuse smaller payments.
SMALLEST_PAYMENT = 1000
# No letters or digits that look alike.
CODE_LETTERS = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'


class SubscriptionService:
    # Access -------------------------------------------------------------
    @staticmethod
    def required():
        return settings.subscription_required()

    def can_sell(self, plan):
        """Never sell access while everything is free. Only a plan that costs
        something needs a gateway."""
        return self.required() and (plan.price == 0 or get_gateway() is not None)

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
        """Apply the access rule to a visitor, signed in or not. Admins need a
        subscription like everyone else."""
        if user.is_authenticated and not AuthService.needs_verification(user):
            if not self.required() or self.is_subscriber(user.id):
                return True
        daily = book_service.daily()
        return daily is not None and daily.id == book_id

    def offline_until(self, user):
        """When a copy saved now must stop working."""
        now = datetime.utcnow()
        month = now + timedelta(days=30)
        if not self.required():
            return month
        until = self.access_until(user.id) if self.is_subscriber(user.id) else None
        # Without a subscription this can only be the free title of the day.
        return min(month, until) if until else now + timedelta(days=1)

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

    def trial_offered(self, user):
        """One trial, for confirmed members who never had access before."""
        return (
            self.required() and settings.trial_days() > 0
            and not AuthService.needs_verification(user)
            and Subscriptions.query.filter_by(user_id=user.id).first() is None
        )

    def start_trial(self, user):
        with transaction() as session:
            session.query(Users.id).filter_by(id=user.id).with_for_update().one()
            if not self.trial_offered(user):
                return False
            self._add_period(session, user.id, settings.trial_days(), is_trial=True)
        return True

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

    @staticmethod
    def free_plans_taken(user_id):
        """Ids of the free plans this member has had. Each can be taken once,
        or one member could go on adding free days for ever."""
        orders = Orders.query.filter_by(user_id=user_id, gateway='free', status=Orders.PAID)
        return {order.plan_id for order in orders}

    def offer(self, user):
        """The plans to show a member who just signed up; empty when there is
        nothing this member could get now or needs to."""
        if not self.required() or self.access_until(user.id):
            return []
        return [plan for plan in self.plans() if self.can_sell(plan)]

    def find_coupon(self, code, user_id, lock=False):
        """Return a coupon this member can use now, or None."""
        query = Coupons.active().filter_by(code=(code or '').strip().upper())
        coupon = (query.with_for_update() if lock else query).first()
        now = datetime.utcnow()
        if coupon is None or (coupon.expires_at and coupon.expires_at <= now):
            return None
        orders = Orders.query.filter_by(coupon_id=coupon.id)
        if orders.filter_by(user_id=user_id, status=Orders.PAID).first():
            return None
        if coupon.max_uses is not None:
            taken = orders.filter(or_(
                Orders.status == Orders.PAID,
                db.and_(
                    Orders.status == Orders.PENDING, Orders.created_at > now - RESERVED_FOR, Orders.user_id != user_id
                ),
            )).count()
            if taken >= coupon.max_uses:
                return None
        return coupon

    @staticmethod
    def price(plan, coupon):
        """Return ``(amount, discount)`` in toman."""
        if coupon is None or plan.price == 0:
            return plan.price, 0
        if coupon.percent == 100:
            return 0, plan.price
        amount = max(SMALLEST_PAYMENT, plan.price - plan.price * coupon.percent // 100)
        return amount, plan.price - amount

    def open_order(self, user_id, plan, code='', gift=False):
        """Return a new order, or None when the coupon cannot be used or the
        member has had this free plan before."""
        gateway, is_free = get_gateway(), plan.price == 0
        order = Orders(
            token=token_urlsafe(32), user_id=user_id, plan_id=plan.id, plan_name=plan.name,
            days=plan.days, gateway=gateway.name if gateway else 'free', status=Orders.PENDING, is_gift=gift,
        )
        with transaction() as session:
            if is_free:
                code = ''
                # The lock keeps two clicks at once from both getting the plan.
                session.query(Users.id).filter_by(id=user_id).with_for_update().one()
                if plan.id in self.free_plans_taken(user_id):
                    return None
            coupon = self.find_coupon(code, user_id, lock=True) if code else None
            if code and coupon is None:
                return None
            order.amount, order.discount = self.price(plan, coupon)
            order.coupon_id = coupon.id if coupon else None
            if order.amount == 0:
                # Nothing to pay, so no gateway is involved.
                order.gateway, order.status, order.paid_at = 'free' if is_free else 'coupon', Orders.PAID, datetime.utcnow()
            session.add(order)
            session.flush()
            if order.status == Orders.PAID:
                self._hand_over(session, order)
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
                self._hand_over(session, order)
        return order

    def orders_of(self, user_id):
        return Orders.query.filter_by(user_id=user_id).order_by(Orders.id.desc()).limit(20).all()

    def _hand_over(self, session, order):
        """Give what was paid for: days, or the code of a gift."""
        if order.is_gift:
            self._add_gift(session, order.plan_name, order.days, order.user_id, order_id=order.id)
        else:
            self._add_period(session, order.user_id, order.days, order_id=order.id)

    # Gifts --------------------------------------------------------------
    @staticmethod
    def _add_gift(session, name, days, buyer_id, **source):
        code = '-'.join(''.join(choice(CODE_LETTERS) for _ in range(4)) for _ in range(3))
        session.add(Gifts(code=code, name=name, days=days, buyer_id=buyer_id, **source))

    def gift_plans(self):
        """Plans that can be given. A free one is no gift: everyone can take it."""
        return [plan for plan in self.plans() if plan.price and self.can_sell(plan)]

    @staticmethod
    def gifts_of(user_id):
        """Codes this member bought; those an admin made are in the panel."""
        return Gifts.query.filter(Gifts.buyer_id == user_id, Gifts.order_id.isnot(None)).order_by(Gifts.id.desc()).all()

    def make_gifts(self, name, days, count, admin_id):
        with transaction() as session:
            for _ in range(count):
                self._add_gift(session, name, days, admin_id)

    def redeem(self, user_id, code):
        """Turn a code into days for this member; return the gift, or None."""
        letters = ''.join(sign for sign in (code or '').upper() if sign in CODE_LETTERS)
        with transaction() as session:
            gift = Gifts.query.filter_by(
                code='-'.join(letters[start:start + 4] for start in range(0, len(letters), 4)),
                redeemed_at=None, cancelled_at=None,
            ).with_for_update().first()
            if gift is None:
                return None
            gift.redeemed_by, gift.redeemed_at = user_id, datetime.utcnow()
            self._add_period(session, user_id, gift.days, gift_id=gift.id)
        return gift

    @staticmethod
    def cancel_gift(gift_id):
        with transaction():
            gift = Gifts.query.filter_by(id=gift_id).with_for_update().first()
            if gift is None or gift.status != 'ready':
                return False
            gift.cancelled_at = datetime.utcnow()
        return True

    # Reminders ----------------------------------------------------------
    def ending_soon(self, user_id):
        """The end of access when it is at most three days away."""
        until = self.access_until(user_id)
        return until if until and until - datetime.utcnow() <= timedelta(days=3) else None

    @staticmethod
    def trial_reminder():
        """Days from the start of a trial to its letter, as send_reminders below
        counts them, or None when no letter would go out."""
        days = settings.trial_days()
        return days - min(3, days // 2) if days > 1 and mail_enabled() else None

    def send_reminders(self):
        """Write once to each member whose last period is about to end."""
        now, sent = datetime.utcnow(), 0
        due = self._valid().filter(
            Subscriptions.reminded_at.is_(None), Subscriptions.starts_at <= now,
            Subscriptions.ends_at <= now + timedelta(days=3),
        ).all()
        for period in due:
            length = period.ends_at - period.starts_at
            if period.user.deleted_at or self.access_until(period.user_id) > period.ends_at:
                continue
            # A very short trial would otherwise get its reminder on day one.
            if period.ends_at - now > length / 2:
                continue
            kind = 'دورهٔ آزمایشی' if period.is_trial else 'اشتراک'
            if try_mail(
                period.user.email, f'{kind} شما در ورق رو به پایان است',
                f'{kind} شما {jalali_date(period.ends_at)} تمام می‌شود و خودکار تمدید نمی‌شود.\n\n'
                f'برای ادامه، طرح دلخواهتان را اینجا انتخاب کنید:\n{site_url("subscription_bp.plans_view")}',
            ):
                with transaction():
                    period.reminded_at = now
                sent += 1
        return sent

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
