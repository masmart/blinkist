from flask import Blueprint

from controllers.UserController import (
    check_view, forgot_view, google_callback_view, google_view, letters_off_view, login_view, logout_view, move_email_view, register_view, reset_view, settings_view,
    verify_notice_view, verify_view,
)

user_bp = Blueprint('user_bp', __name__)

user_bp.route('/login', methods=['GET', 'POST'])(login_view)
user_bp.route('/register', methods=['GET', 'POST'])(register_view)
user_bp.route('/google', methods=['GET', 'POST'])(google_view)
user_bp.route('/google/callback', methods=['GET'])(google_callback_view)
user_bp.route('/logout', methods=['POST'])(logout_view)
user_bp.route('/forgot', methods=['GET', 'POST'])(forgot_view)
user_bp.route('/reset/<token>', methods=['GET', 'POST'])(reset_view)
user_bp.route('/verify', methods=['GET', 'POST'])(verify_notice_view)
user_bp.route('/verify/<token>', methods=['GET'])(verify_view)
user_bp.route('/settings', methods=['GET', 'POST'])(settings_view)
user_bp.route('/check', methods=['GET', 'POST'])(check_view)
user_bp.route('/email/<token>', methods=['GET'])(move_email_view)
user_bp.route('/letters/<token>', methods=['GET', 'POST'])(letters_off_view)
