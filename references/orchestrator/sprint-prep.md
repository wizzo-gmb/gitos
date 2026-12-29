# Orchestrator step: preparing orders for a sprint

Read this when the operator asks to prepare orders for a sprint ("prepare for sprint", "prepare WOs for sprint", "let's run a
sprint"). You are the normal interactive orchestrator and the operator is in the window. This is **not** sprint mode (the
unattended session reads `orchestrator/sprint.md`). The result is a set of orders marked `sprint: ready`. When the
operator asked for the sprint, the result also includes the sprint, launched by you in a visible PowerShell window. A
sprint that has no `--orders` list never takes an unmarked order.

1. **Settle what is in flight first.** Read RESUME and `python <SKILL_DIR>/scripts/worktree.py status`. No unfolded
   sprint state is left: `<home>/sprint/STATE.md` was folded into RESUME at first action and moved to `sprint/archive/` (a
   sprint is refused while it exists). Every running or abandoned worker, unmerged worktree branch and integration branch
   is landed, parked, or left with an exact reattach line in RESUME. So an unattended sprint never has to guess. Ask
   about anything that needs the operator in chat. Before anything is marked ready, fix these and remove the note:
   - a `Sprint refused` or guard note carried in from STATE.md
   - a canary finding `sprint-mark-unknown` or `worktree-layout-unparseable`.

   For either one, fix the named file or the order's `sprint:` value.
2. **Write down what is operator-only.** Criterion 5 relies on this repo's own standing rules naming what must never run
   unattended. Ask the operator one question, once. Does anything in this repo, beyond the generic list in `sprint.md`
   (*What changes*), have to stay operator-only? An example is actions touching external systems or real data. Record the
   answer in the repo's `standing-rules` brain page (`authoring.md`) before you mark any order ready. When a page already
   answers it, read it back to the operator, who changes only what is wrong. If this repo has its own "is it safe to
   run unattended right now" check, that check belongs in `<home>/sprint-guard.json`
   (`{"command": ["argv", ...], "timeout_s": N}`, `references/sprint.md`). The driver runs it before every launch and
   after every close, and only exit 0 lets the sprint go on. The engine ships none and names no venue, and what it checks
   is the repo's to define. A repo whose work has outside effects also sets `busy_max_s` and `settle_s` in that file. Its
   own tooling then writes `<home>/sprint/BUSY` around each such action (`references/sprint.md`).
3. **Check every open order** against the six criteria in `orchestrator/sprint.md`, *Which orders a sprint takes*.
   Refer to them, do not restate them. Read the order, its Part-0 and notes, and its board cards (`board.py list --open`). For
   a folder order read its slices too (`slice.py next WO-N <home>` names what is dispatchable and what waits on what). The
   sprint dispatches slices, so an order is only as ready as its slices.
   After a cut that removes or renames files, re-read first the open orders the canary names (`order-names-missing-file`):
   they point at a method that is gone.
4. **Offer the fix for an order that fails a criterion you can fix.** The fixes you can offer:
   - dispatch its Part-0 probe
   - ask the operator in chat to pin an Option or to answer a pending decision
   - or propose splitting the operator-only part into its own order (an order is created only with the operator's
     confirmation, as always).

   An order nobody fixes stays unmarked.
5. **Mark.** Mark a folder order only when at least one of its slices is `ready` with every dependency landed. First write any slice still `proposed`, or whose Scope or Verification still reads "(to be
   written)". Set it `ready` (an order is never marked to be written later). Else the order stays unmarked. The launch refuses a listed
   folder order with no such slice, and skips a marked one. With the operator's agreement set `sprint: ready` in the front
   matter of each order that passes. Set `sprint: no` where the operator says an order never runs in a sprint. Record each
   mark, `ready` or `no`, in the ledger in the same turn and commit by explicit path. Remove `sprint: ready` from an order whose state later
   makes it ineligible (a new decision card, a wait, new scope). A mark records that this check was done and the operator
   agreed. The sprint still re-checks every candidate when it takes it.
5a. **Report the side assessor.** Say whether one is live (`python <SKILL_DIR>/scripts/side_assessor.py find <home>`). A
   sprint without one raises its decisions as cards for the owner. Nothing here starts it, and a sprint launch does not
   either, except the board's opt-in auto-start setting.
