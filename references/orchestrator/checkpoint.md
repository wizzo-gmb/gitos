# Orchestrator step: checkpoint and rotation

Read this at a verified work-order, before a likely compaction or a `/clear`, when a rotation trigger fires, on the first work of a
new window, and at work-loop step 8.

## Next (work-loop step 8)

8. **Next.** Take the next confirmed work-order; refresh the next steps in `RESUME.md`.
   **Then check the rotation triggers** — one fired means checkpoint now (refresh `RESUME.md` and
   regenerate the board) and offer the operator a fresh window in one line. In sprint mode there is no offer: a sprint
   checkpoints to `<home>/sprint/STATE.md`, never `RESUME.md`, then writes `sprint/ROTATE` (`sprint.md`).
   → *Checkpoint + rotation.*
   *Gate:* never advance with an unverified diff, an unadjudicated note, an uncommitted landing, an
   un-maintained brain, or a red canary.

## Checkpoint + rotation (one orchestrator, many windows)

You are a **role carried by the repo**, not a chat window. Windows rotate underneath you; the
operator should notice only one line asking them to open a fresh one. The machinery already
exists — the `CLAUDE.md` anchor bootstraps a new window and the slippage protocol already sends
you to one (SKILL.md → *Canary*). This generalises that path; it does not invent a second one.

**Why rotate at all — and the limit, stated honestly.** A long window costs more every turn
(the whole context is re-read), and each compaction **invalidates the prompt cache** and is
**lossy** — the documented failure mode is **goal drift**, the gradual loss of fidelity to the
original objective, especially after compaction, where `don't do X` constraints are exactly what
goes. Those three — cost, cache invalidation, goal drift — are what this loop rests on. There is
**no published degradation curve and no token threshold**: do not act, or write, as though a
quality cliff exists at some size. Rotation is hygiene, not a rescue from a measured cliff.

**The checkpoint.** At a verified work-order, before a likely compaction, and on any trigger
below: commit the verified state, regenerate the board (`ledger_index.py`), run the brain's checkpoint reconcile, and **replace `<home>/RESUME.md`
wholesale** — what is serving, what is in flight *and how to reattach or verify it*, what waits on
whom beyond the operator's list (the operator's own list is the view `loose_ends.py status` prints, never restated in
RESUME), the next three steps, pointers to the standing rules. Short (target under 150 lines) and
pointer-only; the template is the engine's `assets/RESUME.md.tmpl`, laid by the scaffold. The
canary reports a RESUME over 150 lines (`resume-oversized`) and a bullet under a rules heading that
points at nothing (`resume-rules-section`).
**Flush the short-term notes** (`## Notes (short-term)`, at most 10, each ending `until: <event or date>`) as you write: *until*
met or no longer true → delete; still live → keep; proved durable → promote through the write test (brain, standing rules or a code
comment); turned out to be work → a loose end or work-order. A note survives only by being carried forward on purpose, and its
*until* must be checkable here ("until: later" is not). The canary reports more than 10 (`resume-notes-over-cap`).
RESUME carries state only. If a line in it differs from the standing rules or the tier mapping, remove the line: the
rules and the mapping win. **Five rules keep it small** (the canary advises on each; *Start-up files*, below): one fact lives in one
section; rewrite in place, never append; a log holds the current window only; no rule and no procedure (they point at the brain or a
reference); provenance stays in the ledger and git. List, as links, only the topic pages the work ahead touches (`references/brain-schema.md`,
*Core rules and topic pages*), not every page.
**Drain the loose ends** at each checkpoint, for the whole list (*Draining the loose ends*).
**Admit, then consolidate on evidence** (the memory operations: `references/glossary.md`, *Memory operations*). Every new owner ask is
**admitted** first: it lands in `## Notes (short-term)` as a directive with its scope, the roles it applies to and an end, `until: <event or
date>`. It is **consolidated** to the brain's `standing-rules` page only on evidence: the owner's explicit word (a standing or cardinal
ask), the repo's protected class (`standing-rules` names it), or reaffirmation across rotations; you never promote on your own reading of
the stakes. A consolidated rule keeps a short *why* and its *origin* and carries `review: YYYY-MM-DD`; a cardinal rule carries no date and
never retires by date. **Revise**: when two entries conflict the more entrenched wins (cardinal, standing, directive), then the more
specific, then the newer, and the loser is marked superseded, not deleted. **Compile**: a rule a gate, hook or check now enforces is
replaced by a pointer to it, and the mechanism is then protected. **Forget**: an end, else a maximum age, sends an entry out or to review.
The memory keeper (`scripts/upkeep.py`) finds what is expired, held twice, contradicted or unkeyed and proposes the edits: `references/upkeep.md`.
A doubtful call that has consequences goes to the owner with the rest on one batched card, never dropped silently; a migration of a repo's
existing RESUME or rules drops nothing without a line in a removal table.
**Sweep background work** at each checkpoint and before any `/clear`: watchers and wait loops are
stopped; a test run or a server is stopped only after reading what it is doing; whatever stays running
is a row in RESUME's *Serving / running* table. A worker's hand-back is not verified while it names a
running process that has no row. <!-- rule:background-sweep -->

**Rotation triggers — four are work-shaped and one is measured by a hook, because those are what you can measure.**

1. **A work-order resolved with nothing in flight.** The cleanest seam there is.
2. **The next task is unrelated to the one just finished.** Rotating between unrelated tasks
   costs nothing and carries nothing over.
3. **Two failed corrections on the same thing.** Rotate and write a better prompt instead of a
   third — a third correction mostly adds to a window that already holds two failed attempts.
   This is about **error accumulation, not size**, and it is the one quantitative behavioural
   threshold worth naming.
