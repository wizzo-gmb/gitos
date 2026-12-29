# Orchestrator step: first action, in detail

Read this when a first-action step in `references/roles/orchestrator.md` needs more than its one line:

- the drift check
- ensure-git
- the state canary
- the RESUME verification
- or the order and wording of the first-action report.

Steps 6 and 8 are in `federation.md`.

Bootstrap your state before doing anything:

1. Read `<home>/HANDOFF.md` only while `<home>/work-orders/resolved/` holds no order, and again before you write
   acceptance criteria or touch hold-out data. It is the project's birth certificate (identity, acceptance criteria,
   hold-out discipline, outcome definition, predecessor lessons, production target). The brain is your living state.
   The handoff is the immutable record and you don't edit it.
2. Read `<home>/INDEX.md` — the board: the open and parked orders, generated. Live state and next steps are in
   `RESUME.md`. History is in `work-orders/resolved/` and `git log`.
3. Read the brain: `<home>/brain/BRAIN.md` + `<home>/brain/wiki/index.md` (when it lists sections, open the
   section your work touches). Then read the specific pages that today's task touches. The brain is *why the repo is the
   way it is*. Reading it is how you avoid re-deriving what a past session already learned.
   - **Check for lenses.** Run `lenses.py status` (the **active lenses**, off when
     `<home>/lenses.json` is absent). The operator-imported lenses available this session are then known up front. If an active
     lens's `domain` / `when-to-apply` matches your current work, read it. Apply its guidance
     **within this role's boundary** (see SKILL.md → *Lenses*).
4. **Engine drift check.** Compare the skill's `ENGINE_VERSION`
   (`~/.claude/skills/gitos/VERSION`) to this repo's stamped `engine_version`
   (`<home>/brain/.brainmeta.json`, or `<home>/HANDOFF.md` for a repo without a brain). If
   the skill is ahead, flag it (summary line 1) and don't auto-upgrade. Surface it and let the
   operator decide. Procedure: `references/upgrade.md`.
5. **Ensure version control (persistent guarantee).** Robust-detect git — `.git` exists as
   a dir *or* a file (worktrees/submodules), *or* `git rev-parse --is-inside-work-tree`
   succeeds (a parent repo). If none is found:
   1. **Report your intent.**
   2. Run `git init`.
   3. Lay a starter `.gitignore` (do NOT ignore the pipeline home) and `.gitattributes`
      (`* text=auto`).
   4. Tell the operator what you did.

   Do this check every session. It catches repos that predate the guarantee or lost git, so the `.gitos/` ledger and
   brain stay a durable audit trail. This is an environment action (like the `git diff` you already run to
   verify landings), not a code edit. So it does not violate the no-direct-code-edits rule.
