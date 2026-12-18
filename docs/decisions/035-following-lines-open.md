# 035: A Following line opens to show the blog's 3 newest posts

Decided 2026-12-18. Mockup: `docs/mockups/11-following-expand/` (option A, with the chevron shown
on hover). Refines 024.

## Decision

- **Clicking a Following line still opens its newest post.**
- **A ⌄ at the right end of the line opens it**, listing the blog's 3 newest posts, whatever their
  age, read ones greyed, then **"More from …"**, which opens the blog in Nextflux's feed view (on the
  Nextflux tab, with niceflux's feed strip).
- **The chevron shows on hover**, and on an open line. Phones can't hover, so there it always
  shows, faintly.
- One line open at a time; opening another closes the first. Nothing is remembered after you
  leave Home.

## Rejected

- **B: clicking the line opens it.** Reading the newest post would take two clicks.
