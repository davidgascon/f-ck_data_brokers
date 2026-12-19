"""The web front end: who may in, forms that cannot be forged, and one person's whole round trip.

Run from the repository folder:  python -m unittest discover -s webapp/tests -t webapp"""

import http.client
import re
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.parse
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fdb_web import auth, config as settings, notify, server, users, views  # noqa: E402

PERSON = {'X-authentik-uid': 'uid-1', 'X-authentik-username': 'avery', 'X-authentik-name': 'Avery Example',
          'X-authentik-email': 'avery@example.com', 'X-authentik-groups': 'fdb-users'}


class Running:
    def __init__(self, **env):
        self.folder = tempfile.mkdtemp()
        base = {'FDB_WEB_DATA': self.folder + '/data', 'FDB_WEB_AUTHENTIK_URL': 'https://auth.example.com'}
        base.update(env)
        self.config = settings.Config(base)
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.make_handler(self.config))
        self.httpd.daemon_threads = True
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def ask(self, method, path, headers=None, form=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.httpd.server_address[1], timeout=120)
        body = urllib.parse.urlencode(form) if form is not None else None
        sent = dict(headers or {})
        if body is not None:
            sent['Content-Type'] = 'application/x-www-form-urlencoded'
        connection.request(method, path, body, sent)
        answer = connection.getresponse()
        return answer.status, dict(answer.getheaders()), answer.read().decode('utf-8')

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        shutil.rmtree(self.folder, ignore_errors=True)


def token_in(page):
    return re.search(r'name="token" value="([0-9a-f]{64})"', page).group(1)


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.web = Running()

    def tearDown(self):
        self.web.stop()

    def test_health_needs_nothing(self):
        self.assertEqual(self.web.ask('GET', '/healthz')[0], 200)

    def test_no_headers_means_not_signed_in(self):
        self.assertEqual(self.web.ask('GET', '/')[0], 401)

    def test_someone_outside_the_group_is_kept_out_and_gets_no_folder(self):
        status, _, _ = self.web.ask('GET', '/', dict(PERSON, **{'X-authentik-groups': 'family'}))
        self.assertEqual(status, 403)
        self.assertFalse((self.web.config.data / 'users').exists() and any((self.web.config.data / 'users').iterdir()))

    def test_admin_page_is_only_for_admins(self):
        self.assertEqual(self.web.ask('GET', '/admin', PERSON)[0], 404)
        self.assertEqual(self.web.ask('GET', '/admin', dict(PERSON, **{'X-authentik-groups': 'fdb-users|fdb-admins'}))[0], 200)

    def test_pages_carry_a_strict_content_policy(self):
        _, headers, page = self.web.ask('GET', '/join')
        policy = headers['Content-Security-Policy']
        self.assertIn("default-src 'none'", policy)
        nonce = re.search(r"script-src 'nonce-([^']+)'", policy).group(1)
        self.assertIn('<script nonce="' + nonce + '">', page)
        self.assertNotIn('style="', page)

    def test_a_form_without_its_token_or_from_another_site_changes_nothing(self):
        page = self.web.ask('GET', '/', PERSON)[2]
        good = token_in(page)
        self.assertEqual(self.web.ask('POST', '/sent', PERSON, {'token': 'x' * 64, 'ref': 'req-00000000'})[0], 400)
        self.assertEqual(self.web.ask('POST', '/sent', dict(PERSON, **{'Sec-Fetch-Site': 'cross-site'}), {'token': good, 'ref': 'req-00000000'})[0], 400)
        self.assertEqual(self.web.ask('POST', '/sent', dict(PERSON, Origin='https://elsewhere.example'), {'token': good, 'ref': 'req-00000000'})[0], 400)

    def test_one_persons_token_does_not_work_for_another(self):
        theirs = token_in(self.web.ask('GET', '/', PERSON)[2])
        other = dict(PERSON, **{'X-authentik-uid': 'uid-2', 'X-authentik-username': 'blake'})
        self.assertEqual(self.web.ask('POST', '/sent', other, {'token': theirs, 'ref': 'req-00000000'})[0], 400)

    def test_join_sends_a_good_code_to_authentik_and_refuses_a_bad_one(self):
        token = token_in(self.web.ask('GET', '/join')[2])
        status, headers, _ = self.web.ask('POST', '/join', {}, {'token': token, 'code': ' 0F8FAD5B D9CB469F A16570867728950E '})
        self.assertEqual(status, 303)
        self.assertEqual(headers['Location'], 'https://auth.example.com/if/flow/fdb-enrollment/?itoken=0f8fad5b-d9cb-469f-a165-70867728950e')
        self.assertEqual(self.web.ask('POST', '/join', {}, {'token': token, 'code': '../admin'})[0], 400)
        self.assertEqual(self.web.ask('POST', '/join', {}, {'token': 'nope', 'code': '0f8fad5b-d9cb-469f-a165-70867728950e'})[0], 400)


