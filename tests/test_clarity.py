from config import ProductionConfig

TAG = 'https://www.clarity.ms/tag/'


def test_google_tag_manager_follows_the_same_rules(app, client, admin):
    tag = 'https://www.googletagmanager.com/gtm.js'
    assert tag not in client.get('/').text
    app.config['GTM_ID'] = ProductionConfig.GTM_ID
    assert client.get('/').text.count(tag) == 1 and '"GTM-NHHCZZP7"' in client.get('/').text
    assert TAG not in client.get('/').text
    assert tag in admin.get('/dashboard/', follow_redirects=True).text
    assert tag not in admin.get('/admin/', follow_redirects=True).text
    assert tag not in client.get('/user/reset/secret').text
    client.set_cookie('www.varaq.online', '_ga_X1', 'v')
    gone = client.post('/cookies', base_url='http://www.varaq.online').headers.getlist('Set-Cookie')
    assert any(line.startswith('_ga_X1=;') and 'Domain=varaq.online' in line for line in gone)
    client.post('/cookies')
    assert tag not in client.get('/').text


def test_clarity_is_on_the_site_but_not_in_the_panel_or_on_secret_links(app, book, client, admin):
    assert TAG not in client.get('/').text
    app.config['CLARITY_ID'] = ProductionConfig.CLARITY_ID
    for path in ('/', '/user/login', '/book/atomic', '/missing'):
        page = client.get(path).text
        assert page.count(TAG) == 1 and '"clarity", "script", "101ay12ma0k"' in page
    assert TAG in admin.get('/dashboard/', follow_redirects=True).text
    assert TAG in admin.get('/book/atomic/reader/0', follow_redirects=True).text
    assert 'data-clarity-mask' in admin.get('/user/settings').text
    assert TAG not in admin.get('/admin/', follow_redirects=True).text
    assert TAG not in client.get('/user/reset/secret').text
