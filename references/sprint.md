# Sprint mode (operator guide)

A sprint works through a repo's open work-orders in a visible Claude session while you are away. You ask the orchestrator for
one ("run a sprint on these orders"). It prepares the orders, then launches the sprint itself in a visible PowerShell window
you can watch and step into. A driver script keeps the session going and replaces it
with a fresh one under the context rule of `references/orchestrator/checkpoint.md`. The script ends the session when a
stop signal appears. The rules the orchestrator follows inside
the session are in `references/orchestrator/sprint.md`. The reasons for the design are in the repo's brain
(`wiki/decisions/sprint-mode.md`). Nothing in a repo changes until you ask for the sprint there.

## Start

Ask the orchestrator in a normal window: "run a sprint on WO-253 and WO-254". It does the preparation
(`references/orchestrator/sprint-prep.md`), then runs the driver with `--window` and reports the line the driver printed.
`--window` opens the sprint in a new visible PowerShell window. Its working directory is the repo root, and Claude's install
folder is on its PATH even when the orchestrator's own PATH lacked it. The orchestrator launches a sprint only when you
asked for one in that window. The exception is a repo that opts in with `"delegate": "sprint"` in the `orchestrator` row of
`managed-defaults.json` (`references/managed.md`). A managed orchestrator then launches a named sprint for each order you
confirmed, without asking again. It does not do that with ultracode on: that window builds through workflows and ignores
`delegate`. The sprint self-accepts its verified landings as it always does. So your acceptance is the order's confirmation
before launch plus whatever the sprint stops on. A sprint the orchestrator launches passes no model or effort flag. It runs
on the `sprint` row's pair (else the built-in) unless you named a pair for that launch.

The command is also the fallback, for example from your own terminal. The session then opens in that terminal, in the repo root:

```
python <skill>/scripts/gitos-sprint.py [REPO] [--autocompact TOKENS] [--effort LEVEL] [--model MODEL]
                                       [--add-dir DIR ...] [--max-rotations N] [--orders NUMS] [--window]
```

`REPO` is the repo root (default: the current directory, and the gitos home is found the way the router finds it).
`--window` runs every check in the calling process first (a refusal is printed there and nothing opens). Then it starts the
same command, minus the flag, in a new PowerShell window and exits 0. That window closes when the sprint exits 0 and stays
open on any other exit. Windows only for now.

The driver looks for `claude.exe` in this order:

1. on PATH,
2. on the PATH rebuilt from the registry (Machine and User),
3. in the install folders (the npm global folder under `%APPDATA%`, and `.local/bin` under `%USERPROFILE%`).

A `claude.exe` found off PATH has its folder put first on the session's PATH.

| Flag | Default | Meaning |
|---|---|---|
| `--autocompact` | `500k` | the session's auto-compact window in tokens (`500k`, `1M`, `200000`), at least 200k and not above the model's context |
| `--effort` | `medium` | `low`, `medium`, `high`, `xhigh` or `max`. `ultracode` is `xhigh` with ultracode on (`references/managed.md`, *Ultracode*) |
| `--model` | `opus` | the orchestrator's model. The default is the current Opus, which runs a 1M window natively (a 500k window needs one) |
| `--add-dir` | none | an extra directory the session may use (repeatable) |
| `--max-rotations` | `20` | rotations allowed before the sprint ends |
| `--orders` | the open orders marked `sprint: ready` | the candidate orders, as numbers (`253,254`, or `WO-253,WO-254`) |

The flags set the **orchestrator session only**. Workers keep the model and effort the orchestrator dispatches them at under
the repo's model-optimization mapping. A `sprint` row of `<home>/managed-defaults.json` (written by the board's Managed
sessions section) replaces the built-in defaults, and a flag beats both. The precedence is: flag, then
`managed-defaults.json`, then built-in. The row is read once at launch, and the log's first line names each value's source
(flag, repo setting or built-in). Permission mode is never passed: your own Claude setting applies, and the driver never
passes a permission-bypass flag.

## Several sprints at once

`--id NAME` (`[a-z0-9-]{1,32}`, with `--orders`) makes a **named sprint**. Each runs in its own window with its own `--id`
and disjoint `--orders`. The orchestrator opens one per sprint. From your own terminals, open one each:

