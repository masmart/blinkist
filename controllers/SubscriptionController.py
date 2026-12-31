from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from models.Subscription import Gifts, Orders, Plans
from services import settings
from services.auth import AuthService
from services.limits import allow
from services.mail import site_url
from services.payments import PaymentUnavailable, TestGateway, get_gateway
from services.subscriptions import subscription_service
from services.text import fa_digits


def plans_view():
    member = current_user.is_authenticated
    return render_template(
        'views/subscription/plans.html', plans=subscription_service.plans(),
        can_sell=subscription_service.can_sell,
        taken=subscription_service.free_plans_taken(current_user.id) if member else set(),
        until=subscription_service.access_until(current_user.id) if member else None,
        trial_days=settings.trial_days() if member and subscription_service.trial_offered(current_user) else 0,
    )


@login_required
def gift_view():
    """Choose what to give."""
    return render_template('views/subscription/gift.html', plans=subscription_service.gift_plans())


@login_required
def redeem_view():
    if AuthService.needs_verification(current_user):
        return redirect(url_for('user_bp.verify_notice_view'))
    code = request.values.get('code', '')[:40]
    if request.method == 'POST':
        # A code is worth money, so guessing is limited.
        if not allow(('gift-user', current_user.id)):
            flash('تلاش‌ها زیاد شد. یک ساعت دیگر دوباره امتحان کنید.', 'error')
            return render_template('views/subscription/redeem.html', code=code), 429
        gift = subscription_service.redeem(current_user.id, code)
        if gift is not None:
            flash(f'هدیه فعال شد: {fa_digits(gift.days)} روز به اشتراک شما اضافه شد.', 'success')
            return redirect(url_for('dashboard_bp.dashboard_view'))
        flash('این کد درست نیست یا قبلاً استفاده شده است.', 'error')
    return render_template('views/subscription/redeem.html', code=code)


def _plan_on_sale(plan_id):
    plan = Plans.active().filter_by(id=plan_id, on_sale=True).first_or_404()
    if not subscription_service.can_sell(plan):
        abort(404)
    return plan


def _already_taken():
    flash('این طرح رایگان را قبلاً گرفته‌اید. هر عضو یک بار می‌تواند آن را فعال کند.', 'error')
    return redirect(url_for('subscription_bp.plans_view'))


@login_required
def trial_view():
    if AuthService.needs_verification(current_user):
        return redirect(url_for('user_bp.verify_notice_view'))
    if subscription_service.start_trial(current_user._get_current_object()):
        flash('دورهٔ آزمایشی شما شروع شد.', 'success')
        return redirect(url_for('dashboard_bp.dashboard_view'))
    flash('دورهٔ آزمایشی برای این حساب در دسترس نیست.', 'error')
    return redirect(url_for('subscription_bp.plans_view'))


@login_required
def checkout_view(plan_id):
    """Show the final price, with a discount code if one is given."""
    plan = _plan_on_sale(plan_id)
    if AuthService.needs_verification(current_user):
        return redirect(url_for('user_bp.verify_notice_view'))
    if plan.id in subscription_service.free_plans_taken(current_user.id) and plan.price == 0:
        return _already_taken()
    gift = 'gift' in request.args and plan.price > 0
    code = request.args.get('code', '').strip().upper()
    coupon = None
    if code:
        # Codes are short, so guessing them is limited like passwords are.
        if allow(('coupon-user', current_user.id)):
            coupon = subscription_service.find_coupon(code, current_user.id)
        if coupon is None:
            flash('این کد معتبر نیست، تمام شده یا قبلاً از آن استفاده کرده‌اید.', 'error')
    amount, discount = subscription_service.price(plan, coupon)
    return render_template(
        'views/subscription/checkout.html', plan=plan, code=code, coupon=coupon, amount=amount, discount=discount, gift=gift,
    )


@login_required
def buy_view(plan_id):
    plan = _plan_on_sale(plan_id)
    if AuthService.needs_verification(current_user):
        return redirect(url_for('user_bp.verify_notice_view'))
    code, gift = request.form.get('code', ''), 'gift' in request.form and plan.price > 0
    order = subscription_service.open_order(current_user.id, plan, code, gift=gift)
    if order is None and plan.price == 0:
        return _already_taken()
    if order is None:
        flash('این کد تخفیف دیگر قابل استفاده نیست.', 'error')
        return redirect(url_for('subscription_bp.checkout_view', plan_id=plan_id, gift=1 if gift else None))
    if order.status == Orders.PAID:
        return redirect(url_for('subscription_bp.result_view', token=order.token))
    try:
        target = subscription_service.start_payment(
            order, site_url('subscription_bp.callback_view', token=order.token)
        )
    except PaymentUnavailable:
        flash('الان نمی‌توانیم به درگاه پرداخت وصل شویم. پولی کم نشده است؛ کمی بعد دوباره تلاش کنید.', 'error')
        return redirect(url_for('subscription_bp.plans_view'))
    return redirect(target)


def callback_view(token):
    """Where the gateway sends the visitor back.

    Some gateways return with a POST from their own site. The browser then
    leaves out our cookies, so this view needs neither a session nor a CSRF
    token. The secret order token and the gateway's own answer decide.
    """
    if subscription_service.settle(token, request.values.to_dict()) is None:
        abort(404)
    return redirect(url_for('subscription_bp.result_view', token=token), code=303)


@login_required
def result_view(token):
    order = Orders.query.filter_by(token=token, user_id=current_user.id).first_or_404()
    return render_template(
        'views/subscription/result.html', order=order, gift=Gifts.query.filter_by(order_id=order.id).first(), until=subscription_service.access_until(current_user.id)
    )


@login_required
def check_view(token):
    order = Orders.query.filter_by(token=token, user_id=current_user.id).first_or_404()
    subscription_service.settle(order.token, {})
    return redirect(url_for('subscription_bp.result_view', token=token))


@login_required
def test_gateway_view(token):
    if get_gateway(TestGateway.name) is None:
        abort(404)
    order = Orders.query.filter_by(
        token=token, user_id=current_user.id, gateway=TestGateway.name, status=Orders.PENDING
    ).first_or_404()
    return render_template('views/subscription/test_gateway.html', order=order)
