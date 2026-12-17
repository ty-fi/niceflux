# 029: Dismissing in niceflux's lists inside Nextflux

Decided 2026-12-17. Replaces 011's hover buttons for the overlay; keeps its swipe and Undo.

## What Nextflux does (checked in its source)

- Clicking a card opens it and marks it read. Right-click, or long-press on a phone, opens a small
  menu: "Mark above as read", "Mark as read / unread". No swipe gestures on cards (only sheets and
  drawers swipe). The list header has "Mark all as read".
- "Mark above as read" and "Mark all as read" send one call for many posts, so niceflux's read
  poller already counts them as bulk skips (007).
- Nextflux's single "Mark as read" is one post in one call, so it looks like a read. In Nextflux's
  own views that's accepted; niceflux's lists offer a real Dismiss instead.

## Decision

- **Nextflux's idiom first:** right-click (desktop) or long-press (phone) on a post in niceflux's
  lists (Home's Faves cards, the Stream, a digest) opens a menu styled like Nextflux's:
  - **Dismiss**
  - **Dismiss this blog's posts (N)** on a Faves card: the blog's posts shown on Home (002)
  - **Open feed**: Nextflux's feed view, with its strip (023)
- **Plus swipe on a phone:** swipe a post left to dismiss it, as in 011. Nothing in Nextflux uses
  that gesture on cards.
- **No hover buttons** on desktop.
- **Undo** after every dismiss, in a toast styled like Nextflux's; the write to Miniflux waits until
  it closes (011).
- **Following lines** are blogs, not posts: their menu has only "Open feed".

## Rejected

- **Menu only.** Consistent, but no quick one-handed dismiss on a phone.
- **011 as it was (hover ✕ and swipe).** Hover buttons behave unlike Nextflux's other lists.
