"""The HTML. Plain strings, every value escaped with e(), one small script for the copy buttons."""

import html
import urllib.parse

e = html.escape

STYLE = '''
:root{--bg:#f6f7f5;--card:#fff;--ink:#1d2321;--soft:#5d6863;--line:#dde3df;--accent:#2f6f4f;--accent-ink:#fff;--warn:#9a5b00;--bad:#a1302c;--good:#2f6f4f;--chip:#eef3f0}
@media (prefers-color-scheme:dark){:root{--bg:#121614;--card:#1b201e;--ink:#e6ebe8;--soft:#9aa6a0;--line:#2c3430;--accent:#5fb489;--accent-ink:#0d1210;--warn:#e0a548;--bad:#e2726c;--good:#5fb489;--chip:#232b27}}
*{box-sizing:border-box}[hidden]{display:none!important}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--accent)}header{background:var(--card);border-bottom:1px solid var(--line)}
.bar{max-width:980px;margin:0 auto;padding:.7rem 1rem;display:flex;gap:1rem;align-items:center;flex-wrap:wrap}
.brand{font-weight:700;margin-right:auto}.bar nav{display:flex;gap:.9rem;flex-wrap:wrap;font-size:.95rem}
main{max-width:980px;margin:0 auto;padding:1rem}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:1rem 1.1rem;margin:0 0 1rem}
h1{font-size:1.4rem;margin:.2rem 0 1rem}h2{font-size:1.1rem;margin:0 0 .6rem}h3{font-size:1rem;margin:0}
.soft{color:var(--soft)}.small{font-size:.88rem}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:.7rem;margin-bottom:1rem}
.tile{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:.8rem}
.tile b{display:block;font-size:1.6rem;line-height:1.1}
.steps{margin:0;padding-left:1.2rem}.steps li{margin:.45rem 0}
.btn,button{display:inline-block;border:1px solid var(--accent);background:var(--accent);color:var(--accent-ink);border-radius:8px;padding:.45rem .8rem;font:inherit;font-size:.92rem;text-decoration:none;cursor:pointer;line-height:1.3}
.btn.alt,button.alt{background:transparent;color:var(--accent)}button.danger{background:transparent;border-color:var(--bad);color:var(--bad)}
.row{display:flex;gap:.5rem;flex-wrap:wrap;align-items:center;margin:.5rem 0}
.mail{border-top:1px solid var(--line);padding:.9rem 0}.mail:first-of-type{border-top:0;padding-top:0}
.chip{display:inline-block;background:var(--chip);border-radius:999px;padding:.05rem .55rem;font-size:.8rem;color:var(--soft)}
.chip.late{color:var(--bad)}.chip.ok{color:var(--good)}
pre{white-space:pre-wrap;word-break:break-word;background:var(--chip);padding:.7rem;border-radius:8px;font-size:.85rem;max-height:20rem;overflow:auto}
details summary{cursor:pointer;font-weight:600}
table{width:100%;border-collapse:collapse;font-size:.92rem}td,th{text-align:left;padding:.45rem .35rem;border-top:1px solid var(--line);vertical-align:top}
label{display:block;margin:.6rem 0 .2rem;font-weight:600;font-size:.92rem}
input[type=text],input[type=email],input[type=password],select,textarea{width:100%;padding:.5rem;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink);font:inherit}
textarea{min-height:9rem}.check{display:flex;gap:.5rem;align-items:flex-start;font-weight:400}.check input{margin-top:.3rem}
.flash{border-left:4px solid var(--accent)}.flash.bad{border-left-color:var(--bad)}.warn{color:var(--warn)}
form.inline{display:inline}.asksent{border:2px solid var(--accent);border-radius:10px;padding:.7rem .8rem;margin:.6rem 0;background:var(--chip)}select.narrow{width:auto;min-width:5rem}.m0{margin:0}
'''

