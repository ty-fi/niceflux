# niceflux

A calmer way to browse your [Miniflux](https://github.com/miniflux/v2) feeds: no unread counts, no
firehose. Feeds sit in layers (Faves, Following, Background, Paused, plus a Stream for
frequent posters) that you promote and demote, and
niceflux suggests changes, with its reasons, for you to approve. It's an installable web app for
desktop and mobile that runs as a sidecar next to Miniflux.

Inspired by Dynomight's [*Feed readers have colossal screaming design issues*](https://dynomight.net/feed-readers/).

**Status: early prototype.** Milestones M0–M3 are in: sign in with your Miniflux account, a
first-run setup that proposes a layer for each feed, Home, the reader with 👍/☹, dismissing with Undo
(hover on desktop, swipe on mobile), the Stream, weekly Digests, blog pages, Curate, and the optional
Talking about page. niceflux records what you read and skip, but doesn't suggest layer changes yet
(M4), and doesn't work offline yet (M5). See [docs/design.md](docs/design.md) for the
spec and its build plan (§6), and [docs/decisions/](docs/decisions/) for the decision log.

## Running it

niceflux runs next to Miniflux and shares its Postgres, since it reads Miniflux's tables. See
[`deploy/docker-compose.yml`](deploy/docker-compose.yml) for an example stack. To add niceflux to
your own:

1. Copy the `niceflux-db-init` and `niceflux` services into your compose file, and change the
   service names `db` and `miniflux` in them to yours if they differ.
2. In your `.env`, add `NICEFLUX_DB_PASSWORD` (letters and digits only) and
   `NICEFLUX_MINIFLUX_API_KEY` (Miniflux: Settings → API Keys). `niceflux-db-init` reads your
   Postgres superuser's password from the same variable the `db` service uses.
3. Set `CLEANUP_ARCHIVE_READ_DAYS=180` on Miniflux so read posts are kept as long as unread ones.
4. `docker compose up -d`, then open niceflux's `/healthz`.

`niceflux-db-init` runs on every `docker compose up` and exits. It creates niceflux's own database
role if it's missing, keeps its password in step with `.env`, and lets it read only the four Miniflux
tables niceflux needs. It's safe to run any number of times. To set the role up by hand instead, see
[`deploy/init-niceflux.sql`](deploy/init-niceflux.sql).

| Env | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | required | Miniflux's Postgres, as the `niceflux` role |
| `MINIFLUX_URL`, `MINIFLUX_API_KEY` | required | Miniflux's API (Settings → API Keys) |
| `NEXTFLUX_URL` | unset | Nextflux's public URL, for "Open in Nextflux" links |
| `LINKFLUX_URL` | unset | Enables the Talking about page |
| `FAVES_RECENT_POSTS`, `FAVES_DAYS`, `STREAM_DAYS` | `3`, `7`, `2` | See design.md §5.8 |

`/healthz` reports whether niceflux can reach the database and Miniflux, and whether Miniflux's
schema is a version the tests cover (Miniflux 2.3.6).

```sh
docker compose exec niceflux python -m niceflux sync   # sync feeds from Miniflux now
```

## Development

```sh
docker run -d --name pg -p 5432:5432 -e POSTGRES_PASSWORD=pg postgres:17-alpine
pip install -r requirements-dev.txt        # Python 3.11+
TEST_DATABASE_URL=postgresql://postgres:pg@localhost/postgres pytest
```

The tests load a stand-in for Miniflux's tables (`tests/miniflux_schema.sql`, matching Miniflux
2.3.6) into that database, replacing whatever is there, so use a scratch Postgres. CI runs the
tests on every push. Pushes to `main` and `v*` tags publish a multi-arch image (amd64 and arm64) to
`ghcr.io/ty-fi/niceflux` (`latest` and version tags). Pushes to `dev` publish the prototype as
`ghcr.io/ty-fi/niceflux:dev`.
