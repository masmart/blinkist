"""Update books, authors and ideas from an edited copy of the Excel export.

The export has one row for each idea and repeats the book's fields in all of
them. A book is found by its original title, so the Persian title may change.
The whole file is checked first; one wrong row means that nothing is saved.
"""
from collections import defaultdict
import re

from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from sqlalchemy.orm import selectinload

from models.Author import Authors
from models.Book import Audios, Books, Ideas, book_authors, book_categories
from models.Category import Categories
from services.books import book_service
from services.importer import BOOK_SHEET, CELL_LIMIT, open_workbook, sheet_rows, to_html, to_plain
from services.links import save_links
from services.text import fa_digits, loose_key
from services.unit_of_work import transaction

COLUMNS = {
    'عنوان اصلی': 'original_title', 'عنوان': 'title', 'دسته‌بندی‌های دیگر (اختیاری)': 'categories',
    'زیرنویس': 'tagline', 'نویسنده': 'author', 'توضیحات': 'description', 'بهترین جملهٔ کتاب': 'best_quote',
    'مناسب چه کسی است؟ (۱)': 'who_should_read_1', 'مناسب چه کسی است؟ (۲)': 'who_should_read_2',
    'مناسب چه کسی است؟ (۳)': 'who_should_read_3', 'عنوان ایده‌های کتاب': 'idea_title', 'متن ایده کتاب': 'idea_text',
    # Not in the export; only needed to tell two books of one original title apart.
    'نشانی': 'slug',
}
LABELS = {field: label for label, field in COLUMNS.items()} | {'categories': 'دسته‌بندی‌های دیگر'}
PLAIN_FIELDS = ('title', 'tagline', 'best_quote', 'who_should_read_1', 'who_should_read_2', 'who_should_read_3')
BOOK_FIELDS = PLAIN_FIELDS + ('description', 'author', 'categories')
PERSIAN = re.compile(r'[\u0600-\u06ff]')


def _title_key(value):
    return ' '.join(str(value or '').replace('’', "'").split()).casefold()


def _same_text(stored_html, text):
    """An untouched cell must not cost the stored text its bold parts and links."""
    stored = ILLEGAL_CHARACTERS_RE.sub('', to_plain(stored_html)).strip()
    text = text.replace('\r\n', '\n').strip()
    if len(stored) > CELL_LIMIT:
        # A text over several cells may have lost the space where it was cut.
        return ''.join(stored.split()) == ''.join(text.split())
    return stored == text


