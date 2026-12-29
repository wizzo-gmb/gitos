# Orchestrator step: checkpoint and rotation

Read this:

- at a verified work-order
- before a likely compaction or a `/clear`
- when a rotation trigger fires
- at work-loop step 8.

## Next (work-loop step 8)

8. **Next.** Take the next confirmed work-order. Update the `## Owed` records in `RESUME.md`.
   **Then check the rotation triggers.** If one fired, checkpoint now (refresh `RESUME.md` and regenerate the
   board). Then offer the operator a fresh window in one line. In sprint mode there is no offer: a sprint
   checkpoints to `<home>/sprint/STATE.md`, never `RESUME.md`, then writes `sprint/ROTATE` (`sprint.md`).
   → *Checkpoint + rotation.*
   *Gate:* never advance with an unverified diff, an unadjudicated note, an uncommitted landing, an
   un-maintained brain, or a red canary.

## Checkpoint + rotation (one orchestrator, many windows)

You are a **role carried by the repo**, not a chat window. Windows rotate underneath you. The
operator should notice only one line that asks them to open a fresh one. The machinery already
exists. The `CLAUDE.md` anchor bootstraps a new window, and the slippage protocol already sends
you to one (SKILL.md → *Canary*). This generalises that path, and it does not invent a second one.

**Why rotate at all.** A long window costs more every turn. A compaction also invalidates the prompt cache and loses
detail (**goal drift**, `don't do X` constraints first). There is **no published degradation curve and no token
threshold**: rotation is hygiene, not a rescue from a measured cliff.

**The checkpoint.** Checkpoint at a verified work-order, before a likely compaction, and on any trigger below:

- commit the verified state
- regenerate the board (`ledger_index.py`)
- run the brain's checkpoint reconcile
- **edit `<home>/RESUME.md` in place**, a record or a section at a time.

The first section, `## Owed`, holds the owed work: a count line
`Owed: N (id, id)`, then one record per line, `- [<id>] <next action> · waiting on: <who|nobody> · if: <trigger> · status: <doing|waiting|ready>`
(the `if:` field is optional). A record holds one item, and a second item is a second record. At each checkpoint, add,
change or retire records one at a time, and keep the count line equal to the records. A record that is done goes to the
ledger (the order's resolution). A record that expired is deleted. Neither stays with a mark.

Edit the other sections where they stand:

- what is serving
- what is in flight *and how to reattach or verify it*
- what waits on whom beyond the operator's list (the operator's own list is the view `loose_ends.py status` prints,
  never restated in RESUME)
- pointers to the standing rules.

Keep RESUME short and pointer-only. The target is under 150 lines. On `## Notes (live)` that count leaves out Owed and
Notes, which grow with the work. The template is the engine's `assets/RESUME.md.tmpl`, laid by the scaffold. The
canary reports:

- a RESUME over 150 lines (`resume-oversized`)
- a bullet under a rules heading that points at nothing (`resume-rules-section`)
- an `## Owed` record over 400 characters or with more than one item, or a count line that disagrees with the records
  (`resume-owed-shape`, which gates).

A RESUME with no `## Owed` section gets an advisory (`resume-owed-missing`).

**Read it back before a rotation.** The ending window knows what is true, and the next one has only the file. Do this
before any rotation signal or fresh-window offer:

1. Read your resume whole, first line to last (a sprint: `STATE.md`).
2. Judge each record and line true, changed, done or expired against the ledger and git, not memory.
3. Correct or delete each record or line that is changed, done or expired.
4. Run `python <skill>/scripts/compact_restore.py read-back orchestrator|assessor|sprint [ID] --home <home>`.

The command prints the file with what the canary's ledger checks see, and records that exact content. A later edit
needs a new run. While `## Owed` is malformed (`resume-owed-shape`) the orchestrator's read-back records nothing.

On `## Notes (live)` the orchestrator's read-back prints no copy of the file. It lists each note of the last recorded
read-back that is no longer word for word (ending aside) in RESUME or in an `evidence/*-state.md`. An ending is ignored
by design, so notes that differ only in a separated free-text ending compare as one. Restore each listed
note, or, when all are dropped or reworded on purpose, run it with `--dropped N` (N the number listed). Until then the
read-back records nothing. The next window's own reading stays as the second check.
**A chat question still unanswered at a rotation** becomes an owed record. The question also becomes a card, under the rule for
questions left to the next window (`references/roles/orchestrator.md`, *Ask on the board*).
**An effort's own state note** is sorted (as `resolve.md` step 7 sorts), committed and then deleted when the effort
ends. This is not the sprint's `STATE.md`, which the sprint rules handle.
**Classify every line** at each checkpoint: a live owed record, a current directive (a note with an *until*), expired, or
history. Delete the last two, and file the owner's words first (`references/brain-schema.md` §5). History stays in the
ledger and git, and no expiry marker is kept in the file.
**Flush the notes** as you write. Under `## Notes (live)` a note stays while its owed record or its date does, however
large the file gets. A note that stops being true is rewritten in place. A thought with no record gets an `## Owed`
record first. The template's comment holds the form, the limits and what to do when a record or date ends. The canary
checks them (`resume-note-shape`, `resume-note-ended`: `references/canary.md`).

