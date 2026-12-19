# 036: Feeds as a tier list; feed icons

Decided 2026-12-18. Mockup: `docs/mockups/12-feed-tiers/`. Adds to 027 and 030.

## Decision

- **The settings window's Feeds page has two views: Tiers (the default) and List.** List is
  today's page: filters, sorting, stats, unsubscribe.
- **Tiers:** one row per layer, in Home's order (Faves, Following, Background, Stream, Paused), a
  small tile per feed, sorted by name. Feeds hidden in Miniflux sit greyed in their row.
- **A tile** shows the feed's icon, its name, and five squares for its last 5 posts, blue where you
  read one one at a time (as in the feed strip, 023). Clicking a tile shows its stats, the layers,
  Open feed and Unsubscribe (on a phone, as a sheet). The mockup showed this on hover; a pop-up
  with buttons in it is hard to reach on hover, and clicking works on a phone too.
- **Moving:** drag a tile to another row; the row lights up while you're over it. The move saves
  at once, with Undo. Dropping on Paused asks first, then pauses the feed in Miniflux. Keyboard:
  ↑/↓ on a focused tile moves it a row. On a phone, tapping a tile opens a sheet with the layers.
- **Feed icons are the feeds' own favicons**, from Miniflux, wherever niceflux shows a feed's icon
  (tiles, Home's cards and Following lines, digest pages). A feed without one keeps the RSS icon.

## Rejected

- **Tiers only.** List is still the place to sort by what you read and see the numbers.
- **Coloured letters for icons.** Less recognisable than the favicons Miniflux already has.
