"""Run a production-sized fictional payload through a locally built Railway image."""
import http.client
import json
import os
import secrets
import subprocess
import sys
import time
import zlib

from cryptography.fernet import Fernet
from seal_study import railway_parts
from test_service import fixture

def main(image):
    sealed, code = fixture()
    cipher = Fernet((code + '=').encode())
    payload = json.loads(zlib.decompress(cipher.decrypt(sealed)))
    # Incompressible padding exercises every setting part without any study data.
    payload['test_padding'] = secrets.token_hex(73000)
    packed = zlib.compress(json.dumps(payload).encode())
    fields = railway_parts(cipher.encrypt(packed))
    assert len(fields) >= 8
    names = [arg for key in fields for arg in ('--env', key)]
    container = subprocess.check_output(
        ['docker', 'run', '-d', '--rm', '--read-only', '--memory=256m',
         '-p', '127.0.0.1:18952:8193', '-e', 'PORT=8193', *names, image],
        text=True, env={**os.environ, **fields}).strip()

    def call(path, key=None, body=None):
        conn = http.client.HTTPConnection('127.0.0.1', 18952, timeout=6)
        try:
            headers = {'Content-Type': 'application/json',
                       'Origin': 'https://crohns-digital-twin.github.io'}
            if key:
                headers['Authorization'] = 'Bearer ' + key
            conn.request('GET' if body is None else 'POST', path,
                         None if body is None else json.dumps(body), headers)
            r = conn.getresponse()
            assert 'no-store' in r.getheader('Cache-Control', '')
            return r.status, json.loads(r.read() or b'{}')
        finally:
            conn.close()

    try:
        for _ in range(60):
            try:
                if call('/healthz')[0] == 200:
                    break
            except (OSError, http.client.HTTPException):
                time.sleep(.25)
        else:
            raise RuntimeError('Health check failed')
        assert call('/v1/session', secrets.token_urlsafe(32), {})[0] == 401
        status, session = call('/v1/session', code, {})
        assert status == 200 and len(session['index']) == 196
        token = session['token']
        for entry in session['index']:
            status, row = call('/v1/case', token, {'id': entry['id']})
            assert status == 200 and row['id'] == entry['id']
            assert set(row['models']) == {'clinical','mixed'}
        assert call('/v1/logout', token, {})[0] == 204
        assert call('/v1/case', token, {'id':entry['id']})[0] == 401
        print('PASS Railway container, private split settings, 196 fictional cases and logout.')
    finally:
        subprocess.run(['docker', 'rm', '-f', container], stdout=subprocess.DEVNULL, check=False)


if __name__ == '__main__':
    main(sys.argv[1])
