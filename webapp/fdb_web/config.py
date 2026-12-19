"""Settings, all from environment variables, so a systemd EnvironmentFile holds the whole configuration."""

import ipaddress
import os
import secrets
from pathlib import Path

WEBAPP = Path(__file__).resolve().parent.parent
REPOSITORY = WEBAPP.parent


class Config:
    def __init__(self, env=None):
        env = os.environ if env is None else env
        self.data = Path(env.get('FDB_WEB_DATA') or '/var/lib/fdb-web').resolve()
        self.bind = env.get('FDB_WEB_BIND') or '127.0.0.1'
        self.port = int(env.get('FDB_WEB_PORT') or 8088)
        # Only these addresses may talk to the server: the reverse proxy that runs authentik's forward auth.
        # Anyone else could simply make up the X-authentik-* headers.
        self.trusted = []
        for item in (env.get('FDB_WEB_TRUSTED_PROXIES') or '127.0.0.1,::1').split(','):
            if item.strip():
                try:
                    self.trusted.append(ipaddress.ip_network(item.strip(), strict=False))
                except ValueError:
                    raise SystemExit('FDB_WEB_TRUSTED_PROXIES: "' + item.strip() + '" is not an IP address or subnet. '
                                     'Put the address of your reverse proxy there.')
        self.proxy_secret = env.get('FDB_WEB_PROXY_SECRET') or ''
        self.authentik_url = (env.get('FDB_WEB_AUTHENTIK_URL') or '').rstrip('/')
        self.authentik_api_url = (env.get('FDB_WEB_AUTHENTIK_API_URL') or self.authentik_url).rstrip('/')
        self.authentik_token = env.get('FDB_WEB_AUTHENTIK_TOKEN') or ''
        self.enroll_slug = env.get('FDB_WEB_ENROLL_SLUG') or 'fdb-enrollment'
        self.invite_hours = int(env.get('FDB_WEB_INVITE_HOURS') or 72)
        self.user_group = env.get('FDB_WEB_USER_GROUP', 'fdb-users')
        self.admin_group = env.get('FDB_WEB_ADMIN_GROUP', 'fdb-admins')
        self.public_url = (env.get('FDB_WEB_PUBLIC_URL') or '').rstrip('/')
        self.tool = Path(env.get('FDB_WEB_TOOL') or REPOSITORY).resolve()
        self.python = env.get('FDB_WEB_PYTHON') or ''
        self.secret_file = Path(env.get('FDB_WEB_SECRET_FILE') or self.data / 'secret.key')
        self.letters_per_batch = int(env.get('FDB_WEB_BATCH') or 20)
        # Test mode, for trying it before the proxy is set up: every request with no sign-in headers counts as
        # this one person, admin included. Only requests from FDB_WEB_TRUSTED_PROXIES still get in. Never leave it on.
        self.test_user = ' '.join(str(env.get('FDB_WEB_TEST_USER') or '').split())[:60]
        self.test_email = (env.get('FDB_WEB_TEST_EMAIL') or '').strip()[:254]

    def trusted_peer(self, address):
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            return False
        if getattr(ip, 'ipv4_mapped', None):
            ip = ip.ipv4_mapped
        return any(ip in network for network in self.trusted)

    def secret(self):
        """A random key kept beside the data, made on first start. It signs the form tokens."""
        self.data.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            return self.secret_file.read_bytes()
        except FileNotFoundError:
            key = secrets.token_bytes(32)
            descriptor = os.open(str(self.secret_file), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, 'wb') as out:
                out.write(key)
            return key
