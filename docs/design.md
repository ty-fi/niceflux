# niceflux: design spec

Status: **draft, agreed direction, not built yet** · 2026-12-16

niceflux is a sidecar for [Miniflux](https://github.com/miniflux/v2). It's an installable web app
(PWA) for browsing your feeds on desktop and mobile without unread counts or a firehose. Feeds sit in
tiers that you promote and demote, and niceflux suggests tier changes and filter rules for you to
approve.

## 1. Problem

Miniflux (and ReactFlux) present feeds the way most readers do: unread counts and a flat list of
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
| What tapping a post does | **Path C**: Phase 1 opens the original (or the Miniflux/ReactFlux entry) externally. A later phase adds an in-app **quick-look sheet**. |
| Where posts come from | **Read directly from Miniflux's Postgres tables** (read-only). niceflux keeps no copy of posts. |
| Where tiers and rules live | **niceflux only** (`niceflux` schema). Miniflux categories and filters are untouched. |
| Write-back to Miniflux | **Read status only**, through the Miniflux API: opening a post marks it read (`MARK_READ_IN_MINIFLUX`, default on). niceflux never writes to Miniflux's tables. |
| Signals | **Explicit 👍/☹** on posts, plus **behavior in the PWA** (impressions, opens, away-time, and later dwell/scroll in quick-look). Not Miniflux read/star state. |
| Algorithm autonomy | **Suggest, user approves.** Nothing moves without a tap. |
| Access | **Reverse proxy + HTTPS**, with an optional app token login in niceflux. |
| linkflux link ranking | **Optional "Talking about" tab**, via linkflux's read-only JSON API when `LINKFLUX_URL` is set. Hidden otherwise. |
| Stack | Same shape as linkflux because it works: Python 3.11+, FastAPI, psycopg 3, no-build vanilla JS, one Docker image. |

## 3. Concepts

### 3.1 Tiers (subscription levels)

Every feed has exactly one tier. New feeds start in **Regular**.

| Tier | Behavior | Post's equivalent |
|---|---|---|
| **Front** | Top section of Home. A post stays highlighted until opened or dismissed. | "show immediately, keep at top until finished" |
| **Regular** | Home, sorted by latest post. Posts older than `FADE_DAYS` (14) fade visually. | "show immediately, then gently fade" |
| **Digest** | Not listed on Home. A single card ("14 posts from 6 blogs this week") opens the Digest view, grouped by blog. | "occasionally batch all new posts together" |
| **Shelf** | Never surfaced. Reachable through search, Curate and the blog's own page. | "bookmark only" |

That's four tiers, the post's suggested maximum. All four are visible and editable on one screen
(Curate).

### 3.2 No unread counts

Home is a **list of blogs, not posts**. This is the post's favorite hybrid: blogs sorted by most
recent publication, each with its **last N posts regardless of age** (`POSTS_PER_BLOG`, default 3).
Each blog gets one row, so a prolific feed can't take over the page. Posts you've opened get a subtly
different color but stay in place. Each blog shows a relative "posted 3d ago", never a number of
unread posts.

### 3.3 Rules

A rule is `(scope: feed | all, field, op, value) → action`.

- Fields: `title`, `author`, `tag`, `reading_time` (Miniflux minutes), `url`.
- Ops: `contains` (case-insensitive), `regex`, `<`, `>`.
- Actions: `hide` (only on the blog page, shown with its reason) or `digest` (sent to Digest even
  when the feed is Regular or Front).

Rules apply at query time, so editing a rule updates the views immediately and nothing is lost. A
blog's page has a "show hidden (4)" toggle, and each hidden post is labeled with the rule that hid it
and an inline edit/delete control.

### 3.4 Suggestions

The engine runs periodically, and after a rating, debounced. It writes **suggestions**, never
changes. Each suggestion carries its evidence in plain words and offers **Accept / Not now (30 days)
/ Never for this feed**. Suggestions appear as a quiet badge on the Curate tab, and at most one at a
time as an inline card at the bottom of Home. They never pop up as modals.

Suggestion kinds:

1. **Demote** (Front→Regular, Regular→Digest, Digest→Shelf). Example: "You've seen 11 of Alice's
   posts here and opened 1. Move Alice to Digest?"
2. **Promote**. Example: "You opened 6 of Bob's last 7 posts and 👍'd 3. Move Bob to Front?" This
   favors rare posters on purpose, so they stop getting buried.
3. **Rule**. Example: "You ☹'d 5 of Alice's posts with 'Open Thread' in the title. Hide those?"
   Another: "You skip Carol's posts over 20 min. Send those to Digest?"

## 4. Signals and scoring

### 4.1 Events captured by the PWA

| Event | When | Notes |
|---|---|---|
| `impression` | A post row is ≥50% visible for ≥1 s (IntersectionObserver), once per post per day | The **denominator**. Without it, demoted feeds look worse simply because they're shown less. |
| `open` | User taps a post | Also triggers a Miniflux mark-read when enabled |
| `return` | PWA becomes visible again after an `open` (`visibilitychange`) | `value = away_ms`. Roughly: under 10 s is a bounce, over 45 s is a stay. |
| `rate` | 👍 / ☹ / clear | Stored on `post_state` and as an event |
| `dismiss` | Swipe or "✓ seen" on a Front post | |
| `dwell`, `scroll` | *(Phase 3)* quick-look sheet | Time in sheet and max scroll % |

Events are batched in the client and sent with `navigator.sendBeacon` to `POST /api/events`.

### 4.2 Per-feed engagement (rolling 90 days)

```
stays   = opens whose return away_ms ≥ STAY_MS (or dwell ≥ STAY_MS, Phase 3)
score   = (stays + 0.5·(opens − stays) + 2·ups − 2·downs + α·μ) / (impressions + α)
```

- μ is the global mean of the same ratio across feeds, and α = 5 is a Bayesian prior, so small
  feeds don't swing wildly.
- **Minimum evidence** before any tier suggestion: ≥ 6 distinct posts with impressions.
- **Thresholds with hysteresis.** Promote when score > tier_up_threshold for two consecutive
  evaluations a day apart. Demote likewise below tier_down_threshold. Constants live in one place,
  `suggest.py`, and are tuned once real data exists.
- **Cooldowns.** No tier suggestion within 21 days of a manual tier change or a dismissal for that
  feed. "Never" is permanent until reset on Curate.

### 4.3 Rule mining

For each feed with ≥ 3 ☹ in 90 days:

- Compute normalized title n-grams (1–3 words, lowercased, stopwords removed) for ☹ posts and for
  posts that were opened-and-stayed or 👍'd.
- Suggest `title contains X` when X appears in ≥ 3 ☹ posts and in ≤ 10% of positive posts.
- Same idea for `author` and `tag`. For `reading_time`, suggest a `>` threshold when every ☹ post
  sits above a split that keeps ≥ 90% of positives.

The engine is deliberately conservative and plain-statistical. In the post's words, this is a spam
filter with an easier problem.

## 5. Views (PWA tabs)

1. **Home**: search box first (typing "dyn" instantly filters blogs by name prefix, client-side),
   then the Front section, then Regular blogs sorted by latest post, then the Digest card, then at
   most one suggestion card.
2. **Blog** (`/#/blog/{feed_id}`): every post Miniflux still has for that feed, with tier control,
   hidden posts and their reasons, rules, and stats ("you've opened 4 of the last 12").
3. **Digest**: posts from Digest-tier feeds and digest rules since a chosen boundary (default:
   Monday), grouped by blog.
4. **Curate**: every feed in one table (tier selector, folder, last posted, posts/30d, score,
   impressions → opens), the suggestions inbox, and global rules.
5. **Talking about** *(optional)*: linkflux's ranked links, fetched from `LINKFLUX_URL/api/links`.
   The tab is hidden when that setting is unset or linkflux is unreachable.

Each post row has a title, relative date, `reading_time`, a 👍/☹ pair (tap targets ≥ 40 px) and an
overflow menu with "Open in Miniflux" and "Open in ReactFlux" (configurable base URLs).

## 6. Architecture

```
                 ┌──── read-only SQL ────▶ public.entries / feeds / categories   (Miniflux's tables)
 niceflux ───────┤
 (FastAPI + PWA) ├──── Miniflux API ─────▶ GET /v1/me (user id), PUT /v1/entries {status: read}
                 ├──── read/write SQL ───▶ niceflux.* (feeds, post_state, events, rules, suggestions)
                 └──── optional HTTP ────▶ linkflux /api/links   (Talking about tab)
```

Background tasks in the service: feed sync (every 10 min and at startup) and the suggestion engine
(hourly, and debounced after ratings).

### 6.1 Reading Miniflux's database

All SQL against Miniflux's tables lives in one module, `niceflux/miniflux_db.py`. Nothing else
touches the `public` schema.

- **Tables used (read-only):** `entries` (`id, user_id, feed_id, title, url, author, tags,
  reading_time, published_at, status, starred, content`), `feeds` (`id, user_id, category_id,
  title, feed_url, site_url, disabled, hide_globally`), `categories` (`id, user_id, title`). Verify
  these column names against the running Miniflux version before Phase 0 code is merged.
- **User scope:** every query filters by `user_id`, which comes from `GET /v1/me` with the API key
  at startup.
- **Schema guard:** read Miniflux's `schema_version` at startup. If it's outside the range the
  tests cover, log a clear warning and keep running. If a query then fails on a missing column,
  surface "Miniflux schema changed" in `/healthz` and the UI instead of a stack trace.
- **Rare posters:** when Miniflux cleans up, it marks old read entries `removed` instead of deleting
  them, so titles, URLs and dates survive. "Last N posts per blog" includes `removed` entries. Their
  content may be cleared, in which case quick-look falls back to opening the original.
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
  dwell_ms      integer,                    -- Phase 3
  scroll_pct    smallint,                   -- Phase 3
  resume_pct    smallint                    -- Phase 3
);

