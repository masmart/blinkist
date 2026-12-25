"""Content management. Every view here sits behind ``require_admin``."""
from datetime import datetime, timedelta
import re
from types import SimpleNamespace
from urllib.parse import urlsplit

from flask import abort, current_app, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user
from sqlalchemy import func

from config import db
from models.Activity import Highlight, Rating, ReadingProgress
from models.Author import Authors
from models.Book import Audios, Books, Ideas
from models.Category import Categories
from models.Collection import Collections, Curators
from models.Site import ContactMessages, SitePages
from models.Subscription import Coupons, Orders, Plans, Subscriptions
from models.Topic import Topics
from models.User import Bookmarks, Users
from services import importer, pages
from services.auth import AuthService
from services.books import book_service
from services.payments import get_gateway
from services.storage import AUDIO_EXTENSIONS, IMAGE_EXTENSIONS, storage_service
from services.subscriptions import subscription_service
from services.text import normalize_query, unique_slug
from services.unit_of_work import transaction

PER_PAGE = 20


# Helpers ----------------------------------------------------------------
def _text(name, limit=None):
    value = request.form.get(name, '').strip()
    return value[:limit] if limit else value


def _page(query):
    return query.paginate(page=request.args.get('page', 1, type=int), per_page=PER_PAGE, error_out=False)


def _find(model, name='id'):
    """Load the active row named in the query string, or answer 404."""
    return model.active().filter_by(id=request.args.get(name, type=int)).first_or_404()


def _optional(model):
    return _find(model) if request.args.get('id') else None


def _missing(fields):
    """Return an error for each empty required field: {label: value}."""
    return [f'«{label}» را وارد کنید.' for label, value in fields.items() if not value]


def _upload(field, bucket_key, extensions):
    return storage_service.upload(
        request.files[field], current_app.config[bucket_key], request.remote_addr, extensions
    )


def _file_errors(field, extensions, required=False, label='فایل'):
    uploaded = request.files.get(field)
    if not uploaded:
        return [f'{label} را انتخاب کنید.'] if required else []
    try:
        storage_service.check(uploaded, extensions)
    except ValueError as error:
        return [str(error)]
    return []


def _invalid(template, errors, **context):
    for error in errors:
        flash(error, 'error')
    return render_template(template, **context), 400


def _apply(target, values):
    for name, value in values.items():
        setattr(target, name, value)


def _lines(name):
    return list(dict.fromkeys(line.strip() for line in _text(name).splitlines() if line.strip()))


def _books_from_slugs(name, errors):
    """Read one book slug per line, reporting the ones that do not exist."""
    slugs = _lines(name)
    found = {book.slug: book for book in Books.active().filter(Books.slug.in_(slugs))} if slugs else {}
    errors.extend(f'کتابی با نشانی «{slug}» پیدا نشد.' for slug in slugs if slug not in found)
    return [found[slug] for slug in slugs if slug in found]


# Overview ---------------------------------------------------------------
def dashboard_view():
    stats = [
        ('کتاب', Books.active().count(), 'admin_bp.books_view'),
        ('نویسنده', Authors.active().count(), 'admin_bp.authors_view'),
        ('دسته‌بندی', Categories.active().count(), 'admin_bp.categories_view'),
        ('مجموعه', Collections.active().count(), 'admin_bp.collections_view'),
        ('موضوع', Topics.active().count(), 'admin_bp.topics_view'),
        ('کاربر', Users.active().count(), 'admin_bp.report_view'),
    ]
    without_text = Books.active().filter(~Books.id.in_(Ideas.active().with_entities(Ideas.book_id)))
    return render_template(
        'admin/dashboard.html', stats=stats, empty_count=without_text.count(),
        drafts=[(slug, title) for slug, title in pages.TITLES.items() if slug not in pages.published_slugs()],
        messages=ContactMessages.query.filter_by(answered_at=None).count(),
        empty_books=without_text.order_by(Books.id.desc()).limit(10).all(),
    )