SCRIPT = '''
document.addEventListener("click",function(ev){var b=ev.target.closest("[data-copy]");if(!b)return;var v=b.getAttribute("data-copy");
function done(t){var o=b.textContent;b.textContent=t;setTimeout(function(){b.textContent=o},1500)}
function old(){var t=document.createElement("textarea");t.value=v;t.style.position="fixed";t.style.opacity="0";document.body.appendChild(t);t.select();
var ok=false;try{ok=document.execCommand("copy")}catch(x){}document.body.removeChild(t);done(ok?"Copied":"Select it by hand")}
if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(v).then(function(){done("Copied")},old)}else{old()}});
document.addEventListener("click",function(ev){var a=ev.target.closest("[data-mailopen]");if(a){var card=a.closest(".mail");if(!card)return;
var ask=card.querySelector(".asksent"),row=card.querySelector(".sentrow");if(ask){ask.hidden=false;if(row)row.hidden=true}return}
var n=ev.target.closest("[data-notyet]");if(n){var c=n.closest(".mail");c.querySelector(".asksent").hidden=true;var r=c.querySelector(".sentrow");if(r)r.hidden=false}});
document.addEventListener("submit",function(ev){var m=ev.target.getAttribute("data-confirm");if(m&&!confirm(m))ev.preventDefault()});
'''

LABELS = {'request': 'First letter', 'reminder': 'Reminder', 'final-notice': 'Final notice'}


def label_words(label):
    if label in LABELS:
        return LABELS[label]
    if label.startswith('answer-'):
        return 'Answer to their reply'
    return label.replace('-', ' ').replace('_', ' ').capitalize()


def page(title, body, nonce, who=None, admin=False, token=''):
    nav = ''
    if who:
        nav = ('<nav><a href="/">Dashboard</a><a href="/settings">Settings</a><a href="/more">More help</a>'
               + ('<a href="/admin">Admin</a>' if admin else '') + '<a href="/outpost.goauthentik.io/sign_out">Sign out</a></nav>')
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="referrer" content="no-referrer"><title>' + e(title) + ' · Data broker removal</title>'
            '<style nonce="' + nonce + '">' + STYLE + '</style></head><body><header><div class="bar"><span class="brand">Data broker removal</span>'
            + (('<span class="soft small">' + e(who.name or who.username) + '</span>') if who else '') + nav + '</div></header><main>'
            + body + '</main><script nonce="' + nonce + '">' + SCRIPT + '</script></body></html>')


def hidden(token):
    return '<input type="hidden" name="token" value="' + e(token) + '">'


def post_button(action, token, text, fields=None, kind='', confirm=''):
    inputs = ''.join('<input type="hidden" name="' + e(k) + '" value="' + e(v) + '">' for k, v in (fields or {}).items())
    return ('<form class="inline" method="post" action="' + e(action) + '"' + (' data-confirm="' + e(confirm) + '"' if confirm else '') + '>'
            + hidden(token) + inputs + '<button' + (' class="' + kind + '"' if kind else '') + '>' + e(text) + '</button></form>')


def flash_box(flash):
    if not flash:
        return ''
    text, kind, extra = flash
    return '<div class="card flash' + (' bad' if kind == 'bad' else '') + '"><p class="m0">' + e(text) + '</p>' + (extra or '') + '</div>'


# --- Links that open a ready email --------------------------------------------------------------------------------

def mail_links(to, subject, body):
    crlf = body.replace('\r\n', '\n').replace('\n', '\r\n')
    q = lambda text: urllib.parse.quote(text, safe='')
    return {
        'mailto': 'mailto:' + q(to).replace('%40', '@') + '?subject=' + q(subject) + '&body=' + q(crlf),
        'gmail': 'https://mail.google.com/mail/?view=cm&fs=1&to=' + q(to) + '&su=' + q(subject) + '&body=' + q(body),
        'outlook': 'https://outlook.live.com/mail/0/deeplink/compose?to=' + q(to) + '&subject=' + q(subject) + '&body=' + q(body),
        'office': 'https://outlook.office.com/mail/deeplink/compose?to=' + q(to) + '&subject=' + q(subject) + '&body=' + q(body),
        'yahoo': 'https://compose.mail.yahoo.com/?to=' + q(to) + '&subject=' + q(subject) + '&body=' + q(body),
    }