class GroupTests(unittest.TestCase):
    def test_a_blank_admin_group_lets_nobody_extra_in(self):
        web = Running(FDB_WEB_ADMIN_GROUP='')
        try:
            self.assertEqual(web.ask('GET', '/', dict(PERSON, **{'X-authentik-groups': 'family'}))[0], 403)
            self.assertEqual(web.ask('GET', '/admin', PERSON)[0], 404)
        finally:
            web.stop()


class TestModeTests(unittest.TestCase):
    def test_test_mode_signs_in_one_person_and_says_so(self):
        web = Running(FDB_WEB_TEST_USER='david')
        try:
            status, _, page = web.ask('GET', '/')
            self.assertEqual(status, 200)
            self.assertIn('Test mode.', page)
            self.assertEqual(web.ask('GET', '/admin')[0], 200)
        finally:
            web.stop()

    def test_test_mode_still_refuses_untrusted_addresses(self):
        web = Running(FDB_WEB_TEST_USER='david', FDB_WEB_TRUSTED_PROXIES='203.0.113.7')
        try:
            self.assertEqual(web.ask('GET', '/')[0], 403)
        finally:
            web.stop()

    def test_without_test_mode_nobody_is_signed_in(self):
        web = Running()
        try:
            self.assertEqual(web.ask('GET', '/')[0], 401)
        finally:
            web.stop()


class ProxyTests(unittest.TestCase):
    def test_headers_from_an_untrusted_address_are_refused(self):
        web = Running(FDB_WEB_TRUSTED_PROXIES='203.0.113.7')
        try:
            self.assertEqual(web.ask('GET', '/', PERSON)[0], 403)
            self.assertEqual(web.ask('GET', '/join')[0], 403)
        finally:
            web.stop()

    def test_a_proxy_secret_must_match(self):
        web = Running(FDB_WEB_PROXY_SECRET='made-up-shared-value')
        try:
            self.assertEqual(web.ask('GET', '/', PERSON)[0], 403)
            self.assertEqual(web.ask('GET', '/', dict(PERSON, **{'X-FDB-Proxy-Secret': 'made-up-shared-value'}))[0], 200)
        finally:
            web.stop()


