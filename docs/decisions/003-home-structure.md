# 003: Home structure

Decided 2026-12-16. Mockups: `docs/mockups/01a-home-structure/` (options A–C) and
`docs/mockups/01a-home-structure-v2/` (the chosen hybrid, variant 2).

## Decision

Home differs by tier:

- **Front section:** a Front-tier blog appears here only while it has unread posts among its 3
  most recent. It lists just those unread posts. Unread means unread in Miniflux (001).
- **Main list:** compact rows of blog name, latest post title and age, sorted by latest post.
  Caught-up Front blogs drop in here (marked ★) until they post again.
- Then the Digest card, then at most one suggestion card.

## Rejected

- **A: every blog with its last 3 posts** (the old spec). Too tall; old posts fill the screen.
- **B: posts by day with a per-blog cap.** Rare posters sink under newer posts, which is the
  problem niceflux exists to fix.
- **Caught-up Front blogs staying in Front** as compact lines. Front would only grow, and an empty
  Front is a calm "nothing urgent".

## Depends on

The tier list itself is decided in step 1b. If tiers change, this layout may need revisiting.
