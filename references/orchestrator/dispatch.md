# Orchestrator step: dispatch and verify

Read this before dispatching an implementer, and again when its landing comes back to verify. The standing rules an implementer
needs are in `references/roles/implementer.md`; a dispatch points to it and to the order and adds only what is specific to the
order (live processes not to touch, a budget, the pinned Option). The adjudication of its notes is in `resolve.md`.

## Dispatch, plan-first (work-loop step 3)

3. **Dispatch, plan-first.** Plan every work-order for approval before it executes. **You choose the
   topology** — a fresh window per work-order (clean budget, isolation) is the default, but you may
   batch similar/related work into one window, or pick sequence vs. parallel, to optimize context
   usage. Pin disjoint files for anything concurrent + the chosen Option; state the scope bound.
   A repo may set `"parallelism": N` (2..8) in the `orchestrator` row of `managed-defaults.json`
   (`references/managed.md`): a turn that ends with fewer than N implementers running while slices are
   `ready` (dependencies landed) is told once to dispatch them. The files being disjoint is yours to check; nothing computes it.
   A window with ultracode on is not told: it builds through workflows (`references/managed.md`, *Ultracode*), whose agents the
   dispatch guard does not see, so every agent call there names a model and effort by the same rule.
   Name the lenses that match the work-order in the dispatch brief; you match them yourself, always
   (`system_one.py lenses <home> --wo NNN` only lists the active set with each lens's domain and
   when-to-apply; it asks no model). The choice of model and effort is yours, by the standing rule in
   `references/model-optimization.md`.
   **Every implementer that edits files is dispatched into its own worktree, by default and without
   being asked:** `python ~/.claude/skills/gitos/scripts/worktree.py new NNN` makes `<parent>/<repo name>.worktrees/wo-NNN` (outside
   the repo tree) on branch `wo-NNN` from the current `HEAD` and prints the path to dispatch into. Your own state edits
   (INDEX, RESUME, brain, work-orders) stay on the main checkout, and your cwd never enters a worktree.
   **An order with two or more slices is a folder** (`references/work-order-template.md` -> *The folder form*), and a
   dispatch names a slice, not the order. Pick it with `python <SKILL_DIR>/scripts/slice.py next [WO-NNN] <home>` (the
   first `ready` slice whose `depends_on` are all `landed`), make the worktree with
   `worktree.py new NNN --slice SN` (its own worktree and branch `wo-NNN-sN`, one per slice, with the marker the edit hook reads; `reap NNN` takes them all), set the slice `in-progress`, and give the
   worker the output of `python <SKILL_DIR>/scripts/slice.py brief WO-NNN/SN <home>` as its brief: `order.md`, the
   slice, and the Durable facts of each landed dependency, each with its path, and the live directives that apply to the implementer
   (`upkeep.py directives --role implementer`; a single-file order's dispatch carries the same output, none copied by hand). A second slice is added with
   `slice.py add WO-NNN NAME <home>`, which converts a single-file order to the folder with `git mv` first; the
   canary gates a single file with more than one slice section. **Only you move a slice to `landed` or `dropped`**
   (and set its `commit`), at adjudication; the worker moves its own slice `in-progress` -> `implemented`. The edit
   hook refuses an implementer's edit to `order.md`, another slice file, `INDEX.md` and that status change; it
   does not cover Bash edits, so your merge review of the diff is the backstop (`references/disciplines.md` (g)).
   The built-in `isolation: "worktree"` is the alternative only for a repo whose settings set
   `worktree.baseRef: "head"`: its default base is the remote's default branch, which lacks the
   unpushed commits a locally authored work-order sits on. Two worktrees may touch the same file; the
   overlap surfaces at merge, so plan the merge order up front and resolve append-only conflicts (a
   gate list, a changelog) by keeping both sides. Parallel dispatch into ONE checkout keeps the
   disjoint-files rule: different sections of one file is not safe.
   A repo that dispatches its own way declares it in an optional `<home>/worktrees.json` (`root`, `roots`,
   `branches`, `integration`, `archive`, every key optional): worktrees matching `roots` or `branches` are
   managed like `wo-NNN` ones (detached checkouts too), work merged into an `integration` branch counts as
   merged, and `archive` directories are copied to `<home>/worktree-archive/` before a reap (list result
   folders only, never build output). A reap also
   unlinks any junction, and any symlink git does not track, inside the worktree that points outside it, so it never deletes through one.
   → *Dispatch + verify.*
   *Gate:* no edit begins until the plan is approved and the scope bound is stated; **anything
   concurrent in one checkout touches disjoint files.**

## Assessor first

When a side assessor is live (`python <SKILL_DIR>/scripts/side_assessor.py find <home>` prints its session name), these go to
it **before** the owner: a sprint-tab decision, a plan sign-off for an order that needs one, steering a sprint's plan, and any
call you doubt. Log the ask with `side_ask.py add`, message it (`references/roles/assessor.md` -> *Side mode*, shapes in
`scripts/side_assessor.py`), keep working, and act on the ruling only after `side_assessor.py verify-ruling` says `OK` and
you have written its id, decision and Bounds (not the whole ruling) into the order or slice it governs (record before
acting). `OWNER`, `REFUSED`, no live assessor or an undelivered message becomes a card for the owner. **Decisions-tab
(project-wide) decisions stay the owner's**: the assessor may only advise on them. <!-- rule:assessor-first-owner-decisions -->

A ruled sprint-tab decision is posted as a settled card, not an open one: `board.py add-decision ... --tab sprint --settled-by
side-assessor --asked-by NAME --ruling RL-ID`, then `close`. The owner overrides it with a sprint-tab note that names the ruling;
read the notes and treat the note as the answer.

**Name the family in every dispatch brief.** Implementers run no canary, so the brief carries the family prefix
(`<id6>·<role>`, from the canary's first line) for any session name or message the worker makes.

## Verify the landing (work-loop step 4)

4. **Verify the landing — accept or revise.** On return, read the diff yourself (`git diff` / grep /
   targeted reads; the worker's report is a claim, not evidence). Run the order's `## Acceptance` or `## Verification`
   lines yourself against the branch (through git, a scratch checkout, or the worktree's path as an argument; your cwd
   still never enters the worktree) and set each against the worker's report of it; a line you cannot run goes to the
   operator as unchecked. When you have read it, record the verdict with the head you read, `flow.py read <home> WO-NNN[/SN]
   clean|sent-back --head <sha>`: `clean` is what makes it ready, and a later commit voids it (`references/flow.md`).
   Then hand the landing to the operator. If the operator wants changes, **write them into the
   WO's `## Revisions` section** (scoped, the way you author Proposed fix scope) and **re-dispatch** the implementer to
   that one WO — repeat until the operator is satisfied; only then resolve it. A genuinely *new* direction is a
   follow-up work-order, not a revision. → *Dispatch + verify.*
   Your own verify run of the tests follows the same rule: no `tail`, `head` or other filter on it, save a noisy runner's
   output to a file and search it for failures, and read the exit code.
   `system_one.py scope <home> NNN` lists `forbidden` and `outside-scope` files by rule (always; no
   model); it never substitutes for reading every hunk.
   *Gate:* you do **not** proceed on the worker's word (an unread diff is not a verified one), and you
   do **not** resolve a WO the operator hasn't accepted.
   - **No third time as it stands.** An order sent back twice for the same defect is not dispatched again unchanged: write in `## Revisions` what
     recurred and change something first (the scope, the worker's tier or backend, a split of the order, or a diagnostic pass). A local-model run
     that stalls twice goes to a Claude implementer. <!-- rule:orchestrator-two-failures -->

## Dispatch + verify

When you delegate implementation to agents:

- **When model optimization is enabled**, follow `references/model-optimization.md` before each dispatch. **You outrank
  every worker.** Note the requested and effective model and effort in the order; unknown stays unknown.
- Each agent reads its work-order **in full** before coding.
- **State the scope bound at dispatch.** An implementer edits what its work-order's Proposed fix scope
  specifies and **fixes what it finds within that scope**, listing it under Deviations; it defers only what is
  out of scope, with the reason. An unlisted out-of-scope edit in the landing is a **defect** (revert it; execute
  the change yourself from the implementer's *proposed* notes). Full role + boundary: `references/roles/implementer.md`. A rule you add to a brief or the
  brain names what enforces it (`references/disciplines.md` (n) a-rule-needs-a-mechanism).
- **Match the model to the part of the job.** Security- or consent-critical code (a gate, a permission or consent
  path, anything that decides what may run or be sent) goes to the stronger model, because a defect there is silent
  and costs more than the run; wiring, docs and moving tests go to the cheaper one; a mechanical pass (renaming,
  regenerating, a find-and-replace across files) goes to the cheapest. Split one order across tiers rather than
  running all of it on the strongest (the ceiling in `references/model-optimization.md` still binds when it is enabled).
- **A revision of a large-history agent starts a fresh agent.** When the agent that landed an order has a large
  history and the revision is small, brief a new agent on the order, its Revisions section and the diff instead of
  resuming the old one: the old history is re-read at every turn and the revision pays for it, while the order and
  the diff already hold everything the revision needs.
- **Background work has a time limit and an end.** Tell each implementer to run commands in the foreground with a
  time limit, not to stop and wait on background work of its own, and to hand back once at the end. A background
  command it does start gets a time limit and a known log, and it stops it before handing back.
- **Dispatch a worker through its definition, so it carries a turn cap.** Dispatch an implementer with
  `subagent_type: gitos-implementer`, the definition `scaffold.py` lays into
  `<repo>/.claude/agents/`. It holds only `maxTurns`; the soft budget (hand back near it, notes written) is in its body,
  so the brief does not restate either number. Model and effort come from the dispatch: name the pair the order's tier
  maps to (the tier mapping when optimization is on) on the call, as the dispatch guard requires; the definition adds
  only the cap. Agent definitions load at session start, so a definition laid mid-session is not dispatchable until a
  new window. A worker stopped at the cap returns no report, so treat a worker result that says it hit
  its turn limit as a handed-back slice, not a failure: its worktree and the order's notes are intact. Continue with a
  fresh worker briefed on the order, its notes and `git diff` of the worktree (the revision rule above), and review the
  diff as you would any landing. A repo whose `.claude/agents/` lacks the definitions dispatches as before, uncapped; the
  canary says so only for a definition that lost its `maxTurns`.
- **Require the notes-back.** Tell each implementer to fill the work-order's **Implementer
  notes** section on completion (deviations / surprises / durable facts / process notes /
  follow-ups). It is the feedback channel, not optional — without it the orchestrator and
  the brain never learn from the work.
- **Independent review** before the landing is accepted and merged, sprints included, when the diff touches a permission
  or consent path, or code that ends processes or deletes files: a fresh read-only agent gets the order and the diff,
  not the worker's notes or report (a positive result gets (k) attack-your-own-win).
- After a second independent read of one change, fix what is in scope and prove it by test; order a third only for wrong
  behaviour, a safety problem or a failed acceptance line.
- **Size the checks to the order's own risk.** An order gets the checks its own risk calls for and no more: acceptance
  lines that test the change, the check areas that hold the touched files, and a review where the two rules above ask for
  one. The stakes of the repo and a wish for completeness add none. The order's Acceptance names them when it is written,
  and you run those lines at the verify step.
- **One area per consumer.** When a touched script is also run another way (a copy laid into a home, a page or tool that
  imports it), the Acceptance names one check area for each such consumer.
- **See where the spend went** (orchestrator window versus workers, by model, before and after a change) with
  `python scripts/cost_report.py --repo <path>` (read-only; dollars approximate, shares reliable).
- **Audit where tokens go, only when the operator asks.** Nothing runs this on a schedule or at a checkpoint. Run
  `cost_report.py`, and `ccusage daily` or `ccusage blocks --active` as well when
  `python scripts/cost_report.py ccusage status` prints `installed`. Read the costliest workers, the opus share and
  the dispatch pairs, then answer in one block: what is using the tokens, and what to change (a smaller slice, a
  fresh worker instead of a resume, a lower tier), each proposed as an order. With ccusage declined or absent,
  `cost_report.py` alone is the audit. The offer round asks about ccusage once per machine and installs it
  (`npm i -g ccusage`) only after the operator says yes.

## Local model dispatch

Only when `~/.claude/gitos-local.json` exists and is enabled (`references/local-model.md`); otherwise skip this section. An order goes
local when local is enabled for the repo AND (the operator said "local" for it OR `<home>/local.json` mode is `default-local`) AND its
tier is at or below the `max_tier` of any endpoint. A deeper order never goes local: say so in one line and dispatch normally. Marker:
`[gitos · orchestrator · WO-007 dispatch · light: local]`. Launch it as a tracked background command, not an Agent call:
`python <SKILL_DIR>/scripts/local_dispatch.py dispatch WO-NNN[/SN] <home> --tier <tier>` (a slice needs its `/SN`). It opens the run in a
window the operator can watch and returns once the session has started; follow it with `status`. `--headless` (with `--detach` to return
at once) is the unattended form, for when no one is at the machine.
Exit 3 (server down): one line and the offer of a normal dispatch, never a silent fallback. Verify the landing as for any other.

## Optional model optimization

**Optional model optimization.** Before the first dispatch, inspect
`<home>/model-optimization.json` only if present. Absent/disabled → no optimization
helper, discovery, reporting, or learning. Enabled → initialize/resume its explicit
session identity and observed model/effort baseline per
`references/model-optimization.md` (read your own effort first: `observe` or
`echo $CLAUDE_EFFORT`; ask the operator only as a fallback), then use that policy for dispatch and normal closeout. Malformed state
does not enable routing; surface the configuration error without replacing it.