class RoundTripTests(unittest.TestCase):
    """Setup, letters, the send buttons, "I sent it", and a pasted reply, through the real tool."""

    def test_one_person_from_nothing_to_a_read_reply(self):
        web = Running()
        try:
            page = web.ask('GET', '/', PERSON)[2]
            self.assertIn('Your details', page)
            token = token_in(page)
            status, headers, _ = web.ask('POST', '/setup', PERSON, {'token': token, 'name': 'Avery Example', 'email': 'avery@example.com', 'place': 'california'})
            self.assertEqual(status, 303, 'setup')
            page = web.ask('GET', '/', PERSON)[2]
            self.assertIn('brokers on the list', page)
            self.assertIn('<select id="count" name="count"', page)
            self.assertIn('Next in line', page)
            self.assertEqual(web.ask('POST', '/letters', PERSON, {'token': token, 'accept': 'yes', 'count': '20'})[0], 303)
            page = web.ask('GET', '/', PERSON)[2]
            self.assertIn('Ready to send (20)', page)
            self.assertIn('registered in California', page.split('Next in line')[1][:3000])
            self.assertIn('href="mailto:', page)
            self.assertIn('https://mail.google.com/mail/?view=cm', page)
            ref = re.search(r'name="ref" value="(req-[0-9a-f]+)"', page).group(1)
            web.ask('POST', '/sent', PERSON, {'token': token, 'ref': ref})
            page = web.ask('GET', '/', PERSON)[2]
            self.assertIn('Recorded as sent: ' + ref, page)
            self.assertIn('Ready to send (19)', page)
            web.ask('POST', '/letters', PERSON, {'token': token, 'count': '3'})
            self.assertIn('Ready to send (22)', web.ask('GET', '/', PERSON)[2])
            web.ask('POST', '/letters', PERSON, {'token': token, 'count': '7'})
            self.assertIn('Ready to send (27)', web.ask('GET', '/', PERSON)[2], 'a count not offered becomes 5')
            web.ask('POST', '/reply', PERSON, {'token': token, 'ref': ref, 'text': 'We have received your request and will respond within 45 days.'})
            page = web.ask('GET', '/', PERSON)[2]
            self.assertIn('read.', page)
            self.assertIn('They answered (1)', page)
            other = dict(PERSON, **{'X-authentik-uid': 'uid-2', 'X-authentik-username': 'blake'})
            self.assertIn('Your details', web.ask('GET', '/', other)[2], 'a second person starts from nothing')
        finally:
            web.stop()


class NotifyTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.config = settings.Config({'FDB_WEB_DATA': self.folder, 'FDB_WEB_PUBLIC_URL': 'https://fdb.example.com'})
        self.tell = notify.Settings({'FDB_WEB_NOTIFY_SMTP_HOST': 'smtp.example.com', 'FDB_WEB_NOTIFY_FROM': 'notes@example.com'})
        self.sent = []
        self.key = 'a' * 32
        users.save(self.config, self.key, {'who': {'email': 'avery@example.com', 'name': 'Avery Example'}})

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def board(self, *labels, forms=0):
        return {'profile': {'email': 'avery@example.com', 'name': 'Avery Example'}, 'to_read': [],
                'unsent': [{'ref_label': 'req-%d:%s' % (n, label), 'label': label} for n, label in enumerate(labels)],
                'forms': [{'ref': 'req-f%d' % n} for n in range(forms)]}

    def notify(self, d):
        return notify.maybe_notify(self.tell, self.config, self.key, users.load(self.config, self.key), d, lambda s, m: self.sent.append(m))

    def test_one_note_for_the_same_things_and_a_new_one_when_they_change(self):
        self.assertIn('told', self.notify(self.board('request', 'request')))
        self.assertEqual(self.notify(self.board('request', 'request')), 'already told')
        self.assertIn('told', self.notify(self.board('request', 'request', 'answer-wait', forms=1)))
        self.assertEqual(len(self.sent), 2)
        note = self.sent[-1]
        self.assertEqual(note['To'], 'avery@example.com')
        self.assertIn('a broker wrote back', note['Subject'])
        text = note.get_content()
        self.assertIn('1 answer to a broker that wrote back', text)
        self.assertIn('2 new deletion letters', text)
        self.assertIn('1 web form to fill in', text)
        self.assertIn('https://fdb.example.com/', text)

    def test_nothing_waiting_means_no_note_and_turned_off_means_none(self):
        self.assertEqual(self.notify(self.board()), 'nothing waiting')
        users.save(self.config, self.key, dict(users.load(self.config, self.key), notify=False))
        self.assertEqual(self.notify(self.board('request')), 'already told')
        self.assertEqual(self.sent, [])

    def test_a_note_repeats_after_the_quiet_days(self):
        data = {'notified': {'mark': 'm', 'at': 1000, 'repeat_days': 3}}
        self.assertFalse(notify.due(data, 'm', now=1000 + 2 * 86400))
        self.assertTrue(notify.due(data, 'm', now=1000 + 3 * 86400))
        self.assertTrue(notify.due(data, 'other', now=1001))


