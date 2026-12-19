"""The web server: standard library only, meant to sit behind a reverse proxy that runs authentik's forward auth."""

import secrets
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import auth, authentik, notify, runner, users, views

MAX_BODY = 256 * 1024
PUBLIC = {'/join', '/healthz'}  # reachable without signing in; the proxy must not ask authentik for these


class Flash:
    """One message per person, shown on the next page they load. Kept in memory: a restart only loses a notice."""

    def __init__(self):
        self.lock, self.items = threading.Lock(), {}

    def put(self, key, text, kind='ok', extra=''):
        with self.lock:
            self.items[key] = (text, kind, extra)

    def take(self, key):
        with self.lock:
            return self.items.pop(key, None)


class JoinLimit:
    """At most a few code attempts per address in ten minutes. authentik checks the code itself; this only keeps
    someone from hammering the page."""

    def __init__(self, most=10, window=600):
        self.lock, self.seen, self.most, self.window = threading.Lock(), {}, most, window

    def allow(self, address):
        now = time.time()
        with self.lock:
            recent = [t for t in self.seen.get(address, []) if now - t < self.window]
            if len(recent) >= self.most:
                self.seen[address] = recent
                return False
            self.seen[address] = recent + [now]
            if len(self.seen) > 10000:
                self.seen = {k: v for k, v in self.seen.items() if v and now - v[-1] < self.window}
            return True


