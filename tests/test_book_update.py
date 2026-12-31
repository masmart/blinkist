from io import BytesIO

from openpyxl import Workbook

from config import db
from models.Author import Authors
from models.Book import Audios, Books, Ideas
from models.Category import Categories
from conftest import make_book
from test_catalog_export import exported
from services.importer import EXPORT_COLUMNS

HEADER = [title for title, _ in EXPORT_COLUMNS]


def send(admin, rows, action='save', header=HEADER):
    workbook = Workbook()
    for row in [header, *rows]:
        workbook.active.append(row)
    stream = BytesIO()
    workbook.save(stream)
    stream.seek(0)
    return admin.post('/admin/import/update', data={'file': (stream, 'a.xlsx'), 'action': action})


def row(original, title=None, idea=None, text=None, **values):
    cells = {'عنوان': title, 'عنوان اصلی': original, 'عنوان ایده‌های کتاب': idea, 'متن ایده کتاب': text}
    cells.update({'نویسنده': values.get('author'), 'دسته‌بندی‌های دیگر (اختیاری)': values.get('categories'),
                  'زیرنویس': values.get('tagline'), 'توضیحات': values.get('description'),
                  'بهترین جملهٔ کتاب': values.get('quote'), 'مناسب چه کسی است؟ (۲)': values.get('who')})
    return [cells.get(name) for name in HEADER]


def english_author(name='Dan Lyons'):
    author = Authors(name=name, original_name=name, bio='<p>bio</p>')
    db.session.add(author)
    db.session.commit()
    return author


def test_update_changes_the_book_its_author_and_ideas(app, admin):
    with app.app_context():
        english_author()
        make_book('Disrupted', ideas=2, title='Disrupted')
        make_book('Other', ideas=0)
        db.session.add(Categories(name='ذهن-آگاهی و شادی', original_name='m', slug='m', description='-'))
        db.session.commit()
    values = dict(author='دن لایونز', categories='روان‌شناسی؛ ذهن‌آگاهی و شادی', tagline='زیر', description='یک\n\nدو', quote='جمله', who='کسی')
    rows = [row(' disrupted', 'مختل‌شده', 'پیش‌گفتار', 'متن <b>', **values), row('Disrupted', 'مختل‌شده', 'ایدهٔ یک', None, **values)]

    page = send(admin, rows, 'check')
    assert page.status_code == 200 and 'فایل ایرادی ندارد' in page.text and 'مختل‌شده' in page.text
    with app.app_context():
        assert Books.query.filter_by(slug='Disrupted').one().title == 'Disrupted'
        assert Authors.query.one().name == 'Dan Lyons'

    assert 'آپدیت شد' in send(admin, rows).text
    with app.app_context():
        book = Books.query.filter_by(slug='Disrupted').one()
        assert (book.title, book.original_title, book.tagline, book.tagline_html) == ('مختل‌شده', 'Disrupted', 'زیر', 'زیر')
        assert (book.description, book.best_quote, book.who_should_read_2) == ('<p>یک</p><p>دو</p>', 'جمله', 'کسی')
        assert [category.name for category in book.categories] == ['روان‌شناسی', 'ذهن-آگاهی و شادی']
        author = Authors.query.one()
        assert (author.name, author.original_name, author.bio) == ('دن لایونز', 'Dan Lyons', '<p>bio</p>')
        assert Books.query.filter_by(slug='Other').one().author_name == 'دن لایونز'
        ideas = Ideas.query.filter_by(book_id=book.id).order_by(Ideas.order).all()
        assert [(idea.title, idea.text) for idea in ideas] == [
            ('پیش‌گفتار', '<p>متن &lt;b&gt;</p>'), ('ایدهٔ یک', '<p>متن کامل ایده 1</p>'),
        ]
    assert '۰ کتاب عوض شد و ۱ کتاب تغییری ندارد' in send(admin, rows).text


def test_an_untouched_export_changes_nothing(app, admin):
    with app.app_context():
        book = make_book('first', ideas=2)
        book.description = '<p>یک <strong>مهم</strong></p>'
        Ideas.query.filter_by(order=1).one().text = '<p>' + 'آ ' * 40_000 + '</p>'
        db.session.commit()
    export = exported(admin)[0]
    page = admin.post('/admin/import/update', data={'file': (BytesIO(export), 'a.xlsx'), 'action': 'save'})
    assert '۰ کتاب عوض شد و ۱ کتاب تغییری ندارد' in page.text
    with app.app_context():
        assert 'strong' in Books.query.one().description