def webmail_for(email):
    domain = email.rsplit('@', 1)[-1].lower() if '@' in email else ''
    if domain in ('gmail.com', 'googlemail.com'):
        return 'gmail'
    if domain in ('outlook.com', 'hotmail.com', 'live.com', 'msn.com') or domain.startswith(('outlook.', 'hotmail.', 'live.')):
        return 'outlook'
    if domain.startswith(('yahoo.', 'ymail.')) or domain in ('aol.com', 'rocketmail.com'):
        return 'yahoo'
    return ''


WEBMAIL_NAMES = {'gmail': 'Gmail', 'outlook': 'Outlook.com', 'office': 'Outlook (work)', 'yahoo': 'Yahoo Mail'}


def mail_card(item, email, token):
    links = mail_links(item['to'], item['subject'], item['body'])
    mine = webmail_for(email)
    buttons = ['<a class="btn" data-mailopen href="' + e(links['mailto']) + '">Open in my mail app</a>']
    for key in ([mine] if mine else []) + [k for k in ('gmail', 'outlook', 'office') if k != mine]:
        buttons.append('<a class="btn' + ('' if key == mine else ' alt') + '" data-mailopen href="' + e(links[key]) + '" target="_blank" rel="noopener noreferrer">'
                       + e(WEBMAIL_NAMES[key]) + '</a>')
    return ('<div class="mail"><h3>' + e(item['broker']) + ' <span class="chip">' + e(label_words(item['label'])) + '</span></h3>'
            '<div class="small soft">To ' + e(item['to']) + ' · ' + e(item['subject']) + '</div>'
            '<div class="row">' + ''.join(buttons) + '</div>'
            '<details><summary class="small">Show the email, or copy it by hand</summary>'
            '<div class="row"><button type="button" class="alt" data-copy="' + e(item['to']) + '">Copy address</button>'
            '<button type="button" class="alt" data-copy="' + e(item['subject']) + '">Copy subject</button>'
            '<button type="button" class="alt" data-copy="' + e(item['body']) + '">Copy text</button></div><pre>' + e(item['body']) + '</pre></details>'
            '<div class="asksent" hidden><p class="m0"><b>Did you send the email to ' + e(item['broker']) + '?</b></p><div class="row">'
            + post_button('/sent', token, 'Yes, I sent it', {'ref': item['ref_label']})
            + '<button type="button" class="alt" data-notyet>Not yet</button></div></div>'
            '<div class="row sentrow">' + post_button('/sent', token, 'I sent it', {'ref': item['ref_label']}, 'alt')
            + ' <span class="small soft">Press after you hit send, so the clock starts and it is not offered again.</span></div></div>')


# --- Pages ---------------------------------------------------------------------------------------------------------

def join_page(token, error=''):
    return ('<div class="card"><h1>Join with an invitation code</h1>'
            '<p>Type the code you were given. You will then make your sign-in on the next page.</p>'
            + ('<p class="warn">' + e(error) + '</p>' if error else '') +
            '<form method="post" action="/join">' + hidden(token) +
            '<label for="code">Invitation code</label><input type="text" id="code" name="code" autocomplete="off" autocapitalize="off" spellcheck="false" required '
            'placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"><div class="row"><button>Continue</button></div></form>'
            '<p class="small soft">Already have an account? <a href="/">Sign in</a>.</p></div>')


def profile_form(token, places, profile=None, first=False):
    p = profile or {}
    options = ''.join('<option value="' + e(key) + '"' + (' selected' if key == p.get('place') else '') + '>' + e(name) + '</option>' for key, name in places)
    field = lambda key, label, kind='text', hint='', required=False: (
        '<label for="' + key + '">' + e(label) + '</label><input type="' + kind + '" id="' + key + '" name="' + key + '" value="' + e(p.get(key, '') or '') + '"'
        + (' required' if required else '') + '>' + ('<div class="small soft">' + e(hint) + '</div>' if hint else ''))
    return ('<form method="post" action="/setup">' + hidden(token)
            + field('name', 'Full legal name', required=True)
            + field('email', 'Your email address', 'email', 'Letters go out from this address and brokers write back to it. Use the address you will send from.', True)
            + '<label for="place">Where you live (decides which privacy law your letters cite)</label><select id="place" name="place" required>'
            + ('<option value="">Choose…</option>' if not p.get('place') else '') + options + '</select>'
            + field('email2', 'Other email addresses brokers may have (optional)', 'text', 'Separate them with commas.')
            + field('city', 'City or town (optional)') + field('region', 'State, county or province (optional)') + field('country', 'Country (optional)')
            + '<label class="check"><input type="checkbox" name="reply_only" value="yes"' + (' checked' if p.get('reply_only') else '') + '>'
              '<span>The email above is a new address made only for these requests. Brokers know me by the other addresses.</span></label>'
            + '<div class="row"><button>' + ('Save and get the broker list' if first else 'Save') + '</button></div>'
            + ('<p class="small soft">Letters not sent yet are rewritten with these details.</p>' if not first else '') + '</form>')