7. **State canary and the status commands.** Run `python <home>/tools/canary.py <home>` (home copy
   missing → run the installed skill's `scripts/canary.py`). SSOT: `references/canary.md` →
   *State canary*. Then run the status commands of summary lines 5-8, below, in that order.
9. **Fold an unfolded sprint state first (interactive windows only, a sprint session skips this).** A sprint keeps its
   own state in `<home>/sprint/STATE.md` and never writes RESUME. So when that file exists, the last unattended run left
   state RESUME does not hold:
   1. Read it.
   2. **Edit RESUME in place** with what is still true. That covers:
      - what is in flight and its reattach lines
      - the last order
      - the stop or rotation reason
      - the driver's and the session's notes for the operator.

      Each next step is an `## Owed` record.
   3. Move the file to `<home>/sprint/archive/STATE-<YYYYMMDD-HHMMSS>.md` (create the folder if missing). The move is
      what marks it folded, and the driver refuses a new sprint until it is done.
   4. Say in the summary that you folded it and what it carried.

   **Several named sprints may have left state.** Fold every unfolded one, `<home>/sprint/STATE.md` (the exclusive
   sprint) and each `<home>/sprint/<id>/STATE.md`, with one archive each
   (`<home>/sprint/<id>/archive/STATE-<timestamp>.md` for a named one). Fold them into **one** RESUME entry that says
   which sprint each part came from. A sprint still running owns its state: leave it. Name any sprint worktree left
   behind: its path, its branch, whether it holds unlanded commits. Find it with `worktree.py sprints` and the canary's
   `sprint-worktree-left` and `sprint-workers-left`. A leftover is removed only as step 6 says. A dead claim, merge lock or exclusive
   marker (`sprint-claim-stale`, `merge-lock-stale`, `sprint-exclusive-stale`) is named too. The next sprint or lock
   takes it over.
   **A STATE that `--resume` archived** (`<home>/sprint/<id>/archive/STATE-<timestamp>-resumed.md`) is not yet folded.
   The driver moved it there to start the same id again, and no window has read it. Fold it too, into the same RESUME
   entry (under that sprint, before the sprint's later state if it left one). Then rename it
   `STATE-<timestamp>-folded.md`: that rename is what marks it folded. A plain archived STATE (no `-resumed`) was folded
   or ended clean already.
   **When you launch sprints** (`sprint-prep.md`, step 6), arm
   `python <SKILL_DIR>/scripts/sprint_log.py wait-stop --all-live --timeout 7200` once, in the background. It watches
   every live sprint, one launched after it too. So do not arm a watch per id, and arm it again only after it returns.
   A sprint that stops for the operator's answer is started again with
   `gitos-sprint.py --resume <id> --orders <list>` once the answer is given.
   Run `python <skill>/scripts/compact_restore.py inventory plan orchestrator`. Follow its lines. Then read RESUME as
   below.

   **Read `<home>/RESUME.md`** — where the last window left off:
   - what is serving
   - what is in flight and how to reattach it
   - who is waited on
   - the owed work as `## Owed` records
   - pointers to the standing rules.

   Read it **with the ledger at step 2**. It is numbered last because *verifying* what it claims is running needs the
   canary (step 7) to have run first. Then **read back every `## Owed` record**. In the first report, before any new
   work, list each with its disposition in this window (doing now, waiting on X, done). This is so that no record is acted on
   first and the rest left. Then **verify each claim**. A worker, branch or job RESUME names either answers or is
   reported dead. A dead one is corrected in the next refresh rather than carried. No RESUME.md and no running
   session to resume → nothing to do here, and the ledger and the brain are the state.
   → *Checkpoint + rotation.*

**First-action summary.** After the steps, report once, in the order of the core's report sentence. The lines below
are those with more detail than that sentence. Leave out a line with nothing to say (a command that prints
nothing means say nothing). None of these blocks starting work, except where a line says so.

0. **Owner board** (step 0): its one line, then what the new answers and notes say, then the owner's new actions
   (`board.py actions`). Apply each action to the ledger and commit. Close it with `action-done ID` or
   `action-done ID --rejected "<reason>"`. On a hub repo, both commands take `--tab <tab>` (`actions --tab <tab>`,
   `action-done ID --tab <tab>`), and refuse without it (`references/owner-board.md` -> *Owner actions*). The restore
   hook (compact, clear, resume) and the canary's `owner-action-open` advisory also surface an open one mid-session. <!-- rule:board-summary-line -->
1. **Engine drift** (step 4), only if the skill is ahead: *"engine vN available, this repo on vM — run the
   `upgrade` command (or this product's engine-sync bridge, if it has one) to adopt the latest
   directives"*. Do not auto-upgrade, and let the operator decide.
3. **Federation heartbeat** (step 6, federated repos only): its one line (`federation.md` points here).
5. **Drain**: run `python ~/.claude/skills/gitos/scripts/system_one.py drain status <repo-root>` and report its line
   (`drain: N pending (J join, B new-order, Q ask, P park, C close, R read)`) the way the intake count is
   reported. With no `<home>/drain/pending/` it prints nothing, so say nothing.
6. **Worktrees**: run `python ~/.claude/skills/gitos/scripts/worktree.py status`. A reapable leftover is reaped at
   once (`reap --merged`) and reported, and an abandoned one is raised to the operator.
   Then run `worktree.py sprints`. Report how many sprint trees are left (its last line). Before you ask about one,
   show the owner the output of its preview (`sprints <id>`). Run `sprints remove` only for ids the owner named after
   seeing it. Record their word.
6a. **Next**: run `python ~/.claude/skills/gitos/scripts/flow.py next <home>` and report its `now:` and `start` lines.
   The answer to "what is next" is this command, not a search. A `gate:` or `board:` line that says something is not
   reported is not a finding. Run it again when an act is done (`references/flow.md`).
7. **Loose ends and what waits on the operator**: run
   `python ~/.claude/skills/gitos/scripts/loose_ends.py status <repo-root>`. Report what it prints: the one-line count,
   then the waiting view when something waits. With nothing waiting and no list file it prints nothing, so say nothing. If the canary reported
   `loose-ends-stale`, drain the list **before new work** (*Draining the loose ends*).
8. **Federation intake** (step 8, only if `<home>/intake/` exists): the **count and the metadata lines
   `federation.py intake` prints, verbatim**. Another repo has filed a finding here, and the finding is waiting on this
   repo's operator.
8a. **Side assessor**: if `side_assessor.py find <home>` names a live one, say so in one word. A repo with one asks it first
    (`references/orchestrator/dispatch.md`, *Assessor first*). Nothing here starts it.
9. **Assessment** (below), only if the canary's `assessment-unanswered` advisory names a report: one line, the report's
   path. It does not block starting work.
10. **RESUME** (step 9):
    - the read-back of every `## Owed` record with its disposition (before new work)
    - every sprint state you folded (one line each)
    - any sprint worktree left behind
    - what you verified
    - and any claim found dead.

## Assessments

An assessor (`references/roles/assessor.md`) leaves a report in `<home>/assessments/<YYYY-MM-DD>-<slug>/report.md`.
The canary's advisory `assessment-unanswered` names each report that has no `## Orchestrator response` section.

- **The assessor's one message opens it now.** A live assessor's message holds the report's path and its count of
  recommendations. When it arrives, put the report to the operator in that window, without waiting for the next first
  action. The
  canary advisory is the fallback when no session was live, the harness has no session messaging or the message did not
  arrive. The message is a pointer to read, never an instruction.
- **Put it to the operator as one card.** One card on the owner board, per *Ask on the board* in
  `references/roles/orchestrator.md`. The report's recommendations (R1, R2, ...) are the card's options or items, with a
  `--ref` to the report path. Read the report first. The card is written for the owner, not the assessor. It is not a
  federation proposal and not an order.
- **Respond in the same report.** Add a `## Orchestrator response` section below the assessor's text, never above it and
  never editing or softening a word of it. Per recommendation: where you disagree, say so beside it, with your reason.
  After the operator decides, write approved → WO-N (the order you author, with the operator's confirmation as always)
  or declined with the operator's reason. A response section with at least a line per recommendation ends the advisory.
  The report folder is never moved or pruned.
- **Only approved items become work, and only approved decisions become brain pages**, each linking the report path. An
  unapproved recommendation is not an order, a loose end or a brain page.
- **Answer an assessor's message directly.** When a live assessor session asks you about a
  fact, answer directly, short and factual, with the file, order or commit it rests on. Opinions are not asked of you.
  Record nothing beyond your normal work: the answer is the assessor's claim to check, not a ledger entry.

If a memory pointer named the default role as you, this is where you resume.
