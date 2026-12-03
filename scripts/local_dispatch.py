#!/usr/bin/env python3
"""local_dispatch - run one work order's implementer on a model server of the operator's own, as a headless process.

Opt-in and invisible while off: with no `~/.claude/gitos-local.json` nothing here changes anything, and every command says "off".

    python local_dispatch.py settings [--repo HOME] [--json]
    python local_dispatch.py set [--repo HOME] [--key-stdin] KEY=VALUE ...
    python local_dispatch.py test [--url URL] [--model M] [--thinking T] [--key-stdin] [--json]
    python local_dispatch.py dispatch WO-NNN[/SN] HOME --tier light|standard|deep [--detach]
    python local_dispatch.py status [HOME] [--json]
    python local_dispatch.py stop WO-NNN[/SN] HOME

Two layers of configuration, both plain JSON:
  machine  `~/.claude/gitos-local.json`  {enabled, base_url, model, api_key?, thinking, max_tier, slots, max_turns?, timeout_s?}
           `thinking` is off | low | medium | high | <token count>; `max_tier` is light | standard (default light); `slots`
           defaults to 1. The API key is write-only: no command prints, logs or returns it (`settings` shows set / unset).
  repo     `<home>/local.json`            {mode: inherit | off | default-local}; a missing file is `inherit`.

`dispatch` refuses unless the machine switch is on, the repo mode is not `off` and the tier the order was dispatched at is at or
below `max_tier`; then (in this order) it checks the server answers, takes a slot, makes the order's worktree with `worktree.py new`,
writes a dispatch record tagged `local` to the log the canary's tier distribution reads, and starts `claude -p` in that worktree:
its own environment (every inherited ANTHROPIC_* / CLAUDE_CODE_* variable dropped, the server, the model for every alias and for
subagents, the thinking budget), `--permission-mode acceptEdits` with an explicit `--allowedTools` list, the user's personal settings
files left out (`--setting-sources project,local`: a broad allow rule of the operator's must not widen the list), `--max-turns`,
`--output-format stream-json` into `<home>/local-runs/<order>.log`, and a time limit. It never passes `bypassPermissions` or
`--dangerously-skip-permissions`. `dispatch` stays attached until the run exits (`--detach` returns at once and a supervising process
records the end); `status` lists the runs and `stop` ends one.

How the thinking budget reaches the server (probed against Claude Code 2.1.334 with a recording stub): for a model name Claude Code does not
recognise it sends `thinking: {type: adaptive}` and ignores the MAX_THINKING_TOKENS number, so a budget set that way never arrives. The
budget is therefore sent through CLAUDE_CODE_EXTRA_BODY (`thinking: {type: enabled, budget_tokens: N}`, merged into the request body);
`off` is MAX_THINKING_TOKENS=0, which omits the field; CLAUDE_CODE_EFFORT_LEVEL=auto stops Claude Code sending an `output_config.effort`.

Exit codes: 0 done (dispatch: the run ended clean), 1 refused or failed (one line says why), 2 usage, 3 the server did not answer
(no worktree was made; offer a normal dispatch), 4 the run failed, timed out or was stopped (the log says which).
Test seams: GITOS_LOCAL_CLAUDE names the `claude` executable to run (a `.py` is run by this interpreter). Stdlib only.
"""
from __future__ import annotations

import argparse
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
            "max_turns": 150, "timeout_s": 3600}
MACHINE_KEYS = ("enabled", "base_url", "model", "api_key", "thinking", "max_tier", "slots", "max_turns", "timeout_s")
PLACEHOLDER_TOKEN = "local"                  # Claude Code needs some credential, or it keeps a saved claude.ai login for the requests
ALLOWED_TOOLS = ("Read", "Glob", "Grep", "Edit", "Write",
                 "Bash(git status *)", "Bash(git diff *)", "Bash(git log *)", "Bash(git show *)", "Bash(git rev-parse *)",
                 "Bash(git add *)", "Bash(git commit *)", "Bash(python *)", "Bash(python3 *)", "Bash(py *)")
DENIED_TOOLS = ("Bash(git push *)", "Bash(git reset *)", "Bash(git clean *)", "Bash(git rebase *)", "Bash(git merge *)",
                "Bash(git worktree *)", "Bash(git checkout *)", "Bash(git switch *)")
FINAL = ("done", "failed", "timeout", "stopped")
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
    raise Refused(f"unknown setting {key!r} (settings: {', '.join(MACHINE_KEYS)}; with --repo also mode)")


