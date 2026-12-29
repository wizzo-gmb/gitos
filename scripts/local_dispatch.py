#!/usr/bin/env python3
"""local_dispatch - run one work order's implementer on a model server of the operator's own, in a window the operator can watch.

Opt-in and invisible while off: with no `~/.claude/gitos-local.json` nothing here changes anything, and every command says "off".

    python local_dispatch.py settings [--repo HOME] [--json]
    python local_dispatch.py set [--repo HOME] [--key-stdin] [--endpoint NAME] [--remove-endpoint NAME] KEY=VALUE ...
    python local_dispatch.py test [--url URL] [--model M] [--thinking T] [--key-stdin] [--endpoint NAME] [--json]
    python local_dispatch.py dispatch WO-NNN[/SN] HOME --tier light|standard|deep [--endpoint NAME] [--headless [--detach]]
    python local_dispatch.py status [HOME] [--json]
    python local_dispatch.py stop WO-NNN[/SN] HOME

Two layers of configuration, both plain JSON:
  machine  `~/.claude/gitos-local.json`  {enabled, base_url, model, api_key?, thinking, max_tier, slots, max_turns?, timeout_s?,
                                         context_window?, compact_at?, endpoints?}
           `thinking` is off | low | medium | high | <token count>; `max_tier` is light | standard (default light); `slots`
           defaults to 1. `context_window` is the model's real window and `compact_at` where Claude Code compacts, both whole
           token counts the user sets for their own model (see "Context and compaction" in references/local-model.md); an unset
           `context_window` is read from the server at dispatch (WO-199/R5). The API key is write-only: no command prints, logs or returns it (`settings` shows set / unset).
  repo     `<home>/local.json`            {mode: inherit | off | default-local}; a missing file is `inherit`.

Several endpoints (WO-248): the optional `endpoints` key lists more servers, each `{name, base_url, model, api_key?, thinking?,
max_tier?, slots?, context_window?, compact_at?}`. An endpoint's settings are its own (WO-260): a new one takes the built-in default
for every key not given (no key: it runs keyless), and `--unset` returns a key to the built-in. A file written before that may leave
`thinking`, `max_tier`, `slots` or `api_key` to the top level: it is read as before (the top-level value, then the built-in), and the next
`set` that writes it first puts each endpoint's resolved values into its own object. `context_window` and `compact_at` describe the model
on that endpoint's own server (unset, the window is read from that server at dispatch); `enabled`, `max_turns`, `timeout_s` and
`close_when_done` stay top-level. The top-level `base_url`+`model`, when both are set, is an endpoint named
`default`, first in the list, and keeps the top-level window pair. `dispatch` walks the endpoints in order and takes the first that
allows the order's tier, has a free slot (a `slots` limit per endpoint over the one shared registry), answers and does not refuse its
window — a window refusal on the walk skips the endpoint with reason `window`; `--endpoint NAME` pins one, where a refusal refuses.
`set --endpoint NAME KEY=VALUE` edits one (a new endpoint needs `base_url` and `model` in the same call; the window pair is checked
against the endpoint's own values), `set --remove-endpoint NAME` deletes it, and `test` tests them all in order. `--url`, `--model` or
`--key-stdin` without `--endpoint` is one test of the typed values instead, and a saved key is never sent to a typed address other than its own
(nor is a saved model assumed there: with no `--model` the server's first is used).

`dispatch` refuses unless the machine switch is on, the repo mode is not `off` and the tier the order was dispatched at is at or
below `max_tier`; then (in this order) it checks the server answers, takes a slot, makes the order's worktree with `worktree.py new`,
writes a dispatch record tagged `local` to the log the canary's tier distribution reads, and starts the run in that worktree. By default
the run is an interactive Claude Code session in its own PowerShell window, opened through the launcher the sprint uses
(`gitos_supervisor.launch_window`), with a driver in the window (`_window`) that ends the run from the session's own record (see "A
visible run" below); `--headless` is the unattended form, `claude -p`:
its own environment (every inherited ANTHROPIC_* / CLAUDE_CODE_* variable dropped, the server, the model for every alias and for
subagents, the thinking budget), `--permission-mode acceptEdits` with an explicit `--allowedTools` list, the user's personal settings
files left out (`--setting-sources project,local`: a broad allow rule of the operator's must not widen the list), `--max-turns`,
`--output-format stream-json` into `<home>/local-runs/<order>.log`, and a time limit. It never passes `bypassPermissions` or
`--dangerously-skip-permissions`. A headless `dispatch` stays attached until the run exits (`--detach` returns at once and a supervising process
records the end); a visible one returns once its window's driver has started the session. `status` lists the runs and `stop` ends one.

A visible run: the session is the same worktree, environment, model and prompt as a headless one, but its permissions are a sprint's (no tool
list, no `--setting-sources`: the operator's own settings apply; the permission mode is an explicit `acceptEdits`, never the operator's auto
mode; the deny list stays; WO-199/R2, R3), but a `--settings` override file keeps those settings from changing the request (server, model,
thinking, effort, credential) and the session gets one credential, ANTHROPIC_AUTH_TOKEN (WO-199/R3); the same override denies Edit/Write on the main
checkout (`edit_deny_rules`, WO-199/R6) (the prompt is a file the
session is told to read, since a command line cannot carry it). The end of the run is not the process exit, because an interactive session
idles at its prompt when it finishes: the driver reads the session's transcript (Claude Code's own JSONL log, the file the sprint's driver
watches) and calls the run ended when the last turn is an assistant turn that ended (no tool call pending) and the log has been still for
`QUIET_SECONDS` of the supervisor; the state then comes from `classify_end` (`done`, or `context-full` / `server-lost` / `failed` when the
last turn is an API error). The window stays open for the operator to read; closing the session ends the driver. There is no time limit
(`timeout_s` is for `--headless` only); `max_turns` is counted by the driver from the transcript, because `--max-turns` exists only for
`-p`. The key is read by the driver from the machine config and only ever reaches the session's environment: it is not in the window's
title or command line, in the record or in the driver's log.

How the thinking budget reaches the server (probed against Claude Code 2.1.334 with a recording stub): for a model name Claude Code does not
recognise it sends `thinking: {type: adaptive}` and ignores the MAX_THINKING_TOKENS number, so a budget set that way never arrives. The
budget is therefore sent through CLAUDE_CODE_EXTRA_BODY (`thinking: {type: enabled, budget_tokens: N}`, merged into the request body);
`off` is MAX_THINKING_TOKENS=0, which omits the field; CLAUDE_CODE_EFFORT_LEVEL=auto stops Claude Code sending an `output_config.effort`.
A visible window instead sets CLAUDE_CODE_EFFORT_LEVEL to the level of the thinking setting (WO-199/R4, below in `effort_for`), so the window's footer and the
request both carry it; with `off` it stays `auto`.

Context and compaction (probed against Claude Code 2.1.335 with a recording stub): for a model name Claude Code does not recognise it
assumes a large window and compacts late. CLAUDE_CODE_MAX_CONTEXT_TOKENS sets the window it uses (the stream's `modelUsage.contextWindow`
shows it) and CLAUDE_CODE_AUTO_COMPACT_WINDOW sets the window its compaction point is taken from; both are passed only when
`context_window` is set or the server reports one at dispatch (`detect_window`: an ordered list of read-only probes for the engines'
usual shapes; the first whole number wins, a per-slot value beats a total, a total is divided by the slot count; the window and its source go in
the run record and the log). A set `context_window` that differs from what the server reports is refused. Claude Code raises a compaction point lower than about 66000 tokens to that, so `compact_at` below it is refused.

Exit codes: 0 done (headless: the run ended clean; visible: the window is up), 1 refused or failed (one line says why), 2 usage, 3 the
server did not answer (no worktree was made; offer a normal dispatch), 4 the run failed, timed out or was stopped (the log says which).
Test seams: GITOS_LOCAL_CLAUDE names the `claude` executable to run (a `.py` is run by this interpreter); GITOS_LOCAL_POLL_S and
GITOS_LOCAL_QUIET_S set how often a visible run's record is read and how still it must be. Stdlib only.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

CONFIG_NAME = "gitos-local.json"
REPO_FILE = "local.json"
RUNS_DIR = "local-runs"
SLOTS_DIR = "gitos-local-slots"
TIERS = ("light", "standard", "deep")
MAX_TIERS = ("light", "standard")
MODES = ("inherit", "off", "default-local")
LEVELS = {"low": 2048, "medium": 8192, "high": 16384}
MIN_BUDGET, MAX_BUDGET = 1024, 31999        # the Messages API floor; Claude Code's default max output is 32000
DEFAULTS = {"enabled": False, "base_url": "", "model": "", "thinking": "low", "max_tier": "light", "slots": 1,
            "max_turns": 150, "timeout_s": 3600, "context_window": None, "compact_at": None, "close_when_done": 10}
MACHINE_KEYS = ("enabled", "base_url", "model", "api_key", "thinking", "max_tier", "slots", "max_turns", "timeout_s",
                "context_window", "compact_at", "close_when_done", "endpoints")
ENDPOINT_KEYS = ("base_url", "model", "api_key", "thinking", "max_tier", "slots", "context_window", "compact_at")
ENDPOINT_TOP_ONLY = ("enabled", "max_turns", "timeout_s", "close_when_done")   # machine settings that stay top-level, refused on an endpoint by name
ENDPOINT_SELF_ONLY = ("context_window", "compact_at")   # describe the model on one server: an endpoint's own keys only, never the top level's (WO-248 R1)
ENDPOINT_HELD = ("thinking", "max_tier", "slots", "api_key")   # every endpoint holds its own of these (WO-260): see `own_settings`
ENDPOINT_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
COMPACT_RATIO = 0.75                         # the one derived default: compact_at when only context_window is set (a ratio, not a size)
COMPACT_FLOOR = 66000                        # probe, Claude Code 2.1.335: a compaction point below this still fires at 65000-67000 tokens
PLACEHOLDER_TOKEN = "local"                  # Claude Code needs some credential, or it keeps a saved claude.ai login for the requests
ALLOWED_TOOLS = ("Read", "Glob", "Grep", "Edit", "Write",
                 "Bash(git status *)", "Bash(git diff *)", "Bash(git log *)", "Bash(git show *)", "Bash(git rev-parse *)",
                 "Bash(git add *)", "Bash(git commit *)", "Bash(python *)", "Bash(python3 *)", "Bash(py *)")
DENIED_TOOLS = ("Bash(git push *)", "Bash(git reset *)", "Bash(git clean *)", "Bash(git rebase *)", "Bash(git merge *)",
                "Bash(git worktree *)", "Bash(git checkout *)", "Bash(git switch *)")
FINAL = ("done", "failed", "timeout", "stopped", "context-full", "server-lost")
# Generic signals of a failed run's end, matched case-insensitively on the result text and the last lines of the stream. Context first:
# an overflow can arrive together with a dropped connection. No server's own message is the only match.
CONTEXT_FULL_RE = re.compile(r"prompt is too long|input is too long|context[ _-]?(length|window|size)[^\n]{0,80}(exceed|too (long|large)|limit|overflow)"
                             r"|(exceed|over)[^\n]{0,60}(context|token limit)|maximum context|blocking_limit|too many tokens", re.IGNORECASE)
SERVER_LOST_RE = re.compile(r"ECONNREFUSED|ECONNRESET|ETIMEDOUT|EHOSTUNREACH|connection (refused|reset|lost|closed|error)|unable to connect"
                            r"|fetch failed|socket hang up|network error|connect(ion)? (failed|timed out)", re.IGNORECASE)
END_TAIL_LINES = 40
VISIBLE_POLL_S = 2.0                         # how often a visible run's session record is read
WINDOW_WAIT_S = 45.0                         # how long `dispatch` waits for the window's driver to report the session started
TURN_END_REASONS = ("end_turn", "stop_sequence")   # an assistant turn's stop_reason when it ended with no tool call pending
PLATFORM = sys.platform                      # a seam: the window is a PowerShell console, Windows only
SLOT_LOCK_STALE = 30.0
ORDER_RE = re.compile(r"^(?:WO[-_]?)?(\d{3,})(?:/S(\d+[a-z]?))?$", re.IGNORECASE)


class Refused(Exception):
    """One line for the operator; nothing was changed."""


def say(text: str, stream=None) -> None:
    print(text, file=stream or sys.stdout, flush=True)


# ------------------------------------------------------------------------------------------------ files
def machine_path() -> Path:
    return Path.home() / ".claude" / CONFIG_NAME


def write_json(path: Path, value: dict, private: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    if private:
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
    os.replace(tmp, path)


def read_json(path: Path):
    """-> (dict or None, problem). A missing file is (None, ""); an unreadable one names the file, never its content."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return None, ""
    except OSError as exc:
        return None, f"{path.name} cannot be read ({type(exc).__name__})"
    try:
        value = json.loads(text)
    except ValueError:
        return None, f"{path.name} is not valid JSON"
    if not isinstance(value, dict):
        return None, f"{path.name} is not a JSON object"
    return value, ""


