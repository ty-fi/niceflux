"""The rules behind layer suggestions and first-run proposals, and their constants (design.md §3.3).

Every rule is a plain count you can say in one sentence (decision 006).
"""

from __future__ import annotations

from dataclasses import dataclass

BOUNCE_MS = 10_000             # time in the reader before a post counts as read (006)
BULK_READ_MIN = 3              # posts sharing one changed_at that make a bulk read, a skip (007)
STREAM_POSTS_PER_DAY = 5       # more than this → Stream (004)
STREAM_RATE_DAYS = 30          # ...averaged over this many days
FAVES_IN_A_ROW = 3             # last 3 posts read in a row → Faves (008)
FAVES_OF_LAST = (4, 5)         # ...or 4 of the last 5
BACKGROUND_MIN_POSTS = 3       # fewer posts than this is too little to judge (020)


@dataclass
class FeedHistory:
    """What Miniflux's history says about one feed."""

    disabled: bool
    total_posts: int           # posts Miniflux still has (up to 180 days, 013)
    recent_posts: int          # published in the last STREAM_RATE_DAYS
    last_five: list[str]       # newest first: 'read' (one at a time), 'bulk' or 'unread'
    single_reads: int          # posts read one at a time, of all it still has
    bulk_reads: int


def proposed_layer(h: FeedHistory) -> tuple[str, str]:
    """First-run proposal (decision 020): (layer, reason). The first rule that matches wins."""
    if h.disabled:
        return "paused", "Paused in Miniflux"

    per_day = h.recent_posts / STREAM_RATE_DAYS
    if per_day > STREAM_POSTS_PER_DAY:
        return "stream", f"About {round(per_day)} posts a day"

    in_a_row = 0
    for status in h.last_five:
        if status != "read":
            break
        in_a_row += 1
    read_of_five = h.last_five.count("read")
    wanted, of = FAVES_OF_LAST
    if in_a_row >= FAVES_IN_A_ROW:
        return "faves", f"You read its last {in_a_row} posts"
    if len(h.last_five) >= of and read_of_five >= wanted:
        return "faves", f"You read {read_of_five} of its last {of}"

    if h.total_posts >= BACKGROUND_MIN_POSTS and h.single_reads == 0:
        reason = f"None of its {h.total_posts} posts read"
        if h.bulk_reads:
            reason += f" ({h.bulk_reads} cleared in bulk)"
        return "background", reason

    if h.total_posts == 0:
        return "following", "No posts in the last 6 months"
    if h.total_posts < BACKGROUND_MIN_POSTS:
        return "following", "Too few posts to judge"
    return "following", f"You read {read_of_five} of its last {len(h.last_five)}"
