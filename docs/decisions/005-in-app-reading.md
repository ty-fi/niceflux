# 005: In-app reading, two panes on desktop

Decided 2026-12-16. Pulled forward from step 5 (Opening posts). Replaces "Path C" in `design.md`
§2. Mockup: `docs/mockups/01b-where-we-are/desktop-mobile.png`.

## Decision

- Posts are **read inside niceflux from Phase 1**, rendered from the content Miniflux already
  stores (`entries.content`). "Open original ↗" is always one click away, but it's the fallback,
  not the default.
- **Desktop:** two panes. Home's list on the left, the selected post on the right.
- **Mobile:** tapping a post opens the same reader full-screen. Back returns to the list at the
  same scroll position.
- Opening a post in the reader marks it read through the API, as before (001, 002).

## Phase 1 reader (the minimum)

- `GET /api/posts/{id}/content`: Miniflux's stored HTML, cleaned again by niceflux with an allowlist.
- Rendered in a sandboxed `<iframe srcdoc>` with scripts off, instead of the Shadow DOM the spec
  planned for quick-look.
- Basic reader styles: text, images, code, quotes, tables.
- Summary-only feeds: when the content is very short, say so and offer "Open original ↗".
  Posts whose content Miniflux has cleared fall back the same way.

## Later (polish)

Footnote pop-ups, resume position, math and large tables, offline caching of read posts, keyboard
navigation, having Miniflux fetch full content for summary-only feeds.
(Time in the reader moved to Phase 1 for the bounce guard, 006; scroll depth was dropped, 010.)

## Infrastructure

Nothing new: no storage (niceflux still keeps no copy of posts) and no new service.

## Still open

- **Images** in stored content point at the original sites, so the browser loads them directly and
  plain-`http` images are blocked on an HTTPS page. Check in step 9 whether Miniflux's media proxy
  rewrites URLs in the stored content or only in its API and UI. If only there, decide between
  fetching content through the API, a small image proxy in niceflux, or loading images directly.
- **Signals:** the reader can measure time spent reading, which is better evidence than time away
  from the tab. How that counts is decided in step 1c.

## Rejected

- **Path C (open externally in Phase 1, quick-look sheet later).** It can't give the familiar
  two-pane layout on desktop, and the work is mostly the same, just done later.
- **Desktop right pane showing the selected blog's page, posts opening externally.** Keeps Path C
  but isn't really the two-pane reader you wanted.
