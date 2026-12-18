# 030: Digests as a page, and sorting the feeds

Decided 2026-12-18, after using the overlay on a real install. Refines 024 and 027.

## A digest is a page

- **Desktop:** Nextflux's article column keeps the list of digests (weeks and their categories),
  with the open one highlighted. The digest itself is a page in the reader pane, where Nextflux
  otherwise says "No articles selected": the week and its dates, the category as the title, how many
  posts from how many blogs, then each blog with its stories (title, reading time, age, a short
  preview, an image when the post has one over HTTPS).
- Opening a story hands the pane to Nextflux's reader; Nextflux's Close brings the page back.
- Right-click or long-press on a story offers Dismiss and Open feed, as elsewhere (029).
- **Phone:** there is no reader pane beside the list, so the same page fills the screen, with
  "‹ Digests" to go back.

## Sorting the feeds

The settings window's Feeds list (027) sorts by:

- **Name** (the default), A → Z or Z → A
- **Most frequent:** posts in the last 30 days
- **Most read:** the share of its last 10 posts you read one at a time

A button beside the sort flips the direction ("Highest first" / "Lowest first"). Feeds hidden in
Miniflux stay at the bottom whatever the order.
