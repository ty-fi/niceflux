# 021: niceflux lives inside Nextflux

Decided 2026-12-17, after using the standalone prototype on a real install. Mockup:
`docs/mockups/05-nextflux-overlay/` (option A), drawn on real Nextflux screenshots.

## Why

The standalone app works, but it gives up Nextflux's reading experience and the design sense
already built into it. Rebuilding that in niceflux would take far longer than adding niceflux's
model to Nextflux. Other Miniflux frontends were no easier to build on (similar size, or abandoned).

## Decision

niceflux adds itself to **stock Nextflux**, without forking it:

- **A niceflux group in Nextflux's sidebar**, above "Articles": Home, Stream, Digests. *(Refined in
  024: one sidebar item, with Home · Digests · Stream in Nextflux's floating bar.)* Picking one
  fills Nextflux's article column with niceflux's list, styled like Nextflux's cards. On a phone the
  group is in Nextflux's drawer, and the list fills the screen.
- **Posts open in Nextflux's own reader.** niceflux's lists navigate Nextflux to
  `/feed/{feed_id}/article/{entry_id}`.
- **Reader controls:** beside Nextflux's toolbar, a chip with the post's feed layer (a menu to
  change it), plus 👍 and ☹. Details are designed next.
- **Nextflux's own views stay untouched**: All, Starred, feeds and categories are one click away.
- **How it's served:** niceflux sits in front of Nextflux at Nextflux's hostname. It serves its own
  paths (`/niceflux/…`), passes everything else through to the Nextflux container, and adds one
  `<script>` to Nextflux's page on the way. Nextflux sends no Content-Security-Policy, so the script
  runs, and being on the same hostname lets it call niceflux's API with its session cookie.
- ~~**The standalone app stays** as a fallback and as the home of the full Curate page.~~ Archived instead (022).

## Consequences

- **Fragile by nature.** The overlay depends on Nextflux's page structure. *(028: rather than pinning
  Nextflux, the overlay pauses itself when Nextflux changes, and has on/off switches.)*
- **Signing in:** the overlay needs a niceflux session, once per device (90 days, 015).
- **The 10-second bounce guard (006) doesn't apply to posts read in Nextflux.** Nextflux marks a
  post read when it opens. The read poller (007) still records the read, as a one-at-a-time read.
- **Unsynced posts:** Nextflux can only open posts it has synced on that device. Older digest or
  Background posts it doesn't have open in niceflux's own reader, or the original.

## Rejected

- **B: niceflux's Home in Nextflux's empty reader pane.** Small change on desktop, but a phone has
  no empty pane, so it needs A's drawer entry anyway.
- **C: controls only, with niceflux hiding Background and Stream feeds via Miniflux.** Least code,
  but Nextflux keeps unread counts and has no Faves, and it reverses "niceflux never writes layers
  into Miniflux".
- **Forking Nextflux.** One integrated app, but a fork of an active project to maintain.
- **Miniflux's own UI with its Custom JavaScript setting.** An official extension point, but you'd
  read in Miniflux's UI, which Nextflux replaced.
