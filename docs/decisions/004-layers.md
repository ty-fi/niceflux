# 004: Layers

Decided 2026-12-16. Replaces the old tier model (Front / Regular / Digest / Shelf). Applied to
`design.md` §2 (write-back row), §3.1, §3.2 and §3.4.

## Settled

**Faves**
- New posts from favorite blogs, plus posts from any feed that match a **saved search**.
- A post leaves Faves after **7 days on screen unread**.
- **3 posts in a row** leaving Faves unread → suggest demoting that blog, or retiring that search.
- A Faves blog with no unread posts left in Faves drops into Following until it posts again.
  (Refines 003.)

**Following**
- One compact line per blog.
- Blogs with unread posts come first. Below them are blogs with nothing unread, sorted by latest
  post, slightly faded.
- Expect the list to be long: the interface shows only part of it at a time.
- **About a month without interacting** with a blog → suggest demoting it.

**Interacting** means reading a post anywhere (Miniflux read state, so Nextflux counts).
Dismissing does not count.

**Digest**
- **One weekly digest per Miniflux category**, covering **every feed** in that category, not only
  demoted ones.
- The latest digest is easy to reach. Older digests are archived and can be opened.

**Stream** (for frequent posters)
- A separate stream you visit on purpose: news feeds in time order, no read state, and posts
  expire after a day or two, so nothing piles up. *(Read state added in 017: Stream posts are marked read when
  opened.)*
- Home shows at most one quiet line about it, never a count.
- Saved searches can lift Stream posts into Faves.
- niceflux spots feeds posting more than about 5 times a day and suggests moving them to the Stream.

- **Stream feeds are left out of the weekly digests**, which they'd swamp.

**Demotion chain:** Faves → Following → Background (off Home, still in its category's digest) →
Paused → Unsubscribed.

- **Pause** uses the Miniflux API (`PUT /v1/feeds/{id}`, `disabled: true`): fetching stops, posts
  are kept, and it can be undone. This widens §2's write-back row.
- **Unsubscribe** (`DELETE /v1/feeds/{id}`) deletes the feed's stored posts in Miniflux, so it's a
  separate action on Curate that asks you to confirm.
- Verify both API calls against the running Miniflux version in step 9.

**Background → Paused** is suggested rarely: only when a blog **hasn't posted in 6 months**. There
is no engagement-based demotion out of Background. How the digest itself looks is designed in
step 4.

**Meta-suggestion:** when a rule or saved search fires much more or much less often than expected,
niceflux softly asks you to review it. Designed in step 1d.

## Names

Chosen from a set of options: **Faves** (was Front), **Following** (was feed list), **Background**
(was Digest only), **Stream** (was Wire), **Paused**.