```
python <skill>/scripts/gitos-sprint.py --id a --orders 253,254
python <skill>/scripts/gitos-sprint.py --id b --orders 260
```

Start them a few seconds apart. This is advice only, and the engine does not depend on it. When you ask for several, the
orchestrator launches each with its own `--window` call, a few seconds apart.

A window does not report back, so the orchestrator that launched the sprints watches their logs. In the background it runs
`python <skill>/scripts/sprint_log.py wait-stop [--id a --id b | --all-live] [--timeout S] [--since ISO-TIME|now]`:

- With no `--id` it watches the exclusive sprint.
- With `--all-live` it watches every live sprint, re-read each loop, so a sprint launched later is watched. If a driver is
  gone with no end record, the command ends and prints an `error` line.
- It reads only, and counts each log's current run (after its last `start`).
- It ends when a watched sprint's `log.jsonl` has a `stop` or `error` record, printing
  `<sprint> <time> <kind> <order> <reason>` (exit 0).
- It exits 3 when the timeout passes first.
- A `--since` later than now is refused (exit 1).

The orchestrator then reads the reason and fixes and relaunches, folds the STATE, or tells you
(`references/orchestrator/sprint-prep.md`, step 6).

**Starting a stopped sprint again.** A named sprint that stopped for your answer (`operator-decision` and the other stops
that ask you a question) leaves its `STATE.md` and `STOP`. A plain launch is refused while they exist. Answer what it asked. Then run this command:

```
python <skill>/scripts/gitos-sprint.py --resume NAME --orders 253,254
```

When sprint NAME is not running, the driver:

- moves both files into `<home>/sprint/NAME/archive/` (the state as `STATE-<stamp>-resumed.md`),
- starts the same id, and the first session's start prompt carries the archived state so it continues from it.

`--resume` is for a named sprint (it needs `--orders`, and `--id` may be given only with the same name). A launch without it
keeps the refusal. The next normal orchestrator window still folds the archived state into RESUME
(`references/orchestrator/first-action.md`, step 9). When a start fails before the first session (a failed guard, say), the
files stay in place and the next `--resume` finds them.

A sprint can end on something the session did not already card. Those are a failed guard, a crash, `stuck`,
`--max-rotations`, a file that went bad, or a `STOP` with another reason. It then posts one card on the board's sprint tab. The card has:

- a plain sentence first,
- the sprint id,
- the reason,
- the last log line,
- where its state and log are,
- the `--resume` command.

A card that cannot be posted is a log line. A Ctrl-C at the terminal posts none.

