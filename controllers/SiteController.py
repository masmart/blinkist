"""Fixed pages, the contact form, and files for search engines and phones."""
import re

from flask import Response, abort, current_app, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import text

from config import db
from models.Author import Authors
from models.Book import Books
from models.Category import Categories
from models.Collection import Collections
from models.Site import ContactMessages
from models.Topic import Topics
from services import android, pages
from services.limits import allow
from services.mail import site_url, try_mail
from services.sitemap import site_map
from services.text import safe_next
from services.unit_of_work import transaction

EMAIL = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def page_view(slug):
    page = pages.published(slug)
    if page is None:
        abort(404)
    return render_template('views/site/page.html', slug=slug, title=pages.TITLES[slug], page=page)


def contact_view():
    form = {'name': '', 'email': current_user.email if current_user.is_authenticated else '', 'message': ''}
    if request.args.get('about') == 'team':
        form['message'] = 'برای اشتراک گروهی پیام می‌دهم.\nنام سازمان یا تیم: \nتعداد اعضا: '
    status = 200
    if request.method == 'POST':
        form = {name: request.form.get(name, '').strip() for name in form}
        if not form['name'] or len(form['name']) > 255 or not 10 <= len(form['message']) <= 5000:
            flash('نام و پیامی بین ۱۰ تا ۵۰۰۰ نویسه بنویسید.', 'error')
            status = 400
        elif not EMAIL.match(form['email']) or len(form['email']) > 255:
            flash('ایمیل معتبر نیست.', 'error')
            status = 400
        elif not allow(('contact-ip', request.remote_addr)):
            flash('پیام‌های زیادی فرستاده‌اید. یک ساعت دیگر دوباره تلاش کنید.', 'error')
            status = 429
        else:
            with transaction() as session:
                session.add(ContactMessages(**form))
            inbox = current_app.config['CONTACT_EMAIL']
            if inbox:
                try_mail(inbox, 'پیام تازه از فرم تماس ورق', f"{form['name']}\n{form['email']}\n\n{form['message']}")
            flash('پیام شما رسید. جواب را به ایمیلتان می‌فرستیم.', 'success')
            return redirect(url_for('site_bp.contact_view'))
    return render_template('views/site/contact.html', page=pages.published('contact'), form=form), status


def site_map_view():
    """Every public page of the site for people; ``sitemap_view`` is for search engines."""
    return render_template('views/site/sitemap.html', **site_map())


def android_view():
    app = android.current()
    if app is None:
        abort(404)
    return render_template('views/site/android.html', app=app)


def android_file_view():
    app = android.current()
    link = app and android.download_link(app)
    if not link:
        abort(404)
    response = redirect(link)
    response.headers['Cache-Control'] = 'no-store'  # The link expires, and the next version has another.
    return response


def cookies_view():
    """Keep in this browser whether its visits may be recorded."""
    flash('انتخاب کوکی‌ها ذخیره شد.', 'success')
    response = redirect(safe_next('main'))
    if 'analytics' in request.form:
        response.delete_cookie('analytics')
    else:
        response.set_cookie(
            'analytics', 'off', max_age=365 * 86400, samesite='Lax', secure=current_app.config['SESSION_COOKIE_SECURE'],
        )
        for name in ('_clck', '_clsk'):
            response.delete_cookie(name)
        # Google keeps its cookies on the site's top domain, not on this host.
        host = request.host.split(':')[0]
        domains = {None, host, '.'.join(host.split('.')[-2:])} if '.' in host else {None}
        for name in request.cookies:
            if name == '_ga' or name.startswith('_ga_'):
                for domain in domains:
                    response.delete_cookie(name, domain=domain)
    return response


def health_view():
    db.session.execute(text('SELECT 1'))
    return jsonify({'status': 'ok'})


def robots_view():
    lines = ['User-agent: *'] + [
        f'Disallow: {path}' for path in ('/admin/', '/api/', '/dashboard/', '/user/', '/book/*/reader/', '/subscription/')
    ] + [f"Sitemap: {site_url('site_bp.sitemap_view')}"]
    return Response('\n'.join(lines) + '\n', mimetype='text/plain')


def sitemap_view():
    # One link sets the address; the rest reuse it, as there can be thousands.
    home = site_url('main')
    base = home.rstrip('/')
    links = [(home, None)]
    for endpoint in ('category_bp.category_list_view', 'author_bp.index', 'topic_bp.index', 'site_bp.contact_view', 'site_bp.site_map_view'):
        links.append((base + url_for(endpoint), None))
    if android.current():
        links.append((base + url_for('site_bp.android_view'), None))
    for slug in pages.published_slugs() - {'contact'}:
        links.append((base + url_for(f'site_bp.{slug}'), None))
    for model, endpoint, argument, field in (
        (Books, 'book_bp.book_view', 'book_slug', 'slug'),
        (Categories, 'category_bp.category_view', 'category_slug', 'slug'),
        (Collections, 'collection_bp.collection_view', 'slug', 'slug'),
        (Topics, 'topic_bp.show', 'topic_id', 'id'),
        (Authors, 'author_bp.show', 'author_id', 'id'),
    ):
        for key, updated in model.active().with_entities(getattr(model, field), model.updated_at):
            links.append((base + url_for(endpoint, **{argument: key}), updated))
    # The format allows at most 50,000 links in a file.
    body = render_template('views/site/sitemap.xml', links=links[:50000])
    return Response(body, mimetype='application/xml')


def manifest_view():
    # Browsers keep pictures for a week; raise ``v`` here and in the templates when an icon changes.
    icon = lambda name, size, **extra: {
        'src': url_for('static', filename=f'images/{name}.png', v=2), 'sizes': f'{size}x{size}', 'type': 'image/png', **extra
    }
    response = jsonify({
        'name': 'ورق', 'short_name': 'ورق', 'description': 'خلاصهٔ کتاب‌های غیرداستانی',
        'lang': 'fa', 'dir': 'rtl', 'start_url': '/dashboard/', 'scope': '/', 'display': 'standalone',
        'background_color': '#ffffff', 'theme_color': '#113149',
        'icons': [icon('icon-192', 192), icon('icon-512', 512), icon('icon-mask-512', 512, purpose='maskable')],
    })
    response.mimetype = 'application/manifest+json'
    return response


def worker_view():
    """Served from the root, so that the worker covers the whole site."""
    response = current_app.send_static_file('js/sw.js')
    response.headers['Cache-Control'] = 'no-cache'
    return response


def offline_view():
    return render_template('views/site/offline.html')
