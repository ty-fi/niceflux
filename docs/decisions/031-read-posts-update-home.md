# 031: Home updates as soon as a post is read

Decided 2026-12-18, after using the overlay on a real install. Refines 024.

## Decision

- **A post you open shows as read at once** in niceflux's lists (Home's Faves cards, the Stream,
  a digest's stories), without waiting for Miniflux.
- **niceflux marks posts it opens as read in Miniflux.** Nextflux only marks a post read when it's
  clicked in Nextflux's own list; posts niceflux opens arrive by address and stayed unread (found
  in 0.2.4, so 025's "Nextflux marks a post read when it opens" holds only for Nextflux's lists).
- **Home refreshes when you move on from a post**: when you open the next one, or close the reader.
  Read posts leave Faves; a Faves blog with nothing unread left drops into Following, marked ★.
- **The post still open keeps its card**, faded, until you move on, so nothing jumps out from
  under you while you read.
- **Following keeps its order** (024): blogs with unread posts first, then the rest, faded, each
  by latest post. A caught-up fave lands at the top of the faded group.
- A view fetched before you opened a post is fetched again when you go back to it, including after
  reading in Nextflux's own lists.

## Rejected

- **Following by date only**, read or not, so a caught-up fave sits at its post's date among all
  blogs. It would undo 024's "unread first".
- **Removing the read card at once.** The list would shift under the reader on every open.
