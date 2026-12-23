-- Synthetic data for the bench: :feeds feeds in 8 categories, :posts posts each, one every 13 hours.
-- The newest 6 of each feed are unread. Read posts were read one at a time, except every fifth,
-- which was cleared in bulk with the same post of every other feed (decision 007).
-- The feeds' next check is a day away, so Miniflux's scheduler runs but doesn't try to fetch them.
-- Run with: psql -v feeds=150 -v posts=180 -f seed.sql
INSERT INTO categories (user_id, title) SELECT 1, 'Category ' || g FROM generate_series(1, 8) g;

INSERT INTO feeds (user_id, category_id, title, feed_url, site_url, checked_at, next_check_at)
SELECT 1, (SELECT min(id) FROM categories) + (g % 8), 'Blog ' || g,
       'https://example.invalid/' || g || '/feed', 'https://example.invalid/' || g, now(), now() + interval '1 day'
FROM generate_series(1, :feeds) g;

INSERT INTO entries (user_id, feed_id, hash, published_at, created_at, changed_at, title, url, content,
                     status, author, reading_time)
SELECT 1, f.id, md5(f.id || '-' || n),
       now() - n * interval '13 hours' - f.id * interval '7 minutes',
       now() - n * interval '13 hours',
       CASE WHEN n % 5 = 0 THEN now() - n * interval '11 hours'
            ELSE now() - n * interval '11 hours' - f.id * interval '3 minutes' END,
       'Post ' || n || ' of Blog ' || f.id, 'https://example.invalid/' || f.id || '/' || n,
       '<p>' || repeat('Some paragraph text about things. ', 60) || '</p><img src="https://example.invalid/i.png">',
       (CASE WHEN n > 6 THEN 'read' ELSE 'unread' END)::entry_status, 'Author', 3
FROM feeds f, generate_series(1, :posts) n;

ANALYZE entries;
