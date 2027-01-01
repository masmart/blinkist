"""Closing an account."""
from datetime import datetime
from secrets import token_urlsafe

from models.Extras import MasterclassSeats
from models.Activity import Highlight, ReadingProgress
from models.Mailing import ConnectionChecks
from models.Shelf import ShelfBooks, Shelves
from models.User import Bookmarks
from services.auth import hash_password
from services.unit_of_work import transaction


def close_account(user):
    """Erase what identifies a member and what they did.

    The row itself stays, without a name or an email, because orders point to
    it and records of payments have to be kept.
    """
    with transaction() as session:
        own = session.query(Shelves.id).filter_by(user_id=user.id)
        session.query(ShelfBooks).filter(ShelfBooks.shelf_id.in_(own)).delete(synchronize_session=False)
        for model in (Highlight, ReadingProgress, Bookmarks, Shelves, MasterclassSeats, ConnectionChecks):
            session.query(model).filter_by(user_id=user.id).delete()
        user.languages, user.letters = None, ''
        user.interests, user.followed_topics = [], []
        user.full_name = user.first_name = user.last_name = None
        user.email = f'closed-{user.id}@invalid'
        user.google_id = None
        user.password = hash_password(token_urlsafe(32))
        user.session_token = token_urlsafe(32)
        user.creator_ip = user.updater_ip = '0.0.0.0'
        user.deleted_at = datetime.utcnow()
