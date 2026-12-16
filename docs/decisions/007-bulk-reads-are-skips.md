# 007: Bulk reads count as skips

Decided 2026-12-16. Step 1c, question 2. Refines 004 ("reading anywhere counts").

## Decision

- A post read **one at a time** anywhere (niceflux past the bounce guard, ReactFlux, Miniflux)
  counts as read.
- Posts marked read **in bulk** ("Mark all as read", mark a feed or category read, or any multi-post
  API call) count as **skips**, like a dismiss. They stay read in Miniflux; niceflux just doesn't
  treat them as interest.

## How it's detected (checked against Miniflux's source)

Every Miniflux query that changes `entries.status` also sets `changed_at = now()`
(`internal/storage/entry.go`: `SetEntriesStatus`, `MarkAllAsRead`, `MarkFeedAsRead`,
`MarkCategoryAsRead` and the rest). In Postgres, `now()` is the start time of the transaction, so
**every post changed by one bulk action gets the exact same `changed_at`**. Posts read one at a time
get their own timestamps.

So niceflux:

1. Every few minutes, looks for posts that became read since the last check.
2. Groups them by exact `changed_at`. A group of `BULK_READ_MIN` (3) or more is a bulk read.
3. Records each one in its own log (`niceflux.miniflux_read_log`: entry, feed, `changed_at`,
   bulk or not).

The log matters because `changed_at` is overwritten later by starring or sharing a post, so
niceflux has to capture the grouping when it first sees the read.

## Caveats

- Checked against Miniflux's current `main`. Verify against the running version in step 9.
- If ReactFlux's "mark as read on scroll" sends several posts in one API call, those would count as
  a bulk skip. Check ReactFlux's behavior in step 9; `BULK_READ_MIN` can be raised if needed.
- If niceflux is down when a bulk read happens and the posts are starred before it comes back, that
  group is missed. Rare and harmless.
