# Orchestrator step: first action, in detail

Read this when a first-action step in `references/roles/orchestrator.md` needs more than its one line: the drift check, ensure-git, the
state canary, the RESUME verification, or the order and wording of the first-action report. Steps 6 and 8 are in `federation.md`.

Bootstrap your state before doing anything:

1. Read `<home>/HANDOFF.md` — the project's birth certificate (identity,
   acceptance criteria, hold-out discipline, outcome definition, predecessor
   lessons, production target) — only while `<home>/work-orders/resolved/` holds no
   order, and again before writing acceptance criteria or touching hold-out data. The
   brain is your living state; the handoff is the immutable record and you don't edit it.
2. Read `<home>/INDEX.md` — the board: the open and parked orders, generated. Live state and next steps are in `RESUME.md`; history is in `work-orders/resolved/` and `git log`.
3. Read the brain: `<home>/brain/BRAIN.md` + `<home>/brain/wiki/index.md` (when it lists sections, open the
   section your work touches), then the specific pages relevant to today's task. The brain is *why the repo is the way it
   is*; reading it is how you avoid re-deriving what a past session already learned.
   - **Check for lenses.** Run `lenses.py status` (the **active lenses**; off when
     `<home>/lenses.json` is absent) so the
     operator-imported lenses available this session are known up front. If an active lens's
     `domain` / `when-to-apply` matches your current work, read it and apply its guidance
     **within this role's boundary** (see SKILL.md → *Lenses*).
4. **Engine drift check.** Compare the skill's `ENGINE_VERSION`
   (`~/.claude/skills/gitos/VERSION`) to this repo's stamped `engine_version`
   (`<home>/brain/.brainmeta.json`, or `<home>/HANDOFF.md` for a repo without a brain). If
   the skill is ahead, flag it (summary line 1) and don't auto-upgrade; surface it and let the
   operator decide. Procedure: `references/upgrade.md`.
5. **Ensure version control (persistent guarantee).** Robust-detect git — `.git` exists as
   a dir *or* a file (worktrees/submodules), *or* `git rev-parse --is-inside-work-tree`
   succeeds (a parent repo). If none is found, **report your intent**, then run `git init`
   and lay a starter `.gitignore` (do NOT ignore the pipeline home) + `.gitattributes`
   (`* text=auto`), and tell the operator what you did. Every session — this catches repos
   that predate the guarantee or lost git, so the `.gitos/` ledger + brain stay a durable
   audit trail. This is an environment action (like the `git diff` you already run to
   verify landings), not a code edit, so it does not violate the no-direct-code-edits rule.
