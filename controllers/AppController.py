"""JSON API for the iPhone and iPad app, under /api/v1.

Requests sign in with ``Authorization: Bearer <token>``. The website's cookie
is ignored here, which is why these views need no CSRF token.
"""
from datetime import datetime, timedelta
from functools import wraps
import re

from flask import current_app, g, jsonify, request
from flask_login import AnonymousUserMixin, current_user
from itsdangerous import BadSignature, URLSafeSerializer
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash

from models.Author import Authors
from models.Book import Books
from models.Category import Categories
from models.Collection import Collections
from models.Topic import Topics
from models.User import Users
from services import settings
from services.accounts import close_account
from services.auth import BLOCKED_MESSAGE, MIN_PASSWORD_LENGTH, AccountBlocked, AuthService
from services.bookmarks import BookmarkService
from services.books import SORTS, book_service
from services.library import library_service
from services.limits import allow, forgive
from services.mail import mail_enabled, site_url, try_mail
from services.onboarding import grouped
from services.seo import plain
from services.shelves import shelf_service
from services.shorts import free_shorts, shorts as find_shorts
from services.storage import media_url, object_name_from, storage_service
from services.subscriptions import subscription_service
from services.text import normalize_query
from services.unit_of_work import transaction

auth_service = AuthService()
bookmark_service = BookmarkService()
EMAIL = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
PAGE_SIZE = 24


# Requests and errors ------------------------------------------------------
class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def show_error(error):
    return jsonify({'code': error.code, 'message': error.message}), error.status


def show_http_error(error: HTTPException):
    messages = {404: ('not_found', 'پیدا نشد.'), 405: ('not_allowed', 'این کار ممکن نیست.')}
    code, message = messages.get(error.code, ('invalid', 'درخواست درست نیست.'))
    return jsonify({'code': code, 'message': message}), error.code


def too_many():
    return ApiError(429, 'too_many', 'تلاش‌ها زیاد شد. کمی بعد دوباره امتحان کنید.')


def _signer():
    return URLSafeSerializer(current_app.config['SECRET_KEY'], salt='app-token')


def make_token(user):
    """Tied to the session token, so signing out everywhere ends it too."""
    return _signer().dumps(user.session_token)


def identify():
    """Set ``current_user`` from the token alone, never from a cookie."""
    g._login_user = AnonymousUserMixin()
    header = request.headers.get('Authorization', '')
    if not header.startswith('Bearer '):
        return
    try:
        session_token = _signer().loads(header[7:])
    except BadSignature:
        session_token = None
    user = Users.allowed().filter_by(session_token=session_token).first() if session_token else None
    if user is None:
        raise ApiError(401, 'signed_out', 'دوباره وارد حساب خود شوید.')
    g._login_user = user


def member(view):
    @wraps(view)
    def guarded(*args, **kwargs):
        if not current_user.is_authenticated:
            raise ApiError(401, 'signed_out', 'برای این کار وارد حساب خود شوید.')
        return view(*args, **kwargs)
    return guarded


