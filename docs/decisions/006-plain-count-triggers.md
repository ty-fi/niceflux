# 006: Suggestions come from plain counts, with a bounce guard

Decided 2026-12-16. Step 1c, question 1. Mockup: `docs/mockups/01c-signals-counts-or-score/`
(option A). Replaces the engagement score in `design.md` §4.2.

## Decision

- Every suggestion fires from a **plain count you can say in one sentence**, such as "you read 6 of
  its last 7 posts" or "its last 3 posts left Faves unread". There is no blended engagement score.
- Each suggestion's "Why" shows the posts behind it (read or not, oldest to newest), so you can
  check it at a glance.
- **Bounce guard:** a post opened in niceflux's reader for **under 10 seconds doesn't count as
  read** for suggestions. (`BOUNCE_MS`, one constant.)
- **Bounced posts stay unread in Miniflux.** niceflux marks a post read only after it has been open
  in the reader for 10 s, or when you tap Open original (you've left to read it). This refines 001
  and 002, which had opening mark a post read straight away.
- Home still shows **one suggestion at a time**, with **dots and "Next →"** under the card showing
  that more are waiting (`docs/mockups/01c-suggestion-queue/`, option A). The dots stop at 5.
- **Meta-prompt for overload.** When more than about 5 suggestions are waiting
  (`SUGGESTION_BACKLOG`), the card turns into one prompt about the pile: "9 suggestions are
  waiting, 6 of them moves to Following. Review them as a list on Curate?" Exact wording, look and
  any batch actions are designed in step 6. This sits beside 004's meta-suggestion for rules that
  fire too often.

## Notes

- niceflux can only time reads in its own reader. A post read in ReactFlux or Miniflux has no
  timing, so it counts as read.

## Rejected

- **Queue as "2 more on Curate"** (puts a number on Home) and **stacked cards** (easy to miss,
  can't skip ahead).
- **B: one engagement score.** Hard to see why it moved, needs tuning, and would replace 004's
  triggers.
- **C: counts decide, a score ranks.** Two systems for little gain.
