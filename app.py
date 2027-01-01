from flask import Flask, render_template, request, send_from_directory, session
from flask_login import current_user
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

from config import db, get_config, login_manager

from datetime import datetime
import os

csrf = CSRFProtect()
migrate = Migrate()


def create_app(config_name=None, config_overrides=None):
    """Create and configure a Varaq application instance."""
    app = Flask(__name__)
    app.config.from_object(get_config(config_name))
    if config_overrides:
        app.config.update(config_overrides)

    from services.payments import check_configuration
    check_configuration(app)

    if app.config['TRUSTED_PROXIES']:
        hops = app.config['TRUSTED_PROXIES']
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=hops, x_proto=hops, x_host=hops)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    migrate.init_app(app, db)
    login_manager.login_view = 'user_bp.login_view'
    login_manager.login_message = 'برای ادامه وارد حساب خود شوید.'

    register_blueprints(app)
    register_routes(app)
    register_template_helpers(app)
    register_error_pages(app)
    register_headers(app)

    from cli import register_commands
    register_commands(app)
    return app


def register_blueprints(app):
    from routes.admin_bp import admin_bp
    from routes.author_bp import author_bp
    from routes.book_bp import book_bp
    from routes.collection_bp import collection_bp
    from routes.category_bp import category_bp
    from routes.topic_bp import topic_bp
    from routes.shelf_bp import shelf_bp
    from routes.start_bp import start_bp
    from routes.user_bp import user_bp
    from routes.dashboard_bp import dashboard_bp
    from routes.api_bp import api_bp
    from routes.app_bp import app_bp
    from routes.upload_bp import upload_bp
    from routes.site_bp import site_bp
    from routes.subscription_bp import subscription_bp
    from controllers.SubscriptionController import callback_view
    from controllers.UserController import letters_off_view

    blueprints = (
        (admin_bp, '/admin'),
        (author_bp, '/author'),
        (book_bp, '/book'),
        (collection_bp, '/collection'),
        (category_bp, '/category'),
        (topic_bp, '/topic'),
        (user_bp, '/user'),
        (start_bp, '/start'),
        (dashboard_bp, '/dashboard'),
        (shelf_bp, '/shelves'),
        (api_bp, '/api'),
        (app_bp, '/api/v1'),
        (upload_bp, '/upload'),
        (subscription_bp, '/subscription'),
        (site_bp, None),
    )
    for blueprint, prefix in blueprints:
        app.register_blueprint(blueprint, url_prefix=prefix)
    # Mail programs switch letters off with a POST of their own.
    csrf.exempt(letters_off_view)
    # Payment gateways post back without our CSRF token.
    csrf.exempt(callback_view)
    # The app signs in with a token and its views ignore cookies.
    csrf.exempt(app_bp)


def register_routes(app):
    from models.Category import Categories
    from models.Collection import Collections
    from services.books import book_service

    @app.route('/')
    def main():
        popular = book_service.popular(20)
        shelf = popular[:12]
        # Books are ordered by popularity, so their authors are too.
        authors = list({book.primary_author.id: book.primary_author for book in popular if book.primary_author}.values())
        return render_template(
            'views/main/main.html',
            categories=Categories.active().order_by(Categories.name).all(),
            daily=book_service.daily(),
            popular=popular,
            shelf=shelf,
            samples=book_service.samples(shelf),
            authors=authors,
            collections=Collections.active().order_by(Collections.created_at.desc()).limit(10).all(),
            totals=book_service.totals(),
        )

    @app.route('/shelf')
    def shelf():
        """The landing page's book carousel for one category, as a piece of HTML."""
        slug = request.args.get('category')
        if slug:
            category = Categories.active().filter_by(slug=slug).first_or_404()
            books = book_service.trending(category.id, 12)
        else:
            books = book_service.popular(12)
        return render_template('components/home/shelf.html', shelf=books, samples=book_service.samples(books))

    @app.route('/favicon.ico')
    def favicon():
        return send_from_directory(
            os.path.join(app.root_path, 'static'),
            'images/favicon.ico',
            mimetype='image/vnd.microsoft.icon',
        )


