from config import db
from models.mixins import SoftDeleteMixin, TimestampMixin


class Ideas(TimestampMixin, SoftDeleteMixin, db.Model):

    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey('books.id'), nullable=False, index=True)
    title = db.Column(db.String(255), nullable=False)
    text = db.Column(db.Text(), nullable=False)
    sample_text = db.Column(db.Text(), nullable=True)
    order = db.Column(db.Integer, nullable=False)

    def __repr__(self):
        return '<Idea %r>' % self.title


class Audios(TimestampMixin, SoftDeleteMixin, db.Model):

    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.Integer, db.ForeignKey('books.id'), nullable=False, index=True)
    # Empty for a recording of the whole book.
    idea_id = db.Column(db.Integer, db.ForeignKey('ideas.id'), nullable=True)
    idea = db.relationship("Ideas", backref=db.backref("audios", lazy=True))
    file = db.Column(db.String(2083), nullable=False)
    sample_file = db.Column(db.String(2083), nullable=True)
    order = db.Column(db.Integer, nullable=False)

    
class Books(TimestampMixin, SoftDeleteMixin, db.Model):

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    tagline = db.Column(db.String(255), nullable=False)
    tagline_html = db.Column(db.String(255), nullable=False)
    read_time = db.Column(db.Integer, nullable=False)
    ideas = db.Column(db.Integer, nullable=False)
    type = db.Column(db.String(120), nullable=False)
    has_audio = db.Column(db.Boolean, nullable=False)
    description = db.Column(db.Text, nullable=False)
    published_at = db.Column(db.DateTime, nullable=False)
    is_draft = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    rating = db.Column(db.Float, nullable=True)
    total_rating = db.Column(db.Integer, nullable=True)
    who_should_read_1 = db.Column(db.String(255), nullable=True)
    who_should_read_2 = db.Column(db.String(255), nullable=True)
    who_should_read_3 = db.Column(db.String(255), nullable=True)
    best_quote = db.Column(db.String(255), nullable=True)
    cover_image = db.Column(db.String(2083), nullable=True)
    # The language of the text on the site, not of the original.
    language = db.Column(db.String(5), nullable=False, default='fa', server_default='fa', index=True)
    purchase_url = db.Column(db.String(255), nullable=True)
    slug = db.Column(db.String(255), nullable=False, unique=True, index=True)
    original_title = db.Column(db.String(255), nullable=False)
    idea_book = db.relationship('Ideas', backref='idea_book', lazy=True, foreign_keys=[Ideas.book_id])
    audio_book = db.relationship('Audios', backref='audio_book', lazy=True, foreign_keys=[Audios.book_id])
    authors = db.relationship("Authors", secondary="book_authors", lazy='selectin', order_by='book_authors.c.position', backref=db.backref("books", lazy=True))
    categories = db.relationship("Categories", secondary="book_categories", order_by='book_categories.c.position', backref=db.backref(name="books", lazy=True))
    topics = db.relationship("Topics", secondary="book_topics", back_populates="books")

    @classmethod
    def active(cls):
        return cls.kept().filter(cls.is_draft.is_(False))

    @property
    def author_name(self):
        return '، '.join(author.name for author in self.authors)

    @property
    def buy_link(self):
        """Imported rows hold paths of another site; only full links work."""
        url = self.purchase_url or ''
        return url if url.startswith(('http://', 'https://')) else ''

    @property
    def primary_author(self):
        return self.authors[0] if self.authors else None

    @property
    def primary_category(self):
        return self.categories[0] if self.categories else None

    def __repr__(self):
        return '<Books %r>' % self.title


book_authors = db.Table('book_authors',
    db.Column('book_id', db.Integer, db.ForeignKey('books.id'), primary_key=True),
    db.Column('author_id', db.Integer, db.ForeignKey('authors.id'), primary_key=True),
    # The first author is the main one.
    db.Column('position', db.Integer, nullable=False, default=0, server_default='0')
)

book_categories = db.Table('book_categories',
    db.Column('book_id', db.Integer, db.ForeignKey('books.id'), primary_key=True),
    db.Column('category_id', db.Integer, db.ForeignKey('categories.id'), primary_key=True),
    db.Column('position', db.Integer, nullable=False, default=0, server_default='0')
)

book_topics = db.Table('book_topics',
    db.Column('book_id', db.Integer, db.ForeignKey('books.id'), primary_key=True),
    db.Column('topic_id', db.Integer, db.ForeignKey('topics.id'), primary_key=True)
)


Book = Books
Idea = Ideas
Audio = Audios
