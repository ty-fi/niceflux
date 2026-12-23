# Bench

Measures how much CPU niceflux uses, on your own machine, against the same stack it runs in:
Postgres, Miniflux 2.3.6 and Nextflux, with synthetic feeds and posts (nothing is fetched from the
internet). Use it to compare a change with what's running now.

```sh
bench/run.sh                                     # the working tree
bench/run.sh main                                # any commit, branch or tag
bench/run.sh --image ghcr.io/ty-fi/niceflux:latest
```

It needs Docker 25 or later (with Compose v2), `curl` and Python 3. A run takes about 7 minutes,
most of it the idle measurement. Settings: `IDLE_SECONDS` (300), `SEED_FEEDS` (150), `SEED_POSTS`
(180 per feed), `KEEP=1` to leave the stack up afterwards (niceflux on <http://127.0.0.1:13000>).

## What it reports

- **Idle:** CPU per minute of each container while nothing happens, so niceflux sits beside
  Miniflux and Nextflux. niceflux's healthcheck is off during this window, so a check that happens
  to land in it doesn't skew the result.
- **Healthcheck:** the image's own `HEALTHCHECK` command, run 10 times inside the container: CPU per
  run, and per minute at its interval. Added to idle, that's niceflux's total at rest.
- **Per request:** CPU in niceflux and in Postgres for each API call, and for a page load through
  the Nextflux proxy, both cold and with every file revalidated (304s).

CPU comes from Docker's cumulative counters, read over its API rather than with `docker exec`, so
measuring adds nothing. Results are printed and saved in `bench/results/` (not committed).

## Reading the numbers

Your machine is probably faster than the server niceflux runs on, so absolute numbers will be lower
than there; comparisons between two runs on the same machine hold. Idle numbers vary by ±10–20%
between runs, mostly from when the 3-minute read poll and 10-minute feed sync land: compare
differences larger than that, or raise `IDLE_SECONDS`.
