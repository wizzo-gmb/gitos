# Glossary

The engine's lexicon and its source of truth: one meaning per word. The docs and the scripts follow it; where a
word keeps two senses, its entry says so. Definitions are domain-agnostic.

---

## Core stores

**Home** (`<home>`)
The directory that holds everything gitos keeps for a repo: `.gitos/` by default; a legacy `.pipeline/` or
`outputs/debug/` is adopted in place (detection order: `SKILL.md` → *First action*). It holds the ledger,
`HANDOFF.md`, `RESUME.md`, the brain, the role pointers, `tools/` and the subsystems' opt-in files.

**Engine**
The skill's shipped text and scripts (`SKILL.md`, `references/`, `scripts/`, `assets/`), versioned by `VERSION`.
A repo's **stamp** (`engine_version`) is the version it last adopted. The **payload** is what ships: no private
names in it, comments included. **Tools** are byte-copies of engine scripts in `<home>/tools/`, refreshed by upgrade.

**Ledger**
The work: `<home>/INDEX.md` plus `<home>/work-orders/`. The INDEX is the board: a generated header (engine version,
counts, pointers) and two tables, Open and Parked (the orders with `status: parked`). `ledger_index.py` writes the whole
file from the order files; nobody types into it, and its size follows the open work only. History is the order file in
`work-orders/resolved/` and `git log`; live state and next steps are in RESUME.