6. **Launch.** End with one line per open order, `WO-N ready` or `WO-N excluded: <why>`. When the operator asked for a
   sprint in this window, launch it yourself, from the repo root, with the `--window` form:
   `python <SKILL_DIR>/scripts/gitos-sprint.py --window [--orders 253,254] --max-rotations <n>`. The driver runs every
   check here first, so a refusal comes back to you. Report it. Then fix it like any other. Do not hand it over. On success
   the driver opens a visible PowerShell window with Claude's install folder on its PATH. The driver prints one line
   naming the window and the sprint id: report that line. Do not hand the command to the operator. Launch only when the operator asked
   for a sprint in this window, never on your own initiative. In a managed window whose repo sets `"delegate": "sprint"`
   (`references/managed.md`), the operator's confirmation of an order is that ask. There you launch a named sprint
   (`--id`, `--orders`) for it instead of building it yourself, unless ultracode is on. An ultracode window builds through
   workflows and starts no sprint (`references/managed.md`, *Ultracode*). Without `--orders` the sprint takes exactly the
   orders marked ready that have something to dispatch. It prints `sprint: skipped WO-N: <why>` for one that has not, and
   refuses when none is left. The repo root itself must be trusted, or the script refuses. To trust it, open Claude Code once in it and accept the trust
   dialog (a trusted parent folder is not enough). Pass no `--model` or `--effort`. The driver then
   takes the `sprint` row of `managed-defaults.json`, else the built-in. Pass one only when the operator named a model or
   effort for this launch. Then pass only a pair that leaves the lead a lower worker pair (haiku at low is refused). A
   sprint commits and merges locally and never pushes. The push stays the operator's.

   **Watch for the stop.** A launched sprint ends without telling you. So arm one watch in the background, with Bash and
   `run_in_background`. The watch ends when a sprint stops, and so wakes you:
   `python <SKILL_DIR>/scripts/sprint_log.py wait-stop --all-live --timeout 7200` (run it from the repo root).
   - `--all-live` watches every live sprint and re-reads them each loop, so a sprint you launch after arming it is watched
     too.
   - `--id a --id b` instead names the sprints (no `--id` and no `--all-live`: the exclusive sprint).

   The watch reads each log's current run only (after its last `start`), so an earlier run's stop does not end it.
   `--since now` (or a past ISO time) hides records stamped before the call. A time later than now is refused (exit 1),
   because every stop would then be ignored. The watch reads only. It exits 0 and prints one line,
   `<sprint> <time> stop|error <order> <reason>`, in either case:
   - a watched sprint logs a `stop` or `error`
   - with `--all-live`, a sprint it saw live has lost its driver without an end record (an `error` line, reason
     `dead: the driver is gone and wrote no end record`).

   Exit 3 means the timeout passed with every sprint still running, so arm it again. On the line, read that sprint's
   `STATE.md` and act:
   - fix a stop you can fix (a stale mark, a refused order, a guard)
   - once its stop is fixed or answered, start a named sprint that stopped again, in one step, with
     `python <SKILL_DIR>/scripts/gitos-sprint.py --resume <id> --orders ...`
   - fold a finished sprint into RESUME at your next first action
   - tell the operator in chat, with the reason, anything that needs them.

**Several sprints at once.** To run more than one, split the ready orders into disjoint sets (no order in two sets). Then
start each set yourself with its own call, one window per sprint. A few seconds apart is advice, and the engine does
not depend on it. The call is `gitos-sprint.py --window --id <name> --orders <set>` (`<name>` is `[a-z0-9-]{1,32}`,
and `--orders` is required). Each named sprint works in its own worktree and branch, `sprint-<name>`, and lands on
the main branch one at a time through `worktree.py land`. The main checkout must be clean and on the main branch for a
land to go through. A sprint started without `--id` is the exclusive sprint: it runs alone, and no named sprint starts
while it runs.

If this repo's gate is more than the canary, put it in `<home>/sprint-gate.json`
(`{"command": ["argv", ...], "timeout_s": N}`). `land` runs it in the sprint worktree before every land. Once the repo's
full run is past about 10 minutes, this gate is the fast scoped command. The full run then goes on its cadence outside
it (`references/checks.md`). The gate is read from the main branch only, and a sprint's own copy of the file is ignored.
A repo that serialises its lands through its own queue declares it there too, `"land_via": ["argv", ...]`. That is a
command that ends in `worktree.py land`, and `"command"` is then optional. The sprint's start prompt names it and tells the
session never to run `worktree.py land` itself. The `worktree.py land` ending is the wrapper convention. A repo whose
lands are slow or often refused may hand the land over entirely. It does so with `land_via` naming its own lander, plus
a `command` that always refuses. Then a direct `worktree.py land` cannot run (`references/landing.md`).

Your own merges while sprints run take the same lock: `worktree.py lock acquire`, merge and gate,
then `lock release`. The lock belongs to your Claude session. On Windows a session hosted by `node.exe` is not
recognised. So pass `--pid` of a process that lives through the merge (it fails closed without one).
