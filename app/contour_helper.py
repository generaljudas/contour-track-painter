"""Desktop bridge. Never accept a provider credential or a destination from the UI."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import threading
import time
from urllib.parse import urlsplit


_lock = threading.Lock()
_directory = ('', 0)


def sponsored_origin():
    """Fetch only the public Contour project's endpoint, never follow redirects."""
    global _directory
    with _lock:
        origin, expires = _directory
        if time.monotonic() < expires:
            return origin
        # A transient directory error should not disable planning for the whole turn.
        for attempt in range(2):
            conn = http.client.HTTPSConnection('raw.githubusercontent.com', timeout=5)
            try:
                conn.request('GET', '/generaljudas/contour-track-painter/main/docs/wizard-host.json')
                response = conn.getresponse()
                if response.status in (502, 503, 504) and not attempt:
                    continue
                if response.status != 200:
                    raise ValueError('Wizard directory unavailable.')
                origin = json.loads(response.read(1024)).get('origin')
                if origin is not None and not re.fullmatch(
                        r'https://[a-z0-9][a-z0-9-]{0,62}\.ngrok-free\.(?:app|dev)', origin):
                    raise ValueError('Invalid Wizard address.')
                _directory = (origin, time.monotonic() + (300 if origin else 30))
                return origin
            except (OSError, http.client.HTTPException):
                if attempt:
                    raise
            finally:
                conn.close()


def installation_token(origin):
    # Local Windows profile, independent of the stage workspace and project exports.
    path = Path(os.environ['LOCALAPPDATA']) / 'ContourTrackPainter' / 'wizard-id'
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open('xb') as stream:
                stream.write(secrets.token_bytes(32))
        except FileExistsError:
            pass
        seed = path.read_bytes()
    if len(seed) != 32:
        raise ValueError('Invalid Wizard profile. Contact the Contour team.')
    return 'ctw1_' + hashlib.sha256(seed + origin.encode()).hexdigest()


def request(body):
    action = body.get('action')
    fields = {'status': set(), 'idea': {'text', 'settings'}, 'submit': {'settings', 'benefit', 'tested'},
              'plan': {'text', 'context'}, 'design': {'text', 'context'},
              'experiment': {'text', 'parent', 'base'}, 'experimentResult': {'id'},
              'propose': {'id', 'digest', 'tested', 'message'},
              'createTool': {'text', 'parent', 'previous'},
              'create': {'text', 'parent'}, 'result': {'id'}, 'review': {'id', 'digest', 'benefit', 'tested'},
              'quota': set(), 'requestAllowance': {'nickname', 'note'}}
    if action == 'plan' and 'images' in body:
        fields['plan'].add('images')
        images = body['images']
        if (not isinstance(images, list) or not 1 <= len(images) <= 2
                or not str(body.get('context', '')).startswith('Contour workspace v2\n')
                or any(not isinstance(image, str) or len(image) > 1050000
                       or not re.fullmatch(r'data:image/jpeg;base64,/9j/[a-zA-Z0-9+/]+={0,2}', image)
                       for image in images)):
            raise ValueError('Choose up to two smaller images for Wizard chat.')
    if action not in fields or set(body) != fields[action] | {'action'}:
        raise ValueError('Unsupported helper action.')
    origin = os.environ.get('CONTOUR_HELPER_URL')
    invite = os.environ.get('CONTOUR_HELPER_INVITE')
    if not origin and not invite:
        origin = sponsored_origin()
    if not origin:
        if action == 'status':
            return {}
        raise ValueError('Sponsored tools are offline. Saved tools still work.')
    url = urlsplit(origin)
    if url.path not in ('', '/') or url.query or url.fragment or url.username or not url.hostname:
        raise ValueError('Use the helper origin only.')
    if url.scheme == 'https':
        transport = http.client.HTTPSConnection
    elif url.scheme == 'http' and url.hostname == '127.0.0.1':
        transport = http.client.HTTPConnection
    else:
        raise ValueError('Use HTTPS for the helper.')
    # No redirects, desktop paths, project data or provider credentials.
    invite = invite or installation_token(origin)
    workspace = action == 'plan' and str(body.get('context', '')).startswith('Contour workspace v2\n')
    conn = transport(url.hostname, url.port, timeout=5 if action == 'status' else 175 if workspace else 32)
    try:
        data = json.dumps(body, ensure_ascii=False).encode()
        limit = {'plan': 160000, 'design': 160000, 'createTool': 65536}.get(action, 4096)
        if workspace:
            limit = 2500000 if body.get('images') else 300000
        if len(data) > limit:
            raise ValueError('Helper request too long.')
        conn.request('POST', '/api/helper', data, {
            'Authorization': 'Bearer ' + invite, 'Content-Type': 'application/json'})
        response = conn.getresponse()
        result = json.loads(response.read(65536))
        if response.status != 200:
            raise ValueError('Helper declined request. ' + str(result.get('error', ''))[:160])
        return result
    except (OSError, http.client.HTTPException, json.JSONDecodeError):
        raise ValueError('The Wizard host is offline. Try again later.') from None
    finally:
        conn.close()
