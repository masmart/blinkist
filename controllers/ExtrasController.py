"""Members' pages of live classes and infographics."""
from datetime import datetime, timedelta

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from models.Extras import Infographics, Masterclasses, MasterclassSeats
from services.books import LANGUAGES
from services.unit_of_work import transaction

LONGEST = timedelta(days=1)


def _published(books):
    return [book for book in books if book.deleted_at is None and not book.is_draft]


def _dates(item):
    """The coming times of a class: every one with this title and host."""
    same = Masterclasses.active().filter_by(title=item.title, subtitle=item.subtitle, speaker=item.speaker)
    coming = same.filter(Masterclasses.starts_at > datetime.utcnow() - LONGEST).order_by(Masterclasses.starts_at)
    return [other for other in coming if not other.is_over]


@login_required
def masterclasses_view():
    now = datetime.utcnow()
    # The end depends on the length, so the last day is looked at class by class.
    recent = Masterclasses.active().filter(Masterclasses.starts_at > now - LONGEST).order_by(Masterclasses.starts_at).all()
    past = Masterclasses.active().filter(
        Masterclasses.starts_at <= now, Masterclasses.recording_url != ''
    ).order_by(Masterclasses.starts_at.desc()).limit(20).all()
    return render_template(
        'views/dashboard/masterclasses.html', coming=[item for item in recent if not item.is_over],
        past=[item for item in past if item.is_over],
    )


@login_required
def masterclass_view(masterclass_id):
    item = Masterclasses.active().filter_by(id=masterclass_id).first_or_404()
    seat = MasterclassSeats.query.filter_by(masterclass_id=item.id, user_id=current_user.id)
    if request.method == 'POST':
        action = request.form.get('action')
        if action not in ('join', 'leave'):
            abort(400)
        if action == 'leave':
            with transaction():
                seat.delete()
            flash('ثبت‌نام شما در این کلاس لغو شد.', 'success')
        elif item.is_over:
            flash('این کلاس برگزار شده است.', 'error')
        else:
            try:
                with transaction() as session:
                    session.add(MasterclassSeats(masterclass_id=item.id, user_id=current_user.id))
            except IntegrityError:
                pass  # A second click.
            flash('جای شما در این کلاس ثبت شد.', 'success')
        return redirect(url_for('dashboard_bp.masterclass_view', masterclass_id=masterclass_id))
    dates = _dates(item)
    seats = {row.masterclass_id for row in MasterclassSeats.query.filter(
        MasterclassSeats.user_id == current_user.id, MasterclassSeats.masterclass_id.in_([other.id for other in dates]),
    )}
    return render_template(
        'views/dashboard/masterclass.html', item=item, dates=dates, seats=seats,
        language=LANGUAGES.get(item.language, LANGUAGES['fa'])[0],
        parts=[part for part in (
            ('before', 'آماده شوید', 'پیش از کلاس این کتاب‌ها را بخوانید', _published(item.books_before)),
            ('after', 'مرور کنید', 'بعد از کلاس با این کتاب‌ها ادامه دهید', _published(item.books_after)),
        ) if part[3]],
    )


@login_required
def infographics_view():
    items = Infographics.active().order_by(Infographics.id.desc()).paginate(
        page=request.args.get('page', 1, type=int), per_page=24, error_out=False
    )
    return render_template('views/dashboard/infographics.html', items=items)


@login_required
def infographic_view(infographic_id):
    item = Infographics.active().filter_by(id=infographic_id).first_or_404()
    book = item.book if item.book and item.book.deleted_at is None and not item.book.is_draft else None
    return render_template('views/dashboard/infographic.html', item=item, book=book)
