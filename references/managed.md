# Managed windows: the orchestrator and the assessor (operator guide)

Two drivers run a role as an interactive Claude window that you work in. They keep its context healthy the way the
sprint driver does (`references/sprint.md`):

- the window rotates itself at 75 % of its compaction window after its second compaction,
- a fresh session resumes from the role's resume file,
- the window can go quiet so it spends no output on an empty room.

The assessor driver has two modes of the one role, never both in one window. **Side** (the default) is a read-only ruling
window that lives beside sprints. It answers only the asks other sessions send it. **Assessment** (`--assessment`) is the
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

Before launching, the driver runs the shared preflight. It covers platform, folder trust, model window and ceiling,
add-dir, `claude` found and hook installed. The driver refuses with one sentence and "nothing was launched". The assessor
is exempt from the ceiling check (it dispatches no worker). Other refusals:

- **One window per role per home.** `<home>/managed/LOCK-<role>` names the live driver, and a second launch is refused.
  A dead holder's lock is retired.
- **The assessment refuses during a sprint** (`--assessment`, exit 2): while a sprint's log is not ended, or
  `sprint/STATE.md` is unfolded. The same check runs at every rotation. There it ends the window (exit 1) after the
  checkpoint, so the checkpoint waits for the next launch. The side assessor skips this check at launch and at every
  rotation. It still refuses to start from inside a sprint session (the sprint marker in the environment).
- No permission-bypass flag is ever passed.

You ending the session (exit 0) ends the driver with exit 0. Any other exit is an error (1).

## Side assessor

The side assessor (`gitos-assessor.py` without `--assessment`):

- is read-only,
- rules only on what it is asked (a message that starts `GITOS-ASK`, from the orchestrator or a sprint window),
- never volunteers a direction report,
- records each ruling (`scripts/side_assessor.py record-ruling`),
- keeps its live state in `<home>/assessments/RESUME.md`.

Its first prompt sets the load by two tiers. A **first framing** is used when one of these is true:

- the file is missing or invalid,
- its framed date is over 14 days old,
- a goal source's `fp:` fingerprint changed,
- a `reframe requested` line is in it.

In a first framing, read the brain, HANDOFF, the goal sources and the rulings record. Then write the picture to the resume file.

Otherwise the prompt sets the **maintenance load**: read the resume file and check it against the goal sources and what has
landed. Read only what changed. The same rotation rule holds as for any managed window. The side window's resume file keeps the
start-up budget (it slims only its own file: `orchestrator/checkpoint.md`, *Start-up files*).

The mode reaches the session as `GITOS_MANAGED_MODE` (`side` or `assessment`), so the restore hook can tell the windows
apart. The reply marker of the side window is `[gitos · assessor · <phase>]`. The phase is `read` while framing or
maintaining, `ask` while answering, and `write` while recording.

## Session names and delivery

Every managed driver starts its session with `--name <family id6>·<role>` and
`--settings '{"crossSessionInbound":"accept"}'`. One builder makes both (`session_name` and `session_flags` in
`gitos_supervisor.py`), and the sprint driver reuses it. The roles are `side-assessor`, `assessor` (assessment mode) and
`orchestrator`. The family id is the canary's (`canary.family_id`): the first 6 characters of the federation id, else a
minted `family.json`. So sessions of several repos tell each other apart. Only the `accept` setting makes a message reach
a window whatever its permission class. A name is set at launch only (a running session cannot rename itself). A home
whose family id can be neither read nor minted gets the bare role as the name, which the canary flags.

The driver's lock `<home>/managed/LOCK-<role>` records `name` (every driver) and, for the assessor, `mode` (`side` or
`assessment`). `side_assessor.py find` reads both, and `compact_restore.py windows` shows them. The lock role stays
`assessor` for both modes, so one assessor window runs per home.

At every `SessionStart` (startup, compaction, `/clear`) the restore hook prints the canary's family line for the role
(`family <id6> · session names <id6>·<role> · message only <id6>·*`). Read only: the hook never
mints the id. In a
side-assessor window it also prints the asks still waiting for a ruling (`sent` or `pushback` in
`<home>/managed/side-asks.jsonl`) and points at `assessments/RESUME.md`.