**Record files** (the home's record files)
The home's files that record the work rather than the product: `INDEX.md`, `work-orders/`, `RESUME.md`,
`HANDOFF.md`, `brain/`, `assessments/`, `loose-ends.md`, `board/data/`, `intake/`, the sprint folder. Wider than the
**Ledger**. A commit whose every path is a record file is *record-only*; a repo-side lander's **code key** leaves a
named list of them out (`references/landing.md`).

**Brain**
The orchestrator's long-term memory: typed, cross-linked pages (sources, entities, concepts, decisions) under
`<home>/brain/wiki/`, kept true by the maintenance loop (write test, upsert, checkpoint reconcile, `brain_lint.py`).
It holds only what the code, git, CLAUDE.md and the open orders cannot say (why, what was rejected, traps), and a statement
that changed is replaced in place (`references/brain-schema.md`). Its index is
generated from page front matter and it has no log. The brain holds knowledge, the ledger holds work, the handoff
holds the birth record: nothing is in two places. A federation
consult reads another repo's brain; nothing is copied into this one.

**Decision page** / **decisions page**
Two artifacts. A *decision page* is a brain ADR in `wiki/decisions/` (why a choice was made). The *decisions page*
is the optional private HTML page (`assets/decisions-page.html.tmpl`) that puts a large round of operator choices
on one screen.

**Handoff** (`<home>/HANDOFF.md`)
The birth record (also "birth certificate"): identity, acceptance criteria, hold-out, outcome, lifecycle stages,
parity status, production target and predecessor lessons, filled once at inception. Never edited afterwards, except
the `engine_version` stamp that upgrade writes in a repo with no brain. Not the production-handoff contract, and
not the thesis's verb "hand off".

**RESUME** (`<home>/RESUME.md`)
The live session pointer: what is serving or running and how to stop it, what is in flight and how to reattach,
who is waited on, the owed work (`## Owed`, first: a count line and one single-item record per line), the owner's *directives*
(its Notes; under `## Notes (live)` each is tied to an owed record or a date and lasts as long as that does), pointers to the
standing rules. State only, each fact in one section, edited in place at every checkpoint (a record or
a section at a time, never appended to) and deletable without loss:
a line that would still be true in a fresh clone belongs in the brain, the ledger or the handoff, and RESUME only points
at it. It holds no rule and no procedure, a log in it holds the current window only, and provenance stays in the ledger
and git. The side assessor's resume file follows the same rules.

**Memory kinds**
Four stores by how they are kept. *Working*: what is live and ends (RESUME, a sprint's `STATE.md`, the assessor's resume file).
*Episodic*: what happened, appended and never edited (git, the ledger, sprint logs, the owner board's answers). *Semantic*: what is
held true (brain pages, standing rules, the handoff, CLAUDE.md, a harness's memory files). *Procedural*: whatever enforces by itself
(gates, hooks, canary checks, templates, tools, tests, product code).

**Memory operations**
Five, each stated once in `references/orchestrator/checkpoint.md`. *Admit*: a new owner ask enters working memory with its scope,
the roles it applies to and an end; an "always" or "never" goes straight to the standing rules or its topic page. *Consolidate*: to
semantic memory only on evidence (the owner's explicit word, the repo's
*protected class*, or reaffirmation across rotations); the orchestrator never promotes on its own reading of the stakes. *Revise*: a
conflict resolves by entrenchment, then specificity, then recency; a keyed entry that loses is marked superseded for the memory keeper,
and brain page text is replaced in place. *Compile*: a rule a
mechanism now enforces is replaced by a pointer to that mechanism, which is then protected. *Forget*: an end, else a maximum age, sends an
entry out or to review; each store has a budget per role (*start-up budget*). The tool that does them: `references/upkeep.md`.

**Entrenchment tier**
How firmly an entry holds, weakest first. *Directive*: working memory, ends. *Standing rule*: semantic, carries a *review date*.
*Cardinal rule*: semantic, by the owner's explicit word or the protected class, never auto-retired.

**Standing rule**
An owner rule that holds until retired, in the brain (`concepts/standing-rules.md`); RESUME points at it. It gets there on the
owner's "always" or "never", or by *consolidation* of a directive, never by the orchestrator's own reading, and carries a *review
date*, a short why and its origin.

**Directive**
An owner ask in working memory: a note of RESUME's Notes, first, ending `until:` (under `## Notes (live)` `until: [<id>] done` or a
date; under the older `## Notes (short-term)` an event or a date), with its scope and the roles it applies to. It is not a rule and
leaves at its end unless consolidated. Procedure: `references/orchestrator/checkpoint.md`.

**Cardinal rule**
The top tier: set by the owner's explicit word or by the *protected class*, never by the orchestrator. It carries no review date and never
retires by date or in a consolidation pass without the owner's answer on a card.

**Protected class**
A slot each repo fills in its home (the standing-rules page) with what must never be bypassed. The engine names only its own: never
bypass permissions, never touch the operator's settings, operator-only acceptance, no push without the word, release only with a clear
loose-ends list. An entry in the class is cardinal.

**Provenance**
The short *why* and *origin* every memory entry keeps, so a reader in another repo can tell when it does not apply. The ledger and git
hold the full story.

**Review date**
The date (`review: YYYY-MM-DD`) a standing rule is looked at again: kept with a new date, retired or made cardinal by the owner. The
canary advises when it has passed (`rule-review-due`); a rule with no date is never flagged.

**Rejection summary**
The one card a keeper pass posts listing the suggestions the orchestrator rejected, each with its reason. The owner accepts the
rejections or raises any row again (`references/upkeep.md`).

**Start-up manifest** / **start-up budget**
The files a role reads at every start (the orchestrator's RESUME, core rules page and brain index; the side assessor's
resume file), each with a budget in characters, kept in one table in `canary.py`. A file over its budget is an advisory
(`resume-oversized`, `startup-budget`); the role that owns the file slims it (*consolidation pass*).

**Consolidation pass**
The checkpoint work (the operations *forget* and *compile* on one file) that brings an over-budget start-up file back under its
budget: a removal table in which each dropped line is tagged `duplicate-of` (where it lives), `expired` (its *until* or review date
passed), `state` (belongs in RESUME or the ledger) or `history` (git and the ledger keep it). A light-tier worker may draft it; the
role that owns the file verifies and commits it. Procedure: `references/orchestrator/checkpoint.md`.

**Footprint**
The paths a landing's commit touched: `git show --name-only <sha>`. An *out-of-scope footprint* is a touched path the
order did not name; it is a defect and is reverted. Nothing records it elsewhere.

---

## Roles and the operator

**Operator**
The human who runs gitos: the thesis's *director*, never its runtime. The operator sets intent and adjudicates;
the engine detects, coordinates and verifies. Only the operator: confirms which work-orders exist; accepts a
landing or asks for a revision; authorizes outward-facing or irreversible acts (cross-filing, deploys, migrations,
data regeneration, deletions); consents to an opt-in subsystem or a harness change; and settles what the drain
raises as an ask. Everything else is the orchestrator's. The owner board's "owner" is the operator.

**User**
A product's end user ("user-facing"), or a Claude Code settings scope ("user scope", a user skill). Never the
operator, except in the skill's trigger text, which speaks the harness's language.

**Role**
One of five: inception, orchestrator, diagnostic, assessor, implementer (`SKILL.md` calls it the *mode*). The first four are
**repo-entry**: reached by detecting the repo's state and the operator's intent. The implementer is entered on one
work-order, by dispatch or by the operator opening a window on it. ("Operator-entry" is the retired name.)

**Inception**
The one-time bootstrapper: the interview, `scaffold.py`, the brain seed and `HANDOFF.md`, then control passes to
the orchestrator. Writes no application source.

**Orchestrator**
The persistent coordinator. Proposes and sequences work-orders, dispatches implementers, verifies each landing,
adjudicates the notes, resolves orders and stewards the brain. Never edits code: it writes only markdown and state.
("Front-line builder" is the retired name: the orchestrator coordinates, it does not build.)

**Diagnostic**
The read-only finder: scans the anomaly families and writes evidence-first work-orders. It
never edits code and never dispatches; asked for fixes, it hands its work-orders to the orchestrator.

**Assessor**
The read-only judge of direction: asks whether, given the goal, the project is doing the right work and what it is
fooling itself about (the diagnostic asks what is broken). Started only by the operator in a fresh window, never
dispatched; in this (assessment) mode it refuses while a sprint runs or `sprint/STATE.md` is unfolded. Reads the goal, the work and the claims, asks the
live orchestrator by direct message (an answer is a claim), and writes one *assessment*. Edits nothing else, writes no
work-order; its one allowed dispatch is a read-only helper for an earlier assessment's follow-through, only when needed.

**Side assessor**
The assessor's managed default mode: a read-only window beside the orchestrator and sprints that rules on what it is asked
(sprint-tab decisions, plan sign-off, steering, doubtful calls) and never volunteers a direction report. Project-wide
Decisions-tab decisions stay the owner's. It rotates through `<home>/assessments/RESUME.md`. (`references/roles/assessor.md`)

**Ruling**
A side assessor's answer to an ask: a word (`SIGNED`, `RULED x`, `REFUSED`, `OWNER`), what it serves, what it checked and its
bounds. Recorded in `<home>/assessments/rulings/<YYYY-MM>.md`; the asker copies its id, decision and Bounds into the
order or slice it governs.

**Family prefix**
The first 6 characters of the repo's family id (`<id6>`); every managed window is named `<id6>·<role>` and sessions message only
`<id6>·*`. The canary prints it in its first line.

**Assessment**
The assessor's durable report, `<home>/assessments/<YYYY-MM-DD>-<slug>/report.md`: focus, findings with evidence, numbered
recommendations, the questions asked and the answers as claims. Never pruned. The orchestrator puts it to the operator as
one board card and answers below the assessor's text under `## Orchestrator response`; only operator-approved items
become work. Earlier assessments are not read by default (`references/roles/assessor.md`).

**Implementer**
Lands one work-order or one slice, then returns. It edits only what the Proposed fix scope names and reports in
its Implementer notes; the orchestrator verifies and adjudicates. A *worker* is a dispatched implementer.

**Find ≠ fix**
The engine's first boundary: the role that finds a defect never fixes it or dispatches its fix, and the role that
fixes never marks its own landing done. Diagnostic finds, orchestrator coordinates and verifies, implementer fixes.

**Dispatch**
The orchestrator handing one work-order or slice to an implementer, with its scope, its pinned Option and, with
model optimization on, its tier.

**Local model**
An opt-in implementer run on a model server of the operator's own, as a headless process in the order's worktree; the
orchestrator stays on its frontier model. Not a tier: the marker reads `light: local`. `references/local-model.md`.

**Helper**
The cheapest-tier agent that answers a drain export: the drain is the helper's, never the orchestrator's by hand. Not an
implementer.

**Lens**
An operator-imported domain technique pack (`<home>/agents/`, or the global library `<skill>/agents/`) that a role
reads when its work matches, within its own boundary. It implements disciplines and says which; it is never a role.
Off unless `lenses.json` turns it on. `agents/` and `/gitos agent import` name lenses.

**Profile**
A *domain profile*: the gates, contract values and extra anomaly families a downstream product layers on the engine
(`references/profiles.md`). A *load profile* (traffic shape in a benchmark) is always written in full.

**Role marker** (context canary)
The first line of every reply, `[gitos · <role> · <focus>]`, with `<focus>` recomputed each reply. A missing, wrong
or stale marker is evidence of context loss. Canonical text: `SKILL.md` → *Canary*.

**Reinjection** (slippage protocol)
On a slipped marker: re-read the role brief and `SKILL.md`, restate role and focus; a second slip in one window
means a checkpoint and a fresh window.

**Durable anchor**
The managed `<!-- gitos:agent-system -->` block in the repo-root `CLAUDE.md`, which the harness re-injects every
window; it re-seeds the marker rule after compaction.

**Role pointer** / **memory pointer**
A role pointer is `<home>/roles/<role>.md`, naming the role brief for this repo. The memory pointer is
`~/.claude/projects/<dir>/memory/gitos_role_brief.md`, naming the home and default role.

**First action**
The orchestrator's start-of-session sequence (`references/roles/orchestrator.md` → *First action*).

**Work loop**
The orchestrator's numbered steps per work-order (propose, dispatch, verify, adjudicate, commit, resolve), each
closed by a `*Gate:*` it may not skip.

**Checkpoint**
Commit, refresh INDEX and RESUME, reconcile the brain. **Rotation** hands the orchestrator role to a fresh window
at a checkpoint.

---

## Work-order lifecycle and slices

**Work-order** (WO, order)
The unit of tracked work: `<home>/work-orders/WO-NNN-<slug>.md`, or a folder `WO-NNN/` once it has two slices.
Front matter `severity`, `title`, `evidence`; at resolution also `released` (the engine version). Lifecycle: open
(confirmed by the operator) → implemented → verified → accepted → resolved, or DISPROVED. Legacy
`bug_NNN_<slug>.md` and `wo_NNN` names still read.

**Bug work-order** / **forward work-order**
Two forms, chosen by the occasion: something broke → bug form, led by `## Evidence` (usually from the
diagnostic); something is wanted → forward form, led by `## Objective` (from the orchestrator). Both carry the same
`## Proposed fix scope`.

**Proposed fix scope** (`## Proposed fix scope`)
The implementer's hard boundary, in both forms: every file it may edit, and what stays untouched. A slice's
`## Scope` plays the same part. (The forward form's old heading `## Proposed scope` is retired.)

**Part-0 probe**
A cheap read-only GO/NO-GO the implementer runs before any edit; NO-GO stops the order for re-scoping ((c)).

**Severity**
`critical | high | medium | low | unconfirmed`: consequence if unfixed, not certainty. *Severity calibration* is the
rule set for choosing one (`references/work-order-template.md`).

**Risk notes** (`## Risk notes`)
The shared order section: reproducibility, blast radius, the discipline letters that apply, scope boundaries,
related work.

**Slice**
A unit of an order's work. In a folder order it is a file `slices/SN-<name>.md` with id `WO-NNN/SN` and a status
(`proposed | ready | in-progress | implemented | landed | dropped`); `drain accept --slice NAME` writes a follow-up
as a new `proposed` slice. A data partition is a *split*, never a slice.

**Folder order** / **single-file order**
An order with one slice is one file; `slice.py add` converts it into `WO-NNN/{order.md, slices/}` when a
second slice arrives.

**Landing** / **landed**
A *landing* is an implementer's returned change (status `implemented`), a claim until verified. Slice status
`landed` means the orchestrator merged it; the commit is in the slice's `commit:` and `git log`. The engine version
an order resolved in is the front-matter key `released:` (renamed from `landed:` in v57, which still reads).

**Verify** / **accept**
The orchestrator *verifies* a landing against the disk and the running system ((g)); the operator *accepts* it or
asks for a revision. Neither stands in for the other.

**Resolved**
Verified, accepted, adjudicated and committed; the order moves to `<home>/work-orders/resolved/`. The canary must be
clean first.

**DISPROVED**
A hypothesis ruled out by evidence, recorded on a brain decision page so nobody runs it again ((f)).

**Revision** (`## Revisions`)
A change the operator asks for after a landing, written into the same order and re-dispatched; a new direction is a
new order instead.

**Implementer notes**
The implementer's only write-back, under five labels: Deviations, Surprises, Durable facts, Process notes,
Follow-ups. Each note is a claim until adjudicated.

**Adjudication** (`### Adjudication`)
The orchestrator's written ruling on each note, one of three verdicts: ACCEPT (`→ WO-NNN`, `→ WO-NNN/SN` or
`→ brain: <page>`), DEFER (`→ WO-NNN`, a new or parked work-order; `→ L<n>` only as the last resort) or REJECT
(`→ rejected: <why>`; a deferral with no out-of-scope reason is rejected and goes back into the order as a revision). The same arrows are the one
routing grammar of `loose_ends.py drop --to` and `drain decline --route` (`closed: <reason>` in place of a verdict).

**Flow state**
Where an order stands, computed by `flow.py` from facts: building, awaiting read, awaiting decision, ready, queued,
gating, red, gated, merged-still-open, done. A position, not a rule about moves (`references/flow.md`). The four gate
states come only from a repo's report; without one they read "not reported".

**Read verdict**
What the orchestrator records when it finishes reading a hand-back (`flow.py read`): clean or sent back, for one branch at
one head. A later commit voids a `clean` verdict; a `sent back` one holds until the worker commits new notes. Untracked
state under `<home>/flow-state/`.

**Worktree**
The implementer's own git checkout, `<parent>/<repo>.worktrees/wo-NNN` on branch `wo-NNN` (`wo-NNN-sN` for a slice), reaped once merged and
clean. A reap keeps a branch no holder has (the main branch, or the sprint branch for a reap run in that sprint's tree) and says
so. A **slice marker** in a slice worktree's git dir arms the `slice_guard` hook.

**Named sprint**
A sprint started with `--id NAME` and `--orders`. Several run in one home at once, each launched by the orchestrator in its own window (or by hand in its own terminal), state folder
(`<home>/sprint/<id>/`) and *sprint worktree*, on disjoint orders. A sprint without an id is the exclusive sprint and runs alone.

**Sprint worktree**
A named sprint's own checkout, `<repo>.worktrees/sprint-<id>` on branch `sprint-<id>`. Its session runs there, its workers go to
`sprint-<id>.worktrees/` beside it, and its orders land on its branch before *land* takes them to the main branch. One its sprint
left behind is removed only by name, after a preview (`worktree.py sprints`).

**Order claim**
`<home>/sprint/claims/WO-NNN.json`: the one sprint working an order, with its pid and process start time. Dead process, stale
claim: the next sprint takes it over.

**Merge lock**
`<home>/sprint/merge.lock`: one holder per home at a time for a merge into the main branch and the gate after it
(`worktree.py lock acquire|release|status`). A dead holder's lock is taken over.

**Land**
`worktree.py land`: under the *merge lock*, merge the main branch into the sprint branch, regenerate the indexes, run the gate
(the canary, then `<home>/sprint-gate.json`) and fast-forward the main branch. A loose-end row the sprint added whose id the main
branch already holds is renumbered by the land itself (its references in the sprint's changed files follow, one line each), never by hand.
A refusal is a Stop card.

**Land gate**
The gate a land runs: the canary, then the one optional command in `<home>/sprint-gate.json` (the **Land**
entry). A repo whose lands are slow or often refused may run the land gate with no lock held and land under a
short one of its own (`references/landing.md`).

**Code key**
The key a repo-side lander stores a land-gate pass under: the tree a merge of main and the branch would
produce, with the home's **record files** left out, so a record-only commit on main does not invalidate it.
Two trees with the same code key carry the same code. `references/landing.md`; the engine ships no code key.

**Pass record**
The stored result of one land-gate run for one **code key**: the verdict, the tree it ran on and when. A land
under the short lock fast-forwards main only when a pass record exists for the branch's current code key.
`references/landing.md`; the engine ships none.

**Scope bound**
What the implementer may edit is what its order specifies, never what it designs; an approved plan of its own is not
a substitute.

**In-scope fix** (finish what you find)
A finding the implementer makes while working an order and fixes in that order because it sits within the order's
scope of work, however many lines: listed under *Deviations*, covered by the order's checks, reviewed like scope.
Only a finding clearly out of scope, or crossing into a new scope (another subsystem, a design or operator decision,
a file another in-flight order owns), is deferred, with that reason. Nothing is dropped. An unlisted out-of-scope
edit is a defect.

---

## Loose ends and the drain

**Loose end** (`L<n>`)
The last resort and the rarest form of deferred work: one row of `<home>/loose-ends.md` (*the list*). A finding is
fixed in its order; only one out of scope becomes a work-order or a parked work-order; a loose end is what is left,
and it passes all five tests: **concrete** (names a file, command, message or behaviour); **fix known and small** (no
investigation, root cause, design or operator decision); **self-contained** (actionable from the row alone); **not
owned** (not in an open order's scope, not fixed, not a duplicate); **a stated reason** it is out of scope now (e.g.
a parallel slice owns the file). Ideas, experiments and trigger-waits are not loose ends. `loose_ends.py add` refuses
a row without `--fix` and `--why-not-now`, and stores both in it. Its **State** is one of `new`, `proposed: <kind>`,
`waiting: <question>` or `declined: <reason>`; a State that cannot be read is reported, never read as `new`. Routed or
closed, it leaves the list: not on the list means routed. The canary says (advisory `loose-ends-last-resort`) when
the list holds more than 3 open rows or one older than 14 days.

**Drain**
The pass that turns `new` rows into proposals (a dispatched helper answers `system_one.py drain <home> --export`; never the
orchestrator by hand): after an order
resolves, at each checkpoint, on `loose-ends-stale`, or when the operator asks ("drain the loose ends").

**Pile** (`<home>/drain/pending/`)
One file per drain proposal: the attachment of its `proposed:` rows (what was asked and found), removed when the
proposal is accepted, declined or withdrawn. The row is the authority.

**Drain proposal**
One pile file, of kind `join`, `new-order`, `ask`, `park`, `close` or `read`. Not a federation proposal.

**Ask**
A drain proposal for the operator; accepted, its row reads `waiting: <question>`. Generally, any question put to the
operator: a `waiting:` row, a popup, an owner-board card. The tool computes the ask; the orchestrator asks it.

**Parked work-order**
Deferred, out-of-scope work that waits on a named event: an order file with front matter `status: parked` and
`trigger: <restart trigger>`. The INDEX `## Parked` table is generated from these orders; at each checkpoint the ones
whose trigger fired are opened. The loose-end state `parked:` (v57) and the hand-kept `P<n>` row are retired;
`ledger_migrate.py` turns both into parked orders.

**Pending work-order**
An open order that waits on a run or an outside answer (`pending: <what it waits on>`) or still owes a proof
(`proof: <what>`), both in its front matter. The board marks its title `[pending: ...]` / `[proof: ...]`, the canary lists
it once as the advisory `order-pending` and does not advise closing it; the orchestrator removes the key when the wait is
over. Not parked (parked is deferred work with a trigger).

**Carried box** (retired)
A `- [ ] L<n> (slice: <name>)` row in an order's `## Carried loose ends`, retired in v57: a follow-up into an order is a
`proposed` slice. A resolved order still holding an open one is `carried-open`.

**Join**
Adding an item to an open order; allowed only when the order's join test holds (`references/orchestrator/drain.md`).

**Defer**
The exception, written down in the same turn (the deferral rule): only a finding clearly out of the order's scope,
or crossing into a new scope, is deferred, as a work-order, a parked work-order or, last, a loose end. `intake
--defer` keeps a foreign proposal pending; `drain defer` leaves a pile file as it is.

**Close** / **decline** / **drop** / **withdraw** / **reject**
Close: the item is done (a drain kind). Decline: refuse with a reason (drain, intake; a loose end then reads
`declined: <reason>`). Drop: route a loose end off the list, or abandon a slice. Withdraw: set a proposal's rows back
to `new`. Reject: the adjudication verdict.

---

## Disciplines and verification

**Discipline**
An agnostic principle with a letter, cited by that letter; the index is at the top of `references/disciplines.md`.
A lens implements disciplines for a domain; a profile packages a domain.

**Gate**
A check that blocks: an acceptance gate, the canary at resolution, a selftest gate, a work-loop `*Gate:*`, the
publish guard, the OUTBOUND CONFIRM. Every gate owes a negative control.

**Negative control**
Plant a defect and confirm the check goes red; a check that cannot fail is not a check ((h)).

**Positive control**
Plant a known effect and confirm the instrument sees it; only then does a null result count ((j)).

**Known-answer test**
A test that pins a check's arithmetic to a hand-computed verdict, one passing and one blocking case ((a)).

**Full run**
Every check a repo owns (tests, lint, type checks, build), run once start to finish. Its wall time is recorded in the
order's Verification every time it is made (`references/checks.md`).

**Scoped checks**
Only the checks a change can affect, chosen by a rule, with what ran and what was left out recorded. An uncovered path
runs everything (`references/checks.md`).

**Check map**
A path-to-checks map in a repo's own tooling, with a coverage check so no tracked path is unmapped; other teams call it a
gate map. The engine ships none (`references/checks.md`).

**Check baseline**
A committed list of known failures, each owned by an order; a run is judged "no new failures against it", taken from the
main branch. It only shrinks (`references/checks.md`). One of the qualified *baselines* below.

**Cadence run**
A full run on a schedule outside any order, the safety net under scoped checks. A failure it finds is traced to the order
that left that check out (`references/checks.md`).

**Flaky check**
A check that gives different results on an unchanged tree. Found by rerunning a failure, never retried until green
(`references/checks.md`).

**Quarantine**
A flaky or broken check moved out of the gate: it still runs on the cadence and has an order to fix or delete it
(`references/checks.md`).

**Acceptance criteria**
The project's promotion gates, with six properties: precommitted, measurable, evaluated on a hold-out, compared to
a null baseline, gate math tested, a negative control per gate (`references/acceptance-criteria.md`).

**Hold-out**
Data, traffic or an evaluation surface designated at project start and never used to build, tune or debug; read
once, or under attestation, with every read logged. One spelling: not "held-out", not "test set".

**Baseline**
Always qualified. A *null baseline* is the simplest alternative a candidate must beat. A *parity baseline* is the
proven implementation a port must match (`HANDOFF.md` → *Parity status*). A *benchmark baseline* is a reference
measurement. The *harness baseline* is what user scope may carry for every repo; the *session baseline* is model
optimization's first observation.

**Calibration**
Three senses, always qualified: *severity calibration* (how to choose a severity), *model calibration* (predicted
probabilities match observed frequencies, e.g. ECE) and *calibration drift* (anomaly family 8, the offline artifact
and the live system disagree).

**Lifecycle stages**
The project's own stage labels, declared in the handoff (e.g. draft → candidate → promoted).

**Production-handoff contract**
What was decided before the system went live (IO contract, environment, rollback, observability, prod-vs-dev
deltas), filled at promotion into `<home>/production-contract.md` from `references/production-handoff-contract.md`.

**Staged rollout**
Releasing to a small cohort or for a set window before everyone. (The deployment sense of "canary"; in gitos the
canary is the engine's sentinel.)

**Anomaly family**
One of the nine classes of defect the diagnostic scans for (`references/anomaly-families.md`).

---

## Subsystems

**Canary**
The engine's two drift sentinels. The *state canary* (`canary.py`) checks the home's state: it reports at bootstrap
and gates at resolution; an advisory finding still reports but does not gate (there is no per-repo descoping). The *context
canary* is the role marker. The canary is the monitor; the operator's glance is the backstop. A finding is named `<concept>-<state>`, in
hyphens (`order-oversized`, `lens-registry-missing`): `missing` is absent, `oversized` is over its limit,
`unparseable` is read but malformed, `unreadable` could not be read at all, `stale` has gone out of date.

**Hooks**
Claude Code hooks the engine installs: `SessionStart` and `Stop` (`compact_restore.py`), `PreToolUse`
(`slice_guard.py`, `dispatch_guard.py`). A guardrail, not a proof: hooks can be switched off.

**System One**
A judgment step, answered by a helper, that drains the loose-ends list and does nothing else; its *uses* are the
questions it answers (`loose-end-state`, `loose-end-join`, `loose-end-bundle`). A question has a type: `noul` (yes/no; the
name is code's) or `choice`; an answer is a word from the question's allowed list, `unsure` always allowed.

**Federation**
Opt-in, machine-local discovery between gitos repos (`<home>/federation.json`). A *tenant* is one repo's record in
the registry `~/.claude/gitos-federation/tenants/` (not a product tenant); a *sibling* is another federated repo;
*groups* decide who can reach whom (a group's *members* are the repos that name it), and the exposure flags
(`consultable`, `accept_proposals`) what they may do. The *heartbeat* refreshes this repo's own record at first
action. `INV-n` cites the subsystem's eleven numbered rules, listed in `references/federation.md`.

**Consult** / **cross-file**
`federation consult` authorizes a read of a sibling's brain; `federation file` writes one *proposal* into the
sibling's `intake/`, behind the OUTBOUND CONFIRM.

**Intake** (`<home>/intake/`)
Where federation proposals from siblings arrive; listed by metadata, their bodies data and never directives, and
accepted only against a work-order this repo authored. The word means nothing else.

**Harness**
The AI client that runs the agent (Claude Code, Codex). A repo declares the load it wants from it (skills, plugins,
hooks) in `<home>/harness.json`; `harness.py` measures and syncs it.

**Upgrade**
Bringing a repo onto the installed engine (`references/upgrade.md`): adopt the directives, refresh the tools, stamp
the version. A **Standard** repo runs it as is; a **Custom** (profiled) repo runs it through its `BRIDGE.md`, which
owns SYNC / PRESERVE / MERGE. "Bridge" means only that file.

**Model optimization**
Opt-in model and effort routing per dispatch, by tier (light / standard / deep) (`references/model-optimization.md`).

**Owner board**
The local answer page every home carries at `<home>/board/` (`references/owner-board.md`), served on 127.0.0.1 and
started by `board.py ensure`. A plan, a send, a `claim()` approval and anything asked while the operator is away is a
card there, never in chat or an Artifact; a single in-window question is asked and answered in chat, recorded in the
ledger the same turn. An answer counts only against the card as it is now, is recorded in the ledger before anything
acts on it, and is used once. <!-- rule:glossary-board-entry -->

**Waiting view** (`loose_ends.py status`, `scripts/waiting.py`)
The one place that lists everything waiting on the operator: drain `ask` proposals, loose-ends rows in state
`waiting:`, pending federation intake (a count), Parked rows whose restart trigger may have fired (a work-order it
names is resolved, or a date it names has passed), and the owner board's open cards and unread answers and notes,
read from its files. A view computed from the stores, never a store: RESUME's "Waiting on whom" points at it instead of restating it.

**Offer** (the one consent round) (`scripts/offer.py`)
Every opt-in the engine has (model optimization, lenses, federation, legacy registers, the harness popup),
asked together in one question batch at inception and at upgrade. A question exists only while its store lacks the
answer, so an answered one is never asked again; nothing unanswered prints nothing. `federation.py offer` is the
federation part of it and still runs on its own.