- **Its own state.** A named sprint keeps `STATE.md`, `log.jsonl`, `STOP`, `ROTATE`, `BUSY` and `archive/` under
  `<home>/sprint/<id>/`, and has its own Stop card (the board's *Sprints* view shows it). A card names its sprint and stops
  only that one. The session reads only its own card (`board.py answer-for <its stop-card.id> --tab sprint`), never the tab's
  other cards, and its signals are `<home>/sprint/<id>/STOP` and `ROTATE`. The stuck cap counts only that sprint's own
  orders and branches.
- **Its own worktree.** The driver makes `<repo>.worktrees/sprint-<id>` on branch `sprint-<id>` from the main branch's tip and
  starts the session there. Its workers go to `<repo>.worktrees/sprint-<id>.worktrees/`. The session gets
  `GITOS_SPRINT_ID`, `GITOS_SPRINT_PID` (the driver's pid), `GITOS_SPRINT_WORKTREE` and `GITOS_SPRINT_HOME`.
  At the end the driver removes the worktree and branch only when both are true:
  - the branch is in the main branch,
  - the tree has no changed or untracked file.

  Otherwise both stay and `STATE.md` says so. The tree also stays in these cases:
  - its HEAD is not the sprint branch,
  - another worktree or anything shaped like a repository lies inside it,
  - any of this cannot be read.

  This is the light
  clean-up. It does not read state that only hand-run git steps leave in a tree:
  - a commit only a reflog holds,
  - a file git is told not to look at,
  - a stopped operation,
  - an in-place edit with a restored time.

  For a tree someone worked in by hand,
  `worktree.py sprints <id>` is the careful path. A tree the driver leaves is removed only by name (*Leftover sprint
  worktrees*, below).
- **The main home is the meeting point.** Claims, each sprint's folder, `EXCLUSIVE`, the merge lock and the board live in the
  main checkout's home, whichever worktree a session runs in. `GITOS_SPRINT_HOME` must name a real home. The session's board
  commands and approvals use that home's board, so an answer you give on your real board is the one the sprint sees.
- **What a named session may edit.** Its Edit and Write tools are refused in the repo's other trees. Those are
  the main checkout, other worktrees, the main home outside its own `sprint/<id>/`, and other sprints' worktrees. Its own worktree, its workers' area
  and its own `sprint/<id>/` are open, and so are files outside the repo. Edits made through Bash are not guarded, so the
  check `land` makes on the main checkout is the backstop.
- **Order claims.** Each `--orders` entry is claimed in `<home>/sprint/claims/WO-NNN.json` while the driver runs. A sprint is
  refused when another live sprint holds one of its orders, or when its own `STATE.md` is unfolded. Another sprint's unfolded
  state does not block it. A claim whose process is gone (or whose pid now belongs to another process) is stale. A new sprint
  takes it over and says so in its `STATE.md`, and the canary reports it (`sprint-claim-stale`).
- **Land.** The session lands each resolved order with `worktree.py land --wait S`. When a home declares
  `"land_via": ["argv", ...]` in `<home>/sprint-gate.json`, the session lands with that command, which must end in
  `worktree.py land`. The declaration is read from the main branch only. The start prompt names the command, and a malformed declaration refuses the
  sprint. The `worktree.py land` ending is the wrapper convention. A repo whose lands are slow or often refused may hand the
  land over entirely: `land_via` plus a `command` that always refuses (`references/landing.md`). That lander calls
  `worktree.py settle before` / `settle after` for what `land` does besides the merge, the gate and the fast-forward (same
  section).

  First `land` checks that the main checkout is on the main branch and has no changed tracked file the fast-forward would
  change. It refuses at once if not (before the lock and the gate). A changed file the land leaves alone does not refuse, and
  git that cannot say refuses. `land` then reaps the sprint's own merged, clean workers, so the canary does not meet them.

  `land` works under the per-home merge lock, `<home>/sprint/merge.lock`, with one holder at a time
  (`worktree.py lock acquire|release|status`). Under the lock it merges the main branch into the sprint branch, regenerates the indexes, runs the gate and fast-forwards the main branch.

  The gate is the canary, then the command in `<home>/sprint-gate.json` (`{"command": ["argv", ...], "timeout_s": N}`) if the
  repo has one. Every gating canary finding refuses, with two exceptions that are printed and not refused:
  - a finding the main checkout already has,
  - a prose finding about main's RESUME or the side assessor's that the branch did not change.

  A refusal (a conflict, a failed gate, a dirty or off-branch main checkout, a lock that stays held) is a Stop card, never a
  guess. Keep your own checkout on the main branch and clean while sprints run.
- **Your own merges.** The interactive orchestrator wraps its merge in `worktree.py lock acquire` and `lock release`. The
  lock is held by its Claude session. On Windows a session hosted by `node.exe` is not recognised: pass `--pid N` of a
  process that lives through the merge, or the command refuses.
- **The exclusive sprint.** A sprint without `--id` keeps today's paths and runs in the main checkout. It is refused while any
  named sprint runs, and every named sprint is refused while it runs (`<home>/sprint/EXCLUSIVE`).

Leftovers after a crash are reported, and nothing removes one by itself. The canary reports:

- `sprint-claim-stale`,
- `merge-lock-stale`,
- `sprint-exclusive-stale`,
- `sprint-state-unfolded`,
- `sprint-worktree-left`,
- `sprint-workers-left` (cleared with `worktree.py reap --merged` in the main checkout).

The first action of the next interactive window folds every unfolded state.

**Leftover sprint worktrees (`worktree.py sprints`).** The driver's clean-up at a sprint's end is the only removal of a sprint's
tree the engine does by itself. A tree the driver left (its work had not landed then, or a crash or a kill) is removed by its owner
naming it:

- `worktree.py sprints` lists every sprint tree: "looks finished", or each reason it is kept.
- `worktree.py sprints <id>...` previews:
  - folder, branch, tip,
  - every file and link git does not track, ignored ones included, by name. A folder git ignores whole is one line
    with its file count, size and newest change,
  - the tracked files that pass through a clean filter, git's own `ident` among them. It gives each filter's name, its
    file count and the first twenty names, or "none". The tree can hold more of such a file than git stores,
  - the folders that will be copied first,
  - a code.

  Empty folders and the tree's git admin folder (its index and reflogs among them) are not listed. The list and the preview
  are read-only.
- `worktree.py sprints remove <id>@<code>...` runs from the main checkout and outside any sprint's session. It removes
  only the ids named: the whole folder with everything the preview listed, and git's record of it. There is no force option and no "all",
  and no reap, land, canary or hook reaches it. A preview run where the removal would refuse says why and prints no
  code. Such places are another checkout, a sprint's session, or a home that is not inside the main checkout.

A crashed sprint's tree is listed like any other and goes the same way once it passes. Kept, whatever is asked, is a tree:

- that changed since its preview,
- locked, moved, detached or on another branch,
- of a running sprint, or with a claim nobody can read,
- whose branch `main` (else `master`) does not hold,
- whose reflogs alone hold a commit (each is printed with the `git branch` line that saves it),
- with a changed, untracked or hidden-from-git file,
- with anything in its git admin folder beyond what a finished, idle worktree has there, even where status is clean.
  A stopped operation and its autostash live there. So do a ref of the tree's own (in a reftable repository, see the
  limits below), its own settings and a lock file. The line names what it found,
- with a tracked file whose content is not what git holds, read by hashing it and not by its size and time,
- with another repository, worktree or submodule store inside,
- with a declared folder that cannot be copied whole.

A reading that fails or cannot be taken keeps the tree. The declared folders (`worktrees.json` `archive`, the main home's and
the tree's own) and the tree's `worktree-archive/` are copied first. The folder is renamed to `<folder>.removing`, read
again, and renamed back on any difference, error or Ctrl-C. A `.removing` folder a kill left is reported and never finished
by a later run. On Windows a process working in the folder refuses the rename. Elsewhere nothing refuses, so close what
works in a tree first. Worker worktrees beside it (`sprint-<id>.worktrees/`) are not touched, and that folder goes only when
it is empty.

Where the main checkout has its own `config.worktree`, git copies it into every new tree's admin folder. Where
`core.splitIndex` is on, every new tree gets a `sharedindex.*` file there. So each of those trees is kept, and is removed by
hand as before.

Four limits, none of them a defence:

- A commit that only `ORIG_HEAD` or `REBASE_HEAD` still holds goes with the tree. No reflog lists it any more (expired,
  or never written). It was reset or rewritten away, and a reap does the same.
- A clean filter that starts once per file makes the content reading slow, and past the time limit the tree is kept.
- Commits that only the tree's `FETCH_HEAD` names (fetched by path or URL with no tracking ref, never merged) go with the
  tree.
- In a reftable repository, git does not list a root ref made by hand under a name that does not end in `_HEAD`
  (`SNAPSHOT`, `WIP`). Such a ref is not seen and goes with the tree.

## The side assessor

While a side assessor runs (a managed window, `references/managed.md`), the sprint asks it before it stops for you. The
session is named `<family id>·sprint` (`sprint-<id>` when named), and the driver passes the inbox setting that lets the
assessor answer it. A sprint-tab decision (a doubtful call, a plan to sign, a blocker, a steer) becomes an ask in
`<home>/managed/side-asks.jsonl`. The sprint goes on with the next order. Project-wide decisions and anything outward or
irreversible are still yours: a card and a stop.

- **No answer.** About once a minute the driver checks the asks. An ask that waited `card_min` (30 minutes) becomes a card
  on the `sprint` tab, titled with the ask id. The session sends the ask once more after `resend_min` (10). The sprint goes on on
  its own judgment, recorded in the order as `UNRULED`, and your answer to the card wins. An ask whose message was not
  delivered is carded at once.
- **Nothing left but waiting.** When only orders waiting on an ask remain, the session idles. After `idle_min` (10 minutes)
  with its log quiet the driver ends the sprint with `operator-decision`.
- **The end.** Whatever ends a sprint, each ask still without a ruling becomes a card.
- The three times are the board's Managed windows settings (`<home>/managed/side-settings.json`). With no side assessor live
  the sprint behaves as before.

## What it refuses

Each refusal is one sentence on the screen, nothing is launched, and the exit status is 2:

- no gitos home in the repo,
- a hub-routed repo (`board-route.json` says mode `hub`) or a `board-route.json` that does not parse. Sprint mode does
  not support them yet. Mode `local` is a repo with its own board and is fine,
- no owner board in the home (the Stop card needs it),
- the repo root is not trusted in your `~/.claude.json`. Open Claude in the repo once and accept the trust dialog.
  A prompt would otherwise wait behind it with no one there. Claude Code does not inherit trust from a parent folder,
  so a trusted parent is not enough. This holds for every sprint, the exclusive one too. The driver only reads that file,
- a `STOP` file from an earlier sprint: read `<home>/sprint/STOP`, then delete it (a named sprint may be started again with `--resume`),
- a `<home>/sprint/STATE.md` left by an earlier sprint (*State*). Fold it in a normal orchestrator window first, or,
  for a named sprint, start it again with `--resume NAME`,
- `--autocompact` below 200k, or above the model's context window (a window that small makes the session compact again and
  again),
- a `--model` the dispatch rule cannot order against the mapping's recorded lead. This is checked only when that
  mapping is on. A Claude model is judged as the lead instead,
- an `--orders` entry that is not an open work-order (resolved, parked or missing), named in the sentence,
- an `--orders` entry marked `sprint: no`, named in the sentence,
- with no `--orders`, a repo with no open order marked `sprint: ready` (prepare orders in a normal orchestrator window,
  or pass `--orders`),
- a folder order with no slice to dispatch, under these conditions:
  - an `--orders` entry whose slices include none that is `ready` with every dependency landed is refused. One line
    names the order and the first blocker (`WO-N is refused: no slice is ready to dispatch (S3 proposed, Scope to be written)`),
  - without `--orders` such a marked order is skipped with `skipped WO-N: <the same reason>`, the sprint takes the rest, and
    it is refused when none is left.

  A single-file order is unaffected,
- a `--model` and `--effort` that leave a tier of the mapping (its first choice) no worker below the lead. The repo's
  dispatch rule decides that. An example is haiku at low. Under that rule a worker on the lead's model runs at lower effort, and
  a lower model at up to `high`. Raise `--effort` or use a higher model,
- a `GITOS_SPRINT_HOME` that is not a gitos home (no `INDEX.md` beside `work-orders/` or `sprint/`), so a log is never
  written into a repo root,
- an `--add-dir` that is not a folder, a platform other than Windows, or no `claude.exe` on `PATH`,
- a gitos hook command in the repo's `.claude/settings.json` (`py`, or the absolute interpreter) that the session's
  `PATH` cannot run. One sentence names the command and how many `PATH` folders it looked in.

The `PATH` in the last refusal is the inherited one. With `--window` it also has the registry `Path` entries that
the inherited one lacks (the window is given them). Re-run `scaffold.py` in the repo to rewrite an old bare `python` entry to the `py` launcher. A
registry `Path` near the 8191 characters after which Windows tools ignore an inherited `PATH` prints one `advisory:` line
first and refuses nothing. Shorten the user `Path`.

A file the driver reads that is malformed is refused the same way, before anything is launched. That covers:

- `worktrees.json`,
- `board/board.json`,
- `board-route.json`,
- `model-optimization.json`,
- `sprint-guard.json` (*The guard command*),
- an order's `sprint:` value other than `ready` or `no`.

The refusal names the file and the problem, and the driver writes a
`Sprint refused` note into the sprint's `STATE.md` (*State*). The same happens if a file goes bad during a sprint: the sprint
ends at the rotation instead of relaunching. Fix the file in a normal orchestrator window ("prepare for sprint" clears these
first), then rerun. The canary also reports `sprint-mark-unknown` and `worktree-layout-unparseable` when no sprint runs.

## Which orders it takes

A sprint is the middle of a loop:

1. **Prepare** the orders in a normal orchestrator window ("prepare for sprint", `references/orchestrator/sprint-prep.md`).
   The orchestrator:
   - settles what is in flight,
   - asks once what in this repo must stay operator-only and records it in the standing rules,
   - checks each open order against the sprint criteria,
   - offers fixes,
   - with your agreement marks the passing orders `sprint: ready`,
   - then launches the sprint.
2. **Watch** the sprint window and the `sprint` tab.
3. Come back to a normal window to review what landed and push.

The candidates are fixed when the sprint starts and named in the start prompt of every session and in the first log line
(`orders=WO-253,WO-254`):

- with `--orders`: exactly that list (an order you name need not be marked),
- without `--orders`: only the open orders marked `sprint: ready` in their front matter that have something to dispatch.
  A folder order needs a `ready` slice whose dependencies are landed. **An unmarked order is never taken unattended.**
  `sprint: no` marks an order that never runs in a sprint, for any reason: it is not a candidate, and naming it in `--orders`
  is refused.

Among the candidates the orchestrator re-checks every order when it takes it and takes only the **sprint-eligible** ones
(`references/orchestrator/sprint.md`, *Which orders a sprint takes*). Such an order meets all of these:

- it is open and a candidate,
- its probe is done with GO (or is read-only),
- no operator decision is open on it,
- it needs no action a sprint may not take (the outward and shared-state actions the rules list, and anything this repo's own
  rules make operator-only),
- it has no `sprint: no`.

An order that fails a criterion is **skipped, not a stop**: the log gets a `note` line, `skipped WO-N: <the failed criterion>`,
and the sprint takes the next order. When no eligible order is left the sprint ends `no-open-order`, and the `STOP` reason
says how many were skipped. An order can turn out, while it is being worked, to need an action a sprint may not take, or your decision.
That is still a stop (`outward-action`, `operator-decision`).

## Stopping

- **The Stop card.** At the start the driver posts one card on the board's `sprint` tab: *Stop after the current WO*. Press it
  and the sprint finishes the order it is on, writes its state and ends (stop id `stop-card`). The card works once: every
  sprint posts its own, and the driver closes it with the outcome at the end.
- **Ctrl-C in the terminal.** Press it twice, the way Claude asks. The session ends at once. The driver notes the interruption
  in `STATE.md` (the last order in progress, and that nothing was checkpointed) and logs an error.
- **A file.** Creating `<home>/sprint/STOP` yourself closes the session after its log has been still for a few seconds.
  The driver types `/exit`, then kills the process tree if the session has not left within 20 s. That ends mid-order, and the card is the clean
  stop. A hand-written `STOP` while the session is mid-turn is a hard
  kill. Mid-turn means its log is still being written after the quiet wait. The driver does not type `/exit` into a session
  that may be showing a dialog. It kills the process tree at once. The
  Stop card avoids this, because the orchestrator finishes its order and writes `STOP` as its last action.
- **The sprint ends on its own** in these cases:
  - The orchestrator writes `STOP`. Its reasons are:
    - a decision only you can make, or the idle stop above,
    - an outward action,
    - a blocked worker,
    - a failed verification twice,
    - a NO-GO probe,
    - no open order left,
    - the Stop card.
  - Two rotations in a row show no progress (`stuck`). No progress means all of these:
    - no order opened or resolved,
    - no `wo-*` branch moved, nor any branch your `<home>/worktrees.json` lists under `integration` or `branches`,
    - no commit beyond `RESUME.md`, `INDEX.md` and the board.

    A checkpoint commit before a rotation does not count.
  - `--max-rotations` is passed.
  - The session exits with no signal (a crash, or `/exit` typed in it).

  A `STOP` file is left for you. Read it. Then delete it before the next sprint.

## Rotation

The orchestrator checkpoints and writes `<home>/sprint/ROTATE` in either of these cases:

- the context rule fires (75 % of the window after the second compaction, `references/orchestrator/checkpoint.md` trigger 5,
  and the hook tells it so in a sprint),
- the turn-end hook finds the context past 110 % of the window (`GITOS_WINDOW_TOKENS`, the driver's `--autocompact`) and
  asks, at most 3 times.

A rotation never cuts off a live subagent or a running workflow (`references/managed.md`, *Rotation*, the same signal and
rules). The turn-end hook removes a `ROTATE` in either of these cases, and the driver removes it again after its settle wait:

- the session's last turn end listed a subagent still running,
- its `STATE.md` has no complete row in its `## Background inventory` for each live item.

The sprint log gets a `note`: `rotation deferred: N agent(s) in flight (<orders>)`, then `rotation refused (defer)`. The
session is told to wait for the hand-back and write `ROTATE` again. The hook likewise removes a `ROTATE` over a `STATE.md`
that was not read back (`references/managed.md`, *Read-back*). It does so at most twice, then the `ROTATE` stands. `GITOS_ROTATE_DEFER_MAX_S`
(built-in 7200 s) caps a subagents' hold, logged. A running workflow has no cap. The driver's `BUSY` lease is unchanged: it is
written by the repo's tooling only, never for the session's own subagents. The next session's start prompt carries what
`compact_restore.py inventory plan sprint [ID]` says of the inventory (re-dispatch a valid subagent row, a board card for a
stale one).

A sprint started inside another Claude session without `--window` ends with that session's close. The driver warns, and the
documented launch is `--window`, whose starter exits and leaves the sprint running (shown with a real session).

At a rotation the driver closes the sprint's session, confirms nothing it started is left running, deletes `ROTATE` and
starts a fresh session. The fresh session reads `STATE.md` (and RESUME for the rest) and carries on. `STATE.md` stays through
every rotation of one sprint. At a rotation the sprint driver runs the memory keeper's check and reads its plan, but never its pass. The next window reviews the suggestions and runs the pass after its checkpoint commit (`references/upkeep.md`,
*When it runs*).

## State

A sprint keeps its own state in `<home>/sprint/STATE.md` and never writes `RESUME.md`, which stays the interactive
orchestrator's. The session checkpoints there (what is in flight with each worker's reattach line, the last order, the stop or
rotation reason, notes for you). The driver puts its own notes there too: an interruption, a refusal at a rotation, a failed
guard. The file is local and git-ignored, like the log.

