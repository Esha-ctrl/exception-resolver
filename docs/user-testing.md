# User testing

**Practitioner testing: not done.** No sessions with operations practitioners took place, so
this project makes no claim about how planners would use or trust it.

## What was checked instead

- **The author's hands-on check (2026-12-05):** 10 simulated exceptions handled end to end
  in the approval UI against the local Odoo. The 10 covered approve, edit (two escalations
  resolved by choosing the order), reject and the automatic Tier 1 path. Every change was
  checked in Odoo afterwards. This proves the flow works. It says nothing about usability
  for other people.
- **Rationale grading:** the author graded 12 rationales by hand to check the LLM judge
  ([judge-review.md](judge-review.md), D19).

## Protocol, if sessions are run later

The project brief (section 12) set out this protocol:

- 5 to 10 people with supply chain or operations experience, one 30-minute remote session
  each, handling 5 simulated exceptions in the approval UI.
- For each proposal, record:
  - agreed, edited or rejected;
  - time to decide;
  - a 1–5 trust rating;
  - comments.
- Ask for consent. Keep notes anonymous (P01, P02, ...).
- Report as "tested with N practitioners", with raw counts.
