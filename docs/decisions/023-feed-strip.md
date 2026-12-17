# 023: The feed strip on Nextflux's feed view

Decided 2026-12-17. Replaces the standalone app's blog page (022). Mockup: `docs/mockups/06-feed-strip/`
(option C), drawn on Nextflux's real feed view.

## Decision

On a single feed's view in Nextflux (`/feed/{id}`), niceflux adds a strip under Nextflux's header:

- **Closed (usual):** one line with the feed's layer as a chip, squares for its recent posts
  (read one at a time, cleared in bulk, dismissed, unread; newest on the left; up to the last 10),
  and "5 of 8".
- **Opened (▾):** a control to change the layer in one tap (Faves, Following, Background, Stream),
  a sentence ("You read 5 of its last 8 posts, one at a time"), and Open site ↗.
- **A suggestion about this feed** makes the line say so and open by itself, with Move / Not now /
  Never. (Where else suggestions appear is still to design.)
- **Paused** is in the chip's menu, with a confirm, because pausing stops Miniflux fetching the feed.
- A layer change applies right away, with a short Undo.
- Not shown on All, Starred or a category.

## Rejected

- **A: one line only.** No sentence and no place for a suggestion.
- **B: an always-open card,** with marks on each post. Most informative, but costs two cards' height
  on every feed view.