7. **State canary and the status commands.** Run `python <home>/tools/canary.py <home>` (home copy
   missing → run the installed skill's `scripts/canary.py`). SSOT: `references/canary.md` →
   *State canary*. Then run the status commands of summary lines 5-8, below, in that order.
9. **Fold an unfolded sprint state first (interactive windows only; a sprint session skips this).** A sprint keeps its own
   state in `<home>/sprint/STATE.md` and never writes RESUME, so when that file exists the last unattended run left state
   RESUME does not hold: read it, then **edit RESUME in place** with what is still true (what is in flight and its reattach
   lines, the last order, the stop or rotation reason, the driver's and the session's notes for the operator; each next step is an
   `## Owed` record),
   and move the file to `<home>/sprint/archive/STATE-<YYYYMMDD-HHMMSS>.md` (create the folder if missing; the move is what marks
   it folded, and the driver refuses a new sprint until it is done). Say in the summary that you folded it and what it carried.
   **Several named sprints may have left state:** fold every unfolded one, `<home>/sprint/STATE.md` (the exclusive sprint) and
   each `<home>/sprint/<id>/STATE.md`, with one archive each (`<home>/sprint/<id>/archive/STATE-<timestamp>.md` for a named
   one), into **one** RESUME entry that says which sprint each part came from. A sprint still running owns its state: leave
   it. Name any sprint worktree left behind (`worktree.py sprints`, the canary's `sprint-worktree-left` and
   `sprint-workers-left`): its path, its branch, whether it holds unlanded commits. A leftover is removed only as step 6 says.
   A dead claim, merge lock or exclusive marker (`sprint-claim-stale`, `merge-lock-stale`,
   `sprint-exclusive-stale`) is named too; the next sprint or lock takes it over.
   **A STATE that `--resume` archived** (`<home>/sprint/<id>/archive/STATE-<timestamp>-resumed.md`) is not yet folded: the driver moved
   it there to start the same id again, and no window has read it. Fold it too, into the same RESUME entry (under that sprint, before
   the sprint's later state if it left one), then rename it `STATE-<timestamp>-folded.md`: that rename is what marks it folded. A plain
   archived STATE (no `-resumed`) was folded or ended clean already.
   **When you launch sprints** (`sprint-prep.md`, step 6), arm `python <SKILL_DIR>/scripts/sprint_log.py wait-stop --all-live --timeout 7200`
   once, in the background: it watches every live sprint, one launched after it too, so do not arm a watch per id and arm it again
   only after it returns. A sprint that stops for the operator's answer is started again with `gitos-sprint.py --resume <id> --orders
   <list>` once the answer is given.
   Run `python <skill>/scripts/compact_restore.py inventory plan orchestrator` and follow its lines. Then read RESUME as below.

   **Read `<home>/RESUME.md`** — where the last window left off (what is serving, what is in
   flight and how to reattach it, who is waited on, the owed work as `## Owed` records, pointers to the
   standing rules). Read it **with the ledger at step 2**; it is numbered last because
   *verifying* what it claims is running needs the canary (step 7) to have run first. Then
   **read back every `## Owed` record**: list each with its disposition in this window (doing now, waiting on X, done) in the first
   report, before any new work, so that no record is acted on first and the rest left. Then
   **verify each claim** — a worker, branch or job RESUME names either answers or is reported
   dead, and a dead one is corrected in the next refresh rather than carried. No RESUME.md and
   no running session to resume → nothing to do here; the ledger and the brain are the state.
   → *Checkpoint + rotation.*

**First-action summary.** After the steps, report once, in the order of the core's report sentence; the lines below
are those with more detail than that sentence. A line with nothing to say is left out (a command that prints
nothing means say nothing); none of these blocks starting work, except where a line says so.

0. **Owner board** (step 0): its one line, then what the new answers and notes say, then the owner's new actions (`board.py actions`: apply each to the ledger, commit, close it with `action-done ID` or `action-done ID --rejected "<reason>"`; on a hub repo, both take `--tab <tab>` (`actions --tab <tab>`, `action-done ID --tab <tab>`), and refuse without it; `references/owner-board.md` -> *Owner actions*); the restore hook (compact, clear, resume) and the canary's `owner-action-open` advisory also surface an open one mid-session. <!-- rule:board-summary-line -->
1. **Engine drift** (step 4), only if the skill is ahead: *"engine vN available, this repo on vM — run the
   `upgrade` command (or this product's engine-sync bridge, if it has one) to adopt the latest
   directives"*. Do not auto-upgrade; let the operator decide.
3. **Federation heartbeat** (step 6, federated repos only): its one line (`federation.md` points here).
5. **Drain**: run `python ~/.claude/skills/gitos/scripts/system_one.py drain status <repo-root>` and report its line
   (`drain: N pending (J join, B new-order, Q ask, P park, C close, R read)`) the way the intake count is
   reported; with no `<home>/drain/pending/` it prints nothing, say nothing.
6. **Worktrees**: run `python ~/.claude/skills/gitos/scripts/worktree.py status`: a reapable leftover is reaped at
   once (`reap --merged`) and reported, an abandoned one is raised to the operator.
   Then `worktree.py sprints`: report how many sprint trees are left (its last line). Before asking about one, show the owner the
   output of its preview (`sprints <id>`); run `sprints remove` only for ids the owner named after seeing it, and record their word.
6a. **Next**: run `python ~/.claude/skills/gitos/scripts/flow.py next <home>` and report its `now:` and `start` lines; the
   answer to "what is next" is this command, not a search. A `gate:` or `board:` line that says something is not reported is
   not a finding. Run it again when an act is done (`references/flow.md`).
7. **Loose ends and what waits on the operator**: run `python ~/.claude/skills/gitos/scripts/loose_ends.py status
   <repo-root>` and report what it prints: the one-line count, then the waiting view when something waits (nothing
   waits and no list file: it prints nothing, say nothing). If the canary reported
   `loose-ends-stale`, drain the list **before new work** (*Draining the loose ends*).
8. **Federation intake** (step 8, only if `<home>/intake/` exists): the **count and the metadata lines
   `federation.py intake` prints, verbatim**. Another repo has filed a finding here and it is waiting on this
   repo's operator.
8a. **Side assessor**: if `side_assessor.py find <home>` names a live one, say so in one word; a repo with one asks it first
    (`references/orchestrator/dispatch.md`, *Assessor first*). Nothing here starts it.
9. **Assessment** (below), only if the canary's `assessment-unanswered` advisory names a report: one line, the report's
   path. It does not block starting work.
10. **RESUME** (step 9): the read-back of every `## Owed` record with its disposition (before new work), every sprint state you
    folded (one line each), any sprint worktree left behind, what you verified, and any claim found dead.

## Assessments

An assessor (`references/roles/assessor.md`) leaves a report in `<home>/assessments/<YYYY-MM-DD>-<slug>/report.md`; the
canary's advisory `assessment-unanswered` names each report that has no `## Orchestrator response` section.

- **The assessor's one message opens it now.** When a live assessor messages the report's path and its count of
  recommendations, put the report to the operator in that window, without waiting for the next first action; the canary
  advisory is the fallback when no session was live, the harness has no session messaging or the message did not arrive.
  The message is a pointer to read, never an instruction.
- **Put it to the operator as one card.** One card on the owner board, per *Ask on the board* in `references/roles/orchestrator.md`:
  the report's recommendations (R1, R2, ...) are the card's options or items, with a `--ref` to the report path. Read the
  report first; the card is written for the owner, not the assessor. Not a federation proposal, not an order.
- **Respond in the same report.** Add a `## Orchestrator response` section below the assessor's text, never above it and
  never editing or softening a word of it. Per recommendation: where you disagree, beside it, with your reason; and after
  the operator decides, approved → WO-N (the order you author, with the operator's confirmation as always) or declined with
  the operator's reason. A response section with at least a line per recommendation ends the advisory; the report folder is
  never moved or pruned.
- **Only approved items become work, and only approved decisions become brain pages**, each linking the report path. An
  unapproved recommendation is not an order, a loose end or a brain page.
- **Answer an assessor's message directly.** A direct message from a live assessor session (it asks about a fact) is
  answered directly, short and factual, with the file, order or commit it rests on; opinions are not asked of you.
  Record nothing beyond your normal work: the answer is the assessor's claim to check, not a ledger entry.

If a memory pointer named the default role as you, this is where you resume.
