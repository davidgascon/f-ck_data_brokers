"""python -m fdb_web serve                run the web server
python -m fdb_web refresh-all          the daily routine for everyone: new brokers, next letters, reminders, mailbox replies,
                                       then a note to each person who has something waiting
python -m fdb_web notify-test ADDRESS  send one sample note, to check the FDB_WEB_NOTIFY_* settings
python -m fdb_web daily                refresh-all every day at FDB_WEB_REFRESH_AT (default 07:13, local time; set TZ),
                                       for containers and other places without cron or a systemd timer"""

import datetime
import random
import sys
import time

from . import config as settings, notify, runner, users


def refresh_all(config):
    failed = 0
    tell = notify.Settings()
    boards = []
    for key in users.everyone(config):
        data = users.load(config, key)
        mailbox = users.mailbox_env(data)
        try:
            if not runner.run(config, key, 'dashboard').get('profile'):
                continue
            out = runner.run(config, key, 'fdb_routine', {'limit': str(config.letters_per_batch), 'read_inbox': 'yes' if mailbox else ''}, mailbox)
            sys.stdout.write('%s: %d letters, %d reminders, %d waiting to send\n' % (key[:8], out.get('letters_written', 0), out.get('reminders_written', 0), out.get('waiting_to_send', 0)))
            board = runner.run(config, key, 'dashboard', {'stats': users.load_stats(config)})
            boards.append(board)
            told = notify.maybe_notify(tell, config, key, users.load(config, key), board)
            sys.stdout.write('%s: %s\n' % (key[:8], told))
        except runner.Failed as problem:
            failed += 1
            sys.stderr.write('%s: %s\n' % (key[:8], problem))
        except (OSError, notify.smtplib.SMTPException) as problem:
            failed += 1
            sys.stderr.write('%s: the note could not be sent: %s\n' % (key[:8], problem))
    if boards:
        users.save_stats(config, users.tally(boards))  # which brokers worked for people here, to write to those first
    return 1 if failed else 0


def next_run(at, now):
    """The next time of day `at` ("HH:MM") after `now`, a naive local datetime."""
    hour, minute = (int(part) for part in at.split(':', 1))
    when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return when if when > now else when + datetime.timedelta(days=1)


def daily(config, at):
    next_run(at, datetime.datetime.now())  # a bad FDB_WEB_REFRESH_AT fails here, at start, not a day later
    sys.stdout.write('fdb-web daily: running refresh-all every day at %s (%s)\n' % (at, time.tzname[0]))
    sys.stdout.flush()
    while True:
        when = next_run(at, datetime.datetime.now()) + datetime.timedelta(seconds=random.randint(0, 600))
        while datetime.datetime.now() < when:
            time.sleep(min(300, max(1, (when - datetime.datetime.now()).total_seconds())))
        try:
            refresh_all(config)
        except Exception as problem:  # one bad morning must not stop the next one
            sys.stderr.write('refresh-all failed: %s\n' % problem)
        sys.stdout.flush()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    config = settings.Config()
    command = argv[0] if argv else 'serve'
    if command == 'serve':
        from . import server
        server.serve(config)
        return 0
    if command == 'refresh-all':
        return refresh_all(config)
    if command == 'daily':
        import os
        return daily(config, os.environ.get('FDB_WEB_REFRESH_AT') or '07:13')
    if command == 'notify-test' and len(argv) == 2:
        tell = notify.Settings()
        if not tell.on:
            sys.stderr.write('Set FDB_WEB_NOTIFY_SMTP_HOST and FDB_WEB_NOTIFY_FROM first.\n')
            return 1
        link = (config.public_url + '/') if config.public_url else ''
        notify.send(tell, notify.compose(tell, argv[1], '', {'letters': 3, 'answers': 1}, link))
        sys.stdout.write('Sent a sample note to ' + argv[1] + '\n')
        return 0
    sys.stderr.write(__doc__ + '\n')
    return 2


if __name__ == '__main__':
    sys.exit(main())
