"""Content management. Every view here sits behind ``require_admin``."""
from datetime import datetime, timedelta
import re
from types import SimpleNamespace
from urllib.parse import urlsplit

from flask import abort, current_app, flash, g, jsonify, redirect, render_template, request, send_file, url_for
from flask_login import current_user
from sqlalchemy import func

from config import db
from models.Activity import Highlight, Rating, ReadingProgress
from models.Author import Authors
from models.Book import Audios, Books, Ideas, book_authors, book_categories
from models.Category import Categories
from models.Collection import Collections, Curators, collection_books
from models.Extras import Infographics, Masterclasses
from models.Site import ContactMessages, SitePages
from models.Subscription import Coupons, Orders, Plans, Subscriptions
from models.Topic import Topics
from models.User import Bookmarks, Users
from services import book_update, bulk, collection_import, importer, infographic_import, pages, recordings, settings
from services.auth import AuthService
from services.books import LANGUAGES, book_service
from services.links import save_links
from services.payments import get_gateway
from services.storage import AUDIO_EXTENSIONS, IMAGE_EXTENSIONS, storage_service
from services.subscriptions import subscription_service
from services.text import fa_digits, normalize_query, unique_slug
from services.unit_of_work import transaction
from services.storage_errors import StorageFailure
from services.audio_import_errors import trace_audio_import

PER_PAGE = 20


# Helpers ----------------------------------------------------------------
def _text(name, limit=None):
    value = request.form.get(name, '').strip()
    return value[:limit] if limit else value


def _page(query):
    return query.paginate(page=request.args.get('page', 1, type=int), per_page=PER_PAGE, error_out=False)


def _find(model, name='id'):
    """Load the row named in the query string, or answer 404."""
    return model.kept().filter_by(id=request.args.get(name, type=int)).first_or_404()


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


def _chosen(model, name, errors):
    """The rows picked in a list of the form, in their order there."""
    ids = list(dict.fromkeys(request.form.getlist(name, type=int)))
    found = {item.id: item for item in model.kept().filter(model.id.in_(ids))} if ids else {}
    if len(found) < len(ids):
        errors.append('یکی از موردهای انتخاب‌شده دیگر وجود ندارد.')
    return [found[key] for key in ids if key in found]


