"""Measure niceflux's CPU in the bench stack (see bench/README.md). Standard library only.

    python3 bench/bench.py idle SECONDS          CPU of every container while nothing happens
    python3 bench/bench.py healthcheck RUNS      CPU of one run of the image's own healthcheck
    python3 bench/bench.py requests TOKEN        CPU per request, for each kind of request

CPU comes from the Docker API's cumulative counters, not `docker exec`, so measuring adds nothing.
"""

from __future__ import annotations

import http.client
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

PROJECT = os.environ.get("BENCH_PROJECT", "niceflux-bench")
BASE = os.environ.get("BENCH_URL", "http://127.0.0.1:13000")
CONTAINERS = ("niceflux", "miniflux", "nextflux", "db")


def container(service: str) -> str:
    return f"{PROJECT}-{service}-1"


# ---- the Docker API, over its unix socket

def _socket_path() -> str:
    host = os.environ.get("DOCKER_HOST", "")
    if host.startswith("unix://"):
        return host[len("unix://"):]
    for path in (os.path.expanduser("~/.docker/run/docker.sock"), "/var/run/docker.sock"):
        if os.path.exists(path):
            return path
    raise SystemExit("can't find the Docker socket; set DOCKER_HOST=unix:///path/to/docker.sock")


class _UnixConnection(http.client.HTTPConnection):
    def __init__(self, path: str):
        super().__init__("localhost")
        self._path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(self._path)


def docker_api(path: str) -> dict:
    conn = _UnixConnection(_socket_path())
    conn.request("GET", path)
    resp = conn.getresponse()
    body = resp.read()
    if resp.status != 200:
        raise SystemExit(f"Docker API {path}: {resp.status} {body[:200]!r}")
    return json.loads(body)


def cpu_ns(service: str) -> int:
    """Total CPU the container has used since it started, in nanoseconds."""
    stats = docker_api(f"/containers/{container(service)}/stats?stream=false&one-shot=true")
    return stats["cpu_stats"]["cpu_usage"]["total_usage"]


def per_minute(ns: int, seconds: float) -> float:
    return ns / 1e6 / seconds * 60


# ---- idle

def idle(seconds: float) -> None:
    before = {s: cpu_ns(s) for s in CONTAINERS}
    start = time.monotonic()
    time.sleep(seconds)
    elapsed = time.monotonic() - start
    after = {s: cpu_ns(s) for s in CONTAINERS}
    print(f"Idle for {elapsed:.0f}s, no requests (niceflux's healthcheck is off here; see below)")
    print(f"  {'container':10s} {'ms/min':>8s} {'% of a core':>12s}")
    for s in CONTAINERS:
        rate = per_minute(after[s] - before[s], elapsed)
        print(f"  {s:10s} {rate:8.1f} {rate / 600:12.3f}")
    with open(_state_file(), "w") as f:
        json.dump({"idle_ms_per_min": per_minute(after["niceflux"] - before["niceflux"], elapsed)}, f)


def _state_file() -> str:
    return os.path.join(os.environ.get("BENCH_OUT", "."), ".idle.json")


# ---- healthcheck

def _interval_seconds(ns: int) -> float:
    return ns / 1e9 if ns else 30.0  # Docker's default