# ------------------------------------------------------------------------------------------------ settings / set
def view(home=None) -> dict:
    machine, problem = load_machine()
    cfg = effective(machine)
    out = {"config": str(machine_path()), "configured": machine_path().is_file(), "machine": mask(cfg),
           "default": [k for k in DEFAULTS if machine.get(k) is None]}
    if problem:
        out["machine"]["enabled"] = False
        out["problem"] = problem
    if home is not None:
        mode, rproblem = load_repo_mode(home)
        out["repo"] = {"mode": mode}
        if rproblem:
            out["repo_problem"] = rproblem
        on = bool(out["machine"]["enabled"]) and mode != "off"
        out["local_here"] = {"enabled": on, "automatic": on and mode == "default-local", "max_tier": cfg["max_tier"]}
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
        say(f"local model: {'on' if m['enabled'] else 'off'}; server {m['base_url'] or '(none)'}; model {m['model'] or '(none)'}; "
            f"thinking {m['thinking']}; up to tier {m['max_tier']}; slots {m['slots']}; api_key {m['api_key']}")
    if "problem" in v:
        say(f"problem: {v['problem']}")
    if "repo" in v:
        say(f"this repo: {v['repo']['mode']}" + (f" ({v['repo_problem']})" if "repo_problem" in v else ""))
    return 0


def read_key_stdin() -> str:
    return sys.stdin.read().strip()


def cmd_set(args) -> int:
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
    if not pairs and not unset:
        raise Refused("nothing to set: give KEY=VALUE ... or --unset KEY")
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
            raise Refused(f"{problem}; fix or delete it before setting values")
        changed = bool(machine_new) or any(k in machine for k in unset)
        for key in unset:
            machine.pop(key, None)
        for key, value in machine_new.items():
            if key == "api_key" and value == "":
                machine.pop("api_key", None)
            else:
                machine[key] = value
        if changed:
            write_json(machine_path(), machine, private=True)
    if repo:
        write_json(Path(args.repo) / REPO_FILE, repo)
    for key in list(machine_new) + list(repo):
        shown = ("set" if machine_new.get(key) else "unset") if key == "api_key" else (machine_new.get(key, repo.get(key)))
        say(f"ok: {key} = {shown}")
    for key in unset:
        say(f"ok: {key} unset (default {'none' if key == 'api_key' else DEFAULTS[key]!r})")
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


def server_answers(base: str, key: str) -> str:
    """"" when the server answers anything over HTTP (even an error status), else the reason it did not."""
    _, _, _, err = http("GET", base + "/v1/models", key, timeout=5)
    return err


def run_test(base: str, model: str, thinking, key: str) -> dict:
    """The Test: one models request and one short Messages request. -> a result dict; `ok` is the verdict, `message` the one line."""
    res = {"ok": False, "models": [], "model": model, "latency_ms": None, "thinking": thinking, "cap": "n/a", "message": ""}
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
        res["message"] = ("the server lists models but has no /v1/messages: Claude Code speaks the Anthropic Messages API, "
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
    cap = {"honoured": "; the thinking cap looks honoured", "ignored": "; the server ignored the cap: set it server-side",
           "n/a": ""}[res["cap"]]
    res["message"] = f"OK {res['latency_ms']} ms; models: {', '.join(ids) or '(none listed)'}; model {model}{cap}"
    return res


def cmd_test(args) -> int:
    machine, problem = load_machine()
    cfg = effective(machine)
    key = read_key_stdin() if args.key_stdin else cfg["api_key"]
    thinking = parse_thinking(args.thinking) if args.thinking else cfg["thinking"]
    res = run_test(parse_url(args.url) if args.url else cfg["base_url"], args.model or cfg["model"], thinking, key)
    if args.json:
        say(json.dumps(res))
    else:
        say(res["message"] if res["ok"] else f"FAIL: {res['message']}")
    return 0 if res["ok"] else 1


# ------------------------------------------------------------------------------------------------ the child process
def child_env(cfg: dict, base: "dict | None" = None) -> dict:
    """The environment of the headless run: nothing inherited that steers the endpoint, the model, thinking or the effort, then ours."""
    env = {k: v for k, v in (os.environ if base is None else base).items()
           if not (k.startswith(("ANTHROPIC_", "CLAUDE_CODE_")) or k == "MAX_THINKING_TOKENS")}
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
    budget = thinking_budget(cfg["thinking"])
    env["MAX_THINKING_TOKENS"] = str(budget)
    if budget:
        env["CLAUDE_CODE_EXTRA_BODY"] = json.dumps({"thinking": {"type": "enabled", "budget_tokens": budget}})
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
        raise Refused("the run would skip permission checks; refused")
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


def kill_tree(pid: int) -> None:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)
        return
    import signal
    try:
        os.killpg(pid, signal.SIGKILL)
    except OSError:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass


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


