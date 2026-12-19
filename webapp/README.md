# Web front end for family and friends

The tool is built for one person on one computer. This folder adds a small web server so one copy on a home
server can serve several people, each with their own private records:

- **Sign-in through authentik.** Nginx Proxy Manager asks authentik who the person is (forward auth) and passes it on.
  The web server has no passwords of its own.
- **New accounts need an invitation code.** People open `/join`, type the code, and authentik's enrollment flow
  makes their account. authentik checks the code; an admin can make codes from the admin page.
- **A dashboard per person:** next steps, what each broker said, deadlines, and every email ready to go with buttons
  that open it, filled in, in their mail app, Gmail or Outlook. They hit send, then press "I sent it".
- **Web forms** for brokers that take requests only that way, with copy buttons and "it demands ID" / "it is broken".
- **Paste a reply**, or connect a mailbox (app password, read only) so replies are read every day.
- **Notes by email** when something waits for them: an email to send, a form to fill in, a reply to read.
- **A daily routine** for everyone: refresh the broker list, write the next letters, write reminders for late brokers.

Nothing is ever sent in anyone's name by the server. Every letter leaves from the person's own mail app, when they
press send. Standard library only, like the tool; Python 3.8 or newer.

## How it fits together

```
browser ──https──> Nginx Proxy Manager ──auth_request──> authentik (embedded outpost)
                          │  X-authentik-* headers + shared secret
                          ▼
                   fdb-web (this folder, port 8088)
                          │  one process per action, FDB_HOME=/var/lib/fdb-web/users/<id>/home
                          ▼
                   the tool's own code (src/fuck_data_brokers), through its MCP layer
```

Each person's folder name is a hash of their authentik user ID. Every action runs the tool in a separate process
with that person's `FDB_HOME`, so nobody's records can mix with anyone else's, and the tool's own file lock keeps
the daily routine and a person's clicks from saving over each other.

## Install with Docker Compose

```sh
git clone https://github.com/YOU/f-ck_data_brokers && cd f-ck_data_brokers/webapp/docker
cp fdb-web.env.example fdb-web.env && chmod 600 fdb-web.env    # then fill it in
docker compose up -d --build
docker compose logs -f
```

Two containers come from one image. `web` serves the pages on port 8088, and `daily` runs the morning routine at
`FDB_WEB_REFRESH_AT` (in `TZ`), then sends the notes. Both share the `fdb-data` volume, run as a non-root user on a
read-only filesystem, and need nothing else installed.

- **NPM on another machine:** keep the published port and set `FDB_WEB_TRUSTED_PROXIES` to that machine's address.
- **NPM in Docker on the same machine:** follow "Option B" in `docker-compose.yml`. Join NPM's network, drop the
  published port, forward NPM to `http://fdb-web:8088`, and trust that network's subnet.

Paste `deploy/npm-advanced.conf` into NPM either way, and set up authentik as below.

Useful commands:

```sh
docker compose exec web python /app/webapp/run.py notify-test you@example.com   # check the note settings
docker compose exec web python /app/webapp/run.py refresh-all                   # run the morning routine now
git pull && docker compose up -d --build                                        # update
```

Back up the `fdb-data` volume (`docker run --rm -v fdb-web_fdb-data:/data -v "$PWD":/out alpine tar czf /out/fdb-data.tgz -C /data .`).

## Or install (an LXC or VM; Debian or Ubuntu)

```sh
apt install python3 git
useradd --system --home /var/lib/fdb-web --shell /usr/sbin/nologin fdb-web
install -d -o fdb-web -g fdb-web -m 700 /var/lib/fdb-web
git clone https://github.com/YOU/f-ck_data_brokers /opt/f-ck_data_brokers
cp /opt/f-ck_data_brokers/webapp/deploy/fdb-web.env.example /etc/fdb-web.env
chmod 600 /etc/fdb-web.env     # then edit it
cp /opt/f-ck_data_brokers/webapp/deploy/fdb-web*.service /opt/f-ck_data_brokers/webapp/deploy/fdb-web-refresh.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now fdb-web.service fdb-web-refresh.timer
curl -s http://127.0.0.1:8088/healthz    # ok
```

The server needs outbound internet for the California registry and, if used, mailbox reading and notes. It should
accept connections on port 8088 only from the proxy: set `FDB_WEB_TRUSTED_PROXIES` to the proxy's address, and
firewall the port too if you can.

To update: `git -C /opt/f-ck_data_brokers pull && systemctl restart fdb-web`.

## authentik

### 1. Groups

Make two groups: `fdb-users` (may use it) and `fdb-admins` (also sees the admin page). Put yourself in both.

