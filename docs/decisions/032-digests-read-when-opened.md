# 032: Digests show as read once opened; no counts in the list

Decided 2026-12-18, after using the overlay on a real install. Refines 024 and 030.

## Decision

- **The list of digests has no post counts**: each week, then its categories by name. The digest's
  own page keeps its "12 posts from 5 blogs" line.
- **A digest shows as read once you open it**, faded in the list. The mark is kept by niceflux, so
  every device agrees.
- **This week goes back to unread when new posts arrive** after you opened it: posts Miniflux
  fetched since then. Older weeks stay read.
- **A digest's stories** keep showing as unread or read, by whether you've opened each one (031).

## Rejected

- **Counting unread posts per digest.** niceflux is dropping counts (024).
- **Keeping the read mark in each browser.** Simpler, but the phone and desktop would disagree.
