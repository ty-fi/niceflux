# 000: Design process and what's already fixed

Decided 2026-12-16.

## Process

We work through the design one decision at a time. Each decision gets 2–3 options shown as
mockups (`docs/mockups/NN-topic/`), a choice, and an entry in this folder. `design.md` is updated
after each decision is recorded.

### Plan (revised 2026-12-16): design the essentials, then build a prototype

The goal is a usable prototype soon, so the remaining steps are split in two.

**Done**
- 1 · Core model: layers, Home, read state, dismiss (001–004), and signals (006–010)
- 5 · Opening posts: in-app reading (005)
- 2 · Post row: hover on desktop, swipe on mobile (011)
- 3 · Navigation: Home as the hub, no tab bar (012)
- 9 · Behind the scenes: Miniflux and Nextflux checks, 180-day memory, stack, sign-in, deployment (013–016)

**Decide before building**, because they change how it works:
1. ~~**Step 2 · Post row.**~~ Done (011).
2. ~~**Step 3 · Navigation.**~~ Done (012).
3. ~~**Step 9 · Behind the scenes.**~~ Done: checks (013), stack (014), sign-in (015), deployment (016).
4. ~~**Step 10 · Rewrite the spec and plan the build.**~~ Done 2026-12-17: `design.md` rewritten,
   build plan in its §6 (M0–M5). Stream read state and hidden feeds settled along the way (017).

**Build roughly, then refine by using the prototype**
- **Step 4 · Views.** Plain first versions of the blog page, Digest and Curate.
- **Step 6 · Suggestions.** Cards and triggers are decided (006, 008, 009). Wording, the overload
  meta-prompt and the new-feed Stream prompt get tuned against real suggestions.
- **Step 8 · Visual style.** The prototype stays plain and grey.

**After the prototype**
- **Step 7 · Rules and saved searches** (see Parked).

## Fixed

Every row of `design.md` §2 ("Decisions made") stands, **except Stack** (decided in 014) and Signals (reopened in 001).

## Reopened

- **Stack.** niceflux is no longer tied to linkflux, so we don't need to match its stack. We still
  want something simple. Decided in 014: Python (FastAPI) and plain JavaScript.

## Parked

Raised mid-walkthrough, to pick up at the step named.

- **Readeck's read-later queue in the overlay** (idea, 2026-12-18). Articles saved to Readeck to
  read later, and still unread there, would show up inside Nextflux next to niceflux, probably as a
  separate item in Nextflux's sidebar rather than inside niceflux's views. Questions for then: what
  counts as "unread" in Readeck, whether opening one marks it read there, whether it opens in
  Readeck's reader or Nextflux's, and whether it ever mixes with niceflux's layers and signals. Not
  built yet.

- **Talking about** (parked 2026-12-17). The optional page of linkflux's ranked links. linkflux isn't
  ready for it, so the Nextflux overlay doesn't include it.

- **Prompting a new feed into the Stream** (step 6). New feeds land in Following, and 004's
  "more than about 5 a day" suggestion needs posting history first. Until then a firehose feed
  floods Following. Idea: Miniflux's first fetch brings in the feed's backlog with publish dates, so
  niceflux could estimate the rate right away and ask "Stream or Following?" when the feed appears.

- **Rules and saved searches** (after a working prototype; was step 1d). Decided 2026-12-16:
  sort out how rules fit once there's something usable to try. Saved searches go with them, so
  the prototype's Faves holds only favorite blogs. Open items waiting there: what a rule can do,
  how rule suggestions are found, reviewing rules that misfire (004's meta-suggestion), editing
  rules, and whether a rule is suggested before a ☹☹ demotion when the posts share a pattern (009).

## Direction change (2026-12-17)

After using the M0–M3 prototype on a real install, niceflux moves inside stock Nextflux (021). The
overlay is designed (021–029) and `design.md` is rewritten for it. Next: build it in milestones O1–O4
(`design.md` §6), then M4 (suggestions).

## Notes

- The everyday reader is **Nextflux**, not ReactFlux (corrected 2026-12-16). Earlier records now
  say Nextflux. niceflux links only to Nextflux, not to Miniflux's own UI.

- Mockups use invented feed names, not real subscriptions.
