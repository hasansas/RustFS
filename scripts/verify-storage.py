#!/usr/bin/env python3
"""Verify local RustFS with a temporary private bucket and synthetic object.

Uses Python's standard library and AWS Signature V4. No credentials or signed
URLs are printed. --recreate additionally recreates RustFS to check persistence;
this briefly interrupts the service. Only this run's temporary data is removed.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import hmac
import json
from pathlib import Path
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recreate', action='store_true')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    compose = ['docker', 'compose', '--project-directory', str(root)]
    rendered = subprocess.run(compose + ['config', '--format', 'json'],
                              capture_output=True, text=True)
    if rendered.returncode:
        raise RuntimeError('Compose configuration failed; run docker compose config --quiet.')
    service = json.loads(rendered.stdout)['services']['rustfs']
    environment = service['environment']
    access = environment['RUSTFS_ACCESS_KEY']
    secret = environment['RUSTFS_SECRET_KEY']
    region = environment['RUSTFS_REGION']
    api_port = int(environment['RUSTFS_ADDRESS'].rsplit(':', 1)[1])
    console_port = int(environment['RUSTFS_CONSOLE_ADDRESS'].rsplit(':', 1)[1])

    def endpoint(target):
        port = next(p for p in service['ports'] if p['target'] == target)
        host = port.get('host_ip', '127.0.0.1')
        if host in ('0.0.0.0', '::'):
            host = '127.0.0.1'
        if ':' in host:
            host = '[' + host + ']'
        return f'http://{host}:{port["published"]}'

    base = endpoint(api_port)
    host = urllib.parse.urlsplit(base).netloc
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def send(url, method='GET', body=None, headers=None, expected=200):
        request = urllib.request.Request(url, data=body, method=method, headers=headers or {})
        try:
            with opener.open(request, timeout=15) as response:
                code, content = response.status, response.read()
        except urllib.error.HTTPError as error:
            code, content = error.code, error.read()
        allowed = expected if isinstance(expected, tuple) else (expected,)
        if code not in allowed:
            # Error bodies/URLs can contain keys or signatures; never print them.
            raise RuntimeError(f'{method} verification returned HTTP {code}; expected {allowed}.')
        return content

    def wait_ready():
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            try:
                send(base + '/health')
                return
            except (OSError, RuntimeError, urllib.error.URLError):
                time.sleep(1)
        raise RuntimeError('RustFS did not become ready within 120 seconds.')

    def signing_key(day):
        def digest(key, value):
            return hmac.new(key, value.encode(), hashlib.sha256).digest()
        key = digest(('AWS4' + secret).encode(), day)
        key = digest(key, region)
        key = digest(key, 's3')
        return digest(key, 'aws4_request')

    def sign(method, path, body=b'', expected=200):
        now = datetime.now(timezone.utc)
        stamp, day = now.strftime('%Y%m%dT%H%M%SZ'), now.strftime('%Y%m%d')
        payload_hash = hashlib.sha256(body).hexdigest()
        canonical_uri = urllib.parse.quote(path, safe='/-_.~')
        canonical_headers = f'host:{host}\nx-amz-content-sha256:{payload_hash}\nx-amz-date:{stamp}\n'
        signed_headers = 'host;x-amz-content-sha256;x-amz-date'
        canonical = '\n'.join([method, canonical_uri, '', canonical_headers, signed_headers, payload_hash])
        scope = f'{day}/{region}/s3/aws4_request'
        to_sign = '\n'.join(['AWS4-HMAC-SHA256', stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
        signature = hmac.new(signing_key(day), to_sign.encode(), hashlib.sha256).hexdigest()
        headers = {
            'x-amz-content-sha256': payload_hash, 'x-amz-date': stamp,
            'Authorization': f'AWS4-HMAC-SHA256 Credential={access}/{scope}, SignedHeaders={signed_headers}, Signature={signature}',
        }
        return send(base + canonical_uri, method, body if method in ('PUT', 'POST') else None,
                    headers, expected)

    def presign(path):
        now = datetime.now(timezone.utc)
        stamp, day = now.strftime('%Y%m%dT%H%M%SZ'), now.strftime('%Y%m%d')
        scope = f'{day}/{region}/s3/aws4_request'
        parameters = {
            'X-Amz-Algorithm': 'AWS4-HMAC-SHA256',
            'X-Amz-Credential': f'{access}/{scope}', 'X-Amz-Date': stamp,
            'X-Amz-Expires': '60', 'X-Amz-SignedHeaders': 'host',
        }
        query = urllib.parse.urlencode(sorted(parameters.items()), quote_via=urllib.parse.quote, safe='-_.~')
        uri = urllib.parse.quote(path, safe='/-_.~')
        canonical = '\n'.join(['GET', uri, query, f'host:{host}\n', 'host', 'UNSIGNED-PAYLOAD'])
        to_sign = '\n'.join(['AWS4-HMAC-SHA256', stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
        signature = hmac.new(signing_key(day), to_sign.encode(), hashlib.sha256).hexdigest()
        return base + uri + '?' + query + '&X-Amz-Signature=' + signature

    wait_ready()
    print('PASS: S3 HTTP health')
    if str(environment['RUSTFS_CONSOLE_ENABLE']).lower() == 'true':
        send(endpoint(console_port) + '/rustfs/console/health')
        send(endpoint(console_port) + '/rustfs/console/')
        print('PASS: Console HTTP health and login page')
    sign('GET', '/')
    print('PASS: authenticated S3 request')
    bucket = 'rustfs-verify-' + uuid.uuid4().hex[:20]
    key = 'synthetic-check.txt'
    payload = b'RustFS synthetic setup verification\n'
    created = False
    try:
        bucket_body = b''
        if region != 'us-east-1':
            element = ET.Element('CreateBucketConfiguration', xmlns='http://s3.amazonaws.com/doc/2006-03-01/')
            ET.SubElement(element, 'LocationConstraint').text = region
            bucket_body = ET.tostring(element)
        sign('PUT', '/' + bucket, bucket_body, expected=(200, 201))
        created = True
        path = '/' + bucket + '/' + key
        sign('PUT', path, payload)
        assert sign('GET', path) == payload, 'Downloaded bytes differ from uploaded bytes.'
        print('PASS: bucket creation, upload, authenticated download, byte comparison')
        send(base + path, expected=(401, 403))
        print('PASS: private object rejects anonymous access')
        assert send(presign(path)) == payload, 'Presigned download bytes differ.'
        print('PASS: temporary presigned media URL')
        if args.recreate:
            subprocess.run(compose + ['up', '-d', '--force-recreate', 'rustfs'], check=True)
            wait_ready()
            assert sign('GET', path) == payload, 'Object was not retained after recreation.'
            print('PASS: object persists after container recreation')
    finally:
        if created:
            try:
                sign('DELETE', '/' + bucket + '/' + key, expected=(200, 204))
                sign('DELETE', '/' + bucket, expected=(200, 204))
                print('PASS: temporary object and bucket removed')
            except Exception:
                print('Temporary verification data may remain in bucket:', bucket)
                raise


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # Do not include URLs, signatures, environment values, or server payloads.
        if isinstance(error, RuntimeError):
            print('Verification failed:', str(error))
        else:
            print('Verification failed:', type(error).__name__, '(details withheld; inspect locally)')
        raise SystemExit(1)
