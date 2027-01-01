"""Accounts, passwords and sessions."""
from datetime import datetime
from hashlib import sha256
from secrets import compare_digest, token_urlsafe

from flask import current_app
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from models.User import Users
from services.mail import mail_enabled, site_url, try_mail
from services.unit_of_work import transaction

HASH_METHOD = 'pbkdf2:sha256:600000'
MIN_PASSWORD_LENGTH = 8
RESET_MAX_AGE = 3600
VERIFY_MAX_AGE = 3 * 86400


BLOCKED_MESSAGE = 'این حساب مسدود شده است. اگر فکر می‌کنید اشتباهی شده، از صفحهٔ تماس پیام بدهید.'


class AccountBlocked(Exception):
    """The password is right, but an admin has blocked the account."""


def hash_password(password):
    return generate_password_hash(password, method=HASH_METHOD, salt_length=16)


# Checked when an email is unknown, so both cases take about the same time.
_DUMMY_HASH = hash_password('unknown-account')


class AuthService:
    def find_by_email(self, email):
        email = (email or '').strip().lower()
        return Users.active().filter(func.lower(Users.email) == email).order_by(Users.id).first()

    def register(self, email, password, client_ip, is_admin=False):
        """Create an account, or return None when the email is taken."""
        email = email.strip().lower()
        if Users.query.filter(func.lower(Users.email) == email).first():
            return None
        user = Users(
            email=email,
            password=hash_password(password),
            session_token=token_urlsafe(32),
            is_admin=is_admin,
            # An admin account comes from the command line, not from a visitor.
            email_verified_at=datetime.utcnow() if is_admin else None,
            creator_ip=client_ip,
            updater_ip=client_ip,
        )
        try:
            with transaction() as session:
                session.add(user)
        except IntegrityError:
            return None
        return user

    def authenticate(self, email, password):
        user = self.find_by_email(email)
        if user is None:
            check_password_hash(_DUMMY_HASH, password)
            return None
        if not check_password_hash(user.password, password):
            return None
        if user.blocked_at is not None:
            raise AccountBlocked
        with transaction():
            # Move accounts with an old, fast hash to the current one.
            if not user.password.startswith(HASH_METHOD + '$'):
                user.password = hash_password(password)
            if not user.session_token:
                user.session_token = token_urlsafe(32)
        return user

    # Google --------------------------------------------------------------
    @staticmethod
    def _no_password():
        """Matches nothing, yet differs each time, because reset links depend on it."""
        return '!' + token_urlsafe(32)

    def by_google(self, who, client_ip):
        """Return ``(user, outcome)`` for a visitor whom Google vouches for.

        The outcome is 'known', 'new', 'joined', 'cleared' or, without a user, 'password'.
        """
        user = Users.active().filter_by(google_id=who.id).first()
        outcome = 'known'
        if user is None:
            user = self.find_by_email(who.email)
            if user is None:
                user = self._register_google(who, client_ip)
                return (user, 'new') if user else (None, 'password')
            # Google cannot tell who holds an outside address today, and one
            # account belongs to one Google account.
            if not who.sure or user.google_id:
                return None, 'password'
            outcome = 'joined'
        if user.blocked_at is not None:
            raise AccountBlocked
        with transaction():
            if outcome == 'joined':
                user.google_id = who.id
                if user.email_verified_at is None and user.has_password:
                    # Anybody could have signed up with this address. Its owner
                    # is here now, so whoever knows the password must not stay.
                    user.password = self._no_password()
                    user.session_token = token_urlsafe(32)
                    outcome = 'cleared'
                user.email_verified_at = user.email_verified_at or datetime.utcnow()
            if not user.session_token:
                user.session_token = token_urlsafe(32)
        return user, outcome

    def _register_google(self, who, client_ip):
        if Users.query.filter(func.lower(Users.email) == who.email).first():
            return None
        user = Users(
            email=who.email, full_name=who.name or None, google_id=who.id, password=self._no_password(),
            session_token=token_urlsafe(32), email_verified_at=datetime.utcnow() if who.sure else None,
            creator_ip=client_ip, updater_ip=client_ip,
        )
        try:
            with transaction() as session:
                session.add(user)
        except IntegrityError:
            return None
        return user

    # Email address -------------------------------------------------------
    @staticmethod
    def needs_verification(user):
        """Without a mail server nobody could confirm, so nobody has to."""
        return mail_enabled() and user.email_verified_at is None and not user.is_admin

    @staticmethod
    def _verifier():
        return URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt='verify-email')

    def send_verification(self, user):
        link = site_url('user_bp.verify_view', token=self._verifier().dumps([user.id, user.email]))
        return try_mail(
            user.email, 'تأیید ایمیل در ورق',
            f'برای تأیید ایمیل خود، این پیوند را تا سه روز دیگر باز کنید:\n\n{link}\n\n'
            'اگر شما در ورق ثبت‌نام نکرده‌اید، این نامه را نادیده بگیرید.',
        )

    def verify(self, token):
        """Confirm the address inside the token, or return None."""
        try:
            user_id, email = self._verifier().loads(token, max_age=VERIFY_MAX_AGE)
        except (BadSignature, ValueError, TypeError):
            return None
        user = Users.active().filter_by(id=user_id, email=email).first()
        if user is not None and user.email_verified_at is None:
            with transaction():
                user.email_verified_at = datetime.utcnow()
        return user

    def correct_email(self, user, email):
        """Fix a mistyped address before it is confirmed."""
        email = email.strip().lower()
        if user.email_verified_at is not None or Users.query.filter(
            func.lower(Users.email) == email, Users.id != user.id
        ).first():
            return False
        try:
            with transaction():
                user.email = email
        except IntegrityError:
            return False
        return True

    def _mover(self):
        return URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt='move-email')

    def _is_taken(self, email, user):
        return Users.query.filter(func.lower(Users.email) == email, Users.id != user.id).first() is not None

    def move_email(self, user, email):
        """Change the address: at once without a mail server, else after the
        new address is confirmed. Returns 'done', 'sent', 'taken' or 'failed'."""
        email = email.strip().lower()
        if self._is_taken(email, user):
            return 'taken'
        if not mail_enabled():
            return 'done' if self._set_email(user, email, confirmed=False) else 'taken'
        link = site_url('user_bp.move_email_view', token=self._mover().dumps([user.id, user.email, email]))
        sent = try_mail(
            email, 'تغییر ایمیل حساب ورق',
            f'برای این که این ایمیل، ایمیل حساب شما در ورق شود، پیوند زیر را تا یک ساعت دیگر باز کنید:\n\n{link}\n\n'
            'اگر شما این را نخواسته‌اید، این نامه را نادیده بگیرید.',
        )
        return 'sent' if sent else 'failed'

    def finish_move(self, token):
        """Follow a link from ``move_email``; None when it is old or used."""
        try:
            user_id, old, new = self._mover().loads(token, max_age=RESET_MAX_AGE)
        except (BadSignature, ValueError, TypeError):
            return None
        user = Users.allowed().filter_by(id=user_id, email=old).first()
        if user is None or self._is_taken(new, user) or not self._set_email(user, new, confirmed=True):
            return None
        return user

    @staticmethod
    def _set_email(user, email, confirmed):
        try:
            with transaction():
                user.email = email
                user.email_verified_at = datetime.utcnow() if confirmed else None
        except IntegrityError:
            return False
        return True

    def change_password(self, user, password):
        """Set a new password and sign out every existing session."""
        with transaction():
            user.password = hash_password(password)
            user.session_token = token_urlsafe(32)

    def confirm_by_reset(self, user):
        """Opening a reset link proves the address too."""
        with transaction():
            user.email_verified_at = user.email_verified_at or datetime.utcnow()

    def set_blocked(self, user, blocked):
        """A blocked account is signed out everywhere and cannot sign in."""
        with transaction():
            user.blocked_at = datetime.utcnow() if blocked else None
            user.session_token = token_urlsafe(32)

    def set_admin(self, user, is_admin):
        with transaction():
            user.is_admin = is_admin

    def end_all_sessions(self, user):
        with transaction():
            user.session_token = token_urlsafe(32)

    def _serializer(self):
        return URLSafeTimedSerializer(current_app.config['SECRET_KEY'], salt='password-reset')

    @staticmethod
    def _fingerprint(user):
        return sha256(user.password.encode()).hexdigest()[:24]

    def make_reset_token(self, user):
        return self._serializer().dumps([user.id, self._fingerprint(user)])

    def user_for_reset_token(self, token):
        """The token stops working once the password changes."""
        try:
            user_id, fingerprint = self._serializer().loads(token, max_age=RESET_MAX_AGE)
        except (BadSignature, ValueError, TypeError):
            return None
        user = Users.active().filter_by(id=user_id).first()
        if user is None or not compare_digest(fingerprint, self._fingerprint(user)):
            return None
        return user
