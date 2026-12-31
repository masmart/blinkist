"""Shorts: one book in a few screens, put together from what its page already says."""
from random import Random

from config import db
from models.Book import Audios, Ideas, book_categories
from services import settings
from services.books import book_service
from services.library import library_service
from services.seo import plain
from services.storage import media_url
from services.subscriptions import subscription_service

# How many a visitor without access can finish in a day.
FREE = 6
LIMIT = 24
POINTS = 5


def _sentences(html, length=380):
    """Plain text that ends with a whole sentence where it can."""
    text = plain(html, length)
    if not text.endswith('…'):
        return text
    end = max(text.rfind(mark) for mark in '.!؟?')
    return text[:end + 1] if end > length // 3 else text


def _pool(user):
    """Books and why each is here, the free one of the day first."""
    daily = book_service.daily()
    signed_in = user.is_authenticated
    lists = [
        ('today', [daily] if daily else []),
        ('you', library_service.recommend(user, 12) if signed_in else []),
        ('demand', book_service.in_demand(12)),
        ('new', book_service.newest(8)),
        ('popular', book_service.popular(LIMIT)),
    ]
    known, found = set(), []
    for kind, books in lists:
        for book in books:
            if book.tagline and book.id not in known:
                known.add(book.id)
                found.append((kind, book))
    found = found[:LIMIT]
    # The same order all day, and another one tomorrow.
    chance = Random(f'{book_service.today()} {user.id if signed_in else 0}')
    rest = [item for item in found if item[0] != 'today']
    chance.shuffle(rest)
    return [item for item in found if item[0] == 'today'] + rest, chance


def _question(book, about, others, chance):
    """Which book, or whose, unless the text has given it away."""
    shown = f'{book.tagline} {about}'
    for text, answer, wrong in (
        ('فکر می‌کنید این حرف از کدام کتاب است؟', book.title, [other.title for other in others]),
        ('فکر می‌کنید این کتاب را چه کسی نوشته است؟', book.author_name, [other.author_name for other in others]),
    ):
        wrong = sorted({item for item in wrong if item and item != answer})
        if answer and answer not in shown and len(wrong) >= 2:
            options = [answer, *chance.sample(wrong, 2)]
            chance.shuffle(options)
            return {'text': text, 'options': options, 'answer': options.index(answer)}
    return None


def _takeaways(book, ideas):
    points = [idea.title for idea in ideas if idea.order > 0 and idea.title][:POINTS]
    if points:
        return {'title': 'نکته‌های کلیدی', 'points': points}
    readers = (book.who_should_read_1, book.who_should_read_2, book.who_should_read_3)
    return {'title': 'این کتاب برای کیست؟', 'points': [text for text in readers if text]}


def shorts(user):
    found, chance = _pool(user)
    books = [book for _, book in found]
    ids = [book.id for book in books]
    ideas, sounds, categories = {}, {}, {}
    # Only what is shown: the full text of every idea would be a lot to read.
    for row in Ideas.active().filter(Ideas.book_id.in_(ids)).order_by(Ideas.order, Ideas.id).with_entities(
        Ideas.id, Ideas.book_id, Ideas.order, Ideas.title, Ideas.sample_text
    ):
        ideas.setdefault(row.book_id, []).append(row)
    for audio in Audios.active().filter(
        Audios.book_id.in_(ids), Audios.sample_file.isnot(None), Audios.sample_file != ''
    ).order_by(Audios.order):
        sounds.setdefault(audio.book_id, audio)
    for book_id, category_id in db.session.query(book_categories.c.book_id, book_categories.c.category_id).filter(
        book_categories.c.book_id.in_(ids)
    ):
        categories.setdefault(book_id, []).append(category_id)

    items = []
    for kind, book in found:
        own, about, sound = ideas.get(book.id, []), _sentences(book.description), sounds.get(book.id)
        # The words of a sample are those of the idea that it was recorded from.
        words = next((idea.sample_text for idea in own if sound and idea.id == sound.idea_id), None)
        items.append({
            'book': book, 'kind': kind, 'about': about, 'categories': sorted(categories.get(book.id, [])),
            'speech': {'audio': media_url(sound.sample_file), 'text': plain(words, 2000)} if words else None,
            'question': _question(book, f'{about} {plain(words, 2000)}', [other for other in books if other is not book], chance),
            'takeaways': _takeaways(book, own),
        })
    return items


def free_shorts(user):
    """How many a day this visitor can finish; 0 for no limit."""
    if not settings.subscription_required():
        return 0
    return 0 if user.is_authenticated and subscription_service.is_subscriber(user.id) else FREE
