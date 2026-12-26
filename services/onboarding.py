"""The questions a visitor answers before opening an account.

Answers stay in the visitor's browser. Each one may point to a few categories;
only the categories and books shown on the last screens reach the account.
Categories are named by ``original_name``, which survives a change of the Persian name.
"""
from models.Book import Books
from models.Category import Categories
from services.bookmarks import BookmarkService
from services.books import book_service
from services.unit_of_work import transaction

BOOK_STEPS = 5

GROWTH, WORK, MIND = 'Personal Development', 'Productivity', 'Mindfulness & Happiness'
DRIVE, TALK, LOVE = 'Motivation & Inspiration', 'Communication Skills', 'Sex & Relationships'
CAREER, LEAD, MONEY = 'Career & Success', 'Management & Leadership', 'Money & Investments'
HEALTH, PSYCHE, THOUGHT = 'Health & Nutrition', 'Psychology', 'Philosophy'
START, FAMILY, FAITH = 'Entrepreneurship', 'Parenting', 'Religion & Spirituality'
SCIENCE, ECONOMY = 'Science', 'Economics'

GROUPS = (
    ('الهام و رشد شخصی', (
        GROWTH, WORK, DRIVE, TALK, 'Biography & Memoir', FAITH, THOUGHT, 'Creativity', 'Education',
    )),
    ('سلامت و آرامش', (HEALTH, MIND, PSYCHE)),
    ('کار و کسب‌وکار', (LEAD, CAREER, START, 'Marketing & Sales', 'Corporate Culture', WORK, TALK)),
    ('رابطه و خانواده', (LOVE, FAMILY, TALK)),
    ('علم و طبیعت', (SCIENCE, 'Nature & the Environment', 'Technology & the Future')),
    ('فرهنگ و انسان', (
        'Biography & Memoir', THOUGHT, FAITH, 'Education', 'History', 'Politics', 'Society & Culture',
    )),
    ('پول و اقتصاد', (MONEY, ECONOMY)),
)

STAGES = {'profile': 'شما', 'personality': 'شخصیت', 'patterns': 'الگوها', 'plan': 'برنامه'}

# Books are suggested by goal alone: the goals are all that is sent before sign-up.
GOALS = (
    ('productive', '⚡', 'بازدهی بیشتر', (WORK, GROWTH)),
    ('calm', '🌿', 'حال بهتر و آرامش', (MIND, HEALTH, PSYCHE)),
    ('habits', '🔁', 'ساختن عادت‌های ماندگار', (GROWTH, DRIVE, HEALTH)),
    ('relations', '💛', 'رابطه‌های بهتر', (LOVE, TALK, FAMILY)),
    ('money', '💰', 'وضع مالی بهتر', (MONEY, ECONOMY)),
    ('career', '🚀', 'پیشرفت در کار', (CAREER, LEAD)),
    ('browsing', '👀', 'فعلاً فقط نگاه می‌کنم', ()),
)


def _tiles(name, stage, title, tip=None, agree=False, **leads):
    """A question with three answers: no, unsure and yes."""
    words = ('مخالفم', 'نمی‌دانم', 'موافقم') if agree else ('نه', 'نمی‌دانم', 'بله')
    options = [
        (key, icon, word, leads.get(key, ()))
        for key, icon, word in zip(('no', 'unsure', 'yes'), ('👎', '🤷', '👍'), words)
    ]
    return {'name': name, 'kind': 'tiles', 'stage': stage, 'title': title, 'options': options, 'tips': tip or {}}


def _rows(name, stage, title, *options, tip=None):
    return {'name': name, 'kind': 'rows', 'stage': stage, 'title': title, 'options': options, 'tips': tip or {}}


def _pause(name, stage, mood, title, text, about=None, instead=None):
    """A break between questions. ``instead`` maps answers of ``about`` to other words."""
    says = [(None, title, text)] + [(key, *words) for key, words in (instead or {}).items()]
    return {'name': name, 'kind': 'pause', 'stage': stage, 'mood': mood, 'about': about, 'says': says}


