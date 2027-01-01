import re
from secrets import choice
import time

from flask import abort, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from flask_wtf import FlaskForm
from sqlalchemy import func
from wtforms import EmailField, PasswordField
from wtforms.validators import InputRequired, Length, Regexp
from werkzeug.security import check_password_hash

from models.Book import Audios
from models.Mailing import ConnectionChecks
from services import google, mailings
from services.accounts import close_account
from services.auth import BLOCKED_MESSAGE, MIN_PASSWORD_LENGTH, AccountBlocked, AuthService
from services.books import LANGUAGES, book_service, reading_languages
from services.limits import allow, forgive
from services.mail import mail_enabled, site_url, try_mail
from services.onboarding import onboarding_service
from services.storage import media_url
from services.subscriptions import CODE_LETTERS, subscription_service
from services.text import fa_digits, safe_next
from services.unit_of_work import transaction


auth_service = AuthService()
# How long a sign-in with Google stands in for the password, in seconds.
FRESH = 15 * 60
SETTINGS_TABS = ('account', 'content', 'letters', 'device', 'gifts')

PASSWORD_HINT = f'رمز عبور باید حداقل {fa_digits(MIN_PASSWORD_LENGTH)} نویسه باشد.'
EMAIL_PATTERN = re.compile(r'^\s*[^@\s]+@[^@\s]+\.[^@\s]+\s*$')
EMAIL_RULES = [
    InputRequired('ایمیل را وارد کنید.'),
    Length(max=255, message='ایمیل بیش از حد طولانی است.'),
    Regexp(EMAIL_PATTERN, message='ایمیل معتبر نیست.'),
]


class LoginForm(FlaskForm):
    email = EmailField('Email', validators=[InputRequired('ایمیل را وارد کنید.')])
    password = PasswordField('Password', validators=[InputRequired('رمز عبور را وارد کنید.')])


class RegisterForm(FlaskForm):
    email = EmailField('Email', validators=EMAIL_RULES)
    password = PasswordField('Password', validators=[
        InputRequired('رمز عبور را وارد کنید.'),
        Length(min=MIN_PASSWORD_LENGTH, max=128, message=PASSWORD_HINT),
    ])


def _flash_errors(form):
    for messages in form.errors.values():
        for message in messages:
            flash(message, 'error')


def _too_many(template, **context):
    flash('تلاش‌ها زیاد شد. کمی بعد دوباره امتحان کنید.', 'error')
    return render_template(template, **context), 429


def login_view():
    if current_user.is_authenticated:
        return redirect(safe_next())
    form = LoginForm()
    if form.validate_on_submit():
        email, address = form.email.data.strip().lower(), request.remote_addr
        pair = ('login-pair', f'{address} {email}')
        if not allow(pair, ('login-ip', address), ('login-account', email)):
            return _too_many('views/user/login.html', form=form, reset_enabled=mail_enabled())
        try:
            user = auth_service.authenticate(email, form.password.data)
        except AccountBlocked:
            flash(BLOCKED_MESSAGE, 'error')
            return render_template('views/user/login.html', form=form, reset_enabled=mail_enabled()), 403
        if user:
            forgive(*pair)
            login_user(user, remember=True)
            return redirect(safe_next())
        flash('ایمیل یا رمز عبور درست نیست.', 'error')
    _flash_errors(form)
    return render_template('views/user/login.html', form=form, reset_enabled=mail_enabled())


def _answers():
    """What the welcome questions chose, to go along with a new account."""
    return {
        'from': request.form.get('from'), 'areas': request.form.getlist('area', type=int)[:50],
        'books': request.form.getlist('book', type=int)[:50],
    }


def _welcome(user, answers):
    """Sign a new member in and lead them on."""
    login_user(user, remember=True)
    session['offer_membership'] = True
    onboarding_service.keep(user, answers['areas'], answers['books'], request.remote_addr)
    if auth_service.needs_verification(user):
        allow(('mail-account', user.id))
        auth_service.send_verification(user)
        return redirect(url_for('user_bp.verify_notice_view'))
    if answers['from'] == 'start':
        flash('حساب شما ساخته شد و پیشنهادها بر اساس پاسخ‌هایتان آماده است.', 'success')
        return redirect(url_for('dashboard_bp.dashboard_view'))
    return redirect(url_for('dashboard_bp.interests_view'))


