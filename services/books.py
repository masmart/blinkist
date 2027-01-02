from datetime import datetime, timedelta, timezone

from flask_login import current_user
from sqlalchemy import func, literal, or_, select, union_all
from sqlalchemy.exc import IntegrityError

from config import db
from models.Activity import ReadingProgress
from models.Author import Authors
from models.Book import Audios, Books, Ideas, book_authors, book_categories, book_topics
from models.Category import Categories
from models.Collection import Collections
from models.Site import DailyPicks
from models.User import Bookmarks
from services.search import names_match
from services.unit_of_work import transaction

# A fixed offset: Windows has no time zone database for zoneinfo to read.
TEHRAN = timezone(timedelta(hours=3, minutes=30))

SORTS = {
    'relevant': (Books.total_rating.desc().nullslast(), Books.id.desc()),
    'alphabet': (Books.title.asc(), Books.id.asc()),
    'newest': (Books.id.desc(),),
}

# Languages a book's text can be in: code, name in Persian, own name.
LANGUAGES = {
    'fa': ('فارسی', 'فارسی'), 'en': ('انگلیسی', 'English'), 'ar': ('عربی', 'العربية'), 'tr': ('ترکی', 'Türkçe'),
    'de': ('آلمانی', 'Deutsch'), 'fr': ('فرانسوی', 'Français'), 'es': ('اسپانیایی', 'Español'),
}


def reading_languages(user):
    """The codes a member picked, or an empty list for all."""
    return [code for code in (user.languages or '').split(',') if code in LANGUAGES]


def shown_books():
    """Published books, only in the languages the signed-in member reads."""
    query = Books.active()
    picked = reading_languages(current_user) if current_user and current_user.is_authenticated else []
    return query.filter(Books.language.in_(picked)) if picked else query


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

    @staticmethod
    def has_content():
        """A condition: the book has an idea or a recording. The figures on old rows promise some that never came."""
        return or_(
            Ideas.active().filter(Ideas.book_id == Books.id).exists(),
            Audios.active().filter(Audios.book_id == Books.id).exists(),
        )

    def empty(self):
        """Books on the site with nothing to read or hear."""
        return Books.active().filter(~self.has_content())

    def hide_empty(self):
        """Turn those into drafts; return how many."""
        with transaction():
            return self.empty().update({'is_draft': True}, synchronize_session=False)

    def publish_drafts(self):
        """Put every draft that has what a book page needs on the site; return how many."""
        ready = [book.id for book in Books.kept().filter(
            Books.is_draft.is_(True), Books.original_title != '', Books.tagline != '', Books.description != '',
            Books.read_time > 0, Books.authors.any(), Books.categories.any(), self.has_content(),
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
        return shown_books().order_by(Books.id.desc()).limit(limit).all()

    def popular(self, limit, exclude=()):
        query = shown_books()
        if exclude:
            query = query.filter(Books.id.notin_(exclude))
        return query.order_by(*SORTS['relevant']).limit(limit).all()

    def in_category(self, category_id):
        return shown_books().filter(Books.categories.any(Categories.id == category_id))

    def similar(self, book, limit=10):
        """Books that share the most authors, topics and categories with this one."""
        shared = union_all(*(
            select(table.c.book_id, literal(weight).label('weight')).where(column.in_([item.id for item in items]))
            for table, column, items, weight in (
                (book_authors, book_authors.c.author_id, book.authors, 3),
                (book_topics, book_topics.c.topic_id, book.topics, 2),
                (book_categories, book_categories.c.category_id, book.categories, 2),
            )
        )).subquery()
        score = func.sum(shared.c.weight)
        found = select(shared.c.book_id, score.label('score')).group_by(shared.c.book_id).subquery()
        return shown_books().join(found, found.c.book_id == Books.id).filter(Books.id != book.id).order_by(
            # Among equals, the nearest ones: otherwise a whole category would share one list.
            found.c.score.desc(), Books.rating.desc().nullslast(), func.abs(Books.id - book.id), Books.id,
        ).limit(limit).all()

    def in_demand(self, limit=10, category_id=None, exclude=()):
        """Books read or saved by the most members in the last 30 days, then the most rated ones."""
        since = datetime.utcnow() - timedelta(days=30)
        uses = union_all(
            select(ReadingProgress.book_id, ReadingProgress.user_id).where(ReadingProgress.updated_at >= since),
            select(Bookmarks.book_id, Bookmarks.user_id).where(Bookmarks.created_at >= since, Bookmarks.deleted_at.is_(None)),
        ).subquery()
        members = select(
            uses.c.book_id, func.count(uses.c.user_id.distinct()).label('count')
        ).group_by(uses.c.book_id).subquery()
        query = self.in_category(category_id) if category_id else shown_books()
        return query.outerjoin(members, members.c.book_id == Books.id).filter(Books.id.notin_(exclude)).order_by(
            # Oldest first among equals, so that this is not one more list of the newest.
            func.coalesce(members.c.count, 0).desc(), Books.total_rating.desc().nullslast(), Books.id,
        ).limit(limit).all()

    def trending(self, category_id, limit=10, exclude=()):
        if category_id is None:
            return []
        return self.in_category(category_id).filter(Books.id.notin_(exclude)).order_by(*SORTS['relevant']).limit(limit).all()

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

    def settle_day(self, day):
        """The book of a coming day, held from now on because a letter names it."""
        book = self.daily(day)
        if book is not None and DailyPicks.query.filter_by(day=day).first() is None:
            self._keep(day, book.id)
        return book

    def languages(self):
        """Languages that have a published book, Persian first."""
        used = {code for code, in Books.active().with_entities(Books.language).distinct()}
        return [code for code in LANGUAGES if code in used or code == 'fa']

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
        return (Books.kept() if drafts else shown_books()).filter(or_(
            names_match(text, Books.title, Books.original_title),
            Books.authors.any(names_match(text, Authors.name, Authors.original_name)),
        )).order_by(*SORTS.get(sort, SORTS['relevant']))

    def search_collections(self, text):
        return Collections.active().filter(
            names_match(text, Collections.name, Collections.original_name, Collections.tagline)
        ).order_by(func.lower(Collections.name))


book_service = BookService()