def onboarding(token, places):
    return ('<h1>Welcome</h1><div class="card"><p>This sends legal deletion and opt-out letters to data brokers for you, and keeps track of their answers. '
            'You send each letter yourself from your own email with one button, so nothing goes out in your name without you.</p>'
            '<p class="small soft">The details below go into the letters, so brokers can find you in their files. They are kept in your own private folder on this server.</p></div>'
            '<div class="card"><h2>Your details</h2>' + profile_form(token, places, first=True) + '</div>')


def next_steps(d):
    steps = []
    unsent = d['unsent']
    answers = [i for i in unsent if i['label'].startswith('answer-')]
    others = [i for i in unsent if not i['label'].startswith('answer-')]
    if not d['brokers_known']:
        steps.append('Get the broker list. <a href="#write">Button below</a>.')
    if answers:
        steps.append('<b>Send ' + str(len(answers)) + ' answer' + ('s' if len(answers) > 1 else '') + '</b> to brokers that wrote back. <a href="#send">Go</a>')
    if others:
        steps.append('<b>Send ' + str(len(others)) + ' email' + ('s' if len(others) > 1 else '') + '</b>: one button each, then "I sent it". <a href="#send">Go</a>')
    if d['forms']:
        steps.append('<b>Fill in ' + str(len(d['forms'])) + ' web form' + ('s' if len(d['forms']) > 1 else '') + '</b> for brokers that take requests only that way. <a href="#forms">Go</a>')
    if d['to_read']:
        steps.append('Read ' + str(len(d['to_read'])) + ' message' + ('s' if len(d['to_read']) > 1 else '') + ' in your mailbox that the automatic check set aside. <a href="#read">Go</a>')
    overdue = [r for r in d['requests'] if r['overdue']]
    if overdue:
        steps.append(str(len(overdue)) + ' broker' + ('s are' if len(overdue) > 1 else ' is') + ' past the legal deadline. Press "Check for updates" to write reminders.')
    if not d['mailbox_on'] and any(r['state'] in ('sent', 'acknowledged', 'answered') for r in d['requests']):
        steps.append('When a broker writes back, <a href="#reply">paste the reply here</a>. Or <a href="/settings#mailbox">connect your mailbox</a> so replies are read for you.')
    if d['brokers_known'] and not unsent and d['not_asked']:
        steps.append('Write the next batch of letters (about ' + str(d['not_asked']) + ' brokers not asked yet). <a href="#write">Go</a>')
    if not steps:
        steps.append('Nothing for you to do right now. Brokers have 30 to 90 days to answer; this page updates as they do.')
    return '<div class="card"><h2>Next steps</h2><ol class="steps">' + ''.join('<li>' + s + '</li>' for s in steps) + '</ol></div>'


GROUP_TITLES = [('responded', 'They answered'), ('waiting', 'Sent, waiting for an answer'), ('your_turn', 'Waiting on you'),
                ('to_send', 'Written, not sent yet'), ('finished', 'Finished'), ('problem', 'Problems')]


