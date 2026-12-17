# 020: First run, niceflux proposes layers from your history

Decided 2026-12-17. Raised at the start of the build. Mockup: `docs/mockups/04-first-run/`
(option B).

## Decision

On a fresh install, before Home, niceflux shows a **Set up** screen. It proposes a layer for every
feed from what Miniflux still has (up to 180 days, 013), using the same rules as its suggestions
(004, 008). The first rule that matches wins:

| Proposed layer | When |
|---|---|
| Paused | It's already paused in Miniflux |
| Stream | It posted more than about 5 times a day over the last 30 days |
| Faves | You read its last 3 posts in a row, or 4 of its last 5 (008) |
| Background | It has at least 3 posts, and you read none of them one at a time |
| Following | Everything else, including feeds with too few posts to judge |

- **One review screen,** grouped by layer. Each feed shows its reason in one sentence ("You read its
  last 5 posts", "About 22 posts a day") and a layer selector.
- **"Use these"** applies the whole list. **"All in Following"** skips the proposals. Nothing moves
  before one of those taps, as with every suggestion.
- **Reads come from history.** Past reads are split into one-at-a-time and bulk by grouping
  `changed_at`, as in 007. A post starred after it was read has a later `changed_at`, so a few old
  reads may be counted wrong. Acceptable for a first guess you review.
- **The read log is backfilled at the same time.** niceflux records Miniflux's past reads in
  `miniflux_read_log`, so suggestions have history from day one instead of starting from zero.
- **Hidden feeds** (017) aren't proposed; the screen notes how many there are.
- Setup layers have `layer_source = 'setup'` and **don't start the 21-day cooldown**, so
  suggestions can correct a wrong guess right away.
- **Again later:** Curate has "Propose layers again", which shows the same screen for every feed.
- Feeds added after setup start in Following, as before.

## Rejected

- **A: everything starts in Following.** Day one would look like the firehose, and suggestions
  would need weeks of new reading.
- **C: a guided sort, one feed at a time.** Thorough, but about 85 taps.