class _Update:
    """What one file changes. Nothing is stored before ``save``."""

    def __init__(self, stream):
        self.errors, self.books = [], []
        self.names = {}
        self.renames, self.new_authors = {}, []
        rows = self._read(stream)
        if rows:
            self._plan(rows)

    def _read(self, stream):
        workbook = open_workbook(stream, self.errors)
        if workbook is None:
            return []
        name = BOOK_SHEET if BOOK_SHEET in workbook.sheetnames else workbook.sheetnames[0]
        rows = list(sheet_rows(workbook, name, COLUMNS, self.errors))
        if not rows and not self.errors:
            self.errors.append('هیچ ردیفی پیدا نشد.')
        return rows

    def _plan(self, rows):
        for author in Authors.active().order_by(Authors.id.desc()):
            self.names[loose_key(author.name)] = author
        self.categories = {loose_key(category.name): category for category in Categories.active()}
        groups = self._group(rows)
        ideas, voiced = defaultdict(list), set()
        ids = list(groups)
        for start in range(0, len(ids), 500):
            part = ids[start:start + 500]
            for idea in Ideas.active().filter(Ideas.book_id.in_(part)).order_by(Ideas.order, Ideas.id):
                ideas[idea.book_id].append(idea)
            voiced.update(book_id for book_id, in Audios.active().filter(
                Audios.book_id.in_(part), Audios.idea_id.isnot(None),
            ).with_entities(Audios.book_id))
        for book, book_rows in groups.values():
            self._plan_book(book, book_rows, ideas[book.id], book.id in voiced)

    def _group(self, rows):
        """Gather the rows of each book, in the order of the file."""
        books = Books.kept().options(selectinload(Books.categories)).all()
        by_slug = {book.slug: book for book in books}
        by_title = defaultdict(list)
        for book in books:
            by_title[_title_key(book.original_title)].append(book)
        groups, told = {}, set()
        for number, row in rows:
            original, slug = str(row.get('original_title', '')), str(row.get('slug', ''))
            if slug:
                found = [by_slug[slug]] if slug in by_slug else []
            else:
                found = by_title[_title_key(original)] if original else []
            if len(found) > 1:
                title = loose_key(row.get('title'))
                found = [book for book in found if loose_key(book.title) == title] or found
            if len(found) == 1:
                groups.setdefault(found[0].id, (found[0], []))[1].append((number, row))
                continue
            name = slug or original
            if name and name in told:
                continue
            told.add(name)
            where = f'ردیف {fa_digits(number)}: '
            if not name:
                self.errors.append(where + '«عنوان اصلی» خالی است و معلوم نیست این ردیف برای کدام کتاب است.')
            elif not found:
                self.errors.append(where + f'کتابی با {"نشانی" if slug else "عنوان اصلی"} «{name}» در سایت پیدا نشد.')
            else:
                slugs = '، '.join(f'«{book.slug}»' for book in found)
                self.errors.append(
                    where + f'چند کتاب عنوان اصلی «{name}» را دارند. ستونی به نام «نشانی» اضافه کنید و'
                    f' نشانی کتاب درست را در ردیف‌هایش بنویسید: {slugs}'
                )
        return groups

    def _plan_book(self, book, rows, ideas, voiced):
        def wrong(number, text):
            self.errors.append(f'ردیف {fa_digits(number)} («{book.title}»): {text}')

        values = {}
        for number, row in rows:
            for field in BOOK_FIELDS:
                if field not in row:
                    continue
                text = str(row[field])
                if values.setdefault(field, text) != text:
                    wrong(number, f'«{LABELS[field]}» با ردیف‌های دیگر همین کتاب فرق دارد.')
        first = rows[0][0]
        for field in PLAIN_FIELDS:
            if len(values.get(field, '')) > 255:
                wrong(first, f'«{LABELS[field]}» بیش از ۲۵۵ نویسه است.')

        plan = {'book': book, 'old_title': book.title, 'fields': {}, 'authors': None, 'categories': None, 'ideas': []}
        labels = []
        for field in PLAIN_FIELDS:
            if field in values and values[field] != (getattr(book, field) or '').strip():
                plan['fields'][field] = values[field]
                labels.append(LABELS[field])
        if 'description' in values and not _same_text(book.description, values['description']):
            plan['fields']['description'] = to_html(values['description'])
            labels.append(LABELS['description'])
        if 'author' in values and self._plan_authors(plan, values['author'], lambda text: wrong(first, text)):
            labels.append(LABELS['author'])
        if 'categories' in values and self._plan_categories(plan, values['categories'], lambda text: wrong(first, text)):
            labels.append(LABELS['categories'])
        self._plan_ideas(plan, rows, ideas, voiced, wrong)

        new = sum(1 for idea, _ in plan['ideas'] if idea is None)
        plan.update(
            title=values.get('title', book.title), labels=labels, new_ideas=new, changed_ideas=len(plan['ideas']) - new,
        )
        self.books.append(plan)

    def _plan_authors(self, plan, text, wrong):
        current = list(plan['book'].authors)

        def name_of(author):
            return self.renames.get(author, author.name)

        if loose_key('، '.join(name_of(author) for author in current)) == loose_key(text):
            # Another book of this file may have given the author the new name already.
            return any(author in self.renames for author in current)
        names = [name.strip() for name in re.split('[،؛;,]', text) if name.strip()]
        # One stored author may stand for two people, such as "Paul Vigna and Michael J. Casey".
        joined = len(current) == 1 and re.search(r'\band\b|[&,]|\sو\s', name_of(current[0]))
        if len(names) == 1 and not joined and loose_key(names[0]) not in self.names:
            names = [name.strip() for name in re.split(r'\sو\s', names[0]) if name.strip()]
        elif joined and len(names) > 1:
            names = [text]
        if not names:
            return False
        if any(len(name) > 255 for name in names):
            wrong('نام نویسنده بیش از ۲۵۵ نویسه است.')
            return False
        chosen = []
        for place, name in enumerate(names):
            author = self.names.get(loose_key(name))
            if author is None and len(names) == len(current):
                old = current[place]
                # A name written in Persian for the first time is the same person, in every book.
                if PERSIAN.search(name) and not PERSIAN.search(name_of(old)):
                    author, self.renames[old] = old, name
            if author is None:
                author = Authors(name=name, original_name=name, bio='')
                self.new_authors.append(author)
            self.names[loose_key(name)] = author
            if author not in chosen:
                chosen.append(author)
        if chosen != current:
            plan['authors'] = chosen
        return True

    def _plan_categories(self, plan, text, wrong):
        found = []
        for name in filter(None, (name.strip() for name in re.split('[،؛;,\n]', text))):
            category = self.categories.get(loose_key(name))
            if category is None:
                wrong(f'دسته‌بندی «{name}» وجود ندارد.')
            elif category not in found:
                found.append(category)
        current = list(plan['book'].categories)
        # The file holds only the other categories; the main one stays first.
        chosen = current[:1] + [category for category in found if category not in current[:1]]
        if not found or chosen == current:
            return False
        plan['categories'] = chosen
        return True

    def _plan_ideas(self, plan, rows, ideas, voiced, wrong):
        cells = []
        for number, row in rows:
            title, text = str(row.get('idea_title', '')), str(row.get('idea_text', ''))
            # The export continues a text that is too long for one cell in the next row.
            if cells and title and cells[-1][1] == title and cells[-1][3] > CELL_LIMIT - 100:
                cells[-1] = (cells[-1][0], title, cells[-1][2] + text, len(text))
            else:
                cells.append((number, title, text, len(text)))
        # A file may hold a book's own fields alone.
        if not any(title or text for _, title, text, _ in cells):
            return
        counts = f'فایل {fa_digits(len(cells))} ایده دارد و سایت {fa_digits(len(ideas))} ایده'
        if len(cells) < len(ideas):
            wrong(cells[0][0], counts + '. ایده‌ها به ترتیب جایگزین می‌شوند، پس همهٔ ردیف‌های کتاب لازم است.')
            return
        if ideas and voiced and len(cells) > len(ideas):
            wrong(cells[0][0], counts + ' که صوت جدا دارند. اول ایده‌های تازه را در صفحهٔ کتاب بسازید.')
            return
        if ideas:
            order = ideas[-1].order + 1 - len(ideas)
        else:
            order = 0 if loose_key(cells[0][1]) in {loose_key('پیش‌گفتار'), loose_key('مقدمه')} else 1
        for place, (number, title, text, _) in enumerate(cells):
            if len(title) > 255:
                wrong(number, 'عنوان ایده بیش از ۲۵۵ نویسه است.')
            if place >= len(ideas):
                if not (title and text):
                    wrong(number, 'برای ایدهٔ تازه، عنوان و متن لازم است.')
                plan['ideas'].append((None, {'title': title, 'text': to_html(text), 'order': order + place}))
                continue
            idea, values = ideas[place], {}
            if title and title != idea.title.strip():
                values['title'] = title
            if text and not _same_text(idea.text, text):
                values['text'] = to_html(text)
            if values:
                plan['ideas'].append((idea, values))

    def save(self):
        with transaction() as session, session.no_autoflush:
            for author, name in self.renames.items():
                author.original_name = author.original_name or author.name
                author.name = name
            session.add_all(self.new_authors)
            for plan in self.books:
                book = plan['book']
                for field, value in plan['fields'].items():
                    setattr(book, field, value)
                if 'tagline' in plan['fields']:
                    book.tagline_html = book.tagline
                for idea, values in plan['ideas']:
                    if idea is None:
                        session.add(Ideas(book_id=book.id, **values))
                    else:
                        for field, value in values.items():
                            setattr(idea, field, value)
                if plan['authors']:
                    save_links(book_authors, book, 'book_id', plan['authors'])
                if plan['categories']:
                    save_links(book_categories, book, 'book_id', plan['categories'])
                if plan['new_ideas']:
                    session.flush()
                    book_service.sync_counts(book)


def run(stream, save):
    """Check the file and, when ``save`` is true and it is clean, store it."""
    update = _Update(stream)
    changed = [plan for plan in update.books if plan['labels'] or plan['ideas']]
    report = {
        'errors': update.errors, 'saved': False, 'same': len(update.books) - len(changed),
        'books': [{key: plan[key] for key in ('old_title', 'title', 'labels', 'changed_ideas', 'new_ideas')} for plan in changed],
        'renamed': [(author.name, name) for author, name in update.renames.items()],
        'new_authors': [author.name for author in update.new_authors],
    }
    if save and not update.errors:
        update.save()
        report['saved'] = True
    return report
