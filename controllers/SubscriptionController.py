from flask import abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from models.Subscription import Orders, Plans
from services.payments import PaymentUnavailable, TestGateway, get_gateway
from services.subscriptions import subscription_service


def plans_view():
    member = current_user.is_authenticated
    return render_template(
        'views/subscription/plans.html', plans=subscription_service.plans(),
        until=subscription_service.access_until(current_user.id) if member else None,
    )


@login_required
def buy_view(plan_id):
    if not subscription_service.on_sale():
        abort(404)
    plan = Plans.active().filter_by(id=plan_id, on_sale=True).first_or_404()
    order = subscription_service.open_order(current_user.id, plan)
    try:
        target = subscription_service.start_payment(
            order, url_for('subscription_bp.callback_view', token=order.token, _external=True)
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
        'views/subscription/result.html', order=order, until=subscription_service.access_until(current_user.id)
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
