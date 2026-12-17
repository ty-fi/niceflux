# 022: Archive the standalone app

Decided 2026-12-17, right after 021 moved niceflux inside Nextflux.

## Decision

- The standalone app (milestones M0–M3) is **frozen as release `v0.1.0`**: git tag `v0.1.0` and
  the image `ghcr.io/ty-fi/niceflux:0.1.0`. Both stay available and never change.
- It is **no longer the fallback** that 021 described. Work continues on the overlay only.
- Nothing is deleted yet. The standalone front end comes out during the overlay work, when the
  server moves under `/niceflux/`.

## What carries over to the overlay, and what doesn't

Carries over (the server side):
- Sign-in and sessions (015), feed sync and Paused mirroring, the schema guard and `/healthz`.
- First-run proposals (020), the read poller (007), events, dismisses and ratings (010, 002, 009).
- The data behind Home, the Stream, digests, blog pages and Curate (`home.py`, `views.py`).
- The deployment pieces (016), and the tests.

Replaced (the standalone front end: `static/app.*`, its manifest, icons and service worker):
- Home, Stream and digest lists: redrawn in Nextflux's article column (021).
- The reader: Nextflux's reader, plus niceflux's controls (021).
- Navigation (012) and the post row (011): to be redesigned for inside Nextflux.

Still needs a home inside Nextflux (designed with the overlay):
- **First-run setup** (020) and **Curate** (feed table, unsubscribe, "propose layers again",
  sign out). Options include a niceflux page under `/niceflux/` reached from the sidebar group.
- **Blog pages** (a feed's posts, how each was read, its layer). Likely a niceflux strip at the top
  of Nextflux's own feed view (`/feed/{id}`).
- ~~**Talking about**~~ Parked 2026-12-17: linkflux isn't ready for it. Not built in the overlay;
  `LINKFLUX_URL` and `/api/talking` go with the standalone front end.

## For anyone running `:dev`

`:dev` will change a lot during the overlay work and may be half-built at times. To keep using the
standalone app, pin `ghcr.io/ty-fi/niceflux:0.1.0` instead.
