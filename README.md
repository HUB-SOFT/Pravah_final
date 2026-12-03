# Pravah — social media operations

Draft, review, schedule and publish to **Telegram and LinkedIn** — then watch the
post go live, with the permalink to prove it.

Pravah is a working social-media operations platform, not a mockup. The
publisher calls the real platform APIs with real OAuth tokens, on the minute you
scheduled, from a background worker inside the app. Where credentials are
missing it runs in a clearly-labelled **sandbox** instead of pretending.

`pravah` is Sanskrit for *flow* — the stream a post travels down from idea to
published.

---

## What is actually real

| Capability | Status |
|---|---|
| In-app setup for each platform's app keys (stored encrypted) | Real |
| Telegram bot publishing (`sendMessage` / `sendPhoto`) | Real |
| LinkedIn OAuth 2.0 connect and publishing (`/rest/posts`) | Real |
| Publishing to LinkedIn (`/rest/posts`) | Real |
| Scheduling to the minute with a background publisher | Real |
| Retries, attempt log, permalinks, audit trail | Real |
| Media upload, encryption of tokens at rest | Real |
| Analytics | **Real** — counts of what Pravah actually published (neither platform exposes post metrics to third parties, so no figures are invented) |
| Email/SMS delivery of the login OTP | Dev mode shows the code on screen |

Every publish row is badged **Live** or **Sandbox**, so nobody has to guess
which one they are looking at.

---

## No sample data

A fresh install creates **only** the four role accounts and the content
categories. There are no posts, no accounts, no follower counts and no
analytics until you do something real — connect a platform, publish, and read
the numbers back.

If you are upgrading from an earlier build that shipped a demo workspace, run
this once to remove everything invented while keeping your users and any
connected account:

```bash
python -m app.reset          # asks for confirmation
python -m app.reset --yes    # no prompt
```

`python -m app.seed --demo` loads the sample workspace used by the automated
tests — never run it on a workspace you care about.

## Deploying

`DEPLOY.md` has three zero-cost routes. In short: **Vercel alone cannot host the
publisher or a SQLite file**, so either run the whole app on a free container
host (Render + Neon Postgres, everything works) or put the static interface on
Vercel and the API on Render. A fully serverless Vercel deployment is also
documented, with a cron driving the publisher and polling in place of streaming.

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # optional; fill in platform credentials later
python run.py                   # http://127.0.0.1:8000
```

The database is created and seeded on first boot. Sign in with any demo account
(password `demo1234`); the OTP is displayed on screen in demo mode.

| Role | Email | Sees |
|---|---|---|
| Administrator | `arijit.sarkar@merulabs.in` | everything, including team and audit |
| Content Manager | `meera.nair@merulabs.in` | approvals, scheduling, accounts, analytics |
| Content Creator | `rohan.verma@merulabs.in` | composer, planner, inbox |
| Analyst | `dev.patel@merulabs.in` | analytics only |

**To publish for real, open Accounts and click Set up.** No file editing: the
app collects the two values each platform issues, stores them encrypted, and
walks you through the rest. [`SETUP.md`](SETUP.md) has the detail per platform.

---

## The four pages

| Page | What it is for |
|---|---|
| **Analytics** | Views, reach, engagements, follower growth, per-platform performance, top posts and the engagement inbox |
| **Accounts** | Connect and test LinkedIn and Telegram; sandbox vs live status |
| **Content Flow** | Calendar, publishing queue with live countdowns, approvals, and the composer |
| **About** | What the product does, the vision behind it and its real-world impact |

A creator who has not published anything yet lands on **Accounts** first — the
first real task is connecting a platform. Once something has gone out (or the
creator has been through Content Flow), the workspace opens on **Analytics**.

## The demo, in one minute

1. **Accounts → Set up LinkedIn**, paste the client ID and secret, sign in. The card turns **Live**.
   (Telegram is the two-minute alternative if you want a second channel.)
2. **Content Flow → Ready to schedule** → *Schedule* on an approved post.
3. In the modal, click the **+1 min** shortcut, then **Schedule**.
4. The row shows a live countdown. Within a couple of seconds of the due time it
   turns **Publishing…**, then **Live**, with a *View* link to the real post.
5. **Analytics → Recently published** shows the history — real permalinks for
   live posts, Sandbox badges for the seeded ones.

A minute-by-minute presentation script is in [`DEMO.md`](DEMO.md).

---

## How it is built

```
Browser (vanilla SPA)  ──  FastAPI  ──  SQLite
                            │
                            ├── integrations/     one module per platform
                            │     facebook.py     Graph API page feed / photos
                            │     linkedin.py     REST posts API
                            │     x.py            v2 tweets, OAuth 1.0a signer
                            │     instagram.py    container → media_publish
                            │     sandbox.py      honest fallback
                            ├── oauth.py          the three handshakes
                            ├── publisher.py      one schedule → one real post
                            ├── scheduler.py      background loop, every 2s
                            ├── events.py         SSE bus for the live UI
                            └── routers/          REST endpoints, RBAC, audit
