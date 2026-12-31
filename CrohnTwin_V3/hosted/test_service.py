"""Data-free tests. Generate a new fictional cohort and key in memory on every run."""
import asyncio
import json
import secrets
import unittest
import os
from unittest.mock import patch
from seal_study import railway_parts
import zlib
from cryptography.fernet import Fernet
import service


def fixture():
    rows = []
    for n in range(1,197):
        rows.append([f'P{n}', 'test' if n > 156 else 'train',
                     [n%2, (n//2)%2], [n/200, n/100], [.25, -.3] if n<=116 else None, []])
    head = dict(base=0, center=[.5, .5], clinical=[.4, -.2], count=2)
    pack = dict(format='crohntwin-v3-projection-1', rows=rows, labels=['Input A','Input B'],
                heads={'mixed':dict(head, blocks=[.5], count=3), 'clinical':head}, n_pc=1,
                step=[[.1, .05, .5], [0, .15, .25]], bias=[.1, -.1])
    key = Fernet.generate_key()
    return Fernet(key).encrypt(zlib.compress(json.dumps(pack).encode())), key.decode().rstrip('=')


class ServiceChecks(unittest.TestCase):
    def setUp(self):
        sealed, self.code = fixture()
        self.app = service.Service(sealed)

    def call(self, path, code='', body=None, origin=service.ORIGIN, method='POST', status=200):
        scope = dict(type='http', path='/v1/'+path, method=method,
                     headers=[(b'origin', origin), (b'content-type', b'application/json'),
                              (b'authorization', b'Bearer '+code.encode('ascii'))])
        messages = []
        async def receive():
            return dict(type='http.request', body=json.dumps({} if body is None else body).encode())
        async def send(message):
            messages.append(message)
        asyncio.run(self.app(scope, receive, send))
        response, data = messages
        self.assertEqual(response['status'], status)
        headers = dict(response['headers'])
        self.assertIn(b'no-store', headers[b'cache-control'])
        self.assertEqual(headers.get(b'access-control-allow-origin'),
                         service.ORIGIN if origin==service.ORIGIN else None)
        return json.loads(data['body'] or b'{}')

    def test_private_settings(self):
        value = Fernet(Fernet.generate_key()).encrypt(secrets.token_bytes(89701))
        fields = railway_parts(value)
        self.assertEqual(fields['CT_STUDY_PARTS'], '8')
        self.assertTrue(all(len(v) <= 16000 for v in fields.values()))
        with patch.dict(os.environ, dict(reversed(list(fields.items()))), clear=True):
            self.assertTrue(service.read_setting() == value)
            os.environ['CT_STUDY'] = 'conflicting'
            with self.assertRaises(ValueError):
                service.read_setting()
            del os.environ['CT_STUDY']
            del os.environ['CT_STUDY_04']
            with self.assertRaises(ValueError):
                service.read_setting()
        with patch.dict(os.environ, {'CT_STUDY':value.decode()}, clear=True):
            self.assertTrue(service.read_setting() == value)

    def test_access(self):
        self.call('session', method='OPTIONS', status=204)
        self.call('session', self.code, origin=b'https://unrelated.example', status=403)
        self.call('session', secrets.token_urlsafe(32), status=401)
        self.call('case', status=401)
        self.call('case', self.code, {'id':'P1'},status=401)
        self.app.sealed = b''
        self.call('session', self.code, status=503)

    def test_flow(self):
        result = self.call('session', self.code)
        self.assertEqual(len(result['index']),196)
        self.assertEqual(set(result['index'][0]),{'id','split','sample','risk'})
        self.assertEqual(sorted(r['risk'] for r in result['index']), list(range(196)))
        token = result['token']
        for item in result['index']:
            row = self.call('case', token, {'id':item['id']})
            self.assertEqual(row['id'],item['id'])
            self.assertEqual(set(row),{'id','split','sample','models'})
            self.assertEqual(len(row['models']['mixed']['forecast']),5)
        self.call('case', token, {'id':'missing'}, status=404)
        self.call('case', token, {'id':'P1', 'extra':1}, status=400)
        self.call('logout', token, status=204)
        self.call('case', token, {'id':'P1'}, status=401)

    def test_expiry(self):
        token = self.call('session', self.code)['token']
        self.app.sessions[token.encode()].expires = 0
        self.call('case', token, {'id':'P1'}, status=401)
        self.assertFalse(self.app.sessions)

    def test_limits(self):
        for _ in range(24):
            self.call('session', secrets.token_urlsafe(32), status=401)
        self.call('session', self.code, status=429)


if __name__=='__main__':
    unittest.main()