Under the older `## Notes (short-term)`, keep at most 10, each ending `until: <event or date>`:

- *until* met or no longer true → delete
- still live → keep
- proved durable → promote through the write test (brain, standing rules or a code comment)
- turned out to be work → a loose end or work-order.

A note survives only when you carry it forward on purpose. Its *until* must be checkable here ("until: later" is not).
The canary reports more than 10 (`resume-notes-over-cap`).
**Times come from the clock.** At the checkpoint, run `python <skill>/scripts/compact_restore.py now` (local
ISO-8601 with offset) and paste the output as the `Refreshed:` value. Paste any time you write into an order's notes the
same way. Never write a time from memory (the canary reports a stamp far from the file's write time:
`resume-stamp-skew`).
RESUME carries state only. If a line in it differs from the standing rules or the tier mapping, remove the line: the
rules and the mapping win.

**Five rules keep it small** (the canary advises on each, *Start-up files* below):

- one fact lives in one section
- edit in place, never append
- a log holds the current window only
- no rule and no procedure (they point at the brain or a reference)
- provenance stays in the ledger and git.

List, as links, only the topic pages the work ahead touches (`references/brain-schema.md`, *Core rules and topic
pages*), not every page.
**Drain the loose ends** at each checkpoint, for the whole list (*Draining the loose ends*).
**Read the sprints** at a checkpoint when one runs: `python <skill>/scripts/sprint_log.py status` (read only, a few
lines per sprint). Let RESUME carry that, not the build detail.
**Admit, then consolidate on evidence** (the memory operations: `references/glossary.md`, *Memory operations*).
An owner's "always" or "never" goes straight to the standing rules or its topic page
(`references/brain-schema.md` §1). Every other new owner ask is **admitted** first. It lands in RESUME's Notes as a
directive with its scope, the roles it applies to and an end (`until:`).

The ask is **consolidated** to the brain's `standing-rules` page only on evidence:

- the owner's explicit word (a standing or cardinal ask)
- the repo's protected class (`standing-rules` names it)
- or reaffirmation across rotations.

You never promote on your own reading of the stakes. A rule keeps a short *why* and its *origin*, and carries
`review: YYYY-MM-DD`. A cardinal rule carries no date and never retires by date.

**Revise**: when two entries conflict, the more entrenched wins (cardinal, standing, directive), then the more
specific, then the newer. The losing keyed entry is marked `superseded-by`, for the memory keeper to remove. Brain page
text is replaced in place (`references/brain-schema.md` §5).
**Compile**: a rule a gate, hook or check now enforces is replaced by a pointer to it, and the mechanism is then
protected. **Forget**: an end, else a maximum age, sends an entry out or to review.

The memory keeper (`scripts/upkeep.py`) finds what is expired, held twice, contradicted or unkeyed, and *suggests* the
edits: `references/upkeep.md`. You are its gate at both ends.

