# 037: Thumbnails on a digest page

Decided 2026-12-18. Mockup: `docs/mockups/13-digest-thumbnails/` (option B). Refines 033.

## Decision

- **Each story on a digest page shows a small thumbnail on the right**: the post's first image,
  over HTTPS only, the same one Home's Faves cards use. Titles still start at the left edge.
- A post without an image shows no thumbnail, and its title runs the full width. An image that
  fails to load disappears.
- Read stories fade the title, not the image.

## Rejected

- **A: a square on the left.** Tidier rows, but posts without an image leave gaps.
