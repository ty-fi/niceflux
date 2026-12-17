# 018: Following → Background from an unread month; digest weeks run Sunday to Saturday

Decided 2026-12-17. Step 10, the two open questions left in `design.md` §8.

## Following → Background

- Suggested when **a post has stayed unread for 30 days, and nothing from that blog has been read
  since it arrived**. Skips (dismisses, bulk reads) count as not read.
- So a blog that posts nothing can't be demoted for it: the clock only starts when a post arrives.
  This replaces 004's "about a month without interacting".

## Digest weeks

- Weeks run **Sunday to Saturday**, in the timezone of your Miniflux profile (from `GET /v1/me`).
- **This week** is a partial digest that fills up as posts arrive. When Saturday ends it becomes
  **Last week**, and a new This week starts empty.
- Older weeks are listed by date ("Week of Dec 6"), as far back as Miniflux still has posts
  (180 days, 013).
- The Digests card on Home shows This week and Last week for each category.
