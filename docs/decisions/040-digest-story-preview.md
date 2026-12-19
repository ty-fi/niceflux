# 040: A digest story opens to its preview first

Decided 2026-12-19. Mockup: `docs/mockups/16-digest-preview/` (option A). Refines 033.

## Decision

- **The first click on a story on a digest page opens it in place** to show the start of the post:
  its first few sentences (the ~300-character preview Home's Faves cards use), then **Read →** and
  its reading time and age.
- **The thumbnail stays small, top-right** (037); the row grows downward.
- **A second click on the open story, or Read, opens it in the reader** as before.
- Opening the preview doesn't mark the post read; reading it does (006, 031).
- One story open at a time: opening another closes the first. Swipe gestures stay as they are.
- A post with no text shows just Read, its reading time and age.

## Rejected

- **B: a card, with the image growing above the text.** More to look at, but it pushes the rest of
  the page far down, and a digest page is for scanning.