def body(**fields):
    """Read a JSON object, checking the type of each named field."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError(400, 'invalid', 'درخواست درست نیست.')
    for name, kind in fields.items():
        # bool is a kind of int in Python, but not in a request.
        if not isinstance(data.get(name), kind) or (kind is int and isinstance(data[name], bool)):
            raise ApiError(400, 'invalid', 'درخواست درست نیست.')
    return data


def _done():
    return '', 204


# Shapes ---------------------------------------------------------------------
def _moment(value):
    return value.replace(microsecond=0, tzinfo=None).isoformat() + 'Z' if value else None


def _picture(value):
    link = media_url(value)
    return request.host_url.rstrip('/') + link if link.startswith('/') else link or None


def _book(book):
    return {
        'slug': book.slug, 'title': book.title, 'author': book.author_name, 'tagline': book.tagline,
        'cover': _picture(book.cover_image), 'minutes': book.read_time, 'ideas': book.ideas,
        'rating': book.rating, 'ratings': book.total_rating or 0, 'has_audio': book.has_audio,
    }


def _category(category):
    return {'id': category.id, 'name': category.name, 'slug': category.slug, 'key': category.original_name}


def _topic(topic):
    return {'id': topic.id, 'name': topic.name}


def _collection(collection):
    return {
        'slug': collection.slug, 'name': collection.name, 'tagline': collection.tagline,
        'cover': _picture(collection.cover_image), 'count': len(collection.active_books),
    }


def _progress(entry):
    return entry and {
        'order': entry.last_order, 'second': entry.audio_second, 'percent': entry.percent,
        'finished': entry.finished_at is not None, 'updated_at': _moment(entry.updated_at),
    }


def _highlight(item):
    return {'id': item.id, 'idea_id': item.idea_id, 'text': item.text}


def _shelf(shelf, books, limit=None):
    return {
        'id': shelf.id, 'name': shelf.name, 'count': len(books), 'books': [_book(book) for book in books[:limit]],
        'link': site_url('shelf_bp.shared_view', token=shelf.token) if shelf.token else None,
    }


def _shelves():
    """The member's shelves, each with the few covers that a small picture shows."""
    return [_shelf(shelf, shelf_service.books(shelf), 3) for shelf in shelf_service.of(current_user.id)]


def _user(user):
    return {
        'email': user.email, 'name': user.full_name or '',
        'needs_verification': auth_service.needs_verification(user),
        'subscription_required': subscription_service.required(),
        'access_until': _moment(subscription_service.access_until(user.id)),
        'trial_days': settings.trial_days() if subscription_service.trial_offered(user) else 0,
        'trial_reminder': subscription_service.trial_reminder(),
        'can_read_all': (
            not auth_service.needs_verification(user)
            and (not subscription_service.required() or subscription_service.is_subscriber(user.id))
        ),
    }


def _book_or_404(slug):
    book = book_service.get_by_slug(slug)
    if book is None:
        raise ApiError(404, 'not_found', 'این کتاب پیدا نشد.')
    return book


def _readable(slug):
    book = _book_or_404(slug)
    if subscription_service.can_read(current_user, book.id):
        return book
    if not current_user.is_authenticated:
        raise ApiError(401, 'signed_out', 'برای خواندن این کتاب وارد شوید.')
    if auth_service.needs_verification(current_user):
        raise ApiError(403, 'unverified', 'اول ایمیل خود را تأیید کنید.')
    raise ApiError(403, 'subscription', 'این کتاب برای مشترک‌ها باز است.')


# Account --------------------------------------------------------------------
def _signed_in(user, status=200):
    return jsonify({'token': make_token(user), 'user': _user(user)}), status


def login():
    data = body(email=str, password=str)
    email, address = data['email'].strip().lower(), request.remote_addr
    pair = ('login-pair', f'{address} {email}')
    if not allow(pair, ('login-ip', address), ('login-account', email)):
        raise too_many()
    try:
        user = auth_service.authenticate(email, data['password'])
    except AccountBlocked:
        raise ApiError(403, 'blocked', BLOCKED_MESSAGE)
    if user is None:
        raise ApiError(400, 'wrong_login', 'ایمیل یا رمز عبور درست نیست.')
    forgive(*pair)
    return _signed_in(user)


def register():
    data = body(email=str, password=str)
    email = data['email'].strip().lower()
    if not EMAIL.match(email) or len(email) > 255:
        raise ApiError(400, 'email', 'ایمیل معتبر نیست.')
    if not MIN_PASSWORD_LENGTH <= len(data['password']) <= 128:
        raise ApiError(400, 'password', 'رمز عبور باید حداقل ۸ نویسه باشد.')
    if not allow(('register-ip', request.remote_addr)):
        raise too_many()
    user = auth_service.register(email, data['password'], request.remote_addr)
    if user is None:
        raise ApiError(400, 'email_taken', 'با این ایمیل قبلاً ثبت‌نام شده است.')
    if auth_service.needs_verification(user):
        allow(('mail-account', user.id))
        auth_service.send_verification(user)
    return _signed_in(user, 201)


