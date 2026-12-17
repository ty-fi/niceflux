# 028: One hostname, one Nextflux, and an off switch

Decided 2026-12-17. Refines how 021 is served; replaces the idea of a separate `nice.` hostname with
its own pinned Nextflux.

## Decision

- **One hostname.** The reverse proxy points Nextflux's hostname (`next.tyfi.computer`) at niceflux,
  which passes everything through to the single Nextflux container and adds its script. One Nextflux
  sign-in, one synced cache, no second hostname.
- **Per-device switch.** niceflux's settings window (027, Account) has "Turn off niceflux on this
  device". The overlay then loads nothing but a small muted "niceflux · off" item in the sidebar to
  turn it back on. Stored in the browser.
- **Server switch.** `NICEFLUX_OVERLAY=off` makes niceflux a pure pass-through: every device sees
  stock Nextflux.
- **Self-pause.** On load the overlay checks the Nextflux landmarks it relies on (sidebar, article
  column, toolbar labels). If any is missing, it stays out of the way and shows a small "niceflux
  paused: Nextflux changed" note instead of half-working.
- So **Nextflux can keep auto-updating** (Watchtower). The worst case is niceflux pausing itself
  until the overlay is adapted.

## Consequences

- niceflux is on the path to Nextflux: if its container is down, Nextflux's hostname is down too.
  `restart: unless-stopped` covers crashes; the manual fallback is pointing the proxy straight back at
  Nextflux.

## Rejected

- **A second hostname with its own pinned Nextflux.** Two sign-ins and two caches, to protect against
  updates that the self-pause now handles.
