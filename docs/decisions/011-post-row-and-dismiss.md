# 011: Post row, and dismissing by hover and swipe

Decided 2026-12-16. Step 2. Mockup: `docs/mockups/02-post-row/` (option B).

## Decision

- **A post row** shows the title and reading time. A Faves blog heading shows the blog's name and
  the age of its latest post.
- **👍 and ☹ are in the reader only** (009), not on rows.
- **Desktop:** rows are bare until the pointer is over them. Hovering a post shows ✕ (dismiss) and
  ⋯. Hovering a Faves blog heading shows "Dismiss N" for the posts it shows (002). The same
  controls appear on keyboard focus, so they aren't mouse-only.
- **Mobile:** swipe a post left to dismiss it. Swipe a Faves blog heading left to dismiss the posts
  it shows. Long-press a post for its menu.
- **The menu** (⋯ or long-press): Dismiss, Open original ↗, and Open in Nextflux ↗ when
  `NEXTFLUX_URL` is set.
- **Every dismiss shows an Undo toast** for a few seconds. The Miniflux write and the `dismiss`
  event wait until the toast closes, so Undo leaves nothing behind.
- Swiping left doesn't clash with the back gesture, which starts at the left edge and moves right.

## Rejected

- **A: a visible ✕ on every row.** One tap and nothing hidden, but adds noise to every row.
- **C: everything in the ⋯ menu.** Calm, but every dismiss takes two taps.

## To watch in the prototype

- Whether the swipe is easy to discover. If not, a one-time hint, or a ✕ on mobile rows (A), is
  the fallback.
- Swipes take care to get right: a sideways threshold so vertical scrolling still wins, and the row
  sliding back when a swipe is let go early.