def load_machine():
    """-> (the file's keys, problem). A problem means 'treat as off'."""
    value, problem = read_json(machine_path())
    return (value or {}), problem


def effective(machine: dict) -> dict:
    out = dict(DEFAULTS)
    for key in DEFAULTS:
        if key in machine and machine[key] is not None:
            out[key] = machine[key]
    out["api_key"] = machine.get("api_key") if isinstance(machine.get("api_key"), str) else ""
    return out


def endpoints(machine: dict) -> list:
    """The ordered, fully-resolved endpoint configs (WO-248): the implicit `default` — the top-level `base_url`+`model`, when both are set —
    first, then each listed endpoint in order. Each is a complete cfg dict as `effective()` returns it, plus `name`. A listed endpoint
    holds its own settings (WO-260); a file that still leaves one of `ENDPOINT_HELD` to the top level is read as before (the top-level
    value, then `DEFAULTS`) until a `set` writes it in (`own_settings`). `context_window` and `compact_at` (WO-248 R1) describe the
    model on the endpoint's own server and come only from its own object — unset there, the window is read from that endpoint's server at
    dispatch, as for an unset top level. The implicit `default` keeps the top-level pair. Raises Refused naming the problem with a listed
    endpoint."""
    out = []
    base = effective(machine)
    if machine.get("base_url") and machine.get("model"):
        out.append({**base, "name": "default"})
    listed = machine.get("endpoints")
    if listed is None:
        return out
    if not isinstance(listed, list):
        raise Refused("endpoints is a JSON list of endpoint objects")
    seen = set()
    for i, ep in enumerate(listed):
        if not isinstance(ep, dict):
            raise Refused(f"endpoint {i} is not a JSON object")
        name = ep.get("name")
        if not isinstance(name, str) or not ENDPOINT_NAME_RE.match(name):
            raise Refused(f"endpoint {i}: name is 1-32 of [a-z0-9_-], starting with a letter or digit")
        if name == "default":
            raise Refused("`default` names the top-level base_url/model pair. It is not a listed endpoint name")
        if name in seen:
            raise Refused(f"endpoint {name!r} is listed twice")
        seen.add(name)
        for key in ep:
            if key == "name":
                continue                                        # the endpoint's own identifier, checked above
            if key in ENDPOINT_TOP_ONLY:
                raise Refused(f"endpoint {name!r}: {key} stays a top-level setting, not an endpoint key")
            if key not in ENDPOINT_KEYS:
                raise Refused(f"endpoint {name!r}: unknown setting {key!r} (endpoint keys: {', '.join(ENDPOINT_KEYS)})")
        missing = [k for k in ("base_url", "model") if not ep.get(k)]
        if missing:
            raise Refused(f"endpoint {name!r} needs {' and '.join(missing)} in the same object")
        cfg = {k: v for k, v in base.items() if k not in ENDPOINT_SELF_ONLY}   # the window pair is the endpoint's own (WO-248 R1)
        for key in ENDPOINT_SELF_ONLY:
            cfg[key] = None
        for key in ENDPOINT_KEYS:
            if ep.get(key) is not None:
                cfg[key] = validate(key, ep[key])
        check_context_pair(cfg["context_window"], cfg["compact_at"])
        out.append({**cfg, "name": name})
    return out


def endpoint_cfg(machine: dict, name: str) -> dict:
    """The resolved cfg of the endpoint `name` (WO-248) — what a run's window driver and detached supervisor run on: the machine config's
    endpoint of that name, else the top-level pair as `effective()` returns it (an old record, or an endpoint since removed)."""
    for ep in endpoints(machine):
        if ep["name"] == name:
            return ep
    return effective(machine)


def load_repo_mode(home) -> "tuple[str, str]":
    """-> (mode, problem). A missing file is `inherit`; a broken one fails closed to `off`."""
    value, problem = read_json(Path(home) / REPO_FILE)
    if problem:
        return "off", problem
    mode = (value or {}).get("mode", "inherit")
    if mode not in MODES:
        return "off", f"{REPO_FILE} names no mode this engine knows"
    return mode, ""


def mask(cfg: dict) -> dict:
    out = {k: cfg[k] for k in cfg if k != "api_key"}
    out["api_key"] = "set" if cfg.get("api_key") else "unset"
    return out


def endpoint_sources(machine: dict, own: "dict | None") -> dict:
    """Where each of an endpoint's values comes from (WO-255), one entry per `ENDPOINT_KEYS` key: `own` — the
    endpoint's own object carries it; `top` — the machine's top-level setting (a file from before WO-260, not yet written again); `default` — the built-in; `None` — no source (the
    window pair, unset, is read from the endpoint's own server at dispatch; an unset api_key is empty). `own` is None for the
    implicit `default`, which is the top-level pair itself, so its values are the top level's or the built-in."""
    out = {}
    for key in ENDPOINT_KEYS:
        if own is not None and own.get(key) is not None:
            out[key] = "own"
        elif key in ENDPOINT_SELF_ONLY:
            out[key] = None
        elif key == "api_key":
            out[key] = "top" if machine.get(key) is not None else None
        elif machine.get(key) is not None:
            out[key] = "top"
        else:
            out[key] = "default"
    return out


def view_endpoints(machine: dict) -> list:
    """The `endpoints` rows of `settings --json` (WO-255): one object per resolved endpoint — the masked config plus `sources`,
    saying which of its values are its own and which the top level's or the built-in. An api_key is only ever `set` or `unset`."""
    listed = machine.get("endpoints")
    raw = {ep["name"]: ep for ep in listed if isinstance(ep, dict) and isinstance(ep.get("name"), str)} if isinstance(listed, list) else {}
    rows = []
    for ep in endpoints(machine):
        row = mask(ep)
        row["sources"] = endpoint_sources(machine, raw.get(ep["name"]))
        rows.append(row)
    return rows


def scrub(text: str, key: str) -> str:
    return text.replace(key, "***") if key and len(key) >= 3 else text


# ------------------------------------------------------------------------------------------------ validation
def parse_bool(text: str):
    t = str(text).strip().lower()
    if t in ("true", "on", "yes", "1"):
        return True
    if t in ("false", "off", "no", "0"):
        return False
    raise Refused("enabled takes true or false")


def parse_int(name: str, text, low: int = 1) -> int:
    if isinstance(text, bool):
        raise Refused(f"{name} takes a whole number")
    try:
        n = int(str(text).strip())
    except ValueError:
        raise Refused(f"{name} takes a whole number") from None
    if n < low:
        raise Refused(f"{name} must be {low} or more")
    return n


def parse_thinking(text) -> "str | int":
    t = str(text).strip().lower()
    if t == "off" or t in LEVELS:
        return t
    try:
        n = int(t)
    except ValueError:
        raise Refused("thinking takes off, low, medium, high or a token count") from None
    if n == 0:
        return "off"
    if not MIN_BUDGET <= n <= MAX_BUDGET:
        raise Refused(f"a thinking token count is {MIN_BUDGET} to {MAX_BUDGET} (the API floor and Claude Code's output ceiling)")
    return n


def thinking_budget(thinking) -> int:
    """The token budget a `thinking` setting means: 0 for off."""
    if thinking == "off":
        return 0
    return LEVELS[thinking] if thinking in LEVELS else int(thinking)


def parse_url(text: str) -> str:
    t = str(text).strip().rstrip("/")
    m = re.match(r"^https?://[^\s/]+(/[^\s]*)?$", t, re.IGNORECASE)
    if not m:
        raise Refused("base_url must be an http:// or https:// address")
    return t


def validate(key: str, value):
    """-> the stored form of one machine setting. Never echoes a rejected api_key."""
    if key == "enabled":
        return parse_bool(value)
    if key == "base_url":
        return parse_url(value)
    if key == "model":
        t = str(value).strip()
        if len(t) > 200 or re.search(r"\s", t):
            raise Refused("model is one name with no spaces")
        return t
    if key == "api_key":
        t = str(value).strip()
        if len(t) > 500 or re.search(r"\s", t):
            raise Refused("api_key must be one token with no spaces")
        return t
    if key == "thinking":
        return parse_thinking(value)
    if key == "max_tier":
        t = str(value).strip().lower()
        if t not in MAX_TIERS:
            raise Refused("max_tier is light or standard")
        return t
    if key == "slots":
        return parse_int("slots", value)
    if key == "max_turns":
        return parse_int("max_turns", value)
    if key == "timeout_s":
        return parse_int("timeout_s", value)
    if key == "close_when_done":
        return parse_int(key, value, low=0)
    if key == "context_window":
        n = parse_int(key, value)
        check_window_floor(n)
        return n
    if key == "compact_at":
        return parse_int(key, value)
    if key == "endpoints":
        raise Refused("endpoints is a JSON list: edit the machine file, or use set --endpoint NAME KEY=VALUE")
    raise Refused(f"unknown setting {key!r} (settings: {', '.join(MACHINE_KEYS)}, and with --repo also mode)")


def compact_point(cfg: dict) -> "int | None":
    """The compaction point to hand Claude Code: `compact_at`, else COMPACT_RATIO of the window; None while the window is unset."""
    if not cfg.get("context_window"):
        return None
    return int(cfg["compact_at"]) if cfg.get("compact_at") else int(cfg["context_window"] * COMPACT_RATIO)


def check_window_floor(window) -> None:
    """Refuse a window below COMPACT_FLOOR: Claude Code will not compact before about that many tokens, so a smaller window overflows first."""
    if window is not None and window < COMPACT_FLOOR:
        raise Refused(f"context_window {window} is below {COMPACT_FLOOR}: Claude Code compacts no earlier than about {COMPACT_FLOOR} tokens, "
                      "so a smaller window overflows first. A model this small is not supported for local runs")


def check_context_pair(window, compact) -> None:
    """Refuse a `compact_at` Claude Code would clamp (below the probed floor) or one at or above the window."""
    if compact is None:
        return
    if compact < COMPACT_FLOOR:
        raise Refused(f"compact_at must be {COMPACT_FLOOR} or more: Claude Code compacts no earlier than that whatever is set")
    if window is not None and compact >= window:
        raise Refused(f"compact_at ({compact}) must be below context_window ({window})")


# ------------------------------------------------------------------------------------------------ settings / set
def view(home=None) -> dict:
    machine, problem = load_machine()
    cfg = effective(machine)
    out = {"config": str(machine_path()), "configured": machine_path().is_file(), "machine": mask(cfg),
           "window_mode": "set" if cfg.get("context_window") else "detect",
           "default": [k for k in DEFAULTS if machine.get(k) is None]}
    if problem:
        out["machine"]["enabled"] = False
        out["problem"] = problem
    try:
        out["endpoints"] = view_endpoints(machine)          # WO-255: always reported; a file with no `endpoints` key holds only `default`
    except Refused as exc:
        out["endpoint_problem"] = str(exc)
    if home is not None:
        mode, rproblem = load_repo_mode(home)
        out["repo"] = {"mode": mode}
        if rproblem:
            out["repo_problem"] = rproblem
        on = bool(out["machine"]["enabled"]) and mode != "off"
        tops = [ep["max_tier"] for ep in out.get("endpoints", []) if ep["max_tier"] in TIERS]   # WO-262: the pool's ceiling
        out["local_here"] = {"enabled": on, "automatic": on and mode == "default-local", "max_tier": max(tops, key=TIERS.index, default=cfg["max_tier"])}
    return out


def cmd_settings(args) -> int:
    v = view(args.repo)
    if args.json:
        say(json.dumps(v, indent=2))
        return 0
    m = v["machine"]
    if not v["configured"]:
        say("local model: off (no ~/.claude/gitos-local.json)")
    else:
        say(f"local model: {'on' if m['enabled'] else 'off'}, server {m['base_url'] or '(none)'}, model {m['model'] or '(none)'}, "
            f"thinking {m['thinking']}, up to tier {m['max_tier']}, slots {m['slots']}, api_key {m['api_key']}, "
            f"close_when_done {m['close_when_done']}" + (" s" if m["close_when_done"] else " (never)"))
        point = compact_point(m)
        say("context: window " + (f"{m['context_window']} (set), compact at {point}" if point else
                                  "not set: read from the server at dispatch (Claude Code's own guess if it reports none)"))
    pool = "endpoints" in load_machine()[0]                 # WO-255: the text form is as it was — the implicit `default` row only when the file lists endpoints
    for ep in v.get("endpoints", []):
        if ep["name"] == "default" and not pool:
            continue
        say(f"endpoint {ep['name']}: model {ep['model'] or '(none)'}, server {ep['base_url'] or '(none)'}, thinking {ep['thinking']}, "
            f"max tier {ep['max_tier']}, slots {ep['slots']}, api_key {ep['api_key']}")
    if "endpoint_problem" in v:
        say(f"problem: {v['endpoint_problem']}")
    if "problem" in v:
        say(f"problem: {v['problem']}")
    if "repo" in v:
        say(f"this repo: {v['repo']['mode']}" + (f" ({v['repo_problem']})" if "repo_problem" in v else ""))
    return 0