def register_template_helpers(app):
    from models.Category import Categories
    from services import menu
    from services.catalogue import catalogue
    from services.settings import socials
    from services import android, google
    from services.storage import AUDIO_ACCEPT, cover_url, media_url
    from services.text import day_and_hour, fa_digits, format_rating, format_toman, jalali_date, tehran_clock, tehran_day
    from services.auth import AuthService
    from services.mail import site_url
    from services.onboarding import grouped
    from services.pages import footer_links, published_slugs
    from services.seo import plain
    from services.subscriptions import subscription_service

    app.add_template_filter(fa_digits, 'fa')
    app.add_template_filter(format_rating, 'rating')
    app.add_template_filter(format_toman, 'toman')
    app.add_template_filter(jalali_date, 'jalali')
    app.add_template_filter(day_and_hour, 'moment')
    app.add_template_filter(tehran_day, 'day')
    app.add_template_filter(tehran_clock, 'clock')
    app.add_template_filter(media_url, 'media')
    app.add_template_filter(plain, 'plain')
    app.add_template_filter(cover_url, 'cover')

    def membership_offer():
        """Plans for the window that follows a sign-up, once. A member who has to
        confirm the address first sees it after that."""
        if not session.get('offer_membership') or not current_user.is_authenticated:
            return []
        if AuthService.needs_verification(current_user):
            return []
        session.pop('offer_membership')
        return [] if request.blueprint == 'subscription_bp' else subscription_service.offer(current_user)

    @app.context_processor
    def navigation():
        # Callables, so pages without this navigation run no extra queries.
        return {
            'nav_groups': lambda: grouped(Categories.active().order_by(Categories.name).all()),
            'subscription_required': subscription_service.required(),
            'site_root': lambda: site_url('main').rstrip('/'),
            'site_pages': published_slugs,
            'footer_links': footer_links,
            'this_year': lambda: jalali_date(datetime.utcnow()).split()[-1],
            'analytics_on': lambda: request.cookies.get('analytics') != 'off',
            'menu_place': menu.current,
            'needs_verification': lambda: current_user.is_authenticated and AuthService.needs_verification(current_user),
            'ending_soon': lambda: current_user.is_authenticated and subscription_service.required()
            and subscription_service.ending_soon(current_user.id),
            'membership_offer': membership_offer,
            'can_play': lambda: not subscription_service.required() or subscription_service.is_subscriber(current_user.id),
            'site_catalogue': catalogue,
            'site_socials': socials,
            'android_app': android.current,
            'google_enabled': google.enabled,
            'audio_accept': AUDIO_ACCEPT,
        }


def register_headers(app):
    from services import menu
    app.before_request(menu.remember)

    @app.after_request
    def protect(response):
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
        # Reset and payment links carry secrets that other sites must not see.
        response.headers.setdefault('Referrer-Policy', 'same-origin')
        return response


def register_error_pages(app):
    messages = {
        403: ('دسترسی ندارید', 'حساب شما اجازهٔ دیدن این صفحه را ندارد.'),
        404: ('صفحه پیدا نشد', 'این نشانی وجود ندارد یا از ورق برداشته شده است.'),
        413: ('فایل بزرگ است', 'حجم فایل از حد مجاز بیشتر است.'),
        500: ('خطایی رخ داد', 'مشکلی از سمت ماست. کمی بعد دوباره تلاش کنید.'),
    }

    def make_handler(code):
        def handler(_error):
            title, text = messages[code]
            if request.path.startswith('/api/') or request.is_json:
                return {'status': 'error', 'code': 'not_found' if code == 404 else 'failed', 'message': title}, code
            home = 'dashboard_bp.dashboard_view' if code != 500 and current_user.is_authenticated else 'main'
            return render_template('views/error.html', title=title, text=text, home=home, bare=code == 500), code
        return handler

    for code in messages:
        app.register_error_handler(code, make_handler(code))

    @app.errorhandler(CSRFError)
    def csrf_failed(_error):
        if request.is_json:
            return {'status': 'error', 'message': 'نشست منقضی شده است'}, 400
        return render_template(
            'views/error.html', title='فرم منقضی شده است',
            text='صفحه را دوباره باز کنید و فرم را از نو بفرستید.', home='main',
        ), 400


if __name__ == '__main__':
    app = create_app()
    app.run()