def dashboard(d, token, batch):
    p = d['profile']
    reqs = d['requests']
    count = lambda group: sum(1 for r in reqs if r['group'] == group)
    sent = sum(1 for r in reqs if r['sent'])
    tiles = [('Letters sent', sent), ('Answered', sum(1 for r in reqs if r['responded'])), ('Finished', count('finished')),
             ('Waiting', count('waiting')), ('Past deadline', sum(1 for r in reqs if r['overdue']))]
    out = ['<h1>Hi ' + e(p['name'].split()[0] if p.get('name') else '') + '</h1>', next_steps(d),
           '<div class="tiles">' + ''.join('<div class="tile"><b>' + str(n) + '</b><span class="small soft">' + e(t) + '</span></div>' for t, n in tiles) + '</div>',
           '<div class="card"><div class="row">' + post_button('/refresh', token, 'Check for updates', kind='alt')
           + ' <span class="small soft">Refreshes the broker list, writes reminders for late brokers'
           + (', and reads your mailbox for replies' if d['mailbox_on'] else '') + '. It also runs by itself every day.</span></div></div>']

    if d['unsent']:
        first = [i for i in d['unsent'] if i['label'] == 'request']
        out.append('<div class="card" id="send"><h2>Ready to send (' + str(len(d['unsent'])) + ')</h2>'
                   '<p class="small soft">Each button opens the email filled in. Check it goes out from <b>' + e(p['email']) + '</b>, hit send, then come back and press "I sent it".'
                   + (' Some of these companies may not have you yet; the letter gives them your name and email.' if first else '') + '</p>'
                   + ''.join(mail_card(item, p['email'], token) for item in d['unsent'][:40])
                   + ('<p class="small soft">' + str(len(d['unsent']) - 40) + ' more after these.</p>' if len(d['unsent']) > 40 else '') + '</div>')

    if d['forms']:
        cards = []
        for f in d['forms']:
            details = '' if f['hold'] else ('<div class="row"><button type="button" class="alt" data-copy="' + e(p['name']) + '">Copy name</button>'
                                            '<button type="button" class="alt" data-copy="' + e(p['email']) + '">Copy email</button>'
                                            '<button type="button" class="alt" data-copy="' + e(f['text']) + '">Copy request text</button></div>')
            cards.append('<div class="mail"><h3>' + e(f['broker']) + '</h3>'
                         + ('<p class="small">' + e(f['note']) + '</p>' if f['note'] else '')
                         + '<div class="row">' + ('<a class="btn" href="' + e(f['page']) + '" target="_blank" rel="noopener noreferrer">Open their form</a>' if f['page'] else '')
                         + post_button('/sent', token, 'I submitted it', {'ref': f['ref']}, 'alt') + '</div>' + details
                         + '<details><summary class="small">The form will not work?</summary><div class="row">'
                         + post_button('/form/id', token, 'It demands a photo ID', {'ref': f['ref']}, 'alt')
                         + post_button('/form/broken', token, 'The form or its link is broken', {'ref': f['ref']}, 'alt')
                         + '</div><p class="small soft">Never upload an ID. Either button carries the request on by email or tells you where to complain.</p></details></div>')
        out.append('<div class="card" id="forms"><h2>Forms to fill in (' + str(len(d['forms'])) + ')</h2>'
                   '<p class="small soft">Make sure the page is a privacy or removal request, not a sign-up. Enter only what it requires.</p>' + ''.join(cards) + '</div>')

    if d['to_read']:
        out.append('<div class="card" id="read"><h2>Read these in your mailbox</h2><ul>' + ''.join('<li>' + e(x) + '</li>' for x in d['to_read']) + '</ul></div>')

    waiting_refs = [r for r in reqs if r['sent']]
    if waiting_refs:
        options = ''.join('<option value="' + e(r['ref']) + '">' + e(r['broker']) + ' (' + e(r['ref']) + ')</option>' for r in sorted(waiting_refs, key=lambda r: r['broker'].lower()))
        out.append('<div class="card" id="reply"><h2>A broker wrote back</h2><form method="post" action="/reply">' + hidden(token)
                   + '<label for="ref">Which request? (leave as is if the reply quotes the req-… number)</label><select id="ref" name="ref"><option value="">Find it in the reply</option>' + options + '</select>'
                   '<label for="text">Paste their whole reply</label><textarea id="text" name="text" required></textarea>'
                   '<div class="row"><button>Read it</button></div><p class="small soft">Never click links in a broker\'s email or send them an ID. The answer, if one is needed, appears under "Ready to send".</p></form></div>')

    out.append('<div class="card" id="write"><h2>Write letters</h2>')
    if not d['brokers_known']:
        out.append('<div class="row">' + post_button('/brokers', token, 'Get the broker list') + '</div>')
    else:
        upcoming = d.get('next_up') or []
        out.append('<p class="small soft">' + str(d['brokers_known']) + ' brokers on the list; ' + str(d['not_asked']) + ' not asked yet. '
                   'The ones most likely to honor a request come first: registered with a state regulator (California first), '
                   'with a deletion page, and those that worked for other people here.</p>'
                   + ('<details><summary class="small">Next in line</summary><ol class="small">' + ''.join(
                       '<li>' + e(u['broker']) + ('<span class="soft"> · ' + e('; '.join(u['why'])) + '</span>' if u['why'] else '') + '</li>' for u in upcoming)
                      + '</ol></details>' if upcoming else '')
                   + ('<form method="post" action="/letters">' + hidden(token)
                      + ('<label class="check"><input type="checkbox" name="accept" value="yes" required><span>' + e(d['warning']) + ' I understand.</span></label>' if d['needs_warning'] else '')
                      + '<label for="count">How many letters</label><div class="row"><select id="count" name="count" class="narrow">'
                      + ''.join('<option value="%d"%s>%d</option>' % (n, ' selected' if n == 5 else '', n) for n in (1, 3, 5, 10, 20))
                      + '</select><button>Write letters</button></div>'
                      '<p class="small soft">A few at a time keeps your mailbox from being flagged for sending too many at once.</p></form>' if d['not_asked'] else
                      '<p>Every broker on the list has been asked.</p>'))
    out.append('</div>')

    sections = []
    for group, title in GROUP_TITLES:
        rows = [r for r in reqs if r['group'] == group]
        if not rows:
            continue
        body = ''.join(
            '<tr><td>' + e(r['broker']) + ('<div class="small soft">Their number: ' + e(r['their_ref']) + '</div>' if r['their_ref'] else '') + '</td>'
            '<td>' + e(r['words']) + (' <span class="chip late">past deadline</span>' if r['overdue'] else '') + '</td>'
            '<td class="small">' + ('Sent ' + e(r['sent']) if r['sent'] else '') + ('<br>Due ' + e(r['due']) if r['due'] else '') + '</td>'
            '<td class="small"><details><summary>History</summary>' + '<br>'.join(e(line) for line in r['log']) + '<div class="soft">' + e(r['ref']) + '</div>'
            + (post_button('/skip', token, 'Never write to them', {'ref': r['ref']}, 'danger', 'Leave this broker out for good?') if r['state'] == 'draft' else '')
            + '</details></td></tr>' for r in rows)
        sections.append('<details' + (' open' if group in ('responded', 'your_turn') else '') + '><summary>' + e(title) + ' (' + str(len(rows)) + ')</summary>'
                        '<table><thead><tr><th>Broker</th><th>Where it stands</th><th>Dates</th><th></th></tr></thead><tbody>' + body + '</tbody></table></details>')
    if sections:
        out.append('<div class="card"><h2>All requests</h2>' + ''.join(sections)
                   + '<p class="small soft">A sent letter is not a deletion. "Finished" means the broker said so.</p></div>')
    return ''.join(out)


