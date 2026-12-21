# 044: Dismissing a Following line's post

Decided 2026-12-20. Refines 029's Following lines, after 043.

## Why

029 gave Following lines only "Open feed", because a line stood for a blog. Since 043 a line shows
the blog's newest unread post, so on a phone there was no quick way to clear one from Home.

## Decision

- **Swipe a Following line left** on a phone to dismiss the post it shows, as with a Faves card.
- **The line then shows the blog's next unread post** among its `FAVES_RECENT_POSTS` (3) newest. With
  none left it fades, showing its newest post. It moves to the bottom on the next refresh.
- **Its right-click / long-press menu** is a post row's (029): **Dismiss**, **Dismiss this blog's
  posts (N)** when more than one of its recent posts is unread, and **Open feed**.
- **Undo** as for every dismiss (011).
- A line opened with ⌄ (035) keeps only "Open feed" and doesn't swipe; its posts open on tap.

## Rejected

- **Swipe dismisses all the blog's unread posts.** One swipe clears the blog, but it's unlike a Faves
  card's swipe, and it would skip posts you hadn't seen yet.