When you next open a normal orchestrator window, its first action **folds** `STATE.md` into RESUME. RESUME is edited in
place, and the next steps of `STATE.md` become `## Owed` records. That action then moves the file to
`<home>/sprint/archive/STATE-<timestamp>.md`. Until then the file exists,
and the driver **refuses a new sprint** (one sentence, exit status 2): fold it in a normal window first. A sprint session
never folds.

## The guard command

A repo may declare a check that says whether it is safe to run unattended, in `<home>/sprint-guard.json`:

```
{"command": ["python", "scripts/safe_to_run.py"], "timeout_s": 120}
```

`command` is an argv list run with no shell, in the repo root, with the environment the driver gives the session (it carries
`GITOS_SPRINT=1`). `timeout_s` is optional: default 120, at most 900 (a fixed limit). Two more optional keys, `settle_s` and
`busy_max_s`, are described under *The BUSY lease and the settle wait* below. The file is the engine's. It takes these four
keys and nothing else: any other key is refused at launch, nothing launched. A guard's own settings go on its `command` argv
or in a file of the repo's own, never in this one.

The driver runs the guard **before every launch** (the first and each relaunch after a rotation). It also runs the guard
**after every close** (a STOP, a ROTATE, an exit, Ctrl-C, and a session it had to kill). Only exit status 0 passes. Anything else, a non-zero exit, a
timeout (the process tree is killed) or a command that is not found, launches nothing more. The sprint ends with:

