# niceflux: design spec

Status: **the Nextflux overlay is built (O1–O4); suggestions (M4) are next** ·
updated 2026-12-17. Each decision is recorded in
`docs/decisions/` (001–030), and the process is in `000-process-and-scope.md`. Where this spec and a
decision record disagree, the later decision wins; please fix the spec.

niceflux adds a calmer way of browsing to [Nextflux](https://github.com/electh/nextflux), the
[Miniflux](https://github.com/miniflux/v2) reader: no unread counts, no firehose. Feeds sit in layers
that you move up and down, and niceflux suggests moves for you to approve. It runs in front of stock
Nextflux and adds itself to Nextflux's own interface (021), on desktop and mobile.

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
| Role | A calmer front page and feed curation for Nextflux, which stays the reader. Reading anywhere (Nextflux, Miniflux) counts. | 000, 021 |
| Where it lives | **Inside stock Nextflux**, no fork. niceflux sits in front of Nextflux on its hostname, passes it through, and adds one script. The standalone app is archived as `v0.1.0`. | 021, 022, 028 |
| On/off | A per-device switch, a server switch (`NICEFLUX_OVERLAY=off`), and a self-pause if Nextflux's page changes. | 028 |
| Relationship to linkflux | Fully separate: own repo, container, schema and database role. Deployment is copied from it. | 000, 016 |
| Where posts come from | Read directly from Miniflux's Postgres tables (read-only). niceflux keeps no copy of posts. | 000 |
| Read state | Miniflux's `entries.status`. A post read anywhere counts. | 001 |
| Writing to Miniflux | Through its API only: marking posts read, pausing or unsubscribing a feed (when you confirm). | 001, 004 |
| Layers | Faves, Following, Background, Paused, and Stream beside them. Kept in niceflux only. | 004 |
| niceflux's views | One sidebar item; Nextflux's floating bar switches **Home · Digests · Stream**. Home: Faves posts as Nextflux cards, Following one line per blog. No unread counts. | 003, 024 |
| Digests | One per Miniflux category per week, Sunday to Saturday. This week fills up, then becomes Last week. | 004, 018 |
| Reading | In Nextflux's reader. 👍/☹ join its toolbar; the feed's layer is a chip by the feed's name. | 021, 025 |
| Signals | Plain counts: reads, skips (dismisses and bulk reads), 👍/☹. No engagement score. | 006–010 |
| Suggestions | niceflux suggests, you approve. Nothing moves without a tap. | 006 |
| Dismissing | In niceflux's lists: a right-click / long-press menu in Nextflux's style, plus swipe on a phone, with Undo. Following lines dismiss the post they show. | 029, 044 |
| A feed's page | Nextflux's feed view, with a niceflux strip: the layer and the reading record. | 023 |
| Setup and Curate | A niceflux settings window in Nextflux's Settings style: Feeds (sortable), Setup, Account. Opens itself on first run. | 020, 027, 030 |
| Post history | Miniflux keeps posts for 180 days (`CLEANUP_ARCHIVE_READ_DAYS=180`). | 013 |
| Stack | Python (FastAPI, psycopg, plain SQL), plain JavaScript with no build step, one container. | 014 |
| Sign-in | Borrowed from Nextflux's stored account, checked with Miniflux; niceflux's own form as a fallback. | 015, 026 |
| Deployment | Like linkflux: ghcr image built by GitHub Actions, beside Miniflux and in front of Nextflux, behind HTTPS. | 016, 028 |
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
| **Paused** | Paused in Miniflux (`disabled: true`): it stops fetching but keeps its posts. Hidden everywhere except the settings window's Feeds. |
| **Stream** | Beside the chain, for frequent posters. A page you visit on purpose, newest first. Posts drop off after `STREAM_DAYS` (7). Left out of the digests. |

The chain runs **Faves → Following → Background → Paused → Unsubscribed**. Unsubscribing
(`DELETE /v1/feeds/{id}`, which also deletes the feed's posts in Miniflux) is a separate action in
the settings window's Feeds (027) that asks you to confirm.

**Paused** stays in step with Miniflux. Pausing in niceflux calls `PUT /v1/feeds/{id}` with
`disabled: true`. A feed disabled in Miniflux shows as Paused in niceflux, and niceflux remembers its
previous layer so resuming (in either app) puts it back.

**Hidden feeds** (017): a feed with `hide_globally`, or in a category with `hide_globally`, is
hidden from Home, the Stream and the digests, and gets no suggestions. The settings window lists it,
greyed, as "hidden in Miniflux". Nextflux hides these feeds too.

### 3.2 Reading and skipping

- **Read** means read in Miniflux, wherever it happened (001), one post at a time (007).
- Posts are read in **Nextflux's reader**, which marks a post read as soon as it opens (021). The
  10-second bounce guard (006) only applied to niceflux's own reader, which is archived; the read
  poller records every one-at-a-time read.
- A **skip** is a dismiss in niceflux's lists (002, 029), or a post marked read in bulk anywhere
  (007), including Nextflux's "Mark above as read" and "Mark all as read". A single "Mark as read" in
  Nextflux's own views looks like a read. Skips are marked read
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

- Paused is never suggested back up; resume by hand in the settings window. 👍👍 on Faves, or ☹☹ on
  Background, suggests nothing.
- **Cooldowns:** no layer suggestion for a feed within 21 days of a manual layer change or a "Not
  now". "Never" lasts until reset in the settings window.
- **Where they show:** one card at a time at the bottom of Home, with dots and "Next →" showing more
  are waiting (024); and on the feed it's about, where the feed strip opens by itself to show it
  (023). Never a pop-up. Where the full list lives is decided with M4 (§8).
- **Overload:** when more than `SUGGESTION_BACKLOG` (5) are waiting, Home's card becomes one prompt
  about the pile ("9 suggestions are waiting, 6 of them moves to Following. Review them?").
- Counts only see the last 180 days of posts (013). Constants live in one place, `suggest.py`.

## 4. Inside Nextflux

niceflux draws itself into stock Nextflux (021). Everything not described here is Nextflux, unchanged.
The standalone app's screens are archived with `v0.1.0` (022); its server side carries over.

### 4.1 How it appears (024, 028)

- **One item, "niceflux"**, in Nextflux's sidebar above "Articles" (on a phone, in its drawer), with
  a ⚙ that opens the settings window (§4.8).
- **Picking it** fills Nextflux's article column (on a phone, the screen) with niceflux's views, and
  **Nextflux's floating bar** switches between **Home · Digests · Stream**. Nextflux's own views keep
  their Starred · Unread · All.
- **Posts open in Nextflux's reader**, which marks them read. Posts Nextflux hasn't synced on that
  device open the original instead.
- **Off switches:** "Turn off niceflux on this device" (settings window, Account) leaves only a muted
  "niceflux · off" item to turn it back on; `NICEFLUX_OVERLAY=off` turns it off for every device.
- **Self-pause:** if the Nextflux landmarks the overlay needs are missing (a Nextflux update moved
  them), it stays out of the way and shows "niceflux paused: Nextflux changed".

### 4.2 Home (003, 004, 024)

No unread counts. ↻ sync in the header (019).

1. **Faves:** each unread Faves post as Nextflux's own article card (feed, title, reading time,
   excerpt, image): unread posts among each Faves blog's `FAVES_RECENT_POSTS` (3) newest, fetched in
   the last `FAVES_DAYS` (7). A Faves blog with none drops into Following, marked ★, until it posts
   again.
2. **Following:** one line per blog: icon, name, and its newest unread post's title and age (043),
   sorted by that post; blogs with nothing unread among their newest 3 after them, faded, showing
   their newest post. Blogs with nothing left in Miniflux's 180 days last, "nothing in 6 months".
3. **One suggestion card** (§3.3).

### 4.3 Digests (004, 018, 039, 040, 042)

One digest per Miniflux category per `DIGEST_WEEKS` (2) weeks (042), Sunday to the second Saturday in
your Miniflux profile's timezone, labelled by its dates,
covering every feed in the category except Stream, Paused and hidden feeds. **The Digests list has
one row per category** (039), sorted by name, with its newest digest's dates; clicking a row opens
that digest, and its ⌄ opens the row to its 3 most recent digests ("See more": up to 9). **A digest is
a page** (030): on desktop in the reader pane, beside the list, and on a phone in place of it. The
page groups stories by blog; each story is its title and a small thumbnail (033, 037). **The first
click on a story opens it in place to the start of its text** (040); a second click, or Read, opens
it in the reader. Opening a post from a digest records the source, for the Background → Following
trigger.

### 4.4 Stream (004, 017, 041)

**The Stream list has one row per category with Stream feeds**, sorted by newest post. Clicking a
row draws that category's page, like a digest: its feeds by name. Clicking a feed opens it to its
posts from the last `STREAM_DAYS` (7), newest 10 first ("Show older" for the rest), grouped by day,
each with a thumbnail and the start of its text. Read posts faded; no counts.

### 4.5 Dismissing in niceflux's lists (029)

- **Right-click (desktop) or long-press (phone)** on a post in Home, a digest or the Stream opens a
  menu in Nextflux's style: **Dismiss**, **Dismiss this blog's posts (N)** (Faves cards and
  Following lines), **Open feed**.
- **Swipe a post left** on a phone to dismiss it. On a Following line that's the post the line
  shows; the line then moves on to the blog's next unread post (044).
- **Undo** toast after every dismiss; the write to Miniflux and the `dismiss` event wait until it
  closes.

### 4.6 Reader controls (025)

- **👍 and ☹** join Nextflux's toolbar pill, before its Unread and Star. Tapping the active one clears
  the rating.
- **The feed's layer** is a chip after the feed's name at the top of the article ("Pell's Almanac ·
  Faves ▾"). Menu: Faves, Following, Background, Stream, "Pause in Miniflux…" (confirm), "Open feed".
- No Dismiss in the reader.

### 4.7 The feed strip (023)

On a single feed's view in Nextflux (`/feed/{id}`), under Nextflux's header:

- **Closed:** the layer chip, squares for its recent posts (read one at a time, cleared in bulk,
  dismissed, unread; newest first; up to 10), and "5 of 8".
- **Opened (▾):** a one-tap layer control (Faves, Following, Background, Stream), a sentence ("You read
  5 of its last 8 posts, one at a time"), and Open site ↗. Paused is in the chip's menu.
- **A suggestion about this feed** opens the strip by itself, with Move / Not now / Never.

### 4.8 The settings window (027)

Opened by the ⚙ on niceflux's sidebar item (on a phone, from Home's header). Styled like Nextflux's
Settings; a full-screen sheet on a phone.

- **Feeds:** every feed with its category, last post, posts in 30 days, reading squares, layer menu,
  and unsubscribe (with a confirm). Filters by layer. Sorts by name (default), most frequent or most
  read, either way round (030). Hidden feeds greyed, always last.
- **Setup:** "Propose layers again". **On first run the window opens here by itself:** niceflux
  proposes a layer for every feed from Miniflux's history (020): already paused → Paused; more than
  about 5 posts a day → Stream; last 3 read in a row, or 4 of the last 5 → Faves; at least 3 posts
  and none read one at a time → Background; the rest → Following. "Use these" applies them; "All in
  Following" skips. It also backfills the read log. Setup layers don't start the cooldown.
- **Account:** sign out of niceflux, sign out everywhere, and the per-device on/off switch.

### 4.9 Signing in (015, 026)

- The overlay borrows **Nextflux's stored account** (`accounts:v1` in local storage: an API token, or
  a username and password) and sends it to niceflux once. niceflux checks it with Miniflux and only
  accepts the user its own API key belongs to; then it sets a 90-day session cookie.
- Signing out of Nextflux (its `nextflux:logout` event) signs out of niceflux.
- **Fallback:** a small sign-in form in niceflux's column. Until signed in, the reader controls and
  feed strip stay hidden.

## 5. How it works

```
 browser ──HTTPS──▶ niceflux ──┬── /niceflux/* ───────▶ niceflux's API, overlay.js, overlay.css
 (Nextflux's                   └── everything else ───▶ Nextflux container (stock); HTML gets
  hostname)                                              <script src="/niceflux/overlay.js">
 Nextflux in the browser ─────────────── Miniflux API ──▶ Miniflux (directly, as before)

 niceflux ─┬── read-only SQL ────▶ Miniflux tables: entries, feeds, categories, schema_version
           ├── Miniflux API ─────▶ /v1/me, /v1/entries (mark read), /v1/feeds (refresh, pause, delete)
           └── read/write SQL ───▶ niceflux schema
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

Everything niceflux serves is under `/niceflux/`; every other path goes to Nextflux.

| Method & path | Purpose |
|---|---|
| `GET /niceflux/overlay.js`, `/niceflux/overlay.css` | The overlay (no session needed) |
| `POST /niceflux/login` | Sign in with Miniflux credentials: a username and password, or an API token (015, 026) |
| `POST /niceflux/logout`, `POST /niceflux/api/sessions/revoke` | Sign out; sign out everywhere |
| `GET /niceflux/api/session` | Signed in? |
| `GET /niceflux/api/home` | Faves posts, Following, the top suggestion, `needs_setup`, last sync |
| `GET /niceflux/api/digests`, `GET /niceflux/api/digests/{category_id}?week=YYYY-MM-DD` | Weeks and categories; one digest (`week` is its Sunday) |
| `GET /niceflux/api/stream` | Stream posts from the last `STREAM_DAYS` |
| `GET /niceflux/api/feeds/{feed_id}` | One feed's layer, reading record and any suggestion (the strip, the reader chip) |
| `PUT /niceflux/api/feeds/{feed_id}/layer` | `{layer}`. Pausing or resuming also calls Miniflux. Starts the cooldown |
| `DELETE /niceflux/api/feeds/{feed_id}` | Unsubscribe in Miniflux (the UI confirms first) |
| `GET /niceflux/api/curate` | Every feed for the settings window's Feeds |
| `GET /niceflux/api/setup`, `POST /niceflux/api/setup` | First run (020): proposals; apply a list of `{feed_id, layer}` |
| `POST /niceflux/api/sync` | Manual sync (019) |
| `POST /niceflux/api/dismiss` | `{posts: [{id, feed_id}], source}`, sent after Undo closes |
| `GET /niceflux/api/posts/{entry_id}/rating`, `PUT …` | `{rating: 1 \| -1 \| 0, feed_id}` |
| `POST /niceflux/api/events` | `open` events with their source, batched |
| `GET /niceflux/api/suggestions`, `POST /niceflux/api/suggestions/{id}/{accept\|later\|never}` | Suggestions (M4) |
| `GET /healthz` | Database, Miniflux, schema guard, last sync, and whether Nextflux answers |

### 5.5 The proxy and the overlay

- **The proxy:** niceflux streams every non-`/niceflux/` request to `NEXTFLUX_UPSTREAM` and back.
  For HTML responses (Nextflux serves the same `index.html` for every app route) it adds
  `<script type="module" src="/niceflux/overlay.js">`, unless `NICEFLUX_OVERLAY=off`. Nextflux's
  service worker caches that page, so the cached copy carries the script too.
- **The overlay:** plain JavaScript and CSS, no build step (014), `overlay.js` and `overlay.css`. It
  waits for Nextflux to draw, finds its landmarks (sidebar, article column, toolbar labels, feed
  header), and adds niceflux's pieces next to them, re-adding them when React redraws (a
  `MutationObserver`). It styles itself with Nextflux's own CSS variables, so themes and dark mode
  follow.
- **Navigation:** opening a post sets the address to `/feed/{feed_id}/article/{entry_id}` and tells
  Nextflux's router (`history.pushState` plus a `popstate` event), so Nextflux opens its own reader.
  The overlay watches the address to know which article or feed is showing.
- **Self-pause and switches:** §4.1.

### 5.6 Sign-in (015, 026)

- `POST /niceflux/login` checks the credentials with Miniflux's `GET /v1/me`: HTTP Basic auth for a
  username and password, `X-Auth-Token` for an API token. Only the user `MINIFLUX_API_KEY` belongs to
  can sign in. Nothing is stored but the session.
- A session is a random id in an `HttpOnly; Secure; SameSite=Lax` cookie with `Path=/niceflux`, valid
  for 90 days; niceflux stores only its SHA-256. Every `/niceflux/api` route needs one. Failed logins
  are rate-limited.
- Changing the Miniflux password doesn't end existing sessions; use "Sign out everywhere".
- Basic auth doesn't work if Miniflux runs with `DISABLE_LOCAL_AUTH`; an API token still does.

### 5.7 Deployment (016)

- Copied from linkflux: `python:3.12-slim`, non-root, `/healthz` healthcheck. GitHub Actions runs
  pytest against Postgres 17, then publishes `ghcr.io/ty-fi/niceflux` (amd64 and arm64) tagged
  `latest`, by version and by commit.
- **In front of Nextflux** (028): the reverse proxy points Nextflux's hostname at niceflux, which
  reaches the Nextflux container over the compose network (`NEXTFLUX_UPSTREAM`). Nextflux needs no
  published port. HTTPS is required (the `Secure` cookie). If niceflux is down, point the proxy
  straight back at Nextflux.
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
      NEXTFLUX_UPSTREAM: http://nextflux:3000      # the stock Nextflux container
  miniflux:
    environment:
      CLEANUP_ARCHIVE_READ_DAYS: 180   # keep read posts as long as unread ones (013)
  ```

- Nextflux can keep auto-updating (Watchtower): the overlay pauses itself if Nextflux's page changes.
- In Nextflux, leave "mark as read on scroll" off. It sends one call per post, so posts you scroll
  past would count as read (013).

### 5.8 Settings

| Env | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | required | Miniflux's Postgres, as the `niceflux` role |
| `MINIFLUX_URL`, `MINIFLUX_API_KEY` | required | Miniflux's API |
| `NEXTFLUX_UPSTREAM` | required | Where the Nextflux container answers, e.g. `http://nextflux:3000` |
| `NICEFLUX_OVERLAY` | `on` | `off` makes niceflux a pure pass-through to Nextflux |
| `FAVES_RECENT_POSTS` | `3` | How many of a Faves blog's newest posts are checked for unread ones |
| `FAVES_DAYS` | `7` | A post leaves Faves after this many days unread |
| `STREAM_DAYS` | `7` | How long posts stay on the Stream page |
| `DIGEST_WEEKS` | `2` | How many weeks each digest covers (042) |

Trigger counts, `BULK_READ_MIN` and `SUGGESTION_BACKLOG` are constants in `suggest.py`,
not settings.

## 6. Build plan

**Done, archived as `v0.1.0`** (022): M0 skeleton, M1 sign-in, setup, Home and reader, M2 dismiss and
signals, M3 the Stream, digests, blog pages and Curate, all as a standalone app. The server side
(feed sync, schema guard, sign-in, setup proposals, read poller, events, dismisses, ratings, and the
data for Home, digests, Stream and Curate) carries over.

Each overlay milestone leaves something usable. Tests: pytest against Postgres with a fixture of
Miniflux's tables, and scripted Chrome runs against a real Miniflux 2.3.6 and stock Nextflux.

**Built 2026-12-17: O1–O4**, checked end to end in Chrome against a real Miniflux 2.3.6 and stock
Nextflux, on desktop and a phone-sized touch screen. Not built yet from this plan: opening the
original when Nextflux hasn't synced a post (Nextflux shows its own "Article not found" with "Back to
list" instead), and the self-pause hasn't been seen against a real Nextflux change.

**O1 · Front door**
- Move niceflux's own routes under `/niceflux/`; the pass-through proxy to `NEXTFLUX_UPSTREAM`, with
  the script added to HTML; `NICEFLUX_OVERLAY`.
- `overlay.js`: find Nextflux's landmarks or self-pause; the sidebar item; the per-device switch.
- Sign-in by borrowing Nextflux's account, with the form as fallback (026).
- Remove the standalone front end. Check Nextflux's service worker caches the page with the script.

**O2 · niceflux's views**
- Home (Faves cards, Following lines, suggestion slot), Digests and Stream in Nextflux's column, with
  the floating bar. Posts open in Nextflux's reader; `open` events with their source.
- Dismiss: the menu, swipe on a phone, Undo (029).

**O3 · In Nextflux's own views**
- Reader controls: 👍/☹ in the toolbar pill, the layer chip by the feed's name (025).
- The feed strip on feed views (023).

**O4 · The settings window**
- Feeds, Setup (opens itself on first run), Account (sign out, the switch) (027).

**M4 · Suggestions**
- `suggest.py`: every trigger in §3.3, cooldowns, "Never". The card on Home, the feed strip, the full
  list, the overload prompt.

**Refined by using it:** suggestion wording, the overload prompt, the new-feed Stream prompt, and how
closely niceflux's pieces match Nextflux's look.

## 7. After the prototype

- **Rules and saved searches** (parked in 000). A rule is roughly `(feed or all, field, op, value) →
  hide or send to digest`, applied when posts are listed so nothing is lost, with hidden posts shown
  on the blog page with their reason. niceflux would suggest rules from ☹ ratings (for example,
  repeated title words), and saved searches would lift matching posts into Faves. Open items: what a
  rule can do, how suggestions are found, reviewing rules that misfire, editing, and whether a rule
  is suggested before a ☹☹ demotion when the posts share a pattern (009).
- **Readeck's read-later queue**: decided in 038 (a Readeck item on the niceflux tab).
- **Other ideas:** an offline rating queue, an Android share target to subscribe to a blog (writes to
  Miniflux, so decide then).

## 8. Open questions

- **Where the full list of suggestions lives** (overload prompt, "Never" resets): likely a section in
  the settings window. Decide with M4.
- **Starting values:** trigger counts are guesses until real use. The settings window shows the raw
  counts so they're easy to tune.
- **Multi-device:** state is on the server, so phone and desktop share it, with last write wins.

To watch: whether swipe-to-dismiss is easy to discover (011, 029), whether Faves cards push
Following too far down (024), whether 180 days is enough for rare posters (013), and how often a
Nextflux update makes the overlay pause (028).

## 9. Non-goals

- Replacing Miniflux for fetching, subscription management or full-text search.
- Writing layers or rules into Miniflux categories or filters, or writing to Miniflux's tables.
- Forking Nextflux. niceflux adds to stock Nextflux and can be switched off.
- Talking about (linkflux's links): parked (022).
- Opaque ranking. Every suggestion has a one-sentence, numeric explanation.
- Multi-user support.