4. **A day boundary** — the first work of a new calendar day in a window opened on the previous
   one.

   (Plus the one that already existed: a **second marker slip in the same window** —
   SKILL.md → *Canary* → *Slippage protocol*.)

5. **A second compaction in the window** (a manual `/compact` counts like an automatic one), **or a context past its budget**
   (110 % of the window, read from the transcript at a turn end by the same hook; `references/managed.md`, *Rotation*). Shipped, and measured by a hook: a `SessionStart`
   hook matched on `compact|clear|resume` (`scripts/compact_restore.py`) counts its own compaction runs per
   session, which is the number of compactions that session has had, and at the second it prints the rotation
   line into the compacted context. The same hook restores `RESUME.md`, its freshness, the
   standing-rules pointer, live facts (branch, worktrees, open orders) and this repo's federation
   heartbeat after every compaction, and does the same on `/clear` without counting it. A `Stop`
   entry of the same hook asks once when an order has landed unresolved, an implementer's notes wait for adjudication, or `RESUME.md` is
   behind the ledger; it fires only after a reply that opens with your orchestrator marker, and is silent
   in a linked worktree. Nothing here triggers compaction: a hook or model cannot, and the hook
   reads no transcript.

   After a compaction or a clear, re-read the router (`SKILL.md`) and your role brief in full
   before the next action: the hook's first line asks for it, because a compaction keeps only
   the start of the skill and a summary of the brief, and a clear keeps neither.

**One trigger is NOT shipped, because you cannot measure it.** A *context-size estimate past a
threshold* requires the session to observe its own context. The installed client exposes context-window
usage to the status line, not to the conversation or to a hook, and the session transcript's
on-disk format is internal and version-unstable. **A trigger you cannot measure is a wish — do not
act on one**, and do not infer your own context size in order to fire a trigger that does not
exist. If the operator *tells* you a compaction happened, that is their observation and trigger 2
or 3 usually applies anyway. The restore hook can be switched off (`disableAllHooks`); without it
the second-compaction trigger does not fire.

**On a trigger in sprint mode** (`sprint.md`): only the second compaction and a second marker slip rotate a sprint. Checkpoint
first (into `<home>/sprint/STATE.md`, never `RESUME.md`), then write `<home>/sprint/ROTATE` (one line, the reason) and end the session. There is no line to the operator and no
window for them to open: the driver closes the session and starts a fresh one, which reads `<home>/sprint/STATE.md` (and `RESUME.md` for the rest).

**On a trigger.** Checkpoint first, then **one line** to the operator: that a fresh window is
ready, and that `/clear` or a new window picks it up (the restore hook reprints `RESUME.md` on
both), and exactly what to type to resume. Then stop — opening the window is theirs.

**Never rotate with a subagent running.** A rotation (a managed window's, a sprint's, and yours when you tell the operator a fresh window is
ready) waits for the hand-back of every subagent you dispatched with the Agent tool: the hook defers a managed window's and refuses a
sprint's ROTATE while one runs, the operator's `rotate now` overrides and a cap (`GITOS_ROTATE_DEFER_MAX_S`, 7200 s) ends the wait
(`references/managed.md`, *Rotation*). A manual window obeys the same rule by hand: wait, then checkpoint.
**Inventory the background work.** The checkpoint carries a `## Background inventory` table with one row per item still going: `kind`
(`subagent`, `watcher`, `run`), `order/slice`, `worktree`, `branch`, `last commit`, `model`, `effort`, `still valid if` and, for a watcher
or a run, its `command`. A managed window's ROTATE is refused without a complete row for each live item; run
`compact_restore.py inventory check orchestrator` before you tell the operator the window is ready. A subagent holds a rotation; a
watcher does not (the next window restarts it only if its target still runs); a self-contained run (a sprint, a local-dispatch run) does
not and is never restarted: its row says how to follow it. A run started in your own shell dies with the session's close: start a sprint
with `--window` and a local run with `--detach`.

**The new window.** Bootstrap is unchanged (*First action*): handoff once, `INDEX.md`, the brain,
drift check, ensure-git, canary — plus step 9, read `RESUME.md` and verify what it claims is
running, then continue with the same role and the same focus marker. **Read the *Background inventory* first**
(`compact_restore.py inventory plan orchestrator`; a managed window's first prompt already carries it): a subagent row whose order is
open, whose worktree holds no hand-back and whose branch is unmerged is re-dispatched at the same model and effort, briefed with the
order and what the branch already holds; any other subagent row is stale, so put a board card marked stale and dispatch nothing; a
watcher restarts only if its target still runs; a run is followed, never restarted. `canary.py`'s `resume`
category watches this file: `resume/stale` when it sits behind the durable state, and
`resume/standing-rule` when it holds a rule instead of a pointer to one.

## Start-up files (budgets and the consolidation pass)

Each role reads a fixed set of files at every start (the *start-up manifest*; its budgets are the one table in `canary.py`: 8000
characters for a RESUME, 10000 for a rules page or the brain index). The canary advises on a file over its budget and on a RESUME with a
line over 400 characters, a section outside the template's set, a log line dated before the last checkpoint or a line twice
(`resume-oversized`, `startup-budget`, `resume-line-oversized`, `resume-foreign-section`, `resume-log-carried`, `resume-duplicate-line`),
and on a standing rule past its review date (`rule-review-due`: `references/canary.md`). On an overrun, run the **consolidation pass** at
this checkpoint, on your own files only (each role slims its own):

1. Write a removal table: each line or rule that leaves, tagged `duplicate-of <where>`, `expired`, `state` or `history`.
2. A light-tier worker may draft the table and the slimmed file; you verify it against the table and commit it.
3. Every dropped owner rule that is neither a duplicate nor self-expired goes to the owner on one plan card before it goes.
4. Nothing runs the pass for you: the canary advises and you act.