def read_key_stdin() -> str:
    return sys.stdin.read().strip()


def own_settings(machine: dict) -> None:
    """Put each listed endpoint's currently resolved `ENDPOINT_HELD` values into its own object (WO-260), so that a later change to the
    top level or to another endpoint reaches none of them; an unset key is written as the explicit empty one. Every `set` that writes the
    machine file calls this before it applies its change, and no endpoint's resolved settings differ for it. Changes `machine` in place;
    nothing is written here. A top-level key that cannot be stored on an endpoint refuses the write (it would be lost to the endpoint by
    the next change of the top level); another top-level value no `set` would accept is left where it is."""
    listed = machine.get("endpoints")
    if not isinstance(listed, list):
        return
    base = effective(machine)
    for ep in listed:
        if not isinstance(ep, dict):
            continue
        for key in ENDPOINT_HELD:
            if ep.get(key) is not None:
                continue
            if key == "api_key" and not base[key]:
                ep[key] = ""
                continue
            try:
                ep[key] = validate(key, base[key])
            except Refused as exc:
                if key == "api_key":
                    raise Refused(f"the saved top-level api_key cannot be copied to the endpoints that use it ({exc}): "
                                  f"correct it in {machine_path().name} first") from None


def set_endpoint(name: str, pairs: dict, unset: list, remove: bool) -> int:
    """`set --endpoint NAME KEY=VALUE ...` / `set --remove-endpoint NAME` (WO-248): keys on one listed endpoint, creating it when new (a new
    endpoint needs `base_url` and `model` in the same call, and takes the built-in default and no key for what is not given, WO-260);
    `--unset KEY` returns the endpoint's key to the built-in (`context_window`/`compact_at`: removed, that endpoint's server reports the
    window; `base_url`/`model` have none and cannot be unset); the window pair is checked against the endpoint's own values only
    (WO-248 R1); `--remove-endpoint` deletes it. All-or-nothing: a refused call changes nothing."""
    if not ENDPOINT_NAME_RE.match(name):
        raise Refused(f"{name!r} is not an endpoint name: 1-32 of [a-z0-9_-], starting with a letter or digit")
    if name == "default":
        raise Refused("`default` is the top-level base_url/model pair: set it without --endpoint, and there is nothing to remove")
    for key in list(pairs) + list(unset):
        if key in ENDPOINT_TOP_ONLY:
            raise Refused(f"{key} stays a top-level setting: it is not an endpoint key")
        if key not in ENDPOINT_KEYS:
            raise Refused(f"unknown setting {key!r} (endpoint keys: {', '.join(ENDPOINT_KEYS)})")
    for key in unset:
        if key in ("base_url", "model"):
            raise Refused(f"endpoint {name!r} needs a {key}: it has no built-in default. Set another")
    machine, problem = load_machine()
    if problem:
        raise Refused(f"{problem}. Fix or delete it before setting values")
    listed = machine.get("endpoints")
    if listed is not None and not isinstance(listed, list):
        raise Refused("endpoints is a JSON list of endpoint objects")
    listed = list(listed) if isinstance(listed, list) else []
    found = next((ep for ep in listed if isinstance(ep, dict) and ep.get("name") == name), None)
    if remove:
        if found is None:
            raise Refused(f"there is no endpoint named {name!r}")
        listed = [ep for ep in listed if ep is not found]
        if listed:
            machine["endpoints"] = listed
            own_settings(machine)
        else:
            machine.pop("endpoints", None)                 # an empty list is no list: the config is back to the top-level pair
        write_json(machine_path(), machine, private=True)
        say(f"ok: endpoint {name} removed")
        return 0
    created = found is None
    if created:
        missing = [k for k in ("base_url", "model") if k not in pairs]
        if missing:
            raise Refused(f"a new endpoint needs {' and '.join(missing)} in the same call")
    machine["endpoints"] = listed
    own_settings(machine)                                   # before the change: the others keep what they resolve to now
    if created:
        found = {"name": name}                              # it takes nothing from the top level
        listed.append(found)
    for key, value in pairs.items():
        if key in ("base_url", "model") and not str(value).strip():
            raise Refused(f"{key} must be set on endpoint {name!r}")
        found[key] = "" if (key == "api_key" and value == "") else validate(key, value)   # an endpoint's empty key is explicit: it runs keyless
    for key in unset:
        if key in ENDPOINT_HELD:
            found[key] = "" if key == "api_key" else DEFAULTS[key]
        else:
            found.pop(key, None)
    if created:
        for key in ENDPOINT_HELD:
            found.setdefault(key, "" if key == "api_key" else DEFAULTS[key])
    if "context_window" in pairs or "compact_at" in pairs:
        check_context_pair(found.get("context_window"), found.get("compact_at"))     # the endpoint's own values only (WO-248 R1)
    write_json(machine_path(), machine, private=True)
    for key in pairs:
        shown = ("set" if found.get(key) else "unset") if key == "api_key" else found.get(key)
        say(f"ok: endpoint {name} {key} = {shown}")
    for key in unset:
        now = ("its server reports it" if key in ENDPOINT_SELF_ONLY else "it runs keyless" if key == "api_key"
               else f"the built-in {DEFAULTS[key]!r} applies")
        say(f"ok: endpoint {name} {key} unset ({now})")
    return 0


def cmd_set(args) -> int:
    name = (args.endpoint or "").strip()
    if name == "default":
        name = ""                                          # `--endpoint default` addresses the top-level pair, as no --endpoint does
    if name and args.remove_endpoint:
        raise Refused("--endpoint and --remove-endpoint do not go together")
    pairs = {}
    for item in args.pairs:
        key, eq, value = item.partition("=")
        if not eq:
            raise Refused(f"{item.split('=')[0]!r}: give KEY=VALUE")
        pairs[key.strip()] = value
    if args.key_stdin:
        pairs["api_key"] = read_key_stdin()
    unset = []
    for key in args.unset or []:
        key = key.strip()
        if key not in MACHINE_KEYS:
            raise Refused(f"cannot unset {key!r} (machine settings: {', '.join(MACHINE_KEYS)})")
        if key in pairs:
            raise Refused(f"{key} is both set and unset")
        if key not in unset:
            unset.append(key)
    if args.remove_endpoint:
        if pairs or unset:
            raise Refused("--remove-endpoint only removes the endpoint: give it no KEY=VALUE")
        return set_endpoint(args.remove_endpoint.strip(), {}, [], True)
    if not pairs and not unset:
        raise Refused("nothing to set: give KEY=VALUE ... or --unset KEY")
    if name:
        return set_endpoint(name, pairs, unset, False)
    repo = {}
    machine_new = {}
    for key, value in pairs.items():
        if key == "mode":
            if args.repo is None:
                raise Refused("mode is a repo setting: add --repo <home>")
            if value not in MODES:
                raise Refused(f"mode is one of {', '.join(MODES)}")
            repo["mode"] = value
        elif key == "api_key" and value == "":
            machine_new[key] = ""
        else:
            machine_new[key] = validate(key, value)
    if machine_new or unset:
        machine, problem = load_machine()
        if problem:
            raise Refused(f"{problem}. Fix or delete it before setting values")
        changed = bool(machine_new) or any(k in machine for k in unset)
        if changed and "endpoints" not in unset:
            own_settings(machine)                           # before the change: it reaches the top level alone (WO-260)
        for key in unset:
            machine.pop(key, None)
        for key, value in machine_new.items():
            if key == "api_key" and value == "":
                machine.pop("api_key", None)
            else:
                machine[key] = value
        if changed:
            if "context_window" in machine_new or "compact_at" in machine_new:
                check_context_pair(machine.get("context_window"), machine.get("compact_at"))
            write_json(machine_path(), machine, private=True)
    if repo:
        write_json(Path(args.repo) / REPO_FILE, repo)
    for key in list(machine_new) + list(repo):
        shown = ("set" if machine_new.get(key) else "unset") if key == "api_key" else (machine_new.get(key, repo.get(key)))
        say(f"ok: {key} = {shown}")
    for key in unset:
        say(f"ok: {key} unset (default {'none' if key in ('api_key', 'endpoints') or DEFAULTS[key] is None else DEFAULTS[key]!r})")
    return 0


# ------------------------------------------------------------------------------------------------ talking to the server
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):          # a redirect would carry the credential to another host
        return None


def http(method: str, url: str, key: str = "", body=None, timeout: float = 10.0):
    """-> (status or None, parsed JSON or None, text, error). The credential goes only in headers and never into a message."""
    headers = {"accept": "application/json"}
    data = None
    if key:
        headers["x-api-key"] = key
        headers["authorization"] = f"Bearer {key}"
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["content-type"] = "application/json"
        headers["anthropic-version"] = "2023-06-01"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as resp:
            status, raw = resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, (exc.read() or b"")
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        return None, None, "", scrub(f"{type(reason).__name__}: {reason}", key)
    text = raw.decode("utf-8", errors="replace")
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    return status, parsed, text, ""


def list_models(base: str, key: str):
    """-> (ids, error). `/v1/models`, else the `model` a `/health` answer names; an empty list is not an error."""
    status, parsed, _, err = http("GET", base + "/v1/models", key, timeout=5)
    if err:
        return [], err
    ids = []
    if isinstance(parsed, dict) and isinstance(parsed.get("data"), list):
        ids = [d["id"] for d in parsed["data"] if isinstance(d, dict) and isinstance(d.get("id"), str)]
    if not ids:
        s2, p2, _, _ = http("GET", base + "/health", key, timeout=5)
        if s2 == 200 and isinstance(p2, dict) and isinstance(p2.get("model"), str) and p2["model"]:
            ids = [p2["model"]]
    return ids, ""


def whole(value) -> "int | None":
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


KEY_WITHHELD = "saved API key not sent (a saved key goes only to its own address: type one to send it)"
PROBE_TIMEOUT_S = 4.0                        # every window probe: a server that does not know a path answers at once, one that hangs is "no answer"


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _named_row(parsed, model: str) -> dict:
    """The row of a `{"data": [...]}` (or `{"models": [...]}`) model list that names `model` by id, name or model; {} when none does."""
    rows = _dict(parsed).get("data") or _dict(parsed).get("models") or []
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict) and model in (row.get("id"), row.get("name"), row.get("model")):
            return row
    return {}


# Each probe takes `get(path)` (a read-only GET, cached, None unless the server answered 200 with JSON), `post_show()` (Ollama's POST) and the model,
# and answers `(window, source, is_total)` or None. A per-slot value is the window one request has; a total is what the server holds for all of its
# slots together, so it is divided when the server has more than one.
def _probe_slots(get, post, model):                          # llama.cpp: every slot's own n_ctx
    rows = get("/slots")
    vals = [v for v in (whole(r.get("n_ctx")) for r in rows if isinstance(r, dict))] if isinstance(rows, list) else []
    vals = [v for v in vals if v]
    return (min(vals), "/slots", False) if vals else None


def _probe_props(get, post, model):                          # llama.cpp: the default slot's n_ctx
    v = whole(_dict(_dict(get("/props")).get("default_generation_settings")).get("n_ctx"))
    return (v, "/props", False) if v else None


def _probe_models_meta(get, post, model):                    # llama.cpp-shaped servers: data[].meta.n_ctx
    v = whole(_dict(_named_row(get("/v1/models"), model).get("meta")).get("n_ctx"))
    return (v, "/v1/models", True) if v else None


def _probe_health(get, post, model):                         # a health route that reports the window it was started with
    v = whole(_dict(get("/health")).get("max_context"))
    return (v, "/health", True) if v else None


def _probe_vllm(get, post, model):                           # vLLM: data[].max_model_len
    v = whole(_named_row(get("/v1/models"), model).get("max_model_len"))
    return (v, "max_model_len", False) if v else None