## Start target: a new console or a terminal PID

```
python <skill>/scripts/gitos_supervisor.py start ROLE --home HOME [--target console|pid] [--pid N] [--wait SECONDS] [--json] [-- DRIVER ARGS]
python <skill>/scripts/gitos_supervisor.py stop  ROLE --home HOME [--target console|pid] [--pid N] [--force] [--wait SECONDS] [--json]
python <skill>/scripts/gitos_supervisor.py targets   --home HOME [--json]
```

`ROLE` is `side-assessor`, `assessor` (assessment mode) or `orchestrator`. The board's Start and Stop buttons run this.
Exit 0 is done, 1 is refused or not seen (each sentence printed), and 2 is usage.

- **`--target console`** (default): the driver's own `--window`, in a new visible PowerShell window (the driver's preflight
  refuses with its own sentences).
- **`--target pid --pid N`**: the driver's start command is typed into the existing terminal with that PID, so the window lives inside your
  session there. An editor's integrated terminal is one example. The PID is refused, and nothing is typed,
  unless it is a live process:
  - whose image is `powershell`, `pwsh`, `cmd`, `bash` or `wsl`,
  - owned by you,
  - with a console,
  - running no program (a command typed into a busy shell would go to that program).

  The typing is `AttachConsole(pid)` then the engine's `console_send`. A helper process with no console does it, so the
  caller's own console is never detached.
- Either way the command waits up to `--wait` seconds (20) for the window's lock and reports whether the window runs. A
  second window of the same role is refused first. The last PID used per role is kept in `<home>/managed/start-targets.json`
  (`targets` prints it, for the board to pre-fill). A console start keeps the earlier PID.
- **Stop** types `/exit` into the recorded terminal when the driver runs in it. That typing is refused while the session's log is moving, because a key
  typed then may land in a dialog: repeat in a moment. For a console window, a terminal that is gone or lacks the driver,
  or `--force`, Stop ends the driver's process tree. A stop names the assessor mode it
  expects: a running side assessor is stopped as `side-assessor`, not as `assessor`.

## Defaults: `managed-defaults.json`

`<home>/managed-defaults.json` holds per-role defaults, one object keyed by role (`sprint`, `orchestrator`,
`assessor`). Each row has `autocompact`, `effort`, `model` and, when wanted, `"ultracode": true`. Each value comes from, in order:

