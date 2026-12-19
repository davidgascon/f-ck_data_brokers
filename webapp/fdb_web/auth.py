"""Who is asking. authentik signs people in; the reverse proxy passes on who they are in X-authentik-* headers.

The headers are believed only from a trusted proxy address (and, if one is set, with the shared proxy secret),
because anyone who can reach this server directly could write them by hand."""

import hashlib
import hmac
import re


class Person:
    def __init__(self, uid, username, email, name, groups):
        self.uid, self.username, self.email, self.name, self.groups = uid, username, email, name, groups
        self.key = hashlib.sha256(('authentik:' + uid).encode('utf-8')).hexdigest()[:32]  # the folder name; never the raw header

    def is_in(self, group):
        return not group or group in self.groups


def clean(value, limit=200):
    return ' '.join(str(value or '').split())[:limit]


def from_headers(headers):
    """The signed-in person, or None when the proxy sent nobody."""
    uid = clean(headers.get('X-authentik-uid'), 200)
    username = clean(headers.get('X-authentik-username'), 150)
    if not uid or not username:
        return None
    groups = {clean(group, 150) for group in str(headers.get('X-authentik-groups') or '').split('|') if clean(group)}
    return Person(uid, username, clean(headers.get('X-authentik-email'), 254), clean(headers.get('X-authentik-name'), 200), groups)


def proxy_ok(config, peer, headers):
    if not config.trusted_peer(peer):
        return False
    if config.proxy_secret:
        return hmac.compare_digest(str(headers.get('X-FDB-Proxy-Secret') or '').encode(), config.proxy_secret.encode())
    return True


def form_token(secret, who):
    """A token bound to the person (or to the join page), checked on every form that changes something."""
    return hmac.new(secret, ('form:' + who).encode('utf-8'), hashlib.sha256).hexdigest()


def same_site(headers, host):
    """Refuse a form posted from another site. Browsers say where a request came from in these headers."""
    if str(headers.get('Sec-Fetch-Site') or '').lower() == 'cross-site':
        return False
    origin = str(headers.get('Origin') or '')
    if origin and origin != 'null':
        found = re.match(r'^https?://([^/]+)$', origin)
        return bool(found) and found.group(1).lower() == str(host or '').lower()
    return True


INVITE = re.compile(r'^[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{12}$')


def invite_code(text):
    """An authentik invitation is a UUID. People may paste it with spaces or without dashes."""
    raw = re.sub(r'\s+', '', str(text or ''))
    if not INVITE.match(raw):
        return ''
    raw = raw.replace('-', '').lower()
    return '-'.join((raw[:8], raw[8:12], raw[12:16], raw[16:20], raw[20:]))
