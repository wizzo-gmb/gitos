# Managed windows: the orchestrator and the assessor (operator guide)

Two drivers run a role as an interactive Claude window that you work in, and keep its context healthy the way the
sprint driver does (`references/sprint.md`): the window rotates itself at 75 % of its compaction window after its second compaction, a fresh session resumes
from the role's resume file, and the window can go quiet so it spends no output on an empty room.

The assessor driver has two modes of the one role, never both in one window. **Side** (the default) is a read-only ruling
window that lives beside sprints and answers only the asks other sessions send it. **Assessment** (`--assessment`) is the
whole-direction report you start yourself, and it never runs beside a sprint.

| Driver | Role | Resume file | Default model |
|---|---|---|---|
| `scripts/gitos-orchestrator.py` | orchestrator | `<home>/RESUME.md` (unchanged format) | opus |
| `scripts/gitos-assessor.py` | assessor (side, or `--assessment`) | `<home>/assessments/RESUME.md` (the assessor's own) | fable |

## Launch

```
python <skill>/scripts/gitos-orchestrator.py [REPO] [--autocompact TOKENS] [--effort LEVEL] [--model MODEL]
                                             [--add-dir DIR] [--max-rotations N] [--window]
python <skill>/scripts/gitos-assessor.py     [REPO] [--assessment] (same flags)
```

- `REPO` - the repo root (default: the current directory).
- `--autocompact TOKENS` - the session's auto-compact window, 200k up to the model's context (built-in 500k).
- `--effort low|medium|high|xhigh|max` - built-in medium. `--effort ultracode` is `xhigh` with ultracode on (*Ultracode*, below).
- `--model MODEL` - built-in opus (orchestrator), fable (assessor).
- `--add-dir DIR` - an extra directory, repeatable.
- `--max-rotations N` - rotations allowed within any 24 hours before the window ends (built-in 20).
- `--assessment` - (assessor only) run the whole-direction assessment instead of the side assessor.
- `--window` - after the checks pass, start the window in a new visible PowerShell window and exit (Windows only).

Before launching, the driver runs the shared preflight (platform, folder trust, model window and ceiling, add-dir,
`claude` found, hook installed) and refuses with one sentence and "nothing was launched". The assessor is exempt from the
ceiling check (it dispatches no worker). Other refusals:

- **One window per role per home.** `<home>/managed/LOCK-<role>` names the live driver; a second launch is refused.
  A dead holder's lock is retired.
- **The assessment refuses during a sprint** (`--assessment`, exit 2): while a sprint's log is not ended, or
  `sprint/STATE.md` is unfolded. The same check runs at every rotation; there it ends the window (exit 1) after the
  checkpoint, so the checkpoint waits for the next launch. The side assessor skips this check at launch and at every
  rotation; it still refuses to start from inside a sprint session (the sprint marker in the environment).
- No permission-bypass flag is ever passed.

You ending the session (exit 0) ends the driver with exit 0; any other exit is an error (1).

## Side assessor

The side assessor (`gitos-assessor.py` without `--assessment`) is read-only, rules only on what it is asked (a message that
starts `GITOS-ASK`, from the orchestrator or a sprint window), never volunteers a direction report, records each ruling
(`scripts/side_assessor.py record-ruling`) and keeps its live state in `<home>/assessments/RESUME.md`. Its first prompt
sets the load by two tiers: a **first framing** (read the brain, HANDOFF, the goal sources and the rulings record, write
the picture to the resume file) when the file is missing or invalid, its framed date is over 14 days old, a goal source's
`fp:` fingerprint changed or a `reframe requested` line is in it; otherwise the **maintenance load** (read the resume file,
check it against the goal sources and what has landed, read only what changed). The same rotation rule holds as for any
managed window, and its resume file keeps the start-up budget (it slims only its own file: `orchestrator/checkpoint.md`, *Start-up files*). The mode reaches the session as `GITOS_MANAGED_MODE` (`side` or `assessment`), so the restore hook can tell
the windows apart; the reply marker of the side window is `[gitos · assessor · <phase>]` (read while framing or maintaining, ask while answering, write while recording).

## Session names and delivery

Every managed driver starts its session with `--name <family id6>·<role>` and
`--settings '{"crossSessionInbound":"accept"}'` (one builder, `session_name` and `session_flags` in `gitos_supervisor.py`,
which the sprint driver reuses). The roles are `side-assessor`, `assessor` (assessment mode) and `orchestrator`; the family
id is the canary's (`canary.family_id`: the first 6 characters of the federation id, else a minted `family.json`), so
sessions of several repos tell each other apart, and only the `accept` setting makes a message reach a window whatever its
permission class. A name is set at launch only (a running session cannot rename itself). A home whose family id can be
neither read nor minted gets the bare role as the name, which the canary flags.

The driver's lock `<home>/managed/LOCK-<role>` records `name` (every driver) and, for the assessor, `mode` (`side` or
`assessment`); `side_assessor.py find` reads both, and `compact_restore.py windows` shows them. The lock role stays
`assessor` for both modes, so one assessor window runs per home.

