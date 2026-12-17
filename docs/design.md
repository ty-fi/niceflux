# niceflux: design spec

Status: **draft, agreed direction, not built yet** · 2026-12-16. Decisions are logged in
`docs/decisions/`; the plan to a prototype is in `000-process-and-scope.md`.

niceflux is a sidecar for [Miniflux](https://github.com/miniflux/v2). It's an installable web app
(PWA) for browsing your feeds on desktop and mobile without unread counts or a firehose. Feeds sit in
tiers that you promote and demote, and niceflux suggests tier changes and filter rules for you to
approve.

## 1. Problem

Miniflux (and Nextflux) present feeds the way most readers do: unread counts and a flat list of
recent posts. Dynomight's [*Feed readers have colossal screaming design issues*](https://dynomight.net/feed-readers/)
argues this is the core design failure:

- **Unread counts feel like chores** (1st law). Showing *when each blog last posted* is calmer.
- **A flat firehose lets prolific posters win** (2nd law). Open threads, podcast alerts and paywall
  teasers crowd out the rare, great writer.
- **Unsubscribe is the only noise control** (3rd law). Subscribing should have *levels*, so
  demoting a feed is cheap and reversible.
- **Rules are good, writing rules is not.** An algorithm should *suggest* rules ("you ☹'d 5 'Open
  Thread' posts from Alice; hide those?"). Filtered posts stay visible on that blog's page, with the
  reason they were hidden.
- **Offer several views with different tradeoffs** (5th and 6th laws).

## 2. Decisions made

| Question | Decision |
|---|---|
| Role | **Primary interface for browsing feeds and posts**, on desktop and mobile. Reading can happen elsewhere, but returning to the list must be fast. |
| Relationship to linkflux | **Fully separate**: own repo, container, schema and database role. No shared code. linkflux may be heavily revamped. |
| What tapping a post does | **Read it in niceflux** (decision 005), rendered from Miniflux's stored content. Desktop has two panes (list left, post right); mobile opens the post full-screen. "Open original ↗" is always one click away. |
| Where posts come from | **Read directly from Miniflux's Postgres tables** (read-only). niceflux keeps no copy of posts. |
| Where tiers and rules live | **niceflux only** (`niceflux` schema). Miniflux categories and filters are untouched. |
| Write-back to Miniflux | **Through the Miniflux API only**, never its tables: reading a post for 10 s in the reader (or tapping Open original) or dismissing it marks it read, and, when you confirm, a feed can be paused (`disabled: true`) or unsubscribed. |
| Read state | **Miniflux's `entries.status` is the source of truth for read/unread**, read directly from its tables. Reading a post anywhere (niceflux, Miniflux, Nextflux) counts. A post open in niceflux's reader for 10 s, or opened with Open original, is marked read through the API, so the two stay in step. A quicker bounce leaves it unread (decision 006). |
| Signals | **Plain counts** (decisions 006–010): posts read (in niceflux past a 10 s bounce guard, or one at a time anywhere in Miniflux), skips (dismisses and bulk reads), and 👍/☹ with their own trigger. No engagement score, impressions or scroll tracking. |
| Algorithm autonomy | **Suggest, user approves.** Nothing moves without a tap. |
| Access | **Reverse proxy + HTTPS**, and sign-in with your Miniflux username and password (decision 015). |
| linkflux link ranking | **Optional "Talking about" page**, via linkflux's read-only JSON API when `LINKFLUX_URL` is set. Hidden otherwise. |
| Stack | **Python (FastAPI, psycopg, plain SQL) and plain JavaScript with no build step**, in one container (decision 014). Background jobs run in the same process. |

## 3. Concepts

### 3.1 Layers (subscription levels)

> Decisions 003 and 004. Sections 4 onward still use the old Front / Regular / Digest / Shelf
> names and are updated as later design steps settle them.

Every feed sits in one layer:

| Layer | What it does | Demotion suggested when | Promotion suggested when (008) |
|---|---|---|---|
| **Faves** | Favorite blogs. Their unread posts appear at the top of Home right away. A post leaves Faves after **7 days on screen unread**. | **3 posts in a row** leave Faves unread | — |
| **Following** | One compact line per blog on Home. The default for new feeds. | **About a month** with no posts read from it | To Faves: its **last 3 posts read in a row**, or **4 of its last 5** |
| **Background** | Off Home. Still appears in its category's weekly digest (as every non-Stream feed does). | Rarely: only when the blog **hasn't posted in 6 months** | To Following: **2 of its posts read from digests within 30 days** |
| **Paused** | Paused in Miniflux through the API (`disabled: true`), so it stops fetching but keeps its posts. Hidden everywhere except Curate. | — | Never suggested; resume by hand on Curate |
| **Stream** | Beside the chain, not in it: for frequent posters. Posts stream in time order on a page you visit on purpose, with no read state, and expire after a day or two. | — | To Following: **under 1 post a day for 3 weeks** |

**Ratings** have their own trigger (decision 009): when a feed's last 2 rated posts are both 👍,
niceflux suggests moving it one step up; both ☹, one step down. This is independent of read counts.
Miniflux's ★ star is not a rating.

The demotion chain is **Faves → Following → Background → Paused → Unsubscribed**. Unsubscribing
(`DELETE /v1/feeds/{id}`, which also deletes the feed's stored posts in Miniflux) is a separate
action on Curate that asks you to confirm.

**Saved searches** also feed Faves: a post from any feed (including the Stream) that matches one
appears in Faves. Like blogs, a saved search whose last 3 matches left Faves unread gets a "retire
this search?" suggestion. Saved searches are designed with rules in step 1d.

**Reading** means a post is read in Miniflux, wherever that happened (Nextflux counts).
Dismissing doesn't count as reading.

### 3.2 Home and the digests

Home is a **list of blogs, not posts**, and nothing on it shows a number of unread posts.

1. **Faves:** each Faves blog with unread posts among its `FAVES_RECENT_POSTS` (3) most recent,
   listing just those unread posts, plus posts matching saved searches. A Faves blog with nothing
   unread there drops into Following until it posts again.
2. **Following:** one compact line per blog (name, latest title, "3d ago"). Blogs with unread posts
   first, then blogs with nothing unread, sorted by latest post and slightly faded. The list is
   long, so only part of it is shown at a time.
3. **Stream:** at most one quiet line ("Stream · updated 4 min ago"), never a count.
4. **Digests:** one **weekly digest per Miniflux category**, covering every feed in that category
   except Stream feeds. The latest week is easy to reach from Home; older weeks are archived and can
   be opened.
5. One suggestion card at a time, showing that more are waiting.

**Dismiss** marks posts read in Miniflux without opening them, and niceflux logs it as a dismiss
so it can tell "skipped" from "read" (decision 002). You can dismiss one post, or a whole Faves
blog, which dismisses exactly the posts currently shown for it.

### 3.3 Rules

A rule is `(scope: feed | all, field, op, value) → action`.

- Fields: `title`, `author`, `tag`, `reading_time` (Miniflux minutes), `url`.
- Ops: `contains` (case-insensitive), `regex`, `<`, `>`.
- Actions: `hide` (only on the blog page, shown with its reason) or `digest` (sent to Digest even
  when the feed is Regular or Faves).

Rules apply at query time, so editing a rule updates the views immediately and nothing is lost. A
blog's page has a "show hidden (4)" toggle, and each hidden post is labeled with the rule that hid it
and an inline edit/delete control.

### 3.4 Suggestions

The engine runs periodically, and after a rating, debounced. It writes **suggestions**, never
changes. Each suggestion carries its evidence in plain words and offers **Accept / Not now (30 days)
/ Never for this feed**. Suggestions appear as a quiet badge on the Curate link, and one at a time as
an inline card at the bottom of Home, which shows that more are waiting (decision 006). They never pop up as modals.

Suggestion kinds (evidence and thresholds are decided in step 1c, rules in 1d):

1. **Demote** one step down the chain in §3.1, using the triggers there. Example: "Pell's Almanac's
   last 3 posts left Faves unread. Move it to Following?"
2. **Promote** one step up, using the triggers in §3.1. Example: "You read each of Bob's last 3
   posts. Move Bob to Faves?" This favors rare
   posters on purpose, so they stop getting buried.
3. **Move to the Stream**, for feeds posting more than about 5 times a day. Example: "Small Engines
   posted 41 times this week. Move it to the Stream?"
4. **Retire a saved search** whose last 3 matches left Faves unread.
5. **Rule**. Example: "You ☹'d 5 of Alice's posts with 'Open Thread' in the title. Hide those?"
6. **Review a rule** that fires much more or much less often than expected. A soft ask, never a
   change. Example: "'heat pump' matched 23 posts this week and you read 2. Narrow it?"

## 4. Signals and scoring

### 4.1 Events captured by the PWA

| Event | When | Notes |
|---|---|---|
| `open` | User taps a post | Marks the post read in Miniflux once it has been open in the reader for `BOUNCE_MS`, or right away on Open original. A bounce leaves it unread. |
| `rate` | 👍 / ☹ / clear | Stored on `post_state` and as an event |
| `dismiss` | Dismissing a post, or a whole Front blog (one event per post shown) | Marks the post read in Miniflux. Kept separate from `open` so a skip never counts as a read. |
| `read_time` | Leaving the reader | `value` = ms the post was open. At `BOUNCE_MS` the post counts as read. |
| `open_original` | Tapping Open original | Counts as read right away and marks it read in Miniflux. |

Events are batched in the client and sent with `navigator.sendBeacon` to `POST /api/events`.

### 4.2 Plain-count triggers

> Decision 006. Which events count as "read", and the promotion triggers, are still being decided
> in step 1c.

- Every suggestion fires from a **plain count you can say in one sentence** ("you read 6 of its
  last 7 posts", "its last 3 posts left Faves unread"). There is no blended engagement score.
- Each suggestion's "Why" shows the posts behind it, read or not, oldest to newest.
- **Bounce guard:** a post open in niceflux's reader for under `BOUNCE_MS` (10 s) doesn't count as
  read. Reads in Nextflux or Miniflux can't be timed, so they count.
- **Bulk reads are skips** (decision 007). Posts marked read in one action ("Mark all as read",
  mark a feed or category read) share an identical `changed_at` in Miniflux. niceflux polls for new
  reads every few minutes, groups them by `changed_at`, and treats groups of `BULK_READ_MIN` (3) or
  more like a dismiss. It records each read in `niceflux.miniflux_read_log`, since starring a post later
  overwrites `changed_at`.
- **Cooldowns.** No layer suggestion within 21 days of a manual layer change or a "Not now" for that
  feed. "Never" is permanent until reset on Curate.
- A bounced post **stays unread in Miniflux** too. niceflux marks a post read only once it has been
  open in the reader for `BOUNCE_MS`, or when you tap Open original (reading elsewhere can't be
  timed).
- **Suggestion overload.** When more than `SUGGESTION_BACKLOG` (5) are waiting, Home's card becomes
  a meta-prompt instead: "9 suggestions are waiting, 6 of them moves to Following. Review them as a
  list on Curate?" Details are designed in step 6.
- Constants live in one place, `suggest.py`.

### 4.3 Rule mining

For each feed with ≥ 3 ☹ in 90 days:

- Compute normalized title n-grams (1–3 words, lowercased, stopwords removed) for ☹ posts and for
  posts that were opened-and-stayed or 👍'd.
- Suggest `title contains X` when X appears in ≥ 3 ☹ posts and in ≤ 10% of positive posts.
- Same idea for `author` and `tag`. For `reading_time`, suggest a `>` threshold when every ☹ post
  sits above a split that keeps ≥ 90% of positives.

The engine is deliberately conservative and plain-statistical. In the post's words, this is a spam
filter with an easier problem.

## 5. Views

There is no tab bar or sidebar (decision 012). Home is the hub: the Stream line and the Digests card
open their pages, Curate (and Talking about, when set) is a link in Home's header, and a blog name
opens its page. Every other page has a "‹ Home" link and its own hash route. On desktop, Stream, a
Digest or a blog page replaces the list pane, and the post still opens on the right.

1. **Home**: search box first (typing "dyn" instantly filters blogs by name prefix, client-side),
   then the Front section (Front blogs with unread posts, and those posts), then the compact main
   list sorted by latest post, then the Digest card, then at most one suggestion card. See §3.2.
2. **Blog** (`/#/blog/{feed_id}`): every post Miniflux still has for that feed, with tier control,
   hidden posts and their reasons, rules, and stats ("you've opened 4 of the last 12").
3. **Digest**: posts from Digest-tier feeds and digest rules since a chosen boundary (default:
   Monday), grouped by blog.
4. **Curate**: every feed in one table (tier selector, folder, last posted, posts/30d, recent
   posts read), the suggestions inbox, and global rules.
5. **Talking about** *(optional)*: linkflux's ranked links, fetched from `LINKFLUX_URL/api/links`.
   The link is hidden when that setting is unset or linkflux is unreachable.

**Post rows** (decision 011) show the title and `reading_time`. A Faves blog heading shows the blog's
latest-post age. 👍/☹ live in the reader, not on rows. On desktop, hovering (or focusing) a post
shows ✕ and ⋯, and hovering a blog heading shows "Dismiss N". On mobile, swipe a post or a blog
heading left to dismiss, and long-press for the menu. The menu has Dismiss, Open original ↗ and
"Open in Nextflux" (when `NEXTFLUX_URL` is set; there is no "Open in Miniflux"). Every dismiss shows
an Undo toast, and the write to Miniflux waits until it closes.

## 6. Architecture

```
                 ┌──── read-only SQL ────▶ public.entries / feeds / categories   (Miniflux's tables)
 niceflux ───────┤
 (FastAPI + PWA) ├──── Miniflux API ─────▶ GET /v1/me (user id), PUT /v1/entries {status: read}
                 ├──── read/write SQL ───▶ niceflux.* (feeds, post_state, events, rules, suggestions)
                 └──── optional HTTP ────▶ linkflux /api/links   (Talking about page)
```

Background tasks run in the same process as asyncio tasks (decision 014): feed sync (every 10 min and
at startup), polling for new reads and grouping bulk reads (every few minutes, decision 007), and the
suggestion engine (hourly, and debounced after ratings).

### 6.1 Reading Miniflux's database

All SQL against Miniflux's tables lives in one module, `niceflux/miniflux_db.py`. Nothing else
touches the `public` schema.

- **Tables used (read-only):** `entries` (`id, user_id, feed_id, title, url, author, tags,
  reading_time, published_at, status, starred, content`), `feeds` (`id, user_id, category_id,
  title, feed_url, site_url, disabled, hide_globally`), `categories` (`id, user_id, title`). Checked
  against Miniflux 2.3.6 (decision 013).
- **User scope:** every query filters by `user_id`, which comes from `GET /v1/me` with the API key
  at startup.
- **Schema guard:** read Miniflux's `schema_version` at startup. If it's outside the range the
  tests cover, log a clear warning and keep running. If a query then fails on a missing column,
  surface "Miniflux schema changed" in `/healthz` and the UI instead of a stack trace.
- **A 180-day memory** (decision 013): Miniflux deletes old posts during cleanup. niceflux asks for
  `CLEANUP_ARCHIVE_READ_DAYS=180` on Miniflux, so read and unread posts are both kept for 180 days.
  Everything niceflux knows about a blog's posts covers that window. A blog with nothing left in it
  shows on Home as "nothing in 6 months", faded, at the bottom of Following.
- **Indexes:** "last N per feed" is a `LATERAL` join ordered by `published_at`, which needs only
  Miniflux's existing per-feed index at single-user scale. niceflux creates no indexes on Miniflux's
  tables.
- **Writes** go through the API only (`PUT /v1/entries`).

### 6.2 Data model (`niceflux` schema)

```sql
-- One row per Miniflux feed, holding only what niceflux owns. Titles, URLs and folders are read
-- live from Miniflux, so they never go stale.
CREATE TABLE niceflux.feeds (
  miniflux_feed_id  bigint PRIMARY KEY,
  feed_url          text NOT NULL,          -- re-match after unsubscribe/resubscribe (new id)
  tier              text NOT NULL DEFAULT 'regular'
                    CHECK (tier IN ('front','regular','digest','shelf')),
  tier_set_at       timestamptz,
  tier_source       text,                   -- 'manual' | 'suggestion'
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
  read_ms       integer,                    -- time open in the reader
  resume_pct    smallint                    -- Phase 3
);

CREATE TABLE niceflux.events (
  id        bigserial PRIMARY KEY,
  entry_id  bigint NOT NULL,
  feed_id   bigint NOT NULL,
  kind      text NOT NULL,                  -- open|read_time|open_original|rate|dismiss
  value     integer,
  at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX events_feed_at_idx ON niceflux.events (feed_id, at);

-- Decision 007: reads seen in Miniflux, captured before changed_at is overwritten
CREATE TABLE niceflux.miniflux_read_log (
  entry_id    bigint PRIMARY KEY,
  feed_id     bigint NOT NULL,
  changed_at  timestamptz NOT NULL,           -- Miniflux entries.changed_at when first seen read
  bulk        boolean NOT NULL                -- part of a group of >= BULK_READ_MIN
);
CREATE INDEX miniflux_read_log_feed_idx ON niceflux.miniflux_read_log (feed_id, changed_at);

CREATE TABLE niceflux.rules (
  id          bigserial PRIMARY KEY,
  feed_id     bigint,                       -- NULL = all feeds
  field       text NOT NULL,                -- title|author|tag|reading_time|url
  op          text NOT NULL,                -- contains|regex|lt|gt
  value       text NOT NULL,
  action      text NOT NULL,                -- hide|digest
  source      text NOT NULL DEFAULT 'manual',
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE niceflux.suggestions (
  id            bigserial PRIMARY KEY,
  kind          text NOT NULL,              -- promote|demote|rule
  feed_id       bigint,
  payload       jsonb NOT NULL,             -- {to_tier} or a rule
  evidence      jsonb NOT NULL,             -- numbers + the sentence shown to the user
  status        text NOT NULL DEFAULT 'pending',  -- pending|accepted|dismissed|never
  snooze_until  timestamptz,
  created_at    timestamptz NOT NULL DEFAULT now(),
  resolved_at   timestamptz
);

CREATE TABLE niceflux.state (key text PRIMARY KEY, value text NOT NULL);

CREATE TABLE niceflux.sessions (            -- decision 015
  id          text PRIMARY KEY,             -- random, stored in the cookie
  created_at  timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz NOT NULL
);
```

**Feed sync** (every 10 min and at startup):

- Insert any Miniflux feed not yet in `niceflux.feeds` as Regular. If a row with the same
  `feed_url` has `gone_at` set, move it to the new `miniflux_feed_id` instead and clear `gone_at`,
  so the tier and history survive a resubscribe. Events and post state keep their old feed id; the
  scorer maps old to new through a small alias table if this turns out to matter.
- Stamp `gone_at` on rows whose feed no longer exists in Miniflux. Delete them after 90 days.

**Retention:** `events` keeps 180 days. Everything else is small and kept indefinitely. Post state for
entries Miniflux has deleted is pruned monthly.

### 6.3 HTTP API

| Method & path | Purpose |
|---|---|
| `GET /api/home` | Front blogs with their unread recent posts, the compact main list, digest summary, top suggestion |
| `POST /api/dismiss` | `{entry_ids: [...]}`. Marks them read through the Miniflux API and logs a `dismiss` event for each. Dismissing a blog sends the ids it showed |
| `GET /api/blogs/{feed_id}?include_hidden=1` | All posts, each with `hidden_by` rule ids, plus stats and rules |
| `PUT /api/blogs/{feed_id}/tier` | `{tier}`. Sets `tier_source=manual` and starts the cooldown |
| `GET /api/digest?since=` | Digest posts grouped by blog |
| `GET /api/curate` | All feeds with tier, folder, last post, volume and recent posts read |
| `POST /api/events` | Batched events (sendBeacon). A `read` (an `open` past `BOUNCE_MS`, or Open original) marks the post read through the Miniflux API |
| `PUT /api/posts/{entry_id}/rating` | `{rating: 1 \| -1 \| 0}` |
| `GET/POST/PUT/DELETE /api/rules[/{id}]` | Rule CRUD |
| `GET /api/suggestions`, `POST /api/suggestions/{id}/{accept\|dismiss\|never}` | Inbox |
| `GET /api/talking` | Proxy to linkflux `/api/links` when `LINKFLUX_URL` is set, else 404 |
| `GET /api/posts/{entry_id}/content` | The post's HTML from Miniflux's `GET /v1/entries/{id}` (so `http` images come through Miniflux's media proxy, decision 013), cleaned again by niceflux |
| `GET /healthz` | DB, Miniflux API, schema guard status |

### 6.4 Frontend

- `static/app.html` (shell and CSS, borrowing linkflux's look: the `--bg/--fg/--accent` tokens and
  dark mode), `static/app.js` (hash router, views, event batching), `static/sw.js`,
  `static/manifest.webmanifest`, and icons (192, 512, maskable). Served at `/`, with `/sw.js` served
  from the root so its scope covers the whole app.
- **Service worker**: cache-first for the app shell, network-first for `/api/home` and the other
  reads, with the last response cached so the app opens instantly and works offline (read-only).
  Ratings made offline go into an IndexedDB queue and are flushed when back online (Phase 4).
- **Reading posts** (decision 005): in-app, in a sandboxed `<iframe srcdoc>` with scripts off. Desktop
  shows the list and the post side by side; mobile opens the post full-screen and returns to the
  list at the same scroll position.
- **Open original**: `<a target="_blank" rel="noopener">`. In an installed PWA on Android this opens
  a Custom Tab, and on iOS an in-app Safari sheet, so going back is one gesture. A setting picks the
  target: original URL (default) or the post in Nextflux.

### 6.5 Auth

- **Sign in with your Miniflux account** (decision 015). `/login` checks the username and password
  with Miniflux's `GET /v1/me` (HTTP Basic auth). Only the user `MINIFLUX_API_KEY` belongs to can
  sign in, and the password is never stored.
- A session is a random id in an `HttpOnly; Secure; SameSite=Lax` cookie, valid for 90 days, kept in
  `niceflux.sessions`. Every route except `/login`, `/healthz` and the static shell needs one.
  Failed logins are rate-limited. Curate has "Sign out everywhere".
- Doesn't work if Miniflux runs with `DISABLE_LOCAL_AUTH`, since its API then refuses Basic auth.
- This is meant to sit behind the reverse proxy's HTTPS. The proxy may add its own auth; niceflux's
  sign-in stays on because it stores personal data and writes to Miniflux.

### 6.6 Deployment

- Copied from linkflux (decision 016). One container, `ghcr.io/ty-fi/niceflux` (amd64 and arm64),
  built and published by GitHub Actions after pytest passes. `python:3.12-slim`, non-root, with a
  `/healthz` healthcheck.
- `deploy/docker-compose.yml` is an example stack to merge into your own. niceflux publishes
  `8082:8000`. It sits behind the same reverse proxy as Miniflux and Nextflux, on its own hostname
  and over HTTPS, which the PWA and the `Secure` session cookie need.
- **It must share Miniflux's Postgres**, because it reads Miniflux's tables.
  `deploy/init-niceflux.sql` creates a least-privilege role:

  ```sql
  CREATE ROLE niceflux LOGIN PASSWORD 'change-me';
  CREATE SCHEMA IF NOT EXISTS niceflux AUTHORIZATION niceflux;
  GRANT USAGE ON SCHEMA public TO niceflux;
  GRANT SELECT ON public.entries, public.feeds, public.categories, public.schema_version TO niceflux;
  ```

- The Miniflux API key is needed for `GET /v1/me` and mark-read.
- The compose example sets the URLs niceflux needs, including Nextflux's:

  ```yaml
  niceflux:
    image: ghcr.io/ty-fi/niceflux:latest
    depends_on:
      db:
        condition: service_healthy
    ports:
      - "8082:8000"
    restart: unless-stopped
    environment:
      DATABASE_URL: postgres://niceflux:change-me@db/miniflux
      MINIFLUX_URL: http://miniflux:8080
      MINIFLUX_API_KEY: ${MINIFLUX_API_KEY}
      NEXTFLUX_URL: https://nextflux.example.com   # public URL, used for "Open in Nextflux" links
  miniflux:
    environment:
      CLEANUP_ARCHIVE_READ_DAYS: 180   # keep read posts as long as unread ones (decision 013)
  ```

- In Nextflux, leave "mark as read on scroll" off. Otherwise posts you scroll past count as read
  (decision 013).

### 6.7 Settings

| Env | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | required | Miniflux's Postgres, ideally as the `niceflux` role |
| `MINIFLUX_URL`, `MINIFLUX_API_KEY` | required | API for the user id and mark-read |
| `FAVES_RECENT_POSTS` | `3` | How many of a Front blog's most recent posts are checked for unread ones |
| `FADE_DAYS` | `14` | Main-list blogs whose latest post is older than this fade |
| `NEXTFLUX_URL` | unset | Nextflux's public URL. Enables "Open in Nextflux", linking to `/feed/{feed_id}/article/{entry_id}` |
| `LINKFLUX_URL` | unset | Enables the Talking about page |

## 7. Implementation plan

Each phase is shippable on its own.

**Phase 0: Skeleton and Miniflux access**
- Package layout (`niceflux/` with `config.py`, `db.py`, `miniflux_db.py`, `miniflux_api.py`,
  `main.py`), `pyproject.toml`, Dockerfile, compose example, `init-niceflux.sql`, CI (pytest), and a
  README.
- `niceflux` schema migration. Feed sync with resubscribe re-matching. Schema guard. `/healthz`.
- `miniflux_db`: last N posts per feed, posts for one feed, posts since a date for a set of feeds.
- Tests run against a real Postgres (CI service container) loaded with a fixture of Miniflux's
  tables. Cover user scoping, the 180-day window (a blog with no posts left), and resubscribe
  re-matching.

**Phase 1: PWA shell, manual tiers, signal capture**
- `post_state` and `events`. Routes: home, blogs, digest, curate, tier, rating, events, talking.
  App token auth.
- `app.html/js`: Home (search, Front, Regular, Digest card), Blog, Digest, Curate, optional Talking
  about.
- Reader (decision 005): `GET /api/posts/{id}/content` with an allowlist clean-up, a sandboxed
  iframe, basic reader styles, two panes on desktop and full-screen on mobile, and a fallback for
  summary-only content.
- Event capture (decision 010): open, time in the reader for the bounce guard, Open original,
  dismiss and rating.
  Mark-read through the API after `BOUNCE_MS` in the reader or on Open original.
- Manifest, service worker, icons. Verify installability on Android Chrome and iOS Safari through
  the reverse proxy.
- Tests: home ordering and the per-blog cap, tier filtering, digest grouping, auth gate, events
  endpoint, mark-read call (mocked httpx transport).

**Phase 2: Suggestions and rules**
- `rules` and `suggestions`. Query-time rule evaluation with `hidden_by` reasons.
- `suggest.py`: plain-count layer suggestions (decision 006) with cooldowns, title/author/tag/
  reading-time rule mining.
- UI: suggestions inbox on Curate, an inline suggestion card on Home, a "show hidden" toggle on the
  blog page, and rule edit/delete.
- Tests: table-driven fixtures for the triggers and rule miner, cooldown and "never" behavior, rules
  never deleting data.

**Phase 3: Reader polish**
- Footnote links (`#fn…`) open popovers instead of jumping. Resume position
  through `post_state.resume_pct`.

**Phase 4: Polish (pick later)**
- Offline rating queue. An optional engagement slider, from explicit-only to behavior-weighted (the
  post's safety valve). An Android share target ("share blog → subscribe", via Miniflux
  `/v1/discover` + `POST /v1/feeds`, which writes to Miniflux, so decide then). The "needs Fetch
  original content" flag on Curate. Better large-table and math rendering in the reader.

## 8. Open questions (decide during Phase 0–2)

- Should seeing a Front post on screen count as "seen", or only opening or dismissing it?
- Digest boundary: weekly on Monday, or "since you last opened Digest"?
- Whether Shelf feeds should still produce suggestions (promote only?).
- Trigger counts and `BOUNCE_MS`. Starting values until real use shows otherwise. Curate should
  show the raw counts so tuning is easy.
- Should Miniflux feeds that are `disabled` or `hide_globally` be skipped, shown as-is, or start in
  Shelf?
- Multi-device: state is server-side, so phone and desktop share it, but there's no conflict
  handling beyond last-write-wins. The post says to defer this, which is fine for a single user.

## 9. Non-goals

- Replacing Miniflux for fetching, subscription management or full-text search.
- Writing tiers or rules into Miniflux categories or filters, or writing to Miniflux's tables at all.
- Any dependency on linkflux beyond the optional Talking about page.
- Opaque ML ranking. Everything the engine proposes has a one-sentence, numeric explanation.
- Multi-user support.
