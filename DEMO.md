# Presentation script — 8 minutes

A run of show that ends with a post going live on a real platform while the
audience watches. Practise it twice; the only thing that can go wrong on stage
is a token that was not tested beforehand.

---

## Before you walk in (10 minutes earlier)

- [ ] `python run.py` is running, `PRAVAH_PUBLIC_BASE_URL` matches what you
      registered, and the server was restarted after the last `.env` change.
- [ ] **Accounts** page: LinkedIn shows **Live**, and **Test** answers with your
      name. (Telegram, if connected, is the backup channel — no expiry there.)
- [ ] Post the same kind of thing once, quietly, the day before. It appears in
      **Published** as a real post with a real permalink — that is your
      "previous posts" evidence, and it is genuine.
- [ ] A post is already **Approved** in *Content Flow → Ready to schedule*, with its
      caption written and its image attached (Instagram needs one).
- [ ] Browser zoom at 110–125%, one tab, notifications silenced, phone on
      silent. Laptop plugged in.
- [ ] Have the phone ready with the platform app open on your profile, so the
      post appears on your phone while it is on the projector.

---

## 0 · Frame it (45 seconds)

> "Pravah is the workspace a social team actually needs: one flow from idea to
> live post. The interesting part is not the screens — it is that when I schedule
> something in one minute, it really posts. Let me show you."

Open on **Analytics**. Point at the five tiles and the performance chart, not at the navigation.

---

## 1 · The problem, in one screen (1 minute)

**Content Flow → Queue.** Two posts are queued with live countdowns.

> "Every post has an owner, a platform and a time. The countdown is live — the
> server publishes on the minute, not when someone remembers to press send."

Point at the **Sandbox** badges on the history rows.

> "Those two are sandbox: they were recorded before I connected a real account.
> I would rather the product tell you that than pretend. Everything from here on
> is live."

---

## 2 · Connect a real account (1 minute)

**Accounts.**

> "A creator lands here first, because the first real task is connecting a
> platform. Two of them, and the setup happens right here — no config files."

Click **Test** on LinkedIn — it asks the platform who it is talking to.

> "That is not a mocked response. Pravah just asked LinkedIn who it is talking to."

---

## 3 · Write and preview (1 minute 30)

**Content Flow → New post.** Type the caption live — short, and visibly real.

> "Write once. The counter tracks the tightest limit of the platforms I picked,
> and the preview shows how it will look on each."

Toggle **X** off, then on.

> "280 characters on X, 3,000 on LinkedIn. The product enforces it before it
> reaches the API, so nothing fails at publish time."

---

## 4 · The approval (45 seconds)

**Content Flow → Approvals.**

> "A creator submits; a manager approves. Comment is mandatory to reject, and it
> is all in the audit trail — no more approval-by-WhatsApp."

Approve the post you are about to schedule, so it appears in *Ready to schedule*.

---

## 5 · Schedule it one minute out (1 minute) — the moment

**Content Flow → Ready to schedule → Schedule.**

Click **+1 min**, then **Schedule**. The row appears in the queue with a
countdown in seconds.

> "I have scheduled it for one minute from now. Nobody is going to press
> anything — the publisher inside the server is watching the clock."

Switch to your phone, open LinkedIn, pull to refresh. Talk while it counts
down; do not narrate the clock.

When it fires: the row flips to **Publishing…**, then **Live**, a toast appears,
and a **View** link appears.

> "There it is. Scheduled at 10:42, published at 10:42. Here is the permalink
> the platform gave back — and here it is on my phone, live, right now."

Show the phone to the camera. This is the moment that earns the marks — let it
breathe for a few seconds.

---

## 6 · Proof it is not theatre (1 minute)

**Analytics → Recently published.**

> "This is the history. Every live post carries the platform's own permalink and
> its remote id. The two sandbox ones are labelled sandbox — if the API had
> failed you would see the platform's error text here, not a fake success."

Open one older live post from the previous day.

> "This is yesterday's post, published through Pravah. Same pipeline."

---

## 7 · Close (45 seconds)

**About** for fifteen seconds, then the avatar menu → **Team & audit**.

> "Analytics, inbox, roles, and an append-only audit trail of who did what.
> The demo data there is sample data — the posts are real, the numbers are
> illustrative. Happy to take questions."

---

## If something breaks on stage

| What happened | What to say and do |
|---|---|
| Countdown passes, nothing happens | The server is not running, or was started with `PRAVAH_SCHEDULER_ENABLED=0`. Say "the publisher runs in the app — let me restart it", restart, then click **Publish now**. |
| Row shows **Failed** | Open it: the platform's own error is in the attempt log. Read it out — it is more convincing than a clean run. Then click **Retry**. |
| Token expired mid-demo | **Accounts → Paste token** with a fresh token takes 20 seconds. |
| Wi-Fi dies | The **Publish now** path fails honestly; fall back to **Analytics → Recently published** and the posts you made yesterday. |

Never claim a sandbox publish is live. The badge is on screen; contradicting it
is the one mistake that costs the whole demo.

---

## Likely questions

**"Is this really posting, or is it a simulation?"**
Point at the permalink and the phone. Then offer to schedule another one.

**"What happens if the platform API is down?"**
It retries three times with backoff, records each attempt with the platform's
error text, notifies the post's owner, and marks it Failed — visible in the
queue, not silently lost.

**"Could two people post the same thing?"**
The publisher only picks rows in `Scheduled`/`Retrying` and flips them to
`Publishing` inside the same transaction, so a second tick cannot double-post.

**"Is it production-ready?"**
The honest answer: the publishing path is real and the security basics are
there, but it runs SQLite and the publisher inside the web process. The README
lists exactly what changes for production.