At every `SessionStart` (startup, compaction, `/clear`) the restore hook prints the canary's family line for the role
(`family <id6> · session names <id6>·<role> · message only <id6>·*`; read only, the hook never mints the id). In a
side-assessor window it also prints the asks still waiting for a ruling (`sent` or `pushback` in
`<home>/managed/side-asks.jsonl`) and points at `assessments/RESUME.md`.

## Start target: a new console or a terminal PID

```
python <skill>/scripts/gitos_supervisor.py start ROLE --home HOME [--target console|pid] [--pid N] [--wait SECONDS] [--json] [-- DRIVER ARGS]
python <skill>/scripts/gitos_supervisor.py stop  ROLE --home HOME [--target console|pid] [--pid N] [--force] [--wait SECONDS] [--json]
python <skill>/scripts/gitos_supervisor.py targets   --home HOME [--json]
```

`ROLE` is `side-assessor`, `assessor` (assessment mode) or `orchestrator`; the board's Start and Stop buttons run this.
Exit 0 done, 1 refused or not seen (each sentence printed), 2 usage.

- **`--target console`** (default): the driver's own `--window`, in a new visible PowerShell window (the driver's preflight
  refuses with its own sentences).
- **`--target pid --pid N`**: the driver's start command is typed into the existing terminal with that PID (for example an
  editor's integrated terminal), so the window lives inside your session there. The PID is refused, and nothing is typed,
  unless it is a live process whose image is `powershell`, `pwsh`, `cmd`, `bash` or `wsl`, owned by you, with a console, and
  running no program (a command typed into a busy shell would go to that program). The typing is `AttachConsole(pid)` then
  the engine's `console_send`, done by a helper process with no console, so the caller's own console is never detached.
- Either way the command waits up to `--wait` seconds (20) for the window's lock and reports whether the window runs; a
  second window of the same role is refused first. The last PID used per role is kept in `<home>/managed/start-targets.json`
  (`targets` prints it, for the board to pre-fill); a console start keeps the earlier PID.
- **Stop** types `/exit` into the recorded terminal when the driver runs in it (refused while the session's log is moving,
  because a key typed then may land in a dialog: repeat in a moment), else ends the driver's process tree (a console window, a
  terminal that is gone or does not hold the driver, or `--force`). A stop names the assessor mode it expects: a running side
  assessor is stopped as `side-assessor`, not as `assessor`.

## Defaults: `managed-defaults.json`

`<home>/managed-defaults.json` holds per-role defaults, one object keyed by role (`sprint`, `orchestrator`,
`assessor`), each row with `autocompact`, `effort`, `model` and, when wanted, `"ultracode": true`. Each value comes from, in order:

1. a **flag** on the command line,
2. for the assessor only, the **board setting** (`model` and `effort` on the Managed windows card, `managed/side-settings.json`;
   it applies to the side assessor and to a board-started assessment alike),
3. the **repo setting** (the role's row in the file),
4. the **built-in** (what `--help` shows).

A managed window reads the file (and, for the assessor, the board setting) at launch and **again at each rotation**, so a
saved change takes effect in the next session of a running window; *Rotate now* takes it sooner. A flag still wins at every
read. A row that no longer parses or passes the preflight's model checks changes nothing: the window relaunches with the
values it already uses, and `log-<role>.jsonl` gets one `error` line saying why. A sprint driver reads its row once, at
launch. The start line in `<home>/managed/log-<role>.jsonl` names each value with its source, for example
`model=opus (flag) effort=medium (built-in) window=500k (repo setting) max-rotations=20 (built-in)`, and each relaunch's line
names them again. At launch, a file that does not parse, a key that names no role or setting, or a bad value is a refusal,
never a silent fallback.

A change made inside a running session (`/model`, `/effort`, `/autocompact`) is the session's own and is not written back:
the next session starts with the saved values again. The log says once when the model or effort a turn end reports differs
from what the driver started (`the session runs X/Y; it was started with M/E`), and the fresh session's prompt names the pair
it came back with.

The `orchestrator` row also takes `"delegate": "sprint"` (any other value, or the key on another row, is refused):
the managed orchestrator then sends the build of each confirmed open order to a named sprint (`gitos-sprint.py --window --id NAME
--orders NUMS`) without asking per launch, and keeps its own window for the goal, RESUME and adjudication. The trade-off is yours: the
sprint self-accepts its verified landings. The driver gives the session `GITOS_DELEGATE=sprint`; a turn that ends with a builder
subagent still running in that window gets one ask to use a sprint instead. `sprint_log.py status` shows the sprints in a few lines.

The managed orchestrator starts every session (the first and each rotation) with Remote Control on: the driver passes bare
`--remote-control`, last on the command line, so other machines and orchestrators can reach the window. `--no-remote-control` turns it
off for one run, and so does the `orchestrator` row's `"remote_control": false` (the one stored value; absent is the built-in, on; the
key on another row is refused). The sprint and assessor command lines never carry it, and the start line names the effective value and its
source (`remote-control=on (built-in)`).

