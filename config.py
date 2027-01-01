"""Application configuration and extension instances."""
from os import environ

from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager

db = SQLAlchemy()
login_manager = LoginManager()


def _as_bool(name, default=False):
    return environ.get(name, str(default)).lower() == 'true'


class BaseConfig:
    APP_NAME = 'Varaq'
    SECRET_KEY = environ.get('SECRET_KEY')
    SQLALCHEMY_DATABASE_URI = environ.get(
        'DATABASE_URL', 'postgresql://127.0.0.1:5432/varaq'
    )
    # The database can be on another server; replace connections that were cut.
    SQLALCHEMY_ENGINE_OPTIONS = {'pool_pre_ping': True}
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = int(environ.get('MAX_UPLOAD_MB', '100')) * 1024 * 1024

    # A reader page can stay open for hours; its token lasts as long as the session.
    WTF_CSRF_TIME_LIMIT = None

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = 'Lax'
    # Turn on once the site is served over HTTPS.
    SESSION_COOKIE_SECURE = _as_bool('COOKIE_SECURE')
    REMEMBER_COOKIE_SECURE = _as_bool('COOKIE_SECURE')

    # The public address, such as https://example.com. Used in emails and by
    # search engines; without it the Host header of each request is used.
    SITE_URL = environ.get('SITE_URL', '')
    # How many proxies in front of the app may set X-Forwarded-* headers.
    TRUSTED_PROXIES = int(environ.get('TRUSTED_PROXIES', '0'))

    # Microsoft Clarity project that records visits; empty turns it off.
    CLARITY_ID = ''
    # Google Tag Manager container; its tags are chosen at tagmanager.google.com.
    GTM_ID = ''

    # Sign-in with Google, from console.cloud.google.com/auth/clients; off until both are set.
    GOOGLE_CLIENT_ID = environ.get('GOOGLE_CLIENT_ID', '').strip()
    GOOGLE_CLIENT_SECRET = environ.get('GOOGLE_CLIENT_SECRET', '').strip()

    MAIL_SERVER = environ.get('MAIL_SERVER', '')
    MAIL_PORT = int(environ.get('MAIL_PORT', '587'))
    MAIL_USE_TLS = _as_bool('MAIL_USE_TLS', True)
    MAIL_USERNAME = environ.get('MAIL_USERNAME', '')
    MAIL_PASSWORD = environ.get('MAIL_PASSWORD', '')
    # Contact form messages are also sent here.
    CONTACT_EMAIL = environ.get('CONTACT_EMAIL', '')
    MAIL_FROM = environ.get('MAIL_FROM', 'no-reply@localhost')

    # While false, every member reads everything and nothing is sold.
    SUBSCRIPTION_REQUIRED = _as_bool('SUBSCRIPTION_REQUIRED')
    # Free days a new member can start once. Zero turns the trial off.
    TRIAL_DAYS = int(environ.get('TRIAL_DAYS', '0'))
    PAYMENT_GATEWAY = environ.get('PAYMENT_GATEWAY', '')
    ALLOW_TEST_GATEWAY = False

    MINIO_ENDPOINT = environ.get('MINIO_ENDPOINT', '127.0.0.1:9000')
    # Where browsers reach the storage, when that differs from the server's route.
    MINIO_PUBLIC_ENDPOINT = environ.get('MINIO_PUBLIC_ENDPOINT', '')
    MINIO_PUBLIC_SECURE = _as_bool('MINIO_PUBLIC_SECURE', True)
    MINIO_REGION = environ.get('MINIO_REGION', 'us-east-1')
    MINIO_ACCESS_KEY = environ.get('MINIO_ACCESS_KEY', '')
    MINIO_SECRET_KEY = environ.get('MINIO_SECRET_KEY', '')
    MINIO_AUDIO_BUCKET = environ.get('MINIO_AUDIO_BUCKET', 'audio')
    MINIO_BOOK_COVER_BUCKET = environ.get('MINIO_BOOK_COVER_BUCKET', 'cover')
    MINIO_SECURE = _as_bool('MINIO_SECURE')


class DevelopmentConfig(BaseConfig):
    DEBUG = _as_bool('DEBUG')
    ALLOW_TEST_GATEWAY = True
    SECRET_KEY = BaseConfig.SECRET_KEY or 'dev-only-change-me'


class TestingConfig(BaseConfig):
    TESTING = True
    ALLOW_TEST_GATEWAY = True
    WTF_CSRF_ENABLED = False
    SECRET_KEY = BaseConfig.SECRET_KEY or 'test-only-secret'


class ProductionConfig(BaseConfig):
    CLARITY_ID = environ.get('CLARITY_ID', '101ay12ma0k')
    GTM_ID = environ.get('GTM_ID', 'GTM-NHHCZZP7')
    DEBUG = False
    TESTING = False


CONFIG_BY_NAME = {
    'development': DevelopmentConfig,
    'testing': TestingConfig,
    'production': ProductionConfig,
}


def get_config(name=None):
    """Return the selected config class and validate production secrets."""
    environment = (name or environ.get('FLASK_ENV', 'production')).lower()
    config_class = CONFIG_BY_NAME.get(environment, ProductionConfig)
    if config_class is ProductionConfig and not config_class.SECRET_KEY:
        raise RuntimeError('SECRET_KEY must be set in production')
    return config_class