def google_view():
    """Send the visitor to Google. Members come here too, to prove who they are once more."""
    if not google.enabled():
        abort(404)
    address, kept = google.begin()
    session['google'] = {**kept, 'next': safe_next(), 'answers': _answers()}
    return redirect(address)


def google_callback_view():
    if not google.enabled():
        abort(404)
    kept = session.pop('google', None)
    if request.args.get('error'):  # The visitor changed their mind.
        return redirect(url_for('user_bp.login_view'))
    if not allow(('google-ip', request.remote_addr)):
        flash('تلاش‌ها زیاد شد. کمی بعد دوباره امتحان کنید.', 'error')
        return redirect(url_for('user_bp.login_view'))
    try:
        who = google.finish(kept, request.args.get('state'), request.args.get('code'))
        if current_user.is_authenticated and current_user.google_id != who.id:
            flash('این حساب گوگل به حساب فعلی شما وصل نیست.', 'error')
            return redirect(url_for('user_bp.settings_view'))
        user, outcome = auth_service.by_google(who, request.remote_addr)
    except google.GoogleError as error:
        current_app.logger.warning('Google sign-in failed: %s', error)
        flash('ورود با گوگل انجام نشد. دوباره امتحان کنید یا با ایمیل وارد شوید.', 'error')
        return redirect(url_for('user_bp.login_view'))
    except AccountBlocked:
        flash(BLOCKED_MESSAGE, 'error')
        return redirect(url_for('user_bp.login_view'))
    if user is None:
        flash('با این ایمیل قبلاً حساب ساخته شده است. با ایمیل و رمز عبور وارد شوید.', 'error')
        return redirect(url_for('user_bp.login_view'))
    session['google_at'] = int(time.time())
    if outcome == 'new':
        return _welcome(user, kept['answers'])
    login_user(user, remember=True)
    if outcome == 'cleared':
        flash('حساب شما به گوگل وصل شد. چون ایمیلتان قبلاً تأیید نشده بود، برای امنیت رمز قبلی کنار گذاشته شد. از تنظیمات می‌توانید رمز تازه بگذارید.', 'success')
    return redirect(kept['next'])


def _just_came_from_google():
    return time.time() - session.get('google_at', 0) < FRESH


def register_view():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard_bp.dashboard_view'))
    form = RegisterForm()
    if form.validate_on_submit():
        if not allow(('register-ip', request.remote_addr)):
            return _too_many('views/user/register.html', form=form)
        user = auth_service.register(form.email.data, form.password.data, request.remote_addr)
        if user:
            return _welcome(user, _answers())
        flash('با این ایمیل قبلاً ثبت‌نام شده است.', 'error')
    _flash_errors(form)
    return render_template('views/user/register.html', form=form)


@login_required
def logout_view():
    logout_user()
    return redirect(url_for('main'))


def forgot_view():
    if not mail_enabled():
        abort(404)
    if request.method == 'POST':
        user = auth_service.find_by_email(request.form.get('email'))
        within = allow(('mail-ip', request.remote_addr))
        if user and within and allow(('mail-account', user.id)):
            link = site_url('user_bp.reset_view', token=auth_service.make_reset_token(user))
            try_mail(user.email, 'بازیابی رمز عبور ورق', f'برای انتخاب رمز تازه این پیوند را تا یک ساعت دیگر باز کنید:\n\n{link}\n\nاگر شما این درخواست را نداده‌اید، این نامه را نادیده بگیرید.')
        # The same answer either way, so it does not reveal who has an account.
        flash('اگر این ایمیل ثبت شده باشد، پیوند بازیابی برایش فرستاده می‌شود.', 'success')
        return redirect(url_for('user_bp.login_view'))
    return render_template('views/user/forgot.html')


@login_required
def verify_notice_view():
    """Ask for the confirmation; send it again or fix the address."""
    user = current_user._get_current_object()
    if not auth_service.needs_verification(user):
        return redirect(url_for('dashboard_bp.dashboard_view'))
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        if not allow(('mail-account', user.id), ('mail-ip', request.remote_addr)):
            return _too_many('views/user/verify.html')
        if email != user.email and (
            len(email) > 255 or not EMAIL_PATTERN.match(email) or not auth_service.correct_email(user, email)
        ):
            flash('این ایمیل معتبر نیست یا قبلاً ثبت شده است.', 'error')
        elif auth_service.send_verification(user):
            flash('پیوند تأیید دوباره فرستاده شد.', 'success')
        else:
            flash('الان نمی‌توانیم ایمیل بفرستیم. کمی بعد دوباره تلاش کنید.', 'error')
        return redirect(url_for('user_bp.verify_notice_view'))
    return render_template('views/user/verify.html')