STEPS = [
    {'name': 'age', 'kind': 'ages', 'options': (
        ('18', 'books', '۱۸ تا ۲۴', ()), ('25', 'juggle', '۲۵ تا ۳۴', ()),
        ('35', 'walk', '۳۵ تا ۴۴', ()), ('45', 'travel', '۴۵ به بالا', ()),
    )},
    {'name': 'about', 'kind': 'about'},

    _rows('gender', 'profile', 'جنسیت شما چیست؟',
          ('female', '👩', 'زن', ()), ('male', '👨', 'مرد', ()), ('other', '🙂', 'ترجیح می‌دهم نگویم', ())),
    _pause('hello', 'profile', 'happy', 'خوش آمدید!',
           'از اینجا به بعد چند پرسش کوتاه می‌پرسیم تا بفهمیم کدام کتاب‌ها به کارتان می‌آید. پاسخ درست و غلط نداریم.'),
    {'name': 'goals', 'kind': 'chips', 'stage': 'profile', 'title': 'می‌خواهید در چه زمینه‌ای رشد کنید؟', 'options': GOALS},
    _pause('thanks', 'profile', 'happy', 'ممنون که گفتید!',
           'دانستن اینکه چه می‌خواهید، نیمی از راه است. حالا کمی از خودتان بگویید.'),
    _rows('focus', 'profile', 'بیشتر به کدام نزدیک هستید؟',
          ('big', '🔭', 'تصویر کلی را می‌بینم', (THOUGHT, LEAD)), ('detail', '🔍', 'به جزئیات دقت می‌کنم', (SCIENCE, WORK))),
    _pause('focus-said', 'profile', 'cool', 'هر دو نگاه لازم است', 'کتاب خوب هم تصویر کلی را نشان می‌دهد و هم جزئیاتش را.',
           'focus', {
               'big': ('دیدن تصویر کلی به حل مسئله کمک می‌کند', 'خلاصه‌ها هم همین‌طورند: اول ایدهٔ اصلی، بعد جزئیات.'),
               'detail': ('دقت شما به کار می‌آید', 'هر خلاصه به چند ایدهٔ جدا تقسیم شده تا هیچ نکته‌ای گم نشود.'),
           }),
    _tiles('certain', 'profile', 'همیشه می‌دانید چه می‌خواهید؟', no=(GROWTH,), unsure=(GROWTH,), tip={
        None: ('قدم‌های کوچک جمع می‌شوند', 'روزی ۱۵ دقیقه، در یک سال بیش از ۹۰ ساعت یادگیری می‌شود.'),
    }),
    _tiles('mistakes', 'profile', '«وقتی اشتباه می‌کنم، به خودم و توانایی‌هایم شک می‌کنم.»', agree=True, yes=(DRIVE, PSYCHE)),
    _rows('role', 'profile', 'خودتان را چطور توصیف می‌کنید؟',
          ('both', '🤝', 'کمی از هر دو', (TALK,)), ('follow', '🧭', 'همراه', (DRIVE,)), ('lead', '🏁', 'پیشرو', (LEAD,)),
          tip={None: ('لازم نیست در یک قالب بمانید', 'هر کسی در موقعیت‌های مختلف، نقش‌های مختلفی دارد.')}),
    _tiles('decisions', 'profile', '«تصمیم‌گیری سریع معمولاً برایم سخت است.»', agree=True, yes=(WORK, LEAD)),
    _pause('decisions-said', 'profile', 'cool', 'تصمیم گرفتن یادگرفتنی است', 'شناختن خطاهای رایج ذهن، تصمیم‌ها را ساده‌تر می‌کند.',
           'decisions', {'yes': ('مکث پیش از تصمیم طبیعی است', 'با چند روش ساده می‌شود تصمیم‌ها را سبک‌تر کرد. کتاب‌هایش را داریم.')}),
    _tiles('challenges', 'profile', '«گاهی حس می‌کنم توان روبه‌رو شدن با چالش‌ها را ندارم.»', agree=True, yes=(DRIVE, MIND)),

    _rows('trait', 'personality', 'برون‌گرا هستید یا درون‌گرا؟',
          ('both', '🌗', 'کمی از هر دو', ()), ('extrovert', '🎉', 'برون‌گرا', (TALK,)), ('introvert', '🌙', 'درون‌گرا', (GROWTH,))),
    _pause('trait-said', 'personality', 'happy', 'میانه‌رو بودن هم خوب است', 'هم از جمع انرژی می‌گیرید و هم از خلوت.', 'trait', {
        'extrovert': ('زنده‌باد جمع!', 'خلاصه‌ها حرف‌های تازه‌ای برای گفت‌وگوها به شما می‌دهند.'),
        'introvert': ('زنده‌باد خلوت!', 'یک فنجان چای و یک خلاصه، ترکیب خوبی است.'),
    }),
    _tiles('exercise', 'personality', 'ورزش منظم کمک می‌کند بهتر کار کنید؟', yes=(HEALTH,), unsure=(HEALTH,), tip={
        'yes': ('هم‌نظریم!', 'خلاصه‌های صوتی را می‌شود موقع پیاده‌روی یا ورزش هم گوش داد.'),
    }),
    _tiles('time', 'personality', 'می‌خواهید وقتتان را بهتر مدیریت کنید؟', yes=(WORK,), unsure=(WORK,), tip={
        'yes': ('چه هدف خوبی!', 'کتاب‌های بهره‌وری را به پیشنهادهایتان اضافه می‌کنیم.'),
    }),
    _tiles('boundaries', 'personality', '«در رابطه‌ها حد و مرز گذاشتن برایم سخت است.»', agree=True, yes=(LOVE, TALK)),
    _pause('boundaries-said', 'personality', 'happy', 'حد و مرز شما مهم است', 'نه گفتن مهارت است و مثل هر مهارت دیگری تمرین می‌خواهد.'),
    _tiles('intimacy', 'personality', 'از رابطهٔ عاطفی و جنسی خود رضایت دارید؟', no=(LOVE,)),
    _tiles('body', 'personality', 'دوست دارید بدن و خواسته‌هایتان را بهتر بشناسید؟', yes=(LOVE, HEALTH)),
    _pause('open', 'personality', 'proud', 'ممنون از صراحت شما', 'فکر کردن به این پرسش‌ها ساده نیست. این پاسخ‌ها فقط در مرورگر شما می‌مانند.'),

    _rows('success', 'patterns', 'وقتی در کاری موفق می‌شوید، چه می‌کنید؟',
          ('celebrate', '🎉', 'جشن می‌گیرم', (MIND,)), ('improve', '🛠️', 'فکر می‌کنم چطور بهترش کنم', (WORK, CAREER))),
    _tiles('job', 'patterns', 'از کارتان لذت می‌برید؟', no=(CAREER, START), unsure=(CAREER,), tip={
        'yes': ('چه خوب!', 'پس بیشتر سراغ یاد گرفتن چیزهای تازه می‌رویم.'),
        'no': ('تنها نیستید', 'چند کتاب دربارهٔ پیدا کردن مسیر شغلی مناسب پیشنهاد می‌کنیم.'),
    }),
    _tiles('balance', 'patterns', 'بین کار و زندگی‌تان تعادل هست؟', no=(MIND, WORK), unsure=(MIND,)),
    _pause('balance-said', 'patterns', 'sleepy', 'استراحت هم بخشی از رشد است', 'برای همین خلاصه‌ها کوتاه‌اند: لازم نیست برای یادگیری از خوابتان بزنید.',
           'balance', {'yes': ('از شنیدنش خوشحالیم!', 'خلاصه‌ها کوتاه‌اند تا این تعادل به هم نخورد.')}),
    _tiles('potential', 'patterns', '«می‌توانم در کارم به جاهای بالاتری برسم.»', agree=True, yes=(CAREER, LEAD)),
    _tiles('finance', 'patterns', 'از وضع مالی‌تان راضی هستید؟', no=(MONEY,), unsure=(MONEY,), tip={
        'yes': ('چه خوب!', 'می‌توانید سراغ سرمایه‌گذاری و اقتصاد هم بروید.'),
        'no': ('می‌شود از کم شروع کرد', 'کتاب‌های پول و سرمایه‌گذاری را به پیشنهادهایتان اضافه می‌کنیم.'),
    }),
    _tiles('worth', 'patterns', 'پیش می‌آید حس کنید به اندازهٔ کافی خوب نیستید؟', yes=(PSYCHE, GROWTH)),
    _pause('worth-said', 'patterns', 'happy', 'همه گاهی به خودشان سخت می‌گیرند', 'کتاب‌های خوبی دربارهٔ مهربان‌تر بودن با خود نوشته شده است.'),
    _tiles('compare', 'patterns', '«زیاد خودم را با دیگران مقایسه می‌کنم.»', agree=True, yes=(MIND, PSYCHE)),
    _pause('compare-said', 'patterns', 'proud', 'پرسش‌ها تمام شد!', 'حالا چند کتاب نشانتان می‌دهیم. هر کدام را پسندیدید، در کتابخانه‌تان می‌ماند.'),
    *({'name': f'book-{number}', 'kind': 'book', 'stage': 'patterns', 'number': number, 'title': 'این کتاب نظرتان را جلب می‌کند؟'}
      for number in range(1, BOOK_STEPS + 1)),

    _pause('books-said', 'plan', 'trophy', 'انتخاب‌هایتان را کردید!', 'چیزی به پایان نمانده است.'),
    {'name': 'motives', 'kind': 'chips', 'stage': 'plan', 'title': 'کدام‌یک این روزها به شما انگیزه می‌دهد؟', 'options': (
        ('promotion', '📈', 'ارتقای شغلی', (CAREER, LEAD)), ('founder', '💡', 'راه انداختن کسب‌وکار', (START, 'Marketing & Sales')),
        ('commitment', '💍', 'تعهد در رابطه', (LOVE,)), ('parent', '🍼', 'پدر یا مادر شدن', (FAMILY,)),
        ('change', '🌅', 'تغییری بزرگ در زندگی', (DRIVE, GROWTH)), ('mind', '🧘', 'سلامت روان و احساس', (MIND, PSYCHE)),
        ('milestone', '🎯', 'رسیدن به یک هدف مالی', (MONEY,)), ('retire', '🏖️', 'برنامه‌ریزی بازنشستگی', (MONEY, ECONOMY)),
        ('loss', '🕊️', 'کنار آمدن با فقدان', (THOUGHT, FAITH)),
    )},
    {'name': 'build', 'kind': 'build', 'parts': ('هدف‌هایتان را کنار هم می‌گذاریم', 'زمینه‌های رشد را پیدا می‌کنیم',
                                                'دسته‌های مناسب را انتخاب می‌کنیم', 'برنامه را می‌چینیم'),
     'asks': (
         ('reflect', 'گاهی می‌نشینید و به کارها و حال خودتان فکر می‌کنید؟', {'yes': (THOUGHT,), 'no': (MIND,)}),
         ('persist', 'وقتی کار سخت می‌شود، ادامه می‌دهید؟', {'no': (DRIVE,)}),
         ('finish', 'کاری را که شروع کرده‌اید همیشه تمام می‌کنید؟', {'no': (WORK,)}),
     )},
    {'name': 'ready', 'kind': 'ready'},
    {'name': 'join', 'kind': 'join'},
]


