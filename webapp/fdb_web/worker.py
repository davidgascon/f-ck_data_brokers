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
            'ref': request['ref'], 'broker': broker.get('name') or request['broker'], 'state': key, 'words': words.get(request['ref'], key),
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


def places():
    from fuck_data_brokers import laws
    return [[key, value[0] if isinstance(value, (tuple, list)) else str(value)] for key, value in laws.PLACES.items()]


def act(action, args):
    if action == 'dashboard':
        out = dashboard()
        out['places'] = places()
        return out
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