- the stop id `guard-failed` (exit status 1, or 2 when nothing had been launched yet),
- a log line,
- a `STOP` file (unless one is there already),
- a `STATE.md` note with the command, how it ended and the last lines of its output.

A file that does not parse or has the wrong shape is a refusal like any malformed input, and no file changes nothing. The file
is read once, when the sprint starts. At each rotation it is validated again but not reloaded: an edit made during a sprint
that leaves it malformed ends the sprint there (refused). A valid edit takes effect at the next sprint, not in the running
one. The engine ships no guard and gives it no meaning: what it checks is the repo's.

## The BUSY lease and the settle wait

A repo's steps can have outside effects: an action is sent somewhere and its result arrives later. Such a repo can keep the
driver from closing a session between sending the action and seeing its result. Both parts are opt-in through two more keys of
`<home>/sprint-guard.json`. The keys are validated like the others: a wrong type or range is a malformed input, refused
and reported back.
A file without them behaves exactly as before.

```
{"command": ["python", "scripts/safe_to_run.py"], "settle_s": 30, "busy_max_s": 600}
```

- **`busy_max_s`** (1 to 3600) turns the lease on and is the longest any one lease may hold a close. Without it a `BUSY` file is
  ignored, so a stray file never stalls a sprint.
- **The lease file** is `<home>/sprint/BUSY`. The repo's own tooling writes it before an action with outside effects. That
  tooling removes it once the outside state is settled. The model and the engine never write it. One line, an ISO-8601 UTC deadline
  (`2026-11-22T14:05:00Z`). The driver reads it fresh on every check. <!-- rule:sprint-busy-lease-repo-tooling -->