# Overview ---------------------------------------------------------------
def dashboard_view():
    stats = [
        ('کتاب', Books.kept().count(), 'admin_bp.books_view'),
        ('نویسنده', Authors.active().count(), 'admin_bp.authors_view'),
        ('دسته‌بندی', Categories.active().count(), 'admin_bp.categories_view'),
        ('مجموعه', Collections.active().count(), 'admin_bp.collections_view'),
        ('موضوع', Topics.active().count(), 'admin_bp.topics_view'),
        ('کاربر', Users.active().count(), 'admin_bp.users_view'),
    ]
    without_text = Books.active().filter(~Books.id.in_(Ideas.active().with_entities(Ideas.book_id)))
    return render_template(
        'admin/dashboard.html', stats=stats, empty_count=without_text.count(),
        drafts=[(slug, title) for slug, title in pages.TITLES.items() if slug not in pages.published_slugs()],
        messages=ContactMessages.query.filter_by(answered_at=None).count(),
        hidden_books=Books.kept().filter(Books.is_draft.is_(True)).count(),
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
    drafts, empty = 'drafts' in request.args, 'empty' in request.args
    books = book_service.search(query, 'newest', drafts=True) if query else Books.kept().order_by(Books.id.desc())
    if drafts:
        books = books.filter(Books.is_draft.is_(True))
    elif empty:
        books = books.filter(Books.is_draft.is_(False), ~book_service.has_content())
    return render_template(
        'admin/books.html', items=_page(books), query=query, drafts=drafts, empty=empty,
        empty_count=0 if drafts else book_service.empty().count(),
    )


def books_hide_empty_view():
    count = book_service.hide_empty()
    flash(f'{fa_digits(count)} کتاب بدون ایده و صدا به پیش‌نویس رفت.', 'success')
    return redirect(url_for('admin_bp.books_view'))


def books_publish_view():
    count = book_service.publish_drafts()
    left = Books.kept().filter(Books.is_draft.is_(True)).count()
    text = f'{fa_digits(count)} کتاب منتشر شد.'
    if left:
        text += f' {fa_digits(left)} کتاب پیش‌نویس ماند، چون عنوان اصلی، زیرنویس، توضیحات، زمان مطالعه، نویسنده یا دسته‌بندی ندارد، یا نه ایده دارد نه صدا.'
    flash(text, 'success')
    return redirect(url_for('admin_bp.books_view', drafts=1 if left else None))


def _whole_audio(book):
    """The newest recording of the whole book, if there is one."""
    return Audios.active().filter_by(book_id=book.id, idea_id=None).order_by(Audios.id.desc()).first()


def book_edit_view():
    book = _optional(Books)
    context = {
        'categories': Categories.active().order_by(Categories.name).all(),
        'languages': LANGUAGES,
        'ideas': book_service.ideas(book.id) if book else [],
        'audios': Audios.active().filter_by(book_id=book.id).order_by(Audios.order, Audios.id).all() if book else [],
        'whole': _whole_audio(book) if book else None,
    }
    if request.method == 'GET':
        return render_template(
            'admin/book_edit.html', book=book or SimpleNamespace(id=None, is_draft=True),
            authors=book.authors if book else [], chosen=book.categories if book else [], **context,
        )

    draft = request.form.get('action') == 'draft'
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
        'language': _text('language') if _text('language') in LANGUAGES else book.language if book else 'fa',
        'read_time': max(0, request.form.get('read-time', type=int) or 0),
    }
    errors = _missing({'عنوان': values['title']})
    authors = _chosen(Authors, 'author', errors)
    chosen = _chosen(Categories, 'book-category', errors)
    chosen += [item for item in _chosen(Categories, 'more-category', errors) if item not in chosen]
    if not draft:
        errors += _missing({
            'عنوان اصلی': values['original_title'], 'زیرنویس': values['tagline'],
            'توضیحات': values['description'], 'زمان مطالعه': values['read_time'],
        })
        if not authors:
            errors.append('نویسنده را از فهرست انتخاب کنید. اگر نیست، اول او را بسازید.')
        if not request.form.get('book-category', type=int):
            errors.append('یک دسته‌بندی اصلی انتخاب کنید.')
    if values['purchase_url'] and urlsplit(values['purchase_url']).scheme not in ('http', 'https'):
        errors.append('لینک خرید باید با http یا https شروع شود.')
    # A book that is already on the site may have been imported without a cover.
    needs_cover = not draft and (book is None or (book.is_draft and not book.cover_image))
    errors += _file_errors('book-cover-file', IMAGE_EXTENSIONS, required=needs_cover, label='کاور')
    errors += _file_errors('book-audio-file', AUDIO_EXTENSIONS)
    if errors:
        typed = SimpleNamespace(
            id=book.id if book else None, slug=_text('book-slug'), is_draft=book.is_draft if book else True,
            cover_image=book.cover_image if book else None, buy_link=values['purchase_url'], **values,
        )
        return _invalid('admin/book_edit.html', errors, book=typed, authors=authors, chosen=chosen, **context)

    cover = _upload('book-cover-file', 'MINIO_BOOK_COVER_BUCKET', IMAGE_EXTENSIONS) if request.files.get('book-cover-file') else None
    sound = _upload('book-audio-file', 'MINIO_AUDIO_BUCKET', AUDIO_EXTENSIONS) if request.files.get('book-audio-file') else None
    with transaction() as session:
        if book is None:
            book = Books(type='book', ideas=0, has_audio=False, published_at=func.now())
            book.slug = unique_slug(Books, _text('book-slug') or values['title'])
        elif _text('book-slug') and _text('book-slug') != book.slug:
            book.slug = unique_slug(Books, _text('book-slug'), book.id)
        _apply(book, values)
        book.tagline_html = values['tagline']
        if book.is_draft and not draft:
            book.published_at = func.now()
        book.is_draft = draft
        if cover:
            book.cover_image = cover
        session.add(book)
        save_links(book_authors, book, 'book_id', authors)
        save_links(book_categories, book, 'book_id', chosen)
        if sound:
            audio = _whole_audio(book) or Audios(book_id=book.id, order=0)
            audio.file = sound
            session.add(audio)
            session.flush()
        book_service.sync_counts(book)
    flash('پیش‌نویس ذخیره شد و در سایت دیده نمی‌شود.' if draft else 'کتاب ذخیره شد و در سایت است.', 'success')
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