def test_one_wrong_row_saves_nothing(app, admin):
    with app.app_context():
        make_book('one', ideas=3)
        make_book('two', ideas=1)
    page = send(admin, [
        row('one', 'تازه', 'الف', 'متن', categories='ناشناخته', quote='ن' * 256),
        row('two', 'دو', 'الف', 'متن'), row('two', 'سه', 'ب', 'متن'), row('missing', 'x'), row(None, 'بی‌نام'),
    ])
    assert page.status_code == 400
    for text in ('«ناشناخته» وجود ندارد', '۲۵۵ نویسه', '۱ ایده دارد و سایت ۳ ایده', 'فرق دارد', '«missing» در سایت پیدا نشد', 'خالی است'):
        assert text in page.text
    with app.app_context():
        assert {book.title for book in Books.query} == {'one', 'two'}
    assert 'پیدا نشد' in send(admin, [['x']], header=['ستون']).text
    assert 'باز نشد' in admin.post('/admin/import/update', data={'file': (BytesIO(b'x'), 'a.xlsx')}).text
    assert 'انتخاب کنید' in admin.post('/admin/import/update').text


def test_books_of_one_original_title_need_more(app, admin):
    with app.app_context():
        for slug in ('a', 'b'):
            make_book(slug, ideas=0, title=f'کتاب {slug}').original_title = 'Same'
        db.session.commit()
    assert send(admin, [row('Same', 'کتاب a', tagline='الف')]).status_code == 200
    page = send(admin, [row('Same', 'نام تازه')])
    assert page.status_code == 400 and '«a»، «b»' in page.text
    assert send(admin, [row('Same', 'نام تازه') + ['b']], header=HEADER + ['نشانی']).status_code == 200
    with app.app_context():
        assert {book.slug: (book.title, book.tagline) for book in Books.query} == {'a': ('کتاب a', 'الف'), 'b': ('نام تازه', 'کوتاه')}


def test_new_ideas_follow_the_old_ones(app, admin):
    with app.app_context():
        book = make_book('one', ideas=1)
        make_book('none', ideas=0)
        book_id = book.id
    rows = [row('one', None, 'پیش‌گفتار', 'متن'), row('one', None, 'یک', 'متن')]
    assert send(admin, rows + [row('none', None, 'یک', 'متن')]).status_code == 200
    with app.app_context():
        assert [idea.order for idea in Ideas.query.filter_by(book_id=book_id).order_by(Ideas.order)] == [0, 1]
        assert {book.slug: book.ideas for book in Books.query} == {'one': 1, 'none': 1}
        idea = Ideas.query.filter_by(book_id=book_id).first()
        db.session.add(Audios(book_id=book_id, idea_id=idea.id, file='a.mp3', order=0))
        db.session.commit()
    assert 'صوت جدا دارند' in send(admin, rows + [row('one', None, 'دو', 'متن')]).text


def test_authors_are_linked_renamed_or_made(app, admin):
    with app.app_context():
        paul = english_author('Paul Vigna')
        make_book('two', ideas=0)
        make_book('combined', ideas=0).authors = [english_author('Paul Vigna and Michael Casey')]
        make_book('persian', ideas=0).authors = [english_author('نویسندهٔ دیگر')]
        assert Books.query.filter_by(slug='two').one().authors == [paul]
        db.session.commit()
    page = send(admin, [
        row('two', author='پل ویگنا و مایکل کیسی'), row('combined', author='پل ویگنا و مایکل کیسی'),
        row('persian', author='کس تازه'),
    ])
    assert page.status_code == 200
    with app.app_context():
        names = {book.slug: [author.name for author in book.authors] for book in Books.query}
        assert names == {'two': ['پل ویگنا', 'مایکل کیسی'], 'combined': ['پل ویگنا و مایکل کیسی'], 'persian': ['کس تازه']}
        assert Authors.query.filter_by(name='نویسندهٔ دیگر').count() == 1


def test_update_requires_admin(client, member):
    assert client.post('/admin/import/update').status_code == 302
    assert member.post('/admin/import/update').status_code == 403