```

**The publish path.** `scheduler.py` wakes every two seconds, finds schedules
whose time has come, and hands each to `publisher.publish_schedule()`. That
resolves the provider for the account, marks the row `Publishing`, broadcasts an
event to the browser, calls the platform, then writes the outcome: status,
remote id, permalink, attempt log, notification and audit entry. A failure is
retried up to `PRAVAH_MAX_RETRIES` with backoff and surfaces the platform's own
error text.

**Tokens** are encrypted with Fernet, keyed from `PRAVAH_SECRET_KEY`, and are
never returned by the API — only a masked preview.

**Roles** are enforced server-side on every endpoint; the client hides what a
role cannot use, but the API is the boundary.

---

## Project layout

```
pravah/
├── app/
│   ├── main.py              FastAPI app, SSE stream, static mounts
│   ├── config.py            settings from .env
│   ├── models.py            ORM models (users, posts, schedules, publish_log…)
│   ├── schemas.py           Pydantic validation
│   ├── integrations/        telegram, linkedin, sandbox
│   ├── oauth.py             connect flows
│   ├── publisher.py         schedule → post
│   ├── scheduler.py         background loop
│   ├── events.py            live event bus
│   ├── crypto.py            token encryption
│   ├── seed.py              demo workspace
│   └── routers/             auth, posts, accounts, scheduling, approvals, …
├── web/                     the SPA (index.html, styles.css, api.js, ui.js, app.js)
├── tests/
│   ├── test_live_publishing.py   end-to-end API suite (24 checks)
│   ├── test_providers.py         provider contract tests against a mock platform
│   └── browser_check.js          headless-Chrome walkthrough + screenshots
├── data/                    SQLite file, uploads/
├── .env.example
├── SETUP.md                 getting real credentials
├── DEMO.md                  presentation script
└── run.py
```

---

## API

Interactive docs at **`/api/docs`**. The parts that matter:

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/setup` | what each platform needs, and whether it is configured |
| POST | `/api/setup/{platform}` | save that platform's app id + secret from the UI |
| GET | `/api/accounts/providers` | what each platform needs, and whether it is configured |
| GET | `/api/accounts/oauth/{platform}/start` | begin the OAuth handshake |
| POST | `/api/accounts/{platform}/token` | connect by pasting a token (verified first) |
| POST | `/api/accounts/{id}/test` | call the platform and report the result |
| POST | `/api/schedules` | schedule an approved post |
| POST | `/api/schedules/{id}/publish` | publish now |
| GET | `/api/schedules/{id}` | status + full attempt log |
| GET | `/api/schedules/published` | history with permalinks |
| GET | `/api/stream` | Server-Sent Events: publish started / succeeded / failed |
| POST | `/api/cron/publish-due` | publish everything due — for serverless, token-protected |
| GET | `/api/integrations` | which platforms this deployment can really post to |
| POST | `/api/analytics/refresh` | re-read post metrics from the platforms |

---

## Tests

```bash
python tests/test_api.py               # 50 checks: auth, RBAC, approvals, reports, audit
python tests/test_live_publishing.py   # 25 checks: scheduling, publish, feed
python tests/test_providers.py         # 17 checks: Telegram + LinkedIn vs a mock platform
python tests/test_telegram_flow.py     # 14 checks: set up → schedule → publish, end to end
node   tests/browser_check.js          # drives the real UI, screenshots every view,
                                       # and waits for a scheduled post to go live
```

The provider suite runs the real request-building code against a local mock that
speaks each platform's response shape. It cannot prove your token works — only
`POST /api/accounts/{id}/test` can do that.

---

## Security notes

- Passwords: bcrypt (cost 12). Sessions: signed JWTs with an expiry.
- Platform tokens: encrypted at rest, masked in every API response.
- Five failed logins lock an account for 15 minutes.
- Every significant action is appended to `audit_log` with actor, entity, IP and time.
- OAuth `state` is a signed, 15-minute token — the user id never travels in the clear.

Before any real deployment: set a strong `PRAVAH_SECRET_KEY`, turn off
`PRAVAH_OTP_DEV_MODE`, move to PostgreSQL, put the app behind HTTPS, restrict
CORS, and run the publisher as a separate worker rather than inside the web
process.

---

*Demo company "Meru Labs" and all seeded content are fictional sample data.*
