"""Admin pages for classes, infographics, gifts, letters and connection checks."""
from datetime import datetime, time, timedelta
from types import SimpleNamespace
from urllib.parse import urlsplit

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func, or_

from controllers.AdminController import MAX_DAYS, _apply, _chosen, _file_errors, _invalid, _missing, _optional, _page, _text, _upload
from models.Book import Books
from models.Extras import Infographics, Masterclasses, MasterclassSeats
from models.Mailing import ConnectionChecks, MailDeliveries, Mailings
from models.Subscription import Gifts
from models.User import Users
from services import mailings
from services.books import TEHRAN, book_service
from services.mail import mail_enabled
from services.storage import IMAGE_EXTENSIONS
from services.subscriptions import subscription_service
from services.text import day_name, like_pattern, normalize_query
from services.unit_of_work import transaction

DAYS_AHEAD = 366
MOST_GIFTS = 200


# Masterclasses --------------------------------------------------------------
def masterclasses_view():
    items = _page(Masterclasses.kept().order_by(Masterclasses.starts_at.desc(), Masterclasses.id.desc()))
    seats = dict(MasterclassSeats.query.filter(
        MasterclassSeats.masterclass_id.in_([item.id for item in items.items])
    ).with_entities(MasterclassSeats.masterclass_id, func.count()).group_by(MasterclassSeats.masterclass_id).all())
    return render_template('admin/masterclasses.html', items=items, seats=seats)


def _tehran(moment):
    """A stored UTC time as its day and clock in Tehran."""
    local = moment + TEHRAN.utcoffset(None)
    return local.date(), local.strftime('%H:%M')


def _https(value):
    parts = urlsplit(value)
    return not value or (parts.scheme == 'https' and bool(parts.netloc))


def masterclass_edit_view():
    item = _optional(Masterclasses)
    today = book_service.today()
    day, clock = _tehran(item.starts_at) if item else (None, '18:00')
    days = [today + timedelta(days=number) for number in range(DAYS_AHEAD)]
    if day and day not in days:
        days = sorted(days + [day])
    context = {
        'days': [(value, day_name(value)) for value in days], 'colors': Masterclasses.COLORS,
        'seats': MasterclassSeats.query.filter_by(masterclass_id=item.id).order_by(
            MasterclassSeats.created_at
        ).all() if item else [],
    }
    if request.method == 'GET':
        blank = SimpleNamespace(id=None, is_draft=True, minutes=60, color='purple')
        return render_template('admin/masterclass_edit.html', item=item or blank, day=day, clock=clock, **context)

    values = {
        'title': _text('title', 255), 'subtitle': _text('subtitle', 255), 'speaker': _text('speaker', 255),
        'description': _text('description'), 'minutes': request.form.get('minutes', type=int),
        'color': _text('color'), 'join_url': _text('join-url', 2083), 'recording_url': _text('recording-url', 2083),
        'is_draft': 'published' not in request.form,
    }
    day = {value.isoformat(): value for value in days}.get(_text('day'))
    clock = _text('clock')
    errors = _missing({'عنوان': values['title'], 'مدرس': values['speaker'], 'توضیح': values['description'], 'روز': day})
    try:
        moment = time.fromisoformat(clock)
    except ValueError:
        errors.append('ساعت شروع را درست وارد کنید.')
    if values['minutes'] not in range(5, 601):
        errors.append('مدت کلاس باید بین ۵ تا ۶۰۰ دقیقه باشد.')
    if values['color'] not in Masterclasses.COLORS:
        errors.append('یکی از رنگ‌ها را انتخاب کنید.')
    if not _https(values['join_url']) or not _https(values['recording_url']):
        errors.append('پیوندها باید کامل باشند و با https شروع شوند.')
    errors += _file_errors('speaker-image', IMAGE_EXTENSIONS, label='عکس مدرس')
    if errors:
        typed = SimpleNamespace(id=item.id if item else None, speaker_image=item.speaker_image if item else None, **values)
        return _invalid('admin/masterclass_edit.html', errors, item=typed, day=day, clock=clock, **context)
    image = _upload('speaker-image', 'MINIO_BOOK_COVER_BUCKET', IMAGE_EXTENSIONS) if request.files.get('speaker-image') else None
    with transaction() as session:
        item = item or Masterclasses()
        _apply(item, values)
        item.starts_at = datetime.combine(day, moment) - TEHRAN.utcoffset(None)
        if image:
            item.speaker_image = image
        session.add(item)
    flash('کلاس ذخیره شد.' if not values['is_draft'] else 'پیش‌نویس کلاس ذخیره شد و در سایت دیده نمی‌شود.', 'success')
    return redirect(url_for('admin_bp.masterclasses_view'))


# Infographics ---------------------------------------------------------------
def infographics_view():
    return render_template('admin/infographics.html', items=_page(Infographics.kept().order_by(Infographics.id.desc())))


