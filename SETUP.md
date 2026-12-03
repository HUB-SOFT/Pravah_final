# Connecting a platform

Two platforms, both of which publish for real. **LinkedIn** is the main one —
it is the OAuth integration your reports describe. **Telegram** is a second,
faster channel you can add in two minutes.

You never edit a file: the values each platform needs are pasted into the setup
panel on the **Accounts** page and stored encrypted.

---

## Telegram — 2 minutes, the easiest

1. In Telegram, message **@BotFather** → send `/newbot` → give it a name and a
   username ending in `bot`. It replies with a token like
   `7788991234:AAH...`. Copy it.
2. Create a **channel** (or use one you own) and make the bot an
   **administrator** with *Post messages* allowed. Without this the bot can read
   the channel but cannot post.
3. In Pravah → **Accounts → Set up Telegram**, paste the channel name
   (`@yourchannel`) and the bot token, then **Save and connect**.

There is no sign-in window and nothing to approve — the account turns **Live**
immediately. Scheduled posts appear in the channel, and the permalink is
`https://t.me/yourchannel/<message id>`.

---



---

## Telegram — 2 minutes, the optional second channel

1. In Telegram, message **@BotFather** → send `/newbot` → give it a name and a
   username ending in `bot`. It replies with a token like
   `7788991234:AAH...`. Copy it.
2. Create a **channel** (or use one you own) and make the bot an
   **administrator** with *Post messages* allowed. Without this the bot can read
   the channel but cannot post.
3. In Pravah → **Accounts → Set up Telegram**, paste the channel name
   (`@yourchannel`) and the bot token, then **Save and connect**.

There is no sign-in window and nothing to approve — the account turns **Live**
immediately. Scheduled posts appear in the channel, and the permalink is
`https://t.me/yourchannel/<message id>`.

---

## LinkedIn — 3 minutes, needs a developer app

1. **Accounts → Set up LinkedIn** opens a panel with three steps. Click
   **Open LinkedIn for Developers** and create an app — free. You need a
   LinkedIn Page to create one; any page you administer works.
2. On the app's **Products** tab add both *Share on LinkedIn* and *Sign In with
   LinkedIn using OpenID Connect* (both are granted instantly).
3. On the **Auth** tab copy the **Client ID** and **Primary Client Secret**,
   paste them into the panel, and copy the redirect address the panel shows into
   *Authorized redirect URLs for your app*.
4. Click **Save and sign in**, approve on LinkedIn's screen, and the card turns
   **Live**.

If the sign-in window gives trouble, the same Auth tab has an **OAuth 2.0 token
generator**: tick `w_member_social`, `openid`, `profile`, generate, and use
`POST /api/accounts/linkedin/token` (or ask for the paste field to be enabled in
the panel) with that token — publishing needs nothing else.

---

---

## Publishing a post

1. **Content Flow → New post**, write the caption, pick the platform(s).
2. **Send for review**, then **Approve** it (an administrator can do both).
3. **Ready to schedule → Schedule → +1 min → Schedule**.
4. Watch the row: countdown → *Publishing…* → **Live**, with a **View** link.

Keep the server running — the publisher lives inside the app process.

**Sandbox** means the account has no usable token: the post is recorded with its
attempt log but nothing is sent. Every row is labelled, so you always know which
one you are looking at.

---

## Troubleshooting

| Symptom | What to do |
|---|---|
| Telegram: *chat not found* | The channel name is wrong, or the bot is not a member — add it as an administrator |
| Telegram: *Forbidden: bot is not a member of the channel* | Same fix: Channel → Administrators → Add Admin → your bot |
| LinkedIn: *redirect_uri mismatch* | The address pasted into LinkedIn differs from the one in the panel — copy it again, character for character |
| LinkedIn: *Bummer, something went wrong* | A product is missing — check both products are under *Added products* |
| Card stays **Sandbox** | The token was never stored, or the secret is wrong — open **Set up** and paste again |
| Row shows **Failed** | The row carries the platform's own error. Fix the cause, then **Retry** |
| Nothing publishes at the scheduled time | The server must be running — the publisher lives inside it |