- **Before it acts**: read `upkeep.py plan` (a rotation's start line says how many suggestions wait).
  `reject <row-id> --reason "<why>"` each one that is live work or a fresh decision. Then run `upkeep.py pass` after your
  checkpoint commit. The rejections reach the owner on one summary card.
- **Before an owner's answer applies**: `upkeep.py decide` lists each answered card with its owed and fresh checks.
  Run `decide --confirm` on the ones you have read, and `--veto <card-id> --reason` on the ones that would remove live
  work.

A doubtful call that has consequences goes to the owner with the rest on one batched card, never dropped silently. A
migration of a repo's existing RESUME or rules drops nothing without a line in a removal table.
**Sweep background work** at each checkpoint and before any `/clear`. Stop watchers and wait loops. Stop a test run or
a server only after you read what it is doing. Whatever stays running is a row in RESUME's *Serving / running* table.
A worker's hand-back is not verified while it names a running process that has no row. <!-- rule:background-sweep -->

**Rotation triggers — four are work-shaped and one is measured by a hook, because those are what you can measure.**

1. **A work-order resolved with nothing in flight.** The cleanest seam there is.
2. **The next task is unrelated to the one just finished.** Rotating between unrelated tasks
   costs nothing and carries nothing over.
3. **Two failed corrections on the same thing.** Rotate and write a better prompt instead of a
   third. A third correction mostly adds to a window that already holds two failed attempts.
   This is about **error accumulation, not size**, and it is the one quantitative behavioural
   threshold worth naming.
4. **A day boundary** — the first work of a new calendar day in a window opened on the previous
   one.

   (Plus the one that already existed: a **second marker slip in the same window** —
   SKILL.md → *Canary* → *Slippage protocol*.)

5. **A context at 75 % of the compaction window, after the second compaction in the window** (a manual `/compact`
   counts like an automatic one). One rule applies to a plain, a managed and a sprint window:
   - The first and second compactions are survived. The restore hook restores after each, and the second says so in one
     line.
   - Once the session has compacted twice, the `Stop` hook reads the context size from the transcript at every turn end.
     At 75 % of the window, it tells the window to rotate.
   - In a plain or managed window a third compaction makes it due whatever the size.
   - A plain window gets one line per tenth and compaction count, and a status line at every turn end while due. A
     managed or sprint window runs its rotation path (`references/managed.md`, *Rotation*).

   The window is, in order:
   - `GITOS_WINDOW_TOKENS` (the driver's)
   - the client's own `CLAUDE_CODE_AUTO_COMPACT_WINDOW` (a hook inherits the client's environment)
   - `rotation.window_tokens` in the home's `upkeep.json` (`400000`, `400k` or `1m`)
   - else 400000 (managed, sprint).

   A plain window never guesses. It takes the client's saved `autoCompactWindow` for the model (raised by a higher
   automatic compaction). Else it takes the last automatic compaction. Else it says the size is unknown. A context past 110 % of
   the window rotates a managed or sprint session whatever its compaction count (the safety net). After every
   compaction, the same hook restores:
   - `RESUME.md` and its freshness
   - the standing-rules pointer
   - live facts (branch, worktrees, open orders)
   - this repo's federation heartbeat.

   The hook does the same on `/clear` without counting it. A `Stop` entry of the same hook has two classes of finding. The entry fires only after a reply that opens with your orchestrator marker (silent in a linked worktree).

   A **blocking** ask re-opens the turn, at most once per operator message:
   - an order landed unresolved
   - an implementer's notes wait for adjudication
   - the rotation line.

   An **advisory** one never re-opens the turn, so your reply stays the last message the operator sees:
   - `RESUME.md` behind the ledger, or its `Refreshed:` stamp off the clock
   - a reapable worktree
   - the memory keeper's clause
   - the seam line (once per resolved order when nothing is in flight: checkpoint and offer a fresh window)
   - the delegate and capacity lines.

   An advisory finding is queued and reaches you as context at the start of the operator's next message, once. A window
   the operator then leaves never shows it (the canary reports the same state at your first action). A stale
   `RESUME.md` with no landed order asks only for a refresh, never a resolution. A sprint session keeps every finding as
   a blocking ask. Nothing here triggers compaction: a hook or model cannot.

   After a compaction or a clear, re-read the router (`SKILL.md`) and your role brief in full
   before the next action. The hook's first line asks for it. That is because a compaction keeps only
   the start of the skill and a summary of the brief. A clear keeps neither.

**Do not estimate your own size.** The hook measures it (trigger 5) and tells you, and a size you infer yourself is a
wish. If the operator *tells* you a compaction happened, that is their observation. The restore hook can be switched off
(`disableAllHooks`). Without it none of the compaction-based triggers fires.

**On a trigger in sprint mode** (`sprint.md`): only two things rotate a sprint. One is the 75 % rule of
trigger 5 (and the 110 % safety net). The other is a second marker slip.

1. Checkpoint first (into `<home>/sprint/STATE.md`, never `RESUME.md`).
2. Write `<home>/sprint/ROTATE` (one line, the reason).
3. End the session.

There is no line to the operator and no window for them to open. The driver closes the session and starts a fresh one,
which reads `<home>/sprint/STATE.md` (and `RESUME.md` for the rest).

**On a trigger.** Checkpoint first. Then tell the operator in **one line**:

- a fresh window is ready
- `/clear` or a new window picks it up (the restore hook reprints `RESUME.md` on both)
- exactly what to type to resume.

Then stop — opening the window is theirs.

