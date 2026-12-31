"""One-worker ASGI study API. Never log bodies, Authorization headers or case IDs."""
from collections import deque
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import secrets
import time
from cryptography.fernet import Fernet, InvalidToken
from model import Model

ORIGIN = b'https://crohns-digital-twin.github.io'
SESSION_TTL = 1800
MAX_SESSIONS = 8
MAX_BODY = 96
PRIVATE_HEADERS = [
    (b'cache-control', b'no-store, private'),
    (b'vary', b'Origin'),
    (b'content-type', b'application/json'),
    (b'x-content-type-options', b'nosniff'),
    (b'referrer-policy', b'no-referrer'),
    (b'content-security-policy', b"default-src 'none'; frame-ancestors 'none'"),
]
CORS = [
    (b'access-control-allow-origin', ORIGIN),
    (b'access-control-allow-methods', b'POST'),
    (b'access-control-allow-headers', b'Authorization, Content-Type'),
    (b'access-control-max-age', b'600'),
]


def read_setting():
    """Use a single setting or a complete, ordered set of encrypted parts."""
    path = Path('/etc/secrets/CT_STUDY.txt')
    single = os.getenv('CT_STUDY', '').strip()
    parts = {k: v.strip() for k, v in os.environ.items()
             if re.fullmatch(r'CT_STUDY_[0-9]+', k)}
    count = os.getenv('CT_STUDY_PARTS', '')
    if count or parts:
        if single or path.is_file() or not re.fullmatch(r'[1-9]|[1-5][0-9]|6[0-4]', count):
            raise ValueError('Ambiguous or incomplete encrypted study configuration.')
        keys = [f'CT_STUDY_{i:02d}' for i in range(1, int(count) + 1)]
        if set(keys) != set(parts) or not all(parts.values()):
            raise ValueError('Missing or unexpected encrypted study parts.')
        return ''.join(parts[k] for k in keys).encode('ascii')
    if path.is_file():
        return path.read_bytes().strip()
    return single.encode('ascii')


@dataclass
class Session:
    expires: float
    model: Model
    ids: frozenset
    calls: deque


def permitted(events, count, now):
    while events and events[0] <= now - 60:
        events.popleft()
    if len(events) >= count:
        return False
    events.append(now)
    return True


class Service:
    def __init__(self, sealed):
        self.sealed = sealed
        self.sessions = {}
        self.logins = deque()

    def expire(self, now):
        for key in list(self.sessions):
            if self.sessions[key].expires <= now:
                del self.sessions[key]

    def dispatch(self, path, credential, body):
        now = time.monotonic()
        self.expire(now)
        if path == '/v1/session':
            if not permitted(self.logins, 24, now):
                return 429, {}
            if not self.sealed:
                return 503, {}
            if body != {}:
                return 400, {}
            try:
                raw = Fernet(credential + b'=').decrypt(self.sealed)
            except (ValueError, InvalidToken):
                return 401, {}
            if len(self.sessions) >= MAX_SESSIONS:
                return 429, {}
            # Decrypt only for an authorized viewer. Never deserialize a pickle.
            model = Model(raw)
            ids = frozenset(row['id'] for row in model.index)
            if len(ids) != 196 or len(model.index) != 196:
                return 503, {}
            # An ordinal is enough to support sorting. No cohort of scores is sent.
            order = {r['id']: i for i, r in enumerate(sorted(model.index, key=lambda r: r['risk']))}
            index = [dict(id=r['id'], split=r['split'], sample=r['sample'], risk=order[r['id']])
                     for r in model.index]
            token = secrets.token_urlsafe(32)
            self.sessions[token.encode('ascii')] = Session(now + SESSION_TTL, model, ids, deque())
            return 200, dict(token=token, expires_in=SESSION_TTL, index=index)
        session = self.sessions.get(credential)
        if not session:
            return 401, {}
        if path == '/v1/logout':
            del self.sessions[credential]
            return 204, None
        if not permitted(session.calls, 300, now):
            return 429, {}
        if not isinstance(body, dict) or set(body) != {'id'} or not isinstance(body['id'], str):
            return 400, {}
        if body['id'] not in session.ids:
            return 404, {}
        result = session.model.case(body['id'])
        if result['id'] != body['id']:
            return 503, {}
        return 200, result

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            raise RuntimeError('HTTP only')
        path = scope['path']
        headers = dict(scope['headers'])
        allowed = headers.get(b'origin') == ORIGIN

        async def reply(status, payload=None):
            data = (b'' if payload is None else
                    json.dumps(payload, allow_nan=False, separators=(',', ':')).encode())
            await send({'type': 'http.response.start', 'status': status,
                        'headers': PRIVATE_HEADERS + (CORS if allowed else [])})
            await send({'type': 'http.response.body', 'body': data})

        self.expire(time.monotonic())
        if path == '/healthz' and scope['method'] == 'GET':
            return await reply(200, {'ok': True})
        if path not in ('/v1/session', '/v1/case', '/v1/logout') or scope.get('query_string'):
            return await reply(404, {})
        if not allowed:
            return await reply(403, {})
        if scope['method'] == 'OPTIONS':
            return await reply(204)
        if scope['method'] != 'POST':
            return await reply(405, {})
        if headers.get(b'content-type', b'').split(b';')[0].lower() != b'application/json':
            return await reply(415, {})
        auth = re.fullmatch(rb'Bearer ([a-zA-Z0-9_-]{43})', headers.get(b'authorization', b''))
        if not auth:
            return await reply(401, {})
        data = bytearray()
        while True:
            message = await receive()
            if message['type'] == 'http.disconnect':
                return
            data.extend(message.get('body', b''))
            if len(data) > MAX_BODY:
                return await reply(413, {})
            if not message.get('more_body'):
                break
        try:
            body = json.loads(data.decode('utf-8'))
        except ValueError:
            return await reply(400, {})
        try:
            status, result = self.dispatch(path, auth[1], body)
            return await reply(status, result)
        except Exception:
            # Never return a traceback or the input, even if a private artifact is corrupt.
            return await reply(503, {})


app = Service(read_setting())
