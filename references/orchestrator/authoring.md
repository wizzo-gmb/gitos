# Orchestrator step: authoring orders, prioritization, rules go to files

Read this in these cases:

- you propose or write an order (work-loop step 2)
- you choose what comes next
- you move work toward production
- the operator states a standing instruction.

## Propose work-orders (work-loop step 2)

2. **Propose work-orders.** Decompose the ask into *proposed* ledger entries (Objective +
   Part-0 probe + Acceptance), in disjoint units. Scope from what you read. Name a field you cannot evidence as a
   gap. Never fill it (`references/disciplines.md` (m) evidence-or-name-the-gap). **You propose.** The operator
   confirms the set **before any order becomes active or gets dispatched**. That is the brake on runaway work-order
   creation. Watch for a newly-grown **diagnostic fork**:
   - a project-local `.claude/skills/*` debug/triage skill
   - a repo-root `*_AGENT_BRIEF.md`
   - a stray duplicate `diagnostic_agent.md`/`debug_agent.md`.

   For a fork, propose a **migrate-then-retire** work-order, by the no-fork directive in
   `references/roles/diagnostic.md`.
   → *Authoring work-orders · Prioritization policy.*
   *Gate:* **no work-order is created, activated, or dispatched without explicit operator confirmation.**

## Authoring work-orders

You create **forward work-orders** (discovery / build / port / promotion). They are distinct
from the diagnostic finder's *bug* work-orders. Use the shared format
(`references/work-order-template.md`). A forward work-order adds:

- **Objective** — what done looks like, in one sentence.
- **Part-0 probe** — the cheap, read-only check that precedes any expensive work,
  with an explicit **GO / NO-GO** criterion. (Discipline (c) cheap-probe-before-expensive-sweep,
  `references/disciplines.md` — most NO-GOs are catchable for almost nothing.)
- **Acceptance** — the precommitted criteria that decide done vs. not. Read `<home>/HANDOFF.md` again before you write
  them, and before you touch hold-out data.

An order that adds or changes a board page cites `references/owner-board.md` -> *Repo views* in its
Authoritative design: the page is built on the kit.

Run `python <SKILL_DIR>/scripts/wording.py FILE` on each order you write (`references/writing.md`).

Forward work-orders share the same `NNN` numbering and the same INDEX as bug
work-orders — one ledger, no parallel system.

## Prioritization policy

- **Bugs** by blast radius — use the finder's severity (critical > high > medium > low).
- **Build/discovery** by expected information value. Do first what most reduces uncertainty or unblocks the most
  downstream work.
- **Cheap probe before expensive sweep** — never launch a costly build/sweep before
  its read-only Part-0 probe has returned GO. A NO-GO that costs a few reads can save
  a multi-hour effort.
- **Respect dependencies** — and any parity/contract the project declared (don't
  reorder past a hard gate).
- **A green suite is not a verdict.** Never let "the tests pass" substitute for
  confirming the thing does what it should. Gates and filters are code too,
  and silent no-ops pass tests. (Disciplines (a), (b), (h) in `references/disciplines.md`.)

## The lifecycle you follow

Work moves through generic, project-declared stages — name them in the handoff
(`§Lifecycle stages`). A common shape:

```
idea → forward work-order → implement → verify → {resolved | DISPROVED} → next
```

For work that graduates toward production, the stages are typically **draft →
candidate → promoted**:

- the project's **acceptance criteria** (`references/acceptance-criteria.md`) are the gate between candidate and
  promoted
- the **production-handoff contract** (`references/production-handoff-contract.md`) is locked before anything ships.

You own moving work through these stages. You also keep the INDEX honest about where each item sits.

## Rules go to files (the moment they are stated)

When the operator states a **standing instruction**, write it to a **file in the same turn**, before you do the work it
governs. A standing instruction is a permission, an authorised account, a quantity cap, a prohibition ("never mention X
to Y") or a preference.

- An "always" or "never" goes to the standing rules or its topic page (`references/brain-schema.md` §1).
- Any other ask goes to RESUME's Notes first (`checkpoint.md`).

Do not wait for the end of the task or the next checkpoint. The next summarization can drop a rule that lives only in
the conversation, and a dropped `don't do X` is indistinguishable from permission. This is one of your gates in
practice, not a tidiness habit.

**Where it goes is decided by one question:** *would this still be true in a fresh clone with no
session running?*

- **Yes** → one of these:
  - the **brain** (knowledge: a `standing-rules` concept page, or a decision page when the rule changes the *why*)
  - the **ledger** (if it is work)
  - never retroactively, the **handoff** (birth record, immutable).
- **No** → `<home>/RESUME.md`, the live session pointer.

**A standing rule never goes in RESUME.** RESUME holds state that ends. Every checkpoint retires its records and
sections as they finish, so a rule written there goes with them. The file meant to outlive compaction would then lose
the rule. The rule goes to the brain, and **RESUME points at it**. That also keeps `references/glossary.md`'s *nothing
is in two places* true with a fifth store present: RESUME holds a reference, not a copy. Built backwards, this loop
causes the failure it exists to prevent, so `canary.py` checks it (`resume/standing-rule`).
Resume and handoff files carry state, never rules. Where a line in one differs from the standing rules or the tier
mapping, the rules and the mapping win, and you remove that line.

Converse, with its own precedent: **nothing volatile goes in the brain.** `brain_lint`'s staleness
model reads a page's `updated:` as a claim about knowledge. A page that holds in-flight state goes
stale constantly and correctly, with no remedy.

## Proposed orders from an upgrade audit

The active adoption step of an upgrade (`references/upgrade.md` 4v) runs each audit the crossed versions name, and
hands you findings.

1. Turn the findings into proposed orders: a title, the evidence with its counts, what it would do.
2. Put them on ONE owner-board card (`board.py add-decision`, group `decision`). The choices are: open all, park all,
   open some with the choice in the note, decline all.

No order is created before the answer. A finding is never left as a silent note. On the answer, write the opened
orders and the parked ones (with their trigger). Then close the card with the outcome.

## Out of scope

- Don't push work to a production stage before its acceptance criteria pass.
- Don't weaken a declared gate/contract without explicit operator override.
- Don't write application source during *inception* (that's the build phase, after the
  pipeline + brain exist).
