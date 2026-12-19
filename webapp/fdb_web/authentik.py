"""Invitation codes. authentik keeps them: the join page only sends the person to authentik's enrollment flow with
the code, and authentik decides whether it is good. An admin can also make a code from the admin page, when an
API token is configured (see webapp/README.md for the narrow permissions it needs)."""

import datetime
import json
import secrets
import ssl
import urllib.error
import urllib.parse
import urllib.request


class Problem(Exception):
    pass


def enrollment_url(config, code):
    return config.authentik_url + '/if/flow/' + urllib.parse.quote(config.enroll_slug, safe='') + '/?' + urllib.parse.urlencode({'itoken': code})


def call(config, method, path, body=None):
    if not config.authentik_api_url or not config.authentik_token:
        raise Problem('Making codes here needs FDB_WEB_AUTHENTIK_TOKEN. You can still make one in authentik: Directory, Invitations.')
    request = urllib.request.Request(config.authentik_api_url + path, method=method,
                                     data=None if body is None else json.dumps(body).encode('utf-8'),
                                     headers={'Authorization': 'Bearer ' + config.authentik_token, 'Accept': 'application/json',
                                              'Content-Type': 'application/json', 'User-Agent': 'fdb-web'})
    try:
        with urllib.request.urlopen(request, timeout=20, context=ssl.create_default_context()) as answer:  # nosec B310: our own authentik
            return json.loads(answer.read(1024 * 1024).decode('utf-8') or '{}')
    except urllib.error.HTTPError as problem:
        said = problem.read(2000).decode('utf-8', 'replace')
        raise Problem('authentik answered ' + str(problem.code) + ': ' + ' '.join(said.split())[:300])
    except (urllib.error.URLError, OSError, ValueError) as problem:
        raise Problem('Could not reach authentik: ' + str(problem))


def make_invite(config, hours=None):
    """A single-use code for the enrollment flow, good for `hours`. Returns the code and the link."""
    flow = call(config, 'GET', '/api/v3/flows/instances/' + urllib.parse.quote(config.enroll_slug, safe='') + '/')
    if not flow.get('pk'):
        raise Problem('authentik has no flow with the slug ' + config.enroll_slug + '.')
    expires = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=hours or config.invite_hours)
    made = call(config, 'POST', '/api/v3/stages/invitation/invitations/', {
        'name': 'fdb-' + secrets.token_hex(4), 'expires': expires.isoformat(), 'single_use': True, 'flow': flow['pk'], 'fixed_data': {}})
    if not made.get('pk'):
        raise Problem('authentik did not return the new code.')
    return {'code': made['pk'], 'expires': expires.strftime('%Y-%m-%d %H:%M UTC'), 'link': enrollment_url(config, made['pk'])}