def forgot():
    data = body(email=str)
    if not mail_enabled():
        raise ApiError(400, 'mail_off', 'بازیابی رمز فعلاً ممکن نیست. از صفحهٔ تماس پیام بدهید.')
    user = auth_service.find_by_email(data['email'])
    within = allow(('mail-ip', request.remote_addr))
    if user and within and allow(('mail-account', user.id)):
        link = site_url('user_bp.reset_view', token=auth_service.make_reset_token(user))
        try_mail(
            user.email, 'بازیابی رمز عبور ورق',
            f'برای انتخاب رمز تازه این پیوند را تا یک ساعت دیگر باز کنید:\n\n{link}\n\n'
            'اگر شما این درخواست را نداده‌اید، این نامه را نادیده بگیرید.',
        )
    # The same answer either way, so it does not reveal who has an account.
    return _done()


@member
def verify():
    """Send the confirmation again, to a corrected address if one is given."""
    data = body(email=str)
    user, email = current_user, data['email'].strip().lower()
    if not auth_service.needs_verification(user):
        return jsonify(_user(user))
    if not allow(('mail-account', user.id), ('mail-ip', request.remote_addr)):
        raise too_many()
    if email != user.email and (
        len(email) > 255 or not EMAIL.match(email) or not auth_service.correct_email(user, email)
    ):
        raise ApiError(400, 'email', 'این ایمیل معتبر نیست یا قبلاً ثبت شده است.')
    if not auth_service.send_verification(user):
        raise ApiError(503, 'mail_off', 'الان نمی‌توانیم ایمیل بفرستیم. کمی بعد دوباره تلاش کنید.')
    return jsonify(_user(user))


@member
def me():
    return jsonify(_user(current_user))


@member
def rename():
    data = body(name=str)
    with transaction():
        current_user.full_name = data['name'].strip()[:255] or None
    return jsonify(_user(current_user))


def _check_password(password):
    if not allow(('login-account', current_user.email)):
        raise too_many()
    if not check_password_hash(current_user.password, password):
        raise ApiError(400, 'wrong_password', 'رمز عبور فعلی درست نیست.')


@member
def change_password():
    data = body(password=str, new_password=str)
    if not MIN_PASSWORD_LENGTH <= len(data['new_password']) <= 128:
        raise ApiError(400, 'password', 'رمز عبور باید حداقل ۸ نویسه باشد.')
    _check_password(data['password'])
    auth_service.change_password(current_user, data['new_password'])
    # Every session has ended, this one included, so hand over a new token.
    return _signed_in(current_user)


@member
def close():
    data = body(password=str)
    _check_password(data['password'])
    if current_user.is_admin:
        raise ApiError(400, 'admin', 'حساب مدیر از اپ بسته نمی‌شود.')
    close_account(current_user)
    return _done()


@member
def start_trial():
    if auth_service.needs_verification(current_user):
        raise ApiError(403, 'unverified', 'اول ایمیل خود را تأیید کنید.')
    if not subscription_service.start_trial(current_user):
        raise ApiError(400, 'no_trial', 'دورهٔ آزمایشی برای این حساب در دسترس نیست.')
    return jsonify(_user(current_user))


@member
def interests():
    if request.method == 'PUT':
        data = body(categories=list, topics=list)
        wanted = [{item for item in data[name] if isinstance(item, int)} for name in ('categories', 'topics')]
        with transaction():
            current_user.interests = [item for item in Categories.active() if item.id in wanted[0]]
            current_user.followed_topics = [item for item in Topics.active() if item.id in wanted[1]]
    return jsonify({
        'categories': [
            {**_category(item), 'chosen': item in current_user.interests}
            for item in Categories.active().order_by(Categories.name)
        ],
        'topics': [
            {**_topic(item), 'chosen': item in current_user.followed_topics}
            for item in Topics.active().order_by(Topics.name)
        ],
    })