### 2. The application (forward auth)

1. **Applications → Providers → Create → Proxy Provider.** Mode: *Forward auth (single application)*.
   External host: `https://fdb.example.com`. Authorization flow: your usual one.
2. **Applications → Applications → Create.** Name it, pick that provider. Under **Policy / Group / User Bindings**,
   bind the groups `fdb-users` and `fdb-admins`, so nobody else gets past the sign-in.
3. **Applications → Outposts →** edit the embedded outpost and add the application.

### 3. The enrollment flow that takes invitation codes

1. **Flows and Stages → Flows → Create.** Name *FDB enrollment*, slug `fdb-enrollment`, designation *Enrollment*,
   authentication *Require no authentication*.
2. Bind these stages to it, in this order:
   - **Invitation stage** (order 10), with *Continue flow without invitation* **off**. Without a good code, nobody gets further.
   - **Prompt stage** (order 20) asking for username, name, email, password and password again (the default enrollment
     prompts work).
   - **User Write stage** (order 30): create users, and set *Group* to `fdb-users` so new people are let in.
   - **User Login stage** (order 40).
3. Make a code: **Directory → Invitations → Create**, flow *FDB enrollment*, single use, an expiry. The code is the
   invitation's ID. Send people `https://fdb.example.com/join` and the code.

### 4. Optional: make codes from the admin page

Give the web server a token that can do only this:

1. **Directory → Users → Create service account** named `fdb-web-invites` (no expiring token needed from that screen).
2. **Directory → Roles → Create** a role with the permissions *Can add Invitation* and *Can view Flow*, and assign it
   to a group that holds only that service account.
3. **Directory → Tokens and App passwords → Create**, user `fdb-web-invites`, intent *API*. Put the key in
   `FDB_WEB_AUTHENTIK_TOKEN`.

Permission names move a little between authentik versions; if the admin page says authentik answered 403, the
role needs one more permission, and the message names it.

## Nginx Proxy Manager

Create a Proxy Host for `fdb.example.com`, forward to the fdb-web machine on port 8088, with SSL, and paste
`deploy/npm-advanced.conf` into the **Advanced** tab. It:

- sends every page except `/join` through authentik first, and passes the person's details as headers;
- serves `/join` without sign-in and with those headers blanked, so a stranger can only reach the code box;
- adds the shared secret (`FDB_WEB_PROXY_SECRET`), so even someone on your network who reaches port 8088 directly
  cannot pretend to be signed in.

## Notes when something waits

Set the `FDB_WEB_NOTIFY_*` lines in `/etc/fdb-web.env` to a mailbox the server can send from (a dedicated address
with an app password is best), then check them:

```sh
systemd-run --wait --pipe --uid=fdb-web -p EnvironmentFile=/etc/fdb-web.env \
  /usr/bin/python3 /opt/f-ck_data_brokers/webapp/run.py notify-test you@example.com
```

After each daily run, everyone with something waiting gets one short note at the email on their authentik account:
counts and a link, never broker names or letter text. The same waiting items are not mentioned again for
`FDB_WEB_NOTIFY_REPEAT_DAYS` (3 by default); anything new is mentioned the next morning. Each person can turn notes
off under **Settings**.

## What each person sees

- **Next steps**, in order: answers to send, letters to send, forms to fill in, messages to read, late brokers.
- **Ready to send:** every email, each with *Open in my mail app* (a mailto: link), Gmail, Outlook.com and Outlook
  (work) buttons, copy buttons, and *I sent it*. The button for their own provider is highlighted.
- **All requests**, grouped: they answered, waiting, waiting on you, not sent, finished, problems. Each with dates,
  the legal deadline, the broker's own reference and the history.
- **A broker wrote back:** paste the reply; the tool reads it and writes the answer, if one is needed.
- **Settings:** their details (unsent letters are rewritten), notes on or off, and an optional mailbox connection.
- **More help:** free official steps for where they live (do-not-call lists, credit freezes and the like).

## Security notes

- Everyone's details sit in `/var/lib/fdb-web`: names, emails, the letters, and app passwords for anyone who connects
  a mailbox. Keep the machine off the open internet except through the proxy, and back the folder up encrypted.
- The mailbox connection is optional and read-only in use, but an app password can read the whole mailbox. Suggest
  a separate address made just for these requests.
- Every form is protected against cross-site posting (a per-person token plus the browser's origin headers), pages
  carry a strict Content-Security-Policy, and every value is escaped.
- The admin page shows counts only, never anyone's letters or replies.

## Tests

```sh
python -m unittest discover -s webapp/tests -t webapp
```
