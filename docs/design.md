# niceflux: design spec

Status: **designed, not built yet** · rewritten 2026-12-17 (step 10). Each decision is recorded in
`docs/decisions/` (001–024), and the process is in `000-process-and-scope.md`. Where this spec and a
decision record disagree, the later decision wins; please fix the spec.

niceflux is a companion app for [Miniflux](https://github.com/miniflux/v2). It's an installable web
app (PWA) for browsing your feeds on desktop and mobile without unread counts or a firehose. Feeds
sit in layers that you move up and down, and niceflux suggests moves for you to approve.

## 1. Problem

Miniflux (and Nextflux) present feeds the way most readers do: unread counts and a flat list of
recent posts. Dynomight's [*Feed readers have colossal screaming design issues*](https://dynomight.net/feed-readers/)
argues this is the core design failure:

- **Unread counts feel like chores** (1st law). Showing *when each blog last posted* is calmer.
- **A flat firehose lets prolific posters win** (2nd law). Open threads, podcast alerts and paywall
  teasers crowd out the rare, great writer.
- **Unsubscribe is the only noise control** (3rd law). Subscribing should have *levels*, so
  demoting a feed is cheap and reversible.
- **Rules are good, writing rules is not.** An algorithm should *suggest* rules. (Rules come after
  the prototype, §7.)
- **Offer several views with different tradeoffs** (5th and 6th laws).

## 2. Decisions at a glance

| Question | Decision | Record |
|---|---|---|
| Role | The main way to browse feeds and posts, on desktop and mobile. Reading elsewhere (Nextflux, Miniflux) still counts. | 000 |
| Where it lives | **Inside stock Nextflux** (021, 023, 024): a niceflux group in Nextflux's sidebar, niceflux's lists in its article column, posts in its reader, plus reader controls. niceflux sits in front of Nextflux and adds one script. The standalone app described in §4 is archived as release `v0.1.0` (022). | 021, 022 |
| Relationship to linkflux | Fully separate: own repo, container, schema and database role. Deployment is copied from it. | 000, 016 |
| Where posts come from | Read directly from Miniflux's Postgres tables (read-only). niceflux keeps no copy of posts. | 000 |
| Read state | Miniflux's `entries.status`. A post read anywhere counts. | 001 |
| Writing to Miniflux | Through its API only: marking posts read, pausing or unsubscribing a feed (when you confirm). | 001, 004 |
| Layers | Faves, Following, Background, Paused, and Stream beside them. Kept in niceflux only. | 004 |
| Home | A list of blogs, not posts. No unread counts. | 003 |
| Digests | One per Miniflux category per week, Sunday to Saturday. This week fills up, then becomes Last week. | 004, 018 |
| Reading | In niceflux: two panes on desktop, full-screen on mobile. Open original is one tap away. | 005 |
| Signals | Plain counts: reads (past a 10 s bounce guard), skips (dismisses and bulk reads), 👍/☹. No engagement score. | 006–010 |
| Suggestions | niceflux suggests, you approve. Nothing moves without a tap. | 006 |
| Post row | Bare rows. Hover on desktop, swipe on mobile, Undo after every dismiss. | 011 |
| Navigation | No tab bar. Home is the hub. | 012 |
| Post history | Miniflux keeps posts for 180 days (`CLEANUP_ARCHIVE_READ_DAYS=180`). | 013 |
| Stack | Python (FastAPI, psycopg, plain SQL), plain JavaScript with no build step, one container. | 014 |
| Sign-in | Your Miniflux username and password, checked against its API. | 015 |
| Deployment | Like linkflux: ghcr image built by GitHub Actions, beside Miniflux, behind HTTPS. | 016 |
| Hidden feeds | Feeds hidden globally in Miniflux are hidden in niceflux too. | 017 |
| Talking about | **Parked** (022): linkflux isn't ready. Was an optional page of linkflux's ranked links. | 000, 022 |

## 3. Concepts

### 3.1 Layers

Every feed sits in one layer. On a fresh install, niceflux proposes a layer for every feed from
Miniflux's history, and you review the list once (§4.0, decision 020). Feeds added later start in
**Following**.

| Layer | What it does |
|---|---|
| **Faves** | Favorite blogs. Their unread posts appear at the top of Home. A post leaves Faves after **7 days** unread (counted from when Miniflux fetched it). |
| **Following** | One compact line per blog on Home. |
| **Background** | Off Home. Still in its category's weekly digest. |
| **Paused** | Paused in Miniflux (`disabled: true`): it stops fetching but keeps its posts. Hidden everywhere except Curate. |
| **Stream** | Beside the chain, for frequent posters. A page you visit on purpose, newest first. Posts drop off after `STREAM_DAYS` (2). Left out of the digests. |

The chain runs **Faves → Following → Background → Paused → Unsubscribed**. Unsubscribing
(`DELETE /v1/feeds/{id}`, which also deletes the feed's posts in Miniflux) is a separate action on
Curate that asks you to confirm.

**Paused** stays in step with Miniflux. Pausing in niceflux calls `PUT /v1/feeds/{id}` with
`disabled: true`. A feed disabled in Miniflux shows as Paused in niceflux, and niceflux remembers its
previous layer so resuming (in either app) puts it back.

**Hidden feeds** (017): a feed with `hide_globally`, or in a category with `hide_globally`, is
hidden from Home, the Stream and the digests, and gets no suggestions. Curate lists it, greyed, as
"hidden in Miniflux".

### 3.2 Reading and skipping

- **Read** means read in Miniflux, wherever it happened (001), one post at a time (007).
- In niceflux's reader, a post counts as read and is marked read in Miniflux after **10 s**
  (`BOUNCE_MS`), or right away on **Open original**. A quicker bounce leaves it unread (006). This
  applies everywhere, the Stream included (017).
- A **skip** is a dismiss (002), or a post marked read in bulk elsewhere (007). Skips are marked read
  in Miniflux but never count as interest.
- **Bulk reads** are detected from Miniflux's `changed_at`: every post changed by one action gets the
  same timestamp. Groups of `BULK_READ_MIN` (3) or more are skips. Confirmed against Miniflux 2.3.6
  (013).
- Miniflux's ★ star is not a rating.

### 3.3 Suggestions

niceflux writes **suggestions**, never changes. Each one fires from a **plain count you can say in
one sentence** (006), shows the posts behind it as a row of squares (read, unread, skipped), and
offers **Accept / Not now (30 days) / Never for this feed**.

| Move | Suggested when | Record |
|---|---|---|
| Faves → Following | **3 posts in a row** leave Faves unread | 004 |
| Following → Background | A post has stayed **unread for 30 days**, with nothing from the blog read since it arrived | 018 |
| Background → Paused | It **hasn't posted in 6 months** | 004 |
| Following → Faves | Its **last 3 posts read in a row**, or **4 of its last 5** | 008 |
| Background → Following | **2 of its posts read from a digest within 30 days** | 008 |
| Stream → Following | It posts **less than once a day for 3 weeks** | 008 |
| Any → Stream | It posts **more than about 5 times a day** | 004 |
| One step up | Its **last 2 ratings both 👍** | 009 |
| One step down | Its **last 2 ratings both ☹** | 009 |

- Paused is never suggested back up; resume by hand on Curate. 👍👍 on Faves, or ☹☹ on Background,
  suggests nothing.
- **Cooldowns:** no layer suggestion for a feed within 21 days of a manual layer change or a "Not
  now". "Never" lasts until reset on Curate.
- **Where they show:** one card at a time at the bottom of Home, with dots and "Next →" showing more
  are waiting (the dots stop at 5), and the full list on Curate. Never a pop-up.
- **Overload:** when more than `SUGGESTION_BACKLOG` (5) are waiting, Home's card becomes one prompt
  about the pile ("9 suggestions are waiting, 6 of them moves to Following. Review them on Curate?").
- Counts only see the last 180 days of posts (013). Constants live in one place, `suggest.py`.

## 4. Screens

> **Archived (022).** This section describes the standalone app, frozen as release `v0.1.0`. niceflux
> now lives inside Nextflux (021); its screens are being redesigned there. The data behind each
> screen carries over.

### 4.0 First run (020)

Before Home, a **Set up** screen proposes a layer for every feed from the last 180 days in Miniflux,
using the suggestion rules: already paused → Paused; more than about 5 posts a day → Stream; last 3
read in a row, or 4 of the last 5 → Faves; at least 3 posts and none read one at a time →
Background; the rest → Following. Grouped by layer, each feed with its reason and a selector. "Use
these" applies them; "All in Following" skips. Hidden feeds aren't proposed. At the same time
niceflux backfills `miniflux_read_log` from Miniflux's past reads, so suggestions have history from
day one. Setup layers don't start the cooldown. Curate offers "Propose layers again".

### 4.1 Navigation (012)

No tab bar or sidebar. **Home is the hub.** The Stream line and the Digests card open their pages,
Curate (and Talking about, when set) is a link in Home's header, and a blog name opens its page.
Every other page has a "‹ Home" link and its own hash route, since an installed PWA has no back
button. On desktop, Stream, a digest or a blog page replaces the list pane and posts still open on
the right; Curate takes the full width.

### 4.2 Home (003, 004)

Top to bottom:

0. **Header:** "niceflux", a ↻ manual sync (019) with "synced 4 min ago" beside it, and the Curate
   link.
1. **Search box.** Typing "dyn" filters blogs by name, instantly, in the browser.
2. **Faves:** each Faves blog with unread posts among its `FAVES_RECENT_POSTS` (3) most recent,
   listing just those posts. A Faves blog with none drops into Following, marked ★, until it posts
   again.
3. **Following:** one line per blog (name, latest title, "3d ago"). Blogs with unread posts first,
   then the rest by latest post, faded. Long, so it shows part at a time ("Show more").
   A blog with no posts left in the 180-day window shows as "nothing in 6 months" at the bottom.
4. **Stream line:** "Stream · updated 4 min ago". Never a count.
5. **Digests card:** This week and Last week for each category, and "Older weeks".
6. **One suggestion card** (§3.3).

### 4.3 Post rows (011)

- A row shows the title and reading time. A Faves blog heading shows its name and the age of its
  latest post. 👍/☹ are in the reader only.
- **Desktop:** hovering (or keyboard focus) shows ✕ (dismiss) and ⋯ on a post, and "Dismiss N" on a
  Faves blog heading, which dismisses the posts it shows.
- **Mobile:** swipe a post or a blog heading left to dismiss. Long-press for the menu.
- **Menu:** Dismiss, Open original ↗, Open in Nextflux ↗ (when `NEXTFLUX_URL` is set, linking to
  `/feed/{feed_id}/article/{entry_id}`).
- **Undo:** every dismiss shows an Undo toast for a few seconds. The write to Miniflux and the
  `dismiss` event wait until it closes.

### 4.4 Reader (005)

- Content comes from Miniflux's `GET /v1/entries/{id}`, so `http` images arrive through Miniflux's
  media proxy (013). niceflux cleans it again with an allowlist and shows it in a sandboxed
  `<iframe srcdoc>` with scripts off, with basic styles for text, images, code, quotes and tables.
- **Desktop:** list on the left, post on the right. **Mobile:** full-screen, and back returns to the
  list at the same scroll position.
- Toolbar: Open original ↗, Dismiss, 👍, ☹ (and Next on mobile). Open original opens a new tab,
  which an installed PWA shows as an in-app browser sheet.
- **Summary-only feeds:** when the content is very short, say so and offer Open original.

### 4.5 Stream (004, 017)

Posts from Stream feeds, newest first, from the last `STREAM_DAYS` (2). Each row shows the title,
blog and age. Read posts look read. Same row controls as §4.3.

### 4.6 Digests (004)

One digest per Miniflux category per week, covering every feed in the category except Stream,
Paused and hidden feeds. Posts are grouped by blog. Weeks run **Sunday to Saturday** in your
Miniflux profile's timezone (018). **This week** is partial and fills up as posts arrive; when
Saturday ends it becomes **Last week**. Older weeks are listed by date, as far back as Miniflux
still has posts (180 days). Opening a post from a digest records the source, for
the Background → Following trigger.

### 4.7 Blog page

Every post Miniflux still has for the feed, newest first, with read state. A layer selector, and
the counts behind any suggestion ("you read 4 of the last 12").

### 4.8 Curate

- **Feeds:** every feed in one table: name, category, layer selector, last posted, posts in the last
  30 days, recent posts read. Pause, resume and unsubscribe (with a confirm). Hidden feeds greyed.
- **Suggestions:** the full list, with the same Accept / Not now / Never.
- **Setup:** "Propose layers again" (020).
- **Account:** sign out, and "Sign out everywhere".

### 4.9 Talking about (optional)

linkflux's ranked links, from `LINKFLUX_URL/api/links`. The link on Home is hidden when the setting
is unset or linkflux is unreachable.

## 5. How it works

```
                 ┌──── read-only SQL ────▶ Miniflux tables: entries, feeds, categories, schema_version
 niceflux ───────┤
 (FastAPI + PWA) ├──── Miniflux API ─────▶ /v1/me, /v1/entries (content, mark read), /v1/feeds (refresh, pause)
                 ├──── read/write SQL ───▶ niceflux schema
                 └──── optional HTTP ────▶ linkflux /api/links
```

### 5.1 Reading Miniflux's database

All SQL against Miniflux's tables lives in one module, `niceflux/miniflux_db.py`.

- **Tables (read-only):** `entries` (`id, user_id, feed_id, title, url, author, reading_time,
  published_at, created_at, changed_at, status, starred`), `feeds` (`id, user_id, category_id,
  title, feed_url, site_url, disabled, hide_globally`), `categories` (`id, user_id, title,
  hide_globally`), `schema_version`. Checked against Miniflux 2.3.6 (013).
- **User scope:** every query filters by `user_id`, from `GET /v1/me` at startup. The same call
  gives the timezone used for digest weeks (018).
- **Schema guard:** read `schema_version` at startup. If it's outside the range the tests cover, log
  a warning and keep going. If a query fails on a missing column, say "Miniflux schema changed" in
  `/healthz` and the UI.
- **180-day memory (013):** Miniflux deletes old posts. niceflux asks for
  `CLEANUP_ARCHIVE_READ_DAYS=180` (unread posts already last 180 days), and works within that window.
- **Indexes:** "last N per feed" is a `LATERAL` join on `published_at`. niceflux adds no indexes to
  Miniflux's tables.
- Post content is read through the API, not the table (§4.4).

### 5.2 Data model (`niceflux` schema)

```sql
-- One row per Miniflux feed, holding only what niceflux owns. Titles and categories are read live.
CREATE TABLE niceflux.feeds (
  miniflux_feed_id  bigint PRIMARY KEY,
  feed_url          text NOT NULL,          -- re-match after unsubscribe/resubscribe (new id)
  layer             text NOT NULL DEFAULT 'following'
                    CHECK (layer IN ('faves','following','background','paused','stream')),
  layer_before_pause text,                  -- restored on resume
  layer_set_at      timestamptz,
  layer_source      text,                   -- 'manual' | 'suggestion' | 'miniflux' | 'setup'
  never_suggest     boolean NOT NULL DEFAULT false,
  first_seen        timestamptz NOT NULL DEFAULT now(),
  gone_at           timestamptz             -- set when the feed disappears from Miniflux
);
CREATE INDEX feeds_feed_url_idx ON niceflux.feeds (feed_url);

CREATE TABLE niceflux.post_state (
  entry_id      bigint PRIMARY KEY,         -- Miniflux entry id
  feed_id       bigint NOT NULL,
  opened_at     timestamptz,
  dismissed_at  timestamptz,
  rating        smallint CHECK (rating IN (-1, 1)),
  rated_at      timestamptz,
  read_ms       integer                     -- time open in the reader
);

CREATE TABLE niceflux.events (               -- 010
  id        bigserial PRIMARY KEY,
  entry_id  bigint NOT NULL,
  feed_id   bigint NOT NULL,
  kind      text NOT NULL,                  -- open|read_time|open_original|rate|dismiss
  source    text,                           -- home|stream|digest|blog (where the post was opened)
  value     integer,
  at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX events_feed_at_idx ON niceflux.events (feed_id, at);

CREATE TABLE niceflux.miniflux_read_log (    -- 007: reads seen in Miniflux
  entry_id    bigint PRIMARY KEY,
  feed_id     bigint NOT NULL,
  changed_at  timestamptz NOT NULL,         -- entries.changed_at when first seen read
  bulk        boolean NOT NULL              -- part of a group of >= BULK_READ_MIN
);
CREATE INDEX miniflux_read_log_feed_idx ON niceflux.miniflux_read_log (feed_id, changed_at);

CREATE TABLE niceflux.suggestions (
  id            bigserial PRIMARY KEY,
  feed_id       bigint NOT NULL,
  from_layer    text NOT NULL,
  to_layer      text NOT NULL,
  trigger       text NOT NULL,              -- which row of §3.3
  evidence      jsonb NOT NULL,             -- the counts, the posts behind them, the sentence shown
  status        text NOT NULL DEFAULT 'pending',  -- pending|accepted|later|never
  snooze_until  timestamptz,
  created_at    timestamptz NOT NULL DEFAULT now(),
  resolved_at   timestamptz
);

CREATE TABLE niceflux.sessions (             -- 015
  id          text PRIMARY KEY,             -- random, stored in the cookie
  created_at  timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz NOT NULL
);

CREATE TABLE niceflux.state (key text PRIMARY KEY, value text NOT NULL);  -- poller checkpoints etc.
```

**Retention:** `events` keeps 180 days, matching Miniflux. Post state for posts Miniflux has
deleted is pruned monthly. Expired sessions are deleted daily.

### 5.3 Background jobs

asyncio tasks in the same process (014):

- **Feed sync** (at startup and every 10 min): add new Miniflux feeds as Following. If a row with
  the same `feed_url` has `gone_at` set, move it to the new id and clear `gone_at`, so the layer
  survives a resubscribe. Stamp `gone_at` on feeds that disappeared; delete them after 90 days. Mirror
  Miniflux's `disabled` into Paused and back.
- **Read poller** (every few minutes): find posts that became read since the last checkpoint, group
  them by `changed_at`, and record them in `miniflux_read_log` (007).
- **Suggestion engine** (hourly, and shortly after a rating): evaluate §3.3 and write suggestions.
- **Manual sync** (019, the ↻ on Home): ask Miniflux to refresh all feeds (`PUT /v1/feeds/refresh`,
  which runs in the background), run feed sync and the read poller, then run the poller again after
  about 10 s. A second request within a minute skips the Miniflux refresh.

### 5.4 HTTP API

| Method & path | Purpose |
|---|---|
| `POST /login`, `POST /logout` | Sign in with Miniflux credentials, sign out (015) |
| `GET /api/session` | Signed in? Plus what the app needs: `nextflux_url`, whether linkflux is set |
| `POST /api/sessions/revoke` | Sign out everywhere |
| `GET /api/home` | Faves blogs and their posts, Following, Stream line, digests card, top suggestion |
| `GET /api/setup`, `POST /api/setup` | First run (020): the proposed layers with reasons; apply a list of `{feed_id, layer}` |
| `POST /api/sync` | Manual sync (019). Returns when niceflux's own sync is done; the client reloads after ~10 s |
| `GET /api/stream` | Stream posts from the last `STREAM_DAYS` |
| `GET /api/digests`, `GET /api/digests/{category_id}?week=YYYY-MM-DD` | Weeks and categories available; one digest (`week` is its Sunday) |
| `GET /api/blogs/{feed_id}` | The feed's posts, layer and counts |
| `PUT /api/feeds/{feed_id}/layer` | `{layer}`. Pausing or resuming also calls Miniflux. Starts the cooldown |
| `DELETE /api/feeds/{feed_id}` | Unsubscribe in Miniflux (the UI confirms first) |
| `GET /api/curate` | All feeds with layer, category, last post, volume, recent reads, hidden flag |
| `GET /api/posts/{entry_id}/content` | Cleaned HTML from Miniflux's API (§4.4) |
| `POST /api/posts/read` | `{entry_ids}`. Marks read in Miniflux (after `BOUNCE_MS` or Open original) |
| `POST /api/dismiss` | `{posts: [{id, feed_id}], source}`. Marks read in Miniflux in one call and logs a `dismiss` for each (sent after Undo closes) |
| `PUT /api/posts/{entry_id}/rating` | `{rating: 1 \| -1 \| 0, feed_id}` |
| `POST /api/events` | Batched events, sent with `navigator.sendBeacon` |
| `GET /api/suggestions`, `POST /api/suggestions/{id}/{accept\|later\|never}` | Suggestions |
| `GET /api/talking` | Proxy to linkflux when `LINKFLUX_URL` is set, else 404 |
| `GET /healthz` | Database, Miniflux API, schema guard, time of the last sync |

### 5.5 Front end

- Plain JavaScript, CSS and HTML, no build step (014): `static/app.html`, `static/app.js` (hash
  router, views, gestures, event batching), `static/sw.js`, `static/manifest.webmanifest`, icons
  (192, 512, maskable). `/sw.js` is served from the root so it covers the whole app.
- Plain and grey for the prototype, with dark mode. Visual style is refined later (000, step 8).
- **Service worker:** cache-first for the app shell, network-first for reads, keeping the last
  response so the app opens instantly and works read-only offline.

### 5.6 Sign-in (015)

- `/login` checks the username and password with Miniflux's `GET /v1/me` (HTTP Basic auth). Only the
  user `MINIFLUX_API_KEY` belongs to can sign in. The password is never stored.
- A session is a random id in an `HttpOnly; Secure; SameSite=Lax` cookie, valid for 90 days. Every
  route except `/login`, `/healthz` and the static shell needs one. Failed logins are rate-limited.
- Changing the Miniflux password doesn't end existing sessions; use "Sign out everywhere".
- Doesn't work if Miniflux runs with `DISABLE_LOCAL_AUTH`, since its API then refuses Basic auth.

### 5.7 Deployment (016)

- Copied from linkflux: `python:3.12-slim`, non-root, `/healthz` healthcheck. GitHub Actions runs
  pytest against Postgres 17, then publishes `ghcr.io/ty-fi/niceflux` (amd64 and arm64) tagged
  `latest`, by version and by commit.
- Behind the same reverse proxy as Miniflux and Nextflux, on its own hostname, over HTTPS (the PWA
  and the `Secure` cookie need it).
- It must share Miniflux's Postgres. A one-shot `niceflux-db-init` service (016) runs on every
  `docker compose up`, after Miniflux is healthy (so its tables exist), as the Postgres superuser.
  It creates a least-privilege `niceflux` role if missing, sets its password from `.env`, makes it
  the owner of the `niceflux` schema, and grants `SELECT` on `entries`, `feeds`, `categories` and
  `schema_version`. Every statement is safe to repeat. The same SQL is in `deploy/init-niceflux.sql`
  for running by hand. niceflux itself starts only after it succeeds.
- `deploy/docker-compose.yml` is an example stack (Postgres, Miniflux, Nextflux, `niceflux-db-init`,
  niceflux) to merge into your own. niceflux's part:

  ```yaml
  niceflux:
    image: ghcr.io/ty-fi/niceflux:dev   # :latest once it reaches main
    depends_on:
      niceflux-db-init:
        condition: service_completed_successfully
    ports:
      - "8082:8000"
    restart: unless-stopped
    environment:
      DATABASE_URL: postgresql://niceflux:${NICEFLUX_DB_PASSWORD}@db/miniflux
      MINIFLUX_URL: http://miniflux:8080
      MINIFLUX_API_KEY: ${NICEFLUX_MINIFLUX_API_KEY}
      NEXTFLUX_URL: https://nextflux.example.com   # public URL, for "Open in Nextflux" links
  miniflux:
    environment:
      CLEANUP_ARCHIVE_READ_DAYS: 180   # keep read posts as long as unread ones (013)
  ```

- In Nextflux, leave "mark as read on scroll" off. It sends one call per post, so posts you scroll
  past would count as read (013).

### 5.8 Settings

| Env | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | required | Miniflux's Postgres, as the `niceflux` role |
| `MINIFLUX_URL`, `MINIFLUX_API_KEY` | required | Miniflux's API |
| `NEXTFLUX_URL` | unset | Nextflux's public URL. Enables "Open in Nextflux" |
| `LINKFLUX_URL` | unset | Enables the Talking about page |
| `FAVES_RECENT_POSTS` | `3` | How many of a Faves blog's newest posts are checked for unread ones |
| `FAVES_DAYS` | `7` | A post leaves Faves after this many days unread |
| `STREAM_DAYS` | `2` | How long posts stay on the Stream page |

Trigger counts, `BOUNCE_MS`, `BULK_READ_MIN` and `SUGGESTION_BACKLOG` are constants in `suggest.py`,
not settings.

## 6. Prototype build plan

Each milestone leaves something usable. Tests run with pytest against a real Postgres loaded with a
fixture of Miniflux's tables; Miniflux API calls go through a mocked `httpx` transport.

**M0 · Skeleton**
- Repo layout copied from linkflux: `niceflux/` (`config.py`, `db.py`, `miniflux_db.py`,
  `miniflux_api.py`, `main.py`), `pyproject.toml`, requirements, Dockerfile, CI, `deploy/`.
- `niceflux` schema migration, feed sync (including resubscribe and Paused mirroring), schema guard,
  `/healthz`.
- Tests: user scoping, hidden feeds, the 180-day window, resubscribe re-matching.

**M1 · Read on your phone**
- Sign-in and sessions.
- Home: search, Faves, Following, ★ blogs, "nothing in 6 months".
- Reader: content from the API, cleaned, sandboxed, two panes on desktop, full-screen on mobile.
  Marks read after `BOUNCE_MS` or on Open original. Open in Nextflux.
- First-run setup (020): history from Miniflux (one-at-a-time vs bulk reads, posting rates), the
  proposals, the review screen, and backfilling `miniflux_read_log`. Layers can also be set by hand
  from a simple selector. The ↻ manual sync (019). Manifest and icons so it
  installs.
- Tests: each setup rule and its precedence, bulk vs one-at-a-time history, Home ordering and Faves rules (`FAVES_RECENT_POSTS`, `FAVES_DAYS`), sign-in, the mark-read
  call.

**M2 · Dismiss and signals**
- Post-row gestures: hover on desktop, swipe on mobile, menu, Undo toast. Dismiss a post or a blog.
- Events (with `source`), 👍/☹ in the reader, the read poller and bulk-read grouping.
- Tests: bulk grouping by `changed_at`, dismiss after Undo, events.

**M3 · The other places**
- Stream, Digests (this week and older), the blog page, Curate (feed table, pause, resume,
  unsubscribe, hidden feeds, sign out everywhere). Talking about, if set.
- Tests: digest grouping, exclusions and week boundaries (Sunday start, the profile's timezone),
  Stream window, pause and resume round trip.

**M4 · Suggestions**
- `suggest.py`: every trigger in §3.3, cooldowns, "Never". The card on Home with dots and Next, the
  list on Curate, the overload prompt.
- Tests: table-driven fixtures for each trigger, cooldowns, and that nothing moves without Accept.

**M5 · Offline and install**
- Service worker. Install and test on Android Chrome and iOS Safari through the reverse proxy.

**Refined by using the prototype** (000): the views' layout (step 4), suggestion wording, the
overload prompt and the new-feed Stream prompt (step 6), and visual style (step 8).

## 7. After the prototype

- **Rules and saved searches** (parked in 000). A rule is roughly `(feed or all, field, op, value) →
  hide or send to digest`, applied when posts are listed so nothing is lost, with hidden posts shown
  on the blog page with their reason. niceflux would suggest rules from ☹ ratings (for example,
  repeated title words), and saved searches would lift matching posts into Faves. Open items: what a
  rule can do, how suggestions are found, reviewing rules that misfire, editing, and whether a rule
  is suggested before a ☹☹ demotion when the posts share a pattern (009).
- **Reader polish:** footnote pop-ups, resume position, math and large tables, offline caching of
  read posts, keyboard navigation, having Miniflux fetch full content for summary-only feeds.
- **Other ideas:** an offline rating queue, an Android share target to subscribe to a blog (writes to
  Miniflux, so decide then).

## 8. Open questions

- **Starting values:** trigger counts and `BOUNCE_MS` are guesses until real use. Curate shows the
  raw counts so they're easy to tune.
- **Multi-device:** state is on the server, so phone and desktop share it, with last write wins.

To watch in the prototype: whether swipe-to-dismiss is easy to discover (011), whether Stream and
Digests feel buried at the bottom of Home (012), and whether 180 days is enough for rare posters
(013).

## 9. Non-goals

- Replacing Miniflux for fetching, subscription management or full-text search.
- Writing layers or rules into Miniflux categories or filters, or writing to Miniflux's tables.
- Any dependency on linkflux beyond the optional Talking about page.
- Opaque ranking. Every suggestion has a one-sentence, numeric explanation.
- Multi-user support.
