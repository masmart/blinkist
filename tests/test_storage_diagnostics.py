from io import BytesIO
import json

from services.storage_diagnostics import ProbeFailure, probe
from services.storage_errors import failure_details
from tests.test_recordings import upload


class Response(BytesIO):
    def release_conn(self):
        pass


class ProbeClient:
    def __init__(self):
        self.objects = {}
        self.removed = []

    def put_object(self, bucket, name, data, size, content_type=None):
        self.objects[bucket, name] = data.read(size)

    def get_object(self, bucket, name):
        return Response(self.objects[bucket, name])

    def remove_object(self, bucket, name):
        self.removed.append(name)
        self.objects.pop((bucket, name), None)


def test_storage_probe_round_trip_is_small_and_cleaned_up(app):
    client = ProbeClient()
    with app.app_context():
        report = probe(client, public_read=lambda: None)
    assert report['ok'] and report['id'] and report['time']
    assert [step['stage'] for step in report['steps']] == ['write', 'read_internal', 'read_public_from_web_server', 'cleanup']
    assert all(step['status'] == 'ok' for step in report['steps'])
    assert not client.objects and len(client.removed) == 1


def test_storage_probe_isolates_the_public_download_failure(app):
    client = ProbeClient()
    def fail():
        raise ProbeFailure('HTTP_502')
    with app.app_context():
        report = probe(client, public_read=fail)
    assert not report['ok']
    phases = {step['stage']: step for step in report['steps']}
    assert phases['write']['status'] == phases['read_internal']['status'] == 'ok'
    assert phases['read_public_from_web_server']['code'] == 'HTTP_502'
    assert phases['cleanup']['status'] == 'ok' and not client.objects


def test_probe_errors_do_not_expose_signed_urls_or_credentials(app, caplog):
    class FailedClient(ProbeClient):
        def put_object(self, *args, **kwargs):
            raise RuntimeError('https://secret-host/?X-Amz-Signature=private-signature')
    with app.app_context():
        report = probe(FailedClient(), public_read=lambda: None)
    assert not report['ok'] and report['steps'][0]['types'] == ['RuntimeError']
    assert report['steps'][1]['status'] == 'skipped'
    assert 'private-signature' not in json.dumps(report) + caplog.text
    assert 'secret-host' not in caplog.text


def test_timeout_cause_is_reported_without_the_url():
    error = RuntimeError('do not expose this')
    error.__cause__ = TimeoutError('secret URL')
    assert failure_details(error)['types'] == ['RuntimeError', 'TimeoutError']


def test_storage_failure_is_reported_in_the_audio_upload(app, admin, book, storage, monkeypatch, caplog):
    def fail(*args, **kwargs):
        raise TimeoutError('private endpoint and credentials')
    monkeypatch.setattr(storage, 'put_object', fail)
    response = upload(admin, 'atomic/1.m4a')
    assert response.status_code == 503
    diagnostic = response.json['diagnostic']
    assert diagnostic['id'] and diagnostic['stage'] == 'upload_write'
    assert diagnostic['types'] == ['TimeoutError']
    assert 'private endpoint' not in response.text + caplog.text
    assert not storage.objects


def test_storage_diagnostics_are_admin_only(app, admin, member, client, monkeypatch):
    route = '/admin/import/audio/diagnostics'
    assert client.post(route).status_code in (302, 401, 403)
    assert member.post(route).status_code == 403
    monkeypatch.setattr('services.storage_diagnostics.probe', lambda: {'ok': True, 'steps': []})
    response = admin.post(route)
    assert response.status_code == 200 and response.json['ok']
    assert response.headers['Cache-Control'] == 'no-store'
    page = admin.get('/admin/import/audio').text
    assert page.index('id="audio-completed"') < page.index('id="audio-import"')
    assert 'Blinks/Adam Grant' not in page
