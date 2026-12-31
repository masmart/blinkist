"""A reader's own shelf: progress, finished books, ratings, suggestions."""
from collections import Counter
from datetime import datetime

from sqlalchemy.exc import IntegrityError

from models.Activity import Highlight, Rating, ReadingProgress
from models.Book import Books, Ideas
from models.Category import Categories
from models.User import Bookmarks
from services.books import SORTS, book_service, shown_books
from services.unit_of_work import transaction

MAX_HIGHLIGHT_LENGTH = 2000


class LibraryService:
    # Progress -----------------------------------------------------------
    def progress(self, user_id, book_id):
        return ReadingProgress.query.filter_by(user_id=user_id, book_id=book_id).first()

    def record(self, user_id, book_id, order, percent):
        """Remember the last idea opened. Percent never goes backwards."""
        for attempt in range(2):
            try:
                with transaction() as session:
                    entry = self.progress(user_id, book_id)
                    if entry is None:
                        entry = ReadingProgress(user_id=user_id, book_id=book_id, percent=0)
                        session.add(entry)
                    if entry.last_order != order:
                        entry.last_order, entry.audio_second = order, 0
                    entry.percent = max(entry.percent, percent)
                    entry.updated_at = datetime.utcnow()
                return entry
            except IntegrityError:
                # Two tabs opened the book at once; the second try updates.
                if attempt:
                    raise

    def finish(self, user_id, book_id, order):
        entry = self.record(user_id, book_id, order, 100)
        with transaction():
            entry.finished_at = datetime.utcnow()
            entry.audio_second = 0
        return entry

    def save_audio_second(self, user_id, book_id, order, second):
        """Ignore a late report about an idea the reader has already left."""
        with transaction():
            ReadingProgress.query.filter_by(user_id=user_id, book_id=book_id, last_order=order).update(
                {'audio_second': second, 'updated_at': datetime.utcnow()}, synchronize_session=False
            )

    def forget(self, user_id, book_id):
        with transaction() as session:
            entry = self.progress(user_id, book_id)
            if entry is not None:
                session.delete(entry)

    def _entries(self, user_id):
        return ReadingProgress.query.join(Books, Books.id == ReadingProgress.book_id).filter(
            ReadingProgress.user_id == user_id, Books.deleted_at.is_(None), Books.is_draft.is_(False)
        )

    def continue_reading(self, user_id, limit=4):
        return self._entries(user_id).filter(ReadingProgress.finished_at.is_(None)).order_by(
            ReadingProgress.updated_at.desc()
        ).limit(limit).all()

    def started(self, user_id, page=1, size=20):
        return self._entries(user_id).filter(ReadingProgress.finished_at.is_(None)).order_by(
            ReadingProgress.updated_at.desc()
        ).paginate(page=page, per_page=size, error_out=False)

    def finished(self, user_id, page=1, size=20):
        return Books.active().join(ReadingProgress, ReadingProgress.book_id == Books.id).filter(
            ReadingProgress.user_id == user_id, ReadingProgress.finished_at.isnot(None)
        ).order_by(ReadingProgress.finished_at.desc()).paginate(page=page, per_page=size, error_out=False)

    def bookmarked(self, user_id, page=1, size=20):
        return Books.active().join(Bookmarks, Bookmarks.book_id == Books.id).filter(
            Bookmarks.user_id == user_id, Bookmarks.deleted_at.is_(None)
        ).order_by(Bookmarks.updated_at.desc()).paginate(page=page, per_page=size, error_out=False)

    # Ratings ------------------------------------------------------------
    def rating(self, user_id, book_id):
        return Rating.query.filter_by(user_id=user_id, book_id=book_id).first()

    def rate(self, user_id, book_id, score):
        """Save the score and fold it into the average already on the book."""
        with transaction() as session:
            # The row lock keeps two readers from overwriting each other's sum.
            book = Books.query.filter_by(id=book_id).with_for_update().populate_existing().one()
            entry = self.rating(user_id, book_id)
            count = book.total_rating or 0
            points = (book.rating or 0) * count
            if entry is None:
                session.add(Rating(user_id=user_id, book_id=book_id, score=score))
                count, points = count + 1, points + score
            else:
                count, points = max(count, 1), points + score - entry.score
                entry.score = score
            book.rating = min(5, max(1, points / count))
            book.total_rating = count
        return book

    # Highlights ---------------------------------------------------------
    def add_highlight(self, user_id, book_id, idea_id, text):
        text = ' '.join((text or '').split())
        if not text or len(text) > MAX_HIGHLIGHT_LENGTH:
            return None
        if Ideas.active().filter_by(id=idea_id, book_id=book_id).first() is None:
            return None
        with transaction() as session:
            existing = Highlight.query.filter_by(user_id=user_id, idea_id=idea_id, text=text).first()
            if existing:
                return existing
            highlight = Highlight(user_id=user_id, idea_id=idea_id, text=text)
            session.add(highlight)
        return highlight

    def remove_highlight(self, user_id, highlight_id):
        with transaction() as session:
            highlight = Highlight.query.filter_by(id=highlight_id, user_id=user_id).first()
            if highlight is None:
                return False
            session.delete(highlight)
        return True

    def idea_highlights(self, user_id, idea_id):
        return Highlight.query.filter_by(user_id=user_id, idea_id=idea_id).order_by(Highlight.id).all()

    def book_highlights(self, user_id, book_id):
        return Highlight.query.join(Ideas, Ideas.id == Highlight.idea_id).filter(
            Highlight.user_id == user_id, Ideas.book_id == book_id, Ideas.deleted_at.is_(None)
        ).order_by(Highlight.id).all()

    def highlights_by_book(self, user_id):
        """Return [(book, [highlight, ...])], most recent book first."""
        rows = Highlight.query.join(Ideas, Ideas.id == Highlight.idea_id).join(
            Books, Books.id == Ideas.book_id
        ).filter(
            Highlight.user_id == user_id, Ideas.deleted_at.is_(None),
            Books.deleted_at.is_(None), Books.is_draft.is_(False),
        ).order_by(Highlight.id.desc()).add_entity(Books).all()
        groups = {}
        for highlight, book in rows:
            groups.setdefault(book.id, (book, []))[1].append(highlight)
        return list(groups.values())

    # Suggestions --------------------------------------------------------
    def recommend(self, user, limit=20):
        """Unread books from the categories this reader leans towards."""
        started = [row.book_id for row in ReadingProgress.query.filter_by(user_id=user.id)]
        saved = [row.book_id for row in Bookmarks.query.filter_by(user_id=user.id, deleted_at=None)]
        seen = set(started) | set(saved)

        weights = Counter()
        for category in user.interests:
            weights[category.id] += 3
        for topic in user.followed_topics:
            weights[topic.category_id] += 2
        if seen:
            for book in Books.active().filter(Books.id.in_(seen)):
                for category in book.categories:
                    weights[category.id] += 1

        picks = []
        if weights:
            query = shown_books().filter(
                Books.categories.any(Categories.id.in_([key for key, _ in weights.most_common(5)]))
            )
            if seen:
                query = query.filter(Books.id.notin_(seen))
            pool = query.order_by(*SORTS['relevant']).limit(limit * 3).all()
            pool.sort(key=lambda book: -sum(weights[c.id] for c in book.categories))
            picks = pool[:limit]
        if len(picks) < limit:
            exclude = seen | {book.id for book in picks}
            picks += book_service.popular(limit - len(picks), exclude=exclude)
        return picks


library_service = LibraryService()
