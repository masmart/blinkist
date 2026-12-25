from config import db
from models.mixins import SoftDeleteMixin, TimestampMixin


class Topics(TimestampMixin, SoftDeleteMixin, db.Model):

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'), nullable=False, index=True)
    category = db.relationship('Categories')
    books = db.relationship('Books', secondary='book_topics', back_populates='topics')

    def __repr__(self):
        return '<Topics %r>' % self.name


user_topics = db.Table('user_topics',
    db.Column('user_id', db.Integer, db.ForeignKey('users.id'), primary_key=True),
    db.Column('topic_id', db.Integer, db.ForeignKey('topics.id'), primary_key=True)
)