# Browsing -------------------------------------------------------------------
def home():
    signed_in = current_user.is_authenticated
    daily = book_service.daily()
    categories = Categories.active().order_by(Categories.name).all()
    return jsonify({
        'daily': _book(daily) if daily else None,
        'daily_until': _moment(datetime.utcnow() + timedelta(seconds=book_service.seconds_left())),
        'reading': [
            {'book': _book(entry.book), 'progress': _progress(entry)}
            for entry in library_service.continue_reading(current_user.id, 10)
        ] if signed_in else [],
        'recommended': [_book(book) for book in library_service.recommend(current_user, 20)] if signed_in else [],
        'popular': [_book(book) for book in book_service.popular(20)],
        'latest': [_book(book) for book in book_service.newest(20)],
        'categories': [_category(item) for item in categories],
        'groups': [
            {'name': name, 'categories': [_category(item) for item in items]} for name, items in grouped(categories)
        ],
        'topics': [_topic(item) for item in Topics.active().order_by(Topics.name)],
        'collections': [
            _collection(item) for item in Collections.active().order_by(Collections.created_at.desc()).limit(20)
        ],
        'trial_days': settings.trial_days() if subscription_service.required() and not signed_in else 0,
        'trial_reminder': subscription_service.trial_reminder(),
    })


def shorts():
    items = find_shorts(current_user)
    for item in items:
        item.update(book=_book(item['book']), headline=item['book'].tagline)
        if item['speech']:
            item['speech']['audio'] = _picture(item['speech']['audio'])
    return jsonify({'free': free_shorts(current_user), 'items': items})


def books():
    """List books, narrowed by any one of q, category, topic or author."""
    sort = request.args.get('sort') if request.args.get('sort') in SORTS else 'relevant'
    text = normalize_query(request.args.get('q'))
    query = book_service.search(text, sort) if text else Books.active().order_by(*SORTS[sort])
    for name, relation, model in (
        ('category', Books.categories, Categories), ('topic', Books.topics, Topics), ('author', Books.authors, Authors),
    ):
        key = request.args.get(name, type=int)
        if key is not None:
            query = query.filter(relation.any(model.id == key))
    page = query.paginate(page=request.args.get('page', 1, type=int), per_page=PAGE_SIZE, error_out=False)
    return jsonify({
        'items': [_book(book) for book in page.items], 'total': page.total,
        'next': page.next_num if page.has_next else None,
        'collections': [
            _collection(item) for item in book_service.search_collections(text).limit(10)
        ] if text and page.page == 1 else [],
    })


def links():
    """The site's pages on social networks, as an admin has set them."""
    return jsonify([{'key': key, 'name': name, 'url': address} for key, name, address in settings.socials()])


def collection(slug):
    found = Collections.active().filter_by(slug=slug).first()
    if found is None:
        raise ApiError(404, 'not_found', 'این مجموعه پیدا نشد.')
    return jsonify({
        **_collection(found), 'description': plain(found.description, 5000),
        'curator': found.curators.name, 'books': [_book(book) for book in found.active_books],
    })


