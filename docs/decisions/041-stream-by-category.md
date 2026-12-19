# 041: The Stream by category; each a page of feeds; a week of posts

Decided 2026-12-19. Mockup: `docs/mockups/17-stream-categories/`. Changes 024's Stream (one list of
posts, newest first) and 017's window.

## Decision

- **The Stream list has one row per category with Stream feeds**, with the newest post's age after
  the name. Clicking a row draws that category's page in the reader pane, like a digest (030); on a
  phone the page replaces the list, with a back button.
- **A category's page lists just its feeds**: icon, name, newest post's age. Clicking a feed opens
  it to its posts, each with a thumbnail and the start of its text (as 040), its reading time and
  age, grouped by day (Today, Yesterday, then weekday names). Several feeds can be open at once.
- **An open feed shows its newest 10 posts; "Show older"** shows the rest of the window.
- **Posts stay for 7 days**: `STREAM_DAYS` defaults to 7, up from 2 (017).
- Categories and feeds are sorted by newest post. A feed or category fades when all its posts in
  the window are read; feeds with none in the window aren't listed. No counts (004).
- Clicking a post opens it in the reader and marks it read (017); dismiss works as before.
