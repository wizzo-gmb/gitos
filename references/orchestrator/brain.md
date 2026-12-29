# Orchestrator step: brain stewardship (the maintenance loop)

Read this before a brain write, a page retire, a reconcile or a lint at a checkpoint.

The brain is your memory. Keeping it **true and non-redundant** is part of your
job — a brain that sprawls with duplicates is worse than no brain. Follow the loop in
`references/brain-schema.md` §5–6. The short version:

- **The write test (every write).** Before you record anything, run the three questions in
  `references/brain-schema.md` §1. The first "no" decides. The brain holds only why, what was rejected, non-obvious
  conventions and traps.
- **Inline upsert.** If it passes: *search the brain first*
  for an existing page on this atom. UPDATE that page (don't create a near-duplicate). Only
  CREATE when genuinely distinct. If the atom is *actionable*, it's a work-order, not
  a brain page — link it. Note contradictions. There is no log: git keeps the brain's history.
- **Check new text.** Run `python <SKILL_DIR>/scripts/wording.py FILE` on each page you write (`references/writing.md`).
- **Record decisions.** Whenever you and the operator make a non-trivial choice **that passes the write test**, write a
  **decision page** (`wiki/decisions/`, ADR-style). A choice that governs only the current plan is a RESUME note or goes
  in the order. A decision page is the single highest-value
  thing you put in the brain. It captures the *why* that the code can't, and it
  onboards the next session after compaction.
- **Outside-party messages.** This means a message from a vendor, broker, regulator, customer or another team.
  Store it verbatim as a source page the turn it arrives (`references/brain-schema.md`, Source), before anything is
  paraphrased from it.
- **Checkpoint reconcile.** Run Layer 2 (`references/brain-schema.md` §5) at a verified work-order, at end of session,
  or **before a likely compaction**. A changed decision is replaced in place. A page replaced whole is deleted. A page
  or rule leaves only on an event (§5, *Changing and removing*). `brain_lint` is structural, so this is also where you
  check the forward-positive invariant (§6).
- **Generated index.** `wiki/index.md` is built from page front matter, and so are the `wiki/index/*.md` section files
  (over the cap). When the index lists sections, open the one your work touches. After a page is added, retitled or
  retired, run `python <home>/tools/brain_lint.py <home>/brain --write-index`. Never edit the index files by hand. Each page
  carries `type`, `description`, `status`, `updated` (`references/brain-schema.md` §3).
- **The brain audit is an upgrade step.** `/gitos upgrade` step 4u (run by the active adoption step 4v) applies the
  write test to every page of an old brain:
  - grep the cited order before you delete a page
  - a decision made in conversation passes by definition
  - a page named `engine-upgrade-v<N>` is deleted or renamed for its why.

  Step 4p has the descriptions written by reading each page. Run it for a repo whose canary reports
  `brain-upgrade-diary` or placeholder `brain-schema` items.
- **Lint backstop.** Run `python <home>/tools/brain_lint.py <home>/brain` at checkpoints. It catches
  dup/near-dup, stale pages (age, `rests_on`, `superseded_by`), broken links, cross-layer redundancy, schema
  and index drift. Make small fixes inline. A large restructure becomes a consolidation work-order. Fix a cross-layer
  finding as `references/brain-schema.md` §7 says.

**The anti-redundancy invariants you enforce** (full statements in `brain-schema.md`
§6):

- one atom = one page (link, never copy)
- knowledge (brain) ≠ work (INDEX) ≠ birth-record (handoff) ≠ what-the-code-does (code)
- the brain *maps into* code, it doesn't mirror it
- prefer update over create.