def _probe_lmstudio(get, post, model):                       # LM Studio: the context it loaded the model with, else the model's maximum
    row = _named_row(get("/api/v0/models"), model)
    for field, source in (("loaded_context_length", "/api/v0 loaded"), ("max_context_length", "/api/v0/models")):
        if whole(row.get(field)):
            return row[field], source, False
    return None


def _probe_tgi(get, post, model):                            # text-generation-inference: the input plus output budget of one request
    info = _dict(get("/info"))
    for field in ("max_total_tokens", "max_input_tokens"):
        if whole(info.get(field)):
            return info[field], "/info", False
    return None


def _probe_ollama_ps(get, post, model):                      # Ollama: the context a loaded model runs with
    v = whole(_named_row(get("/api/ps"), model).get("context_length"))
    return (v, "/api/ps", False) if v else None


def _probe_ollama_show(get, post, model):                    # Ollama: num_ctx from the model's parameters, else the model's trained maximum
    shown = _dict(post())
    m = re.search(r"^\s*num_ctx\s+(\d+)\s*$", str(shown.get("parameters") or ""), re.MULTILINE)
    if m and whole(int(m.group(1))):
        return int(m.group(1)), "/api/show num_ctx", False
    for k, v in _dict(shown.get("model_info")).items():
        if isinstance(k, str) and k.endswith(".context_length") and whole(v):
            return v, "/api/show", False
    return None


WINDOW_PROBES = (_probe_slots, _probe_props, _probe_models_meta, _probe_health, _probe_vllm, _probe_lmstudio, _probe_tgi,
                 _probe_ollama_ps, _probe_ollama_show)


def detect_window(base: str, key: str, model: str) -> "tuple[int | None, str]":
    """-> (the window the server reports, where it said so), from the first of `WINDOW_PROBES` that names a whole number; (None, "") when none does.
    Read-only: GETs, and Ollama's POST /api/show, each with a short timeout; a 404, an error or a body that is not JSON is "no answer". A per-slot
    value beats a total; a total is divided by the server's slot count (`total_slots` / `n_parallel` of /props, else the length of /slots) when that is
    more than one, and the source then reads `<path> / N slots`. A suggestion only: nothing here writes the config (WO-199/R5)."""
    cache = {}

    def get(path):
        if path not in cache:
            status, parsed, _, _ = http("GET", base + path, key, timeout=PROBE_TIMEOUT_S)
            cache[path] = parsed if status == 200 else None
        return cache[path]

    def post():
        if "POST /api/show" not in cache:
            status, parsed, _, _ = http("POST", base + "/api/show", key, {"model": model}, timeout=PROBE_TIMEOUT_S)
            cache["POST /api/show"] = parsed if status == 200 else None
        return cache["POST /api/show"]

    for probe in WINDOW_PROBES:
        found = probe(get, post, model)
        if not found:
            continue
        window, source, total = found
        if total:
            props = _dict(get("/props"))
            slots = whole(props.get("total_slots")) or whole(props.get("n_parallel")) or (len(get("/slots")) if isinstance(get("/slots"), list) else 1)
            if slots > 1:
                window, source = window // slots, f"{source} / {slots} slots"
        return window, source
    return None, ""


def resolve_window(cfg: dict, base: str, key: str, model: str) -> "tuple[int | None, str]":
    """-> (the window a run uses, where it came from) at dispatch (WO-199/R5). Unset in the config: what the server reports (refused when it is below
    the floor or the config's `compact_at` is not under it); None when it reports nothing. Set in the config: that value, refused when the server
    reports a different one, naming both (a window the server will not hold overflows it, a smaller one wastes it: the setting is for a server that
    reports nothing)."""
    found, source = detect_window(base, key, model)
    if cfg.get("context_window"):
        if found and found != cfg["context_window"]:
            raise Refused(f"context_window is set to {cfg['context_window']} but the server reports {found} ({source}): unset the setting to use "
                          f"the server's window, or set it to {found}")
        return cfg["context_window"], "config"
    if not found:
        return None, ""
    try:
        check_window_floor(found)
        check_context_pair(found, cfg.get("compact_at"))
    except Refused as exc:
        raise Refused(f"the server reports a window of {found} ({source}): {exc}") from None
    return found, source


def with_window(cfg: dict, rec: dict) -> dict:
    """The config a run uses: the window dispatch settled on (recorded in the run's record, set or detected) in place of the machine file's."""
    return {**cfg, "context_window": rec["window"]} if "window" in rec else cfg


def server_answers(base: str, key: str) -> str:
    """"" when the server answers anything over HTTP (even an error status), else the reason it did not."""
    _, _, _, err = http("GET", base + "/v1/models", key, timeout=5)
    return err


def run_test(base: str, model: str, thinking, key: str) -> dict:
    """The Test: one models request and one short Messages request. -> a result dict; `ok` is the verdict, `message` the one line."""
    res = {"ok": False, "models": [], "model": model, "latency_ms": None, "thinking": thinking, "cap": "n/a", "message": "",
           "context_window": None, "context_source": ""}
    if not base:
        res["message"] = "no server URL is set"
        return res
    ids, err = list_models(base, key)
    if err:
        res["message"] = f"the server did not answer ({err})"
        return res
    res["models"] = ids
    model = model or (ids[0] if ids else "")
    res["model"] = model
    if not model:
        res["message"] = "the server lists no models: set `model` by name"
        return res
    res["context_window"], res["context_source"] = detect_window(base, key, model)
    budget = thinking_budget(thinking)
    body = {"model": model, "max_tokens": budget + 256 if budget else 64,
            "messages": [{"role": "user", "content": "Reply with the single word OK."}]}
    if budget:
        body["thinking"] = {"type": "enabled", "budget_tokens": budget}
    t0 = time.time()
    status, parsed, text, err = http("POST", base + "/v1/messages", key, body, timeout=180)
    res["latency_ms"] = int((time.time() - t0) * 1000)
    if err:
        res["message"] = f"the Messages request failed ({err})"
        return res
    if status in (404, 405) and ids:
        res["message"] = ("the server lists models but has no /v1/messages. Claude Code speaks the Anthropic Messages API, "
                          "so a server that answers only the OpenAI API needs an Anthropic-format gateway in front")
        return res
    if status != 200 or not isinstance(parsed, dict) or not isinstance(parsed.get("content"), list):
        detail = ""
        if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
            detail = str(parsed["error"].get("message", ""))[:160]
        res["message"] = scrub(f"the Messages request answered HTTP {status}" + (f": {detail}" if detail else ""), key)
        return res
    chars = sum(len(b.get("thinking", "")) for b in parsed["content"] if isinstance(b, dict) and b.get("type") == "thinking")
    if budget:
        res["cap"] = "honoured" if chars / 4 <= budget * 1.25 else "ignored"
    res["ok"] = True
    cap = {"honoured": ". The thinking cap looks honoured", "ignored": ". The server ignored the cap: set it server-side",
           "n/a": ""}[res["cap"]]
    window = (f". The server reports a window of {res['context_window']} ({res['context_source']}): used while context_window is unset "
              f"(or set context_window={res['context_window']})"
              if res["context_window"] else ". Window not reported. Set context_window yourself")
    res["message"] = f"OK {res['latency_ms']} ms; models: {', '.join(ids) or '(none listed)'}; model {model}{cap}{window}"
    return res


def same_address(a: str, b: str) -> bool:
    """Whether two server URLs are one address: the scheme and host in any letter case, with or without a trailing slash (WO-259)."""
    def norm(url):
        scheme, _, rest = str(url).strip().rstrip("/").partition("://")
        host, slash, path = rest.partition("/")
        return scheme.lower(), host.lower(), slash + path
    return norm(a) == norm(b)


def cmd_test(args) -> int:
    machine, problem = load_machine()
    cfg = effective(machine)
    override = bool(args.url or args.model or args.key_stdin)        # typed values: one test of them, never a walk (WO-259)
    if args.endpoint:
        eps = endpoints(machine)
        ep = next((e for e in eps if e["name"] == args.endpoint), None)
        if ep is None:
            raise Refused(f"there is no endpoint named {args.endpoint!r} (endpoints: {', '.join(e['name'] for e in eps) or '(none)'})")
        targets = [ep]
    elif "endpoints" in machine and not override:
        targets = endpoints(machine)
    else:
        targets = [{**cfg, "name": "default"}]
    stdin_key = read_key_stdin() if args.key_stdin else ""
    thinking = parse_thinking(args.thinking) if args.thinking else None
    url = parse_url(args.url) if args.url else ""
    results, all_ok = [], True
    for ep in targets:
        away = bool(url) and not same_address(url, ep["base_url"])   # a saved key goes only to the address it is saved with
        key = stdin_key if args.key_stdin else "" if away else ep.get("api_key", "")
        model = args.model or ("" if away and not args.endpoint else ep["model"])   # nor is a saved model assumed at a new address (WO-260)
        res = run_test(url or ep["base_url"], model, thinking or ep["thinking"], key)
        if away and not args.key_stdin:
            listed = machine.get("endpoints")
            held = [ep] if args.endpoint else [cfg, *(e for e in (listed if isinstance(listed, list) else []) if isinstance(e, dict))]
            if any(e.get("api_key") for e in held):                  # early in the line: the board cuts a long message
                head, sep, rest = res["message"].partition("; ")
                res["message"] = f"{head}; {KEY_WITHHELD}{sep}{rest}"
        if args.endpoint or len(targets) > 1:
            res["endpoint"] = ep["name"]
        results.append(res)
        all_ok = all_ok and res["ok"]
    if args.json:
        for res in results:
            say(json.dumps(res))
    elif len(results) == 1:
        res = results[0]
        say(res["message"] if res["ok"] else f"FAIL: {res['message']}")
    else:
        for res in results:
            say(f"endpoint {res['endpoint']}: " + (res["message"] if res["ok"] else f"FAIL: {res['message']}"))
    return 0 if all_ok else 1


# ------------------------------------------------------------------------------------------------ the child process
def effort_for(thinking) -> "str | None":
    """The effort level a visible window carries for a `thinking` setting: the same word for low / medium / high, the nearest of those for a
    token count (up to the low budget is low, up to the medium budget medium, above it high); None for off (WO-199/R4)."""
    budget = thinking_budget(thinking)
    if budget <= 0:
        return None
    return "low" if budget <= LEVELS["low"] else "medium" if budget <= LEVELS["medium"] else "high"


def child_env(cfg: dict, base: "dict | None" = None, visible: bool = False) -> dict:
    """The environment of the run: nothing inherited that steers the endpoint, the model, thinking or the effort, and no managed window's or sprint's markers,
    then ours. A visible session gets exactly one credential, ANTHROPIC_AUTH_TOKEN: with both variables set Claude Code warns in the window
    and, for an API key it has not seen, asks the operator to approve it (WO-199/R3). A visible session also carries the effort of the config's thinking (`effort_for`): left
    at `auto` the window's status line reports `high` while the request says nothing, and set to a level the window and the request both say that
    level (WO-199/R4); with thinking off, and for the headless run, it stays `auto`, which sends no effort field. The headless run keeps both
    credentials, as before."""
    sup = supervisor()     # the managed window or sprint session a dispatch is started from is not the run's
    theirs = (*sup.MANAGED_MARKERS, *sup.SPRINT_MARKERS)
    env = {k: v for k, v in (os.environ if base is None else base).items()
           if not (k.startswith(("ANTHROPIC_", "CLAUDE_CODE_")) or k == "MAX_THINKING_TOKENS" or k in theirs)}
    model = cfg["model"]
    env.update({
        "ANTHROPIC_BASE_URL": cfg["base_url"],
        "ANTHROPIC_AUTH_TOKEN": cfg["api_key"] or PLACEHOLDER_TOKEN,
        "ANTHROPIC_API_KEY": cfg["api_key"] or PLACEHOLDER_TOKEN,
        "ANTHROPIC_MODEL": model,
        "ANTHROPIC_DEFAULT_OPUS_MODEL": model, "ANTHROPIC_DEFAULT_SONNET_MODEL": model, "ANTHROPIC_DEFAULT_HAIKU_MODEL": model,
        "CLAUDE_CODE_SUBAGENT_MODEL": model,
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "CLAUDE_CODE_EFFORT_LEVEL": "auto",
    })
    if visible:
        del env["ANTHROPIC_API_KEY"]
        env["CLAUDE_CODE_EFFORT_LEVEL"] = effort_for(cfg["thinking"]) or "auto"
    budget = thinking_budget(cfg["thinking"])
    env["MAX_THINKING_TOKENS"] = str(budget)
    if budget:
        env["CLAUDE_CODE_EXTRA_BODY"] = json.dumps({"thinking": {"type": "enabled", "budget_tokens": budget}})
    point = compact_point(cfg)
    if point is not None:
        env["CLAUDE_CODE_MAX_CONTEXT_TOKENS"] = str(int(cfg["context_window"]))
        env["CLAUDE_CODE_AUTO_COMPACT_WINDOW"] = str(point)
    return env


