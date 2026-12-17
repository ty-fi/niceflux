# 025: Reader controls, folded into Nextflux's reader

Decided 2026-12-17. Mockup: `docs/mockups/08-reader-controls/` (option B), drawn on Nextflux's real
reader, desktop and phone.

## Decision

- **👍 and ☹ join Nextflux's own toolbar pill**, before its Unread and Star, styled like its icons.
  Tapping the active one clears the rating. They feed decision 009's triggers.
- **The feed's layer is a small chip after the feed's name** at the top of the article
  ("Pell's Almanac · Faves ▾"). Its menu: Faves, Following, Background, Stream, then
  "Pause in Miniflux…" (with a confirm) and "Open feed" (Nextflux's feed view, with its strip, 023).
- **No Dismiss in the reader.** Nextflux marks a post read when it opens, so skipping happens in the
  lists.
- On a phone, Nextflux's pill grows by two icons; it still fits.

## Later, if ratings turn out rare

Add option C's end-of-post prompt ("How was it? 👍 ☹") on top of this.

## Rejected

- **A: a separate niceflux pill** beside Nextflux's (floating at the bottom on a phone). Clear, but
  a second toolbar, and on a phone it sits over the text.
- **C: only an end-of-post panel.** Rating at the natural moment, but posts left partway never get
  asked.