def reply_result(result):
    extra = '<p class="small">' + e(result.get('meaning', '')) + '</p>'
    if result.get('answer'):
        extra += '<p class="small"><b>An answer was written.</b> It is at the top of "Ready to send".</p>'
    return extra


def notify_box(token, available, on, address):
    if not available:
        return ''
    return ('<div class="card" id="notify"><h2>Tell me when something needs me</h2>'
            '<p class="small">When there is an email to send, a form to fill in or a reply to read, you get one short note at <b>' + e(address) + '</b>, '
            'with a link back here. It never repeats the same thing more than every few days.</p><div class="row">'
            + (('<span class="chip ok">on</span>' + post_button('/notify', token, 'Turn off', {'on': 'no'}, 'alt')) if on else
               ('<span class="chip">off</span>' + post_button('/notify', token, 'Turn on', {'on': 'yes'})))
            + '</div><p class="small soft">The address is the one on your sign-in account.</p></div>')


def settings_page(d, token, mailbox, notes_available=False, notes_on=True, notes_address=''):
    box = mailbox or {}
    connected = bool(box.get('password'))
    return ('<h1>Settings</h1>' + notify_box(token, notes_available, notes_on, notes_address)
            + '<div class="card"><h2>Your details</h2>' + profile_form(token, d['places'], d['profile']) + '</div>'
            '<div class="card" id="mailbox"><h2>Read replies for me (optional)</h2>'
            '<p class="small">Connect your mailbox and the daily check reads brokers\' replies, works out what they mean and writes your answers. '
            'It only reads. Nothing is ever sent from here: you still send every email yourself.</p>'
            '<p class="small warn">This needs an <b>app password</b> (not your normal password), kept on this server. Gmail, Outlook.com, Yahoo and iCloud all make them in the account\'s security settings. '
            'Safest of all: a separate address made just for these requests.</p>'
            + ('<p class="small"><span class="chip ok">connected</span> as ' + e(box.get('user') or d['profile']['email']) + '</p>'
               + post_button('/mailbox', token, 'Disconnect', {'clear': 'yes'}, 'danger', 'Forget the app password?') if connected else
               '<form method="post" action="/mailbox">' + hidden(token)
               + '<label for="password">App password</label><input type="password" id="password" name="password" autocomplete="new-password" required>'
               '<details><summary class="small">Other mail providers</summary>'
               '<label for="imap_host">Incoming mail (IMAP) server</label><input type="text" id="imap_host" name="imap_host" placeholder="Found by itself for the big providers">'
               '<label for="user">Sign-in name, if not your email address</label><input type="text" id="user" name="user"></details>'
               '<div class="row"><button>Connect</button></div></form>') + '</div>')