def claude_argv() -> list:
    override = os.environ.get("GITOS_LOCAL_CLAUDE")
    if override:
        return [sys.executable, override] if override.endswith(".py") else [override]
    import shutil
    return [shutil.which("claude") or "claude"]


def child_cmd(cfg: dict, claude: "list | None" = None) -> list:
    cmd = (claude if claude is not None else claude_argv()) + [
        "-p", "--model", cfg["model"], "--output-format", "stream-json", "--verbose",
        "--max-turns", str(cfg["max_turns"]), "--permission-mode", "acceptEdits",
        "--allowedTools", ",".join(ALLOWED_TOOLS), "--disallowedTools", ",".join(DENIED_TOOLS),
        "--setting-sources", "project,local"]
    if any(w in " ".join(cmd) for w in ("bypassPermissions", "dangerously-skip-permissions")):
        raise Refused("the run would skip permission checks, so it is refused")
    return cmd


def opening_prompt(label: str, prompt_file) -> str:
    """The one line a visible session starts from: a command line cannot carry the brief and the order, so it reads them from the prompt file."""
    return (f"You are the gitos Implementer for {label}. Your role brief, rules and order are in {prompt_file}: read that file completely "
            "with the Read tool. Then carry them out. Do not ask the operator anything and do not wait for an answer.")


# What a visible session takes from the operator's settings (WO-199/R3). Permission rules, hooks and the rest of the files apply (the operator is
# watching). But a settings `env` block outranks the process environment, and `effortLevel`, `model`, `alwaysThinkingEnabled` and `apiKeyHelper`
# can change the request, so the session also gets a `--settings` override (the highest source the operator does not control) that puts
# back every value `child_env` sets and blanks every other variable that steers a request: the names below, and any ANTHROPIC_* /
# CLAUDE_CODE_* name the operator's own settings files define (found by `settings_env_names`). Probed against Claude Code 2.1.336.
REQUEST_ENV_BLANKED = ("ANTHROPIC_API_KEY", "ANTHROPIC_CUSTOM_HEADERS", "ANTHROPIC_BETAS", "ANTHROPIC_SMALL_FAST_MODEL", "ANTHROPIC_UNIX_SOCKET",
                       "ANTHROPIC_BEDROCK_BASE_URL", "ANTHROPIC_VERTEX_BASE_URL", "ANTHROPIC_FOUNDRY_BASE_URL", "ANTHROPIC_FOUNDRY_RESOURCE",
                       "ANTHROPIC_FOUNDRY_API_KEY", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
                       "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_MAX_OUTPUT_TOKENS", "CLAUDE_CODE_DISABLE_THINKING",
                       "CLAUDE_CODE_DISABLE_ADAPTIVE_THINKING", "CLAUDE_CODE_SKIP_BEDROCK_AUTH", "CLAUDE_CODE_SKIP_VERTEX_AUTH",
                       "CLAUDE_CODE_SKIP_FOUNDRY_AUTH", "DISABLE_PROMPT_CACHING")


def settings_env_names(worktree) -> set:
    """The request-steering variable names (ANTHROPIC_*, CLAUDE_CODE_*, MAX_THINKING_TOKENS) the operator's user, project and local settings
    files define in `env`. Names only, read-only, best effort: an unreadable file contributes none."""
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or (Path.home() / ".claude"))
    names = set()
    for path in (config / "settings.json", Path(worktree) / ".claude" / "settings.json", Path(worktree) / ".claude" / "settings.local.json"):
        try:
            block = json.loads(path.read_text(encoding="utf-8")).get("env")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(block, dict):
            names.update(k for k in block if isinstance(k, str) and (k.startswith(("ANTHROPIC_", "CLAUDE_CODE_")) or k == "MAX_THINKING_TOKENS"))
    return names


def edit_deny_rules(root, home, worktree) -> list:
    """The permission deny rules that keep a visible run from editing the main checkout (WO-199/R6): `acceptEdits` approves an edit only inside
    the session's folder and its `--add-dir`s, but the prompt's absolute paths point into the main checkout's home (and the add-dir is its
    `local-runs`, which the model could otherwise write), so a wrong-path edit would reach the operator as a question or, in `local-runs`, go
    through. `Edit(<path>/**)` is the one rule form that refuses Edit, Write and NotebookEdit (a `Write(...)` rule matches nothing); reads stay
    allowed. Claude Code 2.1.336 honours a Windows path written with forward slashes (`C:/x/y/**`), the same with backslashes, and `//c/x/y/**`,
    whichever slash style or case the model uses, and refuses `..` detours; it does NOT honour `//C:/...` or `/C:/...` (they match nothing).
    The widest folder that does not hold the worktree is denied: the whole checkout, else its home (a worktree under the checkout, the
    legacy `.claude/worktrees` layout), else the run's `local-runs`. Parentheses are escaped, a rule's own delimiter."""
    wt = Path(worktree).resolve()
    for base in (Path(root), Path(home), runs_dir(home)):
        base = base.resolve()
        if wt == base or base in wt.parents or wt in base.parents:
            continue
        return ["Edit(" + base.as_posix().replace("(", "\\(").replace(")", "\\)") + "/**)"]
    return []


def visible_settings(cfg: dict, user_names=(), deny=()) -> dict:
    """The `--settings` override of a visible session. Never carries the API key: with a key the credential rides in the process environment
    only (and `Refused` if the operator's settings define ANTHROPIC_AUTH_TOKEN, which would win over it). `deny` are permission deny rules
    (`edit_deny_rules`): they add to the operator's own, they never replace them."""
    keyed = bool(cfg["api_key"])
    if keyed and "ANTHROPIC_AUTH_TOKEN" in user_names:
        raise Refused("your Claude settings define ANTHROPIC_AUTH_TOKEN, which would replace the local server's key in a visible run. "
                      "Remove it there or use --headless")
    ours = child_env(cfg, {}, visible=True)
    if keyed:
        del ours["ANTHROPIC_AUTH_TOKEN"]
    env = {name: "" for name in set(REQUEST_ENV_BLANKED) | set(user_names)}
    env.update(ours)
    out = {"env": env, "model": cfg["model"], "alwaysThinkingEnabled": thinking_budget(cfg["thinking"]) > 0, "apiKeyHelper": ""}
    if effort_for(cfg["thinking"]):
        out["effortLevel"] = effort_for(cfg["thinking"])
    if deny:
        out["permissions"] = {"deny": list(deny)}
    return out


def visible_cmd(cfg: dict, sid: str, opening: str, add_dir, claude: "list | None" = None, settings_file=None) -> list:
    """The interactive session's command: no `-p`, no stream output and no `--max-turns` (those are print-mode options; the driver counts turns).
    Launched like a sprint (`gitos_supervisor.build_command`): no tool list and no `--setting-sources`, so the operator's own user, project and
    local settings apply, because the operator is watching (WO-199/R2); `--settings` is the override of `visible_settings` that keeps those
    settings from changing what reaches the server (WO-199/R3). The permission mode is explicit, `acceptEdits`: with none the session starts in
    the operator's default (auto mode), whose safety classifier needs Anthropic's servers and blocks on a dialog when the model is local. The
    deny list stays: a local model never pushes, resets, merges or switches branches. The opening prompt comes first so the variadic
    `--add-dir` cannot take it."""
    cmd = (claude if claude is not None else claude_argv()) + [
        opening, "--model", cfg["model"], "--session-id", sid, "--permission-mode", "acceptEdits"]
    if settings_file is not None:
        cmd += ["--settings", str(settings_file)]
    cmd += ["--disallowedTools", ",".join(DENIED_TOOLS), "--add-dir", str(add_dir)]
    if any(w in " ".join(cmd) for w in ("bypassPermissions", "dangerously-skip-permissions")):
        raise Refused("the run would skip permission checks, so it is refused")
    return cmd


