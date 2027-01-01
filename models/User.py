from flask_login import UserMixin
from config import db, login_manager
from models.mixins import AuditMixin, SoftDeleteMixin, TimestampMixin


class Users(UserMixin, TimestampMixin, SoftDeleteMixin, AuditMixin, db.Model):

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(255), nullable=True)
    first_name = db.Column(db.String(255), nullable=True)
    last_name = db.Column(db.String(255), nullable=True)
    email = db.Column(db.String(255), nullable=False, unique=True)
    password = db.Column(db.String(255), nullable=False)
    # Google's own number for the member; the address may change, this does not.
    google_id = db.Column(db.String(255), nullable=True, unique=True, index=True)
    session_token = db.Column(db.String(100), unique=True)
    is_admin = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    email_verified_at = db.Column(db.DateTime, nullable=True)
    blocked_at = db.Column(db.DateTime, nullable=True)
    # Codes with commas between them. No languages chosen means all of them.
    languages = db.Column(db.String(100), nullable=True)
    letters = db.Column(db.String(100), nullable=False, default='', server_default='')
    bookmarks = db.relationship("Bookmarks", backref="user", lazy=True)

    followed_topics = db.relationship("Topics", secondary="user_topics")
    interests = db.relationship("Categories", secondary="user_categories")

    @classmethod
    def allowed(cls):
        """Accounts that may be signed in."""
        return cls.active().filter(cls.blocked_at.is_(None))

    @property
    def has_password(self):
        """Whoever signed up with Google has none until they choose one."""
        return not self.password.startswith('!')

    def __repr__(self):
        if self.full_name:
            return self.full_name
        else:
            return self.email

    def get_id(self):
        return str(self.session_token)

@login_manager.user_loader
def user_loader(session_token):
    return Users.allowed().filter_by(session_token=session_token).first()


user_categories = db.Table('user_categories',
    db.Column('user_id', db.Integer, db.ForeignKey('users.id'), primary_key=True),
    db.Column('category_id', db.Integer, db.ForeignKey('categories.id'), primary_key=True)
)


class Bookmarks(TimestampMixin, SoftDeleteMixin, AuditMixin, db.Model):

    __table_args__ = (
        db.Index(
            'uq_active_bookmark_user_book',
            'user_id',
            'book_id',
            unique=True,
            postgresql_where=db.text('deleted_at IS NULL'),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    book_id = db.Column(db.Integer, db.ForeignKey('books.id'), nullable=False, index=True)

    def __repr__(self):
        if self.book_id and self.deleted_at is None:
            return str(self.book_id)
        else:
            return "Deleted"


User = Users
Bookmark = Bookmarks