def reserve_slot(limit: int, order: str, home) -> Path:
    with slot_lock():
        live = live_slots()
        same = [r for r in live if r.get("order") == order and r.get("home") == str(Path(home).resolve())]
        if same:
            raise Refused(f"{order} already has a local run in progress")
        if len(live) >= limit:
            names = ", ".join(r.get("order", "?") for r in live)
            raise Refused(f"no free local slot ({len(live)} of {limit} in use: {names}); wait for one to finish or stop it")
        path = slots_dir() / f"{order}-{home_digest(home)}.json"
        write_json(path, {"order": order, "home": str(Path(home).resolve()), "pid": os.getpid(), "start": process_start(os.getpid()),
                          "since": time.time()})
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
        return files[0].read_text(encoding="utf-8", errors="replace")
    raise Refused(f"WO-{nnn} has no order file")


def build_prompt(label: str, order: str, role: str) -> str:
    return (
        f"You are the gitos Implementer for {label}, running headless on a local model. There is no operator in the loop: "
        "never ask a question and never wait for an answer. Your role brief and your order follow; the order's scope is your contract.\n\n"
        "Rules for this run:\n"
        "- Plan first, then execute. Write the plan into the Implementer notes of your slice or order, not to a person.\n"
        "- Edit only what the scope names. When your work is complete, fill the Implementer notes under their five labels "
        "and, for a slice, change its `status` from in-progress to implemented in its own file.\n"
        "- Run only the tests your change touches, as the order says.\n"
        "- Commit on the branch you are on, naming each file: `git add <path> ...`, then "
        "`git commit -m \"WO-NNN: <what>\" -m \"<more>\"`. Write the message inline: no heredoc, no $(...), no backticks. "
        "Never push, check out another branch, reset, rebase or merge.\n"
        "- Your tools: file read and edit, git status/diff/log/show/add/commit, and python. A command outside that list is refused; "
        "do not try to work around a refusal, say it in the notes.\n"
        "- Finish with a short final message: what changed, what ran, what is left.\n\n"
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
            say(f"local: added `{rel}/` to .gitignore (run logs are not tracked); commit that line with your next state edit")
    except Exception:
        pass


def role_text() -> str:
    path = here().parent / "references" / "roles" / "implementer.md"
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "(the implementer role brief was not found beside this script; follow the order below)"


# ------------------------------------------------------------------------------------------------ the dispatch record
def record_dispatch(home: Path, tier: str, label: str) -> bool:
    """One record for the canary's tier distribution, tagged `local`: the guard never sees this dispatch (it is not an Agent call).
    Same file and shape the guard writes, plus `local` and the tier. Bookkeeping: never raises."""
    try:
        spec = importlib.util.spec_from_file_location("_gitos_local_guard", here() / "dispatch_guard.py")
        guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guard)
        path = guard.log_path(Path(home).resolve().parent)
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