def make_handler(config):
    secret = config.secret()
    flash, join_limit = Flash(), JoinLimit()

    class Handler(BaseHTTPRequestHandler):
        server_version = 'fdb-web'
        sys_version = ''

        def log_message(self, form, *args):  # no query strings or personal details in the log
            sys.stderr.write('%s %s %s\n' % (self.log_date_time_string(), self.command, self.path.split('?', 1)[0]))

        # --- plumbing ---

        def send(self, status, body='', kind='text/html; charset=utf-8', headers=None, nonce=''):
            data = body.encode('utf-8') if isinstance(body, str) else body
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('X-Frame-Options', 'DENY')
            form_targets = "'self'" + (' ' + config.authentik_url if config.authentik_url else '')
            self.send_header('Content-Security-Policy', "default-src 'none'; style-src 'nonce-" + nonce + "'; script-src 'nonce-" + nonce + "'; img-src 'self' data:; "
                             "form-action " + form_targets + "; base-uri 'none'; frame-ancestors 'none'")
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(data)

        def show(self, title, body, who=None, status=200, admin=False):
            nonce = secrets.token_urlsafe(16)
            if config.test_user:
                body = views.test_banner() + body
            self.send(status, views.page(title, body, nonce, who, admin), nonce=nonce)

        def go(self, where):
            self.send(303, '', headers={'Location': where})

        def form(self):
            length = int(self.headers.get('Content-Length') or 0)
            if length > MAX_BODY:
                raise ValueError('too large')
            raw = self.rfile.read(length).decode('utf-8', 'replace')
            return {k: v[0] for k, v in urllib.parse.parse_qs(raw, keep_blank_values=True).items()}

        def client(self):
            return str(self.headers.get('X-Real-IP') or self.client_address[0])

        def who(self):
            """The signed-in person, after checking the request really came through the proxy."""
            if not auth.proxy_ok(config, self.client_address[0], self.headers):
                self.send(403, 'Forbidden', 'text/plain; charset=utf-8')
                return None
            person = auth.from_headers(self.headers)
            if person is None and config.test_user:
                person = auth.Person('test:' + config.test_user, config.test_user, config.test_email, config.test_user,
                                     {g for g in (config.user_group, config.admin_group) if g})
            if person is None:
                self.show('Not signed in', views.message_page('Not signed in', 'This page must be opened through the sign-in proxy.'), status=401)
                return None
            if not (person.is_in(config.user_group) or (config.admin_group and config.admin_group in person.groups)):
                self.show('No access', views.message_page('No access yet', 'Your account is not in the group for this service. Ask whoever invited you.'), status=403)
                return None
            users.remember(config, person)
            return person

        def is_admin(self, person):
            return bool(config.admin_group) and config.admin_group in person.groups

        def run(self, person, action, args=None):
            data = users.load(config, person.key)
            if action in ('dashboard', 'write_ranked'):
                args = dict(args or {}, stats=users.load_stats(config))
            return runner.run(config, person.key, action, args, users.mailbox_env(data))

        # --- requests ---

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            path = urllib.parse.urlsplit(self.path).path
            if path == '/healthz':
                return self.send(200, 'ok', 'text/plain; charset=utf-8')
            if path == '/favicon.ico':
                return self.send(204, b'', 'image/x-icon')
            if path == '/join':
                if not auth.proxy_ok(config, self.client_address[0], self.headers):
                    return self.send(403, 'Forbidden', 'text/plain; charset=utf-8')
                return self.show('Join', views.join_page(auth.form_token(secret, 'join')))
            person = self.who()
            if person is None:
                return
            token = auth.form_token(secret, person.key)
            note = flash.take(person.key)
            try:
                if path == '/':
                    d = self.run(person, 'dashboard')
                    body = views.flash_box(note) + (views.dashboard(d, token, config.letters_per_batch) if d['profile'] else views.onboarding(token, d['places']))
                    return self.show('Dashboard', body, person, admin=self.is_admin(person))
                if path == '/settings':
                    d = self.run(person, 'dashboard')
                    if not d['profile']:
                        return self.go('/')
                    data = users.load(config, person.key)
                    body = views.flash_box(note) + views.settings_page(d, token, data.get('mailbox'), notify.Settings().on, data.get('notify') is not False,
                                                                       (data.get('who') or {}).get('email') or d['profile']['email'])
                    return self.show('Settings', body, person, admin=self.is_admin(person))
                if path == '/more':
                    steps = self.run(person, 'fdb_more').get('steps', [])
                    return self.show('More help', views.flash_box(note) + views.more_page(steps), person, admin=self.is_admin(person))
                if path == '/admin' and self.is_admin(person):
                    return self.show('Admin', views.flash_box(note) + self.admin_body(token), person, admin=True)
            except runner.Failed as problem:
                return self.show('Problem', views.message_page('That did not work', str(problem)), person, status=500, admin=self.is_admin(person))
            self.show('Not found', views.message_page('Not found', 'There is no page here.'), person, status=404)

        def do_POST(self):
            path = urllib.parse.urlsplit(self.path).path
            try:
                fields = self.form()
            except ValueError:
                return self.send(413, 'Too large', 'text/plain; charset=utf-8')
            if path == '/join':
                return self.join(fields)
            person = self.who()
            if person is None:
                return
            if not auth.same_site(self.headers, self.headers.get('Host')) or not secrets.compare_digest(fields.get('token', ''), auth.form_token(secret, person.key)):
                return self.show('Expired', views.message_page('Please try again', 'That form was out of date. Go back, reload the page and try again.'), person, status=400)
            try:
                where = self.act(person, path, fields)
            except runner.Failed as problem:
                flash.put(person.key, str(problem), 'bad')
                where = '/settings' if path in ('/mailbox',) else '/'
            except authentik.Problem as problem:
                flash.put(person.key, str(problem), 'bad')
                where = '/admin'
            if where is None:
                return self.show('Not found', views.message_page('Not found', 'There is nothing to do here.'), person, status=404)
            self.go(where)

        def join(self, fields):
            if not auth.proxy_ok(config, self.client_address[0], self.headers):
                return self.send(403, 'Forbidden', 'text/plain; charset=utf-8')
            if not auth.same_site(self.headers, self.headers.get('Host')) or not secrets.compare_digest(fields.get('token', ''), auth.form_token(secret, 'join')):
                return self.show('Join', views.join_page(auth.form_token(secret, 'join'), 'That form was out of date. Try again.'), status=400)
            if not join_limit.allow(self.client()):
                return self.show('Join', views.join_page(auth.form_token(secret, 'join'), 'Too many tries. Wait ten minutes.'), status=429)
            code = auth.invite_code(fields.get('code'))
            if not code:
                return self.show('Join', views.join_page(auth.form_token(secret, 'join'), 'That does not look like an invitation code. Check it and try again.'), status=400)
            if not config.authentik_url:
                return self.show('Join', views.join_page(auth.form_token(secret, 'join'), 'Joining is not set up on this server yet (FDB_WEB_AUTHENTIK_URL).'), status=503)
            self.go(authentik.enrollment_url(config, code))

        def act(self, person, path, f):
            """Do one thing and say where to go next. The tool's own checks still apply inside each call."""
            key = person.key
            if path == '/setup':
                first = not self.run(person, 'dashboard')['profile']
                args = {k: f.get(k, '').strip() for k in ('name', 'email', 'email2', 'city', 'region', 'country', 'place')}
                args['reply_only'] = 'yes' if f.get('reply_only') == 'yes' else ''
                out = self.run(person, 'fdb_setup', args)
                if first:
                    self.run(person, 'fdb_import_brokers')
                    tip = out.get('tell_the_person', '')
                    flash.put(key, 'Saved. The broker list is in. Next: write your first letters.', 'ok', '<p class="small">' + views.e(tip) + '</p>' if tip else '')
                    return '/#write'
                flash.put(key, 'Saved. ' + (str(out.get('rewritten')) + ' unsent letters were rewritten with your new details.' if out.get('rewritten') else ''))
                return '/settings'
            if path == '/brokers':
                out = self.run(person, 'fdb_import_brokers')
                flash.put(key, 'The broker list is up to date' + (': ' + str(out.get('new')) + ' new.' if out.get('new') else '.'))
                return '/#write'
            if path == '/letters':
                count = f.get('count', '5')
                if count not in ('1', '3', '5', '10', '20'):
                    count = '5'
                args = {'count': count}
                if f.get('accept') == 'yes':
                    args['accept_warning'] = 'yes'
                out = self.run(person, 'write_ranked', args)
                written = out.get('written', 0)
                names = ', '.join(views.e(l['broker']) for l in out.get('letters', []))
                flash.put(key, (str(written) + (' letter' if written == 1 else ' letters') + ' written. They are under "Ready to send".') if written
                          else 'No new letters: every broker on the list has been asked, or is left out.', 'ok', '<p class="small">' + names + '</p>' if names else '')
                return '/#send' if written else '/'
            if path == '/sent':
                out = self.run(person, 'fdb_mark_sent', {'refs': f.get('ref', '')})
                done = out.get('marked_sent') or []
                flash.put(key, ('Recorded as sent: ' + ', '.join(done) + '. The broker\'s deadline counts from today.') if done else 'Nothing was marked.')
                return '/#send'
            if path == '/reply':
                out = self.run(person, 'fdb_read_reply', {'ref': f.get('ref', ''), 'text': f.get('text', '')})
                flash.put(key, 'Reply from ' + str(out.get('broker', 'the broker')) + ' read.', 'ok', views.reply_result(out))
                return '/'
            if path == '/skip':
                self.run(person, 'fdb_skip_brokers', {'text': f.get('ref', '')})
                flash.put(key, 'Left out. That broker will not be written to.')
                return '/'
            if path == '/form/id':
                out = self.run(person, 'fdb_form_demands_id', {'ref': f.get('ref', '')})
                flash.put(key, 'Noted that their form demands ID.', 'ok', views.reply_result(out))
                return '/'
            if path == '/form/broken':
                out = self.run(person, 'fdb_form_problem', {'ref': f.get('ref', ''), 'reason': 'broken'})
                flash.put(key, 'Noted. ' + ('A follow-up email is under "Ready to send".' if out.get('answer') else 'The request is on hold until there is a way to reach them.'))
                return '/'
            if path == '/refresh':
                data = users.load(config, key)
                out = self.run(person, 'fdb_routine', {'limit': str(config.letters_per_batch), 'read_inbox': 'yes' if users.mailbox_env(data) else ''})
                chased = self.run(person, 'fdb_chase')
                parts = ['Up to date.']
                if out.get('reminders_written'):
                    parts.append(str(out['reminders_written']) + ' reminders written for late brokers.')
                if out.get('replies'):
                    parts.append(str(len(out['replies'])) + ' new replies read.')
                if out.get('letters_written'):
                    parts.append(str(out['letters_written']) + ' new letters written.')
                extra = ''.join('<p class="small">' + views.e(n) + '</p>' for n in out.get('notes', []))
                if chased.get('complaints'):
                    extra += '<p class="small"><b>You can complain about ' + str(len(chased['complaints'])) + ' brokers:</b></p><ul class="small">' + ''.join(
                        '<li>' + views.e(c['broker']) + ': ' + views.e(c['why']) + '. ' + views.e(str(c.get('regulator') or '')) + ' ' + views.e(str(c.get('how') or ''))
                        + ' Include: ' + views.e(str(c.get('include') or '')) + '</li>' for c in chased['complaints']) + '</ul>'
                flash.put(key, ' '.join(parts), 'ok', extra)
                return '/'
            if path == '/mailbox':
                data = users.load(config, key)
                if f.get('clear') == 'yes':
                    data.pop('mailbox', None)
                    users.save(config, key, data)
                    flash.put(key, 'Disconnected. The app password is gone from this server; you can also revoke it with your provider.')
                    return '/settings'
                password = ''.join(f.get('password', '').split())
                if not password:
                    flash.put(key, 'Type the app password.', 'bad')
                    return '/settings#mailbox'
                box = {'password': password, 'imap_host': f.get('imap_host', '').strip()[:200], 'user': f.get('user', '').strip()[:254]}
                runner.run(config, key, 'fdb_check_inbox', {}, users.mailbox_env({'mailbox': box}))  # proves it works before it is kept
                data['mailbox'] = box
                users.save(config, key, data)
                flash.put(key, 'Connected. Your mailbox was read just now and will be read every day.')
                return '/settings'
            if path == '/notify':
                data = users.load(config, key)
                data['notify'] = f.get('on') == 'yes'
                data.pop('notified', None)
                users.save(config, key, data)
                flash.put(key, 'Notes turned ' + ('on.' if data['notify'] else 'off.'))
                return '/settings#notify'
            if path == '/admin/invite' and self.is_admin(person):
                made = authentik.make_invite(config)
                INVITES[key] = made
                return '/admin'
            return None

        def admin_body(self, token):
            rows = []
            for key in users.everyone(config):
                data = users.load(config, key)
                try:
                    d = runner.run(config, key, 'dashboard')
                    reqs = d['requests']
                    summary = ('not set up yet' if not d['profile'] else
                               '%d sent, %d answered, %d finished, %d waiting to send, %d forms' % (
                                   sum(1 for r in reqs if r['sent']), sum(1 for r in reqs if r['responded']),
                                   sum(1 for r in reqs if r['group'] == 'finished'), len(d['unsent']), len(d['forms'])))
                except runner.Failed as problem:
                    summary = 'could not read: ' + str(problem)[:80]
                seen = data.get('last_seen')
                rows.append({'who': data.get('who') or {}, 'summary': summary, 'seen': time.strftime('%Y-%m-%d', time.localtime(seen)) if seen else ''})
            invite = INVITES.pop(key_of(self), None)
            join = (config.public_url or '') + '/join'
            return views.admin_page(rows, token, invite, bool(config.authentik_token), join)

    INVITES = {}

    def key_of(handler):
        person = auth.from_headers(handler.headers)
        return person.key if person else ''

    return Handler


def serve(config):
    server = ThreadingHTTPServer((config.bind, config.port), make_handler(config))
    if config.test_user:
        sys.stderr.write('WARNING: test mode is on. Everyone who can reach this server is signed in as %s. '
                         'Remove FDB_WEB_TEST_USER once the proxy and authentik are set up.\n' % config.test_user)
    server.daemon_threads = True
    sys.stderr.write('fdb-web listening on %s:%d, data in %s\n' % (config.bind, config.port, config.data))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