def report_view():
    def top(model, *conditions):
        total = func.count(model.id)
        return db.session.query(Books, total).join(model, model.book_id == Books.id).filter(
            Books.deleted_at.is_(None), *conditions
        ).group_by(Books.id).order_by(total.desc(), Books.id).limit(10).all()

    return render_template(
        'admin/report.html',
        totals=[
            ('کاربر', Users.active().count()),
            ('مشترک فعال', subscription_service.active_count()),
            ('درآمد (تومان)', subscription_service.income()),
            ('شروع مطالعه', ReadingProgress.query.count()),
            ('کتاب تمام‌شده', ReadingProgress.query.filter(ReadingProgress.finished_at.isnot(None)).count()),
            ('هایلایت', Highlight.query.count()),
            ('امتیاز ثبت‌شده', Rating.query.count()),
        ],
        tables=[
            ('بیشترین شروع مطالعه', top(ReadingProgress)),
            ('بیشترین پایان مطالعه', top(ReadingProgress, ReadingProgress.finished_at.isnot(None))),
            ('بیشترین ذخیره', top(Bookmarks, Bookmarks.deleted_at.is_(None))),
        ],
    )


# Books ------------------------------------------------------------------
def books_view():
    query = normalize_query(request.args.get('q'))
    books = book_service.search(query, 'newest') if query else Books.active().order_by(Books.id.desc())
    return render_template('admin/books.html', items=_page(books), query=query)


def book_edit_view():
    book = _optional(Books)
    context = {
        'categories': Categories.active().order_by(Categories.name).all(),
        'ideas': book_service.ideas(book.id) if book else [],
        'audios': Audios.active().filter_by(book_id=book.id).order_by(Audios.order).all() if book else [],
    }
    if request.method == 'GET':
        return render_template('admin/book_edit.html', book=book or SimpleNamespace(id=None), **context)

    values = {
        'title': _text('book-title', 255),
        'original_title': _text('book-original-title', 255),
        'tagline': _text('tagline', 255),
        'description': _text('book-description'),
        'who_should_read_1': _text('who-should-read-1', 255),
        'who_should_read_2': _text('who-should-read-2', 255),
        'who_should_read_3': _text('who-should-read-3', 255),
        'best_quote': _text('best-quote', 255),
        'purchase_url': _text('purchase-url', 255),
        'read_time': request.form.get('read-time', type=int),
    }
    author_name, category_name = _text('author'), _text('book-category')
    author = Authors.active().filter_by(name=author_name).order_by(Authors.id).first()
    category = Categories.active().filter_by(name=category_name).first()
    errors = _missing({
        'عنوان': values['title'], 'عنوان اصلی': values['original_title'], 'زیرنویس': values['tagline'],
        'توضیحات': values['description'], 'زمان مطالعه': (values['read_time'] or 0) > 0,
    })
    if author is None:
        errors.append('نویسنده را از فهرست انتخاب کنید. اگر نیست، اول او را بسازید.')
    if category is None:
        errors.append('یک دسته‌بندی انتخاب کنید.')
    if values['purchase_url'] and urlsplit(values['purchase_url']).scheme not in ('http', 'https'):
        errors.append('لینک خرید باید با http یا https شروع شود.')
    errors += _file_errors('book-cover-file', IMAGE_EXTENSIONS, required=book is None, label='کاور')
    if errors:
        draft = SimpleNamespace(
            id=book.id if book else None, slug=_text('book-slug'),
            cover_image=book.cover_image if book else None,
            buy_link=values['purchase_url'], author_name=author_name, primary_category=category, **values,
        )
        return _invalid('admin/book_edit.html', errors, book=draft, **context)

    cover = _upload('book-cover-file', 'MINIO_BOOK_COVER_BUCKET', IMAGE_EXTENSIONS) if request.files.get('book-cover-file') else None
    with transaction() as session:
        if book is None:
            book = Books(type='book', ideas=0, has_audio=False, published_at=func.now())
            book.slug = unique_slug(Books, _text('book-slug') or values['title'])
        elif _text('book-slug') and _text('book-slug') != book.slug:
            book.slug = unique_slug(Books, _text('book-slug'), book.id)
        _apply(book, values)
        book.tagline_html = values['tagline']
        # The form edits the main author and category; the others stay.
        book.authors = [author] + [item for item in book.authors[1:] if item is not author]
        book.categories = [category] + [item for item in book.categories[1:] if item is not category]
        if cover:
            book.cover_image = cover
        session.add(book)
        session.flush()
        book_service.sync_counts(book)
    flash('کتاب ذخیره شد.', 'success')
    return redirect(url_for('admin_bp.book_edit_view', id=book.id))


