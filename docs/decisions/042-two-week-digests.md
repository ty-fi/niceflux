# 042: Digests cover two weeks, labelled by their dates

Decided 2026-12-19. Mockup: `docs/mockups/18-two-week-digests/` (option C). Changes 018's digest
weeks; keeps 039's list.

## Decision

- **Each digest covers two weeks**, Sunday to the second Saturday, in your Miniflux profile's
  timezone (018). The length is a setting, **`DIGEST_WEEKS`** (default 2); 1 gives weekly digests.
- **Periods are fixed**, counted from Sunday Dec 13 2026, so they never shift: Dec 13–26, then
  Dec 27–Jan 9, and before it Nov 29–Dec 12.
- **Labelled by their dates** ("Dec 13–26", "Nov 29–Dec 12"); the current one adds "· still filling
  up". No "This week" / "Last week" names.
- Everything else from 039 stays: one row per category, the ⌄ opens its 3 most recent periods,
  "See more" up to 9. Read state (032) is kept for digests whose start date matches.

## Rejected

- **A: "This fortnight", "Fortnight of Nov 15".** Odd if you don't say "fortnight".
- **B: "These two weeks", "Two weeks of Nov 15".** Clumsy.
