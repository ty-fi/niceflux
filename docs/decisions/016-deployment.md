# 016: Deployment, copied from linkflux

Decided 2026-12-16. Step 9. Closes step 9.

## Decision

Follow linkflux's setup (`ty-fi/linkflux`: `Dockerfile`, `deploy/`, `.github/workflows/ci.yml`):

- **Image:** `python:3.12-slim`, dependencies from `requirements.txt`, runs as a non-root system
  user, `EXPOSE 8000`, and a `HEALTHCHECK` that calls `/healthz`. `ENTRYPOINT ["python", "-m",
  "niceflux"]`.
- **CI:** GitHub Actions runs pytest against a `postgres:17-alpine` service, then on pushes builds
  and publishes `ghcr.io/ty-fi/niceflux` for amd64 and arm64. Tags: `latest` on main, semver on
  `v*` tags, and the commit sha.
- **Compose:** `deploy/docker-compose.yml` is an example stack (Postgres, Miniflux, Nextflux,
  niceflux) to merge into your own. niceflux publishes `8082:8000` (linkflux uses 8081), reaches
  Miniflux at `http://miniflux:8080` in the same compose project, or at the host's address and
  Miniflux's published port when deployed separately (as linkflux's README describes).
- **Database role:** `deploy/init-niceflux.sql`, run once as in linkflux. Unlike linkflux,
  niceflux reads Miniflux's tables, so the role also gets `SELECT` on `entries`, `feeds`,
  `categories` and `schema_version`.
- **HTTPS:** niceflux needs it, because the PWA only installs over HTTPS and the session cookie is
  `Secure` (015). Put it behind the same reverse proxy that serves Miniflux and Nextflux, on its own
  hostname.

## Differences from linkflux

- niceflux has no webhook and no `CORS_ORIGINS`: nothing else calls its API.
- The compose example uses Nextflux (`electh/nextflux`) where linkflux's uses ReactFlux.
