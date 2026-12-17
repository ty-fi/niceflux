# 027: Setup and Curate in a niceflux settings window

Decided 2026-12-17. Mockup: `docs/mockups/09-setup-and-curate/` (option A). Gives the standalone
app's Setup and Curate pages (020, 022) a home inside Nextflux.

## Decision

- A **⚙ on niceflux's sidebar item** (on a phone, in Home's header) opens a window styled like
  Nextflux's own Settings (a full-screen sheet on a phone). Three sections:
  - **Feeds:** every feed with its category, last post, posts in 30 days, reading squares, a layer
    menu, and unsubscribe (with a confirm). Filters by layer. Feeds hidden in Miniflux are listed,
    greyed (017).
  - **Setup:** "Propose layers again": the first-run review (020) for every feed.
  - **Account:** sign out of niceflux, sign out everywhere (015), and the per-device on/off switch
    (028).
- **On first run** the window opens by itself on Setup.
- It is niceflux's own window, drawn by the overlay; Nextflux's Settings dialog is left alone
  (React redraws it, so adding a tab there would be fragile).
- Changing one feed still happens where you are: the feed strip (023) and the reader's chip (025).

## Later, maybe

An overview in the empty reader pane on desktop (option C): feeds per layer and suggestions
waiting.

## Rejected

- **B: "Feeds" as a fourth view in the floating bar.** An admin list among the reading views, and a
  longer bar.
- **C: no Curate page, only a ⋯ menu.** No single place to look over or bulk-change feeds, and the
  overview has no home on a phone.
