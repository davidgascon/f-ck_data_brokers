"""Run the tool for one person in a process of its own: their FDB_HOME, their mailbox settings, nobody else's."""

import json
import os
import subprocess
import sys

from . import users

WORKER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'worker.py')

# What a signed-in person may ask the tool for through the web pages. Anything else is refused before a process starts.
ALLOWED = {'dashboard', 'write_ranked', 'fdb_setup', 'fdb_import_brokers', 'fdb_write_letters', 'fdb_mark_sent', 'fdb_read_reply', 'fdb_skip_brokers',
           'fdb_form_demands_id', 'fdb_form_problem', 'fdb_chase', 'fdb_routine', 'fdb_check_inbox', 'fdb_more', 'fdb_status', 'fdb_check_form'}

SLOW = {'fdb_import_brokers': 300, 'fdb_routine': 600, 'fdb_check_inbox': 600}


class Failed(Exception):
    """The tool said no, with a reason meant for the person."""


def run(config, person_key, action, args=None, mailbox=None):
    if action not in ALLOWED:
        raise Failed('That action is not available here.')
    env = {'FDB_HOME': str(users.home(config, person_key)), 'PATH': os.environ.get('PATH', '/usr/bin:/bin'),
           'LANG': 'C.UTF-8', 'PYTHONIOENCODING': 'utf-8', 'FDB_WEB_TOOL': str(config.tool)}
    env.update(mailbox or {})
    command = [config.python or sys.executable, '-I', WORKER, action]
    try:
        done = subprocess.run(command, input=json.dumps(args or {}).encode('utf-8'), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              env=env, cwd=str(users.folder(config, person_key)), timeout=SLOW.get(action, 120))
    except subprocess.TimeoutExpired:
        raise Failed('That took too long and was stopped. Nothing after the stop happened; try again in a minute.')
    try:
        answer = json.loads(done.stdout.decode('utf-8'))
    except ValueError:
        sys.stderr.write('worker ' + action + ' failed: ' + done.stderr.decode('utf-8', 'replace')[-2000:] + '\n')
        raise Failed('Something went wrong on the server. Ask whoever runs it to look at the log.')
    if not answer.get('ok'):
        raise Failed(answer.get('error') or 'That did not work.')
    return answer.get('result')
