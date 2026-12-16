# 009: 👍 and ☹, with their own triggers

Decided 2026-12-16. Step 1c, question 4. Mockup: `docs/mockups/01c-ratings/` (option C).

## Decision

- The reader keeps **👍 and ☹** (Dismiss, 👍, ☹, Next on mobile).
- Ratings have **their own triggers, separate from read counts**:
  - A feed's **last 2 ratings both 👍** → suggest moving it **one step up**.
  - A feed's **last 2 ratings both ☹** → suggest moving it **one step down**.
- "Last 2 ratings" means the two most recent rated posts from that feed, whatever happened to the
  posts in between, and whether or not the rated posts were read.
- One step follows the chain in §3.1, plus Stream ↔ Following. 👍👍 on a Faves feed or ☹☹ on a
  Background feed suggests nothing (Paused → Unsubscribed is never suggested).
- The usual cooldowns and "Never for this feed" apply.
- ☹ also feeds rule suggestions (step 1d).
- Miniflux's ★ star is **not** a rating; many people use it as "save for later".

## To settle in step 1d

Two ☹ on posts that share a pattern (two "Open Thread" posts, say) might be better answered with a
rule than by demoting the whole feed. Decide then whether the rule suggestion comes first.

## Rejected

- **No ratings**, and **"Less like this" only**. You want a quick, explicit way to say a feed is
  better or worse than its read pattern shows.
