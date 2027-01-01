"""Admin pages about people and the site itself, behind ``require_admin`` too."""
from datetime import datetime, timedelta
import re
from urllib.parse import urlsplit

from flask import abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func, or_

from controllers.AdminController import MAX_DAYS, _page, _text
from models.Activity import ReadingProgress
from models.Author import Authors
from models.Book import Books
from models.Shelf import ShelfBooks, Shelves
from models.Site import DailyPicks
from models.Subscription import Orders, Plans, Subscriptions
from models.User import Users
from services import android, settings
from services.accounts import close_account
from services.auth import AuthService
from services.books import book_service
from services.payments import get_gateway
from services.shelves import shelf_service
from services.storage import cover_url
from services.subscriptions import subscription_service
from services.text import day_name, like_pattern, normalize_query

auth_service = AuthService()
# How far ahead a free book can be chosen, and how many days the list shows.
DAYS_AHEAD, DAYS_SHOWN = 366, 30


# Choosing by search -------------------------------------------------------
def pick_view(kind):
    """Suggestions for the search boxes of the forms."""
    query = normalize_query(request.args.get('q'))
    if kind == 'books':
        found = book_service.search(query, drafts='readable' not in request.args)
        if 'readable' in request.args:
            found = found.filter(Books.id.in_(book_service.readable().with_entities(Books.id)))
        return jsonify([{
            'id': book.id, 'title': book.title, 'image': cover_url(book.cover_image),
            'note': book.author_name + (' · پیش‌نویس' if book.is_draft else ''),
        } for book in found.limit(8)] if query else [])
    if kind == 'authors':
        pattern = like_pattern(query)
        found = Authors.active().filter(or_(
            Authors.name.ilike(pattern, escape='\\'), Authors.original_name.ilike(pattern, escape='\\'),
        )).order_by(Authors.name, Authors.id).limit(8)
        return jsonify([{'id': item.id, 'title': item.name, 'note': item.original_name} for item in found] if query else [])
    abort(404)


# The free book ------------------------------------------------------------
def daily_view():
    today = book_service.today()
    days = [today + timedelta(days=number) for number in range(DAYS_AHEAD)]
    by_name = {day.isoformat(): day for day in days}
    if request.method == 'POST':
        day = by_name.get(request.form.get('day'))
        if day is None:
            flash('یک روز از امروز تا یک سال آینده انتخاب کنید.', 'error')
        elif request.form.get('action') == 'auto':
            book_service.pick(day, None)
            flash(f'{day_name(day)} دوباره خودکار شد.', 'success')
        else:
            book_id = request.form.get('book', type=int)
            if book_service.readable().filter(Books.id == book_id).first() is None:
                flash('یک کتاب منتشرشده که متن دارد انتخاب کنید.', 'error')
            else:
                book_service.pick(day, book_id)
                flash(f'کتاب رایگان {day_name(day)} ذخیره شد.', 'success')
        return redirect(url_for('admin_bp.daily_view'))
    by_hand = {row.day for row in DailyPicks.query.filter(DailyPicks.day >= today, DailyPicks.by_hand.is_(True))}
    shown = sorted(set(days[:DAYS_SHOWN]) | by_hand)
    return render_template(
        'admin/daily.html', today=today, chosen=by_name.get(request.args.get('day'), today),
        days=[(day, day_name(day)) for day in days],
        plan=[(day, day_name(day), book_service.daily(day), day in by_hand) for day in shown],
    )


# Members --------------------------------------------------------------------
USER_FILTERS = (('', 'همه'), ('subscribers', 'مشترک‌ها'), ('admins', 'مدیرها'), ('blocked', 'مسدودها'))


def users_view():
    query, chosen = normalize_query(request.args.get('q')), request.args.get('show', '')
    found = Users.active().order_by(Users.id.desc())
    if query:
        pattern = like_pattern(query)
        found = found.filter(or_(Users.email.ilike(pattern, escape='\\'), Users.full_name.ilike(pattern, escape='\\')))
    now = datetime.utcnow()
    running = Subscriptions.query.filter(
        Subscriptions.revoked_at.is_(None), Subscriptions.starts_at <= now, Subscriptions.ends_at > now
    )
    if chosen == 'subscribers':
        found = found.filter(Users.id.in_(running.with_entities(Subscriptions.user_id)))
    elif chosen == 'admins':
        found = found.filter(Users.is_admin.is_(True))
    elif chosen == 'blocked':
        found = found.filter(Users.blocked_at.isnot(None))
    items = _page(found)
    subscribers = {row.user_id for row in running.filter(Subscriptions.user_id.in_([user.id for user in items.items]))}
    return render_template(
        'admin/users.html', items=items, query=query, chosen=chosen, filters=USER_FILTERS, subscribers=subscribers,
    )


def user_view(user_id):
    user = Users.active().filter_by(id=user_id).first_or_404()
    if request.method == 'POST':
        return _change_user(user, request.form.get('action'))
    return render_template(
        'admin/user.html', user=user, until=subscription_service.access_until(user.id), now=datetime.utcnow(),
        unverified=auth_service.needs_verification(user),
        periods=Subscriptions.query.filter_by(user_id=user.id).order_by(Subscriptions.id.desc()).limit(20).all(),
        orders=Orders.query.filter_by(user_id=user.id).order_by(Orders.id.desc()).limit(20).all(),
        started=ReadingProgress.query.filter_by(user_id=user.id).count(),
        finished=ReadingProgress.query.filter(
            ReadingProgress.user_id == user.id, ReadingProgress.finished_at.isnot(None)
        ).count(),
        shelves=Shelves.query.filter_by(user_id=user.id).count(),
    )


