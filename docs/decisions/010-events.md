# 010: Which events niceflux records

Decided 2026-12-16. Step 1c, question 5. Closes step 1c.

## Kept

| Event | Used for |
|---|---|
| `open` | Tapping a post |
| `read_time` | Time open in the reader. At 10 s the post counts as read and is marked read in Miniflux (006). |
| `open_original` | Counts as read right away (006) |
| `dismiss` | A skip (002) |
| `rate` | 👍/☹ triggers (009) and rule suggestions (1d) |

Plus `niceflux.miniflux_read_log` (007), which records reads seen in Miniflux and whether each was
part of a bulk read. Renamed from `niceflux.reads`, which was ambiguous.

## Dropped

- **`impression`** (a post row was on screen). It was the denominator for the old engagement score,
  and no trigger uses it now. Faves' "7 days" runs from when the post arrived. Can come back if
  Curate ever wants "shown N times".
- **`return`** (time away from the tab after opening). Replaced by reader time and Open original.
- **Scroll depth.** Not worth it. Resume position (Phase 3) is stored on the post, not as an event.
