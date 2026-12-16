# 000: Design process and what's already fixed

Decided 2026-12-16.

## Process

We work through the design one decision at a time, in the order below. Each decision gets
2–3 options shown as mockups (`docs/mockups/NN-topic/`), a choice, and an entry in this folder.
`design.md` is updated after each decision is recorded.

1. Core model: tiers, and whether Home lists blogs or posts
2. Post row
3. Navigation, mobile and desktop
4. Views: Blog page, Digest, Curate
5. Opening posts
6. Suggestions
7. Rules
8. Visual style (mockups stay grey until then)
9. Behind the scenes: signals, scoring, Miniflux access, auth, deployment, **stack**
10. Rewrite the spec and plan the build

## Fixed

Every row of `design.md` §2 ("Decisions made") stands, **except Stack** (and Signals, reopened in 001).

## Reopened

- **Stack.** niceflux is no longer tied to linkflux, so we don't need to match its stack. We still
  want something simple. Decided in step 9.

## Notes

- Mockups use invented feed names, not real subscriptions.