**Never rotate with a subagent running.** This covers a managed window's rotation, a sprint's, and yours when you tell
the operator a fresh window is ready. A rotation waits for the hand-back of every subagent you dispatched with the Agent
tool:

- the hook defers a managed window's rotation
- the hook refuses a sprint's ROTATE while one runs
- the operator's `rotate now` overrides
- a cap (`GITOS_ROTATE_DEFER_MAX_S`, 7200 s) ends the wait (`references/managed.md`, *Rotation*).

A builder's worktree with uncommitted files also holds the rotation, read from git. In a managed window the hold lasts
until the same cap after the last change to those files. In a sprint it lasts until the commit. Let the builder commit
and hand back first. The operator's typed `hold rotation` puts a managed or plain window's rotation off for 7200 s. Their
typed `rotate now` ends that hold sooner.

**A running workflow** holds with no cap. Let it finish if it is close. Else write its `workflow` inventory row, and the
rotation goes ahead:

- `order/slice`: its name
- `command`: the script path, run id, journal location and the instruction that restarts the remaining work (another
  session cannot resume a run id)
- `still valid if`: what finished and what remains
- `worktree`, `branch` of each editing agent.

Without the row only `rotate now` typed in the window cuts it. A manual window obeys the same rule by hand: wait, then
checkpoint.
**Inventory the background work.** The checkpoint carries a `## Background inventory` table with one row per item still
going. Its columns:

- `kind` (`subagent`, `workflow`, `watcher` or `run`). A `workflow` row exists only while the workflow runs.
- `order/slice`
- `worktree` (its name or its path, either resolves)
- `branch`, `last commit`, `model`, `effort`
- `still valid if`
- `command`, for a watcher or a run.

A managed window's ROTATE is refused without a complete row for each live item. Run
`compact_restore.py inventory check orchestrator` before you tell the operator the window is ready. A subagent holds a
rotation. A watcher does not (the next window restarts it only if its target still runs). A self-contained run (a
sprint, a local-dispatch run) does not and is never restarted: its row says how to follow it. A run started in your own
shell dies with the session's close, so start a sprint with `--window` and a local run with `--detach`.

**The new window.** Bootstrap is unchanged (*First action*): the birth record when step 1 says, `INDEX.md`, the brain,
drift check, ensure-git, canary. Then comes step 9:

1. Read `RESUME.md`.
2. Read every `## Owed` record back with its disposition.
3. Verify what it claims is running.
4. Continue with the same role and the same focus marker.

**Read the *Background inventory* first** (`compact_restore.py inventory plan orchestrator`). A managed window's first
prompt already carries it. Treat each row by its kind:

- A subagent row is re-dispatched when its order is open, its worktree holds no hand-back and its branch is unmerged.
  Use the same model and effort, and brief it with the order and what the branch already holds.
- Any other subagent row is stale: put a board card marked stale and dispatch nothing.
- A watcher restarts only if its target still runs.
- A run is followed, never restarted.
- A workflow row means the workflow was cut. Do not assume it can resume. Check git in its worktrees, restart what is
  left as the row says, and report a row that cannot be restarted.

`canary.py`'s `resume` category watches this file:

- `resume/stale` when it sits behind the durable state
- `resume/standing-rule` when it holds a rule instead of a pointer to one.

## Start-up files (budgets and the consolidation pass)

Each role reads a fixed set of files at every start (the *start-up manifest*). Its budgets are the one table in
`canary.py`: 8000 characters for a RESUME, 10000 for a rules page or the brain index. The canary advises on:

- a file over its budget
- a RESUME with a line over 400 characters
- a RESUME with a section outside the template's set
- a RESUME with a log line dated before the last checkpoint
- a RESUME with a line twice.

The finding codes for these are `resume-oversized`, `startup-budget`, `resume-line-oversized`,
`resume-foreign-section`, `resume-log-carried` and `resume-duplicate-line`. The canary also advises on:

- a standing rule past its review date (`rule-review-due`: `references/canary.md`, which also says what gates on
  `## Notes (live)`).

On an overrun, run the **consolidation pass** at this checkpoint, on your own files only (each role slims its own):

1. Classify each line as at every checkpoint (live record, current directive, expired, history), and delete the expired
   and the history lines. Write a removal table only for an owner rule that leaves, tagged `duplicate-of <where>` or
   `expired`.
2. A light-tier worker may draft the slimmed file and the table. You verify it against the table and commit it.
3. Every dropped owner rule that is neither a duplicate nor self-expired goes to the owner on one plan card before it
   goes.
4. Nothing runs the pass for you: the canary advises and you act.