def _by_name(categories):
    return {(item.original_name or '').strip().lower(): item for item in categories}


def grouped(categories):
    """Arrange the categories for the site menu; unknown ones go last."""
    found, used, groups = _by_name(categories), set(), []
    for title, names in GROUPS:
        items = [found[name.lower()] for name in names if name.lower() in found]
        used.update(item.id for item in items)
        if items:
            groups.append((title, items))
    others = [item for item in categories if item.id not in used]
    return groups + ([('دسته‌های دیگر', others)] if others else [])


class OnboardingService:
    @staticmethod
    def leads(categories):
        """Turn category names into the ids that the page works with."""
        found = _by_name(categories)
        return lambda names: ' '.join(str(found[name.lower()].id) for name in names if name.lower() in found)

    @staticmethod
    def books(goals, limit=BOOK_STEPS):
        """Well-rated books that take turns between the chosen goals."""
        names = [name for key, _, _, wanted in GOALS if key in goals for name in wanted]
        found = _by_name(Categories.active().all())
        shelves = [book_service.trending(found[name.lower()].id, limit) for name in dict.fromkeys(names) if name.lower() in found]
        picks = {}
        for place in range(limit):
            for shelf in shelves:
                if place < len(shelf):
                    picks.setdefault(shelf[place].id, shelf[place])
        picks = list(picks.values())[:limit]
        if len(picks) < limit:
            picks += book_service.popular(limit - len(picks), exclude=[book.id for book in picks])
        return picks

    @staticmethod
    def keep(user, category_ids, book_ids, client_ip):
        """Give a new account the categories and books chosen on the way in."""
        if category_ids:
            with transaction():
                user.interests = Categories.active().filter(Categories.id.in_(category_ids)).all()
        if book_ids:
            for book in Books.active().filter(Books.id.in_(book_ids[:BOOK_STEPS])):
                BookmarkService().add(user.id, book.id, client_ip)


onboarding_service = OnboardingService()