def idea_edit_view():
    book = _find(Books, 'book_id')
    idea = _optional(Ideas)
    if idea is not None and idea.book_id != book.id:
        abort(404)
    if request.method == 'GET':
        return render_template('admin/idea_edit.html', book=book, idea=idea or SimpleNamespace(id=None))
    values = {
        'title': _text('idea-title', 255),
        'text': _text('idea-text'),
        'sample_text': _text('sample-idea-text'),
    }
    errors = _missing({'عنوان': values['title'], 'متن': values['text']})
    if errors:
        return _invalid('admin/idea_edit.html', errors, book=book, idea=SimpleNamespace(id=idea.id if idea else None, **values))
    with transaction() as session:
        if idea is None:
            last = Ideas.active().filter_by(book_id=book.id).with_entities(func.max(Ideas.order)).scalar()
            idea = Ideas(book_id=book.id, order=0 if last is None else last + 1)
        _apply(idea, values)
        session.add(idea)
        session.flush()
        book_service.sync_counts(book)
    flash('ایده ذخیره شد.', 'success')
    return redirect(url_for('admin_bp.book_edit_view', id=book.id))


def audio_edit_view():
    book = _find(Books, 'book_id')
    audio = _optional(Audios)
    if audio is not None and audio.book_id != book.id:
        abort(404)
    ideas = book_service.ideas(book.id)
    if request.method == 'GET':
        return render_template('admin/audio_edit.html', book=book, ideas=ideas, audio=audio)
    idea_id = request.form.get('idea-id', type=int)
    idea = next((item for item in ideas if item.id == idea_id), None)
    errors = [] if idea else ['ایدهٔ مربوط به این صوت را انتخاب کنید.']
    errors += _file_errors('audio-file', AUDIO_EXTENSIONS, required=audio is None, label='صوت اصلی')
    errors += _file_errors('audio-sample-file', AUDIO_EXTENSIONS)
    if errors:
        return _invalid('admin/audio_edit.html', errors, book=book, ideas=ideas, audio=audio)
    full = _upload('audio-file', 'MINIO_AUDIO_BUCKET', AUDIO_EXTENSIONS) if request.files.get('audio-file') else None
    sample = _upload('audio-sample-file', 'MINIO_AUDIO_BUCKET', AUDIO_EXTENSIONS) if request.files.get('audio-sample-file') else None
    with transaction() as session:
        if audio is None:
            audio = Audios(book_id=book.id)
        audio.idea_id, audio.order = idea.id, idea.order
        if full:
            audio.file = full
        if sample:
            audio.sample_file = sample
        session.add(audio)
        session.flush()
        book_service.sync_counts(book)
    flash('صوت ذخیره شد.', 'success')
    return redirect(url_for('admin_bp.book_edit_view', id=book.id))


# Categories and authors ---------------------------------------------------
def categories_view():
    return render_template('admin/categories.html', items=_page(Categories.active().order_by(Categories.id.desc())))


def category_edit_view():
    category = _optional(Categories)
    if request.method == 'GET':
        return render_template('admin/category_edit.html', category=category or SimpleNamespace(id=None))
    values = {
        'name': _text('name', 255), 'original_name': _text('original-name', 255),
        'description': _text('description'), 'icon': _text('icon'),
    }
    errors = _missing({
        'نام': values['name'], 'نام انگلیسی': values['original_name'],
        'توضیحات': values['description'], 'آیکون': values['icon'],
    })
    if errors:
        return _invalid('admin/category_edit.html', errors, category=SimpleNamespace(id=category.id if category else None, **values))
    with transaction() as session:
        if category is None:
            category = Categories(slug=unique_slug(Categories, values['name']))
            session.add(category)
        elif category.name != values['name']:
            category.slug = unique_slug(Categories, values['name'], category.id)
        _apply(category, values)
    flash('دسته‌بندی ذخیره شد.', 'success')
    return redirect(url_for('admin_bp.categories_view'))


def authors_view():
    return render_template('admin/authors.html', items=_page(Authors.active().order_by(Authors.id.desc())))


