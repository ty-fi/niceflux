# 008: Promotion triggers

Decided 2026-12-16. Step 1c, question 3. Mockup: `docs/mockups/01c-promote-triggers/`. Counts
follow 006 (bounces don't count as read) and 007 (bulk reads are skips).

## Decision

| Move | Suggested when |
|---|---|
| **Following → Faves** | You read its **last 3 posts in a row**, **or 4 of its last 5** |
| **Background → Following** | You read **2 of its posts from digests within 30 days** |
| **Stream → Following** | It posts **less than once a day for 3 weeks** |
| **Paused** | Never suggested. A paused feed doesn't fetch, so there's nothing to go on. Resume by hand on Curate. |

The "Why" on a Following → Faves card shows the posts as squares (read, not read, bulk-read skip),
like the demotion cards.

## Rejected

- **Only 6 of the last 7.** A monthly blog would need 7 months of posts.
- **Read promptly (within a day) 3 times.** Penalizes reading in weekly batches.
