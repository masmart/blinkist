from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError

from config import db
from models.Author import Authors
from models.Book import Audios, Books, Ideas
from models.Category import Categories
from models.Collection import Collections
from models.Site import DailyPicks
from services.text import like_pattern
from services.unit_of_work import transaction

# A fixed offset: Windows has no time zone database for zoneinfo to read.
TEHRAN = timezone(timedelta(hours=3, minutes=30))

SORTS = {
    'relevant': (Books.total_rating.desc().nullslast(), Books.id.desc()),
    'alphabet': (Books.title.asc(), Books.id.asc()),
    'newest': (Books.id.desc(),),
}


class BookService:
    def get_by_slug(self, slug, drafts=False):
        return (Books.kept() if drafts else Books.active()).filter_by(slug=slug).first()

    def get_by_id(self, book_id):
        return Books.active().filter_by(id=book_id).first()

    def ideas(self, book_id):
        return Ideas.active().filter_by(book_id=book_id).order_by(Ideas.order, Ideas.id).all()

    def audios(self, book_id):
        """The newest recording of each idea, by idea id.

        A recording of the whole book has no idea. It counts as the first
        idea's, unless some idea has a recording of its own.
        """
        found = {audio.idea_id: audio for audio in Audios.active().filter_by(book_id=book_id).order_by(Audios.id)}
        whole = found.pop(None, None)
        if whole is not None and not found:
            first = next(iter(self.ideas(book_id)), None)
            return {first.id: whole} if first else {}
        return found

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
        count, minutes = Books.active().with_entities(
            func.count(Books.id), func.avg(func.nullif(Books.read_time, 0))
        ).one()
        return {
            'books': count, 'minutes': round(minutes or 0),
            'categories': Categories.active().filter(Categories.books.any(
                Books.deleted_at.is_(None) & Books.is_draft.is_(False)
            )).count(),
        }

    def publish_drafts(self):
        """Put every draft that has what a book page needs on the site; return how many."""
        ready = [book.id for book in Books.kept().filter(
            Books.is_draft.is_(True), Books.original_title != '', Books.tagline != '', Books.description != '',
            Books.read_time > 0, Books.authors.any(), Books.categories.any(),
        ).with_entities(Books.id)]
        with transaction():
            for start in range(0, len(ready), 500):
                Books.query.filter(Books.id.in_(ready[start:start + 500])).update(
                    {'is_draft': False, 'published_at': datetime.utcnow()}, synchronize_session=False
                )
        return len(ready)

    def sync_counts(self, book):
        """Refresh the figures stored on the book after its parts change."""
        # Order 0 is the introduction, not a key idea.
        book.ideas = Ideas.active().filter(Ideas.book_id == book.id, Ideas.order > 0).count()
        book.has_audio = Audios.active().filter_by(book_id=book.id).first() is not None

    def move_idea(self, idea, way):
        """Trade places with the idea before (-1) or after (1), sound included."""
        ideas = self.ideas(idea.book_id)
        place = ideas.index(idea)
        if not 0 <= place + way < len(ideas):
            return
        ideas[place], ideas[place + way] = ideas[place + way], ideas[place]
        orders = sorted(item.order for item in ideas)
        with transaction() as session:
            for item, order in zip(ideas, orders):
                item.order = order
                Audios.query.filter_by(idea_id=item.id).update({'order': order})
            session.flush()
            self.sync_counts(Books.query.filter_by(id=idea.book_id).one())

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

    # The free title of the day --------------------------------------------
    @staticmethod
    def today():
        return datetime.now(TEHRAN).date()

    @staticmethod
    def readable():
        return Books.active().filter(Books.id.in_(Ideas.active().with_entities(Ideas.book_id)))

    def daily(self, day=None):
        """The same book for everyone: an admin's pick, or the next in turn."""
        today = self.today()
        day = day or today
        pick = DailyPicks.query.filter_by(day=day).first()
        book = self.readable().filter(Books.id == pick.book_id).first() if pick else None
        if book is not None:
            return book
        total = self.readable().count()
        if not total:
            return None
        book = self.readable().order_by(Books.id).offset(day.toordinal() % total).first()
        if pick is None and day == today and book is not None:
            self._keep(day, book.id)
        return book

    @staticmethod
    def _keep(day, book_id):
        """Hold today's book, so that a book added later today does not change it."""
        now = datetime.utcnow()
        try:
            # A connection of its own: the caller may be in the middle of its work.
            with db.engine.begin() as connection:
                connection.execute(DailyPicks.__table__.insert().values(
                    day=day, book_id=book_id, by_hand=False, created_at=now, updated_at=now,
                ))
        except IntegrityError:
            pass  # Another visitor came first.

    def pick(self, day, book_id):
        """Choose the free book of a day, or leave it to its turn with ``None``."""
        with transaction() as session:
            DailyPicks.query.filter_by(day=day).delete()
            if book_id is not None:
                session.add(DailyPicks(day=day, book_id=book_id, by_hand=True))

    def seconds_left(self, now=None):
        """How long today's free title stays open: until midnight in Tehran."""
        now = now or datetime.now(TEHRAN)
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        return int((midnight - now).total_seconds())

    def search(self, text, sort='relevant', drafts=False):
        pattern = like_pattern(text)
        return (Books.kept() if drafts else Books.active()).filter(or_(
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
