# 043: A Following line shows the blog's newest unread post

Decided 2026-12-19. Mockup: `docs/mockups/19-following-unread/`. Refines 003 and 024's Following.

## Decision

- **A Following line shows the blog's newest unread post** (title and age), and clicking the line
  opens it, when its newest post is already read.
- **Unread lines sort by the post they show**, so the ages run in order down the list.
- "Unread" still looks at the blog's `FAVES_RECENT_POSTS` (3) newest posts. A blog whose newest
  posts are all read stays **faded at the bottom**, showing its newest post, as before.
- The ⌄ still opens the line to the blog's 3 newest posts, read ones greyed (035).

## Rejected

- **Keep sorting by the newest post**, read or not: the shown post's age would be out of order.
