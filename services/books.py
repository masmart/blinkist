from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_

from models.Author import Authors
from models.Book import Audios, Books, Ideas
from models.Category import Categories
from models.Collection import Collections
from services.text import like_pattern

# A fixed offset: Windows has no time zone database for zoneinfo to read.
TEHRAN = timezone(timedelta(hours=3, minutes=30))

SORTS = {
    'relevant': (Books.total_rating.desc().nullslast(), Books.id.desc()),
    'alphabet': (Books.title.asc(), Books.id.asc()),
    'newest': (Books.id.desc(),),
}


class BookService:
    def get_by_slug(self, slug):
        return Books.active().filter_by(slug=slug).first()

    def get_by_id(self, book_id):
        return Books.active().filter_by(id=book_id).first()

    def ideas(self, book_id):
        return Ideas.active().filter_by(book_id=book_id).order_by(Ideas.order, Ideas.id).all()

    def audio_for(self, idea_id):
        return Audios.active().filter_by(idea_id=idea_id).order_by(Audios.id.desc()).first()

    def audio_files(self, book_id):
        """The newest recording of each idea, by idea id."""
        return {audio.idea_id: audio.file for audio in Audios.active().filter_by(book_id=book_id).order_by(Audios.id)}

    def sample_audio(self, book_id):
        return Audios.active().filter(
            Audios.book_id == book_id, Audios.sample_file.isnot(None), Audios.sample_file != ''
        ).order_by(Audios.order).first()

    def samples(self, books):
        """The first public recording of each book, by book id."""
        found = Audios.active().filter(
            Audios.book_id.in_([book.id for book in books]), Audios.sample_file.isnot(None), Audios.sample_file != ''
        ).order_by(Audios.order.desc())
        return {audio.book_id: audio.sample_file for audio in found}

    def totals(self):
        """Figures shown on the landing page. Every one is counted, never typed in."""
        count, minutes = Books.active().with_entities(func.count(Books.id), func.avg(Books.read_time)).one()
        return {'books': count, 'minutes': round(minutes or 0)}

    def sync_counts(self, book):
        """Refresh the figures stored on the book after its parts change."""
        # Order 0 is the introduction, not a key idea.
        book.ideas = Ideas.active().filter(Ideas.book_id == book.id, Ideas.order > 0).count()
        book.has_audio = Audios.active().filter_by(book_id=book.id).first() is not None

    def newest(self, limit):
        return Books.active().order_by(Books.id.desc()).limit(limit).all()

    def popular(self, limit, exclude=()):
        query = Books.active()
        if exclude:
            query = query.filter(Books.id.notin_(exclude))
        return query.order_by(*SORTS['relevant']).limit(limit).all()

    def in_category(self, category_id):
        return Books.active().filter(Books.categories.any(Categories.id == category_id))

    def similar(self, category_id, limit=10, exclude_id=None):
        if category_id is None:
            return []
        query = self.in_category(category_id).filter(Books.id != (exclude_id or 0))
        return query.order_by(Books.rating.desc().nullslast(), Books.id.desc()).limit(limit).all()

    def trending(self, category_id, limit=10, exclude_id=None):
        if category_id is None:
            return []
        query = self.in_category(category_id).filter(Books.id != (exclude_id or 0))
        return query.order_by(*SORTS['relevant']).limit(limit).all()

    def daily(self, today=None):
        """The free title of the day: the same for everyone, new each day."""
        today = today or datetime.now(TEHRAN).date()
        readable = Books.active().filter(Books.id.in_(
            Ideas.active().with_entities(Ideas.book_id)
        ))
        total = readable.count()
        if not total:
            return None
        return readable.order_by(Books.id).offset(today.toordinal() % total).first()

    def seconds_left(self, now=None):
        """How long today's free title stays open: until midnight in Tehran."""
        now = now or datetime.now(TEHRAN)
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        return int((midnight - now).total_seconds())

    def search(self, text, sort='relevant'):
        pattern = like_pattern(text)
        return Books.active().filter(or_(
            Books.title.ilike(pattern, escape='\\'),
            Books.original_title.ilike(pattern, escape='\\'),
            Books.authors.any(or_(
                Authors.name.ilike(pattern, escape='\\'),
                Authors.original_name.ilike(pattern, escape='\\'),
            )),
        )).order_by(*SORTS.get(sort, SORTS['relevant']))

    def search_collections(self, text):
        pattern = like_pattern(text)
        return Collections.active().filter(or_(
            Collections.name.ilike(pattern, escape='\\'),
            Collections.original_name.ilike(pattern, escape='\\'),
            Collections.tagline.ilike(pattern, escape='\\'),
        )).order_by(func.lower(Collections.name))


book_service = BookService()