The owner board edits the file in **Settings -> Managed sessions**: one row per role, an empty field is the built-in, an
**Ultracode** tick beside each Effort, and
a save is checked by the drivers' own preflight and refused with their sentence. The Orchestrator row there also has the "Delegate builds to sprints" checkbox (`delegate`) and the "Start with Remote Control" checkbox (`remote_control`; ticked when the key is absent, unticking stores `false`), and a sprint the orchestrator launches takes the `sprint` row's model and effort unless the operator names a pair for that launch.

## Ultracode

Ultracode is the client's own setting beside the effort, not an effort level: a row's `"ultracode": true` (the card's tick)
makes the driver add `"ultracode": true` to the session's one `--settings` object and leave `--effort` as it is, so a session
can run at `medium` with ultracode on. The word `ultracode` given as an effort (the command line, a defaults file, the side
assessor's `side-settings.json`) is stored and passed as `xhigh` with the setting on. A hook sees the session's real effort, so
the dispatch rule judges the lead as usual, and workers keep their own limits: never above `high`, and on the lead's model
strictly below the lead's effort. A workflow's agents are not Agent-tool calls, so inside a workflow the worker rule is held by
the prompt only, which the start prompt of every ultracode session states: the client can refuse a workflow agent's tool calls
but not its start, and an agent that names no pair inherits the lead's.

A managed orchestrator with ultracode on builds in its own window through workflows and starts no sprint: `delegate` is
ignored (both may be saved), the turn-end asks for more builders (`delegate`, `parallelism`) are not made, and each agent that
edits code is a `gitos-implementer` in its own worktree, made with `worktree.py new` so that uncommitted work still holds a
rotation. Ultracode does nothing where the client has workflows turned off or the model has no `xhigh`.

## Rotation

The trigger is one rule, for a managed window and a sprint session alike: after the second compaction, once the context reaches
**75 %** of the compaction window. The first and second compactions are survived (the restore hook restores, and the second says
the rule in one line); outside a sprint a third compaction makes a rotation due whatever the size. A rotation never cuts off a reply:

1. At every turn end the `Stop` hook reads the context size from the session's transcript (the last request's input,
   cache-creation and cache-read tokens, the figure the client itself compacts on). Once the session has compacted twice (a manual
   `/compact` counts exactly as an automatic one; the hook counts every compaction of the session) and the size is at 75 % of the
   window, it writes `<home>/managed/ROTATE-PENDING-<role>` (reason `context past budget`; only when the driver is alive and the
   session is not a sprint). The window is, in order: `GITOS_WINDOW_TOKENS` (the driver passes its `--autocompact`), the client's
   `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, `rotation.window_tokens` in `<home>/upkeep.json`, else 400000.
   In a managed window the driver's value is where this starts, not where it stays: the window may have been raised in the
   session (`/autocompact`), and no hook field names it. When the `Stop` payload carries the model's window
   (`context_window.context_window_size`), the hook reads the rest from what the session does: an automatic compaction above the
   launch value shows the larger window (its size plus about 33k); a context above the launch value with no compaction is
   taken to be running up to the model's window, and is not rotated for passing the launch value; a later automatic compaction at
   or below the launch value withdraws that. The log says once what was concluded, and the next session starts with the saved
   value again. A window lowered in the session is not followed.
2. At that same turn end (the `Stop` hook, Claude idle) the session is asked to post a notice, checkpoint its resume file,
   read it back whole (`orchestrator/checkpoint.md`, *Read it back*; the side assessor its own) and write
   `<home>/managed/ROTATE-<role>`. A managed window is asked at every turn end until it rotates (a sprint at most 3 times), each ask
   logged, a quiet window's board card only at the first; while due, every turn end also shows the operator one status line.
3. The driver waits for the session to be idle, closes it, and starts a fresh one with a "resume" prompt; it reads the
   resume file (the orchestrator also folds an unfolded `sprint/STATE.md`, as at any start).

The **safety net** does not wait for a count: a session whose compactions the hook cannot count is rotated the same way past
110 % of the window, or, in a managed window that knows the model's window, at 98 % of the model's window if that is less. The size is kept in `<home>/managed/CTX-<role>` (the board's window status carries it) and logged in
`log-<role>.jsonl` once per tenth of the window. A status line that rescales the client's `used_percentage` is not this figure: that field is already
a share of the auto-compact window, and the client's `total_input_tokens` is the current context, not a cumulative total.

A rotation never cuts off a live subagent or a running workflow, and it hands the background work over:

- **Defer.** The signal is the `background_tasks` list of the client's own `Stop` payload (probed on the installed client: a
  subagent is listed while it runs and gone from the next turn end after its hand-back; no extra hook event). At a turn end with a
  rotation pending and a subagent listed, the hook asks for nothing, spends no ask and writes one line to `log-<role>.jsonl`:
  `rotation deferred: N agent(s) in flight (<orders>); cap <s> s`. It re-checks at every turn end (a hand-back wakes the session, so
  a turn end follows), logs `rotation deferral over` and asks at the first one with no subagent listed. **Cap:** the hold ends after
  `GITOS_ROTATE_DEFER_MAX_S` seconds (built-in 7200; set it in the environment the driver is started from), logged
  `rotation defer cap of <s> s reached`, so a hung agent cannot hold the window for ever. **Override:** typing `rotate now` (or the
  command, or the board's button) ends a subagents' hold at once, logged `rotation deferral overridden by rotate now`;
  `compact_restore.py windows` shows `deferred` while a hold stands. With no live list (no `background_tasks` in the payload, or a snapshot older than the signal), the checkpoint's `subagent` rows stand in for it: a row whose order is open, whose worktree is there with no hand-back and whose branch is unmerged (the `redispatch` verdict of the inventory plan) holds like a live subagent, under the same cap and `rotate now`. A live list, when present, wins over the rows.
- **A running workflow** (a `background_tasks` entry of type `workflow`; its own agents are not listed) holds a rotation however
  long it runs, until the checkpoint says how to bring it back: ending the session would lose its work, so neither the cap nor the
  command nor the board's *Rotate now* ends the hold, and both only mark the rotation. It follows when the workflow returns, or
  when every running workflow has its `workflow` inventory row (`order/slice`: the workflow's name; `command`: script path, run id,
  journal location and the instruction that restarts the remaining work; `still valid if`: what finished and what remains;
  `worktree` and `branch` of each agent that edits files) and the file is read back; that rotation cuts it, and the fresh window
  restarts what is left from the row (a workflow cannot be resumed by run id from another session). The other exception is `rotate now`
  **typed in the window**, the way out of a hung run: it rotates, logs that the running workflow is cut, and the checkpoint
  records it as cut. The first time a due rotation waits on a new workflow, a managed session is told once to choose: close to
  finishing, leave it running and record its result; otherwise write its row. Either way it starts no other. A hold older than the cap puts one card on the board and stays. A sprint's
  rotation holds the same way, without the notice.
- **Uncommitted builder work.** Apart from the subagent list, a rotation is also refused (`rotation held: uncommitted work in <worktrees>`) while
  a worktree of an open order this window owns has changed or untracked files. Git is read, not the `Stop` payload, so a missing or stale
  `background_tasks` cannot let the close through. A worktree whose order a live sprint claims is that sprint's, not this window's (a sprint
  is held only by its own builders'). The defer cap does not lift this hold; past it one board card (`rotation held: uncommitted work in ...`)
  is raised and the hold stays. Typing `rotate now` ends it (logged `rotation hold overridden by rotate now`); so does a builder that commits.
- **Inventory.** The checkpoint carries a `## Background inventory` table, one row per background item: `kind` (`subagent`, `workflow`,
  `watcher` or `run`; a `workflow` row only for one still running, and one for a finished run is refused), `order/slice`, `worktree`, `branch`, `last commit`, `model`, `effort`, `still valid if` and, for a watcher or a run, its
  `command`. A subagent holds the rotation; a watcher (a background shell polling something) does not; a run (a sprint or a
  local-dispatch run) does not and is never restarted. A `ROTATE` written over a live item with no complete row, or over a live
  subagent, is removed by the turn-end hook (the session is sent back, at most twice for a missing row) and again by the driver
  before it closes the session, each logged `rotation refused (...)`. `compact_restore.py inventory check orchestrator|assessor`
  runs the same test.