def author_edit_view():
    author = _optional(Authors)
    if request.method == 'GET':
        return render_template('admin/author_edit.html', author=author or SimpleNamespace(id=None))
    values = {'name': _text('name', 255), 'original_name': _text('original-name', 255), 'bio': _text('bio')}
    errors = _missing({'نام': values['name'], 'نام انگلیسی': values['original_name'], 'بیوگرافی': values['bio']})
    if errors:
        return _invalid('admin/author_edit.html', errors, author=SimpleNamespace(id=author.id if author else None, **values))
    with transaction() as session:
        if author is None:
            author = Authors()
            session.add(author)
        _apply(author, values)
    flash('نویسنده ذخیره شد.', 'success')
    return redirect(url_for('admin_bp.authors_view'))


# Collections and topics ---------------------------------------------------
def collections_view():
    return render_template('admin/collections.html', items=_page(Collections.active().order_by(Collections.id.desc())))


def collection_edit_view():
    collection = _optional(Collections)
    categories = Categories.active().order_by(Categories.name).all()
    if request.method == 'GET':
        return render_template(
            'admin/collection_edit.html', categories=categories, collection=collection or SimpleNamespace(id=None),
            chosen={item.id for item in collection.categories} if collection else set(),
            slugs='\n'.join(book.slug for book in collection.active_books) if collection else '',
            curator=collection.curators.name if collection else '',
        )
    values = {
        'name': _text('name', 255), 'original_name': _text('original-name', 255),
        'tagline': _text('tagline', 255), 'description': _text('description'),
    }
    curator_name = _text('curator', 255)
    chosen = set(request.form.getlist('category', type=int))
    errors = _missing({
        'نام': values['name'], 'نام انگلیسی': values['original_name'], 'زیرنویس': values['tagline'],
        'توضیحات': values['description'], 'گردآورنده': curator_name,
    })
    books = _books_from_slugs('books', errors)
    errors += _file_errors('cover-file', IMAGE_EXTENSIONS, required=collection is None, label='کاور')
    if errors:
        draft = SimpleNamespace(id=collection.id if collection else None, cover_image=collection.cover_image if collection else None, **values)
        return _invalid(
            'admin/collection_edit.html', errors, categories=categories, collection=draft,
            chosen=chosen, slugs=_text('books'), curator=curator_name,
        )
    cover = _upload('cover-file', 'MINIO_BOOK_COVER_BUCKET', IMAGE_EXTENSIONS) if request.files.get('cover-file') else None
    with transaction() as session, session.no_autoflush:
        curator = Curators.active().filter_by(name=curator_name).order_by(Curators.id).first() or Curators(name=curator_name, avatar='')
        if collection is None:
            collection = Collections(slug=unique_slug(Collections, values['name']))
        _apply(collection, values)
        collection.curators = curator
        collection.categories = [item for item in categories if item.id in chosen]
        collection.books = books
        if cover:
            collection.cover_image = cover
        session.add(collection)
    flash('مجموعه ذخیره شد.', 'success')
    return redirect(url_for('admin_bp.collections_view'))


def topics_view():
    return render_template('admin/topics.html', items=_page(Topics.active().order_by(Topics.id.desc())))


def topic_edit_view():
    topic = _optional(Topics)
    categories = Categories.active().order_by(Categories.name).all()
    if request.method == 'GET':
        return render_template(
            'admin/topic_edit.html', categories=categories, topic=topic or SimpleNamespace(id=None),
            slugs='\n'.join(book.slug for book in topic.books if book.deleted_at is None) if topic else '',
        )
    values = {'name': _text('name', 255), 'category_id': request.form.get('category', type=int)}
    errors = _missing({'نام': values['name']})
    if values['category_id'] not in {item.id for item in categories}:
        errors.append('یک دسته‌بندی انتخاب کنید.')
    books = _books_from_slugs('books', errors)
    if errors:
        return _invalid(
            'admin/topic_edit.html', errors, categories=categories, slugs=_text('books'),
            topic=SimpleNamespace(id=topic.id if topic else None, **values),
        )
    with transaction() as session:
        if topic is None:
            topic = Topics()
        _apply(topic, values)
        topic.books = books
        session.add(topic)
    flash('موضوع ذخیره شد.', 'success')
    return redirect(url_for('admin_bp.topics_view'))


# Subscriptions ------------------------------------------------------------
MAX_DAYS = 3660


