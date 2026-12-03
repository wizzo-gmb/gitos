# Local model implementer

Opt-in. One work order's implementer can run on a model server of the operator's own (llama.cpp, vLLM, a gateway) while the
orchestrator stays on its frontier model. Absence is the normal case: with no `~/.claude/gitos-local.json`, nothing changes and
nothing is printed. The engine names no server, model or address; those live only in the operator's config.

## Configuration

Two plain JSON files, set from the board's Models page or `python <SKILL_DIR>/scripts/local_dispatch.py set` (`settings` shows them):

- **Machine**, `~/.claude/gitos-local.json`: `{enabled, base_url, model, api_key?, thinking, max_tier, slots, max_turns?, timeout_s?}`.
  `max_tier` is `light` (default) or `standard`; `slots` defaults to 1 and is machine-wide. The key is write-only: no command or
  log shows it.
- **Repo**, `<home>/local.json`: `{mode: "inherit" | "off" | "default-local"}`; a missing file is `inherit`.

`local_dispatch.py set --unset KEY` (repeatable) removes a machine setting so its built-in default applies again (e.g. `max_turns` 150, `timeout_s` 3600). An unknown key is refused. `settings --json` lists the keys at their default in a top-level `default` list.

## When an order routes local

Local is enabled for the repo AND (the operator says "local" for that order OR the repo mode is `default-local`) AND the tier
the orchestrator picked is at or below `max_tier`. Nothing else routes an order local. A deeper order never goes local, even
when asked: the orchestrator says so in one line and dispatches normally.

The dispatch marker carries the tier plus `local`, e.g. `[gitos · orchestrator · WO-007 dispatch · light: local]`. Local is where
the work runs, not a fourth tier, and a local worker's effort is its `thinking` setting. A local model sits outside the frontier
ranking in `model-optimization.md`; that rule and the dispatch guard still govern frontier dispatches unchanged.

## Thinking

`thinking` is `off | low | medium | high | <token cap>`, default `low`: low 2048, medium 8192, high 16384 tokens; a raw cap is
1024 to 31999. The number is sent in `CLAUDE_CODE_EXTRA_BODY` as `thinking.budget_tokens`, because Claude Code ignores
`MAX_THINKING_TOKENS` for a model name it does not recognise. A server can also cap it on its own side, for example llama.cpp
`--reasoning-budget`; the Test button reports whether the server honoured the cap (an estimate from the thinking length). The
server must speak the Anthropic Messages API; the Test says so when it answers only the OpenAI API.

## Permissions

The headless run uses `--permission-mode acceptEdits` and an explicit `--allowedTools` list (read, edit, `git status|diff|log|show|rev-parse|add|commit`,
and `python`, `python3`, `py`). It never uses `bypassPermissions` or `--dangerously-skip-permissions`, and the operator's user
settings are not loaded, so a broad rule of theirs cannot widen the list. State this plainly: the list includes `python *`, and in
practice that allows any command (a script can run anything). Non-python test runners (npm, cargo, go, pytest as a bare command) are
not in the list. Operator decision 2026-12-02: kept as built. Pushes, resets, merges, rebases and worktree changes are denied.

## Runs and failures

- `dispatch WO-NNN[/SN] <home> --tier <tier>` makes the worktree, writes a dispatch record tagged `local` and runs the headless
  `claude -p` until it exits; `--detach` returns at once. `status` lists runs, `stop` ends one. A detached run shows `lost` after
  a reboot (its supervisor is gone).
- Server down: exit 3, nothing is made. One line to the operator and the offer of a normal dispatch. No silent fallback.
- Exit codes: 0 done, 1 refused or failed, 2 usage, 3 server down, 4 run failed, timed out or stopped. A second dispatch over the slot
  limit is refused.
- A local landing gets the same verify as any: read the diff, the orchestrator's full selftest, adjudicate the notes, resolve.

## What it never does

Turns on by itself, falls back silently to another model, runs a deeper order, uses the frontier effort scale, writes the key
anywhere but the machine config, or lands and resolves an order on the worker's word.