def idea_move_view(idea_id):
    idea = Ideas.active().filter_by(id=idea_id).first_or_404()
    way = {'up': -1, 'down': 1}.get(request.form.get('way'))
    if way is None:
        abort(400)
    book_service.move_idea(idea, way)
    return redirect(url_for('admin_bp.book_edit_view', id=idea.book_id, _anchor='ideas'))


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
    whole = request.form.get('idea-id') == 'whole'
    errors = [] if idea or whole else ['ایدهٔ مربوط به این صوت را انتخاب کنید.']
    errors += _file_errors('audio-file', AUDIO_EXTENSIONS, required=audio is None, label='صوت اصلی')
    errors += _file_errors('audio-sample-file', AUDIO_EXTENSIONS)
    if errors:
        return _invalid('admin/audio_edit.html', errors, book=book, ideas=ideas, audio=audio)
    full = _upload('audio-file', 'MINIO_AUDIO_BUCKET', AUDIO_EXTENSIONS) if request.files.get('audio-file') else None
    sample = _upload('audio-sample-file', 'MINIO_AUDIO_BUCKET', AUDIO_EXTENSIONS) if request.files.get('audio-sample-file') else None
    with transaction() as session:
        if audio is None:
            audio = Audios(book_id=book.id)
        audio.idea_id, audio.order = (None, 0) if whole else (idea.id, idea.order)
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
            books=[book for book in collection.books if book.deleted_at is None] if collection else [],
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
    books = _chosen(Books, 'book', errors)
    errors += _file_errors('cover-file', IMAGE_EXTENSIONS, required=collection is None, label='کاور')
    if errors:
        draft = SimpleNamespace(id=collection.id if collection else None, cover_image=collection.cover_image if collection else None, **values)
        return _invalid(
            'admin/collection_edit.html', errors, categories=categories, collection=draft,
            chosen=chosen, books=books, curator=curator_name,
        )
    cover = _upload('cover-file', 'MINIO_BOOK_COVER_BUCKET', IMAGE_EXTENSIONS) if request.files.get('cover-file') else None
    with transaction() as session, session.no_autoflush:
        curator = Curators.active().filter_by(name=curator_name).order_by(Curators.id).first() or Curators(name=curator_name, avatar='')
        if collection is None:
            collection = Collections(slug=unique_slug(Collections, values['name']))
        _apply(collection, values)
        collection.curators = curator
        collection.categories = [item for item in categories if item.id in chosen]
        if cover:
            collection.cover_image = cover
        session.add(collection)
        save_links(collection_books, collection, 'collection_id', books)
    flash('مجموعه ذخیره شد.', 'success')
    return redirect(url_for('admin_bp.collections_view'))


# Making many at once. ``kind`` is a module such as ``collection_import``. ------
def _bulk_page(kind, **reports):
    """The endpoints are called after the thing, so that its line in the menu stays marked."""
    name = 'collections' if kind is collection_import else 'infographics'
    report = reports.get('report') or reports.get('covers')
    return render_template(
        'admin/bulk.html', words=kind.WORDS, limit=importer.MAX_ERRORS, list_url=url_for(f'admin_bp.{name}_view'),
        bulk_url=url_for(f'admin_bp.{name}_bulk_view'), pictures_url=url_for(f'admin_bp.{name}_pictures_view'),
        template_url=url_for(f'admin_bp.{name}_template_view'), **reports,
    ), 400 if report and report['errors'] else 200