def subscriptions_view():
    gateway = get_gateway()
    return render_template(
        'admin/subscriptions.html', plans=Plans.active().order_by(Plans.days, Plans.price).all(),
        items=_page(Subscriptions.query.order_by(Subscriptions.id.desc())),
        coupons=[
            (coupon, Orders.query.filter_by(coupon_id=coupon.id, status=Orders.PAID).count())
            for coupon in Coupons.active().order_by(Coupons.id.desc())
        ],
        trial_days=current_app.config['TRIAL_DAYS'],
        gateway=gateway.name if gateway else '', active=subscription_service.active_count(), now=datetime.utcnow(),
    )


def orders_view():
    return render_template('admin/orders.html', items=_page(Orders.query.order_by(Orders.id.desc())))


def order_check_view(order_id):
    order = Orders.query.filter_by(id=order_id).first_or_404()
    status = subscription_service.settle(order.token, {}).status
    if status == Orders.PAID:
        flash('پرداخت تأیید شده و اشتراک فعال است.', 'success')
    else:
        flash('درگاه این پرداخت را تأیید نکرد.', 'error')
    return redirect(url_for('admin_bp.orders_view'))


def plan_edit_view():
    plan = _optional(Plans)
    if request.method == 'GET':
        return render_template('admin/plan_edit.html', plan=plan or SimpleNamespace(id=None, on_sale=True))
    values = {
        'name': _text('name', 255), 'description': _text('description', 255),
        'days': request.form.get('days', type=int), 'price': request.form.get('price', type=int),
        'on_sale': 'on-sale' in request.form,
    }
    errors = _missing({'نام': values['name']})
    if values['days'] not in range(1, MAX_DAYS + 1):
        errors.append('مدت باید بین ۱ تا ۳۶۶۰ روز باشد.')
    if values['price'] not in range(1000, 1_000_000_001):
        errors.append('قیمت را به تومان و حداقل ۱۰۰۰ وارد کنید.')
    if errors:
        return _invalid('admin/plan_edit.html', errors, plan=SimpleNamespace(id=plan.id if plan else None, **values))
    with transaction() as session:
        if plan is None:
            plan = Plans()
        _apply(plan, values)
        session.add(plan)
    flash('طرح ذخیره شد.', 'success')
    return redirect(url_for('admin_bp.subscriptions_view'))


def coupon_add_view():
    code = _text('code').upper()
    percent, max_uses = request.form.get('percent', type=int), request.form.get('max-uses', type=int)
    days = request.form.get('days', type=int)
    if not re.fullmatch(r'[A-Z0-9_-]{4,40}', code):
        flash('کد باید ۴ تا ۴۰ حرف انگلیسی، عدد یا خط تیره باشد.', 'error')
    elif percent not in range(1, 101):
        flash('درصد باید بین ۱ تا ۱۰۰ باشد.', 'error')
    elif (max_uses is not None and max_uses < 1) or (days is not None and days not in range(1, MAX_DAYS + 1)):
        flash('سقف استفاده و مهلت باید عدد مثبت باشند.', 'error')
    elif Coupons.query.filter_by(code=code).first():
        flash('این کد قبلاً ساخته شده است.', 'error')
    else:
        with transaction() as session:
            session.add(Coupons(
                code=code, percent=percent, max_uses=max_uses,
                expires_at=datetime.utcnow() + timedelta(days=days) if days else None,
            ))
        flash('کد تخفیف ساخته شد.', 'success')
    return redirect(url_for('admin_bp.subscriptions_view'))


def subscription_grant_view():
    user = AuthService().find_by_email(_text('email'))
    days = request.form.get('days', type=int)
    if user is None:
        flash('کاربری با این ایمیل پیدا نشد.', 'error')
    elif days not in range(1, MAX_DAYS + 1):
        flash('تعداد روز باید بین ۱ تا ۳۶۶۰ باشد.', 'error')
    else:
        subscription_service.grant(user.id, days, current_user.id)
        flash('اشتراک داده شد.', 'success')
    return redirect(url_for('admin_bp.subscriptions_view'))


def subscription_revoke_view(subscription_id):
    subscription_service.revoke(Subscriptions.query.filter_by(id=subscription_id).first_or_404())
    flash('اشتراک لغو شد. اگر پولی باید برگردد، آن را در پنل درگاه انجام دهید.', 'success')
    return redirect(url_for('admin_bp.subscriptions_view'))