def execute(home: Path, stem: str, cfg: dict, slot_path) -> int:
    """Run the child for the run record `stem`, attached to this process; record how it ended. -> the exit code of `dispatch`."""
    rec = load_run(home, stem)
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

    def drain():
        with open(log_path, "w", encoding="utf-8", newline="\n") as log:
            for line in proc.stdout:
                log.write(scrub(line, key))
                log.flush()
                if line.startswith("{"):
                    try:
                        obj = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(obj, dict) and obj.get("type") == "result":
                        summary.update(obj)

    threads = [threading.Thread(target=feed, daemon=True), threading.Thread(target=drain, daemon=True)]
    for t in threads:
        t.start()
    try:
        proc.wait(timeout=cfg["timeout_s"])
        state = "done" if proc.returncode == 0 and not summary.get("is_error") else "failed"
    except subprocess.TimeoutExpired:
        kill_tree(proc.pid)
        state = "timeout"
    except KeyboardInterrupt:
        kill_tree(proc.pid)
        state = "stopped"
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        kill_tree(proc.pid)
    for t in threads:
        t.join(timeout=10)
    latest = load_run(home, stem) or rec
    if latest.get("stop_requested") and state != "done":
        state = "stopped"
    code = 0 if state == "done" else 4
    latest.update(state=state, ended=time.time(), exit_code=proc.returncode, num_turns=summary.get("num_turns"),
                  result=scrub(str(summary.get("result", ""))[:400], key))
    save_run(home, stem, latest)
    release_slot(slot_path)
    say(f"local: {rec['order']} {state} (exit {proc.returncode}, {summary.get('num_turns', '?')} turns); log {log_path}")
    return code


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
    if TIERS.index(args.tier) > TIERS.index(cfg["max_tier"]):
        raise Refused(f"{label} is tier {args.tier}, above what the local model handles ({cfg['max_tier']}): dispatch it normally")
    if not cfg["base_url"] or not cfg["model"]:
        raise Refused("the local model has no server URL or model set")
    if sl is None and is_folder_order(home, nnn):
        raise Refused(f"WO-{nnn} is a folder order: name the slice (WO-{nnn}/SN)")
    down = server_answers(cfg["base_url"], cfg["api_key"])
    if down:
        say(f"local: the server did not answer ({down}); offer a normal dispatch", sys.stderr)
        return 3
    slot = reserve_slot(int(cfg["slots"]), stem, home)
    handed_off = False
    try:
        worktree = make_worktree(home, nnn, sl)
        wt_home = worktree / home.relative_to(root_for_home(home))
        prompt = build_prompt(label, order_text(wt_home, nnn, sl, label), role_text())
        record_dispatch(home, args.tier, label)
        ignore_runs(home)
        rdir = runs_dir(home)
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / f"{stem}.prompt.txt").write_text(prompt, encoding="utf-8", newline="\n")
        rec = {"order": label, "stem": stem, "tier": args.tier, "model": cfg["model"], "thinking": cfg["thinking"],
               "worktree": str(worktree), "log": str(rdir / f"{stem}.log"), "state": "starting", "since": time.time(),
               "pid": os.getpid(), "pid_start": process_start(os.getpid())}
        save_run(home, stem, rec)
        if args.detach:
            kw = ({"creationflags": 0x00000008 | 0x00000200 | 0x08000000} if sys.platform == "win32" else {"start_new_session": True})
            sup = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "_supervise", str(home), stem, str(slot)],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
            rec.update(pid=sup.pid, pid_start=process_start(sup.pid))
            save_run(home, stem, rec)
            with slot_lock():
                write_json(slot, {"order": stem, "home": str(home), "pid": sup.pid, "start": process_start(sup.pid), "since": time.time()})
            handed_off = True
            say(f"local: {label} started detached on {cfg['model']}; log {rec['log']}; `status` and `stop` follow it")
            return 0
        handed_off = True                      # execute() frees the slot itself on every way out
        return execute(home, stem, cfg, slot)
    except BaseException:
        if not handed_off:
            release_slot(slot)
        raise


def cmd_supervise(args) -> int:
    machine, _ = load_machine()
    return execute(Path(args.home), args.stem, effective(machine), Path(args.slot))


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
                    "thinking": rec.get("thinking", ""), "tier": rec.get("tier", ""), "exit_code": rec.get("exit_code"),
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
    for r in runs:
        say(f"{r['order']}  {r['state']}  {fmt_elapsed(r['elapsed_s'])}  {r['model']}  log {r['log']}"
            + (f"  exit {r['exit_code']}" if r["exit_code"] is not None else ""))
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
        kill_tree(child)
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
    p = sub.add_parser("test")
    p.add_argument("--url")
    p.add_argument("--model")
    p.add_argument("--thinking")
    p.add_argument("--key-stdin", action="store_true")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("dispatch")
    p.add_argument("order")
    p.add_argument("home")
    p.add_argument("--tier", required=True, choices=TIERS, help="the tier the order was dispatched at")
    p.add_argument("--detach", action="store_true")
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
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    fn = {"settings": cmd_settings, "set": cmd_set, "test": cmd_test, "dispatch": cmd_dispatch, "status": cmd_status,
          "stop": cmd_stop, "_supervise": cmd_supervise}[args.cmd]
    try:
        return fn(args)
    except Refused as exc:
        say(f"local: {exc}", sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
