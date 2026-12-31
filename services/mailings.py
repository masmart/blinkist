"""Letters that members turn on in their settings.

``flask send-mail`` runs every few minutes: it writes the letters that are due
and sends what is waiting. Nobody gets one without having asked for it.
"""
from datetime import datetime, timedelta

from flask import current_app
from itsdangerous import BadSignature, URLSafeSerializer
from sqlalchemy import literal
from sqlalchemy.exc import IntegrityError

from models.Mailing import MailDeliveries, Mailings
from models.User import Users
from services.books import TEHRAN, book_service
from services.mail import mail_enabled, site_url, try_mail
from services.text import day_name, fa_digits, jalali_date
from services.unit_of_work import transaction

# kind: (name, how often, what it is)
LIBRARY = {
    'daily': ('کتاب امروز', 'روزانه', 'کتاب رایگان هر روز را با ایمیل بگیرید'),
    'weekly': ('هفتهٔ پیش رو', 'هفتگی', 'ببینید هفتهٔ بعد کدام کتاب‌ها رایگان می‌شوند'),
    'monthly': ('پرطرفدارهای ماه', 'ماهانه', 'کتاب‌هایی که این روزها در ورق بیشتر خوانده می‌شوند'),
}
OCCASIONAL = {
    'news': ('خبرهای ورق', 'گاهی', 'از امکانات تازه و تغییرهای ورق زودتر باخبر شوید'),
    'surveys': ('نظرسنجی‌ها', 'گاهی', 'با نظرتان کمک کنید ورق بهتر شود'),
    'offers': ('پیشنهادها', 'گاهی', 'تخفیف‌ها و پیشنهادهای ویژه را بگیرید'),
}
KINDS = {**LIBRARY, **OCCASIONAL}
# Automatic letters leave in the morning, never at night.
MORNING = 8
# A letter that some address keeps refusing is given up after this many tries.
MAX_ROUNDS = 3


def chosen(user):
    return [kind for kind in KINDS if kind in (user.letters or '').split(',')]


def choose(user, kinds):
    with transaction():
        user.letters = ','.join(kind for kind in KINDS if kind in kinds)


def readers(kind):
    """Members who want this kind and whose address is confirmed."""
    wanted = literal(',') + Users.letters + ','
    query = Users.allowed().filter(wanted.like(f'%,{kind},%'))
    # An admin's address comes from the command line and needs no confirming.
    return query.filter(Users.email_verified_at.isnot(None) | Users.is_admin.is_(True))


# Leaving --------------------------------------------------------------------
def _signer():
    return URLSafeSerializer(current_app.config['SECRET_KEY'], salt='letters')


def reader_of(token):
    try:
        user_id = _signer().loads(token)
    except BadSignature:
        return None
    return Users.active().filter_by(id=user_id).first()


def send_one(user, kind, subject, body):
    leave = site_url('user_bp.letters_off_view', token=_signer().dumps(user.id))
    return try_mail(
        user.email, subject,
        f'{body}\n\n—\nاین نامه را گرفتید چون «{KINDS[kind][0]}» را در تنظیمات ورق روشن کرده‌اید. برای خاموش کردن:\n{leave}',
        headers={'List-Unsubscribe': f'<{leave}>', 'List-Unsubscribe-Post': 'List-Unsubscribe=One-Click'},
    )


# Automatic letters ----------------------------------------------------------
def _line(book):
    return f'«{book.title}» از {book.author_name}\n{book.tagline}\n{site_url("book_bp.book_view", book_slug=book.slug)}'


def _daily_letter():
    book = book_service.daily()
    return book and (f'کتاب رایگان امروز: {book.title}', f'امروز این کتاب برای همه باز است:\n\n{_line(book)}')


def _weekly_letter():
    today, lines = book_service.today(), []
    for number in range(7):
        day = today + timedelta(days=number)
        book = book_service.settle_day(day)
        if book is not None:
            lines.append(f'{day_name(day)}\n{_line(book)}')
    return lines and ('کتاب‌های رایگان این هفته در ورق', 'هر روز یکی از این کتاب‌ها برای همه باز است:\n\n' + '\n\n'.join(lines))


def _monthly_letter():
    books = book_service.in_demand(10)
    lines = [f'{fa_digits(place)}. {_line(book)}' for place, book in enumerate(books, 1)]
    return lines and ('پرطرفدارهای این ماه در ورق', 'این کتاب‌ها این روزها بیشتر خوانده و ذخیره می‌شوند:\n\n' + '\n\n'.join(lines))


def write_due(now=None):
    """Write today's automatic letters that do not exist yet."""
    now = now or datetime.now(TEHRAN)
    if now.hour < MORNING:
        return
    today = now.date()
    saturday = today - timedelta(days=(today.weekday() - 5) % 7)
    month = jalali_date(datetime(today.year, today.month, today.day, 12)).split(' ', 1)[1]
    for kind, period, write in (
        ('daily', today.isoformat(), _daily_letter),
        ('weekly', saturday.isoformat(), _weekly_letter),
        ('monthly', month, _monthly_letter),
    ):
        if Mailings.query.filter_by(kind=kind, period=period).first():
            continue
        letter = write()
        if not letter:
            continue
        try:
            with transaction() as session:
                session.add(Mailings(kind=kind, period=period, subject=letter[0][:255], body=letter[1]))
        except IntegrityError:
            pass  # Another run came first.


def queue(kind, subject, body):
    mailing = Mailings(kind=kind, subject=subject, body=body)
    with transaction() as session:
        session.add(mailing)
    return mailing


def stop(mailing):
    with transaction():
        mailing.finished_at = mailing.finished_at or datetime.utcnow()


def send_waiting():
    """Send every open letter to those who have not had it; return how many left."""
    if not mail_enabled():
        return 0
    sent = 0
    for mailing_id, in Mailings.query.filter_by(finished_at=None).order_by(Mailings.id).with_entities(Mailings.id).all():
        mailing = Mailings.query.filter_by(id=mailing_id).one()
        had = MailDeliveries.query.filter_by(mailing_id=mailing_id).with_entities(MailDeliveries.user_id)
        missed = False
        for user_id, in readers(mailing.kind).filter(Users.id.notin_(had)).order_by(Users.id).with_entities(Users.id).all():
            # Read again: an admin may have stopped it, or the member turned it off.
            open_still = Mailings.query.filter_by(id=mailing_id, finished_at=None).populate_existing().first()
            if open_still is None:
                break
            user = readers(mailing.kind).filter(Users.id == user_id).populate_existing().first()
            if user is None:
                continue
            if send_one(user, mailing.kind, mailing.subject, mailing.body):
                with transaction() as session:
                    session.add(MailDeliveries(mailing_id=mailing_id, user_id=user_id))
                sent += 1
            else:
                missed = True
        with transaction():
            mailing.rounds += 1
            if not missed or mailing.rounds >= MAX_ROUNDS:
                mailing.finished_at = mailing.finished_at or datetime.utcnow()
    return sent