- **Read-back.** The turn-end hook removes a `ROTATE` written while the resume file, as it stands, has no read-back (the record,
  `<home>/managed/READBACK-<role>`, names the content and is at most an hour older than the signal; a new session starts with none). It
  does so at most twice; then the signal stands and the log says `read-back skipped`: a stale resume is better than a stuck window.
  `rotate now` asks for it and is never refused for it, and the driver's own check never refuses for it.
- **Re-dispatch.** The fresh session's first prompt carries what `compact_restore.py inventory plan <role>` says of each row: a
  subagent whose order is open, whose worktree has no hand-back and whose branch is unmerged is **re-dispatched** at the same
  model and effort, briefed with the order plus what the branch already holds; any other subagent row is **stale** and goes to the
  board as a card (the plan does it with `--card`, and the driver does); a watcher restarts only if its target (`pid:N`,
  `order:WO-N`, `branch:NAME` in its `still valid if`) still runs; a run is followed, never restarted; a `workflow` row is **cut**
  (only a typed `rotate now` rotates over one): the fresh session is told not to assume it can resume, and the board gets a card.
- **What survives a close.** The close ends the session's process tree (each process made after its parent, never by parent number alone), so a plain background shell of the
  session dies with it. Shown with a real session on the installed client: a run whose starter process exits after starting it
  survives, which is how `gitos-sprint.py --window` (a new console) and `local_dispatch.py run --detach` start theirs; the same
  sprint started in the session's own shell dies with it, and the sprint driver says so when it finds the session's marker.

