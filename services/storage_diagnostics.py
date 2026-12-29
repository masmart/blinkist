"""A bounded, admin-only storage round trip, independent of production uploads."""
from datetime import datetime, timezone
from io import BytesIO
import json
import time
import uuid

from flask import current_app
from minio import Minio
import urllib3

from services.storage_errors import failure_details


class ProbeFailure(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def probe(client=None, public_read=None):
    config = current_app.config
    report = {'id': uuid.uuid4().hex[:12], 'time': datetime.now(timezone.utc).isoformat(), 'steps': []}
    pool = urllib3.PoolManager(timeout=urllib3.Timeout(connect=2, read=3), retries=False)
    bucket = config['MINIO_AUDIO_BUCKET']
    name = 'diagnostic-' + uuid.uuid4().hex + '.txt'
    payload = b'ketabch storage diagnostic\n'

    def make_client(endpoint, secure):
        return Minio(endpoint, access_key=config['MINIO_ACCESS_KEY'], secret_key=config['MINIO_SECRET_KEY'],
                     secure=secure, region=config['MINIO_REGION'], http_client=pool)

    def step(stage, action):
        started = time.monotonic()
        try:
            action()
            result = {'stage': stage, 'status': 'ok'}
        except Exception as error:
            result = {'stage': stage, 'status': 'error', **failure_details(error)}
        result['elapsed_ms'] = round((time.monotonic() - started) * 1000)
        report['steps'].append(result)
        return result['status'] == 'ok'

    def direct_read():
        response = client.get_object(bucket, name)
        try:
            if response.read(len(payload) + 1) != payload:
                raise ProbeFailure('content_mismatch')
        finally:
            response.close()
            response.release_conn()

    def public_download():
        signer = make_client(config['MINIO_PUBLIC_ENDPOINT'] or config['MINIO_ENDPOINT'],
                             config['MINIO_PUBLIC_SECURE'] if config['MINIO_PUBLIC_ENDPOINT'] else config['MINIO_SECURE'])
        url = signer.presigned_get_object(bucket, name)
        response = pool.request('GET', url, preload_content=False, redirect=False)
        try:
            if response.status != 200:
                raise ProbeFailure('HTTP_' + str(response.status))
            if response.read(len(payload) + 1) != payload:
                raise ProbeFailure('content_mismatch')
        finally:
            response.close()
            response.release_conn()

    try:
        if client is None:
            def setup():
                nonlocal client
                client = make_client(config['MINIO_ENDPOINT'], config['MINIO_SECURE'])
            step('client_setup', setup)
        written = client is not None and step('write', lambda: client.put_object(bucket, name, BytesIO(payload), len(payload), content_type='text/plain'))
        if written:
            step('read_internal', direct_read)
            step('read_public_from_web_server', public_read or public_download)
        else:
            report['steps'].extend({'stage': stage, 'status': 'skipped'} for stage in ('read_internal', 'read_public_from_web_server'))
        # Also clean up when a write timed out after the storage actually saved it.
        if client is not None:
            step('cleanup', lambda: client.remove_object(bucket, name))
    finally:
        pool.clear()
    report['ok'] = all(step['status'] == 'ok' for step in report['steps'])
    log = current_app.logger.info if report['ok'] else current_app.logger.warning
    log('storage_probe %s', json.dumps(report))
    return report