# Bulk import --------------------------------------------------------------
def import_view():
    report = None
    if request.method == 'POST':
        uploaded = request.files.get('file')
        if not uploaded or not uploaded.filename.lower().endswith('.xlsx'):
            flash('یک فایل اکسل با پسوند xlsx انتخاب کنید.', 'error')
        else:
            report = importer.run(uploaded.stream, save=request.form.get('action') == 'save')
    status = 400 if report and report['errors'] else 200
    return render_template('admin/import.html', report=report, limit=importer.MAX_ERRORS), status


def import_template_view():
    books = ()
    if request.args.get('books'):
        books = Books.active().filter(
            ~Books.id.in_(Ideas.active().with_entities(Ideas.book_id))
        ).order_by(Books.total_rating.desc().nullslast(), Books.id)
    return send_file(importer.template(books), as_attachment=True, download_name='ketabch-books.xlsx')


# Site pages and messages --------------------------------------------------
def site_page_view(slug):
    if slug not in pages.TITLES:
        abort(404)
    page = pages.stored(slug)
    body, published = (page.body, page.published) if page else (pages.DRAFTS[slug], False)
    if request.method == 'POST':
        body, wanted = _text('body'), request.form.get('action') == 'publish'
        if not body:
            flash('متن خالی است.', 'error')
        else:
            blocked = wanted and pages.has_blanks(body)
            with transaction() as session:
                if page is None:
                    page = SitePages(slug=slug)
                page.body, page.published = body, wanted and not blocked
                session.add(page)
            if blocked:
                flash('ذخیره شد ولی منتشر نشد: هنوز جای خالی [[ ]] در متن هست.', 'error')
            else:
                flash('منتشر شد.' if wanted else 'پیش‌نویس ذخیره شد و در سایت دیده نمی‌شود.', 'success')
            return redirect(url_for('admin_bp.site_page_view', slug=slug))
    return render_template(
        'admin/site_page.html', slug=slug, titles=pages.TITLES, body=body, published=published
    )


def messages_view():
    return render_template('admin/messages.html', items=_page(
        ContactMessages.query.order_by(ContactMessages.answered_at.isnot(None), ContactMessages.id.desc())
    ))


def message_done_view(message_id):
    message = ContactMessages.query.filter_by(id=message_id).first_or_404()
    with transaction():
        message.answered_at = None if message.answered_at else datetime.utcnow()
    return redirect(url_for('admin_bp.messages_view'))


# Removal ------------------------------------------------------------------
DELETABLE = {
    'book': (Books, 'admin_bp.books_view'),
    'author': (Authors, 'admin_bp.authors_view'),
    'category': (Categories, 'admin_bp.categories_view'),
    'collection': (Collections, 'admin_bp.collections_view'),
    'topic': (Topics, 'admin_bp.topics_view'),
    'coupon': (Coupons, 'admin_bp.subscriptions_view'),
    'plan': (Plans, 'admin_bp.subscriptions_view'),
    'idea': (Ideas, None),
    'audio': (Audios, None),
}


def delete_view(kind, item_id):
    """Hide a row. Nothing is erased, so it can be restored in the database."""
    if kind not in DELETABLE:
        abort(404)
    model, endpoint = DELETABLE[kind]
    item = model.active().filter_by(id=item_id).first_or_404()
    target = url_for(endpoint) if endpoint else url_for('admin_bp.book_edit_view', id=item.book_id)

    in_use = 0
    if kind == 'author':
        in_use = Books.active().filter(Books.authors.any(Authors.id == item.id)).count()
    elif kind == 'category':
        in_use = (
            Books.active().filter(Books.categories.any(Categories.id == item.id)).count()
            + Topics.active().filter_by(category_id=item.id).count()
        )
    if in_use:
        flash('هنوز کتاب یا موضوعی به این مورد وصل است. اول آن‌ها را جابه‌جا کنید.', 'error')
        return redirect(target)

    with transaction() as session:
        item.soft_delete()
        if kind == 'idea':
            for audio in Audios.active().filter_by(idea_id=item.id):
                audio.soft_delete()
        session.flush()
        if kind in ('idea', 'audio'):
            book_service.sync_counts(Books.query.filter_by(id=item.book_id).one())
    flash('حذف شد.', 'success')
    return redirect(target)
