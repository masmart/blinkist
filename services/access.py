"""Access rules shared by blueprints."""
from flask import abort
from flask_login import current_user

from config import login_manager


def require_admin():
    """Use as ``before_request``: only accounts flagged as admin pass."""
    if not current_user.is_authenticated:
        return login_manager.unauthorized()
    if not current_user.is_admin:
        abort(403)