# ------------------------------------------------------------------------------------------------ processes
def pid_alive(pid) -> bool:
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        h = k32.OpenProcess(0x1000, False, pid)
        if not h:
            return ctypes.get_last_error() == 5
        try:
            code = wintypes.DWORD(0)
            return bool(k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def process_start(pid) -> str:
    """An opaque string that is the same for as long as this process runs and differs for the next one with the pid; "" if unreadable."""
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return ""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.GetProcessTimes.restype = wintypes.BOOL
        k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        h = k32.OpenProcess(0x1000, False, pid)
        if not h:
            return ""
        try:
            created, left, kernel, user = (wintypes.FILETIME() for _ in range(4))
            if not k32.GetProcessTimes(h, ctypes.byref(created), ctypes.byref(left), ctypes.byref(kernel), ctypes.byref(user)):
                return ""
            return str((created.dwHighDateTime << 32) | created.dwLowDateTime)
        finally:
            k32.CloseHandle(h)
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
        return stat[stat.rindex(")") + 2:].split()[19]
    except (OSError, ValueError, IndexError):
        pass
    try:
        out = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    return " ".join(out.split())


def record_alive(rec) -> bool:
    """Whether the process a record names (`pid`, `start`) is still that process: a reused pid is another process."""
    pid = rec.get("pid") if isinstance(rec, dict) else None
    if not pid_alive(pid):
        return False
    start = rec.get("start")
    if not isinstance(start, str) or not start:
        return True
    now = process_start(pid)
    return not now or now == start


def kill_tree(pid: int, born: "int | None" = None) -> list:
    """End `pid` and everything it started. -> [(pid, image name)] ended, to be logged. Windows: the supervisor's checked walk
    (never by parent number alone), `born` the creation time recorded for `pid`; elsewhere the run's process group."""
    if sys.platform == "win32":
        return supervisor().kill_tree(pid, born)
    import signal
    try:
        os.killpg(pid, signal.SIGKILL)
    except OSError:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            return []
    return [(pid, "process group")]


def ended_line(ended: list) -> str:
    """The run log's line for what `kill_tree` ended."""
    return "ended " + ", ".join(f"{p} {name}" for p, name in ended)


# ------------------------------------------------------------------------------------------------ slots (one machine-wide registry)
def slots_dir() -> Path:
    return Path.home() / ".claude" / SLOTS_DIR


def home_digest(home) -> str:
    return hashlib.sha256(str(Path(home).resolve()).encode("utf-8")).hexdigest()[:8]


class slot_lock:
    """A short exclusive lock around reading and writing the registry; a stale one (a crashed holder) is taken over."""

    def __init__(self):
        self.path = slots_dir() / ".lock"

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.time() + 10
        while True:
            try:
                fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > SLOT_LOCK_STALE:
                        self.path.unlink()
                        continue
                except OSError:
                    pass
                if time.time() > deadline:
                    raise Refused("the slot registry is busy: try again")
                time.sleep(0.05)

    def __exit__(self, *exc):
        try:
            self.path.unlink()
        except OSError:
            pass


def live_slots() -> list:
    """The registry entries whose process is still running; a dead one is removed (its slot is free)."""
    out = []
    d = slots_dir()
    if not d.is_dir():
        return out
    for f in sorted(d.glob("*.json")):
        rec, _ = read_json(f)
        if rec and record_alive(rec):
            rec["_file"] = f
            out.append(rec)
        else:
            try:
                f.unlink()
            except OSError:
                pass
    return out


def reserve_slot(limit: int, order: str, home, endpoint: str = "default") -> Path:
    with slot_lock():
        live = live_slots()
        same = [r for r in live if r.get("order") == order and r.get("home") == str(Path(home).resolve())]
        if same:
            raise Refused(f"{order} already has a local run in progress")
        mine = [r for r in live if (r.get("endpoint") or "default") == endpoint]   # a slot file with no endpoint (older version) counts against `default`
        if len(mine) >= limit:
            names = ", ".join(r.get("order", "?") for r in mine)
            raise Refused(f"no free local slot ({len(mine)} of {limit} in use: {names}). Wait for one to finish or stop it")
        path = slots_dir() / f"{order}-{home_digest(home)}.json"
        write_json(path, {"order": order, "home": str(Path(home).resolve()), "pid": os.getpid(), "start": process_start(os.getpid()),
                          "since": time.time(), "endpoint": endpoint})
        return path


def release_slot(path) -> None:
    try:
        Path(path).unlink()
    except OSError:
        pass


# ------------------------------------------------------------------------------------------------ orders
def parse_order(ref: str):
    m = ORDER_RE.match(ref.strip())
    if not m:
        raise Refused(f"{ref!r} is not WO-NNN or WO-NNN/SN")
    nnn = m.group(1).zfill(3)
    sl = f"S{m.group(2).lower()}" if m.group(2) else None
    stem = f"WO-{nnn}" + (f"-{sl}" if sl else "")
    label = f"WO-{nnn}" + (f"/{sl}" if sl else "")
    return nnn, sl, stem, label


def root_for_home(home: Path) -> Path:
    home = Path(home).resolve()
    if home.name == "debug" and home.parent.name == "outputs":
        return home.parent.parent
    if home.name == "agents" and home.parent.name == "docs":
        return home.parent.parent
    return home.parent


def here() -> Path:
    return Path(__file__).resolve().parent


def make_worktree(home: Path, nnn: str, sl) -> Path:
    cmd = [sys.executable, str(here() / "worktree.py"), "new", nnn] + (["--slice", sl] if sl else []) + \
          [str(root_for_home(home)), "--home", str(home)]
    cp = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if cp.returncode != 0:
        first = (cp.stderr.strip() or cp.stdout.strip()).splitlines()
        raise Refused(first[0] if first else "worktree.py refused")
    for line in cp.stdout.splitlines():
        if line.strip() and not line.startswith("worktree:") and Path(line.strip()).is_dir():
            return Path(line.strip())
    raise Refused("worktree.py printed no worktree path")


def is_folder_order(home: Path, nnn: str) -> bool:
    pat = re.compile(rf"^(?:[A-Za-z]+[-_.]?)?{nnn}(?!\d)(?:[-_.][A-Za-z0-9][\w.-]*)?$")
    wo = Path(home) / "work-orders"
    return wo.is_dir() and any(d.is_dir() and pat.match(d.name) and (d / "order.md").is_file() for d in wo.iterdir())


def order_text(wt_home: Path, nnn: str, sl, label: str) -> str:
    """What the implementer is handed as its order: the slice brief for a slice, the order file otherwise."""
    if sl:
        cp = subprocess.run([sys.executable, str(here() / "slice.py"), "brief", label, str(wt_home)],
                            capture_output=True, text=True, encoding="utf-8", errors="replace")
        if cp.returncode != 0:
            raise Refused(f"slice.py brief failed: {(cp.stderr.strip() or cp.stdout.strip())[:160]}")
        return cp.stdout
    wo = wt_home / "work-orders"
    pat = re.compile(rf"^(?:[A-Za-z]+[-_.]?)?{nnn}(?!\d)[-_.][A-Za-z0-9][\w.-]*\.md$")
    files = sorted(f for f in wo.glob("*.md") if pat.match(f.name)) if wo.is_dir() else []
    if files:
        text = files[0].read_text(encoding="utf-8", errors="replace")
        try:                                       # the memory keeper's live directives for the implementer (WO-203), one home each
            spec = importlib.util.spec_from_file_location("_gitos_local_upkeep", here() / "upkeep.py")
            mod = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = mod
            spec.loader.exec_module(mod)
            keeper = mod.directives_block(wt_home, "implementer")
        except Exception:
            keeper = ""
        return text + ("\n\n" + keeper if keeper else "")
    raise Refused(f"WO-{nnn} has no order file")


def notes_file(wt_home: Path, nnn: str, sl, label: str) -> "Path | None":
    """The worktree's copy of the file the Implementer notes go in: the order file, or the slice's file. None when it cannot be found."""
    try:
        if sl:
            spec = importlib.util.spec_from_file_location("_gitos_local_slice", here() / "slice.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            found = mod.find_slice(wt_home, label)
            return Path(found[2]).resolve() if found else None
        pat = re.compile(rf"^(?:[A-Za-z]+[-_.]?)?{nnn}(?!\d)[-_.][A-Za-z0-9][\w.-]*\.md$")
        files = sorted(f for f in (wt_home / "work-orders").glob("*.md") if pat.match(f.name))
        return files[0].resolve() if files else None
    except Exception:                                   # a prompt line is not worth a refused run
        return None


def build_prompt(label: str, order: str, role: str, visible: bool = False, notes_path=None) -> str:
    who = ("running on a local model in a window the operator can watch. The operator watches but does not answer: "
           "never ask a question and never wait for an answer" if visible else
           "running headless on a local model. There is no operator in the loop: never ask a question and never wait for an answer")
    return (
        f"You are the gitos Implementer for {label}, {who}. Your role brief and your order follow. The order's scope is your contract.\n\n"
        "Rules for this run:\n"
        "- Plan first, then execute. Write the plan into the Implementer notes of your slice or order, not to a person.\n"
        "- Edit only what the scope names. When your work is complete, fill the Implementer notes under their five labels. "
        "For a slice, also change its `status` from in-progress to implemented in its own file.\n"
        "- Run only the tests your change touches, as the order says.\n"
        "- Commit on the branch you are on, naming each file: `git add <path> ...`, then "
        "`git commit -m \"WO-NNN: <what>\" -m \"<more>\"`. Write the message inline: no heredoc, no $(...), no backticks. "
        "Never push, check out another branch, reset, rebase or merge.\n"
        "- Your tools: file read and edit, git status/diff/log/show/add/commit, and python. A command outside that list is "
        + ("held for the operator's answer in the window. Do not try to work around it. Say it in the notes. Run every command from the "
           "current folder (never `git -C <path>`), one plain command per call. Use no `&&`, no `;`, no `$(...)`, no `echo` chains.\n" if visible else
           "refused. Do not try to work around a refusal. Say it in the notes.\n")
        + ((f"- The one file for your Implementer notes (and a slice's status) is the copy in your worktree: {notes_path}. " if notes_path else
            "- The copy of your order in your worktree is the one file for your Implementer notes. ")
           + "Write only inside your current folder. An edit of any file outside it is refused with an error. That includes the main checkout's copy of the order and the "
             "run's own `local-runs` files. The operator is not asked. Take the same path under your "
             "current folder instead. Reading outside it is allowed.\n" if visible else "")
        + ("- Quiet window: every text reply between tool calls is the marker line alone, "
           f"`[gitos · implementer · {label} · <step>]`. No narration, no restated plan, no summary of tool output. "
           "The plan and findings go in the Implementer notes, not the window. Your final message stays but is at most "
           "five lines: what changed, what ran, what is left.\n\n" if visible else
           "- Finish with a short final message: what changed, what ran, what is left.\n\n") +
        f"=== ROLE BRIEF ===\n{role}\n\n=== YOUR ORDER ({label}) ===\n{order}\n")


def ignore_runs(home: Path) -> None:
    """Keep `<home>/local-runs/` (logs, records, prompts) out of the repo: a line in .gitignore unless git already ignores it."""
    try:
        spec = importlib.util.spec_from_file_location("_gitos_local_worktree", here() / "worktree.py")
        wt = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(wt)
        root = root_for_home(home)
        rel = (home.relative_to(root) / RUNS_DIR).as_posix()
        if wt.ensure_ignored(root, rel):
            say(f"local: added `{rel}/` to .gitignore (run logs are not tracked). Commit that line with your next state edit")
    except Exception:
        pass


def role_text() -> str:
    path = here().parent / "references" / "roles" / "implementer.md"
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "(the implementer role brief was not found beside this script. Follow the order below)"


# ------------------------------------------------------------------------------------------------ the dispatch record
def record_dispatch(home: Path, tier: str, label: str) -> bool:
    """One record for the canary's tier distribution, tagged `local`: the guard never sees this dispatch (it is not an Agent call).
    Same file and shape the guard writes, plus `local` and the tier. Bookkeeping: never raises."""
    try:
        spec = importlib.util.spec_from_file_location("_gitos_local_guard", here() / "dispatch_guard.py")
        guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guard)
        path = guard.log_path(root_for_home(home))
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines() if path.is_file() else []
        lines.append(json.dumps({"ts": time.time(), "session": "local", "model": "local", "effort": "local",
                                 "subagent_type": "gitos-implementer", "local": True, "tier": tier, "order": label}))
        with open(path, "w", encoding="utf-8", newline="\n") as stream:
            stream.write("\n".join(lines[-guard.LOG_KEEP:]) + "\n")
        return True
    except Exception:
        return False


# ------------------------------------------------------------------------------------------------ running
def runs_dir(home) -> Path:
    return Path(home) / RUNS_DIR


def save_run(home, stem: str, rec: dict) -> None:
    write_json(runs_dir(home) / f"{stem}.json", rec)


def load_run(home, stem: str):
    rec, _ = read_json(runs_dir(home) / f"{stem}.json")
    return rec


def state_of(rec: dict) -> str:
    """The state a record's process says it is in now: a run that claims to be live but whose supervisor is gone is `lost`."""
    st = rec.get("state", "")
    if st in FINAL:
        return st
    return st if record_alive({"pid": rec.get("pid"), "start": rec.get("pid_start")}) else "lost"


def classify_end(returncode, summary: dict, tail_lines) -> str:
    """How a finished run ended, from the exit code, the `result` event and the last lines of its stream: `done`, or `failed` named
    `context-full` (the request outgrew the model's window) or `server-lost` (the server went away) when the text says so. One place, so a
    visible-window run can classify from its session record the same way. Never `done` for a run that did not end cleanly."""
    if returncode == 0 and not summary.get("is_error"):
        return "done"
    text = "\n".join([str(summary.get("result", "")), *tail_lines])
    if CONTEXT_FULL_RE.search(text):
        return "context-full"
    if SERVER_LOST_RE.search(text):
        return "server-lost"
    return "failed"


def execute(home: Path, stem: str, cfg: dict, slot_path) -> int:
    """Run the child for the run record `stem`, attached to this process; record how it ended. -> the exit code of `dispatch`."""
    rec = load_run(home, stem)
    cfg = with_window(cfg, rec)
    prompt = (runs_dir(home) / f"{stem}.prompt.txt").read_text(encoding="utf-8")
    key, log_path = cfg["api_key"], Path(rec["log"])
    state, summary, code = "failed", {}, 4
    try:
        cmd = child_cmd(cfg)
        env = child_env(cfg)
        kw = {"start_new_session": True} if sys.platform != "win32" else {}
        proc = subprocess.Popen(cmd, cwd=rec["worktree"], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **kw)
    except (OSError, Refused) as exc:
        rec.update(state="failed", ended=time.time(), exit_code=None, note=scrub(f"could not start: {exc}", key))
        save_run(home, stem, rec)
        release_slot(slot_path)
        say(f"local: {rec['order']}: could not start the run ({scrub(str(exc), key)})", sys.stderr)
        return 4
    rec.update(state="running", child_pid=proc.pid, child_start=process_start(proc.pid), started=time.time())
    save_run(home, stem, rec)
    say(f"local: {rec['order']} running on {cfg['model']} (log {log_path})")

    def feed():
        try:
            proc.stdin.write(prompt)
            proc.stdin.close()
        except (OSError, ValueError):
            pass

    tail = collections.deque(maxlen=END_TAIL_LINES)

    def drain():
        with open(log_path, "w", encoding="utf-8", newline="\n") as log:
            for line in proc.stdout:
                log.write(scrub(line, key))
                log.flush()
                tail.append(line.rstrip("\n")[:2000])
                if line.startswith("{"):
                    try:
                        obj = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(obj, dict) and obj.get("type") == "result":
                        summary.update(obj)

    ended = []
    threads = [threading.Thread(target=feed, daemon=True), threading.Thread(target=drain, daemon=True)]
    for t in threads:
        t.start()
    try:
        proc.wait(timeout=cfg["timeout_s"])
        state = "done"                     # settled below, once the stream is drained
    except subprocess.TimeoutExpired:
        ended += kill_tree(proc.pid)
        state = "timeout"
    except KeyboardInterrupt:
        ended += kill_tree(proc.pid)
        state = "stopped"
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        ended += kill_tree(proc.pid)
    for t in threads:
        t.join(timeout=10)
    if ended:
        with open(log_path, "a", encoding="utf-8", newline="\n") as log:
            log.write(scrub(f"{time.strftime('%H:%M:%S')} {ended_line(ended)}", key) + "\n")
    if state == "done":
        state = classify_end(proc.returncode, summary, list(tail))
    latest = load_run(home, stem) or rec
    if latest.get("stop_requested") and state != "done":
        state = "stopped"
    code = 0 if state == "done" else 4
    latest.update(state=state, ended=time.time(), exit_code=proc.returncode, num_turns=summary.get("num_turns"),
                  result=scrub(str(summary.get("result", ""))[:400], key))
    save_run(home, stem, latest)
    release_slot(slot_path)
    say(f"local: {rec['order']} {state} (exit {proc.returncode}, {summary.get('num_turns', '?')} turns). Log {log_path}")
    return code


def supervisor():
    """`gitos_supervisor.py` beside this script, loaded once: the sprint's launcher and the places it keeps session logs."""
    global _SUPERVISOR
    if _SUPERVISOR is None:
        spec = importlib.util.spec_from_file_location("_gitos_local_supervisor", here() / "gitos_supervisor.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        _SUPERVISOR = mod
    return _SUPERVISOR


_SUPERVISOR = None


def visible_timing() -> "tuple[float, float]":
    """-> (seconds between reads of a visible run's record, seconds it must be still before the run counts as ended). The sprint's own quiet
    time is the default; the two environment seams exist for tests."""
    def seam(name: str, default: float) -> float:
        try:
            value = float(os.environ.get(name, ""))
        except ValueError:
            return default
        return value if value > 0 else default
    return seam("GITOS_LOCAL_POLL_S", VISIBLE_POLL_S), seam("GITOS_LOCAL_QUIET_S", supervisor().QUIET_SECONDS)


class SessionRecord:
    """A session's own record, Claude Code's transcript JSONL, read as it grows. It keeps what the end of a visible run needs: the number of
    assistant turns (distinct message ids), whether the last turn is `end` (an assistant turn that ended with no tool call pending), `error`
    (an API error the session wrote) or `work`, the last assistant text, and the last assistant lines for `classify_end`. Only assistant text
    is kept: the prompt the session was given (the role brief and the order) must never be matched as a failure's wording."""

    def __init__(self, path):
        self.path, self.pos, self.partial = Path(path), 0, b""
        self.turn_ids, self.kind, self.text = set(), "", ""
        self.tail = collections.deque(maxlen=END_TAIL_LINES)

    @property
    def turns(self) -> int:
        return len(self.turn_ids)

    def mtime(self) -> "float | None":
        try:
            return self.path.stat().st_mtime
        except OSError:
            return None

    def poll(self) -> None:
        """Read what was appended since the last call; a half-written last line waits for the next."""
        try:
            if self.path.stat().st_size < self.pos:
                self.pos, self.partial = 0, b""
            with open(self.path, "rb") as fh:
                fh.seek(self.pos)
                data = fh.read()
        except OSError:
            return
        self.pos += len(data)
        *lines, self.partial = (self.partial + data).split(b"\n")
        for raw in lines:
            self.take(raw)

    def take(self, raw: bytes) -> None:
        try:
            obj = json.loads(raw.decode("utf-8", errors="replace"))
        except ValueError:
            return
        if not isinstance(obj, dict) or obj.get("type") not in ("user", "assistant") or obj.get("isSidechain"):
            return
        if obj["type"] == "user":
            self.kind = "work"
            return
        msg = obj.get("message") if isinstance(obj.get("message"), dict) else {}
        blocks = msg.get("content") if isinstance(msg.get("content"), list) else []
        text = " ".join(str(b.get("text", "")) for b in blocks if isinstance(b, dict) and b.get("type") == "text")
        if isinstance(msg.get("content"), str):
            text = msg["content"]
        if obj.get("isApiErrorMessage"):
            self.kind, self.text = "error", text
            self.tail.append(text[:2000])
            return
        self.turn_ids.add(msg.get("id") or obj.get("uuid") or len(self.turn_ids))
        calling = any(isinstance(b, dict) and b.get("type") == "tool_use" for b in blocks)
        self.kind = "end" if msg.get("stop_reason") in TURN_END_REASONS and not calling else "work"
        if text:
            self.text = text
            self.tail.append(text[:2000])


def visible_verdict(view: SessionRecord, returncode, still_s: float, quiet_s: float, max_turns: int) -> "tuple[str, str, bool] | None":
    """-> (state, why, kill) once a visible run has ended, else None. While the session is alive the run ends when its last turn ended (or
    was an API error) and the record has been still for `quiet_s` (a reply is never cut by a late write); a run still working at `max_turns`
    turns is failed and its session killed. A session that exited ends the run at once: cleanly after a finished turn is `done`, before one is
    `stopped` (the operator closed it), with an error code it is read by `classify_end`. There is no time limit here: `timeout_s` is headless."""
    if returncode is not None:
        if view.kind == "error":
            return classify_end(1, {"is_error": True, "result": view.text}, list(view.tail)), "", False
        if returncode == 0:
            return ("done", "", False) if view.kind == "end" else ("stopped", "the session was closed before its last turn ended", False)
        return classify_end(returncode, {"is_error": True, "result": view.text}, list(view.tail)), "", False
    if view.kind in ("end", "error") and still_s >= quiet_s:
        code = 0 if view.kind == "end" else 1
        return classify_end(code, {"is_error": code != 0, "result": view.text}, list(view.tail)), "", False
    if view.turns >= max_turns and view.kind == "work":
        return "failed", f"max_turns {max_turns} reached", True
    return None


def window_title(label: str, model: str) -> str:
    return f"gitos local {label} on {model}"


def launch_visible(home: Path, stem: str, label: str, slot: Path, cfg: dict) -> None:
    """Open the window: the sprint's launcher runs `_window` (this script's driver) in a new PowerShell console, and this waits until the
    driver reports the session started. The title and the command line carry the order and the model, never the key (the driver reads it from
    the machine config). Raises Refused when the window did not start; nothing is left running then except what the window itself did."""
    sup = supervisor()
    argv = ["_window", str(home), stem, str(slot)]
    code = sup.launch_window(argparse.Namespace(argv=argv), root_for_home(home), dict(os.environ), script=Path(__file__).resolve(),
                             title=window_title(label, cfg["model"]), label=label, prog="local", argv=argv)
    if code != 0:
        rec = load_run(home, stem) or {}
        rec.update(state="failed", ended=time.time(), note="the window could not be started")
        save_run(home, stem, rec)
        raise Refused("the window could not be started. Nothing is running (--headless runs without a window)")
    end = time.time() + WINDOW_WAIT_S
    while time.time() < end:
        cur = load_run(home, stem) or {}
        if cur.get("state") == "running":
            return
        if cur.get("state") in FINAL:
            raise Refused(f"{label}: the run ended as it started ({cur.get('state')}: {cur.get('note', '')})")
        time.sleep(0.3)
    raise Refused(f"{label}: the window opened but no session started within {WINDOW_WAIT_S:g} s: look at the window "
                  "(a first-use question, such as trusting the folder, waits there)")


def window_ops(home: Path):
    """The sprint's `Ops` for closing a session. `GITOS_LOCAL_EXIT_FILE` (a test seam) replaces typing `/exit` into the console, which a test
    process must never do to the console it shares."""
    sup = supervisor()

    class WindowOps(sup.Ops):
        def send_exit(self) -> None:
            seam = os.environ.get("GITOS_LOCAL_EXIT_FILE")
            if seam:
                Path(seam).write_text("/exit", encoding="utf-8")
            else:
                super().send_exit()

    return WindowOps(root_for_home(home), home, dict(os.environ), "")


def close_done_session(proc, view: SessionRecord, seconds: int, home: Path, note) -> None:
    """A run recorded `done`: after `seconds` (`close_when_done`) close its session the way the managed driver does (`/exit` once idle, the
    process tree only if that fails), so the window closes by itself. The record stays `done`. A session the operator went on with during the
    wait (its record grew) or a Ctrl-C in the wait keeps the window open."""
    sup = supervisor()
    say(f"local: closing in {seconds} s (close_when_done)")
    before = view.mtime()
    try:
        time.sleep(seconds)
    except KeyboardInterrupt:
        say("local: closing cancelled. The session stays open")
        return
    if proc.poll() is not None:
        return
    if view.mtime() != before:
        say("local: the session was used again. It stays open")
        return
    try:
        wait = float(os.environ.get("GITOS_LOCAL_EXIT_WAIT_S", "")) or sup.EXIT_WAIT_SECONDS
    except ValueError:
        wait = sup.EXIT_WAIT_SECONDS
    info = sup.close_session(proc, window_ops(home), wait_s=wait)
    note(f"closed by {info['method']} in {info['seconds']} s (close_when_done {seconds})")


def execute_visible(home: Path, stem: str, cfg: dict, slot_path) -> int:
    """The window's driver, for the run record `stem`: start the interactive session in the order's worktree (it shares this console), then
    read its transcript until `visible_verdict` ends the run, record the state, free the slot, and leave the session open for the operator.
    -> 0 when the run ended `done` (the window closes with the session), else 4 (the window stays open to be read)."""
    sup = supervisor()
    rec = load_run(home, stem)
    if not rec:
        raise Refused(f"no run record for {stem}")
    cfg = with_window(cfg, rec)
    key, log_path, worktree = cfg["api_key"], Path(rec["log"]), Path(rec["worktree"])
    sid = str(uuid.uuid4())
    transcript = sup.project_log_dir(worktree, os.environ) / f"{sid}.jsonl"

    def note(text: str) -> None:
        with open(log_path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(scrub(f"{time.strftime('%H:%M:%S')} {text}", key) + "\n")

    try:
        settings_file = runs_dir(home) / f"{stem}.settings.json"
        write_json(settings_file, visible_settings(cfg, settings_env_names(worktree), edit_deny_rules(root_for_home(home), home, worktree)))
        cmd = visible_cmd(cfg, sid, opening_prompt(rec["order"], runs_dir(home) / f"{stem}.prompt.txt"), runs_dir(home), settings_file=settings_file)
        proc = subprocess.Popen(cmd, cwd=str(worktree), env=child_env(cfg, visible=True))
    except (OSError, Refused) as exc:
        rec.update(state="failed", ended=time.time(), exit_code=None, note=scrub(f"could not start: {exc}", key))
        save_run(home, stem, rec)
        release_slot(slot_path)
        say(f"local: {rec['order']}: could not start the session ({scrub(str(exc), key)})", sys.stderr)
        return 4
    me = os.getpid()
    rec.update(mode="visible", state="running", pid=me, pid_start=process_start(me), child_pid=proc.pid, child_start=process_start(proc.pid),
               session=sid, transcript=str(transcript), started=time.time())
    save_run(home, stem, rec)
    with slot_lock():                                   # the slot now follows this driver: it counts until the end is recorded
        write_json(slot_path, {"order": stem, "home": str(home), "pid": me, "start": process_start(me), "since": time.time(),
                               "endpoint": rec.get("endpoint") or "default"})
    note(f"session {sid} started on {cfg['model']}. Record {transcript}")
    note(f"window {cfg['context_window']} (from {rec.get('window_source')})" if cfg.get("context_window") else "window unset: compaction uses Claude Code's guess")
    say(f"local: {rec['order']} running on {cfg['model']}. Session {sid}")
    poll, quiet = visible_timing()
    view = SessionRecord(transcript)
    verdict = None
    while verdict is None:
        try:
            time.sleep(poll)
            view.poll()
            m = view.mtime()
            verdict = visible_verdict(view, proc.poll(), time.time() - m if m else 0.0, quiet, int(cfg["max_turns"]))
        except KeyboardInterrupt:              # Ctrl-C in the shared console reaches the session too: it decides (a second one exits it)
            continue
    state, why, kill = verdict
    if kill and proc.poll() is None:
        ended = kill_tree(proc.pid)
        if ended:
            note(ended_line(ended))
    latest = load_run(home, stem) or rec
    if latest.get("stop_requested") and state != "done":
        state, why = "stopped", why or "stop requested"
    latest.update(state=state, ended=time.time(), exit_code=proc.poll(), num_turns=view.turns, note=scrub(why, key),
                  result=scrub(view.text[:400], key))
    save_run(home, stem, latest)
    release_slot(slot_path)
    note(f"{state}{': ' + why if why else ''} after {view.turns} turns")
    say(f"local: {rec['order']} {state}{': ' + why if why else ''} ({view.turns} turns). Session record {transcript}")
    if proc.poll() is None and state == "done" and int(cfg.get("close_when_done") or 0) > 0:
        close_done_session(proc, view, int(cfg["close_when_done"]), home, note)
    if proc.poll() is None:
        say("local: the session stays open to be read. Close it (/exit) when done")
        while proc.poll() is None:
            try:
                proc.wait()
            except KeyboardInterrupt:
                continue
    return 0 if state == "done" else 4


def cmd_window(args) -> int:
    machine, _ = load_machine()
    home = Path(args.home).resolve()
    rec = load_run(home, args.stem) or {}
    return execute_visible(home, args.stem, endpoint_cfg(machine, rec.get("endpoint") or "default"), Path(args.slot))


def cmd_dispatch(args) -> int:
    home = Path(args.home).resolve()
    nnn, sl, stem, label = parse_order(args.order)
    machine, problem = load_machine()
    cfg = effective(machine)
    if problem:
        raise Refused(f"local model is off: {problem}")
    if not cfg["enabled"]:
        raise Refused("local model is off on this machine (settings: enabled=true to turn it on)")
    mode, rproblem = load_repo_mode(home)
    if mode == "off":
        raise Refused("local model is off for this repo" + (f" ({rproblem})" if rproblem else ""))
    eps = endpoints(machine)
    if not eps:
        if TIERS.index(args.tier) > TIERS.index(cfg["max_tier"]):          # today's order: the tier ceiling is named before a missing server
            raise Refused(f"{label} is tier {args.tier}, above what the local model handles ({cfg['max_tier']}): dispatch it normally")
        raise Refused("the local model has no server URL or model set")
    if sl is None and is_folder_order(home, nnn):
        raise Refused(f"WO-{nnn} is a folder order: name the slice (WO-{nnn}/SN)")
    if not args.headless and PLATFORM != "win32":
        raise Refused("a visible run opens a PowerShell window, which needs Windows: add --headless")
    # the top-level window first, so a stored sub-floor value refuses before any server probe; the chosen endpoint's own
    # window is checked again after selection (WO-248 R1)
    check_window_floor(cfg["context_window"])
    window = window_source = None
    if args.endpoint:
        ep = next((e for e in eps if e["name"] == args.endpoint), None)
        if ep is None:
            raise Refused(f"there is no endpoint named {args.endpoint!r} (endpoints: {', '.join(e['name'] for e in eps)})")
        if TIERS.index(args.tier) > TIERS.index(ep["max_tier"]):
            raise Refused(f"{label} is tier {args.tier}, above what the local model handles ({ep['max_tier']}): dispatch it normally")
        down = server_answers(ep["base_url"], ep["api_key"])
        if down:
            say(f"local: the server did not answer ({down}). Offer a normal dispatch", sys.stderr)
            return 3
        cfg, skips, resolved = ep, [], False
    else:
        live = live_slots()                        # a best effort without the lock; reserve_slot counts again under the lock
        cfg, skips, resolved = None, [], False
        for ep in eps:
            if TIERS.index(args.tier) > TIERS.index(ep["max_tier"]):
                skips.append((ep["name"], "tier", ""))
            elif len(eps) > 1 and sum(1 for r in live if (r.get("endpoint") or "default") == ep["name"]) >= int(ep["slots"]):
                skips.append((ep["name"], "full", ""))     # a single endpoint's fullness is left to reserve_slot, so its refusal is today's
            elif (down := server_answers(ep["base_url"], ep["api_key"])):
                skips.append((ep["name"], "down", down))
            else:
                try:                                # a pooled walk skips an endpoint whose window is refused (WO-248 R1); a lone one refuses as before
                    window, window_source = resolve_window(ep, ep["base_url"], ep["api_key"], ep["model"])
                except Refused as exc:
                    if len(eps) == 1:
                        raise
                    skips.append((ep["name"], "window", str(exc)))
                    continue
                cfg, resolved = ep, True
                break
        if cfg is None:
            reasons = {why for _, why, _ in skips}
            if reasons == {"tier"}:
                highest = max(TIERS.index(e["max_tier"]) for e in eps)
                raise Refused(f"{label} is tier {args.tier}, above what the local model handles ({TIERS[highest]}): dispatch it normally")
            if reasons == {"down"}:
                if len(eps) == 1:
                    say(f"local: the server did not answer ({skips[0][2]}). Offer a normal dispatch", sys.stderr)
                else:
                    for down_name, _, down_err in skips:
                        say(f"local: the server {down_name} did not answer ({down_err}). Offer a normal dispatch", sys.stderr)
                return 3
            if reasons == {"window"}:
                raise Refused("; ".join(f"endpoint {w}: {why}" for w, _, why in skips))
            same = [r for r in live if r.get("order") == stem and r.get("home") == str(home)]
            if same:
                raise Refused(f"{stem} already has a local run in progress")
            usage = ", ".join(f"{e['name']} {sum(1 for r in live if (r.get('endpoint') or 'default') == e['name'])}/{e['slots']}" for e in eps)
            raise Refused(f"no free local slot ({usage}). Wait for one to finish or stop it")
    check_window_floor(cfg["context_window"])       # the chosen endpoint's own window, not only the top-level one (WO-248 R1)
    if args.endpoint or len(eps) > 1:
        say(f"local: endpoint {cfg['name']} ({cfg['model']} at {cfg['base_url']})"
            + (". Skipped " + ", ".join(f"{n} ({w})" for n, w, _ in skips) if skips else ""))
    if not resolved:
        window, window_source = resolve_window(cfg, cfg["base_url"], cfg["api_key"], cfg["model"])
    if window:
        say(f"local: window {window} (from {window_source})")
    else:
        say("local: context_window unset: compaction will use Claude Code's guess")
    slot = reserve_slot(int(cfg["slots"]), stem, home, cfg["name"])
    handed_off = False
    try:
        worktree = make_worktree(home, nnn, sl)
        wt_home = worktree / home.relative_to(root_for_home(home))
        prompt = build_prompt(label, order_text(wt_home, nnn, sl, label), role_text(), visible=not args.headless,
                              notes_path=notes_file(wt_home, nnn, sl, label))
        record_dispatch(home, args.tier, label)
        ignore_runs(home)
        rdir = runs_dir(home)
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / f"{stem}.prompt.txt").write_text(prompt, encoding="utf-8", newline="\n")
        rec = {"order": label, "stem": stem, "tier": args.tier, "model": cfg["model"], "endpoint": cfg["name"], "thinking": cfg["thinking"],
               "worktree": str(worktree), "log": str(rdir / f"{stem}.log"), "state": "starting", "since": time.time(),
               "mode": "headless" if args.headless else "visible", "window": window, "window_source": window_source,
               "pid": os.getpid(), "pid_start": process_start(os.getpid())}
        save_run(home, stem, rec)
        if not args.headless:
            launch_visible(home, stem, label, slot, cfg)
            handed_off = True                  # the window's driver owns the slot now and frees it when the end is recorded
            say(f"local: {label} running on {cfg['model']} in a window. `status` and `stop` follow it. Log {rec['log']}")
            return 0
        if args.detach:
            kw = ({"creationflags": 0x00000008 | 0x00000200 | 0x08000000} if sys.platform == "win32" else {"start_new_session": True})
            sup = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "_supervise", str(home), stem, str(slot)],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
            rec.update(pid=sup.pid, pid_start=process_start(sup.pid))
            save_run(home, stem, rec)
            with slot_lock():
                write_json(slot, {"order": stem, "home": str(home), "pid": sup.pid, "start": process_start(sup.pid), "since": time.time(),
                                  "endpoint": cfg["name"]})
            handed_off = True
            say(f"local: {label} started detached on {cfg['model']}. Log {rec['log']}. `status` and `stop` follow it")
            return 0
        handed_off = True                      # execute() frees the slot itself on every way out
        return execute(home, stem, cfg, slot)
    except BaseException:
        if not handed_off:
            release_slot(slot)
        raise


def cmd_supervise(args) -> int:
    machine, _ = load_machine()
    rec = load_run(Path(args.home), args.stem) or {}
    return execute(Path(args.home), args.stem, endpoint_cfg(machine, rec.get("endpoint") or "default"), Path(args.slot))


# ------------------------------------------------------------------------------------------------ status / stop
def fmt_elapsed(seconds: float) -> str:
    s = max(0, int(seconds))
    return f"{s // 3600:d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def list_runs(home) -> list:
    out = []
    d = runs_dir(home)
    if not d.is_dir():
        return out
    for f in sorted(d.glob("*.json")):
        rec, _ = read_json(f)
        if not rec or "order" not in rec:
            continue
        st = state_of(rec)
        began = rec.get("started") or rec.get("since") or time.time()
        end = rec.get("ended") if st in FINAL else time.time()
        out.append({"order": rec["order"], "state": st, "elapsed_s": int((end or time.time()) - began), "model": rec.get("model", ""),
                    "endpoint": rec.get("endpoint", ""), "mode": rec.get("mode", ""), "thinking": rec.get("thinking", ""),
                    "tier": rec.get("tier", ""), "exit_code": rec.get("exit_code"),
                    "log": rec.get("log", ""), "worktree": rec.get("worktree", "")})
    return out


def cmd_status(args) -> int:
    home = Path(args.home) if args.home else Path.cwd() / ".gitos"
    runs = list_runs(home)
    if args.json:
        say(json.dumps(runs, indent=2))
        return 0
    if not runs:
        say("local: no runs")
    machine, _ = load_machine()
    try:
        eps = endpoints(machine)
    except Refused:
        eps = []
    pool = len(eps) > 1
    for r in runs:
        say(f"{r['order']}  {r['state']}  {fmt_elapsed(r['elapsed_s'])}  {r['model']}"
            + (f"  endpoint {r['endpoint']}" if pool and r.get("endpoint") else "")
            + f"  log {r['log']}"
            + (f"  exit {r['exit_code']}" if r["exit_code"] is not None else ""))
    if pool:
        live = live_slots()
        say("local: slots " + ", ".join(
            f"{e['name']} {sum(1 for r in live if (r.get('endpoint') or 'default') == e['name'])}/{e['slots']}" for e in eps))
    return 0


def cmd_stop(args) -> int:
    home = Path(args.home).resolve()
    _, _, stem, label = parse_order(args.order)
    rec = load_run(home, stem)
    if not rec:
        say(f"local: {label}: no local run recorded", sys.stderr)
        return 1
    st = state_of(rec)
    if st in FINAL:
        say(f"local: {label} is not running ({st})")
        return 0
    rec["stop_requested"] = time.time()
    save_run(home, stem, rec)
    child = rec.get("child_pid")
    if isinstance(child, int) and record_alive({"pid": child, "start": rec.get("child_start")}):
        born = str(rec.get("child_start") or "")
        ended = kill_tree(child, int(born) if born.isdigit() else None)
        if ended and rec.get("log"):
            with contextlib.suppress(OSError), open(rec["log"], "a", encoding="utf-8", newline="\n") as log:
                log.write(f"{time.strftime('%H:%M:%S')} stop: {ended_line(ended)}\n")
    if st == "lost":
        rec.update(state="stopped", ended=time.time())
        save_run(home, stem, rec)
        for r in live_slots():
            if r.get("order") == stem and r.get("home") == str(home):
                release_slot(r["_file"])
    say(f"local: {label} stop requested")
    return 0


# ------------------------------------------------------------------------------------------------ main
def build_parser():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("settings")
    p.add_argument("--repo", default=None, metavar="HOME")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("set")
    p.add_argument("pairs", nargs="*", metavar="KEY=VALUE")
    p.add_argument("--repo", default=None, metavar="HOME")
    p.add_argument("--unset", action="append", default=[], metavar="KEY", help="remove a machine setting so its built-in default applies (repeatable)")
    p.add_argument("--key-stdin", action="store_true", help="read the API key from stdin (it stays off the command line)")
    p.add_argument("--endpoint", default=None, metavar="NAME", help="set the keys on one listed endpoint (default: the top-level pair)")
    p.add_argument("--remove-endpoint", default=None, metavar="NAME", help="delete a listed endpoint")
    p = sub.add_parser("test")
    p.add_argument("--url")
    p.add_argument("--model")
    p.add_argument("--thinking")
    p.add_argument("--key-stdin", action="store_true")
    p.add_argument("--endpoint", default=None, metavar="NAME", help="test one listed endpoint. Without it, every endpoint in order (with --url, --model or --key-stdin: one test of those)")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("dispatch")
    p.add_argument("order")
    p.add_argument("home")
    p.add_argument("--tier", required=True, choices=TIERS, help="the tier the order was dispatched at")
    p.add_argument("--endpoint", default=None, metavar="NAME", help="pin one endpoint. Without it the first that fits is taken")
    p.add_argument("--headless", action="store_true", help="run `claude -p` with no window (unattended, and has the time limit)")
    p.add_argument("--detach", action="store_true", help="headless only: return at once. A visible run returns once its window is up")
    p = sub.add_parser("status")
    p.add_argument("home", nargs="?")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("stop")
    p.add_argument("order")
    p.add_argument("home")
    p = sub.add_parser("_supervise")
    p.add_argument("home")
    p.add_argument("stem")
    p.add_argument("slot")
    p = sub.add_parser("_window")
    p.add_argument("home")
    p.add_argument("stem")
    p.add_argument("slot")
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    fn = {"settings": cmd_settings, "set": cmd_set, "test": cmd_test, "dispatch": cmd_dispatch, "status": cmd_status,
          "stop": cmd_stop, "_supervise": cmd_supervise, "_window": cmd_window}[args.cmd]
    try:
        return fn(args)
    except Refused as exc:
        say(f"local: {exc}", sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