1. a **flag** on the command line,
2. for the assessor only, the **board setting** (`model` and `effort` in the Managed windows page's Settings, `managed/side-settings.json`).
   It applies to the side assessor and to a board-started assessment alike,
3. the **repo setting** (the role's row in the file),
4. the **built-in** (what `--help` shows).

A managed window reads the file (and, for the assessor, the board setting) at launch and **again at each rotation**. So a
saved change takes effect in the next session of a running window, and *Rotate now* takes it sooner. A flag still wins at
every read. A row can stop parsing or fail the preflight's model checks. Such a row changes nothing: the window relaunches
with the values it already uses, and `log-<role>.jsonl` gets one `error` line saying why. A sprint driver reads its row
once, at launch.

The start line in `<home>/managed/log-<role>.jsonl` names each value with its source, for example
`model=opus (flag) effort=medium (built-in) window=500k (repo setting) max-rotations=20 (built-in)`. Each relaunch's line
names them again. At launch, each of these is a refusal, never a silent fallback:

- a file that does not parse,
- a key that names no role or setting,
- a bad value.

A change made inside a running session (`/model`, `/effort`, `/autocompact`) is the session's own and is not
written back. The next session starts with the saved values again. The model or effort that a turn end reports can differ from what the
driver started. The log says so once (`the session runs X/Y. The session was started with M/E`), and the fresh session's prompt
names the pair it came back with.

The `orchestrator` row also takes `"delegate": "sprint"` (any other value, or the key on another row, is refused). With
it, the managed orchestrator sends the build of each confirmed open order to a named sprint
(`gitos-sprint.py --window --id NAME --orders NUMS`) without asking per launch. It keeps its own window for the goal,
RESUME and adjudication. The trade-off is yours: the sprint self-accepts its verified landings. The driver gives the
session `GITOS_DELEGATE=sprint`. A turn that ends with a builder subagent still running in that window gets one ask to use
a sprint instead. `sprint_log.py status` shows the sprints in a few lines.

The managed orchestrator starts every session (the first and each rotation) with Remote Control on. The driver passes bare
`--remote-control`, last on the command line, so other machines and orchestrators can reach the window.
`--no-remote-control` turns it off for one run, and so does the `orchestrator` row's `"remote_control": false`. That is the
one stored value: absent is the built-in, on, and the key on another row is refused. The sprint and assessor command lines
never carry `--remote-control`. The start line names the effective value and its source (`remote-control=on (built-in)`).

The owner board edits the file in **Settings -> Managed sessions**:

- one row per role, and an empty field is the built-in,
- an **Ultracode** tick beside each Effort,
- a save is checked by the drivers' own preflight and refused with their sentence.

The Orchestrator row there also has two checkboxes. One is "Delegate builds to sprints" (`delegate`). The other is "Start
with Remote Control" (`remote_control`). It is ticked
when the key is absent, and unticking stores `false`. A sprint that the
orchestrator launches takes the `sprint` row's model and effort, unless the operator names a pair for that launch.

## Ultracode

Ultracode is the client's own setting beside the effort, not an effort level. A row's `"ultracode": true` (the card's tick)
makes the driver add `"ultracode": true` to the session's one `--settings` object and leave `--effort` as it is. So a
session can run at `medium` with ultracode on. The word `ultracode` given as an effort is stored and passed as `xhigh`
with the setting on. That holds for the command line, a defaults file and the side assessor's `side-settings.json`.

A hook sees the session's real effort, so the dispatch rule judges the lead as usual. Workers keep their own limits: never
above `high`, and on the lead's model strictly below the lead's effort. A workflow's agents are not Agent-tool calls, so
inside a workflow only the prompt holds the worker rule. The start prompt of every ultracode session states it. The reason: the client
can refuse a workflow agent's tool calls but not its start, and an agent that names no pair inherits the lead's.

A managed orchestrator with ultracode on builds in its own window through workflows and starts no sprint:

- `delegate` is ignored (both may be saved),
- the turn-end asks for more builders (`delegate`, `parallelism`) are not made,
- each agent that edits code is a `gitos-implementer` in its own worktree, made with `worktree.py new` so that uncommitted
  work still holds a rotation.

Ultracode does nothing where the client has workflows turned off or the model has no `xhigh`.

## Rotation

The trigger is one rule, for a managed window and a sprint session alike. It fires after the second compaction,
once the context reaches **75 %** of the compaction window. The first and second compactions are survived (the restore hook restores, and
the second says the rule in one line). Outside a sprint a third compaction makes a rotation due whatever the size. A
rotation never cuts off a reply: no session is ever killed while its log does not show its turn over.

1. At every turn end the `Stop` hook reads the context size from the session's transcript. The size is the last request's
   input, cache-creation and cache-read tokens, the figure the client itself compacts on. A rotation becomes due once the
   session has compacted twice and the size is at 75 % of the window. A manual `/compact` counts exactly as an automatic
   one, and the hook counts every compaction of the session. The hook then writes `<home>/managed/ROTATE-PENDING-<role>`
   (reason `context past budget`). It does so only when the driver is alive and the session is not a sprint. The window is, in order:
   - `GITOS_WINDOW_TOKENS` (the driver passes its `--autocompact`),
   - the client's `CLAUDE_CODE_AUTO_COMPACT_WINDOW`,
   - `rotation.window_tokens` in `<home>/upkeep.json`,
   - else 400000.

   In a managed window the driver's value is where this starts, not where it stays. The window may have been
   raised in the session (`/autocompact`), and no hook field names it. When the `Stop` payload carries the model's window
   (`context_window.context_window_size`), the hook reads the rest from what the session does:
   - An automatic compaction above the launch value shows the larger window (its size plus about 33k).
   - A context above the launch value with no compaction is taken to be running up to the model's window. It is
     not rotated for passing the launch value.
   - A later automatic compaction at or below the launch value withdraws that conclusion.

   The log says once what was concluded, and the next session starts with the saved value again. A window lowered in the
   session is not followed.
2. At that same turn end (the `Stop` hook, Claude idle) the session is asked to:
   - post a notice,
   - checkpoint its resume file,
   - read it back whole (`orchestrator/checkpoint.md`, *Read it back*, and the side assessor reads back its own),
   - write `<home>/managed/ROTATE-<role>`.

   A managed window is asked at every turn end that nothing holds (the table below), a sprint at most 3 times. Each ask is
   logged and numbered (`ask 1 of 3`, then `last ask`), and the count only goes up within a session. A quiet window gets
   its board card at the first ask only. While a rotation is due, every turn end also shows the operator one status line.
   The line names `hold rotation` and, while something holds, says until when or what it waits for.
3. The driver waits for the session to be idle, closes it, and starts a fresh one with a "resume" prompt. The fresh
   session reads the resume file (the orchestrator also folds an unfolded `sprint/STATE.md`, as at any start). The driver
   types `/exit`. A session that does not leave is killed only when its log shows the turn over and no prompt has arrived
   since `/exit` was typed. A session whose turn is still running (a prompt got in first) is left, and its later exit is
   the rotation. If a newer turn ends and the session still runs
   20 s later, with that turn end still the last, that `/exit` never ran. The close is dropped. With no session on record, the rows the log gained since `/exit` tell a turn
   end.
4. A managed window that does not do step 2 is closed all the same (*Forced close*, below).

The **safety net** does not wait for a count. A session whose compactions the hook cannot count is rotated the same way
past 110 % of the window. In a managed window that knows the model's window, it is rotated at 98 % of the model's window if
that is less. The size is kept in `<home>/managed/CTX-<role>` (the board's window status carries it) and logged in
`log-<role>.jsonl` once per tenth of the window. A status line that rescales the client's `used_percentage` is not this
figure. That field is already a share of the auto-compact window, and the client's `total_input_tokens` is the current
context, not a cumulative total.

### What holds a due rotation

The holds stand side by side, each on its own clock. While one stands no ask is counted, and a `ROTATE` written over it is removed.

| What holds | For how long | Counted from | Ends early | Who can override |
|---|---|---|---|---|
| live subagents | 7200 s (`GITOS_ROTATE_DEFER_MAX_S`) | the first check that sees subagents and no workflow | they all hand back | the operator: `rotate now` |
| a running workflow | no limit | | it returns, or each has its restart row in the checkpoint | the operator: `rotate now` typed in the window |
| uncommitted or untracked files in an open order's worktree this window owns | 7200 s (the same variable), no limit for a sprint | the last change of those files | a commit or a clean tree | the operator: `rotate now` |
| the typed `hold rotation` | 7200 s, and typing it again starts over | when it was typed | a later typed `rotate now` | the operator only |

**`hold rotation`.** Typed exactly (case and a final `.` or `!` aside) in a managed or a plain window, it puts the rotation
off for 7200 s. In a managed window:

- it also withdraws an earlier `rotate now` and restarts the subagents' clock,
- the log says `hold rotation granted until HH:MM`,
- the board's window row shows *held until HH:MM* while its rotation is pending.

A later typed `rotate now` lifts the hold. The command and the board's button only mark the rotation.

A plain window keeps the hold for that session. A sprint ignores the phrase, since no operator types in it.

The rotation keeps the reason it had before the withdrawn word (third compaction, or context past budget). A rotation that
only `rotate now` had asked for is asked after the hold as `operator asked to rotate, then held`. So is a mark that a new
session took after `/clear`, whatever the earlier session's reason was. A workflow's cue and card are not sent a second time.

**Limits of these holds.**

- In a managed window, past 7200 s (`GITOS_ROTATE_DEFER_MAX_S`) a listed subagent is cut by the rotation unless its
  uncommitted files keep changing. Its commits and files stay.
- These edits do not renew the hold on uncommitted work:
  - edits to git-ignored files,
  - edits in the main checkout or in a locked worktree,
  - edits in a worktree that is not an open order's `wo-NNN`.

  Nor does a whole folder moved into the worktree with its old times renew it. One case in an open order's worktree
  does renew the hold. The case is creating or deleting any file, an ignored one included, when the folder also holds
  an untracked or added file. That folder's time counts.
- In a managed window, a file that never stops changing holds the rotation until `rotate now`.

A rotation waits for live subagents and running workflows, and hands the background work over. A running workflow is cut only
by a typed `rotate now` or over the model's own restart rows. A subagent is cut only past its hold or after `rotate now`:

- **Defer.** The signal is the `background_tasks` list of the client's own `Stop` payload. Probed on the installed client. A subagent is listed while it runs and gone from the next turn end after its hand-back, with no extra
  hook event. At a turn end with a rotation pending and a subagent listed, the hook asks for nothing and spends no ask. It
  writes one line to `log-<role>.jsonl`: `rotation deferred: N agent(s) in flight (<orders>). Cap <s> s`. It re-checks at
  every turn end (a hand-back wakes the session, so a turn end follows). At the first turn end with no subagent listed, it
  logs `rotation deferral over` and asks.

  **Cap:** the hold ends after `GITOS_ROTATE_DEFER_MAX_S` seconds, logged `rotation defer cap of <s> s reached`, so a hung
  agent cannot hold the window for ever. The built-in is 7200. Set it in the environment the driver is started from.

  **Override:** typing `rotate now` (or the command) ends a subagents' hold at once, logged
  `rotation deferral overridden by rotate now`. `compact_restore.py windows` shows `deferred` while a subagents' or
  workflow's hold stands.

  With no live list (no `background_tasks` in the payload, or a snapshot older than the signal), the checkpoint's
  `subagent` rows stand in for it. The inventory plan decides each row.
  A row gets that `redispatch` verdict, and holds like a live subagent, only when all of these are true:
  - its order is open,
  - its worktree is there with no hand-back,
  - its branch is unmerged.

  That hold has the same cap and `rotate now`. A live list, when present, wins over the rows.
- **A running workflow** (a `background_tasks` entry of type `workflow`, whose own agents are not listed) holds a
  rotation however long it runs. It holds until the checkpoint says how to bring the workflow back. Ending the session would lose its work. So neither
  the cap nor the command nor the board's *Rotate now* ends the hold, and the command and *Rotate now* only mark the rotation. The rotation follows
  when the workflow returns, or when every running workflow has its `workflow` inventory row and the file is read back.
  The row holds:
  - `order/slice`: the workflow's name,
  - `command`: script path, run id, journal location and the instruction that restarts the remaining work,
  - `still valid if`: what finished and what remains,
  - `worktree` and `branch` of each agent that edits files.

  That rotation cuts the workflow, and the fresh window restarts what is left from the row. A workflow cannot be
  resumed by run id from another session. The other exception is `rotate now` **typed in the window**, the way out of a
  hung run. It rotates and logs that the running workflow is cut, and the checkpoint records the workflow as cut.

  The first time a due rotation waits on a new workflow, a managed session is told once to choose. If the workflow is close
  to finishing, leave it running and record its result. Otherwise write its row. Either way the session starts no other: a
  new one is refused (*No new work while due*, below). A hold older than the cap puts one card on the board and stays. A
  sprint's rotation holds the same way, without the notice.
- **Uncommitted builder work.** Apart from the subagent list, a rotation is also held while a worktree of an open order this window owns has
  changed or untracked files. The log line is `rotation held: uncommitted work in <worktrees>`. Git is read, not the `Stop` payload, so a missing or stale `background_tasks` cannot let the close
  through. A worktree whose order a live sprint claims is that sprint's, not this window's (a sprint is held only by its
  own builders').

  In a managed window the hold ends 7200 s after the last change to those files, and the files stay as they are. Where a
  file's own time can be old, a folder's counts too. That is the folder a deleted or renamed file left, and the folder
  holding an untracked or added one. A status or a time that cannot be read counts as changed now. A sprint's hold has no time limit.
  A hold that has stood past the cap puts one board card (`rotation held: uncommitted work in ...`) up. Typing `rotate now`
  ends the hold (logged `rotation hold overridden by rotate now`), and so does a builder that commits.
- **A worktree list that cannot be read** (git fails, or `<home>/worktrees.json` is not valid) holds a managed window too.
  The log line is `rotation held: the worktree list, which cannot be read`. It adds `(worktrees.json is not valid)` when
  that file is the cause. The hold has no time limit: it ends when the list can be read again or you type `rotate now`. A sprint reads such
  a list as no work, and a folder outside git or a repo where git lists no linked worktree holds nothing.
- **No new work while due.** The dispatch gate is `scripts/dispatch_guard.py`, on the tool calls
  `Agent` and `Workflow`. It refuses a lead's new agent, a fork included, and its new workflow. So running work finishes
  and no more is admitted.
  In a managed window with a live driver the refusal starts in any of these cases:
  - at the second ask,
  - when a hold on subagents, a workflow or uncommitted work has started,
  - while the last turn end saw a workflow running (its restart row written or not),
  - once `ROTATE` is written.

  The turn after the first ask is where the window checkpoints, and may still dispatch a helper. A plain window, which
  counts no asks, is refused while it is due. Never refused:
  - a worker's own calls (they carry `agent_id`),
  - a sprint session,
  - a linked worktree,
  - any call while a typed `hold rotation` stands.

  An unreadable pending record also lets the call through. The refusal says so and names `hold rotation`, and the status
  line says so until `ROTATE` is written. The gate does not cover:
  - `SendMessage` resuming a finished worker,
  - a shell's `claude -p`,
  - a session opened above the repo root,
  - the turns before the second ask.
- **Inventory.** The checkpoint carries a `## Background inventory` table, one row per background item. Its columns are:
  - `kind`: `subagent`, `workflow`, `watcher` or `run` (a `workflow` row only for one still running, and one for a
    finished run is refused),
  - `order/slice`,
  - `worktree`,
  - `branch`,
  - `last commit`,
  - `model`,
  - `effort`,
  - `still valid if`,
  - for a watcher or a run, its `command`.

  A subagent holds the rotation. A watcher (a background shell polling something) does not. A run (a sprint or a
  local-dispatch run) does not and is never restarted. A `ROTATE` can be written over a live item with no complete row, or
  over a live subagent. The turn-end hook removes such a `ROTATE`, and the session is
  sent back, at most twice for a missing row. The driver removes it again before it closes the session. Each removal is logged `rotation refused (...)`.
  `compact_restore.py inventory check orchestrator|assessor` runs the same test.
- **Read-back.** The turn-end hook removes a `ROTATE` written while the resume file, as it stands, has no read-back. The
  read-back record, `<home>/managed/READBACK-<role>`, names the content and is at most an hour older than the signal, and a
  new session starts with none. The hook removes such a `ROTATE` at most twice. Then the signal stands and the log says
  `read-back skipped`: a stale resume is better than a stuck window. `rotate now` asks for the read-back and is never
  refused for it, and the driver's own check never refuses for it.
- **Re-dispatch.** The fresh session's first prompt carries what `compact_restore.py inventory plan <role>` says of each row:
  - A subagent is **re-dispatched** when its order is open, its worktree has no hand-back and its branch is
    unmerged. It gets the same model and effort, and is briefed with the order plus what the branch already holds.
  - Any other subagent row is **stale** and goes to the board as a card (the plan does it with `--card`, and the driver
    does).
  - A watcher restarts only if its target (`pid:N`, `order:WO-N`, `branch:NAME` in its `still valid if`) still runs.
  - A run is followed, never restarted.
  - A `workflow` row is **cut** (only a typed `rotate now` rotates over one). The fresh session is told not to assume
    the workflow can resume, and the board gets a card.
- **What survives a close.** The close ends the session's process tree. A process is in it only if it was made after its
  parent, never by parent number alone. So a plain background shell of the session dies with it.
  Seen in a real session on the installed client: a run survives when its starter process exits after starting it.
  That is how `gitos-sprint.py --window` (a new console) and `local_dispatch.py run --detach` start theirs. The same sprint started in the session's own shell dies with it, and the
  sprint driver says so when it finds the session's marker.

At each rotation the driver also runs the memory keeper's check and reads its plan (read only: it applies and posts
nothing). The next window's start line says how many suggestions wait and how to review them (`references/upkeep.md`,
*When it runs*).

The driver clears these before every launch: both ROTATE files, the holds' records and the window's `SESSION`, `TURN` and
`TYPED` files. It never removes a record of a forced close. After a compaction, the restore hook prints the role's own
resume file into the window, with the family line. In the side assessor it also prints the open asks.

### Forced close

A due rotation is otherwise only a request: the driver closes on `ROTATE`, which only the model writes. So a managed driver
closes a due window with no `ROTATE`, and without the read-back, when **all** of these hold. Anything unread, missing or in
doubt leaves the window open.

1. The pending record is the current session's, or names none. `<home>/managed/SESSION-<role>` names that session:
   - The driver's first prompt creates it (which also proves the prompt hook runs).
   - `/clear` and `/resume` move it, and so does the first prompt of a new session in the window's own client, as after
     `/branch`.
   - A branch is followed from that first prompt, which keeps the due rotation and its count. `/clear` and `/resume` drop
     it unless `rotate now` asked for it.
   - A move drops the session-before's hold records on subagents and uncommitted work.
   - Without the file nothing is forced and nothing is killed: a `ROTATE` still types `/exit`.

   A `claude -p` run inside the window is asked nothing and writes none of these files. That holds also when it is started
   with `--resume` or `--continue`, the latter under the window's own session id. It is told by the client processes between
   the hook and the driver (two or more, where the window's own has one). The process is known by the name `claude`.

   A resume, or a prompt of another session, whose processes cannot be read moves nothing. It leaves the
   window in doubt (`managed/UNSURE-<role>`). Then no turn end stands, no close is forced and no session is killed after its own `ROTATE` either,
   until `/clear` or a relaunch. So does a resume, or a prompt of another session, in a window whose client the driver's
   first prompt could not count (no `managed/COUNTED-<role>`).
2. The turn is over, by positive proof. It takes all of these:
   - a turn-end stamp of that session (`TURN-<role>`, written when the `Stop` output continues nothing and removed by the
     next prompt) at least 60 s old,
   - a still log,
   - in that log, the client's row after the `Stop` hooks with no continuation and no new turn after it.

   A quiet log alone proves nothing.
3. Either of these is true:
   - that turn end found nothing holding and the window has been asked 3 times,
   - 30 minutes have passed since the later of that turn end and the driver's first check that found nothing holding. The second case needs no ask: an idle
   window counts none.
4. Nothing holds now, and every source answered: the task list from that turn end, the hold records and git. A client that sends no
   task list is never closed this way. A workflow holds here whatever restart row it has, and only the typed `rotate now`
   cuts it. A landing holds too: the merge lock held by this window's session, for 1800 s from its `since`. Nobody
   overrides it.
5. A relaunch is allowed (`--max-rotations`, the assessor's sprint check).
6. The record was written and read back.

From the third ask, with nothing holding, the ask and the status line say when the window closes. They say that the window closes about a minute
after the turn ends, unless `hold rotation` is typed. Before the third ask, they say that 30 idle minutes close it. No close is named
while a workflow runs or the window is in doubt.

**The record** is `<home>/managed/CUT-<role>-<UTC time>.md` (git-ignored, never overwritten). It holds:

- why and when,
- whether the resume file was read back,
- the old session's transcript,
- the operator's last 20 prompts, each cut at 2000 characters. A repeated one takes one place, and a listed
  scheduled wake's prompt is not one of them,
- every task with its command as the client sends it (up to 1000 characters),
- every scheduled wake the last turn end saw,
- each open order's worktree.

If a turn runs after the record is written (a prompt got in ahead of `/exit`), a second record follows. It is written
once the session has left. It holds what that turn typed and left running, or says that the tasks are unknown. The closing session's
own read-back leaves its records unread, for the next one. Every later launch names each unread record in its first prompt,
to be read before the resume file. A successful `read-back <role>` renames it to `*.read.md`. The log line says
`forced close`, whether the resume file was read back, and where the transcript and the record are.

A due window can be idle 30 minutes and still open for a reason that is not a hold. It gets one board card naming
the reason. Such reasons are no proof of the turn's end, no task list, a refused relaunch, or a record that cannot be written.
A fault in this code leaves the window open, with one card. A log that ends in an open tool call is not idle. No such card is sent while the call runs (a question or
permission dialog that waits on one counts too).

**Accepted losses.**

- A turn that never ends is never rotated. After an interrupt or an API error the window waits for the next turn end.
- A background shell (a sprint or a local run started in this window too) and a scheduled wake die with the close. The
  record lists them.
- On a client whose process is not named `claude`, a `claude -p --continue` run inside the window is not told apart from it.
  Its prompt is kept as the operator's words, and it can take the window's turn stamp and its ask.
- A client that is named `claude`, run inside such a window, is not told apart either. Its prompt under a new session
  id, and its start with `--resume`, only leave the window in doubt until `/clear`. The operator's own `/resume` there
  does the same.

### Rotate now

Three ways to ask for a rotation at the next turn end:

- Type exactly `rotate now` in the window (case and a final `.` or `!` aside). The session replies one line. Typing also
  wakes a quiet window, so the notice is a chat line.
- `python <skill>/scripts/compact_restore.py rotate orchestrator|assessor [root | --home H]`.
- The board: **Managed windows -> Rotate now** on the window's row. The button runs the command above and has the same
  effect whenever it is enabled. It is disabled while the board shows a rotation pending. The board shows a due rotation as pending until the
  session has been asked 3 times, and one marked `rotate now` at any count.

The command and the button leave the quiet flag as it is. All three end a subagents' hold and a hold on uncommitted work.
The command and the button wait for a running workflow and for a typed `hold rotation`. The typed words rotate over the
workflow and lift the hold.

A request is refused in any of these cases:

- the window is not running (no live lock),
- a rotation is under way,
- the pending rotation is already marked `rotate now`.

Any other pending rotation takes the mark and keeps its count of asks. A request from the
command or the board is taken by whichever session of that window reaches its next turn end, also after `/clear`. These
stay with the session they were made in:

- the count of asks,
- the reason,
- a quiet window's card request,
- the typed words' cut of a running workflow.

A new session that takes the mark has been asked by `rotate now` alone.

## Quiet mode

While `<home>/managed/QUIET-<role>` exists, a hook gives the window the quiet directive on every prompt and at a fresh
start. Each reply is the marker line only (`[gitos · <role> · <focus> · quiet]`). Anything for you goes to a board
card, and a rotation notice goes to a board card and the log. The marker always stays. The flag is a file, so it survives
compaction, rotation and a driver relaunch.

- **Set:** use any of these:
  - type exactly `quiet` (case and a final `.` or `!` aside, and "be quiet" does not count),
  - `python <skill>/scripts/compact_restore.py quiet orchestrator|assessor on [root | --home H]`,
  - the board's Quiet button.

  The session also sets it by rule when work gets under way (`references/roles/orchestrator.md`,
  `references/roles/assessor.md`).
- **Clear:** type anything else to that window (it wakes only that window), or use the same command with `off`, or the
  board's Wake button. These do not clear the flag:
  - the drivers' own prompts,
  - a message another session sends it (a message shaped like a side-assessor ask, or opening with an inbound-message
    wrapper, counts as another session's),
  - an agent's or task's report,
  - a scheduled wake listed at the last turn end.

  A scheduled wake's prompt arrives bare and is told by that list alone. So the flag stays when your typed words equal a
  listed wake's prompt. It also stays when they begin with the listed part of a cut one. Some wakes are not told from
  that list, and such a wake reads as typing and clears the flag. That is so with no live driver, no session on record, or another prompt
  since that turn end.
- **Side assessor:** its driver sets the flag at every side launch, so the window starts quiet and an ask does not wake it.
  Its rulings go out as tool calls (`SendMessage`, `record-ruling`), not chat. The board's Managed windows row for it has
  the same Quiet / Wake button.

`python <skill>/scripts/compact_restore.py windows [root | --home H]` prints both windows' state as JSON (running, pid,
quiet, pending, rotating, rotations, resume file and age). The board's Managed windows page reads the same.

## Setup

1. The installed skill (`~/.claude/skills/gitos`) must carry this engine. The hooks run from the skill's copy of
   `scripts/compact_restore.py`, so update the skill after an engine change.
2. Once per repo: `python <skill>/scripts/compact_restore.py install [root]`. It registers the `SessionStart`, `Stop`
   and `UserPromptSubmit` hooks in the repo's `.claude/settings.json` (an older registration is widened in place). The
   preflight refuses a launch when the hook is missing.
