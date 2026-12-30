import re

from flask import abort, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from flask_wtf import FlaskForm
from wtforms import EmailField, PasswordField
from wtforms.validators import InputRequired, Length, Regexp
from werkzeug.security import check_password_hash

from services.accounts import close_account
from services.auth import BLOCKED_MESSAGE, MIN_PASSWORD_LENGTH, AccountBlocked, AuthService
from services.limits import allow, forgive
from services.mail import mail_enabled, site_url, try_mail
from services.onboarding import onboarding_service
from services.subscriptions import subscription_service
from services.text import fa_digits, safe_next
from services.unit_of_work import transaction


auth_service = AuthService()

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


def register_view():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard_bp.dashboard_view'))
    form = RegisterForm()
    if form.validate_on_submit():
        if not allow(('register-ip', request.remote_addr)):
            return _too_many('views/user/register.html', form=form)
        user = auth_service.register(form.email.data, form.password.data, request.remote_addr)
        if user:
            login_user(user, remember=True)
            session['offer_membership'] = True
            onboarding_service.keep(
                user, request.form.getlist('area', type=int), request.form.getlist('book', type=int), request.remote_addr,
            )
            if auth_service.needs_verification(user):
                allow(('mail-account', user.id))
                auth_service.send_verification(user)
                return redirect(url_for('user_bp.verify_notice_view'))
            if request.form.get('from') == 'start':
                flash('حساب شما ساخته شد و پیشنهادها بر اساس پاسخ‌هایتان آماده است.', 'success')
                return redirect(url_for('dashboard_bp.dashboard_view'))
            return redirect(url_for('dashboard_bp.interests_view'))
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
            elif not check_password_hash(user.password, request.form.get('current_password', '')):
                flash('رمز فعلی درست نیست.', 'error')
            elif not MIN_PASSWORD_LENGTH <= len(password) <= 128:
                flash(PASSWORD_HINT, 'error')
            else:
                auth_service.change_password(user, password)
                login_user(user, remember=True)
                flash('رمز عبور تغییر کرد و دستگاه‌های دیگر خارج شدند.', 'success')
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
        else:
            abort(400)
        return redirect(url_for('user_bp.settings_view'))
    return render_template(
        'views/user/settings.html', tab='device' if request.args.get('tab') == 'device' else 'account',
        until=subscription_service.access_until(current_user.id),
        orders=subscription_service.orders_of(current_user.id),
    )
