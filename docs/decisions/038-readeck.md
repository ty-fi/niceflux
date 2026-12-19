# 038: Unread Readeck bookmarks in a Readeck view

Decided 2026-12-18. Mockup: `docs/mockups/14-read-later/`. Picks up the idea parked in 000.

## Decision

- **A Readeck item on the niceflux tab**, between Home · Digests · Stream and History, opens a list
  in the middle column of the bookmarks Readeck has as **unread or partly read, not archived**,
  newest saved first.
- **A row:** the site's icon and name, the title, reading time, when it was saved, a thin progress
  bar for a partly read one, and its thumbnail on the right (as on digest pages, 037). No counts.
  "Open Readeck ↗" in the header.
- **Clicking a bookmark opens it in Readeck's reader, in a new tab.** niceflux never changes a
  bookmark: Readeck's own read state decides, and a bookmark leaves the list once Readeck has it as
  read or archived. The list reloads when you come back to the tab.
- Bookmarks stay apart from Miniflux: not in History, not in niceflux's signals or suggestions.
- **Setup:** `READECK_URL` (Readeck's address as the browser reaches it) and `READECK_TOKEN` (a
  Readeck API token with bookmarks: read). `READECK_INTERNAL_URL` if niceflux's server reaches
  Readeck by another address; image links are rewritten to `READECK_URL`. Without a token, no
  Readeck item.

## Facts checked against Readeck

- `GET /api/bookmarks?is_archived=false&read_status=unread&read_status=reading&sort=-created`
  lists them (Bearer token). Each has `read_progress` (0–100), `reading_time` (may be empty), and
  `resources.icon` / `resources.thumbnail` URLs that load without the token but are built from the
  host niceflux used. A bookmark's page in Readeck is `/bookmarks/{id}`. Readeck has no RSS feed of
  bookmarks, so Miniflux can't subscribe to it.

## Rejected

- **A list in the sidebar**, like History. A middle-column list has room for thumbnails.
- **Opening in Nextflux's reader**, drawn from Readeck's copy. More to build; Readeck's reader keeps
  its highlights and progress.
- **Marking read or archiving from niceflux.**
