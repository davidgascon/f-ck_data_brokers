"""Runs inside the process the web server starts for one person, with FDB_HOME set to their folder.

Input: the action name as the only argument, its arguments as JSON on stdin.
Output: {"ok": true, "result": ...} or {"ok": false, "error": "..."} as JSON on stdout. Anything the tool prints goes
to stderr, so it never mixes into the answer.

Changes go through the tool's own MCP layer (mcp_server.call_tool), so every check the tool makes for an AI
assistant applies here too. The dashboard only reads."""

import io
import json
import os
import sys


def tool_path():
    root = os.environ.get('FDB_WEB_TOOL') or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    source = os.path.join(root, 'src')
    if os.path.isfile(os.path.join(source, 'fuck_data_brokers', 'cli.py')):
        sys.path.insert(0, source)


# Where a request stands, in the four groups the web page shows.
GROUPS = {
    'draft': 'to_send', 'form': 'your_turn', 'id_wall': 'your_turn', 'form_followup': 'to_send', 'form_blocked': 'your_turn',
    'sent': 'waiting', 'acknowledged': 'responded', 'answered': 'responded', 'refused': 'responded', 'suppressed': 'responded',
    'bounced': 'problem', 'done': 'finished', 'no_record': 'finished',
}
RESPONDED = {'acknowledged', 'answered', 'refused', 'suppressed', 'done', 'no_record', 'form', 'id_wall', 'form_followup', 'form_blocked'}


def dashboard():
    from fuck_data_brokers import clock, formcheck, records, storage, tracker
    with storage.one_at_a_time():
        state = storage.load()
    profile = state.get('profile')
    words = tracker.request_states(state)
    now = clock.now()
    requests = []
    for request in state['requests'].values():
        broker = state['brokers'].get(request['broker']) or {}
        key = request['state']
        waiting = tracker.waiting_for_reply(request)
        sent_once = bool(request.get('sent_at'))
        requests.append({
            'ref': request['ref'], 'broker': broker.get('name') or request['broker'], 'key': request['broker'], 'state': key, 'words': words.get(request['ref'], key),
            'group': GROUPS.get(key, 'responded'), 'responded': key in RESPONDED and (sent_once or key not in ('form', 'id_wall')),
            'sent': clock.day(request['sent_at']) if sent_once else '', 'sent_at': request.get('sent_at') or 0,
            'due': clock.day(request['due_at']) if waiting and request.get('due_at') else '',
            'overdue': bool(waiting and request.get('due_at') and request['due_at'] < now),
            'their_ref': request.get('their_ref', ''), 'log': request.get('log', [])[-6:], 'website': broker.get('website', ''),
        })
    requests.sort(key=lambda r: (r['broker'].lower(), r['ref']))
    forms = []
    for request in state['requests'].values():
        if records.form_waiting(request):
            note, hold = formcheck.saved_check(state, request)
            forms.append({'ref': request['ref'], 'broker': (state['brokers'].get(request['broker']) or {}).get('name', request['broker']),
                          'page': formcheck.request_form(state, request), 'text': request.get('body', ''), 'note': note, 'hold': hold})
    asked = {request['broker'] for request in state['requests'].values()}
    skipped = set(state.get('skip', []))
    return {
        'profile': profile and {key: profile.get(key, '') for key in ('name', 'email', 'email2', 'city', 'region', 'country', 'place', 'reply_only')},
        'brokers_known': len(state['brokers']),
        'not_asked': sum(1 for key, broker in state['brokers'].items() if broker.get('email') and key not in asked and key not in skipped
                         and not key.startswith('app-') and not broker.get('business')),
        'requests': requests,
        'unsent': [dict(item, ref_label=item['ref'] + ('' if item['label'] == 'request' else ':' + item['label'])) for item in records.unsent(state)],
        'forms': forms,
        'to_read': list(state.get('to_read', [])),
        'needs_warning': bool(profile) and tracker.needs_letters_warning(state),
        'warning': tracker.LETTERS_WARNING,
        'mailbox_on': bool(os.environ.get('FDB_SMTP_PASS')),
    }


# --- Which brokers to write to first ------------------------------------------------------------------------------
# No list says which brokers honor requests, so the score adds up signs that one will. Registered brokers have a
# regulator watching (California's is the strictest), several registrations mean an established process, a deletion
# page or a privacy address on their own domain means less chance of a bounce, and the law of where the person lives
# binds brokers registered there. Then what happened to letters from everyone on this server: deleted or "nothing
# here" counts for a broker, refused, ID demanded or bounced counts against.

REGISTRY_POINTS = {'california registry': 40, 'texas registry': 20, 'oregon registry': 15}
HOME_REGISTRY = {'california': 'california registry', 'texas': 'texas registry', 'oregon': 'oregon registry'}
GOOD = ('done', 'no_record', 'suppressed')
BAD = ('refused', 'id_wall', 'bounced', 'form_blocked')


def domain(text):
    text = str(text or '').lower().strip()
    text = text.split('@', 1)[1] if '@' in text else text.split('//', 1)[-1]
    parts = text.split('/', 1)[0].split(':', 1)[0].split('.')
    return '.'.join(parts[-2:]) if len(parts) >= 2 else ''


