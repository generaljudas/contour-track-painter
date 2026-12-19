"""Optional pilot. The editor supplies only a revocable individual invitation."""
import http.client
import json
import os
from urllib.parse import urlsplit


def request(body):
    action = body.get('action')
    fields = {'status': set(), 'idea': {'text'}, 'submit': {'settings'}, 'pins': set(),
              'invent': {'text'}, 'propose': {'tool'},
              'code': {'text', 'source'}, 'submitPanel': {'source'}}
    if action not in fields or set(body) != fields[action] | {'action'}:
        raise ValueError('Unsupported workshop action.')
    origin = os.environ.get('CONTOUR_WORKSHOP_URL')
    invite = os.environ.get('CONTOUR_WORKSHOP_INVITE')
    if not origin or not invite:
        if action == 'status':
            return {}
        raise ValueError('Workshop is offline.')
    url = urlsplit(origin)
    if url.path not in ('', '/') or url.query or url.fragment or url.username or not url.hostname:
        raise ValueError('Use the workshop origin only.')
    if url.scheme == 'https':
        transport = http.client.HTTPSConnection
    elif url.scheme == 'http' and url.hostname == '127.0.0.1':
        transport = http.client.HTTPConnection
    else:
        raise ValueError('Use HTTPS for the workshop.')
    # No redirects, desktop paths, project data or provider credentials.
    conn = transport(url.hostname, url.port, timeout=32)
    try:
        data = json.dumps(body).encode()
        if len(data) > (14000 if action in ('code', 'submitPanel') else 4096):
            raise ValueError('Workshop request too long.')
        conn.request('POST', '/api/community', data, {
            'Authorization': 'Bearer ' + invite, 'Content-Type': 'application/json'})
        response = conn.getresponse()
        result = json.loads(response.read(16384))
        if response.status != 200:
            raise ValueError('Workshop declined request. ' + str(result.get('error', ''))[:160])
        return result
    finally:
        conn.close()
