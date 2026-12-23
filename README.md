# niceflux

A calmer way to browse your [Miniflux](https://github.com/miniflux/v2) feeds, inside
[Nextflux](https://github.com/electh/nextflux): no unread counts, no firehose. Feeds sit in layers
(Faves, Following, Background, Paused, plus a Stream for frequent posters) that you move up and down,
and niceflux suggests changes, with its reasons, for you to approve. It runs in front of stock
Nextflux and adds itself to Nextflux's own interface, on desktop and mobile. Switch it off and you
have plain Nextflux.

Inspired by Dynomight's [*Feed readers have colossal screaming design issues*](https://dynomight.net/feed-readers/).

**Status: prototype.** The Nextflux overlay (milestones O1–O4) is in:

- **niceflux in Nextflux's sidebar.** Its floating bar switches **Home** (Faves posts as Nextflux
  cards, Following one line per blog), **Digests** (weekly, per category) and **Stream**. Posts open
  in Nextflux's reader. Right-click or long-press to dismiss, or swipe left on a phone, with Undo.
- **In Nextflux's reader:** 👍/☹ in its toolbar, and the feed's layer by its name.
- **On a feed's view:** a strip with the feed's layer and how you've been reading it.
- **A settings window** (⚙ by niceflux in the sidebar): every feed and its layer, "propose layers
  again" (it opens by itself the first time), sign out, and an off switch for the device.
- **Sign-in is borrowed from Nextflux**, with niceflux's own form as a fallback.

niceflux records what you read and skip, but doesn't suggest layer changes yet (M4). The earlier
standalone app is archived as release `v0.1.0`. See [docs/design.md](docs/design.md) for the spec and
build plan (§6), and [docs/decisions/](docs/decisions/) for the decision log.

## What it looks like

Screenshots use invented feeds, in Nextflux's light theme. Everything outside the niceflux pieces is
stock Nextflux.

**Home, with a post open.** niceflux sits in Nextflux's sidebar; its Home shows Faves posts as
Nextflux cards and Following as one line per blog. The floating bar switches Home, Digests and
Stream. In the reader, 👍/☹ join Nextflux's toolbar and the feed's layer sits by its name.

![niceflux's Home in Nextflux's article column, with a post open in Nextflux's reader](docs/screenshots/home-and-reader.png)

**A weekly digest**, as a page beside the list of digests.

![A Science digest for this week, drawn as a page of stories grouped by blog](docs/screenshots/digest.png)

**The feed strip** on Nextflux's own feed view: the feed's layer, and how you've been reading it.

![The feed strip above Nextflux's feed view, opened to show the layer control and a sentence about reading](docs/screenshots/feed-strip.png)

**The settings window:** every feed, its layer and reading record, sortable; first-run setup and the
off switch live here too.

![niceflux's settings window listing feeds with their layers](docs/screenshots/settings-feeds.png)

**On a phone.**

<p>
  <img src="docs/screenshots/phone-home.png" alt="niceflux's Home on a phone" width="300">
  <img src="docs/screenshots/phone-reader.png" alt="A post in Nextflux's reader on a phone, with niceflux's controls" width="300">
</p>

## Running it

niceflux runs next to Miniflux and shares its Postgres, since it reads Miniflux's tables. See
[`deploy/docker-compose.yml`](deploy/docker-compose.yml) for an example stack. To add niceflux to
your own:

1. Copy the `niceflux-db-init` and `niceflux` services into your compose file, and change the
   service names `db`, `miniflux` and `nextflux` in them to yours if they differ.
2. In your `.env`, add `NICEFLUX_DB_PASSWORD` (letters and digits only) and
   `NICEFLUX_MINIFLUX_API_KEY` (Miniflux: Settings → API Keys). `niceflux-db-init` reads your
   Postgres superuser's password from the same variable the `db` service uses.
3. Set `CLEANUP_ARCHIVE_READ_DAYS=180` on Miniflux so read posts are kept as long as unread ones.
4. Point your reverse proxy's Nextflux hostname at niceflux's port instead of Nextflux's. It needs
   HTTPS (the sign-in cookie is `Secure`).
5. `docker compose up -d`, then open `/healthz` on that hostname. Then open Nextflux as usual: sign
   in to Nextflux, and niceflux appears in its sidebar and opens its setup.

To go back to plain Nextflux: turn niceflux off on a device (⚙ → Account), set
`NICEFLUX_OVERLAY=off` for every device, or point the proxy straight at Nextflux again.

`niceflux-db-init` runs on every `docker compose up` and exits. It creates niceflux's own database
role if it's missing, keeps its password in step with `.env`, and lets it read only the four Miniflux
tables niceflux needs. It's safe to run any number of times. To set the role up by hand instead, see
[`deploy/init-niceflux.sql`](deploy/init-niceflux.sql).

| Env | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | required | Miniflux's Postgres, as the `niceflux` role |
| `MINIFLUX_URL`, `MINIFLUX_API_KEY` | required | Miniflux's API (Settings → API Keys) |
| `NEXTFLUX_UPSTREAM` | required | Where the Nextflux container answers, e.g. `http://nextflux:3000` |
| `NICEFLUX_OVERLAY` | `on` | `off` serves plain Nextflux to every device |
| `FAVES_RECENT_POSTS`, `FAVES_DAYS`, `STREAM_DAYS` | `3`, `7`, `7` | See design.md §5.8 |
| `DIGEST_WEEKS` | `2` | How many weeks each digest covers (decision 042); `1` for weekly digests |
| `READECK_URL`, `READECK_TOKEN` | none | Optional: list unread Readeck bookmarks in a Readeck view (decision 038). The URL as your browser reaches Readeck; a Readeck API token (Profile → API tokens) with bookmarks: read |
| `READECK_INTERNAL_URL` | `READECK_URL` | Where niceflux's server reaches Readeck, if that's a different address (say, on the Docker network) |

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

`bench/run.sh` measures niceflux's CPU (idle, its healthcheck, and per request) in a local copy of
the stack with synthetic data, so a change can be compared with `main` or a published image. See
`bench/README.md`.
