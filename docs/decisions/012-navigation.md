# 012: Navigation, Home as the hub

Decided 2026-12-16. Step 3. Mockup: `docs/mockups/03-navigation/` (option A).

## Decision

- **No tab bar or sidebar.** Home is the hub, as laid out in 003, and every other place is reached
  from it and returns to it ("hub and spoke").
- **Stream:** the quiet "Stream · updated 4 min ago" line near the bottom of Home opens it.
- **Digests:** the "This week's digests" card opens one category's digest. Older weeks are linked
  from the card.
- **Curate:** a link in Home's header. Talking about sits beside it when `LINKFLUX_URL` is set.
- **Blog pages:** tapping a blog name, anywhere.
- **Back:** every page other than Home has a "‹ Home" (or "‹ back") link at the top, since an
  installed PWA has no browser back button. Each page also has its own URL (hash routes), so the
  browser's back works on desktop.
- **Desktop:** the two panes stay (005). Stream, a Digest or a blog page replaces the list on the
  left, and a post opened from it still shows on the right. Curate takes the full width.

## Why

- Platform conventions (Apple's Human Interface Guidelines, Material Design) put places of equal
  importance, used often, in a tab bar or sidebar. Here Home gets nearly all the use, Digests
  are weekly, and Stream is meant to be visited on purpose (004). That is the hub-and-spoke case.
- A visible Stream tab would invite checking it, which the layers are meant to prevent.
- Nothing new to build: Home already has the Stream line and the Digests card.

## Rejected

- **B: a tab bar on mobile, a sidebar on desktop.** Familiar from feed readers, but treats
  Stream and Digests as equals of Home and costs a third column on desktop.
- **C: a Home · Stream · Digests switcher at the top.** Kept as the fallback.

## To watch in the prototype

- If Stream or Digests feel buried at the bottom of Home, switch to C: add the switcher and drop
  the Stream line.