def more_page(steps):
    items = ''
    for step in steps or []:
        if isinstance(step, dict):
            text = ' '.join(str(v) for v in step.values() if isinstance(v, str))
        else:
            text = str(step)
        items += '<li>' + e(text) + '</li>'
    return ('<h1>More you can do</h1><div class="card"><p class="small soft">Free official steps beyond data brokers, for where you live. Each was read on the official page it names.</p>'
            '<ul>' + (items or '<li>Nothing more listed for where you live.</li>') + '</ul></div>')


def admin_page(rows, token, invite=None, can_invite=False, join_url='/join'):
    table = ''.join('<tr><td>' + e(r['who'].get('name') or r['who'].get('username', '?')) + '<div class="small soft">' + e(r['who'].get('username', '')) + '</div></td>'
                    '<td class="small">' + e(r['summary']) + '</td><td class="small">' + e(r['seen']) + '</td></tr>' for r in rows)
    invite_box = ''
    if invite:
        invite_box = ('<div class="card flash"><p><b>New code:</b> <code>' + e(invite['code']) + '</code> '
                      '<button type="button" class="alt" data-copy="' + e(invite['code']) + '">Copy</button></p>'
                      '<p class="small">Single use, good until ' + e(invite['expires']) + '. They go to <code>' + e(join_url) + '</code> and type it, or use this link: '
                      '<button type="button" class="alt" data-copy="' + e(invite['link']) + '">Copy link</button></p></div>')
    make = (post_button('/admin/invite', token, 'Make an invitation code') if can_invite else
            '<p class="small soft">Make codes in authentik under Directory, Invitations, with the enrollment flow. Set FDB_WEB_AUTHENTIK_TOKEN to make them here.</p>')
    return ('<h1>Admin</h1>' + invite_box + '<div class="card"><h2>Invite someone</h2>' + make + '</div>'
            '<div class="card"><h2>People (' + str(len(rows)) + ')</h2><p class="small soft">Only counts. Each person\'s letters and replies stay private to them.</p>'
            '<table><thead><tr><th>Who</th><th>Progress</th><th>Last seen</th></tr></thead><tbody>' + table + '</tbody></table></div>')


def test_banner():
    return ('<div class="card flash bad"><p class="m0"><b>Test mode.</b> There is no sign-in: anyone who can open this page is you. '
            'Remove FDB_WEB_TEST_USER once Nginx Proxy Manager and authentik are set up.</p></div>')


def message_page(title, text):
    return '<div class="card"><h1>' + e(title) + '</h1><p>' + e(text) + '</p></div>'
