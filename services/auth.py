"""Accounts, passwords and sessions."""
from hashlib import sha256
from secrets import compare_digest, token_urlsafe

from flask import current_app
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from models.User import Users
from services.unit_of_work import transaction

HASH_METHOD = 'pbkdf2:sha256:600000'
MIN_PASSWORD_LENGTH = 8
RESET_MAX_AGE = 3600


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
        with transaction():
            # Move accounts with an old, fast hash to the current one.
            if not user.password.startswith(HASH_METHOD + '$'):
                user.password = hash_password(password)
            if not user.session_token:
                user.session_token = token_urlsafe(32)
        return user

    def change_password(self, user, password):
        """Set a new password and sign out every existing session."""
        with transaction():
            user.password = hash_password(password)
            user.session_token = token_urlsafe(32)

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
