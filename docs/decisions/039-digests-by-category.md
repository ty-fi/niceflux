# 039: Digests listed by category, each opening to its recent weeks

Decided 2026-12-18. Mockup: `docs/mockups/15-digest-categories/`. Changes 024's and 030's list of
digests (weeks, each with its categories).

## Decision

- **The Digests list has one row per category**, sorted by name, with the newest digest's week
  after the name ("Making · This week"). A row fades when its newest digest is read (032).
- **Clicking a row opens its newest digest.** A ⌄ (on hover, as on Following lines, 035) opens the
  row to its **3 most recent weeks**; **"See more"** shows up to **9**. Weeks without posts in the
  category are skipped; older weeks aren't listed.
- Each week shows its label and dates; read ones are greyed, and the open digest's week is
  highlighted. The digest itself is still a page in the reader pane (030, 033).
- One row open at a time, kept while you stay in Digests.