def _bulk_make(kind):
    report = None
    if request.method == 'POST':
        uploaded = request.files.get('file')
        if not uploaded or not uploaded.filename.lower().endswith('.xlsx'):
            flash('یک فایل اکسل با پسوند xlsx انتخاب کنید.', 'error')
        else:
            pictures = request.files.get('pictures')
            report = bulk.run(
                kind, uploaded.stream, save=request.form.get('action') == 'save', archive=pictures.stream if pictures else None,
            )
    return _bulk_page(kind, report=report)


def _bulk_pictures(kind):
    report = None
    pictures = request.files.get('pictures')
    if not pictures:
        flash('فایل zip عکس‌ها را انتخاب کنید.', 'error')
    else:
        report = bulk.attach(
            kind, pictures.stream, save=request.form.get('action') == 'save', replace='replace' in request.form,
        )
    return _bulk_page(kind, covers=report)


def _bulk_template(kind, file_name):
    response = send_file(kind.template(), as_attachment=True, download_name=file_name)
    # It lists the books of this moment.
    response.headers['Cache-Control'] = 'no-store'
    return response


def collections_bulk_view():
    return _bulk_make(collection_import)


def collections_pictures_view():
    return _bulk_pictures(collection_import)


def collections_template_view():
    return _bulk_template(collection_import, 'varaq-collections.xlsx')


def infographics_bulk_view():
    return _bulk_make(infographic_import)


def infographics_pictures_view():
    return _bulk_pictures(infographic_import)


def infographics_template_view():
    return _bulk_template(infographic_import, 'varaq-infographics.xlsx')


def topics_view():
    return render_template('admin/topics.html', items=_page(Topics.active().order_by(Topics.id.desc())))