def infographic_edit_view():
    item = _optional(Infographics)
    if request.method == 'GET':
        return render_template(
            'admin/infographic_edit.html', item=item or SimpleNamespace(id=None, is_draft=True),
            books=[item.book] if item and item.book else [],
        )
    values = {
        'title': _text('title', 255), 'description': _text('description'), 'is_draft': 'published' not in request.form,
    }
    errors = _missing({'عنوان': values['title']})
    books = _chosen(Books, 'book', errors)
    errors += _file_errors('image', IMAGE_EXTENSIONS, required=item is None, label='تصویر')
    if errors:
        typed = SimpleNamespace(id=item.id if item else None, image=item.image if item else None, **values)
        return _invalid('admin/infographic_edit.html', errors, item=typed, books=books)
    image = _upload('image', 'MINIO_BOOK_COVER_BUCKET', IMAGE_EXTENSIONS) if request.files.get('image') else None
    with transaction() as session:
        item = item or Infographics()
        _apply(item, values)
        item.book_id = books[0].id if books else None
        if image:
            item.image = image
        session.add(item)
    flash('اینفوگرافیک ذخیره شد.', 'success')
    return redirect(url_for('admin_bp.infographics_view'))


# Gifts ----------------------------------------------------------------------
def gifts_view():
    if request.method == 'POST':
        name = _text('name', 255) or 'هدیهٔ ورق'
        days, count = request.form.get('days', type=int), request.form.get('count', type=int)
        if days not in range(1, MAX_DAYS + 1) or count not in range(1, MOST_GIFTS + 1):
            flash('تعداد روز باید بین ۱ تا ۳۶۶۰ و تعداد کد بین ۱ تا ۲۰۰ باشد.', 'error')
        else:
            subscription_service.make_gifts(name, days, count, current_user.id)
            flash('کدها ساخته شدند و بالای فهرست هستند.', 'success')
        return redirect(url_for('admin_bp.gifts_view'))
    query = normalize_query(request.args.get('q'))
    found = Gifts.query.order_by(Gifts.id.desc())
    if query:
        pattern = like_pattern(query)
        people = Users.query.filter(Users.email.ilike(pattern, escape='\\')).with_entities(Users.id)
        found = found.filter(or_(
            Gifts.code.ilike(pattern, escape='\\'), Gifts.name.ilike(pattern, escape='\\'),
            Gifts.buyer_id.in_(people), Gifts.redeemed_by.in_(people),
        ))
    return render_template('admin/gifts.html', items=_page(found), query=query)


def gift_cancel_view(gift_id):
    if subscription_service.cancel_gift(gift_id):
        flash('کد باطل شد. اگر پولی باید برگردد، آن را در پنل درگاه انجام دهید.', 'success')
    else:
        flash('این کد قبلاً استفاده یا باطل شده است.', 'error')
    return redirect(url_for('admin_bp.gifts_view'))


# Letters --------------------------------------------------------------------
def letters_view():
    form, status = SimpleNamespace(kind='news', subject='', body=''), 200
    if request.method == 'POST':
        form = SimpleNamespace(kind=_text('kind'), subject=' '.join(_text('subject', 255).split()), body=_text('body', 20000))
        action, errors = request.form.get('action'), _missing({'موضوع': _text('subject'), 'متن': _text('body')})
        if form.kind not in mailings.OCCASIONAL or action not in ('test', 'send'):
            abort(400)
        if not mail_enabled():
            errors.append('سرور ایمیل وصل نیست و چیزی فرستاده نمی‌شود.')
        for error in errors:
            flash(error, 'error')
        if errors:
            status = 400
        elif action == 'test':
            if mailings.send_one(current_user, form.kind, form.subject, form.body):
                flash('نمونه به ایمیل خودتان فرستاده شد. اگر خوب است، «فرستادن به همه» را بزنید.', 'success')
            else:
                flash('نمونه فرستاده نشد. تنظیم سرور ایمیل را بررسی کنید.', 'error')
        else:
            mailings.queue(form.kind, form.subject, form.body)
            flash('نامه در صف است و تا ده دقیقهٔ دیگر فرستادنش شروع می‌شود.', 'success')
            return redirect(url_for('admin_bp.letters_view'))
    items = _page(Mailings.query.order_by(Mailings.id.desc()))
    sent = dict(MailDeliveries.query.filter(
        MailDeliveries.mailing_id.in_([item.id for item in items.items])
    ).with_entities(MailDeliveries.mailing_id, func.count()).group_by(MailDeliveries.mailing_id).all())
    return render_template(
        'admin/letters.html', items=items, sent=sent, form=form, kinds=mailings.KINDS, occasional=mailings.OCCASIONAL,
        readers={kind: mailings.readers(kind).count() for kind in mailings.KINDS}, enabled=mail_enabled(),
    ), status


def letter_stop_view(mailing_id):
    mailings.stop(Mailings.query.filter_by(id=mailing_id).first_or_404())
    flash('فرستادن این نامه متوقف شد.', 'success')
    return redirect(url_for('admin_bp.letters_view'))


# Connection checks ----------------------------------------------------------
def checks_view():
    query = normalize_query(request.args.get('q')).upper()
    found = ConnectionChecks.query.order_by(ConnectionChecks.id.desc())
    if query:
        found = found.filter(ConnectionChecks.code == query)
    return render_template('admin/checks.html', items=_page(found), query=query)
