# 024: Home, Digests and Stream inside Nextflux

Decided 2026-12-17. Mockups: `docs/mockups/07-home-in-nextflux/` (`home-in-nextflux.png` for the
options weighed, `home-bar.png` for this decision). Refines 021.

## Decision

- **niceflux is one item** in Nextflux's sidebar (on a phone, in its drawer), above "Articles".
  This replaces 021's group of three items.
- **Nextflux's floating bar switches niceflux's views:** while in niceflux, the bar that normally
  reads Starred · Unread · All reads **Home · Digests · Stream**. Nextflux's own views keep their bar.
- **Home** has no unread counts, and a ↻ sync in its header (019):
  - **Faves:** each unread Faves post as **Nextflux's own article card** (feed, title, reading time,
    excerpt, image). Which posts show follows 003 and 004 (unread among each blog's 3 newest,
    fetched in the last 7 days).
  - **Following:** one line per blog: icon, name, latest title, age. Blogs with unread posts first,
    the rest faded; caught-up Faves marked ★; blogs with nothing in 180 days last.
  - **One suggestion card** at the bottom, with Move / Not now / Never and dots for more (006).
  - The Stream line and the Digests card leave Home: the bar leads to both.
- **Digests:** weeks newest first (This week, still filling up; Last week; older weeks by date),
  each with its categories and post counts. A category opens its digest, grouped by blog, in the same
  column (018).
- **Stream:** posts from the last `STREAM_DAYS`, newest first, read posts faded (017).
- Every post opens in Nextflux's reader (021).

## To watch

- Faves cards are tall, so on a busy day Following and the suggestion card start below the fold.
  If that hurts, try a compact card (no image or excerpt) for Faves after the first.

## Rejected

- **Home as a list of blogs only** (no cards). Fits more, but less like Nextflux.
- **Faves · Following · Digests as the bar's sections.** Faves and Following would never be seen
  together.
- **Home in a card style throughout.** Following as cards would be far too tall.
