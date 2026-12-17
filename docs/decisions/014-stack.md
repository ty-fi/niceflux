# 014: Stack, Python and plain JavaScript

Decided 2026-12-16. Step 9. Closes the "Stack" item reopened in 000.

## Decision

- **Server:** Python with FastAPI. Plain SQL through psycopg 3, no ORM.
- **Background jobs** run inside the same process (asyncio tasks): feed sync, polling for new reads
  and grouping bulk reads (007), and the suggestion engine. No separate worker or queue.
- **Front end:** hand-written JavaScript, CSS and HTML served as static files. No bundler, no
  framework, no `node_modules`. Hash routes (012), a service worker, and the sandboxed reader (005).
- **One container** beside Miniflux. Tests with pytest against a real Postgres.

## Why

- Fastest to change while the prototype is rough and changing often, in a language already used
  for linkflux.
- One small container and no build step.

## Rejected

- **B: FastAPI with a front-end framework** (Svelte or Preact, built with Vite). Tidier UI code,
  but a Node toolchain and build step before the first screen. It's the next step if the plain
  JavaScript gets unwieldy: the server stays the same and only the front end is rewritten.
- **C: Go, one binary.** Lightest to run and matches Miniflux, but slower to change while the design
  is still moving.
