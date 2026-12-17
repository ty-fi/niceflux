# 019: Manual sync from Home

Decided 2026-12-17. Step 10, added before building.

## Decision

- A small **↻ in Home's header**, next to Curate, on desktop and mobile.
- Tapping it **fetches new posts**:
  1. Asks Miniflux to refresh all feeds (`PUT /v1/feeds/refresh`). Miniflux runs this in the
     background and answers at once, so niceflux can't tell exactly when it's done.
  2. Runs niceflux's own feed sync and read poller right away (new feeds, reads made in Nextflux).
  3. Shows "Syncing…" for about 10 s, runs the read poller again, and reloads Home.
- Afterwards the header shows when the last sync ran ("synced 4 min ago"), in the same quiet grey
  as the Stream line. Never a count of new posts.
- A second tap within a minute of the last sync just reloads Home, without asking Miniflux again.

## Rejected

- **niceflux's sync only** (no Miniflux refresh). Faster, but brings in no new posts from the web.
- **Pull-to-refresh on mobile.** The familiar gesture, but more to build in plain JavaScript. Can
  come later.
- **A "Sync now" button on Curate only.** Out of the way, but too far from where you'd want it.