def verify_view(token):
    user = auth_service.verify(token)
    if user is None:
        flash('پیوند تأیید نامعتبر یا منقضی است. وارد شوید و پیوند تازه بگیرید.', 'error')
        return redirect(url_for('user_bp.login_view'))
    flash('ایمیل شما تأیید شد.', 'success')
    # The link may open in another browser than the one that signed up.
    session['offer_membership'] = True
    if current_user.is_authenticated:
        return redirect(url_for('dashboard_bp.interests_view'))
    return redirect(url_for('user_bp.login_view'))


def reset_view(token):
    user = auth_service.user_for_reset_token(token)
    if user is None:
        flash('پیوند بازیابی نامعتبر یا منقضی است.', 'error')
        return redirect(url_for('user_bp.login_view'))
    if request.method == 'POST':
        password = request.form.get('password', '')
        if MIN_PASSWORD_LENGTH <= len(password) <= 128:
            auth_service.change_password(user, password)
            auth_service.confirm_by_reset(user)
            forgive('login-pair', f'{request.remote_addr} {user.email.lower()}')
            flash('رمز عبور تغییر کرد. حالا وارد شوید.', 'success')
            return redirect(url_for('user_bp.login_view'))
        flash(PASSWORD_HINT, 'error')
    return render_template('views/user/reset.html')


@login_required
def settings_view():
    if request.method == 'POST':
        action = request.form.get('action')
        user = current_user._get_current_object()
        if action == 'name':
            with transaction():
                user.full_name = request.form.get('full_name', '').strip()[:255] or None
            flash('نام شما ذخیره شد.', 'success')
        elif action == 'password':
            password = request.form.get('new_password', '')
            if not allow(('login-account', user.email)):
                flash('تلاش‌ها زیاد شد. کمی بعد دوباره امتحان کنید.', 'error')
            elif not user.has_password and not _just_came_from_google():
                flash('برای گذاشتن رمز، یک بار دیگر با گوگل وارد شوید.', 'error')
            elif user.has_password and not check_password_hash(user.password, request.form.get('current_password', '')):
                flash('رمز فعلی درست نیست.', 'error')
            elif not MIN_PASSWORD_LENGTH <= len(password) <= 128:
                flash(PASSWORD_HINT, 'error')
            else:
                auth_service.change_password(user, password)
                login_user(user, remember=True)
                flash('رمز عبور ذخیره شد و دستگاه‌های دیگر خارج شدند.', 'success')
        elif action == 'email':
            _change_email(user)
        elif action == 'sessions':
            auth_service.end_all_sessions(user)
            login_user(user, remember=True)
            flash('از همهٔ دستگاه‌های دیگر خارج شدید.', 'success')
        elif action == 'close':
            if not allow(('login-account', user.email)):
                flash('تلاش‌ها زیاد شد. کمی بعد دوباره امتحان کنید.', 'error')
            elif not check_password_hash(user.password, request.form.get('current_password', '')):
                flash('رمز عبور درست نیست؛ حساب حذف نشد.', 'error')
            elif user.is_admin:
                flash('حساب مدیر از این صفحه حذف نمی‌شود.', 'error')
            else:
                close_account(user)
                logout_user()
                flash('حساب شما حذف شد.', 'success')
                return redirect(url_for('user_bp.login_view'))
        elif action == 'languages':
            picked = [code for code in book_service.languages() if code in request.form.getlist('language')]
            if not picked:
                flash('دست‌کم یک زبان را روشن نگه دارید.', 'error')
            else:
                with transaction():
                    # All of them on is the same as no choice, so languages added later show too.
                    user.languages = None if picked == book_service.languages() else ','.join(picked)
                flash('زبان کتاب‌ها ذخیره شد.', 'success')
            return redirect(url_for('user_bp.settings_view', tab='content'))
        elif action == 'letters':
            mailings.choose(user, request.form.getlist('letter') if 'all' in request.form else [])
            flash('انتخاب ایمیل‌ها ذخیره شد.', 'success')
            return redirect(url_for('user_bp.settings_view', tab='letters'))
        else:
            abort(400)
        return redirect(url_for('user_bp.settings_view'))
    tab = request.args.get('tab') if request.args.get('tab') in SETTINGS_TABS else 'account'
    context = {}
    if tab == 'account':
        context = {
            'until': subscription_service.access_until(current_user.id),
            'orders': subscription_service.orders_of(current_user.id), 'from_google': _just_came_from_google(),
        }
    elif tab == 'content':
        languages = book_service.languages()
        context = {
            'languages': [(code, *LANGUAGES[code]) for code in languages],
            'picked': reading_languages(current_user) or languages,
        }
    elif tab == 'letters':
        context = {
            'groups': (
                ('کتابخانهٔ شما', 'پیشنهادهایی برای این که از ورق بیشتر استفاده کنید', mailings.LIBRARY),
                ('ورق شما', 'خبرهای ورق، نظرسنجی‌ها و پیشنهادهای ویژه', mailings.OCCASIONAL),
            ),
            'picked': mailings.chosen(current_user), 'enabled': mail_enabled(),
        }
    elif tab == 'gifts':
        context = {
            'gifts': subscription_service.gifts_of(current_user.id), 'can_give': bool(subscription_service.gift_plans()),
        }
    return render_template('views/user/settings.html', tab=tab, **context)