- **Deferral.** When a `ROTATE` or a `STOP` file asks for a close and a lease is live, the driver does not close. It logs one
  `note` (`close deferred: BUSY until <deadline>`) and checks again at its normal poll. A lease is live while all of these are
  true:
  - the file exists and parses,
  - its deadline is in the future,
  - the close has been held back for less than `busy_max_s`.

  The lease ends when the file is removed, the deadline passes, `busy_max_s` is reached or the session's process has exited.
  The close then goes ahead as usual, with a second `note`. A `BUSY` file that does not parse is not a lease: the driver logs
  that and closes as usual.
- **A lease left behind is the engine's to handle.** A lease that ends by its deadline or by `busy_max_s` is spent.
  The driver remembers that file (its content and modification time) for the rest of the sprint and never defers
  on it again. So the file holds one close at most. A `BUSY` the tooling rewrites is a new lease. Before each launch (the first and every relaunch) a spent
  `BUSY`, or one whose deadline has passed, is moved to `<home>/sprint/archive/BUSY-<timestamp>` with a sprint-log `note`.
  Each such lease adds one line to the `STATE.md` notes. The line says that a lease was left behind and ended by its
  deadline or `busy_max_s`. It also says that the repo's tooling should remove the lease when its action settles. The tooling removing `BUSY` stays the normal path.