def scores(state, stats=None):
    """broker key -> (score, the reasons in words). Higher is more likely to work."""
    place = (state.get('profile') or {}).get('place', '')
    groups = {}
    for key, broker in state['brokers'].items():
        groups.setdefault(broker.get('same_as') or key, []).append(broker)
    stats = stats or {}
    out = {}
    for key, members in groups.items():
        broker = state['brokers'].get(key)
        if not broker:
            continue
        sources = {m.get('source', '').split(',')[0].strip() for m in members}
        registries = sorted(s for s in sources if s in REGISTRY_POINTS)
        score, why = 0, []
        if registries:
            best = max(registries, key=REGISTRY_POINTS.get)
            score += REGISTRY_POINTS[best] + 8 * (len(registries) - 1)
            why.append('registered in ' + ', '.join(r.split()[0].capitalize() for r in registries))
        if HOME_REGISTRY.get(place) in sources:
            score += 30
            why.append('your state\'s law binds them')
        if any(m.get('delete_url') for m in members):
            score += 10
            why.append('has a deletion page')
        if broker.get('email') and domain(broker['email']) and domain(broker['email']) == domain(broker.get('website')):
            score += 10
        tally = stats.get(key) or {}
        good, bad = int(tally.get('good', 0)), int(tally.get('bad', 0))
        if good:
            score += min(30, 15 * good)
            why.append('worked for %d %s here' % (good, 'person' if good == 1 else 'people'))
        if bad:
            score -= min(60, 20 * bad)
            why.append('refused or failed for %d %s here' % (bad, 'person' if bad == 1 else 'people'))
        out[key] = (score, why)
    return out


def write_ranked(args):
    """Like fdb_write_letters, most promising brokers first."""
    from fuck_data_brokers import roster, storage, tracker
    count = int(args.get('count') or 5)
    if count not in (1, 3, 5, 10, 20):
        raise ValueError('count must be 1, 3, 5, 10 or 20')
    with storage.one_at_a_time():
        state = storage.load()
        roster.keep_current(state)
        if str(args.get('accept_warning', '')).lower() == 'yes':
            tracker.accept_letters_warning(state)
        ranked = scores(state, args.get('stats'))
        made = tracker.prepare(state, count, order={key: value[0] for key, value in ranked.items()})
        storage.save(state)
    return {'written': len(made), 'letters': [{'ref': r['ref'], 'broker': state['brokers'][r['broker']]['name'], 'why': ranked.get(r['broker'], (0, []))[1]} for r in made]}


def next_up(state, stats=None, how_many=5):
    """The brokers the next letters would go to, with why: the same order write_ranked uses."""
    from fuck_data_brokers import laws, tracker
    profile = state.get('profile') or {}
    asked = {r['broker'] for r in state['requests'].values()}
    asked |= {state['brokers'][k].get('same_as') for k in asked if k in state['brokers']} - {None}
    skipped = set(state.get('skip', []))
    ranked = scores(state, stats)
    candidates = [(key, b) for key, b in state['brokers'].items() if b.get('email') and key not in asked and key not in skipped and not b.get('same_as')
                  and tracker.app_ok(state, key, '') and tracker.business_ok(state, b, '') and profile.get('place') in b.get('only', laws.PLACES)]
    candidates.sort(key=lambda kb: (-ranked.get(kb[0], (0,))[0], kb[1]['name'].lower()))
    return [{'broker': b['name'], 'why': ranked.get(k, (0, []))[1]} for k, b in candidates[:how_many]], len(candidates)


def places():
    from fuck_data_brokers import laws
    return [[key, value[0] if isinstance(value, (tuple, list)) else str(value)] for key, value in laws.PLACES.items()]


def act(action, args):
    if action == 'dashboard':
        out = dashboard()
        out['places'] = places()
        if out['profile']:
            from fuck_data_brokers import storage
            with storage.one_at_a_time():
                state = storage.load()
            out['next_up'], out['not_asked'] = next_up(state, args.get('stats'))
        return out
    if action == 'write_ranked':
        return write_ranked(args)
    from fuck_data_brokers import mcp_server
    return mcp_server.call_tool(action, args)


def main():
    answer_to = sys.stdout
    sys.stdout = sys.stderr  # the tool's prints never reach the answer
    tool_path()
    action = sys.argv[1] if len(sys.argv) > 1 else ''
    try:
        args = json.load(io.TextIOWrapper(sys.stdin.buffer, encoding='utf-8'))
        if not isinstance(args, dict):
            raise ValueError('arguments must be an object')
        result = {'ok': True, 'result': act(action, args)}
    except Exception as problem:
        from fuck_data_brokers import errors
        known = isinstance(problem, errors.Oops)
        if not known:
            import traceback
            traceback.print_exc()
        result = {'ok': False, 'error': str(problem) if known else 'It failed: ' + type(problem).__name__ + ': ' + str(problem)[:300]}
    answer_to.write(json.dumps(result, ensure_ascii=False, default=str))
    answer_to.flush()


if __name__ == '__main__':
    main()
