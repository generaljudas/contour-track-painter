"""Optional pilot. The editor supplies only a revocable individual invitation."""
import http.client
import json
import os
from urllib.parse import urlsplit


def request(body):
    action = body.get('action')
    fields = {'status': set(), 'idea': {'text', 'settings'}, 'submit': {'settings', 'benefit', 'tested'},
              'create': {'text', 'parent'}, 'result': {'id'}, 'review': {'id', 'digest', 'benefit', 'tested'},
              'quota': set(), 'requestAllowance': {'nickname', 'note'}}
    if action not in fields or set(body) != fields[action] | {'action'}:
        raise ValueError('Unsupported helper action.')
    origin = os.environ.get('CONTOUR_HELPER_URL')
    invite = os.environ.get('CONTOUR_HELPER_INVITE')
    if not origin or not invite:
        if action == 'status':
            return {}
        raise ValueError('Helper is offline.')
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
    conn = transport(url.hostname, url.port, timeout=32)
    try:
        data = json.dumps(body, ensure_ascii=False).encode()
        if len(data) > 4096:
            raise ValueError('Helper request too long.')
        conn.request('POST', '/api/helper', data, {
            'Authorization': 'Bearer ' + invite, 'Content-Type': 'application/json'})
        response = conn.getresponse()
        result = json.loads(response.read(65536))
        if response.status != 200:
            raise ValueError('Helper declined request. ' + str(result.get('error', ''))[:160])
        return result
    finally:
        conn.close()
