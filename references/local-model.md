# Local model implementer

Opt-in. One work order's implementer can run on a model server of the operator's own (llama.cpp, vLLM, a gateway). The
orchestrator stays on its frontier model. The run opens in its own terminal window, as a sprint does, so the operator can watch it. Absence is the normal case: with no `~/.claude/gitos-local.json`, nothing changes and
nothing is printed. The engine names no server, model or address. Those live only in the operator's config.

## Configuration

Two plain JSON files, set from the board's Models page or `python <SKILL_DIR>/scripts/local_dispatch.py set` (`settings` shows them):

- **Machine**, `~/.claude/gitos-local.json`: `{enabled, base_url, model, api_key?, thinking, max_tier, slots, max_turns?, timeout_s?, context_window?, compact_at?, close_when_done?}`.
  `max_tier` is `light` (default) or `standard`. `slots` defaults to 1 and is machine-wide. The key is write-only: no command or
  log shows it.
- **Repo**, `<home>/local.json`: `{mode: "inherit" | "off" | "default-local"}`. A missing file is `inherit`.

`local_dispatch.py set --unset KEY` (repeatable) removes a machine setting so its built-in default applies again (e.g. `max_turns` 150, `timeout_s` 3600). An unknown key is refused. `settings --json` lists the keys at their default in a top-level `default` list.

### Several endpoints

The machine config can list more than one server with the optional `endpoints` key — a JSON list, each entry
`{name, base_url, model, api_key?, thinking?, max_tier?, slots?, context_window?, compact_at?}`. `name` is required. It is 1–32 of
`[a-z0-9_-]`, starts with a letter or digit and is unique, and `default` is not a listed name. `base_url` and `model` are required per
endpoint.

**Each endpoint holds its own settings.** A new one takes the built-in default for every key not given. No key means the endpoint runs
keyless. Changing one endpoint, the top-level values included, changes no other. A file written by an earlier version may leave
`thinking`, `max_tier`, `slots` or `api_key` to the top level. Such a file is read as before (the top-level value, then the built-in).
The first `set` that writes the file puts each endpoint's resolved values into its own object (an unset key as the empty one).
That happens in the same write, so nothing resolves differently. A key shared that way is then each endpoint's own copy: rotating it means setting it on each.
`context_window` and `compact_at` describe the model on that endpoint's own server. So they come only from the endpoint's own object.
Where they are unset there, the window is read from that endpoint's server at dispatch. The floor and pair checks apply to the endpoint's own
values. `enabled`, `max_turns`, `timeout_s` and `close_when_done` are settings of every run and stay top-level only. An endpoint
object carrying one is refused by name.

The top-level `base_url`+`model`, when both are set, is an endpoint named **`default`**, first in the list ahead of any listed
endpoint. A config with no `endpoints` key has only this endpoint and behaves exactly as before. A config may also leave the
top-level pair empty and use only `endpoints`.

`slots` is **per endpoint**. The registry stays one folder and one lock. Each slot file records its `endpoint`, and a file with no
`endpoint` — an older version — counts against `default`. `dispatch` walks the endpoints in listed order and takes the first that
meets all of these:

- it allows the order's tier
- it has a free slot
- it answers
- it does not refuse its window.

`dispatch` prints one line that names the endpoint taken
and those skipped (`local: endpoint gpu2 (qwen-x at http://...); skipped gpu1 (full), gpu3 (down)`). A window refusal on the walk
skips that endpoint with reason `window`, named in the same line. Such a refusal is the endpoint's own `context_window` that its server does not back, or a reported window below the floor.
`--endpoint NAME` pins one, where the same refusal refuses the dispatch. When none is left:

- every endpoint skipped for tier: the refusal names the highest `max_tier`
- every endpoint skipped for its window: the refusal names each problem
- any skipped as down and none for another reason: exit 3 with the server line
- otherwise: the no-free-slot refusal lists each endpoint's use.

The "already has a local run in progress" check stays across all endpoints.

