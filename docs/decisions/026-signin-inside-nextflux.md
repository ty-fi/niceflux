# 026: Signing in to niceflux inside Nextflux

Decided 2026-12-17. Refines 015 for the overlay (021).

## Decision

- **Borrow Nextflux's sign-in.** When the overlay loads without a niceflux session, it reads the
  active account Nextflux keeps in local storage (`accounts:v1`: server URL, plus an API token or a
  username and password) and sends it to niceflux once.
- niceflux checks those credentials with Miniflux's `GET /v1/me`, now accepting an API token as well
  as a username and password, and only accepts the Miniflux user that niceflux's own API key belongs
  to. Then it sets its usual 90-day session cookie (015). It stores no credentials.
- **Signing out of Nextflux signs out of niceflux** too: Nextflux announces it with a
  `nextflux:logout` event, and the overlay ends its session.
- **Fallback:** if the overlay can't find or use Nextflux's account (a Nextflux update changed how it
  stores accounts, say), opening niceflux shows a small sign-in form in its column, as in the
  standalone app. Until then, the reader's 👍/☹ and layer chip stay hidden.

## Why it's acceptable

The overlay runs on the same page as Nextflux, so it could always read that storage. Borrowing it
adds no new exposure; the credentials travel once, over HTTPS, to niceflux on the same hostname.

## Rejected

- **Only a separate niceflux sign-in.** Simple, but a second sign-in on every device.
- **No sign-in; the reverse proxy guards the hostname.** Moves security outside niceflux, which
  stores personal data and writes to Miniflux.
