# Canary — the state canary, the worktree lifecycle, advisory findings and the durable anchor

The router (`SKILL.md` → *Canary*) holds the two things every reply needs: the role marker and the slippage
protocol. The rest of the always-on drift early-warning lives here, moved from the router unchanged. Two cheap
sentinels catch AI drift where it accumulates: the home's **state** and the window's **context**. This page is
the SSOT for the **state** sentinel. The role briefs carry one-line echoes of the marker.

## State canary

**State canary — `scripts/canary.py`.** A deterministic, read-only, stdlib-only checker for the
*home state layer*, the surface that `brain_lint` (brain), selftest (payload) and `path_guard` (publish) don't cover:

- INDEX ↔ work-order files (stale / orphan / duplicate rows)
- `.brainmeta.json` counts vs on-disk pages, and a `stamp-ahead` (impossible state)
- lens registries on both layers (rows ↔ files, `name` = filename, `applies-to` list-form)
- dead links (`link-dead`) in `INDEX.md` and open work-orders.

Delegates to `brain_lint` when a brain exists. Exit 0 = CLEAN, 1 = findings.
It makes no judgment calls and gives no false-CLEAN: a parse failure is a finding, and a skipped check reports
as skipped. The canary reports and gates. It never edits, because fixing a finding is normal
orchestrator/implementer work.

```
python <home>/tools/canary.py <home>      # home copy missing -> <skill>/scripts/canary.py
```

Strictness: **report at bootstrap, gate at resolution.** The orchestrator runs it at
first-action and reports one line: `canary: CLEAN`, or the findings first,
forward-positive (cause + correction: "counts.decisions=16, files=17 → set 17"). Findings
never block *starting* work. **No work-order is resolved while the canary is red** (the
gate joins verify-before-commit). Scope is home state only. Domain artifacts (outputs,
data, logs) stay the diagnostic role's judgment territory.

## Worktree lifecycle

**Worktree lifecycle — `scripts/worktree.py`.** Every implementer that edits files works in its own
worktree.

- `new NNN` makes `<parent>/<repo name>.worktrees/wo-NNN` (outside the repo tree) on branch `wo-NNN` from the current `HEAD`.
- `reap NNN` / `reap --merged` removes a merged, clean one. Merged means merged into HEAD, the default branch or a declared integration branch.
- A reap never uses `--force` or `unlock`, and git's own refusals are the safety. The one exception is a removal that git refuses over a long path.
  It is retried once with `core.longpaths=true` and `--force`, after the worktree reads clean there. Any leftover directory is
  removed through the Windows extended-length prefix, and each fallback is printed.
- `status` classes each worktree as in flight / reapable / abandoned / dirty.

The canary reports `worktree-reapable` and `worktree-abandoned` leftovers. It never deletes. A reap keeps a branch that no holder has,
and says so. The holder is the main branch, or the sprint branch for a reap run in that sprint's tree. No reap takes a sprint's
worktree. `sprint-worktree-left` names one with no running sprint and the command that previews it (`worktree.py sprints <id>`). A
sprint's worktree goes only by `worktree.py sprints remove`, for an id its owner named after seeing the preview
(`references/sprint.md`).

The `loose-ends` category also asks the brain question, in a home with `brain/wiki`. That covers every resolved order `released`
at v1.13 or later (earlier ones are exempt).

- `order-brain-line-missing`: no `→ brain: <page>` or `→ brain: none (read: <pages, or none>)` line (`->` also reads). The line must be
  inside an `### Adjudication` or `## Adjudication` block, in any file of a folder order.
- `order-brain-page-unchanged`: while the resolved order is uncommitted, a page the line names does not exist or does not differ from
  HEAD. A new page counts. Where git cannot tell or ignores the brain, only existence is asked. After the commit no page is checked.

The `loose-ends` category (report-only) flags:

- a parked work-order with no `trigger:`
- a list that is no longer rare (advisory `loose-ends-last-resort`: more than 3 open rows or one older than 14 days)
- resolved orders whose notes were never adjudicated (`order-notes-unadjudicated`). This covers an order stamped v44 or later, or one
  with no version stamp numbered above the lowest-numbered such order. Older unstamped orders are exempt. A `## Adjudication` section
  of its own counts as well as a `### Adjudication` block.
- a malformed, oversized or stale loose-ends list.

That list is `<home>/loose-ends.md`, created by the first `scripts/loose_ends.py add`. It holds the loose ends, the last resort for a
finding that is out of an order's scope. The drain ("drain the loose ends") empties it and moves each proposed item to the pile
(`<home>/drain/pending/`). Nothing leaves the list or the pile without the orchestrator's or the operator's decision. A pending proposal
undecided for 14 days, or more than 20 pending, is `drain-stale`. An item accepted into an order is a `proposed` slice with `origin:`
naming it (`drain accept ID --work-order NNN --slice NAME`). A resolved order still holding an old open carried box is `carried-open`.