def _change_user(user, action):
    here = redirect(url_for('admin_bp.user_view', user_id=user.id))
    if action == 'grant':
        days = request.form.get('days', type=int)
        if days not in range(1, MAX_DAYS + 1):
            flash('تعداد روز باید بین ۱ تا ۳۶۶۰ باشد.', 'error')
        else:
            subscription_service.grant(user.id, days, current_user.id)
            flash('اشتراک داده شد.', 'success')
        return here
    # The one signed in is an admin, so at least one always remains.
    if user.id == current_user.id:
        flash('این کار روی حساب خودتان ممکن نیست.', 'error')
        return here
    if action in ('admin', 'member'):
        if action == 'admin' and user.blocked_at:
            flash('این حساب مسدود است. اول آن را باز کنید.', 'error')
            return here
        auth_service.set_admin(user, action == 'admin')
        flash('این کاربر حالا مدیر است.' if action == 'admin' else 'دسترسی مدیر گرفته شد.', 'success')
    elif action not in ('block', 'unblock', 'close'):
        abort(400)
    elif user.is_admin:
        flash('این حساب مدیر است. اول دسترسی مدیر را بگیرید.', 'error')
    elif action == 'close':
        close_account(user)
        flash('حساب بسته شد و اطلاعات شخصی آن پاک شد.', 'success')
        return redirect(url_for('admin_bp.users_view'))
    else:
        auth_service.set_blocked(user, action == 'block')
        flash('حساب مسدود شد و از همهٔ دستگاه‌ها بیرون آمد.' if action == 'block' else 'حساب باز شد.', 'success')
    return here


# Shared shelves -------------------------------------------------------------
def shelves_view():
    query = normalize_query(request.args.get('q'))
    count = ShelfBooks.query.with_entities(func.count()).filter(
        ShelfBooks.shelf_id == Shelves.id
    ).correlate(Shelves).scalar_subquery()
    found = Shelves.query.join(Users, Users.id == Shelves.user_id).filter(Shelves.token.isnot(None))
    if query:
        found = found.filter(Shelves.name.ilike(like_pattern(query), escape='\\'))
    found = found.with_entities(Shelves, Users, count).order_by(Shelves.updated_at.desc(), Shelves.id.desc())
    return render_template('admin/shelves.html', items=_page(found), query=query)


def shelf_close_view(shelf_id):
    shelf = Shelves.query.filter_by(id=shelf_id).first_or_404()
    shelf_service.share(shelf, False)
    flash(f'پیوند قفسهٔ «{shelf.name}» بسته شد. قفسه برای صاحبش می‌ماند.', 'success')
    return redirect(url_for('admin_bp.shelves_view'))


# Settings -------------------------------------------------------------------
def android_view():
    """Put the Android app's file on the site, or take it off."""
    if 'withdraw' in request.form:
        android.withdraw()
        flash('فایل اپ اندروید از سایت برداشته شد.', 'success')
        return redirect(url_for('admin_bp.settings_view'))
    uploaded, version = request.files.get('apk'), _text('version')
    try:
        if not uploaded:
            raise ValueError('فایل APK را انتخاب کنید.')
        if not re.fullmatch(r'[0-9]+(\.[0-9]+){0,3}', version):
            raise ValueError('شمارهٔ نسخه را مثل 1.0 بنویسید.')
        android.publish(uploaded, version, request.remote_addr)
    except ValueError as error:
        flash(str(error), 'error')
    else:
        flash('اپ اندروید روی سایت قرار گرفت.', 'success')
    return redirect(url_for('admin_bp.settings_view'))


def settings_view():
    addresses = {key: address for key, _, address in settings.socials()}
    values = {'required': settings.subscription_required(), 'trial_days': settings.trial_days()}
    status = 200
    if request.method == 'POST':
        addresses = {key: _text(key, 255) for key, _ in settings.SOCIALS}
        values = {'required': 'required' in request.form, 'trial_days': request.form.get('trial-days', type=int)}
        errors = [
            f'نشانی «{label}» باید کامل باشد و با https شروع شود.' for key, label in settings.SOCIALS
            if addresses[key] and (urlsplit(addresses[key]).scheme != 'https' or not urlsplit(addresses[key]).netloc)
        ]
        if values['trial_days'] not in range(0, 366):
            errors.append('دورهٔ آزمایشی باید بین ۰ تا ۳۶۵ روز باشد.')
        if not errors:
            settings.save({
                'subscription_required': 'true' if values['required'] else 'false',
                'trial_days': str(values['trial_days']), **addresses,
            })
            flash('تنظیمات ذخیره شد.', 'success')
            return redirect(url_for('admin_bp.settings_view'))
        for error in errors:
            flash(error, 'error')
        status = 400
    return render_template(
        'admin/settings.html', android=android.current(), values=values, addresses=addresses, socials=settings.SOCIALS,
        gateway=get_gateway(), plans=Plans.active().filter_by(on_sale=True).count(),
        free_plans=Plans.active().filter_by(on_sale=True, price=0).count(),
    ), status