def _change_email(user):
    email = request.form.get('email', '').strip().lower()
    if not allow(('login-account', user.email)):
        flash('تلاش‌ها زیاد شد. کمی بعد دوباره امتحان کنید.', 'error')
    elif not check_password_hash(user.password, request.form.get('current_password', '')):
        flash('رمز عبور درست نیست؛ ایمیل عوض نشد.', 'error')
    elif len(email) > 255 or not EMAIL_PATTERN.match(email):
        flash('ایمیل معتبر نیست.', 'error')
    elif email == user.email:
        flash('این همان ایمیل فعلی شماست.', 'error')
    elif mail_enabled() and not allow(('mail-account', user.id), ('mail-ip', request.remote_addr)):
        flash('تلاش‌ها زیاد شد. کمی بعد دوباره امتحان کنید.', 'error')
    else:
        flash(*{
            'done': ('ایمیل شما عوض شد.', 'success'),
            'sent': ('پیوند تأیید به ایمیل تازه فرستاده شد. تا آن را باز نکنید، ایمیل عوض نمی‌شود.', 'success'),
            'taken': ('با این ایمیل حساب دیگری هست.', 'error'),
            'failed': ('الان نمی‌توانیم ایمیل بفرستیم. کمی بعد دوباره تلاش کنید.', 'error'),
        }[auth_service.move_email(user, email)])


def move_email_view(token):
    if auth_service.finish_move(token) is None:
        flash('این پیوند نامعتبر، منقضی یا استفاده‌شده است.', 'error')
    else:
        flash('ایمیل حساب شما عوض شد.', 'success')
    return redirect(url_for('user_bp.settings_view'))


def letters_off_view(token):
    """Where the last line of every letter leads. Needs no log-in and no
    CSRF token, because mail programs post here by themselves."""
    user = mailings.reader_of(token)
    if user is None:
        abort(404)
    if request.method == 'POST':
        mailings.choose(user, [])
    return render_template('views/user/letters_off.html', done=request.method == 'POST')


@login_required
def check_view():
    """The connection check of the settings page: first what to try, then what came of it."""
    if request.method == 'GET':
        sample = Audios.active().filter(func.coalesce(Audios.sample_file, '') != '').order_by(Audios.id.desc()).first()
        return jsonify({
            'sound': media_url(sample.sample_file) if sample else None,
            'can_read': subscription_service.is_subscriber(current_user.id) or not subscription_service.required(),
        })
    if not allow(('check-user', current_user.id)):
        abort(429)
    found = request.get_json(silent=True) or {}
    speed = found.get('server_ms')
    entry = ConnectionChecks(
        code=''.join(choice(CODE_LETTERS) for _ in range(8)), user_id=current_user.id,
        server_ms=min(speed, 600000) if isinstance(speed, int) and speed >= 0 else None,
        can_read=subscription_service.is_subscriber(current_user.id) or not subscription_service.required(),
        sound=found.get('sound') if found.get('sound') in ('ok', 'failed') else 'none',
        browser=request.headers.get('User-Agent', '')[:255],
    )
    with transaction() as session:
        session.add(entry)
    return jsonify({'code': entry.code})
