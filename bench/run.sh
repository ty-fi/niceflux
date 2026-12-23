#!/usr/bin/env bash
# Measure niceflux's CPU: idle, its healthcheck, and per request. See bench/README.md.
#
#   bench/run.sh                    the working tree, built now
#   bench/run.sh REF                a commit, branch or tag, e.g. v0.4.6 or main
#   bench/run.sh --image IMAGE      a published image, e.g. ghcr.io/ty-fi/niceflux:latest
#
# Settings: IDLE_SECONDS (300), SEED_FEEDS (150), SEED_POSTS (180 per feed), KEEP=1 to leave the
# stack running afterwards. Results are also saved in bench/results/.
set -euo pipefail

BENCH="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$BENCH/.." && pwd)"
IDLE_SECONDS="${IDLE_SECONDS:-300}"
SEED_FEEDS="${SEED_FEEDS:-150}"
SEED_POSTS="${SEED_POSTS:-180}"

if [[ "${1:-}" == "--image" ]]; then
  NICEFLUX_IMAGE="${2:?--image needs an image name}"
  LABEL="$(echo "$NICEFLUX_IMAGE" | tr '/:' '__')"
  docker pull -q "$NICEFLUX_IMAGE" > /dev/null
elif [[ -n "${1:-}" ]]; then
  SHA="$(git -C "$REPO" rev-parse --verify --short "$1^{commit}")"
  LABEL="$(echo "$1" | tr '/:' '__')-$SHA"
  NICEFLUX_IMAGE="niceflux:bench-$SHA"
  echo "Building $1 ($SHA)…"
  git -C "$REPO" archive "$SHA" | docker build -q -t "$NICEFLUX_IMAGE" - > /dev/null
else
  LABEL="working-tree"
  NICEFLUX_IMAGE="niceflux:bench-working"
  echo "Building the working tree…"
  docker build -q -t "$NICEFLUX_IMAGE" "$REPO" > /dev/null
fi
export NICEFLUX_IMAGE NICEFLUX_MINIFLUX_API_KEY=""

compose() { docker compose -f "$BENCH/docker-compose.yml" "$@"; }
cleanup() { [[ "${KEEP:-}" == "1" ]] || compose down -v --remove-orphans > /dev/null 2>&1 || true; }
trap cleanup EXIT

mkdir -p "$BENCH/results"
export BENCH_OUT="$BENCH/results"
OUT="$BENCH/results/$(date +%Y%m%d-%H%M%S)-$LABEL.txt"

echo "Starting Postgres, Miniflux and Nextflux…"
compose down -v --remove-orphans > /dev/null 2>&1 || true
compose up -d --wait db miniflux nextflux > /dev/null 2>&1

NICEFLUX_MINIFLUX_API_KEY="$(curl -fsS -u admin:bench-password -X POST http://127.0.0.1:18080/v1/api-keys \
  -d '{"description":"bench"}' | python3 -I -c 'import json, sys; print(json.load(sys.stdin)["token"])')"
export NICEFLUX_MINIFLUX_API_KEY

echo "Seeding $SEED_FEEDS feeds × $SEED_POSTS posts…"
compose exec -T db psql -U miniflux miniflux -q -v ON_ERROR_STOP=1 \
  -v feeds="$SEED_FEEDS" -v posts="$SEED_POSTS" < "$BENCH/seed.sql"

echo "Starting niceflux ($NICEFLUX_IMAGE)…"
compose up -d niceflux > /dev/null 2>&1
for _ in $(seq 60); do
  curl -fsS http://127.0.0.1:13000/healthz 2> /dev/null | grep -q '"status":"ok"' && break
  sleep 1
done
curl -fsS http://127.0.0.1:13000/healthz | grep -q '"status":"ok"' || { echo "niceflux didn't become healthy"; exit 1; }
sleep 20  # let start-up work (the first feed sync, the first read poll) finish

{
  echo "niceflux bench: $LABEL ($NICEFLUX_IMAGE), $(date '+%Y-%m-%d %H:%M')"
  echo "$SEED_FEEDS feeds × $SEED_POSTS posts; Docker $(docker version -f '{{.Server.Version}}'), $(docker info -f '{{.NCPU}}') CPUs"
  echo
  python3 -I "$BENCH/bench.py" idle "$IDLE_SECONDS"
  echo
  python3 -I "$BENCH/bench.py" healthcheck 10
  echo
  python3 -I "$BENCH/bench.py" requests "$NICEFLUX_MINIFLUX_API_KEY"
} | tee "$OUT"
echo
echo "Saved to ${OUT#$REPO/}"
