# 001: Read state comes from Miniflux

Decided 2026-12-16. Reopens the "Signals" row of `design.md` §2.

## Decision

niceflux reads read/unread from Miniflux's `entries.status` (via the read-only table access it
already has). A post read anywhere (niceflux, Miniflux, ReactFlux) shows as read in niceflux.
Opening a post in niceflux still marks it read through the Miniflux API.

This settles the open Home question "what counts as unread": option (b), Miniflux's state.

## Rejected

- **niceflux's own opens only.** Posts read in ReactFlux would stay highlighted in niceflux, so
  you'd clear the same post twice.

## Still open

- Whether read state also counts as a **signal for scoring** (promote/demote, rule mining), and
  whether `starred` does. Decided in step 1c.
