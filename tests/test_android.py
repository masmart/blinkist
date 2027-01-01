from io import BytesIO
from zipfile import ZipFile


def apk(package='app.varaq.android', tail=b'APK Sig Block 42'):
    data = BytesIO()
    with ZipFile(data, 'w') as files:
        files.writestr('AndroidManifest.xml', package.encode('utf-16-le'))
        files.comment = tail
    return data.getvalue()


def send(admin, data, version='1.0', name='app-release.apk'):
    return admin.post('/admin/settings/android', data={'apk': (BytesIO(data), name), 'version': version}, follow_redirects=True).text


def test_the_android_app_can_be_downloaded(client, member, admin, storage):
    assert client.get('/android').status_code == client.get('/android/download').status_code == 404
    assert '/android' not in client.get('/').text
    assert 'روی سایت قرار گرفت' in send(admin, apk())
    for path in ('/', '/sitemap', '/sitemap.xml'):
        assert '/android' in client.get(path).text
    assert '/android' in member.get('/user/settings?tab=device').text
    page = client.get('/android').text
    assert 'نسخهٔ <bdi>۱.۰</bdi>' in page and '/android/download' in page
    link = client.get('/android/download')
    assert link.status_code == 302 and link.location.startswith('http://storage.test/cover/')
    assert 'varaq-1.0.apk' in link.location and 'android.package-archive' in link.location
    assert apk() in storage.objects.values()

    admin.post('/admin/settings/android', data={'withdraw': '1'})
    assert client.get('/android').status_code == 404


def test_only_a_file_that_can_be_updated_goes_on_the_site(client, member, admin):
    for data, options, message in (
        (b'x', {}, 'سالم نیست'), (apk('com.example'), {}, 'مال اپ ورق نیست'), (apk(tail=b''), {}, 'امضا ندارد'),
        (apk(tail=b'APK Sig Block 42 Android Debug'), {}, 'کلید آزمایشی'), (apk(), {'version': 'v1"'}, 'شمارهٔ نسخه'),
        (apk(), {'name': 'app.zip'}, 'پشتیبانی نمی‌شود'),
    ):
        assert message in send(admin, data, **options)
    assert member.post('/admin/settings/android', data={'withdraw': '1'}).status_code == 403
    assert client.get('/android').status_code == 404
