# 017: Stream posts get read state; feeds hidden in Miniflux are hidden here

Decided 2026-12-17. Step 10, while rewriting the spec. Changes 004's Stream.

## Decision

- **Stream posts are marked read when opened**, the same as everywhere else: after 10 s in the
  reader, or on Open original (006). Read posts show as read on the Stream page. This replaces 004's
  "no read state".
- Stream posts still **drop off the Stream page after a day or two** (`STREAM_DAYS`), so nothing
  piles up there. Posts that drop off unopened stay unread in Miniflux; clearing them in Nextflux
  with "mark all as read" counts as a bulk skip (007).
- **Feeds marked `hide_globally` in Miniflux, or in a category marked `hide_globally`, are hidden
  from niceflux**: not on Home, the Stream or the Digests, and no suggestions. Curate lists them,
  greyed, as "hidden in Miniflux", so it's clear where they went. Un-hide them in Miniflux.

## Why

- A Stream without read state left every post unread in Miniflux and Nextflux.
- `hide_globally` already says "keep this out of my main view". niceflux follows it rather than
  adding its own setting.