def book(slug):
    found = _book_or_404(slug)
    signed_in = current_user.is_authenticated
    ideas = book_service.ideas(found.id)
    sample = book_service.sample_audio(found.id)
    rating = library_service.rating(current_user.id, found.id) if signed_in else None
    author = found.primary_author
    return jsonify({
        **_book(found),
        'original_title': found.original_title, 'description': found.description,
        'for_whom': [text for text in (found.who_should_read_1, found.who_should_read_2, found.who_should_read_3) if text],
        'quote': found.best_quote or None, 'buy_link': found.buy_link or None,
        'link': site_url('book_bp.book_view', book_slug=found.slug),
        'writer': {'id': author.id, 'name': author.name, 'bio': author.bio} if author else None,
        'categories': [_category(item) for item in found.categories],
        'topics': [_topic(item) for item in found.topics if item.deleted_at is None],
        'outline': [{'id': idea.id, 'order': idea.order, 'title': idea.title} for idea in ideas],
        'sample_text': (ideas[0].sample_text or None) if ideas else None,
        # Samples are public, so this link needs no token.
        'sample_audio': _picture(sample.sample_file) if sample else None,
        'can_read': bool(ideas) and subscription_service.can_read(current_user, found.id),
        'saved': signed_in and bookmark_service.is_bookmarked(current_user.id, found.id),
        'my_rating': rating.score if rating else None,
        'progress': _progress(library_service.progress(current_user.id, found.id)) if signed_in else None,
        'similar': [_book(item) for item in book_service.similar(found)],
    })


# Reading --------------------------------------------------------------------
def content(slug):
    """Everything needed to read the book, also without a connection."""
    found = _readable(slug)
    ideas = book_service.ideas(found.id)
    if not ideas:
        raise ApiError(404, 'no_text', 'متن این خلاصه هنوز آماده نیست.')
    signed_in = current_user.is_authenticated
    recordings = book_service.audios(found.id) if signed_in else {}
    return jsonify({
        'book': _book(found),
        'expires': _moment(subscription_service.offline_until(current_user)) if signed_in else None,
        'ideas': [
            {
                'id': idea.id, 'order': idea.order, 'title': idea.title, 'html': idea.text,
                'has_audio': idea.id in recordings,
            }
            for idea in ideas
        ],
        'highlights': [
            _highlight(item) for idea in ideas for item in library_service.idea_highlights(current_user.id, idea.id)
        ] if signed_in else [],
        'progress': _progress(library_service.progress(current_user.id, found.id)) if signed_in else None,
    })


@member
def audio(slug, order):
    """Answer with a short-lived link that the player can open by itself."""
    found = _readable(slug)
    idea = next((item for item in book_service.ideas(found.id) if item.order == order), None)
    recording = book_service.audios(found.id).get(idea.id) if idea else None
    if recording is None:
        raise ApiError(404, 'no_audio', 'این ایده صوت ندارد.')
    name = object_name_from(recording.file)
    if name is None:
        return jsonify({'url': recording.file})
    stored = storage_service.find(name)
    if stored is None:
        raise ApiError(404, 'no_audio', 'فایل صوتی پیدا نشد.')
    return jsonify({'url': storage_service.signed_url(stored)})


@member
def progress(slug):
    found = _book_or_404(slug)
    if request.method == 'DELETE':
        library_service.forget(current_user.id, found.id)
        return _done()
    _readable(slug)
    data = body(order=int, second=int)
    orders = [idea.order for idea in book_service.ideas(found.id)]
    if data['order'] not in orders or not 0 <= data['second'] <= 86400:
        raise ApiError(400, 'invalid', 'درخواست درست نیست.')
    entry = library_service.progress(current_user.id, found.id)
    age = data.get('age')
    if entry is not None and isinstance(age, int) and 0 < age < 10 ** 9:
        # A report kept while offline must not undo newer reading elsewhere.
        # The phone sends an age, not a time, because its clock may be wrong.
        if entry.updated_at > datetime.utcnow() - timedelta(seconds=age):
            return jsonify(_progress(entry))
    if data.get('finished') is True:
        library_service.finish(current_user.id, found.id, orders[-1])
    else:
        library_service.record(
            current_user.id, found.id, data['order'], round(orders.index(data['order']) * 100 / len(orders))
        )
        library_service.save_audio_second(current_user.id, found.id, data['order'], data['second'])
    return jsonify(_progress(library_service.progress(current_user.id, found.id)))


