# 034: niceflux and Nextflux as sidebar tabs, with History

Decided 2026-12-18. Mockup: `docs/mockups/10-sidebar-tabs/`. Replaces 024's single sidebar item and,
on desktop, its floating bar.

## Decision

- **The top of the sidebar has two tabs, styled like a browser's: niceflux and Nextflux.** The
  active tab joins the sidebar below it. The tab you're on is remembered. niceflux's settings (⚙)
  sit at the end of the tab row. Nextflux's own header (name, last synced, sync, add feed) stays
  above the tabs.
- **On the niceflux tab** the sidebar lists **Home · Digests · Stream**, styled like Nextflux's own
  items, then **History**.
- **On the Nextflux tab** Nextflux's sidebar is back, unchanged, with its own floating bar.
- **niceflux's floating bar goes on desktop**, where the sidebar now switches views. **On a phone it
  stays**, since the sidebar is a drawer there.
- **History** is collapsible, and remembers whether it's open. It lists posts you read one at a
  time anywhere in Miniflux, newest first (title, blog, when): not bulk "mark all as read" or
  dismisses (007). The last 20, then "Show more". Clicking one opens it in the reader.
- "niceflux · off" (028) still turns the overlay off; the tabs go with it.

## Rejected

- **A pill-shaped switch** like Nextflux's floating bar, in place of tabs.
- **History of posts opened through niceflux only.** Reads in Nextflux's own lists count too.