- **Never deferred:** Ctrl-C (your interrupt), the driver's own stuck and `--max-rotations` stops, and a session that has
  already exited. A deferral does not count as a rotation and never extends a cap.
- **`settle_s`** (0 to 600, default 0) is a wait after **every** close. That is a graceful
  `/exit`, a kill, a deferred close, or a session that exited by itself. The wait is logged and comes before the after-close guard runs, so the guard reads the outside state
  after it has settled. Ctrl-C during the wait does not cut it short: the guard runs after it and the sprint ends. Ctrl-C twice
  stops at once, with a `guard-failed` note that the guard did not run.
- **Survivors.** When a close leaves processes running, the after-close guard still runs after the settle wait. The `STATE.md`
  note carries both the guard's result and the survivors, and the sprint still ends as an error.

## What you see

**In the terminal.** The orchestrator's replies are the role marker line alone (`references/orchestrator/sprint.md`, *Output*).
The last reply before a stop or a rotation adds the one-line reason. Everything else goes to the places below.

**On the board.** The `sprint` tab of Decisions holds the sprint's cards, the Stop card
among them. The board's *Sprints* view shows each sprint's state, orders, last activity and its Stop card. The driver writes no
log page of its own
(`references/owner-board.md`). The log is `<home>/sprint/log.jsonl` (time, kind `start|done|note|stop|rotate|error`, order, a
message of at most 140 characters). The previous sprint's log is moved to `<home>/sprint/archive/`. The orchestrator adds lines
with `python <skill>/scripts/sprint_log.py add KIND MESSAGE [--ref WO-N]`.

## What it touches

On the first run in a repo: `sprint` is added to `tabs` in `<home>/board/board.json` (no other key changes). `<home>/sprint/`
(the log, the Stop card id and `STATE.md` among it) is git-ignored through the repo's own `.git/info/exclude`, so no
`.gitignore` is edited. The driver also keeps the old `board/local/sprint*.html` page names on that list, and it writes no such
page now.

The child session's environment is yours without any `CLAUDE*` or `MCP_*` variable. The reason: a leftover marker from
an outer Claude session would turn transcripts off, and an inherited compaction window would beat the flag. These settings of your own are
kept:

- `CLAUDE_CONFIG_DIR`,
- `CLAUDE_CODE_GIT_BASH_PATH`,
- `CLAUDE_CODE_USE_BEDROCK`,
- `CLAUDE_CODE_USE_VERTEX`.

The session gets `GITOS_SPRINT=1`.

Hooks and the router run the **installed** skill, so a sprint is as current as the install.