CREATE TABLE niceflux.events (
  id        bigserial PRIMARY KEY,
  entry_id  bigint NOT NULL,
  feed_id   bigint NOT NULL,
  kind      text NOT NULL,                  -- impression|open|return|rate|dismiss|dwell|scroll
  value     integer,
  at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX events_feed_at_idx ON niceflux.events (feed_id, at);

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
| `GET /api/home` | Front, Regular (each blog with last N posts and post_state), digest summary, top suggestion |
| `GET /api/blogs/{feed_id}?include_hidden=1` | All posts, each with `hidden_by` rule ids, plus stats and rules |
| `PUT /api/blogs/{feed_id}/tier` | `{tier}`. Sets `tier_source=manual` and starts the cooldown |
| `GET /api/digest?since=` | Digest posts grouped by blog |
| `GET /api/curate` | All feeds with tier, folder, last post, volume, score, impressions and opens |
| `POST /api/events` | Batched events (sendBeacon). An `open` triggers `mark_read` when enabled |
| `PUT /api/posts/{entry_id}/rating` | `{rating: 1 \| -1 \| 0}` |
| `GET/POST/PUT/DELETE /api/rules[/{id}]` | Rule CRUD |
| `GET /api/suggestions`, `POST /api/suggestions/{id}/{accept\|dismiss\|never}` | Inbox |
| `GET /api/talking` | Proxy to linkflux `/api/links` when `LINKFLUX_URL` is set, else 404 |
| `GET /api/posts/{entry_id}/content` | *(Phase 3)* Miniflux's stored (already sanitized) HTML for quick-look |
| `GET /healthz` | DB, Miniflux API, schema guard status |

### 6.4 Frontend

- `static/app.html` (shell and CSS, borrowing linkflux's look: the `--bg/--fg/--accent` tokens and
  dark mode), `static/app.js` (hash router, views, event batching), `static/sw.js`,
  `static/manifest.webmanifest`, and icons (192, 512, maskable). Served at `/`, with `/sw.js` served
  from the root so its scope covers the whole app.
- **Service worker**: cache-first for the app shell, network-first for `/api/home` and the other
  reads, with the last response cached so the app opens instantly and works offline (read-only).
  Ratings made offline go into an IndexedDB queue and are flushed when back online (Phase 4).
- **Opening posts**: `<a target="_blank" rel="noopener">`. In an installed PWA on Android this opens
  a Custom Tab, and on iOS an in-app Safari sheet, so going back is one gesture. A setting picks the
  target: original URL (default), Miniflux entry, or ReactFlux entry.

### 6.5 Auth

- `APP_TOKEN` env var. When it's set, every route except `/healthz` and the static shell requires a
  session cookie. `/login` takes the token and sets an `HttpOnly; Secure; SameSite=Lax` cookie
  signed with HMAC of the token, valid for 90 days. When it's unset, there's no login.
- This is meant to sit behind the reverse proxy's HTTPS. The proxy may add its own auth, and the
  token is defense in depth because niceflux stores personal data and writes to Miniflux.

### 6.6 Deployment

- One container, `ghcr.io/ty-fi/niceflux`, added next to Miniflux in the same compose project.
- **It must share Miniflux's Postgres**, because it reads Miniflux's tables.
  `deploy/init-niceflux.sql` creates a least-privilege role:

  ```sql
  CREATE ROLE niceflux LOGIN PASSWORD 'change-me';
  CREATE SCHEMA IF NOT EXISTS niceflux AUTHORIZATION niceflux;
  GRANT USAGE ON SCHEMA public TO niceflux;
  GRANT SELECT ON public.entries, public.feeds, public.categories, public.schema_version TO niceflux;
  ```

- The Miniflux API key is needed for `GET /v1/me` and mark-read.

### 6.7 Settings

| Env | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | required | Miniflux's Postgres, ideally as the `niceflux` role |
| `MINIFLUX_URL`, `MINIFLUX_API_KEY` | required | API for the user id and mark-read |
| `APP_TOKEN` | unset | Enables the login gate |
| `MARK_READ_IN_MINIFLUX` | `true` | Mark entries read in Miniflux when opened from the PWA |
| `POSTS_PER_BLOG` | `3` | Posts shown per blog row on Home |
| `FADE_DAYS` | `14` | Regular-tier posts older than this fade |
| `MINIFLUX_PUBLIC_URL`, `REACTFLUX_URL` | unset | Enable the "Open in…" targets |
| `LINKFLUX_URL` | unset | Enables the Talking about tab |

## 7. Implementation plan

Each phase is shippable on its own.

**Phase 0: Skeleton and Miniflux access**
- Package layout (`niceflux/` with `config.py`, `db.py`, `miniflux_db.py`, `miniflux_api.py`,
  `main.py`), `pyproject.toml`, Dockerfile, compose example, `init-niceflux.sql`, CI (pytest), and a
  README.
- `niceflux` schema migration. Feed sync with resubscribe re-matching. Schema guard. `/healthz`.
- `miniflux_db`: last N posts per feed, posts for one feed, posts since a date for a set of feeds.
- Tests run against a real Postgres (CI service container) loaded with a fixture of Miniflux's
  tables. Cover user scoping, `removed` entries counting as recent posts, and resubscribe
  re-matching.

**Phase 1: PWA shell, manual tiers, signal capture**
- `post_state` and `events`. Routes: home, blogs, digest, curate, tier, rating, events, talking.
  App token auth.
- `app.html/js`: Home (search, Front, Regular, Digest card), Blog, Digest, Curate, optional Talking
  about.
- Impression, open and return capture. Mark-read on open through the API.
- Manifest, service worker, icons. Verify installability on Android Chrome and iOS Safari through
  the reverse proxy.
- Tests: home ordering and the per-blog cap, tier filtering, digest grouping, auth gate, events
  endpoint, mark-read call (mocked httpx transport).

**Phase 2: Suggestions and rules**
- `rules` and `suggestions`. Query-time rule evaluation with `hidden_by` reasons.
- `suggest.py`: engagement score, tier suggestions with hysteresis and cooldowns, title/author/tag/
  reading-time rule mining.
- UI: suggestions inbox on Curate, an inline suggestion card on Home, a "show hidden" toggle on the
  blog page, and rule edit/delete.
- Tests: table-driven fixtures for the scorer and rule miner, cooldown and "never" behavior, rules
  never deleting data.

**Phase 3: Quick-look**
- `GET /api/posts/{id}/content` (Miniflux's stored HTML, with a strict CSP and scripts and iframes
  stripped as defense in depth).
- A slide-over sheet that renders in a Shadow DOM, with 👍/☹ and "Open original" pinned. Footnote
  links (`#fn…`) open popovers instead of jumping. Dwell and scroll events, and resume position
  through `post_state.resume_pct`.
- Score update: dwell replaces away-time as the "stay" signal when available.

**Phase 4: Polish (pick later)**
- Offline rating queue. An optional engagement slider, from explicit-only to behavior-weighted (the
  post's safety valve). An Android share target ("share blog → subscribe", via Miniflux
  `/v1/discover` + `POST /v1/feeds`, which writes to Miniflux, so decide then). The "needs Fetch
  original content" flag on Curate. Better large-table and math rendering in quick-look.

## 8. Open questions (decide during Phase 0–2)

- Should seeing a Front post on screen count as "seen", or only opening or dismissing it?
- Digest boundary: weekly on Monday, or "since you last opened Digest"?
- Whether Shelf feeds should still produce suggestions (promote only?).
- Score thresholds and `STAY_MS`. Placeholders until about 4 weeks of real events exist. Curate
  should show raw numbers so tuning is easy.
- Should Miniflux feeds that are `disabled` or `hide_globally` be skipped, shown as-is, or start in
  Shelf?
- Multi-device: state is server-side, so phone and desktop share it, but there's no conflict
  handling beyond last-write-wins. The post says to defer this, which is fine for a single user.

## 9. Non-goals

- Replacing Miniflux for fetching, subscription management or full-text search.
- Writing tiers or rules into Miniflux categories or filters, or writing to Miniflux's tables at all.
- Any dependency on linkflux beyond the optional Talking about tab.
- Opaque ML ranking. Everything the engine proposes has a one-sentence, numeric explanation.
- Multi-user support.
