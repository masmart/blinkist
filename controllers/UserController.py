import logging
import re

from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from flask_wtf import FlaskForm
from wtforms import EmailField, PasswordField
from wtforms.validators import InputRequired, Length, Regexp
from werkzeug.security import check_password_hash

from services.auth import MIN_PASSWORD_LENGTH, AuthService
from services.mail import mail_enabled, send_mail
from services.subscriptions import subscription_service
from services.text import fa_digits, safe_next
from services.unit_of_work import transaction


logger = logging.getLogger(__name__)
auth_service = AuthService()

PASSWORD_HINT = f'رمز عبور باید حداقل {fa_digits(MIN_PASSWORD_LENGTH)} نویسه باشد.'
EMAIL_RULES = [
    InputRequired('ایمیل را وارد کنید.'),
    Length(max=255, message='ایمیل بیش از حد طولانی است.'),
    Regexp(re.compile(r'^\s*[^@\s]+@[^@\s]+\.[^@\s]+\s*$'), message='ایمیل معتبر نیست.'),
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


def login_view():
    if current_user.is_authenticated:
        return redirect(safe_next())
    form = LoginForm()
    if form.validate_on_submit():
        user = auth_service.authenticate(form.email.data, form.password.data)
        if user:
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
        user = auth_service.register(form.email.data, form.password.data, request.remote_addr)
        if user:
            login_user(user, remember=True)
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
        if user:
            link = url_for('user_bp.reset_view', token=auth_service.make_reset_token(user), _external=True)
            try:
                send_mail(user.email, 'بازیابی رمز عبور کتابچ', f'برای انتخاب رمز تازه این پیوند را تا یک ساعت دیگر باز کنید:\n\n{link}\n\nاگر شما این درخواست را نداده‌اید، این نامه را نادیده بگیرید.')
            except OSError:
                logger.exception('Could not send a password reset email')
        # The same answer either way, so it does not reveal who has an account.
        flash('اگر این ایمیل ثبت شده باشد، پیوند بازیابی برایش فرستاده می‌شود.', 'success')
        return redirect(url_for('user_bp.login_view'))
    return render_template('views/user/forgot.html')


def reset_view(token):
    user = auth_service.user_for_reset_token(token)
    if user is None:
        flash('پیوند بازیابی نامعتبر یا منقضی است.', 'error')
        return redirect(url_for('user_bp.login_view'))
    if request.method == 'POST':
        password = request.form.get('password', '')
        if MIN_PASSWORD_LENGTH <= len(password) <= 128:
            auth_service.change_password(user, password)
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
            if not check_password_hash(user.password, request.form.get('current_password', '')):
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
        else:
            abort(400)
        return redirect(url_for('user_bp.settings_view'))
    return render_template(
        'views/user/settings.html', until=subscription_service.access_until(current_user.id),
        orders=subscription_service.orders_of(current_user.id),
    )