At each rotation the driver also runs the memory keeper's check and reads its plan (read only: it applies and posts nothing); the next window's start line says how many suggestions wait and how to review them (`references/upkeep.md`, *When it runs*).

The driver clears both ROTATE files before every launch. After a compaction, the restore hook prints the role's own
resume file into the window, with the family line (and, in the side assessor, its open asks).

### Rotate now

Three ways to ask for a rotation at the next turn end:

- Type exactly `rotate now` in the window (case and a final `.` or `!` aside). The session replies one line; typing
  also wakes a quiet window, so the notice is a chat line.
- `python <skill>/scripts/compact_restore.py rotate orchestrator|assessor [root | --home H]`.
- The board: **Settings -> Managed windows -> Rotate now** on the window's card. This leaves the quiet flag as it is.

All three wait for a running workflow; only the typed words rotate over it.

A request is refused when the window is not running (no live lock) or a rotation is already pending or under way; one
whose earlier ask gave up re-arms. A request from the command or the board is taken by whichever session of that window
reaches its next turn end.

## Quiet mode

While `<home>/managed/QUIET-<role>` exists, a hook gives the window the quiet directive on every prompt and at a fresh
start: each reply is the marker line only (`[gitos · <role> · <focus> · quiet]`), anything for you goes to a board card,
and a rotation notice goes to a board card and the log. The marker always stays. The flag is a file, so it survives
compaction, rotation and a driver relaunch.

- **Set:** type exactly `quiet` (case and a final `.` or `!` aside; "be quiet" does not count); or
  `python <skill>/scripts/compact_restore.py quiet orchestrator|assessor on [root | --home H]`; or the board's Quiet
  button. The session also sets it by rule when work gets under way (`references/roles/orchestrator.md`,
  `references/roles/assessor.md`).
- **Clear:** type anything else to that window (it wakes only that window); or the same command with `off`; or the
  board's Wake button. The drivers' own prompts and a message another session sends it do not clear it (a message
  shaped like a side-assessor ask, or opening with an inbound-message wrapper, counts as another session's).
- **Side assessor:** its driver sets the flag at every side launch, so the window starts quiet and an ask does not wake
  it; its rulings go out as tool calls (`SendMessage`, `record-ruling`), not chat. The board's Managed windows card for it
  has the same Quiet / Wake button.

`python <skill>/scripts/compact_restore.py windows [root | --home H]` prints both windows' state as JSON (running, pid,
quiet, pending, rotating, rotations, resume file and age); the board's Managed windows tab reads the same.

## Setup

1. The installed skill (`~/.claude/skills/gitos`) must carry this engine: the hooks run from the skill's copy of
   `scripts/compact_restore.py`, so update the skill after an engine change.
2. Once per repo: `python <skill>/scripts/compact_restore.py install [root]`. It registers the `SessionStart`, `Stop`
   and `UserPromptSubmit` hooks in the repo's `.claude/settings.json` (an older registration is widened in place). The
   preflight refuses a launch when the hook is missing.