## Advisory findings, and no descoping

**There is no way to descope a canary category.** The canary has no switch, setting or file that turns a category off
for a repo or a sprint's gate. What it does have is the advisory: a finding flagged `"advisory": true`. It is reported, in the
human report and in `--json`, but is not counted and does not change the exit code. Which findings are advisory is fixed in
`canary.py`, per kind. A repo cannot move a finding between gating and advisory. A gating finding stops resolution and a
sprint's `land` until it is fixed. The one exception is `land` only, for a prose finding about a RESUME
file (it carries `prose_file`, the file's home-relative path). If the branch being landed did not change that file, the finding is
the main branch's own. `land` prints it and goes on. The finding stays gating for resolution. If a convention of the engine does not
fit a healthy repo, file a work-order that teaches the canary the shape.

**`unrouted-dispatch` (advisory).** Counts the `Agent` dispatches of the last 7 days that set no `model` or no `effort`. A `fork`
is skipped, and a call the dispatch guard refused is not counted. The canary reads this repo's session logs: its own log
folder, plus sessions started in a parent or child folder. Such a session counts when its records show a `cwd` inside the repo
(the rule `harness.py audit` uses). It reports the count, the latest three (session, time, description) and the remedy. It is the backstop for a session that did
not load the repo's dispatch-guard hook, and is silent when there are none. The owner board's canary line shows the count beside the
finding total.

**`awaiting-stale` (advisory).** An open order that has landed, owes nothing and has no `accepted:`.
Landed means a `landed:` stamp, or a slice landed and every other slice landed or dropped.
The order has also waited more than 3 days for the owner's accept. Counted from the `landed:` commit date or the newest commit on its
slice files. Names the order and the days and points at the board's *Awaiting accept* list. Informational.

## The family line and the side assessor

**The family line.** The report opens with `family <id6> · session names <id6>·<role> · message only <id6>·*`. Every session of one
repo carries the same prefix, so cross-session messaging can tell the owner's repos apart. `<id6>` is the first 6 characters of the
federation id in `<home>/federation.json`. A repo without federation gets a stable id that the canary mints once into
`<home>/family.json` (`{"schema": 1, "id": "<32 hex>"}`). That file is git-tracked, so a clone and every worktree read the one id. A
linked worktree reads the main checkout's and never mints its own. The line is the one place a role reads the prefix. The first action,
and a hook that re-prints it after compaction or `/clear`, take it from the canary. No resume file or brief copies it. A launcher takes
the id from the same place: `canary.family_id(<home>)`. It returns 6 characters, or `None` when the id can be neither read nor minted
(`mint=False` only reads). The launcher names its window `<id6>·<role>`. `--json` carries the id as `family` (`id`, `id6`, `source`).

**`order-names-missing-file` (advisory).** An open order is a single file, a folder order's `order.md`, or a folder slice not
yet landed. `resolved/` is not read. The finding is raised when such an order names, in backticks, a repo path that the main branch
does not have. Only its *Proposed fix scope*, *Part-0 probe* or (slice) *Scope* is read. The main branch is `main`, else `master`, else
the current branch. One finding per order names up to three paths (`(+N more)` after). Skipped:

- a path on a line that says `new`, `add` or `create`
- the home's `evidence/` and `local-runs/`, and anything git ignores
- a glob
- a placeholder
- a bare filename that the tree has under some directory
- fenced blocks.

The finding means a cut removed or renamed a file the order still relies on. A sprint that takes the order then works against a method
that is gone. Re-read the order and revise or retire it. When git or the branch cannot be read, the check is listed as skipped
(`ledger:order-paths`), never as clean.

**`session-name-family` (advisory).** A live managed window (`<home>/managed/LOCK-*`, the process still running) whose lock
`name` does not start with `<id6>·`. A window outside the family cannot be told from another repo's when sessions message each other.
A lock with no `name` is not judged.

**Side assessor resume.** When `<home>/assessments/RESUME.md` exists, it is judged by these checks of the orchestrator RESUME:

- `resume-oversized`
- `resume-notes-over-cap` (under its `## Notes` heading)
- `resume-standing-rule`
- `resume-rules-section`
- the hygiene checks below.

Findings name the file. No file, nothing.

**RESUME hygiene (advisory, both RESUMEs).** The budgets are one table, `STARTUP_MANIFEST` in `canary.py`.

- `resume-oversized` also fires past 8000 characters. It is advisory when only the characters are over. Past 150 lines it gates as before.
- `resume-line-oversized`: a line over 400 characters.
- `resume-foreign-section`: a `##` heading outside the template's set and the named allowance. The set is `Owed`, `Serving`,
  `In flight`, `Background inventory`, `Owner board`, `Waiting on whom`, `Next`, `Notes`, `Standing rules`, `Pointers`, and the side
  assessor's `Framing`, `Goal now`, `Open asks`, `Live rulings`. The allowance is `Now`, `Critical path`.
- `resume-log-carried`: under a log/history/journal/timeline heading, a line dated before the `Refreshed:` date. With no `Refreshed:`
  date, nothing is judged.
- `resume-duplicate-line`: the same line twice. Case, spacing, list marker and table bars are ignored. Lines under 24 characters,
  comments and fences are skipped.

**The owed list (orchestrator RESUME only).** `resume-owed-shape` **gates**. In the `## Owed` section it fires on:

- a record over 400 characters
- a record holding two or more items (a `;`, a numbered or lettered list, two order ids in its id and action)
- a record without `waiting on:` or a `status:` of `doing`, `waiting` or `ready`
- a line that is neither the count line nor a record
- a count line (`Owed: N (id, id)`) that is missing or disagrees with the records.

The order ids of the `waiting on:` and `if:` fields are not judged.

`resume-owed-missing` (advisory): no `## Owed` section, the state of a RESUME written before it. The finding asks to adopt the section (`references/upgrade.md`).

`resume-stamp-skew` (advisory, orchestrator RESUME only) concerns a `Refreshed:` stamp that carries a time
(`2026-12-08T07:01:12-08:00`, where no offset reads as local time). Such a stamp more than 15 minutes from the file's mtime was written
from memory, not pasted from `compact_restore.py now`. A date-only stamp is not judged, and neither is a sprint worktree's checkout.
The Stop hook raises it once, beside `resume-stale`.

`resume-standing-rule` skips the rows of the `## Background inventory` table: a dispatched worker's model and effort are required
state, not a rule.

**`resume-trigger-met` and `resume-record-overtaken` (advisory, both RESUMEs).**

- The first: an `## Owed` record whose `if:` waits for an order to land, resolve or reach main, which the ledger shows resolved.
- The second: an owed record, or an *In flight* clause with an open word, that names a resolved order as open. A clause saying
  resolved, landed, released, merged or cut is not one.
  - It also covers such a record or clause that names an open order whose file was committed after that line last changed
    (`git blame`). No blame is a named skip.

Both checks know orders only. A version, a number or a fact gone stale is found by the read-back (`orchestrator/checkpoint.md`,
*Read it back*).

**`startup-budget` (advisory).** A file of a role's start-up manifest over its budget in characters: the core
`standing-rules.md` page and the brain index (10000 each). A RESUME is judged by `resume-oversized`. A core rules page that
`rules-page-oversized` already names is not named twice. The remedy is the consolidation pass
(`references/orchestrator/checkpoint.md`, *Start-up files*).

**`rule-review-due` (advisory).** A line of a standing-rules page with `review: YYYY-MM-DD` (also `review by`, `review date`)
earlier than today. A rule with no date is never flagged, and neither is a line tagged `cardinal`.

**Notes that live with their work (orchestrator RESUME on `## Notes (live)` only; the rule: `assets/RESUME.md.tmpl`).**
`resume-note-shape` **gates**. In that section it fires on:

- prose that is no bullet
- a note with no ending `until: [<id>] done` or `until: YYYY-MM-DD` (a memory-keeper entry with an `end:` field needs none)
- a date more than 60 days ahead
- a note over 400 characters
- a ninth note on one id or an eleventh dated one.

A `###` heading stays inside the section.

`resume-note-ended`: a note's id is not a record under `## Owed` (**gates**), or its date has passed (advisory).

On such a file:

- `resume-standing-rule` skips a note with a valid ending.
- `resume-oversized` counts neither `## Owed` nor `## Notes (live)`.
- A `resume-line-oversized` line outside those two sections that is no table row **gates**.
- `resume-notes-over-cap` and `resume-note-no-until` do not apply.

Every other RESUME, the side assessor's included, is judged as below.

**`resume-note-no-until` (advisory, both RESUMEs).** Each short-term note ends in a checkable `until`
(`- <note> — until: WO-155 lands`, a date or an event). `until: later` is not one. No *until*, no note. At every checkpoint a note is
kept, promoted or deleted, and an *until* is what lets the next checkpoint decide.

**`side-resume-reframe` (advisory).** A goal source in the side RESUME's `## Framing` section that meets one of these:

- it changed since it was framed
- it is gone
- it was framed with no fingerprint
- it is listed in `<home>/goal-sources.json` and not framed.

The Framing line shape is one bullet or table row per source. Id first, then the path (a backticked path or one
containing `/`, `#anchor` allowed) and a fingerprint `fp:<12 hex>`. The hex is the first 12 hex characters of the sha256 of the file's bytes with CRLF
read as LF (`canary.goal_fingerprint(path)`). A line with no readable path is not judged. The remedy is a first framing (the board's Read the goals again, or a
`reframe requested` line in the file), then new fingerprints.

**`side-assessor-hand-run` (advisory).** It fires when both are true:

- The repo's own notes (`RESUME.md`, `HANDOFF.md`, the repo-root `CLAUDE.md`, the brain wiki) hold a hand-run side assessor pattern.
- No live engine side-mode assessor lock exists (`<home>/managed/LOCK-*`, role `assessor`, `"mode": "side"`).

The patterns, deliberately few: the words `assessor first`, and a session named for the assessor by
hand (`--name …assessor`, `/rename …assessor`, `session named …assessor`). A line naming the engine's own scripts is skipped.
Work-orders and role briefs are not read. The remedy is the upgrade's migration step, so a repo never runs both.

## Honesty clause

**Honesty clause.** The slipped agent is the least reliable detector of its own slip.
So the monitor sits outside it (the durable anchor, the restore hook and `canary.py`, below). The
operator's glance at the first line is the backstop. The marker is a signal, not a guarantee.

## Durable anchor

**Durable anchor — closing the self-reference gap.** The marker directive lives in the skill
layer, which compaction summarizes away. So on its own it degrades in lockstep with what it
watches (a detector cannot detect its own absence). The recovery seed therefore *also* lives
in the **durable layer**. Inception writes a managed `<!-- gitos:agent-system -->` block into
the repo-root `CLAUDE.md`, which the harness re-injects into **every** context window. The block carries
the marker requirement and the trigger to re-read `SKILL.md` and run `canary.py`. Even after the
skill directive washes out, that block re-asserts the marker and points the way back. `upgrade`
refreshes it (managed-block upsert, never touching your content), and `canary.py` flags it
(`anchor-missing`, `anchor-stale`) if it goes missing or drifts. The "who watches the watcher"
recursion terminates at the **harness** (which guarantees `CLAUDE.md`), the most durable layer
reachable. It raises the water line, not to omniscience. A bloated `CLAUDE.md` loses salience
too, so the block stays short and the operator's glance remains the final backstop.

## The restore hook

A `SessionStart` hook matched on `compact|clear|resume` (`scripts/compact_restore.py`, laid by scaffold and
`upgrade`) restores state after every compaction and every `/clear`. It restores:

- the marker line
- `RESUME.md` with its freshness
- live facts (branch, worktrees, open orders)
- the standing-rules pointer
- a per-session compaction count (compaction only)
- this repo's federation heartbeat
- one line naming the owner actions open on the board (`owner board: N open owner action(s) ...`). On a `resume` that line is all it prints.

The `board` category adds the advisory `owner-action-open` for an owner action left open more than 15 minutes (order, kind, age). Fix: `board.py actions`, apply, `action-done`.

A `Stop` entry of the same hook asks once, and only after an orchestrator-marked reply, when one of these holds:

- A work-order has landed unresolved: merged, still open and with no `landed:` stamp naming a real commit. In a sprint's session any
  merged one counts. A stamped order awaits the owner's accept, and `awaiting-stale` reminds. A stamped order with
  `accepted:` waits for the orchestrator to close it. Outside a sprint's session, neither check names it.
- An implementer's notes wait for adjudication.
- An answered board card is still open, or an owner action is still open (the board's read-only `summary` and `open_owner_actions`,
  hub-routed homes by their tab). The same one line rides every `UserPromptSubmit` until the card is closed with `board.py close` and
  the action with `action-done`.
- `RESUME.md` is behind the ledger.

The hook is Claude Code only, and hooks can be switched off (`disableAllHooks`), so it is a guardrail, not a proof. Every gitos hook
runs the `py` launcher (`py -3 -I -c ...`) on Windows when it exists, else the absolute interpreter that wrote it. A hook never runs a bare
`python`, which a session whose `PATH` lost its Python entries cannot find. Scaffold and `upgrade` rewrite an older bare-`python` entry
in place, once.

## Opting out of the marker

The operator may opt out of the marker per repo. Record the opt-out. It reduces canary
coverage to state-only.
