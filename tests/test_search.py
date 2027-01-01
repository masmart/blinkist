import pytest

from config import db
from models.Author import Authors
from models.Book import Books
from tests.conftest import make_book

TITLES = {
    'عادت‌های اتمی': ('عادت های اتمی', 'عادتهای اتمی', 'عادت‌های', 'عادت‌هاي اتمي'),
    'هنرِ گفت‌وگو': ('هنر گفت و گو', 'هنر گفتوگو', 'هنرِ گفت‌وگو'),
    'مُؤلّفِ قرآن': ('مولف قران', 'مؤلف قرآن'),
    'خلاصهٔ تاریخ': ('خلاصه تاریخ', 'خلاصه ی تاریخ', 'خلاصه‌ی تاریخ', 'خلاصۀ تاریخ'),
    'مسئله‌ی ما': ('مسئله ما', 'مسئلهٔ ما', 'مسیله ما'),
    'جزء از کل': ('جز از کل', 'جزء از کل'),
    '۴۸ قانون قدرت': ('48 قانون', '۴۸ قانون', '٤٨ قانون'),
    'کتاب: چرا؟': ('کتاب چرا', 'كتاب چرا'),
}


@pytest.mark.parametrize('title', TITLES)
def test_a_title_is_found_however_it_is_typed(app, client, title):
    with app.app_context():
        make_book('wanted', title=title)
        make_book('other', title='راه روشن')
        db.session.commit()
    for typed in TITLES[title]:
        found = client.get('/api/search', query_string={'q': typed}).json
        assert [item['title'] for item in found] == [title], typed


def test_authors_are_found_too_and_signs_alone_find_nothing(app, client, admin):
    with app.app_context():
        book = make_book('wanted', title='x')
        book.authors[0].name = 'رضا امیرخانی‌نژاد'
        db.session.commit()
    assert len(client.get('/api/search', query_string={'q': 'امیر خانی نژاد'}).json) == 1
    assert len(admin.get('/admin/pick/authors', query_string={'q': 'اميرخاني نژاد'}).json) == 1
    for typed in ('؟', '%', '_', '\u200c', '\\'):
        assert client.get('/api/search', query_string={'q': typed}).json == []
