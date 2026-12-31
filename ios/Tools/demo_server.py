"""A local server with invented books, for developing and testing the app.

Run from the repository's root, inside its Python environment:

    python ios/Tools/demo_server.py

It keeps everything in a temporary folder and never touches your database.
"""
from datetime import datetime, timedelta
from io import BytesIO
from math import pi, sin
from pathlib import Path
from struct import pack
import sys
import tempfile
import wave
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from flask import send_file

from app import create_app
from config import db
from models.Author import Authors
from models.Book import Audios, Books, Ideas
from models.Category import Categories
from models.Collection import Collections, Curators
from models.Object import Objects
from models.Topic import Topics
from services.storage import storage_service

PORT = 5055
FILES = {}


class Storage:
    """Keeps files in memory, in place of the S3 storage."""

    def presigned_get_object(self, _bucket, name, expires=None):
        return f'http://localhost:{PORT}/demo/{name}'


def tone(seconds, note):
    out = BytesIO()
    with wave.open(out, 'wb') as sound:
        sound.setparams((1, 2, 16000, 0, 'NONE', ''))
        sound.writeframes(b''.join(
            pack('<h', int(4000 * sin(2 * pi * note * i / 16000) * (0.5 + 0.5 * sin(2 * pi * i / 16000))))
            for i in range(16000 * seconds)
        ))
    return out.getvalue()


def picture(top, bottom, size=400):
    """A PNG with a diagonal of two colours."""
    rows = b''.join(
        b'\0' + b''.join(bytes(top if x + y < size else bottom) for x in range(size)) for y in range(size)
    )
    chunk = lambda kind, data: pack('>I', len(data)) + kind + data + pack('>I', zlib.crc32(kind + data))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', pack('>IIBBBBB', size, size, 8, 2, 0, 0, 0)) + chunk(
        b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b'')


def store(name, data, bucket, kind):
    FILES[name] = (data, kind)
    db.session.add(Objects(name=name, object_name=name, bucket=bucket, type=kind, creator_ip='-', updater_ip='-'))


TEXT = '''<p>این متن برای آزمایش اپ نوشته شده است. تغییرهای کوچک وقتی هر روز تکرار شوند، بعد از چند ماه نتیجهٔ
بزرگی می‌سازند و کم‌کم به بخشی از زندگی تبدیل می‌شوند.</p>
<p>برای شروع، <strong>یک کار دو دقیقه‌ای</strong> انتخاب کنید و آن را به یکی از کارهای همیشگی‌تان وصل کنید. هدف این است که
شروع کردن آن‌قدر ساده باشد که نشود به آن نه گفت.</p>
<h3>از کجا شروع کنیم؟</h3>
<ul><li>زمان ثابتی برای آن بگذارید.</li><li>وسیله‌هایش را از شب قبل آماده کنید و جلوی چشم بگذارید.</li>
<li>هر روز فقط ثبت کنید که انجام شد یا نه.</li></ul>
<blockquote>مهم نیست قدم چقدر کوچک است؛ مهم این است که فردا هم برداشته شود.</blockquote>
<p>اگر یک روز جا ماند، نگران نباشید. فقط نگذارید دو روز پشت سر هم بشود.</p>'''

SAMPLE = '''<p>هر کار بزرگی از یک قدم کوچک شروع می‌شود. وقتی آن قدم را هر روز برداریم، کم‌کم راهی ساخته می‌شود که
دیگر به فکر کردن نیازی ندارد و ما را با خودش جلو می‌برد.</p>'''

BOOKS = (
    ('قدم‌های کوچک', 'Small Steps', 'چطور عادت‌های تازه می‌مانند', 'Psychology', 12, 4.6),
    ('ذهن آرام', 'A Calm Mind', 'راه‌هایی ساده برای روزهای شلوغ', 'Mindfulness', 9, 4.2),
    ('جلسه‌های کوتاه', 'Short Meetings', 'کار گروهی بدون هدر دادن وقت', 'Productivity', 14, 3.9),
    ('پول خرد', 'Loose Change', 'مدیریت خرج‌های روزمره', 'Money', 11, 4.4),
    # Longer than the others, to show that a row keeps its shape.
    ('Difficult Conversations That Change Everything', 'The Hard Talk', 'How to talk about the things that matter most, even when nobody at the table wants to begin', 'Communication', 16, 4.1),
    ('شهر و درخت', 'City and Tree', 'طبیعت نزدیک‌تر از آن است که فکر می‌کنیم', 'Nature', 10, 4.8),
    ('خواب خوب', 'Good Sleep', 'شب‌های بهتر برای روزهای بهتر', 'Health', 13, 4.5),
    ('تیم تازه', 'The New Team', 'صد روز اول یک مدیر', 'Management', 18, 4.0),
    ('ایدهٔ نیمه‌شب', 'Midnight Idea', 'از دفترچه تا کسب‌وکار', 'Entrepreneurship', 15, 3.8),
    ('ریاضی در آشپزخانه', 'Kitchen Maths', 'علم پشت غذاهای ساده', 'Science', 12, 4.3),
)
CATEGORIES = {
    'Psychology': 'روان‌شناسی', 'Mindfulness': 'ذهن‌آگاهی', 'Productivity': 'بهره‌وری', 'Money': 'پول و سرمایه‌گذاری',
    'Communication': 'مهارت‌های ارتباطی', 'Nature': 'طبیعت', 'Health': 'سلامت', 'Management': 'مدیریت',
    'Entrepreneurship': 'کارآفرینی', 'Science': 'علم',
}
IDEAS = ('پیش از شروع', 'عادت‌های کوچک روی هم جمع می‌شوند', 'محیط را طوری بچینید که کمک کند', 'فردا دوباره شروع کنید')