def topic_edit_view():
    topic = _optional(Topics)
    categories = Categories.active().order_by(Categories.name).all()
    if request.method == 'GET':
        return render_template(
            'admin/topic_edit.html', categories=categories, topic=topic or SimpleNamespace(id=None),
            books=[book for book in topic.books if book.deleted_at is None] if topic else [],
        )
    values = {'name': _text('name', 255), 'category_id': request.form.get('category', type=int)}
    errors = _missing({'نام': values['name']})
    if values['category_id'] not in {item.id for item in categories}:
        errors.append('یک دسته‌بندی انتخاب کنید.')
    books = _chosen(Books, 'book', errors)
    if errors:
        return _invalid(
            'admin/topic_edit.html', errors, categories=categories, books=books,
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
        trial_days=settings.trial_days(),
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
    if values['price'] != 0 and values['price'] not in range(1000, 1_000_000_001):
        errors.append('قیمت را به تومان وارد کنید: صفر برای طرح رایگان، یا حداقل ۱۰۰۰.')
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


# Bulk work ----------------------------------------------------------------
def import_view():
    report = None
    if request.method == 'POST':
        uploaded = request.files.get('file')
        if not uploaded or not uploaded.filename.lower().endswith('.xlsx'):
            flash('یک فایل اکسل با پسوند xlsx انتخاب کنید.', 'error')
        else:
            report = importer.run(uploaded.stream, save=request.form.get('action') == 'save', as_drafts='drafts' in request.form)
    status = 400 if report and report['errors'] else 200
    return render_template('admin/import.html', report=report, limit=importer.MAX_ERRORS), status


def update_books_view():
    report = None
    uploaded = request.files.get('file')
    if not uploaded or not uploaded.filename.lower().endswith('.xlsx'):
        flash('یک فایل اکسل با پسوند xlsx انتخاب کنید.', 'error')
    else:
        report = book_update.run(uploaded.stream, save=request.form.get('action') == 'save')
    status = 400 if report and report['errors'] else 200
    return render_template('admin/import.html', update=report, limit=importer.MAX_ERRORS), status


def import_template_view():
    books = ()
    if request.args.get('books'):
        books = Books.active().filter(
            ~Books.id.in_(Ideas.active().with_entities(Ideas.book_id))
        ).order_by(Books.total_rating.desc().nullslast(), Books.id)
    elif request.args.get('covers'):
        books = Books.kept().filter(func.coalesce(Books.cover_image, '') == '').order_by(Books.id)
    return send_file(importer.template(books, ideas='covers' not in request.args), as_attachment=True, download_name='varaq-books.xlsx')


def export_details_view():
    response = send_file(
        importer.export_details(), as_attachment=True, download_name='varaq-books-and-ideas.zip', mimetype='application/zip',
    )
    response.headers['Cache-Control'] = 'no-store'
    return response


def import_audio_view():
    return render_template('admin/import_audio.html', limit=recordings.MAX_FILES)


def import_audio_check_view():
    """Say where each file of the chosen folder would go. Nothing is stored."""
    data = request.get_json(silent=True)
    paths = data.get('paths') if isinstance(data, dict) else None
    if not isinstance(paths, list) or not all(isinstance(path, str) and len(path) <= 1000 for path in paths):
        abort(400)
    if len(paths) > recordings.MAX_FILES:
        return jsonify(message=f'هر بار تا {fa_digits(recordings.MAX_FILES)} فایل انتخاب کنید.'), 400
    return jsonify(files=[{
        'path': item.path, 'book': item.book.title if item.book else '', 'part': item.part,
        'error': item.error, 'exists': item.audio is not None,
        'match_token': recordings.ticket(item) if not item.error else '',
    } for item in recordings.match(paths)])


@trace_audio_import
def import_audio_upload_view():
    """Store one file of the folder and join it to its book."""
    path = _text('path', 1000)
    g.audio_import_path = path
    g.audio_import_stage = 'match'
    token = request.form.get('match_token')
    try:
        item = recordings.from_ticket(token, path) if token else recordings.match([path])[0]
    except ValueError as error:
        return jsonify(message=str(error)), 400
    g.audio_import_book_id = item.book.id if item.book else None
    g.audio_import_idea_id = item.idea.id if item.idea else None
    g.audio_import_stage = 'validate_file'
    errors = [item.error] if item.error else _file_errors('file', AUDIO_EXTENSIONS, required=True)
    if errors:
        return jsonify(message=errors[0]), 400
    if item.audio is not None and 'replace' not in request.form:
        return jsonify(message='این بخش از قبل صوت دارد.'), 409
    try:
        g.audio_import_stage = 'storage_upload'
        stored = _upload('file', 'MINIO_AUDIO_BUCKET', AUDIO_EXTENSIONS)
    except StorageFailure as error:
        return jsonify(message=str(error), diagnostic=error.report), 503
    g.audio_import_stage = 'attach_audio'
    with transaction() as session:
        audio = item.audio or Audios(book_id=item.book.id)
        audio.idea_id, audio.order = (None, 0) if item.whole else (item.idea.id, item.idea.order)
        audio.file = stored
        session.add(audio)
        session.flush()
        g.audio_import_stage = 'sync_book'
        book_service.sync_counts(item.book)
        g.audio_import_stage = 'commit_audio'
    return jsonify(status='ok')


def storage_diagnostics_view():
    from services.storage_diagnostics import probe
    response = jsonify(probe())
    response.headers['Cache-Control'] = 'no-store'
    return response


# Site pages and messages --------------------------------------------------
def site_page_view(slug):
    if slug not in pages.TITLES:
        abort(404)
    page = pages.stored(slug)
    body, published = (page.body, page.published) if page else (pages.DRAFTS[slug], slug in pages.READY)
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
# Name in the address: (model, title of its list, page to return to).
DELETABLE = {
    'book': (Books, 'کتاب‌ها', 'admin_bp.books_view'),
    'idea': (Ideas, 'ایده‌ها', None),
    'audio': (Audios, 'صوت‌ها', None),
    'author': (Authors, 'نویسنده‌ها', 'admin_bp.authors_view'),
    'category': (Categories, 'دسته‌بندی‌ها', 'admin_bp.categories_view'),
    'collection': (Collections, 'مجموعه‌ها', 'admin_bp.collections_view'),
    'topic': (Topics, 'موضوع‌ها', 'admin_bp.topics_view'),
    'plan': (Plans, 'طرح‌ها', 'admin_bp.subscriptions_view'),
    'coupon': (Coupons, 'کدهای تخفیف', 'admin_bp.subscriptions_view'),
    'masterclass': (Masterclasses, 'کلاس‌ها', 'admin_bp.masterclasses_view'),
    'infographic': (Infographics, 'اینفوگرافیک‌ها', 'admin_bp.infographics_view'),
}


def _home_of(kind, item):
    endpoint = DELETABLE[kind][2]
    return url_for(endpoint) if endpoint else url_for('admin_bp.book_edit_view', id=item.book_id)


def delete_view(kind, item_id):
    """Hide a row. Nothing is erased, so the trash can bring it back."""
    if kind not in DELETABLE:
        abort(404)
    item = DELETABLE[kind][0].kept().filter_by(id=item_id).first_or_404()

    in_use = 0
    if kind == 'author':
        in_use = Books.kept().filter(Books.authors.any(Authors.id == item.id)).count()
    elif kind == 'category':
        in_use = (
            Books.kept().filter(Books.categories.any(Categories.id == item.id)).count()
            + Topics.active().filter_by(category_id=item.id).count()
        )
    if in_use:
        flash('هنوز کتاب یا موضوعی به این مورد وصل است. اول آن‌ها را جابه‌جا کنید.', 'error')
        return redirect(_home_of(kind, item))

    with transaction() as session:
        item.soft_delete()
        if kind == 'idea':
            for audio in Audios.active().filter_by(idea_id=item.id):
                # The same moment, so that restoring the idea finds them.
                audio.deleted_at = item.deleted_at
        session.flush()
        if kind in ('idea', 'audio'):
            book_service.sync_counts(Books.query.filter_by(id=item.book_id).one())
    flash('حذف شد. از «حذف‌شده‌ها» می‌توانید آن را برگردانید.', 'success')
    return redirect(_home_of(kind, item))


def trash_view():
    kind = request.args.get('kind', 'book')
    if kind not in DELETABLE:
        abort(404)
    model = DELETABLE[kind][0]
    items = _page(model.query.filter(model.deleted_at.isnot(None)).order_by(model.deleted_at.desc(), model.id.desc()))
    books = {}
    if kind in ('idea', 'audio'):
        books = {book.id: book for book in Books.query.filter(Books.id.in_({item.book_id for item in items.items}))}
    return render_template(
        'admin/trash.html', items=items, kind=kind, books=books,
        kinds=[(key, label, model.query.filter(model.deleted_at.isnot(None)).count()) for key, (model, label, _) in DELETABLE.items()],
    )


def restore_view(kind, item_id):
    if kind not in DELETABLE:
        abort(404)
    model = DELETABLE[kind][0]
    item = model.query.filter(model.id == item_id, model.deleted_at.isnot(None)).first_or_404()
    back = redirect(url_for('admin_bp.trash_view', kind=kind))
    book = Books.query.filter_by(id=item.book_id).one() if kind in ('idea', 'audio') else None
    if book is not None and book.deleted_at is not None:
        flash(f'اول کتاب «{book.title}» را برگردانید.', 'error')
        return back
    if kind == 'audio' and item.idea is not None and item.idea.deleted_at is not None:
        flash(f'اول ایدهٔ «{item.idea.title}» را برگردانید.', 'error')
        return back
    with transaction() as session:
        moment, item.deleted_at = item.deleted_at, None
        if kind == 'book':
            # What it needs may have been deleted after it.
            for needed in item.authors + item.categories:
                needed.deleted_at = None
        elif kind == 'topic':
            item.category.deleted_at = None
        elif kind == 'idea':
            others = Ideas.active().filter(Ideas.book_id == book.id, Ideas.id != item.id)
            if others.filter(Ideas.order == item.order).first():
                item.order = others.with_entities(func.max(Ideas.order)).scalar() + 1
            for audio in Audios.query.filter_by(idea_id=item.id):
                audio.order = item.order
                if audio.deleted_at == moment:
                    audio.deleted_at = None
        elif kind == 'audio':
            item.order = item.idea.order if item.idea else 0
        session.flush()
        if book is not None:
            book_service.sync_counts(book)
    flash('برگردانده شد.', 'success')
    return back
