from flask import Blueprint

from controllers.SubscriptionController import (
    buy_view, callback_view, check_view, checkout_view, gift_view, plans_view, redeem_view, result_view,
    test_gateway_view, trial_view,
)

subscription_bp = Blueprint('subscription_bp', __name__)

subscription_bp.route('/', methods=['GET'])(plans_view)
subscription_bp.route('/trial', methods=['POST'])(trial_view)
subscription_bp.route('/gift', methods=['GET'])(gift_view)
subscription_bp.route('/redeem', methods=['GET', 'POST'])(redeem_view)
subscription_bp.route('/checkout/<int:plan_id>', methods=['GET'])(checkout_view)
subscription_bp.route('/buy/<int:plan_id>', methods=['POST'])(buy_view)
subscription_bp.route('/callback/<token>', methods=['GET', 'POST'])(callback_view)
subscription_bp.route('/result/<token>', methods=['GET'])(result_view)
subscription_bp.route('/check/<token>', methods=['POST'])(check_view)
subscription_bp.route('/test-gateway/<token>', methods=['GET'])(test_gateway_view)