def fill():
    categories = {
        key: Categories(name=name, original_name=key, slug=key.lower(), description='', icon='') for key, name in CATEGORIES.items()
    }
    db.session.add_all(categories.values())
    writers = [
        Authors(name=name, original_name='-', bio='<p>نویسنده‌ای خیالی برای آزمایش اپ.</p>')
        for name in ('مینا راد', 'سامان کیا', 'لیلا نیک')
    ]
    store('voice.wav', tone(12, 220), 'audio', 'audio/wav')
    store('one.png', picture((0x2A, 0x7F, 0x62), (0x1B, 0x4D, 0x5C)), 'images', 'image/png')
    store('two.png', picture((0xE0, 0x9F, 0x3E), (0x9E, 0x2A, 0x2B)), 'images', 'image/png')
    books = []
    for number, (title, original, tagline, category, minutes, rating) in enumerate(BOOKS):
        book = Books(
            title=title, original_title=original, slug=original.lower().replace(' ', '-'), tagline=tagline, tagline_html=tagline,
            read_time=minutes, ideas=len(IDEAS) - 1, type='book', has_audio=number % 2 == 0,
            description='<p>این کتاب ساختگی نشان می‌دهد صفحهٔ هر کتاب در اپ چه شکلی دارد. متنش کوتاه است و چند بخش بیشتر ندارد.</p>',
            published_at=datetime(2025, 1, 1), created_at=datetime.utcnow() - timedelta(days=number),
            rating=rating, total_rating=40 + number * 13,
            who_should_read_1='کسی که می‌خواهد عادت تازه‌ای بسازد', who_should_read_2='کسی که وقت کمی برای مطالعه دارد',
            best_quote='قدم کوچک امروز از برنامهٔ بزرگ فردا بهتر است.',
            cover_image={0: 'one.png', 5: 'two.png'}.get(number),
            authors=[writers[number % 3]], categories=[categories[category]],
        )
        db.session.add(book)
        db.session.flush()
        for order, idea in enumerate(IDEAS):
            row = Ideas(book_id=book.id, order=order, title=idea, text=TEXT, sample_text=SAMPLE)
            db.session.add(row)
            db.session.flush()
            if book.has_audio and order:
                db.session.add(Audios(book_id=book.id, idea_id=row.id, file='voice.wav', sample_file='voice.wav', order=order))
        books.append(book)
    for name, category, chosen in (('عادت', 'Psychology', books[:3]), ('تمرکز', 'Productivity', books[1:4]), ('پس‌انداز', 'Money', books[3:4])):
        db.session.add(Topics(name=name, category_id=categories[category].id, books=chosen))
    curator = Curators(name='تحریریهٔ ورق', avatar='')
    for slug, name, tagline, chosen in (
        ('week', 'یک هفتهٔ آرام', 'هفت خلاصهٔ کوتاه برای کم کردن شلوغی', books[1:8]),
        ('work', 'اولین ماه کار تازه', 'برای شروعی مطمئن‌تر', books[2:9:3]),
    ):
        db.session.add(Collections(
            name=name, slug=slug, tagline=tagline, description='', cover_image='one.png', original_name=slug, curators=curator, books=chosen,
        ))
    db.session.commit()


if __name__ == '__main__':
    folder = tempfile.mkdtemp()
    storage_service._client = Storage()
    app = create_app('testing', {
        'SECRET_KEY': 'demo', 'SQLALCHEMY_DATABASE_URI': f'sqlite:///{folder}/demo.db', 'SUBSCRIPTION_REQUIRED': True, 'TRIAL_DAYS': 7,
    })
    with app.app_context():
        db.create_all()
        fill()

    @app.route('/demo/<name>')
    def demo_file(name):
        data, kind = FILES[name]
        return send_file(BytesIO(data), mimetype=kind, conditional=True, download_name=name)

    app.run(host='127.0.0.1', port=PORT, threaded=True)
