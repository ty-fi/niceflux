# 013: What Miniflux and Nextflux actually do, and a 180-day memory

Decided 2026-12-16. Step 9, first part: the checks flagged in 004, 005 and 007. Checked by reading
the source of Miniflux 2.3.6 (the latest release, 2026-11-29) and Nextflux's `main` (2026-10-17).

## Findings

- **Miniflux schema.** Every table and column the spec reads exists in 2.3.6. `schema_version`
  is still there for the schema guard.
- **Bulk reads (007) hold.** "Mark all as read" and `PUT /v1/entries` with several ids set
  `changed_at = now()` in one statement, so those posts share one `changed_at`.
- **Images (005).** Miniflux's media proxy rewrites image URLs only when it serves content (its API,
  UI, Fever and Google Reader APIs). `entries.content` keeps the original URLs. So niceflux fetches a
  post's content with `GET /v1/entries/{id}`, which returns `http` images routed through Miniflux's
  proxy (the default `MEDIA_PROXY_MODE=http-only`). That needs Miniflux's `BASE_URL` set to its
  public URL, which it normally is.
- **Old posts are deleted now.** Since a mid-2026 release Miniflux no longer marks cleaned-up posts
  `removed`. It deletes them (keeping only a hash so they aren't fetched again). Read posts go
  after `CLEANUP_ARCHIVE_READ_DAYS` (default 60) and unread posts after
  `CLEANUP_ARCHIVE_UNREAD_DAYS` (default 180), both counted from when the post was fetched. Starred
  posts are kept. A negative value turns a cleanup off.
- **Nextflux mark-as-read on scroll** is off by default. When on, it sends one API call per post, so
  niceflux would count scrolled-past posts as reads, not skips. Leave it off.
- **Nextflux "mark all as read"** sends one call for all the posts (or uses the feed's
  mark-all-as-read), so it counts as a bulk skip, as intended.
- **Link to one post in Nextflux:** `NEXTFLUX_URL/feed/{feed_id}/article/{entry_id}`, using
  Miniflux's ids. It shows posts Nextflux has synced on that device. Not yet tried in a browser.

## Decision: a 180-day memory

- Set Miniflux's **`CLEANUP_ARCHIVE_READ_DAYS=180`**, so read posts are kept as long as unread ones
  (`CLEANUP_ARCHIVE_UNREAD_DAYS` stays at its default, 180). niceflux still keeps no copy of posts.
- Everything niceflux knows about a blog's posts covers the last 180 days. "Last N posts" signals
  use whatever posts are left in that window.
- A blog with no posts left in that window shows on Home as "nothing in 6 months", faded, at the
  bottom of Following.
- The compose example and README say to set this on Miniflux. niceflux can't read Miniflux's
  settings, so it doesn't check.

## Rejected

- **Turning Miniflux's cleanup off.** Keeps everything, but you'd rather try a bounded memory first.
- **niceflux keeping its own record of each post.** More to build, and bends "niceflux keeps no
  copy of posts". Revisit if 180 days proves too short for rare posters.

## To watch in the prototype

- Whether rare posters lose too much: a blog that posts every few months may show only one or two
  posts, and its "last 7 posts" signals won't have enough to go on.
