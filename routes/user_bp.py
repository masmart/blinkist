from flask import Blueprint

from controllers.UserController import (
    forgot_view, login_view, logout_view, register_view, reset_view, settings_view,
    verify_notice_view, verify_view,
)

user_bp = Blueprint('user_bp', __name__)

user_bp.route('/login', methods=['GET', 'POST'])(login_view)
user_bp.route('/register', methods=['GET', 'POST'])(register_view)
user_bp.route('/logout', methods=['POST'])(logout_view)
user_bp.route('/forgot', methods=['GET', 'POST'])(forgot_view)
user_bp.route('/reset/<token>', methods=['GET', 'POST'])(reset_view)
user_bp.route('/verify', methods=['GET', 'POST'])(verify_notice_view)
user_bp.route('/verify/<token>', methods=['GET'])(verify_view)
user_bp.route('/settings', methods=['GET', 'POST'])(settings_view)