def healthcheck(runs: int) -> None:
    """Run the image's own HEALTHCHECK command `runs` times inside the container."""
    image = docker_api(f"/containers/{container('niceflux')}/json")["Config"]["Image"]
    check = docker_api(f"/images/{image}/json")["Config"].get("Healthcheck") or {}
    test = check.get("Test") or []
    if not test or test[0] == "NONE":
        print("Healthcheck: the image has none")
        return
    if test[0] == "CMD-SHELL":
        command = ["sh", "-c", test[1]]
    else:
        command = test[1:]
    interval = _interval_seconds(check.get("Interval", 0))
    try:
        idle_rate = json.load(open(_state_file()))["idle_ms_per_min"]
    except (OSError, ValueError, KeyError):
        idle_rate = 0.0

    before, start = cpu_ns("niceflux"), time.monotonic()
    failed = 0
    for _ in range(runs):
        failed += subprocess.run(["docker", "exec", container("niceflux"), *command],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0
    elapsed = time.monotonic() - start
    used_ms = (cpu_ns("niceflux") - before) / 1e6 - idle_rate * elapsed / 60
    each = used_ms / runs
    print(f"Healthcheck: {each:.1f} ms per run, every {interval:.0f}s = {each * 60 / interval:.1f} ms/min"
          + (f"  ({failed} of {runs} runs FAILED)" if failed else ""))
    print(f"  {' '.join(test[1:])[:110]}")
    print(f"Idle total for niceflux: {idle_rate + each * 60 / interval:.1f} ms/min")


# ---- requests

class Client:
    def __init__(self, token: str):
        self.cookie = ""
        self.etags: dict[str, str] = {}
        resp = self.request("/niceflux/login", body={"token": token})
        cookie = resp.headers.get("set-cookie", "")
        if "niceflux_session=" not in cookie:
            raise SystemExit(f"sign-in failed: {resp.status}")
        self.cookie = cookie.split(";", 1)[0]

    def request(self, path: str, body: dict | None = None, conditional: bool = False):
        headers = {"Cookie": self.cookie} if self.cookie else {}
        data = None
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        if conditional and path in self.etags:
            headers["If-None-Match"] = self.etags[path]
        req = urllib.request.Request(BASE + path, data=data, headers=headers)
        try:
            resp = urllib.request.urlopen(req, timeout=30)
        except urllib.error.HTTPError as exc:
            resp = exc
        resp.body = resp.read()
        if resp.headers.get("etag"):
            self.etags[path] = resp.headers["etag"]
        return resp

    def json(self, path: str):
        return json.loads(self.request(path).body)


def page_assets(client: Client) -> list[str]:
    """The files Nextflux's page loads, which all pass through niceflux."""
    import re
    page = client.request("/").body.decode("utf-8", "replace")
    return sorted({m for m in re.findall(r'(?:src|href)="(/[^"]+)"', page)})


def requests(token: str) -> None:
    client = Client(token)
    feed_id = client.json("/niceflux/api/curate")["feeds"][0]["feed_id"]
    assets = page_assets(client)

    def page_load(conditional: bool):
        def load():
            for path in ["/", *assets]:
                client.request(path, conditional=conditional)
        return load

    page_load(False)()  # learn the ETags
    scenarios = [
        ("healthz", lambda: client.request("/healthz"), 30),
        ("api/session", lambda: client.request("/niceflux/api/session"), 30),
        ("api/home", lambda: client.request("/niceflux/api/home"), 20),
        ("api/feeds/{id} (feed strip)", lambda: client.request(f"/niceflux/api/feeds/{feed_id}"), 10),
        ("api/curate", lambda: client.request("/niceflux/api/curate"), 5),
        ("api/digests", lambda: client.request("/niceflux/api/digests"), 10),
        ("api/stream", lambda: client.request("/niceflux/api/stream"), 10),
        ("api/history", lambda: client.request("/niceflux/api/history"), 10),
        (f"page load, cold ({len(assets) + 1} files)", page_load(False), 5),
        ("page load, revalidated", page_load(True), 10),
    ]
    print("CPU per request")
    print(f"  {'request':30s} {'niceflux ms':>12s} {'postgres ms':>12s} {'wall ms':>9s}")
    for name, run, n in scenarios:
        run()  # warm up
        a, d, t = cpu_ns("niceflux"), cpu_ns("db"), time.monotonic()
        for _ in range(n):
            run()
        t = time.monotonic() - t
        a, d = cpu_ns("niceflux") - a, cpu_ns("db") - d
        print(f"  {name:30s} {a / 1e6 / n:12.1f} {d / 1e6 / n:12.1f} {t * 1000 / n:9.1f}")


def main(argv: list[str]) -> None:
    if len(argv) != 2 or argv[0] not in ("idle", "healthcheck", "requests"):
        raise SystemExit(__doc__)
    if argv[0] == "idle":
        idle(float(argv[1]))
    elif argv[0] == "healthcheck":
        healthcheck(int(argv[1]))
    else:
        requests(argv[1])


if __name__ == "__main__":
    main(sys.argv[1:])
