# 002: Dismiss, and always marking read

Decided 2026-12-16.

## Decision

- **Dismiss** marks a post read in Miniflux (through the API) without opening it.
- niceflux also logs a `dismiss` event, so it can tell "skipped" from "read". To Miniflux both
  look the same. Whether dismisses count toward suggestions is decided in step 1c.
- You can dismiss **one post** or **a whole Front blog**. Dismissing a blog dismisses exactly the
  posts currently shown for it, not posts that arrived after the page loaded.
- How dismissing looks is decided in 011: hover on desktop, swipe on mobile, with Undo.

## Removed

- **`MARK_READ_IN_MINIFLUX`.** Since read state comes from Miniflux (001), turning it off would
  leave posts opened in niceflux looking unread. Opening or dismissing a post always marks it read.
