"""One private folder per person: `home` is their FDB_HOME for the tool, `web.json` what the web front end keeps."""

import json
import os
import tempfile
import time


def folder(config, person_key):
    base = config.data / 'users'
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(str(config.data), 0o700)
    path = base / person_key
    path.mkdir(mode=0o700, exist_ok=True)
    (path / 'home').mkdir(mode=0o700, exist_ok=True)
    return path


def home(config, person_key):
    return folder(config, person_key) / 'home'


def load(config, person_key):
    try:
        data = json.loads((folder(config, person_key) / 'web.json').read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def save(config, person_key, data):
    target = folder(config, person_key) / 'web.json'
    descriptor, temporary = tempfile.mkstemp(dir=str(target.parent))
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as out:
            json.dump(data, out, indent=1, ensure_ascii=False)
        os.chmod(temporary, 0o600)
        os.replace(temporary, str(target))
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def remember(config, person):
    """Note who this folder belongs to, for the admin page. Updated when authentik's details change."""
    data = load(config, person.key)
    seen = {'username': person.username, 'email': person.email, 'name': person.name}
    if data.get('who') != seen or time.time() - data.get('last_seen', 0) > 3600:
        data.update(who=seen, last_seen=int(time.time()))
        save(config, person.key, data)
    return data


def everyone(config):
    base = config.data / 'users'
    if not base.is_dir():
        return []
    return sorted(entry.name for entry in base.iterdir() if entry.is_dir() and len(entry.name) == 32)


def mailbox_env(data):
    """Environment for the tool to read the person's mailbox, when they connected one. Never for sending:
    letters always go out from the person's own mail app, when they press send."""
    box = data.get('mailbox') or {}
    if not box.get('password'):
        return {}
    env = {'FDB_SMTP_PASS': box['password']}
    if box.get('imap_host'):
        env['FDB_IMAP_HOST'] = box['imap_host']
    if box.get('user'):
        env['FDB_IMAP_USER'] = box['user']
    return env
