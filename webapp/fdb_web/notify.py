"""Tell people when something is waiting for them: an email to send, a form to fill in, a reply to read.

After the daily refresh, each person with something to do gets one short email from the server's own mailbox
(FDB_WEB_NOTIFY_*), with counts and a link, never the letters or broker names. Nobody hears the same thing twice:
a note goes out when what waits has changed, or again after FDB_WEB_NOTIFY_REPEAT_DAYS if it is still waiting.
Each person can turn it off in Settings."""

import email.message
import email.utils
import hashlib
import os
import smtplib
import ssl
import time


class Settings:
    def __init__(self, env=None):
        env = os.environ if env is None else env
        self.host = env.get('FDB_WEB_NOTIFY_SMTP_HOST') or ''
        self.port = int(env.get('FDB_WEB_NOTIFY_SMTP_PORT') or 587)
        self.security = (env.get('FDB_WEB_NOTIFY_SMTP_SECURITY') or ('ssl' if self.port == 465 else 'starttls')).lower()
        self.user = env.get('FDB_WEB_NOTIFY_SMTP_USER') or ''
        self.password = env.get('FDB_WEB_NOTIFY_SMTP_PASS') or ''
        self.sender = env.get('FDB_WEB_NOTIFY_FROM') or self.user
        self.repeat_days = float(env.get('FDB_WEB_NOTIFY_REPEAT_DAYS') or 3)

    @property
    def on(self):
        return bool(self.host and self.sender)


def waiting(d):
    """What the person has to do, as counts. Empty when there is nothing."""
    unsent = d.get('unsent') or []
    found = {
        'answers': sum(1 for i in unsent if i['label'].startswith('answer-')),
        'reminders': sum(1 for i in unsent if i['label'] in ('reminder', 'final-notice')),
        'letters': sum(1 for i in unsent if i['label'] == 'request'),
        'forms': len(d.get('forms') or []),
        'to_read': len(d.get('to_read') or []),
    }
    return {k: v for k, v in found.items() if v}


def fingerprint(d):
    """Changes when what waits changes: a new answer, a new form, a new message to read."""
    parts = sorted(i['ref_label'] for i in d.get('unsent') or []) + sorted('form:' + f['ref'] for f in d.get('forms') or []) + sorted('read:' + str(x) for x in d.get('to_read') or [])
    return hashlib.sha256('\n'.join(parts).encode('utf-8')).hexdigest()[:24]


WORDS = {'answers': ('answer to a broker that wrote back', 'answers to brokers that wrote back'),
         'reminders': ('reminder for a broker past its deadline', 'reminders for brokers past their deadline'),
         'letters': ('new deletion letter', 'new deletion letters'),
         'forms': ('web form to fill in', 'web forms to fill in'),
         'to_read': ('reply to read in your mailbox', 'replies to read in your mailbox')}


def compose(settings, to, name, found, link):
    lines = ['- ' + str(n) + ' ' + WORDS[k][n != 1] for k, n in found.items()]
    message = email.message.EmailMessage()
    message['From'] = settings.sender
    message['To'] = to
    message['Subject'] = 'Data broker removal: ' + ('a broker wrote back' if found.get('answers') else 'something is ready for you')
    message['Date'] = email.utils.formatdate(localtime=True)
    message['Message-ID'] = email.utils.make_msgid(domain=settings.sender.rsplit('@', 1)[-1] if '@' in settings.sender else None)
    message['Auto-Submitted'] = 'auto-generated'
    message.set_content('Hi ' + (name.split()[0] if name else 'there') + ',\n\nWaiting for you:\n' + '\n'.join(lines) + '\n\n'
                        + ('Open the page, press each button to open the email in your mail app, and hit send:\n' + link + '\n\n' if link else '')
                        + 'Each one takes a few seconds. Brokers only have to act once they get your email.\n\n'
                        + 'To stop these notes, turn them off under Settings.\n')
    return message


def send(settings, message):
    context = ssl.create_default_context()
    if settings.security == 'ssl':
        server = smtplib.SMTP_SSL(settings.host, settings.port, timeout=60, context=context)
    else:
        server = smtplib.SMTP(settings.host, settings.port, timeout=60)
    with server:
        if settings.security != 'ssl':
            server.starttls(context=context)  # never sends a password over an unencrypted connection
        if settings.user and settings.password:
            server.login(settings.user, settings.password)
        server.send_message(message)


def due(data, mark, now=None):
    """Whether this person should hear about `mark` now."""
    now = time.time() if now is None else now
    last = data.get('notified') or {}
    if data.get('notify') is False:
        return False
    if last.get('mark') != mark:
        return True
    return now - last.get('at', 0) >= last.get('repeat_days', 3) * 86400


def maybe_notify(settings, config, key, data, d, sender=send):
    """Send one note if something waits and the person has not heard about it. Returns what happened, for the log."""
    from . import users
    if not settings.on:
        return 'notifications are not set up'
    found = waiting(d)
    if not found:
        if data.get('notified'):
            data.pop('notified')
            users.save(config, key, data)
        return 'nothing waiting'
    mark = fingerprint(d)
    if not due(data, mark):
        return 'already told'
    who = data.get('who') or {}
    to = who.get('email') or (d.get('profile') or {}).get('email')
    if not to:
        return 'no address'
    link = (config.public_url + '/') if config.public_url else ''
    sender(settings, compose(settings, to, who.get('name') or (d.get('profile') or {}).get('name', ''), found, link))
    data['notified'] = {'mark': mark, 'at': int(time.time()), 'repeat_days': settings.repeat_days}
    users.save(config, key, data)
    return 'told ' + ', '.join(str(n) + ' ' + k for k, n in found.items())
