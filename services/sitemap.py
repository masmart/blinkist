"""What the site map page lists."""
import unicodedata

from models.Book import Books
from models.Category import Categories
from models.Collection import Collections

PERSIAN = 'ابپتثجچحخدذرزژسشصضطظعغفقکگلمنوهی'
_SAME = str.maketrans('آأإٱيىكةؤئ', 'ااااییکهوی')


def initial(title):
    """The letter a title is filed under; ``#`` for digits and all else."""
    for sign in title:
        if sign.isalnum():
            sign = unicodedata.normalize('NFKD', sign.translate(_SAME))[0].upper()
            return sign if sign in PERSIAN or 'A' <= sign <= 'Z' else '#'
    return '#'


def _place(letter):
    if letter == '#':
        return 0, 0
    return (1, PERSIAN.index(letter)) if letter in PERSIAN else (2, ord(letter))


def _order(title):
    """Sort as a Persian reader expects; the code points of پ چ ژ ک گ ی do not."""
    letters = (sign for sign in title.translate(_SAME).casefold() if sign.isalnum())
    return [(1, PERSIAN.index(sign)) if sign in PERSIAN else (0, ord(sign)) for sign in letters]


def site_map():
    shelves = {}
    for title, slug in Books.active().with_entities(Books.title, Books.slug):
        shelves.setdefault(initial(title), []).append((title, slug))
    return {
        'categories': Categories.active().order_by(Categories.name).all(),
        'collections': Collections.active().order_by(Collections.created_at.desc()).all(),
        'letters': [
            (letter, sorted(shelves[letter], key=lambda book: _order(book[0]))) for letter in sorted(shelves, key=_place)
        ],
    }
