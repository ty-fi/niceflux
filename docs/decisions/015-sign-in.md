# 015: Sign in with your Miniflux account

Decided 2026-12-16. Step 9.

## Decision

- niceflux's login page asks for your **Miniflux username and password**, the same ones Nextflux
  uses.
- niceflux checks them by calling Miniflux's `GET /v1/me` with HTTP Basic auth. Only the Miniflux
  user that `MINIFLUX_API_KEY` belongs to can sign in. The password is used for that one call and
  never stored.
- On success niceflux creates a session: a random id in an `HttpOnly; Secure; SameSite=Lax` cookie,
  valid for 90 days, recorded in a small `niceflux.sessions` table. No signing secret to configure.
- Every route except `/login`, `/healthz` and the static app shell needs a session.
- Failed logins are rate-limited (a few tries a minute).
- Signing out deletes that session. Curate has "Sign out everywhere", which deletes them all.
- The background jobs keep using `MINIFLUX_API_KEY`. Sign-in only guards the web app.

## Limits

- Changing your Miniflux password stops new sign-ins but doesn't end existing sessions. Use "Sign
  out everywhere" for that.
- If Miniflux runs with `DISABLE_LOCAL_AUTH` (login only through OAuth2 or a proxy), its API refuses
  Basic auth, so this login can't work. Not the case here. If it ever is, fall back to proxy auth.

## Rejected

- **A shared `APP_TOKEN`.** Works, but it's one more secret to keep.
- **No login in niceflux, relying on the proxy or a private network.** niceflux faces the internet,
  and it holds personal data and can write to Miniflux.
