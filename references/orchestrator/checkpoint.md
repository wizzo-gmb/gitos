# Orchestrator step: checkpoint and rotation

Read this at a verified work-order, before a likely compaction or a `/clear`, when a rotation trigger fires, and at work-loop step 8.

## Next (work-loop step 8)

8. **Next.** Take the next confirmed work-order; update the `## Owed` records in `RESUME.md`.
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

**Why rotate at all.** A long window costs more every turn, and a compaction invalidates the prompt cache and loses
detail (**goal drift**, `don't do X` constraints first). There is **no published degradation curve and no token
threshold**: rotation is hygiene, not a rescue from a measured cliff.

**The checkpoint.** At a verified work-order, before a likely compaction, and on any trigger
below: commit the verified state, regenerate the board (`ledger_index.py`), run the brain's checkpoint reconcile, and **edit
`<home>/RESUME.md` in place**, a record or a section at a time. The first section, `## Owed`, holds the owed work: a count line
`Owed: N (id, id)`, then one record per line, `- [<id>] <next action> · waiting on: <who|nobody> · if: <trigger> · status: <doing|waiting|ready>`
(the `if:` field is optional). A record holds one item, and a second item is a second record. At each checkpoint add, change or retire
records one at a time and keep the count line equal to the records. A record that is done goes to the ledger (the order's resolution)
and one that expired is deleted; neither stays with a mark. The other sections are edited where they stand: what is serving, what is
in flight *and how to reattach or verify it*, what waits on whom beyond the operator's list (the operator's own list is the view
`loose_ends.py status` prints, never restated in RESUME), pointers to the standing rules. Short (target under 150 lines; on
`## Notes (live)` that counts neither Owed nor Notes, which grow with the work) and
pointer-only; the template is the engine's `assets/RESUME.md.tmpl`, laid by the scaffold. The
canary reports a RESUME over 150 lines (`resume-oversized`), a bullet under a rules heading that
points at nothing (`resume-rules-section`), and an `## Owed` record over 400 characters or holding more than one item, or a count line that
disagrees with the records (`resume-owed-shape`, which gates). A RESUME with no `## Owed` section gets an advisory (`resume-owed-missing`).
**Read it back before a rotation.** The ending window knows what is true; the next one has only the file. Before any rotation signal or
fresh-window offer, read your resume whole, first line to last (a sprint: `STATE.md`), judge each record and line true, changed, done or
expired against the ledger and git, not memory, correct or delete it, then run `python <skill>/scripts/compact_restore.py read-back
orchestrator|assessor|sprint [ID] --home <home>`. It prints the file with what the canary's ledger checks see and records that exact
content; a later edit needs a new run. While `## Owed` is malformed (`resume-owed-shape`) the orchestrator's read-back records
nothing. On `## Notes (live)` the orchestrator's read-back prints no copy of the file: it lists each note of the last recorded
read-back that is no longer word for word (ending aside) in RESUME or in an `evidence/*-state.md` (an ending is ignored by design,
so notes that differ only in a separated free-text ending compare as one), and records nothing until each
is restored or, all dropped or reworded on purpose, it is run with `--dropped N`, N the number listed. The next window's own
reading stays as the second check.
**A chat question still unanswered at a rotation** becomes an owed record, plus a card under the rule for questions left to the
next window (`references/roles/orchestrator.md`, *Ask on the board*).
**An effort's own state note** is sorted (as `resolve.md` step 7 sorts), committed and then deleted when the effort ends. This is not
the sprint's `STATE.md`, which the sprint rules handle.
**Classify every line** at each checkpoint: a live owed record, a current directive (a note with an *until*), expired, or history. The
last two are deleted (the owner's words are filed first: `references/brain-schema.md` §5). History stays in the ledger and git, and no
expiry marker is kept in the file.
**Flush the notes** as you write. Under `## Notes (live)` a note stays while its owed record or its date does, however large the
file gets, and a note that stops being true is rewritten in place. A thought with no record gets an `## Owed` record first. The
form, the limits and what to do when a record or date ends are in the template's comment; the canary checks them
(`resume-note-shape`, `resume-note-ended`: `references/canary.md`). Under the older `## Notes (short-term)`, at most 10, each
ending `until: <event or date>`: *until* met or no longer true → delete; still live → keep; proved durable → promote through the
write test (brain, standing rules or a code comment); turned out to be work → a loose end or work-order. A note survives only by
being carried forward on purpose, and its *until* must be checkable here ("until: later" is not). The canary reports more than 10
(`resume-notes-over-cap`).
**Times come from the clock.** The `Refreshed:` value is the output of `python <skill>/scripts/compact_restore.py now` (local
ISO-8601 with offset), run at the checkpoint and pasted; any time you write into an order's notes is pasted the same way. Never
write a time from memory (the canary reports a stamp far from the file's write time: `resume-stamp-skew`).
RESUME carries state only. If a line in it differs from the standing rules or the tier mapping, remove the line: the
rules and the mapping win. **Five rules keep it small** (the canary advises on each; *Start-up files*, below): one fact lives in one
section; edit in place, never append; a log holds the current window only; no rule and no procedure (they point at the brain or a
reference); provenance stays in the ledger and git. List, as links, only the topic pages the work ahead touches (`references/brain-schema.md`,
*Core rules and topic pages*), not every page.
**Drain the loose ends** at each checkpoint, for the whole list (*Draining the loose ends*).
**Read the sprints** at a checkpoint when one runs: `python <skill>/scripts/sprint_log.py status` (read only, a few lines per sprint), and let RESUME carry that, not the build detail.
**Admit, then consolidate on evidence** (the memory operations: `references/glossary.md`, *Memory operations*). An owner's "always" or
"never" goes straight to the standing rules or its topic page (`references/brain-schema.md` §1). Every other new owner ask is
**admitted** first: it lands in RESUME's Notes as a directive with its scope, the roles it applies to and an end (`until:`). It is **consolidated** to the brain's `standing-rules` page only on evidence: the owner's explicit word (a standing or cardinal
ask), the repo's protected class (`standing-rules` names it), or reaffirmation across rotations; you never promote on your own reading of
the stakes. A rule keeps a short *why* and its *origin* and carries `review: YYYY-MM-DD`; a cardinal rule carries no date and
never retires by date. **Revise**: when two entries conflict the more entrenched wins (cardinal, standing, directive), then the more
specific, then the newer, and the losing keyed entry is marked `superseded-by`, for the memory keeper to remove; brain page text is
replaced in place (`references/brain-schema.md` §5). **Compile**: a rule a gate, hook or check now enforces is
replaced by a pointer to it, and the mechanism is then protected. **Forget**: an end, else a maximum age, sends an entry out or to review.
The memory keeper (`scripts/upkeep.py`) finds what is expired, held twice, contradicted or unkeyed and *suggests* the edits: `references/upkeep.md`. You are its gate at
both ends. **Before it acts**: read `upkeep.py plan` (a rotation's start line says how many suggestions wait) and `reject <row-id> --reason "<why>"` each one that is
live work or a fresh decision, then run `upkeep.py pass` after your checkpoint commit; the rejections reach the owner on one summary card. **Before an owner's answer
applies**: `upkeep.py decide` lists each answered card with its owed and fresh checks; `decide --confirm` the ones you have read, `--veto <card-id> --reason` the ones that
would remove live work.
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

5. **A context at 75 % of the compaction window, after the second compaction in the window** (a manual `/compact` counts like an
   automatic one). One rule for a plain, a managed and a sprint window: the first and second compactions are survived (the restore
   hook restores after each, and the second says so in one line); once the session has compacted twice, the `Stop` hook reads the
   context size from the transcript at every turn end and, at 75 % of the window, tells the window to rotate; in a plain or managed
   window a third compaction makes it due whatever the size. A plain window gets one line per tenth and compaction count, and a status
   line at every turn end while due; a managed or sprint window runs its rotation path (`references/managed.md`, *Rotation*). The window
   is, in order: `GITOS_WINDOW_TOKENS` (the driver's), the client's own `CLAUDE_CODE_AUTO_COMPACT_WINDOW` (a hook inherits the
   client's environment), `rotation.window_tokens` in the home's `upkeep.json` (`400000`, `400k` or `1m`); else 400000 (managed, sprint).
   A plain window never guesses: the client's saved `autoCompactWindow` for the model (raised by a higher automatic compaction), else
   the last automatic compaction, else the size is said to be unknown. A context past 110 % of the window rotates a managed or sprint session
   whatever its compaction count (the safety net). The same hook restores `RESUME.md`, its freshness, the
   standing-rules pointer, live facts (branch, worktrees, open orders) and this repo's federation
   heartbeat after every compaction, and does the same on `/clear` without counting it. A `Stop`
   entry of the same hook has two classes of finding, and fires only after a reply that opens with your orchestrator marker (silent
   in a linked worktree). A **blocking** ask re-opens the turn: an order landed unresolved, an implementer's notes wait for
   adjudication, and the rotation line; it comes at most once per operator message. An **advisory** one never re-opens the
   turn, so your reply stays the last message the operator sees: `RESUME.md` behind the ledger or its `Refreshed:` stamp off the clock, a
   reapable worktree, the memory keeper's clause, the seam line (once per resolved order when nothing is in flight: checkpoint and offer a fresh window), the
   delegate and capacity lines. It is queued and reaches you as context at the start of the operator's next message, once; a
   window the operator then leaves never shows it (the canary reports the same state at your first action). A stale `RESUME.md` with no landed
   order asks only for a refresh, never a resolution. A sprint session keeps every finding as a blocking ask.
   Nothing here triggers compaction: a hook or model cannot.

   After a compaction or a clear, re-read the router (`SKILL.md`) and your role brief in full
   before the next action: the hook's first line asks for it, because a compaction keeps only
   the start of the skill and a summary of the brief, and a clear keeps neither.

**Do not estimate your own size.** The hook measures it (trigger 5) and tells you; a size you infer yourself is a wish. If the
operator *tells* you a compaction happened, that is their observation. The restore hook can be switched off (`disableAllHooks`);
without it none of the compaction-based triggers fires.

**On a trigger in sprint mode** (`sprint.md`): only the 75 % rule of trigger 5 (and the 110 % safety net) and a second marker slip rotate a sprint. Checkpoint
first (into `<home>/sprint/STATE.md`, never `RESUME.md`), then write `<home>/sprint/ROTATE` (one line, the reason) and end the session. There is no line to the operator and no
window for them to open: the driver closes the session and starts a fresh one, which reads `<home>/sprint/STATE.md` (and `RESUME.md` for the rest).

**On a trigger.** Checkpoint first, then **one line** to the operator: that a fresh window is
ready, and that `/clear` or a new window picks it up (the restore hook reprints `RESUME.md` on
both), and exactly what to type to resume. Then stop — opening the window is theirs.

**Never rotate with a subagent running.** A rotation (a managed window's, a sprint's, and yours when you tell the operator a fresh window is
ready) waits for the hand-back of every subagent you dispatched with the Agent tool: the hook defers a managed window's and refuses a
sprint's ROTATE while one runs, the operator's `rotate now` overrides and a cap (`GITOS_ROTATE_DEFER_MAX_S`, 7200 s) ends the wait
(`references/managed.md`, *Rotation*). A builder's worktree with uncommitted files also holds the rotation, read from git: in a managed
window until the same cap after the last change to those files, in a sprint until the commit. Let the builder commit and hand back
first. The operator's typed `hold rotation` puts a managed or plain window's rotation off for 7200 s, and their typed `rotate now`
ends that hold sooner. **A running workflow** holds with no cap:
let it finish if it is close, or write its `workflow` inventory row (`order/slice` its name; `command` the script path, run id,
journal location and the instruction that restarts the remaining work, since another session cannot resume a run id; `still valid if`
what finished and what remains; `worktree`, `branch` of each editing agent) and the rotation goes ahead. Without the row only
`rotate now` typed in the window cuts it. A manual window obeys the same rule by hand: wait, then checkpoint.
**Inventory the background work.** The checkpoint carries a `## Background inventory` table with one row per item still going: `kind`
(`subagent`, `workflow`, `watcher`, `run`; a `workflow` row only while it runs), `order/slice`, `worktree` (its name or its path; either resolves), `branch`, `last commit`, `model`, `effort`, `still valid if` and, for a watcher
or a run, its `command`. A managed window's ROTATE is refused without a complete row for each live item; run
`compact_restore.py inventory check orchestrator` before you tell the operator the window is ready. A subagent holds a rotation; a
watcher does not (the next window restarts it only if its target still runs); a self-contained run (a sprint, a local-dispatch run) does
not and is never restarted: its row says how to follow it. A run started in your own shell dies with the session's close: start a sprint
with `--window` and a local run with `--detach`.

**The new window.** Bootstrap is unchanged (*First action*): the birth record when step 1 says, `INDEX.md`, the brain,
drift check, ensure-git, canary, plus step 9: read `RESUME.md`, read every `## Owed` record back with its disposition and verify what it
claims is running, then continue with the same role and the same focus marker. **Read the *Background inventory* first**
(`compact_restore.py inventory plan orchestrator`; a managed window's first prompt already carries it): a subagent row whose order is
open, whose worktree holds no hand-back and whose branch is unmerged is re-dispatched at the same model and effort, briefed with the
order and what the branch already holds; any other subagent row is stale, so put a board card marked stale and dispatch nothing; a
watcher restarts only if its target still runs; a run is followed, never restarted; a workflow row means it was cut: do not assume it
can resume, check git in its worktrees, restart what is left as the row says and report a row that cannot be restarted. `canary.py`'s `resume`
category watches this file: `resume/stale` when it sits behind the durable state, and
`resume/standing-rule` when it holds a rule instead of a pointer to one.

## Start-up files (budgets and the consolidation pass)

Each role reads a fixed set of files at every start (the *start-up manifest*; its budgets are the one table in `canary.py`: 8000
characters for a RESUME, 10000 for a rules page or the brain index). The canary advises on a file over its budget and on a RESUME with a
line over 400 characters, a section outside the template's set, a log line dated before the last checkpoint or a line twice
(`resume-oversized`, `startup-budget`, `resume-line-oversized`, `resume-foreign-section`, `resume-log-carried`, `resume-duplicate-line`),
and on a standing rule past its review date (`rule-review-due`: `references/canary.md`; what gates on `## Notes (live)` is there too). On an overrun, run the **consolidation pass** at
this checkpoint, on your own files only (each role slims its own):

1. Classify each line as at every checkpoint (live record, current directive, expired, history) and delete the expired and the history
   lines. Write a removal table only for an owner rule that leaves, tagged `duplicate-of <where>` or `expired`.
2. A light-tier worker may draft the slimmed file and the table; you verify it against the table and commit it.
3. Every dropped owner rule that is neither a duplicate nor self-expired goes to the owner on one plan card before it goes.
4. Nothing runs the pass for you: the canary advises and you act.