`set --endpoint NAME KEY=VALUE ...` sets keys on a listed endpoint, creating it when new. A new endpoint needs `base_url` and
`model` in the same call. `context_window`/`compact_at` are checked against the endpoint's own values only. `--unset KEY` with
`--endpoint` returns that endpoint's key to the built-in default:

- `context_window`/`compact_at`: unset, that endpoint's server reports the window
- `base_url` and `model` have no default and cannot be unset.

`set --remove-endpoint NAME` deletes that endpoint. `--endpoint default` (or no `--endpoint`) addresses the top-level pair. `test` tests every
endpoint in order, one block each, exiting 0 only if all pass (`--endpoint NAME` tests one). `--url`, `--model` or `--key-stdin` without `--endpoint` is one test of those values over the top-level ones, not a walk. A saved key is sent only to the address it is saved with. So a different `--url` gets no key unless one is typed, and the result says so (with no `--model` it then uses the server's first). `status` names each run's endpoint and
summarises slots per endpoint (`gpu1 1/1, gpu2 0/2`).

The board's **Local model card** (Models page, `#/settings/models`) shows the **Endpoints** right under the on/off switch (the
section folds, and the browser remembers that). The section shows one card per server, `default` first. A card shows that endpoint's own values and has
Test (on the saved values), Edit and Remove. Remove is asked once, in the page. `default` has no Remove. Edit opens the same form on every card. The form has:
server URL, model (with the server's list after a Test),
thinking, highest tier, slots, context window, compact at and API key. The form's
Test tries what is typed for that endpoint. Its Save changes that endpoint only. **+ Add local model** opens the form with the
built-in defaults and no key. With no server saved yet, the first one is stored as `default`. **Test all** walks the pool. Max
turns, timeout and close-when-done are under **Run settings (every endpoint)**. The card's own Save covers the switch, those and
this repo's mode. Everything goes through `local_dispatch.py`. The board never opens the machine file. A key is write-only:

- its field is never filled (empty on add means no key, empty on edit keeps the stored one)
- `settings --json` reports an `endpoints` list with `api_key` only as `set`/`unset`
- no reply, page state or command line carries it.

Saving a changed server URL keeps
the endpoint's key, and the form says so.

## When an order routes local

An order routes local when all of these hold:

- local is enabled for the repo
- the operator says "local" for that order OR the repo mode is `default-local`
- the tier the orchestrator picked is at or below `max_tier`.

When the config lists `endpoints`, `max_tier` is per endpoint (each endpoint's own `max_tier`).
So a deeper order can still route local to an endpoint that allows it. Nothing else routes an order local. A deeper order never
goes local, even when asked: the orchestrator says so in one line and dispatches normally.

The dispatch marker carries the tier plus `local`, e.g. `[gitos · orchestrator · WO-007 dispatch · light: local]`. Local is where
the work runs, not a fourth tier, and a local worker's effort is its `thinking` setting. A local model sits outside the frontier
ranking in `model-optimization.md`. That rule and the dispatch guard still govern frontier dispatches unchanged.

## Thinking

`thinking` is `off | low | medium | high | <token cap>`, default `low`: low 2048, medium 8192, high 16384 tokens. A raw cap is
1024 to 31999. The number is sent in `CLAUDE_CODE_EXTRA_BODY` as `thinking.budget_tokens`, because Claude Code ignores
`MAX_THINKING_TOKENS` for a model name it does not recognise. A server can also cap it on its own side, for example llama.cpp
`--reasoning-budget`. The Test button reports whether the server honoured the cap (an estimate from the thinking length). The
server must speak the Anthropic Messages API. The Test says so when it answers only the OpenAI API.

## Context and compaction

For a model name Claude Code does not recognise it assumes a large window and compacts late. So a long run can outgrow the window
your server really has and fail mid-order. Two optional whole-token settings put your own numbers in place. The engine has no
built-in window and names no model or server:

- `context_window`: the model's real window. Normally **leave it unset**: dispatch reads the window from the server (below). When set, the run
  gets `CLAUDE_CODE_MAX_CONTEXT_TOKENS` with it.
- `compact_at`: where Claude Code compacts, passed as `CLAUDE_CODE_AUTO_COMPACT_WINDOW`. Unset while `context_window` is set, it is
  75% of the window. It must be below `context_window` and at least 66000. A smaller value is refused rather than
  silently raised. The reason is that Claude Code does not compact earlier than about 66000
  whatever it is given (probed on 2.1.335). In that probe, points of 1000 to 60000 all fired at 65000 to 67000 tokens. Both are checked against each other when either is set.
- `context_window` itself must be at least 66000, for the same reason. With a smaller window Claude Code would not compact until
  after the server had already refused the request. `set` refuses it and dispatch refuses to start on a stored value below it.
  Models with a window that small are not supported for local runs.
- Neither is passed while there is no window at all (unset and the server reports none). Dispatch then prints one line saying compaction
  will use Claude Code's guess. Claude Code still logs its own unrecognised-model notice either way.

**The window comes from the server** (WO-199/R5). At dispatch, visible or headless, an unset `context_window` is read from the server, on any
engine. Then:

- dispatch prints `local: window N (from <source>)`
- the run record keeps `window` and `window_source`
- a visible run's log carries the same line
- compaction is `compact_at` or 75% of that window, with the 66000 floor unchanged (a server that reports less is refused, naming the source).

A `context_window` that is set must equal what the server reports. When they differ, dispatch is refused naming both, and the way out is to unset the
setting or set the reported number. The setting is for a server that reports nothing, and that is the only case where a set value is used without a
check. `test` prints the same value and source and never writes the setting. `settings` says whether the window is set or read from the server
(`window_mode` `set` or `detect` in `--json`).

The probes are read-only and tried in this order. The first whole positive number wins and the source is named. Each has a short timeout (4 s). Each of these is "no answer", never an error:

- a 404
- an error status
- a body that is not JSON
- a value that is not a whole number.

A per-slot value is preferred over a
total. A total is divided by the server's slot count when that is more than one. The source then reads `<path> / N slots`. The slot count is
`total_slots` or `n_parallel` of `/props`, else the length of `/slots`.

| Order | Source | Field | Engine | Kind |
|---|---|---|---|---|
| 1 | `/slots` | `[].n_ctx` (the smallest) | llama.cpp and servers shaped like it | per slot |
| 2 | `/props` | `default_generation_settings.n_ctx` | llama.cpp and servers shaped like it | per slot |
| 3 | `/v1/models` | `data[].meta.n_ctx` of the chosen model | servers shaped like llama.cpp that report their window there | total |
| 4 | `/health` | `max_context` | servers that report the window they started with there | total |
| 5 | `max_model_len` (`/v1/models`) | `data[].max_model_len` of the chosen model | vLLM | per request |
| 6 | `/api/v0 loaded`, else `/api/v0/models` | `data[].loaded_context_length`, else `max_context_length` | LM Studio | per request |
| 7 | `/info` | `max_total_tokens`, else `max_input_tokens` | text-generation-inference | per request |
| 8 | `/api/ps` | `models[].context_length` of the chosen model | Ollama | per request |
| 9 | `/api/show num_ctx`, else `/api/show` | `parameters` line `num_ctx N` (POST), else `model_info.*.context_length` | Ollama | per request |

Engines with a different route report nothing and keep working with `context_window` set by hand. These caveats keep a window from being trusted past what
the engine says:

- Only the llama.cpp-shaped answers (rows 1 to 4) were captured from a real server. Rows 5 to 9 follow the engines' documented formats
  and are fixture-tested only.
- LM Studio's and Ollama's last fallbacks (`max_context_length`, `model_info`) are the model's trained maximum. That maximum can be
  larger than what the server loaded (a smaller `loaded_context_length` or `num_ctx` wins when it is given). If a run overflows, set `context_window`
  to what the server really loaded.
- A server that reports its total across slots in a field not listed here is read as a per-request value.

## Permissions

A headless run uses `--permission-mode acceptEdits` and an explicit `--allowedTools` list (read, edit, `git status|diff|log|show|rev-parse|add|commit`,
and `python`, `python3`, `py`). It never uses `bypassPermissions` or `--dangerously-skip-permissions`. The operator's user
settings are not loaded, so a broad rule of theirs cannot widen the list. State this plainly: the list includes `python *`, and in
practice that allows any command (a script can run anything). Non-python test runners (npm, cargo, go, pytest as a bare command) are
not in the list. Operator decision 2026-12-02: kept as built. Pushes, resets, merges, rebases and worktree changes are denied. A headless
run is refused a command outside the list (nobody is there to answer).

A visible run takes a sprint's permissions (operator ruling 2026-12-03, WO-199/R2: "copy whatever settings we have for the sprint runs"). It passes no
`--allowedTools` and no `--setting-sources`, so the operator's own user, project and local settings (their allow rules) apply, as in
`gitos_supervisor.build_command`. The permission mode is the one difference: it is passed explicitly, `acceptEdits`. The reason: with no mode passed, the session
starts in the operator's default. That default is auto mode, whose safety classifier needs Anthropic's servers and blocks on a dialog when the model is local (WO-199/R3). The deny list (push, reset, clean, rebase, merge, worktree, checkout, switch) is kept, and
`bypassPermissions` is never used. This reverses, for visible runs only, the choice above to leave the operator's settings out, because the
operator is watching. The visible prompt tells the model to run commands from the current folder (never `git -C <path>`), one plain command per
call (no `&&`, `;`, `$(...)`). That way the operator's allow rules match. A command they do not allow is a question in the window. A run waiting on one
has not ended: answer it or close the window.

**What a visible run takes from the operator's settings, and what it never takes** (WO-199/R3). Probed against Claude Code 2.1.336 with a recording
stub on 127.0.0.1 and a throwaway `CLAUDE_CONFIG_DIR`. Taken: permission rules, hooks and the rest of the files. Never taken: anything that
changes the request or the model shown. The probe found that a settings `env` block outranks the process environment:

- a settings `ANTHROPIC_BASE_URL` sent the request to another host
- `CLAUDE_CODE_EFFORT_LEVEL`, `MAX_THINKING_TOKENS` and `CLAUDE_CODE_EXTRA_BODY` there sent `output_config.effort: xhigh` and a 31999-token thinking budget
- a settings `ANTHROPIC_AUTH_TOKEN` replaced the credential.

So the child
environment alone is not enough. A top-level `effortLevel` is beaten by the child's `CLAUDE_CODE_EFFORT_LEVEL` and `model` by `--model`, but a
top-level `apiKeyHelper` adds a second credential header. The window therefore starts with `--settings <home>/local-runs/<order>.settings.json`
(the highest source the operator does not control). That file does these things:

- puts back every variable the headless environment sets
- blanks the request-steering names the operator's own settings files define (`ANTHROPIC_*`, `CLAUDE_CODE_*`, `MAX_THINKING_TOKENS`, found by name only)
- blanks a fixed list of provider and header switches
- sets `model`, `alwaysThinkingEnabled` (on only when `thinking` is not `off`) and `apiKeyHelper` (blank).

Not touched,
because these are harmless to the request: `forceLoginMethod` (probed: no effect with a token set), `language`, `outputStyle` and hooks. The last three change the
prompt text or add local actions, not the model parameters. The file never carries the API key. With a key the credential rides in the
process environment only, and a run is refused when the operator's settings define their own `ANTHROPIC_AUTH_TOKEN`. A visible session gets exactly one
credential, `ANTHROPIC_AUTH_TOKEN` (both set shows an "auth may not work" warning and an approval question for the key in the window). The headless
run keeps both (`x-api-key` and `Authorization`), because a server that checks only `x-api-key` would otherwise refuse it. A keyed server must accept
`Authorization: Bearer` for a visible run.

**The effort a visible window shows and sends** (WO-199/R4). Probed the same way. The status line's JSON and the window's own header and footer were
read through a pseudo-terminal. Left at `CLAUDE_CODE_EFFORT_LEVEL=auto`, a model Claude Code does not know reports an effort of `high` to the
status line. Yet the request carries no effort at all. So a footer read `high` for a config whose `thinking` was `medium`. A visible window
therefore sets the effort from the config's `thinking`. `low`, `medium` and `high` map to the same word. A token count
maps to the nearest of them:

- up to the `low` budget is `low`
- up to the `medium` budget is `medium`
- above that is `high`.

The effort is set as `CLAUDE_CODE_EFFORT_LEVEL` in the process
environment and in the `--settings` override's `env`. The variable beats a `--effort` flag, so a flag would add nothing. The effort is also set as the override's
top-level `effortLevel`. The operator's own effort variable or `effortLevel` never wins. The window's header then reads `<model> with <level>
effort`, the footer `<level> · /effort`, and the status line's `effort.level` is the same level. The request carries `output_config: {effort:
<level>}` beside the `thinking` budget. A local server must ignore or accept that field. It is the only request field a visible run adds
over a headless one. `thinking: off` keeps `auto`: no thinking field and no effort field in the request, and the window's header and footer show no
effort. A custom status line that reads `effort.level` still gets the default `high`. Claude Code fills that in, and the only values that change it
make the request carry an effort. So it is left, and is not a claim about the request. The headless run keeps `auto` (it has no footer and its
request never carried an effort), so nothing in it changed.

**A visible run never edits the main checkout** (WO-199/R6). Probed against Claude Code 2.1.336 with a recording stub that played scripted tool
calls. Also probed once in a real window through a pseudo-terminal. `acceptEdits` approves an edit only inside the session's folder and its `--add-dir`.
So an edit of the main checkout's copy of the order (the prompt's absolute paths point there) was a question in the window. The run's own
`local-runs` folder, which is the `--add-dir`, was writable. The `--settings` override now carries `permissions.deny` with one rule,
`Edit(<folder>/**)`. That rule adds to the operator's own rules and never replaces them. `Edit` is the form that works: it refuses Edit, Write and
NotebookEdit alike (a `Write(...)` rule matched nothing). An Edit rule did not stop Read, which stays allowed. The folder is written with
forward slashes (`C:/x/repo/**`). Backslashes and `//c/x/repo/**` also work. `//C:/x/repo/**` and `/C:/x/repo/**` match nothing. So the rule
is never written in those forms. The rule holds whichever slash style or letter case the model uses and against `..` detours. A rule for `repo` does
not touch the sibling `repo.worktrees`. Parentheses in the path are escaped. The denied folder is the main checkout. When the worktree is
inside it (the legacy `.claude/worktrees` layout), the denied folder is the checkout's `.gitos`, or, failing that, the run's `local-runs`. A rule never covers the
worktree. A refused edit is a tool error to the model (`File is in a directory that is denied by your permission settings`) with no question to the
operator. The model's retry on the worktree path goes through. The visible prompt names the worktree copy of the order (or the slice file) as the
one file for the Implementer notes. Not covered: a Bash redirection into the main checkout is a Bash permission matter, not an edit rule.
Headless is unchanged: it passes no `--add-dir`, so `acceptEdits` already refuses anything outside the worktree.

## Runs and failures

- `dispatch WO-NNN[/SN] <home> --tier <tier>` makes the worktree, writes a dispatch record tagged `local` and **opens the run**. The run is an
  interactive Claude Code session in its own PowerShell window (the sprint's launcher, `gitos_supervisor.launch_window`, Windows only).
  The window is titled `gitos local <order> on <model>`. `dispatch` returns once the session has started. The worktree, environment (the context variables
  included), model and prompt are the same as for a headless run (permissions: a sprint's, see Permissions). The prompt is a file the session is told to read first (a command
  line cannot carry it). `status` lists runs, `stop` ends one. The key is read by the window's driver from the machine config. The key is
  not in the title, any command line, the record or the log. A first window may ask once to trust the folder or accept the API key:
  answer it there. The dispatch waits up to 45 s for the session to start and says so if it does not.
  The visible prompt is quiet like a sprint window: every text reply between tool calls is the marker line alone. The final message is at most five lines (the headless prompt is unchanged).
- **How a visible run ends.** An interactive session idles at its prompt when it finishes, so the end is not the process exit. The
  window's driver reads the session's own record (its transcript JSONL, the file a sprint's driver watches). It calls the run ended when both of these hold:
  - the last turn ended with no tool call pending
  - the record has been still for the supervisor's quiet time (a reply is never cut).

  The state comes from `classify_end`, the same classifier as below, from the last assistant text. The state is `done`, or `context-full` /
  `server-lost` / `failed` when the last turn is an API error the session wrote. A session that exits on its own is read the same way
  (a clean exit before a finished turn is `stopped`). The state and the freed slot are recorded while the window is still open. So the
  board card and `status` say `done` without the operator closing anything. The session stays at its prompt to be read, and `/exit`
  closes the window. Closing the window mid-run leaves the record `lost`.
- **A done window closes itself.** Machine setting `close_when_done` (whole seconds, built-in 10, `0` = never, set with `set close_when_done=N` or the
  board's Local model card, and shown by `settings`). Only a run recorded `done` closes:
  1. the window prints `local: closing in N s (close_when_done)`
  2. it waits
  3. it closes the session with the supervisor's own `close_session` (`/exit` typed once it is idle, the process tree killed only if that fails)
  4. the driver, so the window, exits 0.

  The record stays `done`. It is saved before the wait, and the close never rewrites it, so it
  is never `lost` or `stopped`. The window stays open for every other end (`failed`, `context-full`, `server-lost`, `stopped`, and a
  `max_turns` stop), to be read. The wait is cancelled when the operator goes on with the session (its record grows) or presses Ctrl-C in it.
  Headless is unaffected. A test seam, `GITOS_LOCAL_EXIT_FILE`, replaces typing `/exit` into the console (`GITOS_LOCAL_EXIT_WAIT_S` shortens its wait).
- **No time limit when watched.** `timeout_s` applies to `--headless` only. An operator who can see a stuck tool or a looping model
  stops it (close the window, or `stop` / the card's stop). `max_turns` is the backstop in both. Headless passes `--max-turns`. A visible
  session has no such option, so the driver counts assistant turns in the record. Past `max_turns`, it kills the session and records
  `failed` ("max_turns N reached"). A visible run holds its slot until its end is recorded.
- `--headless` is the unattended form. It is the previous behaviour unchanged: `claude -p` with stream-json into the log, the key scrubbed from
  it, the `timeout_s` limit, run until it exits. `--detach` (headless only) returns at once. A detached run shows `lost` after a reboot
  (its supervisor is gone). Use `--headless` when no one is at the machine.
- **Started from inside a Claude session, a local run needs `--detach` (headless) or the visible window.** A run that is a plain child of the
  session's shell dies when the session closes. `--detach` starts it apart from the session. The visible window is its own console and
  survives too. Neither is the default for a bare headless start, so name one (an orchestrator's checkpoint records it as a `run` row in the
  `## Background inventory`, `references/orchestrator/checkpoint.md`).
- Server down: exit 3, nothing is made. One line to the operator and the offer of a normal dispatch. No silent fallback.
- Exit codes:
  - 0: done (visible: the window is up)
  - 1: refused or failed
  - 2: usage
  - 3: server down
  - 4: run failed, timed out or stopped.

  A second dispatch over the slot limit is refused.
- A run that ends badly is named, never `done`: `context-full` or `server-lost`.
  `context-full` means the result or the end of the stream says the request exceeded the context or prompt length.
  `server-lost` means the connection was refused, reset or lost during the run. `context-full` and `server-lost` are both failed, exit 4, and `status`
  shows the name. Matched on generic wording, context first. Anything else that fails stays `failed`. A clean exit is `done` whatever
  the stream mentions. In a visible run only the session's assistant text is
  matched, never the prompt it was given. `context-full` is the cue to set `context_window` and `compact_at`.
- A local landing gets the same verify as any: read the diff, the orchestrator's full selftest, adjudicate the notes, resolve.

## What it never does

It never does any of these:

- turns on by itself
- falls back silently to another model
- runs a deeper order
- uses the frontier effort scale
- writes the key anywhere but the machine config
- lands and resolves an order on the worker's word.
