# Deploying Pravah — free, step by step

There is one thing to know before choosing a route: **Vercel alone cannot run
this application properly.** Two parts of it need a real server:

| What | Why Vercel alone fails |
|---|---|
| **SQLite file** | Vercel's filesystem is read-only except `/tmp`, and `/tmp` is wiped between invocations. Your posts would vanish. |
| **Background publisher** | It is a loop that wakes every 2 seconds. Serverless functions are created per request and killed afterwards — there is no process to keep looping. |
| **Server-Sent Events** | The live queue holds a connection open. Serverless functions cannot. |
| **Media uploads** | Written to disk, which does not persist. |

So there are three honest routes. All cost **₹0**. Pick by how much you care
about Vercel specifically.

---

## Route A — Render only (simplest, recommended)

One service serves the interface, the API and the publisher. Everything works,
including the one-minute demo.

1. Push the project to GitHub (see `07_SMCM.txt` in the submission for the
   commands).
2. Create a free PostgreSQL database at <https://neon.tech> — copy the
   connection string (`postgresql://user:pass@host/db`).
3. On <https://render.com> → **New → Web Service** → connect the repository.
   - **Runtime:** Python 3
   - **Build command:** `pip install -r requirements.txt`
   - **Start command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. Add environment variables:

   ```
   PRAVAH_DATABASE_URL   = postgresql://…(from Neon)…
   PRAVAH_SECRET_KEY     = <a long random string>
   PRAVAH_PUBLIC_BASE_URL= https://pravah.onrender.com
   PRAVAH_OTP_DEV_MODE   = 1
   PRAVAH_SCHEDULER_ENABLED = 1
   ```

5. Deploy. Open the URL — the interface is served from the same origin, so
   `web/config.js` needs no change.

**Trade-off:** the free instance sleeps after 15 minutes idle and takes ~40
seconds to wake. Open the site once before your demonstration.

---

## Route B — Vercel frontend + Render backend (best of both)

Vercel hosts the static interface; Render runs the API. Fast page loads, and the
publisher still works.

1. Deploy the backend exactly as in Route A. Note its URL, e.g.
   `https://pravah-api.onrender.com`.
2. Edit **`web/config.js`** in your repository:

   ```js
   window.PRAVAH_API_BASE = 'https://pravah-api.onrender.com';
   ```

   No trailing slash, no `/api` suffix — the client appends that itself.
3. On Render, set `PRAVAH_PUBLIC_BASE_URL=https://pravah-api.onrender.com`
   so OAuth redirects point at the API host.
4. In the repository, replace `vercel.json` with the frontend-only config that
   ships alongside it:

   ```powershell
   Move-Item -Force vercel.frontend.json vercel.json    # macOS/Linux: mv -f
   ```

   The shipped `vercel.json` is the full-stack serverless variant used by Route
   C. Route B serves only the static interface, so it must be this one.

5. On <https://vercel.com> → **Add New → Project** → import the repository.
   - **Framework preset:** Other
   - **Build command:** empty
   - **Output directory:** empty (the config sets it to `web`)
6. Deploy. Vercel gives you `https://pravah.vercel.app`.

Because the API allows any origin (`CORS: *`), the browser on the Vercel domain
can call the Render API without extra configuration.

---

## Route C — Everything on Vercel (serverless)

Possible, with three compromises you must accept and explain:

- **No background publisher.** Publishing is driven by a cron hitting
  `/api/cron/publish-due` once a minute. A post scheduled for 10:42 may go out at
  10:43. On Vercel's Hobby plan, built-in cron is limited to one run per day, so
  use an external scheduler (cron-job.org, free, one-minute granularity).
- **No live countdown updates.** The client detects that streaming is
  unavailable and polls every 5 seconds instead (already implemented).
- **No media uploads.** The filesystem is ephemeral; keep posts text-only, or
  add S3/Cloudinary later.

Steps:

1. Create the Postgres database at Neon (as in Route A).
2. Import the repository into Vercel.
3. Environment variables:

   ```
   PRAVAH_DATABASE_URL      = postgresql://…(Neon)…
   PRAVAH_SECRET_KEY        = <random>
   PRAVAH_PUBLIC_BASE_URL   = https://pravah.vercel.app
   PRAVAH_SCHEDULER_ENABLED = 0
   PRAVAH_CRON_TOKEN        = <random>
   PRAVAH_OTP_DEV_MODE      = 1
   ```

4. Deploy. Check `https://pravah.vercel.app/api/health` returns
   `"publisher": "cron"`.
5. Create a free account at <https://cron-job.org> and add a job:
   - URL: `https://pravah.vercel.app/api/cron/publish-due`
   - Method: POST
   - Header: `X-Cron-Token: <the value you set>`
   - Schedule: every 1 minute

   Vercel Cron also works on paid plans; the header form is the same.

Without the cron job, posts stay in the queue forever on this route — that is
the one failure mode to check before demonstrating.

---

## Environment variables, explained

| Variable | Needed | Meaning |
|---|---|---|
| `PRAVAH_DATABASE_URL` | Yes | `postgresql://…` for a hosted database, `sqlite:///./data/pravah.db` locally |
| `PRAVAH_SECRET_KEY` | Yes | Signs session tokens **and** encrypts platform credentials — change it and stored tokens become unreadable |
| `PRAVAH_PUBLIC_BASE_URL` | Yes | The address the API is reachable at; OAuth redirects are built from it |
| `PRAVAH_SCHEDULER_ENABLED` | Yes | `1` on a real server, `0` on serverless |
| `PRAVAH_CRON_TOKEN` | Serverless only | Shared secret for `/api/cron/publish-due`; empty disables the endpoint |
| `PRAVAH_OTP_DEV_MODE` | Demo only | `1` returns the login code on screen; set `0` in production |
| `LINKEDIN_CLIENT_ID` / `_SECRET` | Optional | Fallback for the in-app setup panel |

`postgres://` URLs from hosting dashboards are rewritten to `postgresql://` and
`sslmode=require` is appended automatically.

---

## After deploying

1. Open `/api/health` — expect `{"status":"ok","publisher":"running"}` on
   Render, or `"cron"` on Vercel.
2. Sign in. The workspace starts empty; connect Telegram (two fields) from the
   Accounts page.
3. If you use LinkedIn, register the deployed callback in the LinkedIn app:
   `https://<your-api-host>/api/accounts/oauth/linkedin/callback`, and set
   `PRAVAH_PUBLIC_BASE_URL` to the same host.
4. Schedule a post one minute out and watch it publish.

## Things that will bite you

| Symptom | Cause |
|---|---|
| Everything 500s on first request | `PRAVAH_DATABASE_URL` missing, or the Neon database is paused (free tier sleeps; it wakes on the next request) |
| Posts never publish on Vercel | The cron job is not configured, or `PRAVAH_CRON_TOKEN` differs from the header you send |
| Everyone logged out after a redeploy | `PRAVAH_SECRET_KEY` changed — tokens are signed with it |
| LinkedIn connect says *redirect_uri mismatch* | `PRAVAH_PUBLIC_BASE_URL` does not match the callback registered in the LinkedIn app |
| Uploads disappear | Serverless filesystem — expected on Route C |
| Render is slow to respond | Free instance waking from sleep after 15 idle minutes |