@member
def saved(slug):
    found = _book_or_404(slug)
    change = bookmark_service.add if request.method == 'PUT' else bookmark_service.remove
    change(current_user.id, found.id, request.remote_addr)
    return _done()


@member
def rate(slug):
    found = _book_or_404(slug)
    data = body(score=int)
    if data['score'] not in range(1, 6):
        raise ApiError(400, 'invalid', 'امتیاز باید بین ۱ تا ۵ باشد.')
    rated = library_service.rate(current_user.id, found.id, data['score'])
    return jsonify({'rating': rated.rating, 'ratings': rated.total_rating})


@member
def add_highlight(slug):
    found = _readable(slug)
    data = body(idea_id=int, text=str)
    highlight = library_service.add_highlight(current_user.id, found.id, data['idea_id'], data['text'])
    if highlight is None:
        raise ApiError(400, 'invalid', 'این بخش را نمی‌شود هایلایت کرد. کوتاه‌تر انتخاب کنید.')
    return jsonify(_highlight(highlight)), 201


@member
def remove_highlight(highlight_id):
    if not library_service.remove_highlight(current_user.id, highlight_id):
        raise ApiError(404, 'not_found', 'این هایلایت پیدا نشد.')
    return _done()


@member
def highlights():
    return jsonify([
        {'book': _book(found), 'items': [
            {**_highlight(item), 'order': item.idea.order, 'idea': item.idea.title} for item in items
        ]}
        for found, items in library_service.highlights_by_book(current_user.id)
    ])


@member
def library():
    return jsonify({
        'reading': [
            {'book': _book(entry.book), 'progress': _progress(entry)}
            for entry in library_service.continue_reading(current_user.id, 50)
        ],
        'saved': [_book(item) for item in library_service.bookmarked(current_user.id, size=200).items],
        'finished': [_book(item) for item in library_service.finished(current_user.id, size=200).items],
        'highlights': sum(len(items) for _, items in library_service.highlights_by_book(current_user.id)),
        'shelves': _shelves(),
    })


# Shelves --------------------------------------------------------------------
def _own_shelf(shelf_id):
    shelf = shelf_service.find(current_user.id, shelf_id)
    if shelf is None:
        raise ApiError(404, 'not_found', 'این قفسه پیدا نشد.')
    return shelf


def _whole_shelf(shelf):
    return jsonify(_shelf(shelf, shelf_service.books(shelf)))


@member
def shelves():
    if request.method == 'POST':
        shelf = shelf_service.create(current_user.id, body(name=str)['name'])
        if shelf is None:
            raise ApiError(400, 'invalid', 'قفسه ساخته نشد. نامی بنویسید، یا اگر قفسه‌های زیادی دارید یکی را حذف کنید.')
        return _whole_shelf(shelf), 201
    return jsonify(_shelves())


@member
def shelf(shelf_id):
    found = _own_shelf(shelf_id)
    if request.method == 'DELETE':
        shelf_service.delete(found)
        return _done()
    if request.method == 'PUT':
        data = body()
        if 'name' in data and not (isinstance(data['name'], str) and shelf_service.rename(found, data['name'])):
            raise ApiError(400, 'invalid', 'نام قفسه خالی است.')
        if isinstance(data.get('shared'), bool):
            shelf_service.share(found, data['shared'])
    return _whole_shelf(found)


@member
def shelf_book(shelf_id, slug):
    found, item = _own_shelf(shelf_id), _book_or_404(slug)
    if request.method == 'DELETE':
        shelf_service.remove(found, item.id)
    elif not shelf_service.add(found, item.id):
        raise ApiError(400, 'full', 'این قفسه پر است.')
    return _done()


@member
def book_shelves(slug):
    """Ids of the member's shelves that hold this book."""
    return jsonify(sorted(shelf_service.holding(current_user.id, _book_or_404(slug).id)))