class RankTests(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / 'src'))
        from fdb_web import worker
        self.worker = worker
        self.state = {'profile': {'place': 'us_other'}, 'requests': {}, 'brokers': {
            'ca-1': {'name': 'Alpha', 'email': 'privacy@alpha.example', 'website': 'https://alpha.example', 'source': 'california registry'},
            'tx-1': {'name': 'Alpha', 'email': 'privacy@alpha.example', 'website': '', 'source': 'texas registry', 'same_as': 'ca-1'},
            'or-1': {'name': 'Bravo', 'email': 'help@other.example', 'website': 'https://bravo.example', 'source': 'oregon registry'},
            'more-1': {'name': 'Charlie', 'email': 'c@charlie.example', 'website': 'https://charlie.example', 'source': 'reported, with evidence'}}}

    def test_registered_brokers_come_first_and_several_registries_count(self):
        ranked = self.worker.scores(self.state)
        self.assertGreater(ranked['ca-1'][0], ranked['or-1'][0])
        self.assertGreater(ranked['or-1'][0], ranked['more-1'][0])
        self.assertIn('registered in California, Texas', ranked['ca-1'][1])

    def test_the_law_where_you_live_and_what_happened_here_move_a_broker(self):
        self.state['profile']['place'] = 'oregon'
        stats = {'ca-1': {'good': 0, 'bad': 3}, 'more-1': {'good': 2, 'bad': 0}}
        ranked = self.worker.scores(self.state, stats)
        self.assertGreater(ranked['or-1'][0], ranked['ca-1'][0])
        self.assertIn('worked for 2 people here', ranked['more-1'][1])

    def test_tally_counts_people_not_letters(self):
        boards = [{'requests': [{'key': 'ca-1', 'state': 'done'}, {'key': 'ca-1', 'state': 'done'}, {'key': 'or-1', 'state': 'refused'}]},
                  {'requests': [{'key': 'ca-1', 'state': 'bounced'}, {'key': 'more-1', 'state': 'sent'}]}]
        self.assertEqual(users.tally(boards), {'ca-1': {'good': 1, 'bad': 1}, 'or-1': {'good': 0, 'bad': 1}})


class PieceTests(unittest.TestCase):
    def test_mail_links_keep_line_breaks_and_odd_characters(self):
        links = views.mail_links('privacy@broker.example', 'Delete me & mine [req-1]', 'Hello,\nLine two?')
        self.assertTrue(links['mailto'].startswith('mailto:privacy@broker.example?subject=Delete%20me%20%26%20mine%20%5Breq-1%5D&body='))
        self.assertIn('Hello%2C%0D%0ALine%20two%3F', links['mailto'])
        self.assertIn('&su=Delete%20me%20%26', links['gmail'])

    def test_a_broker_name_cannot_inject_markup(self):
        item = {'ref': 'req-1', 'ref_label': 'req-1', 'label': 'request', 'to': 'a@b.example', 'subject': 's', 'body': 'b', 'broker': '<script>x</script>'}
        card = views.mail_card(item, 'avery@example.com', 't')
        self.assertNotIn('<script>x', card)
        self.assertIn('&lt;script&gt;', card)

    def test_invite_codes_are_tidied_or_refused(self):
        self.assertEqual(auth.invite_code('0F8FAD5BD9CB469FA16570867728950E'), '0f8fad5b-d9cb-469f-a165-70867728950e')
        self.assertEqual(auth.invite_code('0f8fad5b-d9cb-469f-a165-70867728950e/../x'), '')

    def test_the_webmail_button_follows_the_address(self):
        self.assertEqual(views.webmail_for('someone@gmail.com'), 'gmail')
        self.assertEqual(views.webmail_for('avery@hotmail.com'), 'outlook')
        self.assertEqual(views.webmail_for('avery@example.com'), '')


if __name__ == '__main__':
    unittest.main()
