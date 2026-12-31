"""The lists of other books on a book's page and a category's page."""
from datetime import datetime, timedelta

from config import db
from models.Activity import ReadingProgress
from models.Author import Authors
from models.Book import Books
from models.Category import Categories
from services.books import book_service
from tests.conftest import make_book


def slugs(books):
    return [book.slug for book in books]


def test_similar_and_popular_are_two_different_lists(app, member, reader):
    with app.app_context():
        for number in range(40):
            make_book(f'b{number}', ideas=1).authors = [Authors(name=f'n{number}', original_name=f'n{number}', bio='.')]
        books = Books.query.order_by(Books.id).all()
        other = Categories(name='پول', original_name='Money', slug='money', description='.')
        for number in (5, 20):
            books[number].categories.append(other)
        books[33].authors = books[20].authors
        db.session.flush()
        db.session.add(ReadingProgress(user_id=reader, book_id=books[2].id))
        db.session.add(ReadingProgress(user_id=reader, book_id=books[3].id, updated_at=datetime.utcnow() - timedelta(days=60)))
        db.session.commit()

        similar = book_service.similar(books[20])
        assert slugs(similar)[:4] == ['b33', 'b5', 'b19', 'b21'] and len(similar) == 10
        assert slugs(book_service.similar(books[10])) != slugs(similar)
        popular = book_service.in_demand(exclude=[books[20].id, *(book.id for book in similar)])
        assert slugs(popular)[:3] == ['b2', 'b0', 'b1'] and len(popular) == 10
        assert not {*slugs(similar), 'b20'} & set(slugs(popular))
        assert slugs(book_service.in_demand(3, other.id)) == ['b5', 'b20']
        for number in (5, 20):
            books[number].is_draft = True
        db.session.commit()
        assert 'b5' not in slugs(book_service.similar(books[20])) and book_service.in_demand(3, other.id) == []

    page = member.get('/book/b10').text
    first, second = page.split('عناوین مشابه')[1].split('پرطرفدارها')[:2]
    assert '/book/b11"' in first and '/book/b11"' not in second and '/book/b2"' in second


def test_a_book_without_anything_in_common(app):
    with app.app_context():
        make_book('one')
        alone = make_book('alone')
        alone.authors, alone.categories = [], []
        db.session.commit()
        assert book_service.similar(alone) == []
        assert slugs(book_service.in_demand(exclude=[alone.id])) == ['one']


def test_a_category_does_not_repeat_its_books(app, client, member):
    with app.app_context():
        for number in range(12):
            make_book(f'b{number}', ideas=1)
    for browser in (client, member):
        popular, classics = browser.get('/category/psychology').text.split('عناوین پایه در')
        assert '/book/b0"' in popular and '/book/b0"' not in classics and '/book/b9"' in classics
