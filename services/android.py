"""The Android app's install file, which an admin puts on the site for download."""
from datetime import date
import json
from zipfile import BadZipFile, ZipFile

from flask import current_app

from services import settings
from services.storage import storage_service

PACKAGE = 'app.varaq.android'
TYPE = 'application/vnd.android.package-archive'


def check(uploaded_file):
    """Raise ValueError unless this is our app, signed with a key that can last."""
    data = uploaded_file.read()
    uploaded_file.seek(0)
    try:
        with ZipFile(uploaded_file.stream) as files:
            manifest = files.read('AndroidManifest.xml')
    except (BadZipFile, KeyError) as error:
        raise ValueError('این فایل APK سالم نیست.') from error
    finally:
        uploaded_file.seek(0)
    # The manifest keeps its texts as UTF-16 or UTF-8.
    if PACKAGE.encode('utf-16-le') not in manifest and PACKAGE.encode() not in manifest:
        raise ValueError('این فایل مال اپ ورق نیست.')
    if b'APK Sig Block 42' not in data:
        raise ValueError('این فایل امضا ندارد و روی گوشی نصب نمی‌شود.')
    # Every computer makes its own test key, so the next version would not install over this one.
    if b'Android Debug' in data:
        raise ValueError('این فایل با کلید آزمایشی امضا شده است و کاربران بعداً نمی‌توانند به‌روزش کنند. فایلی را بگذارید که با کلید خودتان امضا شده است.')
    return len(data)


def publish(uploaded_file, version, client_ip):
    size = check(uploaded_file)
    uploaded_file.headers['Content-Type'] = TYPE
    name = storage_service.upload(uploaded_file, current_app.config['MINIO_BOOK_COVER_BUCKET'], client_ip, {'apk'})
    settings.save({'android_app': json.dumps({
        'file': name, 'version': version, 'size': size, 'day': date.today().isoformat(),
    })})


def withdraw():
    settings.save({'android_app': ''})


def current():
    """Return the published file's details, or None."""
    value = settings.android_app()
    if not value:
        return None
    details = json.loads(value)
    return {**details, 'day': date.fromisoformat(details['day']), 'megabytes': f"{details['size'] / 1024 ** 2:.1f}"}


def download_link(app):
    stored = storage_service.find(app['file'])
    return stored and storage_service.signed_url(stored, f"varaq-{app['version']}.apk")
