#!/usr/bin/env python3
"""gitos_supervisor.py - the supervisor core a managed-session driver is built on. Standard library only.

`gitos-sprint.py` is the first driver; the managed orchestrator window (`ManagedWindow`) and the assessor are the next. This module holds what none
of them owns alone: finding `claude` (PATH repair and the install folders), the trust and hook checks that decide whether a session
may be launched, the child's environment and argument list, the session log folder, the console and process-tree plumbing, the
`Ops` seams a test replaces, the quiet wait and the close-confirm-restart of a session, the STOP/ROTATE signal readers, the file
helpers that survive a second process holding a file open, the `--window` relaunch, and the supervisor options every driver
shares (`add_session_options`). What a driver does with them (claims, worktrees, the loop, its prompt and its own environment) stays
in the driver, which passes its prompt and environment in. Its command line is `defaults` (the saved per-role defaults), `start` and
`stop` (a managed window started in a new console or typed into an existing terminal by PID, `start_driver` / `stop_driver`) and
`targets` (the last terminal PID used per role); the drivers themselves are the other scripts.
"""
from __future__ import annotations

import argparse
import calendar
import contextlib
import ctypes
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import compact_restore  # noqa: E402

DEFAULT_AUTOCOMPACT = 500_000
DEFAULT_EFFORT = "medium"
DEFAULT_MODEL = "opus"
DEFAULT_MAX_ROTATIONS = 20
EFFORTS = ("low", "medium", "high", "xhigh", "max")
ULTRACODE_KEY = "ultracode"      # a row's switch beside the effort (the client setting `"ultracode": true`); as a word given for the effort it means xhigh with the switch on
EFFORT_WORDS = (*EFFORTS, ULTRACODE_KEY)   # what a command line, the defaults file and the side settings accept for an effort; `split_ultracode` takes the word out before anything ranks it
ULTRACODE_WORKER_RULE = ("Ultracode is on: pass both model and effort on every agent call, in a workflow or not, never inherit. Use a lower model at "
                         "any effort up to high, or your model at a strictly lower effort, never above high. With the repo's model mapping on, use "
                         "only a pair that mapping uses.")
MIN_WINDOW = 200_000
PLAIN_WINDOW, LONG_WINDOW = 200_000, 1_000_000
POLL_SECONDS = 2.0
QUIET_SECONDS = 6.0          # the session's log must be this still before it is closed
QUIET_CAP_SECONDS = 90.0
EXIT_WAIT_SECONDS = 20.0     # how long /exit gets before the process tree is killed
KEY_GAP_SECONDS = 0.4
CLOSE_STAMP_SECONDS = 60.0     # forced close: a turn end at least this old
CLOSE_CHECK_SECONDS = 60.0     # forced close: git and the transcript are read at most this often
CLOSE_IDLE_SECONDS = 1800.0    # forced close: the silent window, closed this long after its turn end and its last hold
LANDING_HOLD_SECONDS = 1800.0  # forced close: how long a merge lock this session holds puts it off
UNTYPED_WAIT_SECONDS = 20.0    # a turn that ended after the `/exit` and the session still runs this long: that `/exit` never ran
CONTROL_RUN_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+")    # what a record folds out of a command: the rest stays as typed
STOP_IDS = ("operator-decision", "outward-action", "implementer-blocker", "part0-no-go", "verify-failed-twice",
            "no-open-order", "stop-card", "guard-failed")
HARNESS_PREFIXES = ("CLAUDE", "MCP_")
KEEP_ENV = (                          # operator configuration, not harness markers: these pass through the strip
    "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_GIT_BASH_PATH", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")
EXIT_SIGNALS = ("SIGTERM", "SIGBREAK", "SIGHUP")   # a driver ended by one of these still ends its session (a hard kill cannot be caught)
# the file helpers' attempt counts (a file another process holds open): see `retry_denied`, `remove_file`, `load_json`, `file_guard`
REMOVE_TRIES = 10   # attempts to remove a claim file another process still holds open (a Windows sharing violation)
SHARED_TRIES = 10   # attempts to read or replace a shared file another process holds open (a denied read or replace)
PARSE_TRIES = 5     # attempts to read a shared JSON file that does not parse (another process is writing it)
LOCK_WAIT_S = 10.0  # seconds a driver waits for the short lock of a shared file's read-modify-write before going on without it
LOCK_SUFFIX = ".gitos-lock"     # `<shared file><suffix>`: the short lock of that file's read-modify-write
LOG_NAME_MAX = 200      # the CLI's longest project folder name before it shortens it (observed, `claude` 2.1.332)
HOOK_SCRIPTS_MARK = ".claude/skills/gitos/scripts/"      # the self-locating bootstrap every gitos hook carries (WO-166)


# ------------------------------------------------------------------------------------------------ flags
def parse_tokens(text: str) -> int:
    """`500k`, `1M`, `200000` -> tokens. A bare number up to 1000 is thousands, as the CLI reads it."""
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([kKmM]?)\s*", str(text))
    if not m:
        raise argparse.ArgumentTypeError(f"{text!r} is not a token count (500k, 1M, 200000)")
    n, unit = float(m.group(1)), m.group(2).lower()
    if unit == "k":
        n *= 1000
    elif unit == "m":
        n *= 1_000_000
    elif n <= 1000:
        n *= 1000
    return int(n)


def tokens_text(n: int) -> str:
    """500000 -> `500k`, 1000000 -> `1000k`: a token count as the help of a default reads."""
    return f"{n // 1000}k" if n % 1000 == 0 else str(n)


def add_session_options(ap: argparse.ArgumentParser, *, who: str = "orchestrator", unit: str = "sprint", autocompact: int = DEFAULT_AUTOCOMPACT,
                        effort: str = DEFAULT_EFFORT, model: str = DEFAULT_MODEL, max_rotations: int = DEFAULT_MAX_ROTATIONS) -> None:
    """The supervisor options of a driver: --autocompact, --effort, --model, --add-dir, --max-rotations. `who` names the session in
    the help (`orchestrator effort`), `unit` what rotates and ends (`the sprint`); the defaults are the driver's own."""
    ap.add_argument("--autocompact", type=parse_tokens, default=autocompact, metavar="TOKENS",
                    help=f"auto-compact window of the session: 200k to the model's context (default {tokens_text(autocompact)})")
    ap.add_argument("--effort", choices=EFFORT_WORDS, default=effort,
                    help=f"{who} effort (default {effort}). The value ultracode is xhigh with ultracode on")
    ap.add_argument("--model", default=model, help=f"{who} model (default {model})")
    ap.add_argument("--add-dir", action="append", default=[], metavar="DIR", help="an extra directory (repeatable)")
    span = "within any 24 hours " if unit == "window" else ""        # a managed window's limit is per day, a sprint's is per run
    ap.add_argument("--max-rotations", type=int, default=max_rotations, metavar="N",
                    help=f"rotations allowed {span}before the {unit} ends (default {max_rotations})")


def add_window_option(ap: argparse.ArgumentParser, *, unit: str = "sprint") -> None:
    """--window: the driver starts itself again in a new visible PowerShell window (`launch_window`)."""
    ap.add_argument("--window", action="store_true",
                    help=f"after the checks pass, start this {unit} in a new visible PowerShell window and exit (Windows only)")


def check_session_args(ap: argparse.ArgumentParser, a: argparse.Namespace) -> None:
    """The cross-checks of the supervisor options that argparse cannot do alone (an error exits 2)."""
    if a.max_rotations < 0:
        ap.error("--max-rotations is 0 or more")


pid_alive = compact_restore.pid_alive            # liveness lives in compact_restore.py: worktree.py's lock and the canary read it too
process_start, record_alive = compact_restore.process_start, compact_restore.record_alive
process_created, ended_text = compact_restore.process_created, compact_restore.ended_text     # what may be ended, and its log form


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def own_start() -> dict:
    """`{"start": this process's start time}` for a claim or the exclusive marker; empty when it cannot be read (the record is then
    judged by its pid alone, as one written before start times were kept is)."""
    start = process_start(os.getpid())
    return {"start": start} if start else {}


# ------------------------------------------------------------------------------------------------ file helpers (a file another process holds open)
def remove_file(path: Path) -> str:
    """Remove `path` -> "" when it is gone (or already was), else why it could not be. On Windows a file is not removed while any
    process holds it open without delete sharing (another driver's scan of the claims reads every claim): such a PermissionError
    (WinError 32) passes in milliseconds, so it is retried (`REMOVE_TRIES`, a short growing backoff, about a second at the most). Any
    other error is the answer at once."""
    why = ""
    for attempt in range(REMOVE_TRIES):
        try:
            os.unlink(path)
            return ""
        except FileNotFoundError:
            return ""
        except PermissionError as e:
            why = f"{type(e).__name__}: {plain_line(str(e))}"[:200]
            time.sleep(min(0.02 * (attempt + 1), 0.15) + random.uniform(0, 0.02))
        except OSError as e:
            return f"{type(e).__name__}: {plain_line(str(e))}"[:200]
    return why


def pause(attempt: int) -> None:
    """The short growing wait between two attempts at a file another process holds (20 to 150 ms, jittered)."""
    time.sleep(min(0.02 * (attempt + 1), 0.15) + random.uniform(0, 0.02))


def retry_denied(fn, tries: int = SHARED_TRIES):
    """`fn()`, called again (bounded, `pause`) while it raises PermissionError: on Windows a file another process holds open is denied to
    a replace or a read for a moment. The last PermissionError is raised; any other error at once."""
    for attempt in range(tries):
        try:
            return fn()
        except PermissionError:
            if attempt == tries - 1:
                raise
            pause(attempt)


def replace_file(tmp, path) -> None:
    """`os.replace(tmp, path)`, retried while a reader holds `path` open (a sharing violation)."""
    retry_denied(lambda: os.replace(tmp, path))


def put_json_file(path: Path, data: dict, exclusive: bool) -> None:
    """Write `data` as one JSON line, whole: a finished temp file in the same folder is moved onto `path`, so a reader never meets
    it empty or half written. `exclusive`: the temp file is hard-linked into place (atomic and exclusive, as the merge lock is
    made) and FileExistsError is raised when `path` is there; where links are not available the file is created exclusively and
    then written. Not exclusive: it replaces `path` in one step."""
    text = (json.dumps(data) + "\n").encode("utf-8")
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".claim-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(text)
        if not exclusive:
            replace_file(tmp, path)
            return
        try:
            os.link(tmp, path)
        except FileExistsError:
            raise
        except OSError:
            fd2 = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd2, "wb") as fh:
                fh.write(text)
    finally:
        remove_file(Path(tmp))


def write_whole(path: Path, data: bytes, prefix: str = ".shared-") -> None:
    """Write `data` to `path` whole: a finished temp file in the same folder is moved onto it, so a reader never meets it empty or
    half written (a file written in place is). The temp file never stays."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=prefix, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        replace_file(tmp, path)
    except BaseException:
        remove_file(Path(tmp))
        raise


def load_json(path: Path):
    """The JSON in `path` (UTF-8, a BOM allowed), read again (bounded, `pause`) while the read is denied or the text does not parse:
    another process is rewriting the file. FileNotFoundError at once; the last PermissionError or ValueError when it stays so."""
    for attempt in range(PARSE_TRIES):
        try:
            return json.loads(retry_denied(lambda: Path(path).read_text(encoding="utf-8-sig")))
        except ValueError:
            if attempt == PARSE_TRIES - 1:
                raise
            pause(attempt)


def lock_record(lock: Path) -> "dict | None":
    """The record in a `file_guard` lock, or None when the lock is gone or cannot be read as one."""
    try:
        rec = json.loads(lock.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return rec if isinstance(rec, dict) else None


def retire_lock(lock: Path, holder: dict) -> bool:
    """Remove the stale lock `lock` that `holder` (the record just read) made, once, for one taker at a time: the removal is done under
    `<lock>.retire` (made exclusively), and only while the lock still holds `holder`'s record, so a taker that read the same dead record
    later cannot remove the lock another taker has made in between. -> True when the stale lock is gone and the caller makes its own;
    False when someone else is at it or the lock is no longer `holder`'s: the caller decides again from what is there now. A `.retire`
    left by a taker that died is cleared by the next one."""
    gate = lock.with_name(lock.name + ".retire")
    try:
        put_json_file(gate, {"pid": os.getpid(), "since": utc_stamp(), **own_start()}, True)
    except FileExistsError:
        other = lock_record(gate)
        if other is not None and isinstance(other.get("pid"), int) and not record_alive(other):
            remove_file(gate)
        return False
    except OSError:
        return False
    try:
        if lock_record(lock) != holder:
            return False
        return not remove_file(lock)
    finally:
        remove_file(gate)


@contextlib.contextmanager
def file_guard(target: Path, wait: "float | None" = None):
    """A short exclusive lock on a read-modify-write of the shared file `target`: `<target>.gitos-lock`, made whole and exclusively
    (as a claim is) with this process's pid and start. A lock whose process is gone (`record_alive`) is a leftover and is taken over,
    under `retire_lock`, which re-reads it so a taker never removes the lock another taker has just made.
    A holder that stays past `wait` seconds is not waited for (a stuck process must not stop a start): the edit goes on unlocked and the
    callers verify what they wrote. Yields whether the lock is held; it never outlives the block."""
    lock = target.with_name(target.name + LOCK_SUFFIX)
    held, end, attempt = False, time.monotonic() + (LOCK_WAIT_S if wait is None else wait), 0
    while True:
        try:
            put_json_file(lock, {"pid": os.getpid(), "since": utc_stamp(), **own_start()}, True)
            held = True
            break
        except FileExistsError:
            pass
        except OSError:                                    # no folder to lock in, or no right to: no lock
            break
        try:
            holder = json.loads(lock.read_text(encoding="utf-8-sig"))
            gone = isinstance(holder, dict) and isinstance(holder.get("pid"), int) and not record_alive(holder)
        except FileNotFoundError:
            continue
        except (OSError, ValueError):                      # being made or removed right now: not a leftover
            gone = False
        if gone and not retire_lock(lock, holder):
            continue
        if time.monotonic() >= end:
            break
        pause(attempt)
        attempt += 1
    try:
        yield held
    finally:
        if held:
            remove_file(lock)


# ------------------------------------------------------------------------------------------------ models
def model_window(model: str) -> int:
    """The context window of a model name: `[1m]` / `-1m` names, the bare aliases (opus, sonnet, haiku, fable, which resolve to
    models with a native 1M window) and pinned ids of Opus 4.7+, Sonnet 5+, Haiku 5.5+ and any Fable are 1M; any other name
    (an older pinned id, an unknown name) is taken as 200k."""
    name = model.strip().lower()
    if re.search(r"\[1m\]$|-1m$", name) or name in ("opus", "sonnet", "haiku", "fable"):
        return LONG_WINDOW
    m = re.search(r"(opus|sonnet|haiku|fable)(?:[-.](\d+)(?:[-.](\d{1,2})(?!\d))?)?", name)
    if m:
        family, major, minor = m.group(1), int(m.group(2) or 0), int(m.group(3) or 0)
        native = {"opus": (4, 7), "sonnet": (5, 0), "haiku": (5, 5)}.get(family)
        if family == "fable" or (major, minor) >= native:
            return LONG_WINDOW
    return PLAIN_WINDOW


def ceiling_model(home: Path):
    """The ceiling model of the repo's model-optimization mapping, None when the mapping is off or names no Claude lead.
    Raises ValueError when the config is unreadable (a refusal, not a pass); the message is the problem, without the file."""
    path = Path(home) / "model-optimization.json"
    if not path.is_file():
        return None
    try:
        cfg = json.loads(path.read_text(encoding="utf-8-sig"))
        if cfg.get("enabled") is not True:
            return None
        mapping = cfg["harnesses"]["claude"]
        model = mapping["choices"][mapping["ceiling"]]["model"]
    except KeyError:
        return None
    except (OSError, ValueError, TypeError, AttributeError) as e:
        raise ValueError(f"is unreadable ({e})")
    if model is not None and not isinstance(model, str):
        raise ValueError("is unreadable (the ceiling model is not a string)")
    return model


def same_model(a: str, b: str) -> bool:
    import dispatch_guard
    return dispatch_guard.same_model(a, b)


def model_family(model: str) -> str:
    """The family of a model name, "haiku", "sonnet", "opus" or "fable" (`opus[1m]`, `claude-haiku-4-5`), "" for any other name."""
    low = str(model).lower()
    return next((f for f in ("haiku", "sonnet", "opus", "fable") if f in low), "")


def ordered_models(engine, a: str, b: str) -> bool:
    """Whether the engine can say which of two model names is above the other: both are one of the Claude families."""
    return bool(engine and engine.model_family(a) and engine.model_family(b))


def lead_without_worker(home: Path, model: str, effort: str) -> str:
    """The refusal text when the orchestrator pair `model`/`effort` could not dispatch some tier's worker under the repo's own dispatch
    rule, else "". The rule is the guard's: with the model-optimization mapping on, each tier's first choice must be one for which
    `worker_refusal` (the one `select` and the dispatch guard apply, read-only here) finds nothing against the lead pair. The lead is
    `--model`, whether or not it is the mapping's recorded one. Where the mapping does not judge (off, no claude harness, does not
    validate, or `--model` and the recorded lead cannot be ordered) the rule itself is applied, with the families haiku < sonnet <
    opus < fable: a same-model worker runs at strictly lower effort, a lower-model worker at up to `high`, so the lowest family at
    the lowest effort `--effort` accepts has none. An unknown model: nothing is said."""
    import dispatch_guard
    engine = dispatch_guard._engine()
    try:
        if engine is None:
            raise LookupError
        config = engine.load_config(Path(home))
        mapping = (config.get("harnesses") or {}).get("claude") if config.get("enabled") is True else None
        if not isinstance(mapping, dict):
            raise LookupError
        ceiling = mapping["choices"][mapping["ceiling"]]
        if not (dispatch_guard.same_model(model, ceiling["model"]) or ordered_models(engine, model, ceiling["model"])):
            raise LookupError
        models = mapping["catalog"]["models"]
        blocked = []                                      # what a dispatch of each tier uses: its first choice
        for tier in engine.TIERS:
            choice = mapping["choices"][engine.tier_choices(mapping, tier)[0]]
            if engine.worker_refusal(choice, model, effort, ceiling, engine.has_no_effort_levels(models.get(choice["model"]))) is not None:
                blocked.append(f"{tier} ({choice['model']}/{choice['effort']})")
        if not blocked:
            return ""
    except Exception:
        if model_family(model) == "haiku" and effort == EFFORTS[0]:
            return (f"--model {model} --effort {effort}: haiku is the lowest model family and {effort} the lowest effort. So the "
                    "lead has no worker pair. A worker on the lead's model must run at lower effort, and a lower model does not exist. "
                    "Every dispatch would be refused. Raise --effort (medium or above), or use a higher model (sonnet, opus, fable)")
        return ""
    return (f"--model {model} --effort {effort} leaves the lead no worker pair for {', '.join(blocked)} in this repo's "  # the card
            "model-optimization mapping. Those dispatches would be refused. Raise --effort, or choose a stronger model")  # cuts at 300


# ------------------------------------------------------------------------------------------------ preflight
def claude_json_path(env) -> Path:
    cfg = env.get("CLAUDE_CONFIG_DIR")
    return (Path(cfg) / ".claude.json") if cfg else Path.home() / ".claude.json"


def is_trusted(root: Path, claude_json: Path) -> "tuple[bool, str]":
    """Whether Claude has been told to trust `root` itself (hasTrustDialogAccepted on the repo root's own key in the operator's
    ~/.claude.json). A trusted folder above it does not count: Claude Code does not inherit the trust, so a session started in an
    untrusted repo under a trusted parent waits at the trust dialog. Read only. -> (trusted, a reason when not)."""
    try:
        data = load_json(Path(claude_json))                 # live sessions rewrite this file: a read in the middle is read again
        projects = data.get("projects")
    except (OSError, ValueError, AttributeError) as e:
        return False, f"cannot read {claude_json} ({e})"
    if not isinstance(projects, dict):
        return False, f"{claude_json} lists no projects"
    key = lambda p: os.path.normcase(os.path.normpath(str(p)))  # noqa: E731
    trusted = {key(k) for k, v in projects.items() if isinstance(v, dict) and v.get("hasTrustDialogAccepted") is True}
    here = Path(root).resolve()
    if key(here) in trusted:
        return True, ""
    return False, f"{here} is not trusted in {claude_json} (it needs its own entry: a trusted parent folder does not count)"


def home_file(home: Path, rel: str) -> str:
    """How a repo file is named in a refusal: its path below the repo root's home folder name (`.gitos/worktrees.json`)."""
    return f"{Path(home).name}/{rel}"


def platform_problems(platform: str = sys.platform, mode: str = "sprint mode") -> list:
    """The console-driven launch is Windows only."""
    if platform != "win32":
        return [f"{mode} drives the session through the Windows console. Other platforms are not supported yet"]
    return []


def trust_problems(root: "Path | None", env, claude_json: "Path | None" = None) -> list:
    """Claude must have been told to trust the repo root itself, else the session waits at the trust dialog."""
    ok, why = is_trusted(root, claude_json or claude_json_path(env))
    if not ok:
        return [f"{why}: open Claude Code once in {root} itself (the repo root, not a parent folder) and accept the trust prompt. "
                "A session would wait behind that prompt unattended. This script never edits that file"]
    return []


def judged_as_lead(home: Path, model: str, ceiling: str) -> bool:
    """Whether the dispatch rule can judge `--model` as the lead under this repo's mapping: the mapping loads and both models can be
    ordered. Where it cannot, only the recorded lead's model is accepted, as before."""
    import dispatch_guard
    engine = dispatch_guard._engine()
    try:
        engine.load_config(Path(home))
    except Exception:
        return False
    return ordered_models(engine, model, ceiling)


def model_problems(args, home: Path, ceiling_check: bool = True) -> list:
    """--autocompact against the model's window, and --model as the lead under the repo's dispatch rule: it need not be the mapping's
    recorded lead, but it must have a worker below it. A model the rule cannot order against the recorded lead is refused.
    `ceiling_check` False (a window that dispatches no worker, the assessor) keeps only the window check."""
    out = []
    window = model_window(args.model)
    if args.autocompact < MIN_WINDOW:
        out.append(f"--autocompact {args.autocompact} is below {MIN_WINDOW}: a window that small thrashes (compacts "
                   "again and again) on a repo's baseline context")
    elif args.autocompact > window:
        out.append(f"--autocompact {args.autocompact} is above the {window}-token context of --model {args.model}")
    if not ceiling_check:
        return out
    try:
        ceiling = ceiling_model(home)
    except ValueError:                        # already refused above, with its file named
        ceiling = None
    try:
        mismatch = bool(ceiling) and not same_model(args.model, ceiling) and not judged_as_lead(home, args.model, ceiling)
    except Exception as e:                    # a model name the guard cannot read is a refusal, not a traceback
        out.append(f"the model-optimization ceiling {ceiling!r} could not be compared with --model ({e})")
        mismatch = False
    if mismatch:
        out.append(f"--model {args.model} is not the ceiling model of this repo's model-optimization mapping "
                   f"({ceiling}): dispatches would be refused")
    why = lead_without_worker(home, args.model, args.effort)
    if why:
        out.append(why)
    return out


def launch_problems(args, env, root: "Path | None", platform: str = sys.platform, claude: "str | None" = None) -> list:
    """--add-dir folders, the claude executable, --window off Windows, and a gitos hook command the session could not run."""
    out = []
    for d in args.add_dir:
        if not Path(d).is_dir():
            out.append(f"--add-dir {d} is not a folder")
    if platform == "win32" and not (claude or find_claude(env)):
        out.append(claude_not_found(env))
    if getattr(args, "window", False) and platform != "win32":
        out.append("--window opens a PowerShell console and works on Windows only")
    if platform == "win32":
        why = hook_problem(args, env, root)
        if why:
            out.append(why)
    return out


def session_preflight(args, env, root: "Path | None", home: "Path | None", platform: str = sys.platform,
                      claude_json: "Path | None" = None, claude: "str | None" = None, mode: str = "managed mode",
                      ceiling_check: bool = True) -> list:
    """Every reason a supervised session may not be launched that does not depend on what the driver does with it, one sentence
    each; [] when it may. A driver adds its own checks (a sprint's orders, claims and worktree) around these."""
    if home is None:
        return [f"no gitos home found at {getattr(args, 'repo', None) or Path.cwd()} (.gitos/ or a legacy home): run /gitos there first"]
    return [*platform_problems(platform, mode), *trust_problems(root, env, claude_json), *model_problems(args, home, ceiling_check),
            *launch_problems(args, env, root, platform, claude)]


# ------------------------------------------------------------------------------------------------ claude, PATH and hooks
def claude_in_path(path: "str | None") -> "str | None":
    """The claude executable `which` finds on this PATH string: an .exe, or the one an npm shim sits beside (a .cmd shim would
    put the prompt through cmd.exe quoting)."""
    found = shutil.which("claude", path=path)
    if not found:
        return None
    if found.lower().endswith(".exe"):
        return found
    shim = Path(found).resolve().parent
    for cand in (shim / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe",
                 shim / "claude.exe"):
        if cand.is_file():
            return str(cand)
    return None if sys.platform == "win32" else found


def claude_in_dir(folder) -> "str | None":
    """claude.exe in one folder: directly, or in the npm package folder below it (`node_modules/@anthropic-ai/claude-code/bin`)."""
    folder = Path(folder)
    for cand in (folder / "claude.exe", folder / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"):
        if cand.is_file():
            return str(cand)
    return None


def env_lookup(env, name: str) -> "str | None":
    for k, v in env.items():
        if k.upper() == name.upper():
            return v
    return os.environ.get(name)


def expand_vars(text: str, env) -> str:
    """`%NAME%` in a registry value, looked up in env then in this process; an unknown name is left as written."""
    return re.sub(r"%([^%]+)%", lambda m: env_lookup(env, m.group(1)) or m.group(0), text)


def registry_path(env=None) -> str:
    """The Machine and User `Path` from the Windows registry, expanded and joined with `;` ("" off Windows or when unreadable): what a
    fresh terminal would have, whatever PATH this process inherited."""
    if sys.platform != "win32":
        return ""
    try:
        import winreg
    except ImportError:
        return ""
    parts = []
    for hive, sub in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(hive, sub) as key:
                value, _kind = winreg.QueryValueEx(key, "Path")
        except OSError:
            continue
        if isinstance(value, str) and value.strip():
            parts.append(expand_vars(value, env or os.environ))
    return ";".join(parts)


def claude_known_folders(env) -> list:
    """Where the install methods put claude.exe: the npm global folder (`%APPDATA%/npm`, with the package below it) and the native
    installer's `%USERPROFILE%/.local/bin` (code.claude.com/docs/en/setup)."""
    profile = env_lookup(env, "USERPROFILE") or str(Path.home())
    appdata = env_lookup(env, "APPDATA") or str(Path(profile) / "AppData" / "Roaming")
    return [Path(appdata) / "npm", Path(profile) / ".local" / "bin"]


def path_entries(path: "str | None") -> list:
    return [e.strip().strip('"') for e in (path or "").split(os.pathsep) if e.strip()]


def find_claude(env) -> "str | None":
    """The claude executable: on PATH first, then on the PATH rebuilt from the registry, then in the known install folders."""
    found = claude_in_path(env.get("PATH"))
    if found:
        return found
    for folder in [*path_entries(registry_path(env)), *claude_known_folders(env)]:
        found = claude_in_dir(folder)
        if found:
            return found
    return None


def claude_not_found(env) -> str:
    """The refusal when find_claude comes back empty: it names every place that was tried."""
    folders = ", ".join(str(f) for f in claude_known_folders(env))
    return ("the claude executable (claude.exe) was not found. The search covered PATH, the PATH rebuilt from the registry (Machine and User Path) "
            f"and the install folders {folders}")


def claude_on_path(env, claude: "str | None") -> dict:
    """env with the folder holding `claude` first on its PATH when `claude` is an absolute path PATH does not reach, so the session's
    own `claude` calls and hooks work too. Any other env comes back as a copy."""
    out = dict(env)
    if claude and Path(claude).is_absolute() and not claude_in_path(env.get("PATH")):
        key = next((k for k in out if k.upper() == "PATH"), "PATH")
        folder = str(Path(claude).parent)
        out[key] = os.pathsep.join([folder, *path_entries(out.get(key))])
    return out


def repaired_path(env) -> str:
    """env's PATH with every registry Path entry it lacks appended (same-folder spellings compared case-insensitively)."""
    have = path_entries(env.get("PATH"))
    seen = {os.path.normcase(os.path.normpath(e)) for e in have}
    for e in path_entries(registry_path(env)):
        norm = os.path.normcase(os.path.normpath(e))
        if norm not in seen:
            seen.add(norm)
            have.append(e)
    return os.pathsep.join(have)


def hook_commands(root: "Path | None") -> list:
    """The distinct `command` values of the gitos hooks in `<root>/.claude/settings.json`, in file order ([] when the file is absent,
    unreadable or registers none): a gitos hook is one whose args hold the bootstrap that loads a script from the skill folder."""
    out = []
    try:
        doc = json.loads((Path(root) / ".claude" / "settings.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, TypeError):
        return out
    hooks = doc.get("hooks") if isinstance(doc, dict) else None
    for groups in (hooks.values() if isinstance(hooks, dict) else ()):
        for group in (groups if isinstance(groups, list) else ()):
            for h in (group.get("hooks") if isinstance(group, dict) and isinstance(group.get("hooks"), list) else ()):
                if isinstance(h, dict) and isinstance(h.get("command"), str) and h["command"] not in out                         and any(isinstance(a, str) and HOOK_SCRIPTS_MARK in a for a in (h.get("args") or ())):
                    out.append(h["command"])
    return out


def resolve_command(command: str, path: "str | None") -> "str | None":
    """Where a hook `command` runs from: itself when it is an absolute file, else the first PATH folder holding it (with a PATHEXT
    suffix too). Not `shutil.which`: on Windows that searches the current directory first, which a session does not."""
    if Path(command).is_absolute():
        return command if Path(command).is_file() else None
    exts = [""] + [e for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(";") if e]
    for folder in path_entries(path):
        for ext in exts:
            cand = Path(folder) / (command + ext)
            if cand.is_file():
                return str(cand)
    return None


def session_path(args, env) -> str:
    """The PATH the session will get: this env's PATH, and with --window the registry Path entries it lacks appended (launch_window)."""
    return repaired_path(env) if getattr(args, "window", False) else (env.get("PATH") or "")


def hook_problem(args, env, root: "Path | None") -> str:
    """One sentence naming a gitos hook command the session could not run, and where it looked; "" when each can run (WO-166)."""
    if root is None:
        return ""
    path = session_path(args, env)
    for command in hook_commands(root):
        if not resolve_command(command, path):
            folders = path_entries(path)
            where = f"looked in {len(folders)} folder{'' if len(folders) == 1 else 's'} on PATH"                 + (f", first {', '.join(folders[:2])}" if folders else "")
            return (f"the gitos hook command `{command}` in .claude/settings.json is not found on the PATH the session will get "
                    f"({where}){'' if getattr(args, 'window', False) else '. With --window, the registry Path is added'}. So every hook would "
                    "fail or go silent. Re-run scaffold.py in the repo to rewrite it to the `py` launcher, or put its folder on PATH")
    return ""


def optimization_engine():
    """model_optimization.py (the hook writer's shared helper), or None."""
    import dispatch_guard
    return dispatch_guard._engine()


def registry_paths() -> tuple:
    engine = optimization_engine()
    return engine.registry_paths() if engine else ("", "")


def path_advisory_line(platform: str = sys.platform) -> str:
    """The one advisory line when the registry PATH is near the length Windows drops, else ""."""
    engine = optimization_engine() if platform == "win32" else None
    return engine.path_advisory(registry_paths()) if engine else ""


# ------------------------------------------------------------------------------------------------ the child: environment and argument list
def strip_env(env) -> dict:
    """The child's environment: the driver's without any CLAUDE* or MCP_* variable (an inherited child-session marker
    turns transcripts off and an inherited compaction window beats the flag), the operator settings in KEEP_ENV excepted."""
    return {k: v for k, v in env.items()
            if k.upper() in KEEP_ENV or not k.upper().startswith(HARNESS_PREFIXES)}


def child_env(env, extra: "dict | None" = None, drop: tuple = ()) -> dict:
    """The child's environment: `strip_env`, then the names in `drop` removed (a driver's own markers the parent may carry), then
    `extra` set (what the driver tells its session)."""
    out = strip_env(env)
    for k in drop:
        out.pop(k, None)
    out.update(extra or {})
    return out


INBOUND_SETTINGS = '{"crossSessionInbound":"accept"}'    # --settings value: the window accepts messages from other local sessions (probed in WO-180/S0)


def session_name(home: Path, label: str, mint: bool = True) -> str:
    """The `--name` of a managed window: `<family id6>·<label>` (`side-assessor`, `assessor`, `orchestrator`; a sprint's own label), the
    family id being the canary's single source (`canary.family_id`). A home whose id can be neither read nor minted gets the bare label, which
    the canary then flags as outside the family. Names are set at launch only: a running session cannot rename itself."""
    canary = compact_restore._canary()
    try:
        id6 = canary.family_id(Path(home), mint) if canary is not None else None
    except Exception:
        id6 = None
    return f"{id6}{getattr(canary, 'FAMILY_SEP', chr(0xB7))}{label}" if id6 else label


def session_flags(name: "str | None", ultracode: bool = False) -> list:
    """The launch flags every managed driver (assessor, orchestrator, a sprint) passes for its session's name and its inbox: `--name NAME`
    and `--settings '{"crossSessionInbound":"accept"}'` (without it, delivery depends on the two sessions' permission classes). [] without a name.
    `ultracode` adds `"ultracode": true` to that one `--settings` object (and is then passed without a name too)."""
    if ultracode:
        inbound = json.loads(INBOUND_SETTINGS) if name else {}
        return [*(["--name", name] if name else []), "--settings", json.dumps({**inbound, "ultracode": True}, separators=(",", ":"))]
    return ["--name", name, "--settings", INBOUND_SETTINGS] if name else []


def build_command(claude: str, args, session_id: str, prompt: str, name: "str | None" = None, remote_control: bool = False) -> list:
    """The argument list (no shell). The prompt comes first so that the variadic --add-dir cannot swallow it. No permission mode
    is ever passed (the operator's own applies). With a `name`: the session name and the inbox setting (`session_flags`). With
    `remote_control`: bare `--remote-control`, last, so its optional name argument can never swallow a following value. With
    `args.ultracode`: the setting goes into `--settings` (`--effort` is left as it is) and the prompt states the worker rule."""
    ultracode = getattr(args, "ultracode", False)
    cmd = [claude, f"{prompt} {ULTRACODE_WORKER_RULE}" if ultracode else prompt,
           "--model", args.model, "--effort", args.effort,
           "--autocompact", str(args.autocompact), "--session-id", session_id, *session_flags(name, ultracode)]
    for d in args.add_dir:
        cmd += ["--add-dir", str(d)]
    if remote_control:
        cmd.append("--remote-control")
    return cmd


def log_name_hash(text: str) -> str:
    """The CLI's short hash of a path: a 32-bit string hash over UTF-16 code units (h = 31*h + unit), absolute value, base 36."""
    raw, h = text.encode("utf-16-le"), 0
    for i in range(0, len(raw), 2):
        h = (h * 31 + int.from_bytes(raw[i:i + 2], "little")) & 0xFFFFFFFF
    h = h - (1 << 32) if h >= 1 << 31 else h
    n, digits = abs(h), ""
    while n:
        n, r = divmod(n, 36)
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + digits
    return digits or "0"


def project_log_dir(root: Path, env) -> Path:
    """The folder the CLI keeps a repo's session logs in: every character that is not a letter or digit becomes `-`; a name
    longer than LOG_NAME_MAX is cut there and `-` plus `log_name_hash` of the whole path is added (probed, not documented)."""
    base = Path(env.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    path = str(Path(root).resolve())
    name = re.sub(r"[^A-Za-z0-9]", "-", path)
    if len(name) > LOG_NAME_MAX:
        name = f"{name[:LOG_NAME_MAX]}-{log_name_hash(path)}"
    return base / name


# ------------------------------------------------------------------------------------------------ windows plumbing
def _k32():
    return ctypes.WinDLL("kernel32", use_last_error=True)


def console_send(text: str, enter: bool) -> None:
    """Type `text` (then Enter) into this process's console input, which the session shares. Windows only."""
    from ctypes import wintypes

    class KeyEvent(ctypes.Structure):
        _fields_ = [("bKeyDown", wintypes.BOOL), ("wRepeatCount", wintypes.WORD), ("wVirtualKeyCode", wintypes.WORD),
                    ("wVirtualScanCode", wintypes.WORD), ("UnicodeChar", wintypes.WCHAR),
                    ("dwControlKeyState", wintypes.DWORD)]

    class Union(ctypes.Union):
        _fields_ = [("KeyEvent", KeyEvent)]

    class InputRecord(ctypes.Structure):
        _fields_ = [("EventType", wintypes.WORD), ("Event", Union)]

    k32 = _k32()
    k32.CreateFileW.restype = wintypes.HANDLE
    h = k32.CreateFileW("CONIN$", 0xC0000000, 3, None, 3, 0, None)
    if h in (None, wintypes.HANDLE(-1).value):
        raise OSError(f"cannot open the console input (error {ctypes.get_last_error()})")
    try:
        chars = list(text) + (["\r"] if enter else [])
        recs = (InputRecord * (2 * len(chars)))()
        for i, ch in enumerate(chars):
            vk = 0x0D if ch == "\r" else 0
            for j, down in enumerate((True, False)):
                r = recs[2 * i + j]
                r.EventType = 1
                r.Event.KeyEvent = KeyEvent(down, 1, vk, 0, ch, 0)
        written = wintypes.DWORD(0)
        if not k32.WriteConsoleInputW(h, recs, len(recs), ctypes.byref(written)):
            raise OSError(f"WriteConsoleInputW failed (error {ctypes.get_last_error()})")
    finally:
        k32.CloseHandle(h)


def process_table() -> dict:
    """{pid: (parent pid, image name)} of every process now."""
    if sys.platform != "win32":
        out = subprocess.run(["ps", "-e", "-o", "pid=,ppid=,comm="], capture_output=True, text=True).stdout
        table = {}
        for line in out.splitlines():
            p = line.split(None, 2)
            if len(p) == 3 and p[0].isdigit() and p[1].isdigit():
                table[int(p[0])] = (int(p[1]), p[2].strip())
        return table
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]

    k32 = _k32()
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)
    table = {}
    try:
        e = Entry()
        e.dwSize = ctypes.sizeof(Entry)
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            table[e.th32ProcessID] = (e.th32ParentProcessID, e.szExeFile)
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    return table


def descendants(pid: int, table: dict) -> dict:
    """{pid: image name} of every process below `pid` in a process table, by parent number alone: never a list to end (`kill_tree`)."""
    found: dict = {}
    todo = [pid]
    while todo:
        cur = todo.pop()
        for p, (parent, name) in table.items():
            if parent == cur and p not in found and p != pid:
                found[p] = name
                todo.append(p)
    return found


def kill_tree(pid: int, born: "int | None" = None) -> list:
    """End `pid` and what is really below it (`compact_restore.end_tree`: never by parent number alone). `born` is the creation time
    the caller recorded for `pid`; without it the caller holds the process. -> [(pid, image name)] ended."""
    return compact_restore.end_tree(pid, born)


def survivors_of(snapshot: dict, table: dict, born: dict, created=process_created) -> dict:
    """The processes of `snapshot` ({pid: name}) still in `table` under the same name and the creation time `born` holds for them
    (a reused pid is not one, whatever it runs)."""
    return {p: n for p, n in snapshot.items() if p in table and table[p][1] == n and created(p) == born[p]}


# ------------------------------------------------------------------------------------------------ the loop's seams
class Ops:
    """Everything a driver's loop does to the world, so a test can replace it. The defaults are the real thing. A driver subclasses it
    for what only it does."""

    work_root = None                           # where the session runs, when that is not `root` (a sprint's worktree)

    def __init__(self, root: Path, home: Path, env, claude: str):
        self.root, self.home, self.env, self.claude = root, home, env, claude

    def sleep(self, s: float) -> None:
        time.sleep(s)

    def now(self) -> float:
        return time.time()

    def say(self, text: str) -> None:
        print(text, flush=True)

    def launch(self, cmd: list, env: dict):
        return subprocess.Popen(cmd, cwd=str(self.work_root or self.root), env=env)

    def send_exit(self) -> None:
        console_send("/exit", enter=False)
        time.sleep(KEY_GAP_SECONDS)
        console_send("", enter=True)

    def kill_tree(self, pid: int, born: "int | None" = None) -> list:
        return kill_tree(pid, born)

    def table(self) -> dict:
        return process_table()

    def created(self, pid: int) -> "int | None":
        return process_created(pid)

    def mtime(self, path: Path) -> "float | None":
        try:
            return path.stat().st_mtime
        except OSError:
            return None

    def git(self, *argv: str) -> "subprocess.CompletedProcess | None":
        try:
            return subprocess.run(["git", "-C", str(self.work_root or self.root), "-c", "core.quotepath=off", *argv], capture_output=True,
                                  text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return None

    def board(self, *argv: str) -> "subprocess.CompletedProcess":
        return subprocess.run([sys.executable, str(self.home / "board" / "board.py"), *argv], cwd=str(self.root),
                              capture_output=True, text=True, timeout=60)


def plain_line(value) -> str:
    """One line of plain text: markup characters and control characters removed, whitespace collapsed. A value that came from
    a repo file or a command's output cannot carry markup into the state file."""
    text = "".join(" " if c in "<>" or ord(c) < 32 or ord(c) == 127 else c for c in str(value))
    return " ".join(text.split())


def wait_quiet(path: Path, ops: Ops, quiet: float = QUIET_SECONDS, cap: float = QUIET_CAP_SECONDS) -> bool:
    """Wait until `path` (the session's log) has not changed for `quiet` seconds, at most `cap` seconds: a session that
    wrote its signal is still finishing its last reply. -> True when it went quiet, False at the cap."""
    start = ops.now()
    while True:
        m = ops.mtime(path)
        if m is None:                       # no log to watch: a plain pause
            ops.sleep(quiet)
            return True
        if ops.now() - m >= quiet:
            return True
        if ops.now() - start >= cap:
            return False
        ops.sleep(1.0)


def mid_turn(transcript: "Path | None", ops: Ops, quiet: float = QUIET_SECONDS) -> bool:
    """Whether the session's log was written within `quiet` seconds: it is in a turn, and a key typed into its console
    may land in a dialog (a permission prompt, a menu) instead of the prompt. No log to look at: not mid-turn."""
    m = ops.mtime(transcript) if transcript is not None else None
    return m is not None and ops.now() - m < quiet


TURN_TAIL_BYTES = 8 << 20     # how much of a transcript's end is read for the proof that its last turn ended
TURN_REPORTS = ("<task-notification", "<agent-message", "<cross-session-message", "<teammate-message", "Stop hook feedback")   # in a `meta` row: it starts a turn all the same
LOCAL_OUTPUT = ("<local-command-stdout>", "<local-command-stderr>", "<local-command-caveat>")
NON_BLOCKING_ERROR = "Failed with non-blocking status code"     # a `Stop` hook that failed without sending the session back


def tail_lines(transcript: "Path | None", start: int = 0) -> list:
    """The lines of a transcript from byte `start` on, at most the last TURN_TAIL_BYTES of them. Raises when it cannot be opened."""
    with open(transcript, "rb") as fh:
        size = fh.seek(0, os.SEEK_END)
        begin = max(start, size - TURN_TAIL_BYTES)
        fh.seek(begin)
        lines = fh.read().split(b"\n")
    return lines[1:] if begin > start else lines        # the first one is the end of a line


def clean_end(row: dict) -> bool:
    """Whether a `stop_hook_summary` row shows no continuation."""
    errors = row.get("hookErrors")
    return (row.get("hookAdditionalContext") == [] and isinstance(errors, list)
            and all(str(e).startswith(NON_BLOCKING_ERROR) for e in errors))


def log_size(transcript: Path) -> "int | None":
    """The transcript's length in bytes, 0 when there is none yet, None when that cannot be read."""
    try:
        return os.stat(transcript).st_size
    except FileNotFoundError:
        return 0
    except OSError:
        return None


def turn_ends(transcript: Path, start: int) -> int:
    """How many rows past byte `start` show a turn that ended; 0 when the log cannot be read."""
    count = 0
    try:
        for line in tail_lines(transcript, start):
            with contextlib.suppress(ValueError, AttributeError):
                row = json.loads(line)
                count += row.get("type") == "system" and row.get("subtype") == "stop_hook_summary" and clean_end(row)
    except OSError:
        return 0
    return count


def tool_open(transcript: "Path | None") -> bool:
    """Whether the log ends inside a tool call: a `tool_use` of the last turn with no `tool_result` yet. False when it cannot be read."""
    try:
        answered = set()
        for line in reversed(tail_lines(transcript)):
            if not line.strip():
                continue
            row = json.loads(line)
            kind = row.get("type")
            if kind == "system" and row.get("subtype") == "stop_hook_summary":
                return False
            if kind not in ("assistant", "user"):
                continue
            content = (row.get("message") or {}).get("content")
            blocks = content if isinstance(content, list) else []
            if kind == "assistant":
                if any(b.get("type") == "tool_use" and b.get("id") not in answered for b in blocks):
                    return True
            else:
                results = {b.get("tool_use_id") for b in blocks if b.get("type") == "tool_result"}
                answered |= results
                if not results and not row.get("isMeta"):
                    return False                         # a prompt: what is before it no longer runs
        return False
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def turn_over(transcript: "Path | None") -> bool:
    """Whether the session's log shows that its last turn ended, by positive proof: the client's row after the `Stop` hooks
    (`system`, `stop_hook_summary`), showing no continuation, with no `assistant` row and no turn-starting `user` row after it. Meta
    rows, the compaction summary and a local command's rows (`/model`, `/compact`) start no turn; a meta row that carries a report, or
    a prompt the client sent itself (a scheduled wake, an automatic continuation), does, and so does a scheduled task's firing. A quiet log proves nothing:
    an unreadable log, a torn line, a row of another shape and a missing end row are all False."""
    try:
        lines = tail_lines(transcript)
        output = False                              # a local command's output was seen: the command row before it is that command's
        for line in reversed(lines):
            if not line.strip():
                continue
            row = json.loads(line)
            kind = row.get("type")
            if kind == "assistant":
                return False
            if kind == "system":
                if row.get("subtype") == "stop_hook_summary":
                    return clean_end(row)
                if row.get("subtype") == "scheduled_task_fire":
                    return False
                output = output or row.get("subtype") == "local_command"
            elif kind == "user" and not row.get("isCompactSummary"):
                content = (row.get("message") or {}).get("content")
                if isinstance(content, list):
                    if any(b.get("type") == "tool_result" for b in content):
                        return False
                    content = "\n".join(str(b.get("text") or "") for b in content)
                text = str(content or "").lstrip()
                if row.get("isMeta"):
                    origin = row.get("origin")
                    if (row.get("promptSource") == "system" or (isinstance(origin, dict) and origin.get("kind") == "auto-continuation")
                            or any(mark in text[:200] for mark in TURN_REPORTS)):
                        return False
                elif text.startswith(LOCAL_OUTPUT):
                    output = True
                elif output and "<command-name>" in text:
                    output = False
                else:
                    return False
        return False
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def sweep(before: dict, born: dict, ops: Ops) -> "tuple[dict, list]":
    """End what a closed session left behind (`before` {pid: image}, `born` {pid: creation time}, named while it ran).
    -> (the survivors that would not die, what was ended)."""
    created = getattr(ops, "created", process_created)
    left, ended = {}, []
    for _ in range(12):
        left = survivors_of(before, ops.table(), born, created)
        if not left:
            break
        ops.sleep(0.25)
    for pid in left:
        ended += ops.kill_tree(pid, born[pid]) or []
    if left:
        ops.sleep(1.0)
        left = survivors_of(before, ops.table(), born, created)
    return left, ended


def close_session(proc, ops: Ops, wait_s: float = EXIT_WAIT_SECONDS, transcript: "Path | None" = None, may_kill=None) -> dict:
    """Close the session: `/exit` into the console, up to `wait_s` for it to leave, else kill its process tree; then check
    that nothing it started is left (killing what is). A session that is mid-turn (its `transcript` not quiet) is not
    typed into: it goes straight to the kill. What was ended by force is named at the end of `method`, which every driver logs.
    With `may_kill` (a managed window) a busy session is not typed into either, and after the wait it is killed only when
    `may_kill()` is true; a session left running returns at once, before the clean-up (which would end its children).
    -> {method, seconds, survivors: {pid: name}}, and for a session left running {left: True, typed, tree: (before, born)}."""
    created = getattr(ops, "created", process_created)
    mine = compact_restore.real_descendants(proc.pid, ops.table(), created=created)     # named now: the root may be gone later
    before, born = {p: n for p, (n, _) in mine.items()}, {p: t for p, (_, t) in mine.items()}
    ended = []
    t0 = ops.now()
    if proc.poll() is not None:
        method = "already-exited"
    else:
        typed = False
        busy = mid_turn(transcript, ops)
        if not busy:
            try:
                ops.send_exit()
                typed = True
            except Exception:
                pass
        if not busy or may_kill is not None:
            while proc.poll() is None and ops.now() - t0 < wait_s:
                ops.sleep(0.25)
        if proc.poll() is None:
            if may_kill is not None and not may_kill():
                return {"method": "left running" + (" (session mid-turn, /exit not typed)" if busy else " (its turn is not over)"),
                        "seconds": round(ops.now() - t0, 1), "survivors": {}, "left": True, "typed": typed, "tree": (before, born)}
            ended += ops.kill_tree(proc.pid) or []
            method = "tree-kill" + (" (session mid-turn, /exit not typed)" if busy else "")
            for _ in range(20):
                if proc.poll() is not None:
                    break
                ops.sleep(0.25)
        else:
            method = "graceful-/exit"
    left, swept = sweep(before, born, ops)
    ended += swept
    if ended:
        method += f"; ended {ended_text(ended)}"
    return {"method": method, "seconds": round(ops.now() - t0, 1), "survivors": left}


# ------------------------------------------------------------------------------------------------ signals
def parse_signal(text: str) -> "tuple[str, str]":
    """The first line of a STOP file: `<id>: <reason>` -> (id, reason). A line without a known id -> ("", the line)."""
    line = (text.strip().splitlines() or [""])[0].strip()
    m = re.match(r"^([a-z][a-z0-9-]*):\s*(.*)$", line)
    if m and m.group(1) in STOP_IDS:
        return m.group(1), m.group(2)
    return "", line


def read_record(path: Path) -> "dict | None":
    """The JSON object in a small file under `managed/`, None when it cannot be read or is none."""
    try:
        rec = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return rec if isinstance(rec, dict) else None


def read_first_line(path: Path) -> str:
    try:
        return (path.read_text(encoding="utf-8-sig", errors="replace").strip().splitlines() or [""])[0].strip()
    except OSError:
        return ""


# ------------------------------------------------------------------------------------------------ --window
LONG_OPTIONS = ("--autocompact", "--effort", "--model", "--add-dir", "--max-rotations", "--window")   # a driver adds its own


def option_name(token: str, options: tuple = LONG_OPTIONS) -> "str | None":
    """The long option a command-line token names (an unambiguous prefix counts, as argparse reads it), or None."""
    if not token.startswith("--") or len(token) < 3:
        return None
    name = token.split("=", 1)[0]
    if name in options:
        return name
    hits = [o for o in options if o.startswith(name)]
    return hits[0] if len(hits) == 1 else None


def window_argv(raw: list, root: Path, options: tuple = LONG_OPTIONS) -> list:
    """The driver's own arguments for the window: `raw` without --window, the repo named by its root and each --add-dir made
    absolute (the window starts in the repo root, not where this call was made). Every other option is a single option and value."""
    out, expect = [], None
    for tok in raw:
        if expect:
            out.append(str(Path(tok).resolve()) if expect == "--add-dir" else tok)
            expect = None
            continue
        name = option_name(tok, options)
        if name == "--window":
            continue
        if name and "=" in tok:
            key, value = tok.split("=", 1)
            out.append(f"{key}={Path(value).resolve()}" if name == "--add-dir" else tok)
        elif name:
            out.append(tok)
            expect = name
        elif tok.startswith("-") and tok != "-":
            out.append(tok)
        else:
            out.append(str(root))
    return out


def ps_quote(text: str) -> str:
    return "'" + str(text).replace("'", "''") + "'"


def powershell_exe(env) -> str:
    root = env_lookup(env, "SystemRoot") or env_lookup(env, "windir") or r"C:\Windows"
    cand = Path(root) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    return str(cand) if cand.is_file() else (shutil.which("powershell.exe", path=env.get("PATH")) or "powershell.exe")


def window_command(args, root: Path, env, script: Path, title: str, options: tuple = LONG_OPTIONS, argv: "list | None" = None) -> list:
    """The command line that starts a driver in its own PowerShell console: `script` again, the same arguments minus --window, or exactly
    `argv` when a driver names its own (a hidden subcommand: its positional words are not repo paths, so they are not rewritten)."""
    argv = list(argv) if argv is not None else window_argv(list(args.argv), root, options)
    text = (f"$Host.UI.RawUI.WindowTitle = {ps_quote(title)}; "
            + "& " + " ".join(ps_quote(a) for a in [sys.executable, str(Path(script).resolve()), *argv]))
    text += "; if ($LASTEXITCODE -eq 0) { exit }"
    return [powershell_exe(env), "-NoLogo", "-NoExit", "-Command", text]


def spawn_window(cmd: list, cwd: Path, env: dict) -> int:
    """Start cmd in a new visible console; -> its pid."""
    return subprocess.Popen(cmd, cwd=str(cwd), env=env, creationflags=subprocess.CREATE_NEW_CONSOLE).pid


def launch_window(args, root: Path, env, *, script: Path, title: str, label: str, options: tuple = LONG_OPTIONS, drop_env: tuple = (),
                  prog: str = "sprint", argv: "list | None" = None) -> int:
    """--window, after the preflight passed: the driver in a new PowerShell window, with the repaired PATH (and no session markers; the
    driver's own markers in `drop_env` are removed too). One line names the window and `label`; exit 0. `argv`, when given, is the driver's
    whole argument list, used as it is (see `window_command`)."""
    child = strip_env(env)
    for k in drop_env:
        child.pop(k, None)
    key = next((k for k in child if k.upper() == "PATH"), "PATH")
    child[key] = repaired_path(child)
    try:
        pid = spawn_window(window_command(args, root, child, script, title, options, argv), root, child)
    except OSError as e:
        print(f"{prog}: the PowerShell window could not be started ({e}). Nothing was launched", file=sys.stderr)
        return 2
    print(f"{prog}: launched PowerShell window pid {pid} for {label} in {root}", flush=True)
    return 0


@contextlib.contextmanager
def exit_signals(prog: str = "sprint"):
    """A driver ended by SIGTERM, SIGBREAK or SIGHUP leaves as `SystemExit`, so `Sprint.run` ends its session on the way out. Handlers
    are put back afterwards; where signals cannot be set (not the main thread) nothing is changed."""
    old = {}

    def leave(number, _frame):
        raise SystemExit(f"{prog}: the driver was ended by signal {number}")

    for name in EXIT_SIGNALS:
        sig = getattr(signal, name, None)
        if sig is not None:
            try:
                old[sig] = signal.signal(sig, leave)
            except (ValueError, OSError):
                pass
    try:
        yield
    finally:
        for sig, handler in old.items():
            try:
                signal.signal(sig, handler)
            except (ValueError, OSError):
                pass


# ------------------------------------------------------------------------------------------------ managed windows
# A managed window is an interactive session the operator works in; the driver only keeps its context healthy. It never types into the
# session except `/exit` at a rotation, and it closes the session only once its log has been still (the turn is over). The loop is written
# here, beside the sprint's, because it shares none of the sprint's stops, guard or claims.
MANAGED_DEFAULTS_FILE = "managed-defaults.json"      # the repo's per-role defaults, written by the board's Managed sessions section; read only when present
MANAGED_ROLES = ("sprint", "orchestrator", "assessor")
MANAGED_DEFAULT_KEYS = ("autocompact", "effort", "model")
DELEGATE_KEY = "delegate"                              # the orchestrator row's opt-in beside the three settings: `sprint` sends builds to named sprints; the board's Managed sessions section sets it
REMOTE_CONTROL_KEY = "remote_control"                 # the orchestrator row's opt-out: the one stored value is false (no `--remote-control`); absent means the built-in, on
PARALLELISM_KEY = "parallelism"                        # the orchestrator row's builder count (2..8): the Stop hook names ready slices while fewer builders run; not a board field
ROLE_BUILTIN_MODEL = {"sprint": DEFAULT_MODEL, "orchestrator": DEFAULT_MODEL, "assessor": "fable"}   # gitos-assessor.py's DEFAULT_MODEL is the same value
SETTING_SOURCE = "repo setting"                       # what a log line calls a value that came from the defaults file
MODEL_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:\[\]/-]{0,79}")
SPRINT_MARKERS = (compact_restore.SPRINT_ID_ENV, compact_restore.SPRINT_PID_ENV, compact_restore.SPRINT_WORKTREE_ENV,
                  compact_restore.SPRINT_ORDERS_ENV, compact_restore.SPRINT_ENV, compact_restore.SPRINT_HOME_ENV)
MANAGED_MARKERS = (compact_restore.MANAGED_ROLE_ENV, compact_restore.MANAGED_PID_ENV, compact_restore.MANAGED_MODE_ENV, compact_restore.WINDOW_ENV,
                   compact_restore.DELEGATE_ENV, compact_restore.STARTED_ENV)


def managed_dir(home: Path) -> Path:
    return Path(home) / compact_restore.MANAGED_DIR


def ensure_managed_dir(home: Path) -> Path:
    """`<home>/managed/`, made, with a `.gitignore` of `*` (its lock, signals and log are runtime state, never repo content)."""
    folder = managed_dir(home)
    folder.mkdir(parents=True, exist_ok=True)
    ignore = folder / ".gitignore"
    if not ignore.exists():
        try:
            ignore.write_text("*\n", encoding="utf-8")
        except OSError:
            pass
    return folder


def managed_log(home: Path, role: str, kind: str, msg: str, session: str = "") -> None:
    """One line of `<home>/managed/log-<role>.jsonl`: {ts, kind, msg, session}. Never raises."""
    try:
        with open(ensure_managed_dir(home) / f"log-{role}.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": utc_stamp(), "kind": kind, "msg": msg, **({"session": session} if session else {})}) + "\n")
    except OSError:
        pass


def lock_problem(home: Path, role: str) -> str:
    """Read only: why a managed `role` window may not start for this home (another one runs), "" when none does."""
    path = compact_restore.managed_file(home, "LOCK", role)
    if not path.exists():
        return ""
    holder = lock_record(path)
    if holder is not None and isinstance(holder.get("pid"), int) and record_alive(holder):
        return (f"a managed {role} is already running for this home (pid {holder['pid']}, since {plain_line(holder.get('since', ''))[:30]}): "
                "only one runs at a time")
    if holder is None or not isinstance(holder.get("pid"), int):
        return f"{home_file(home, f'managed/{path.name}')} cannot be read as a lock: remove it, then rerun"
    return ""


def take_lock(home: Path, role: str, info: "dict | None" = None) -> "tuple[Path | None, str]":
    """The single-instance lock of a managed `role` window: `<home>/managed/LOCK-<role>`, made whole and exclusively with this process's
    pid and start, and the driver's `info` (the assessor records its `mode` and the session `name`; the lock's own keys win). A lock whose
    process is gone is taken over (`retire_lock`). -> (the lock, "") or (None, why not)."""
    path = compact_restore.managed_file(home, "LOCK", role)
    mine = {**(info or {}), "pid": os.getpid(), "role": role, "since": utc_stamp(), **own_start()}
    try:
        ensure_managed_dir(home)
    except OSError as e:
        return None, f"{home_file(home, 'managed')} cannot be made ({e.__class__.__name__}): the lock needs it"
    for _ in range(5):
        try:
            put_json_file(path, mine, True)
            return path, ""
        except FileExistsError:
            pass
        except OSError as e:
            return None, f"the lock {home_file(home, f'managed/{path.name}')} cannot be made ({e.__class__.__name__})"
        why = lock_problem(home, role)
        if why:
            return None, why
        holder = lock_record(path)
        if holder is not None:
            retire_lock(path, holder)
    return None, f"the lock {home_file(home, f'managed/{path.name}')} could not be taken"


def release_lock(path: "Path | None") -> None:
    """Remove the lock this process holds (a lock another process took over is left alone)."""
    if path is None:
        return
    holder = lock_record(path)
    if holder is not None and holder.get("pid") == os.getpid():
        remove_file(path)


def read_defaults_doc(home: Path) -> "tuple[dict | None, str]":
    """The whole `<home>/managed-defaults.json` -> (the object, "") or (None, "") when there is no file, or (None, why it is unusable).
    The file is one object whose keys are roles (`MANAGED_ROLES`): `{"sprint": {...}, "orchestrator": {...}, "assessor": {...}}`. A key
    that names no role is a refusal (a mistyped role would otherwise be ignored without a word)."""
    path = Path(home) / MANAGED_DEFAULTS_FILE
    if not path.is_file():
        return None, ""
    name = home_file(home, MANAGED_DEFAULTS_FILE)
    try:
        doc = load_json(path)
    except (OSError, ValueError) as e:
        return None, f"{name} is unreadable ({plain_line(e)[:100]})"
    if not isinstance(doc, dict):
        return None, f"{name} is not a JSON object"
    stray = [k for k in doc if k not in MANAGED_ROLES]
    if stray:
        return None, f"{name}: {plain_line(stray[0])[:40]} is not a role ({', '.join(MANAGED_ROLES)})"
    return doc, ""


def row_values(row, name: str, role: str) -> "tuple[dict, str]":
    """One row of the defaults file -> ({autocompact (tokens), effort, model} of those it sets, "") or ({}, why it is unusable). Any
    row may hold `ultracode: true`; an `effort` of `ultracode` reads as `xhigh` with it. The
    orchestrator row may also hold `delegate: "sprint"`, `remote_control: false` and `parallelism` (an integer 2..8), returned as is; any
    other value, or any of the keys on another role, is refused."""
    if not isinstance(row, dict):
        return {}, f"{name}: the {role} row is not an object"
    for key in row:
        if key == ULTRACODE_KEY:
            continue
        if key in (DELEGATE_KEY, REMOTE_CONTROL_KEY, PARALLELISM_KEY) and role != "orchestrator":
            return {}, f"{name}: the {role} row has {key}, which only the orchestrator row takes"
        if key not in MANAGED_DEFAULT_KEYS and key not in (DELEGATE_KEY, REMOTE_CONTROL_KEY, PARALLELISM_KEY):
            return {}, f"{name}: the {role} row has {plain_line(key)[:40]}, which is not a setting ({', '.join(MANAGED_DEFAULT_KEYS)})"
    out: dict = {}
    if DELEGATE_KEY in row:
        if row[DELEGATE_KEY] != "sprint":
            return {}, f"{name}: the {role} row has a bad {DELEGATE_KEY} ({plain_line(row[DELEGATE_KEY])[:40]}): the only value is sprint"
        out[DELEGATE_KEY] = "sprint"
    if REMOTE_CONTROL_KEY in row:
        if row[REMOTE_CONTROL_KEY] is not False:
            return {}, f"{name}: the {role} row has a bad {REMOTE_CONTROL_KEY} ({plain_line(row[REMOTE_CONTROL_KEY])[:40]}): the only value is false"
        out[REMOTE_CONTROL_KEY] = False
    if PARALLELISM_KEY in row:
        n = row[PARALLELISM_KEY]
        if isinstance(n, bool) or not isinstance(n, int) or not 2 <= n <= 8:
            return {}, f"{name}: the {role} row has a bad {PARALLELISM_KEY} ({plain_line(n)[:40]}): an integer from 2 to 8"
        out[PARALLELISM_KEY] = n
    if ULTRACODE_KEY in row:
        if row[ULTRACODE_KEY] is not True:
            return {}, f"{name}: the {role} row has a bad {ULTRACODE_KEY} ({plain_line(row[ULTRACODE_KEY])[:40]}): the only value is true"
        out[ULTRACODE_KEY] = True
    for key in MANAGED_DEFAULT_KEYS:
        if key not in row:
            continue
        value = row[key]
        try:
            if isinstance(value, bool) or (key != "autocompact" and not isinstance(value, str)):
                raise ValueError
            if key == "autocompact":
                out[key] = parse_tokens(value) if isinstance(value, str) else int(value)
            elif key == "effort":
                if value not in EFFORT_WORDS:
                    raise ValueError
                out[key] = value
                if value == ULTRACODE_KEY:            # the shorthand is stored, shown and saved as the pair it stands for
                    out[key], out[ULTRACODE_KEY] = "xhigh", True
            else:
                if not MODEL_NAME_RE.fullmatch(value.strip()):
                    raise ValueError
                out[key] = value.strip()
        except (ValueError, TypeError, argparse.ArgumentTypeError):
            return {}, f"{name}: the {role} row has a bad {key} ({plain_line(value)[:40]})"
    return out, ""


def managed_defaults(home: Path, role: str, doc: "dict | None" = None) -> "tuple[dict, str]":
    """The one reader of the repo's managed-session defaults: the `role` row of `<home>/managed-defaults.json` -> ({autocompact, effort,
    model} of those it sets, "") or ({}, why it is unusable). No file, or no row for the role: ({}, ""). A file that does not parse, a
    key that is no role or setting, or a bad value is a refusal, never a silent fallback to the built-ins. `doc` stands in for the file
    (a candidate the board is about to save, read by the same code)."""
    problem = ""
    if doc is None:
        doc, problem = read_defaults_doc(home)
    if problem:
        return {}, problem
    if doc is None or role not in doc:
        return {}, ""
    return row_values(doc[role], home_file(home, MANAGED_DEFAULTS_FILE), role)


def split_ultracode(args, source: dict) -> None:
    """The word `ultracode` given for the effort becomes `xhigh` with ultracode on, before anything ranks or passes the effort."""
    if args.effort == ULTRACODE_KEY:
        args.effort, args.ultracode = "xhigh", True
        source[ULTRACODE_KEY] = source.get("effort", "flag")


def apply_defaults(args, row: dict, options: tuple = LONG_OPTIONS) -> dict:
    """Put the defaults file's `row` under the flags: a value the command line gave stays, else the row's, else the built-in the parser
    set. -> {autocompact, effort, model, max_rotations: "flag" | "repo setting" | "built-in"} for the start line."""
    given = {option_name(t, options) for t in getattr(args, "argv", [])}
    source = {}
    for key, flag in (("autocompact", "--autocompact"), ("effort", "--effort"), ("model", "--model"), ("max_rotations", "--max-rotations")):
        if flag in given:
            source[key] = "flag"
        elif key in row:
            setattr(args, key, row[key])
            source[key] = SETTING_SOURCE
        else:
            source[key] = "built-in"
    args.ultracode = bool(row.get(ULTRACODE_KEY))           # a switch beside the effort: set at every read, so a row that drops it turns it off
    if args.ultracode:
        source[ULTRACODE_KEY] = SETTING_SOURCE
    split_ultracode(args, source)
    return source


def effective_text(args, sources: "dict | None") -> str:
    """`model=opus (flag) effort=medium (built-in) window=500k (repo setting) max-rotations=20 (built-in)`: each value a run uses and
    where it came from, as the first log line of a sprint or a managed window records it."""
    s = sources or {}
    where = lambda k: f" ({s[k]})" if k in s else ""  # noqa: E731
    ultracode = f" ultracode=on{where(ULTRACODE_KEY)}" if getattr(args, "ultracode", False) else ""
    return (f"model={args.model}{where('model')} effort={args.effort}{where('effort')}{ultracode} window={tokens_text(args.autocompact)}"
            f"{where('autocompact')} max-rotations={args.max_rotations}{where('max_rotations')}")


def defaults_check(home: Path, role: str, row: "dict | None" = None) -> list:
    """The dry run of the preflight the saved defaults can change: the `row` (values as `managed_defaults` returns them) over the
    role's built-ins, put through the same `model_problems` the driver runs before it launches. -> the driver's own refusal sentences,
    [] when it would start. The assessor dispatches no worker, so the ceiling is not checked for it. Nothing is launched or written."""
    base = {"autocompact": DEFAULT_AUTOCOMPACT, "effort": DEFAULT_EFFORT, "model": ROLE_BUILTIN_MODEL[role]}
    return model_problems(argparse.Namespace(**{**base, **(row or {})}), home, ceiling_check=role != "assessor")


def defaults_text(row: dict) -> dict:
    """A row as the file holds it: autocompact as token text (`500k`), effort and model as given."""
    return {k: (tokens_text(row[k]) if k == "autocompact" else row[k]) for k in (*MANAGED_DEFAULT_KEYS, ULTRACODE_KEY, DELEGATE_KEY, REMOTE_CONTROL_KEY, PARALLELISM_KEY) if k in row}


def defaults_status(home: Path) -> dict:
    """What the board reads: the saved rows (as the file holds them), the built-ins, and per role whether its effective values would
    pass the driver's preflight. `error` when the file or the ceiling configuration is unusable (nothing else is then trustworthy)."""
    out: dict = {"file": home_file(home, MANAGED_DEFAULTS_FILE), "efforts": list(EFFORTS), "roles": list(MANAGED_ROLES),
                 "builtin": {r: {"autocompact": tokens_text(DEFAULT_AUTOCOMPACT), "effort": DEFAULT_EFFORT, "model": ROLE_BUILTIN_MODEL[r]}
                             for r in MANAGED_ROLES}, "rows": {}, "checks": {}}
    doc, why = read_defaults_doc(home)
    rows, problems = {}, [why] if why else []
    for role in MANAGED_ROLES:
        row, bad = managed_defaults(home, role, doc) if doc is not None else ({}, "")
        if bad:
            problems.append(bad)
        elif row:
            rows[role] = row
    if problems:
        out["error"] = problems[0]
        return out
    try:
        out["ceiling"] = ceiling_model(home)
    except ValueError as e:
        out["error"] = f"{home_file(home, 'model-optimization.json')} {plain_line(e)[:120]}"
        return out
    out["rows"] = {r: defaults_text(v) for r, v in rows.items()}
    for role in MANAGED_ROLES:
        why = defaults_check(home, role, rows.get(role))
        out["checks"][role] = {"ok": not why, "problems": why, "ceiling_checked": role != "assessor"}
    return out


def defaults_merge(home: Path, change: dict) -> "tuple[dict | None, dict]":
    """The file's rows with `change` ({role: {key: value | None} | None}: None removes a key, or a whole row) put over them, checked as a
    whole. -> (the new rows as the file would hold them, {role or "file": [sentences]}); the rows are None when anything is refused."""
    doc, why = read_defaults_doc(home)
    if why:
        return None, {"file": [why]}
    rows: dict = {}
    for role in MANAGED_ROLES:
        row, bad = managed_defaults(home, role, doc)
        if bad:
            return None, {"file": [bad]}
        rows[role] = defaults_text(row)
    refused: dict = {}
    for role, edit in change.items():
        if role not in MANAGED_ROLES:
            refused["file"] = [f"{plain_line(role)[:40]} is not a role ({', '.join(MANAGED_ROLES)})"]
        elif edit is None:
            rows[role] = {}
        elif not isinstance(edit, dict):
            refused[role] = [f"the {role} row is not an object"]
        else:
            for key, value in edit.items():
                if key == ULTRACODE_KEY:                      # `row_values` below judges the value
                    if value is None:
                        rows[role].pop(key, None)
                    else:
                        rows[role][key] = value
                elif key not in (*MANAGED_DEFAULT_KEYS, DELEGATE_KEY, REMOTE_CONTROL_KEY):
                    refused[role] = [f"{plain_line(key)[:40]} is not a setting ({', '.join(MANAGED_DEFAULT_KEYS)})"]
                elif value is None:
                    rows[role].pop(key, None)
                else:
                    rows[role][key] = value
    if refused:
        return None, refused
    out, name = {}, home_file(home, MANAGED_DEFAULTS_FILE)
    for role in MANAGED_ROLES:
        row, bad = row_values(rows[role], name, role)
        if bad:
            refused[role] = [bad]
        elif row:
            out[role] = row
            why = defaults_check(home, role, row)
            if why:
                refused[role] = why
    if refused:
        return None, refused
    return {r: defaults_text(v) for r, v in out.items()}, {}


def defaults_main(argv: list) -> int:
    """`gitos_supervisor.py defaults status|check|set --home HOME [--file CHANGE.json] [--json]`: the owning path of
    `<home>/managed-defaults.json`. `status` reads it and runs the preflight dry run per role; `check` runs the dry run on a change and
    writes nothing; `set` runs it and writes only when nothing is refused. CHANGE.json is `{role: {key: value | null} | null}`. Exit 0
    done (or fine), 2 refused or unusable (every sentence printed)."""
    ap = argparse.ArgumentParser(prog="gitos_supervisor.py defaults", description=defaults_main.__doc__.split("\n")[0])
    ap.add_argument("verb", choices=("status", "check", "set"))
    ap.add_argument("--home", required=True)
    ap.add_argument("--file", default=None, help="the change, a JSON file (check and set)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    home = Path(a.home)
    if not home.is_dir():
        ap.error(f"--home {a.home} is not a folder")

    def done(payload: dict, code: int) -> int:
        if a.json:
            print(json.dumps(payload))
        else:
            for role, sentences in (payload.get("problems") or {}).items():
                for s in sentences:
                    print(f"{role}: {s}")
            if payload.get("error"):
                print(payload["error"])
            if not payload.get("problems") and not payload.get("error"):
                print(payload.get("note", "ok"))
        return code

    if a.verb == "status":
        st = defaults_status(home)
        return done(st, 2 if st.get("error") else 0)
    if not a.file:
        ap.error("check and set need --file")
    try:
        change = load_json(Path(a.file))
    except (OSError, ValueError) as e:
        return done({"error": f"{plain_line(a.file)[:100]} is not readable JSON ({plain_line(e)[:100]})"}, 2)
    if not isinstance(change, dict):
        return done({"error": "the change is not a JSON object"}, 2)
    rows, problems = defaults_merge(home, change)
    if rows is None:
        return done({"ok": False, "problems": problems}, 2)
    if a.verb == "set":
        try:
            write_whole(home / MANAGED_DEFAULTS_FILE, (json.dumps(rows, indent=2) + "\n").encode("utf-8"), ".defaults-")
        except OSError as e:
            return done({"error": f"{home_file(home, MANAGED_DEFAULTS_FILE)} could not be written ({e.__class__.__name__})"}, 2)
    return done({"ok": True, "rows": rows, "note": "saved" if a.verb == "set" else "would pass"}, 0)


def sprint_env_problems(env=None) -> list:
    """[one sentence] when `env` carries the sprint marker (the window would start inside a sprint session), else []. The one sprint check a
    side assessor keeps: it runs beside sprints, never from inside one."""
    if (env or {}).get(compact_restore.SPRINT_ENV) == "1":
        return ["this window's environment carries the sprint marker: a managed window is started from an ordinary terminal, not from inside a sprint session"]
    return []


def sprint_problems(home: Path, env=None) -> list:
    """Why a window that needs a normal, sprint-free home may not run: [one sentence] while a sprint runs (the last record of
    `sprint/log.jsonl`, or of a named sprint's `sprint/<id>/log.jsonl`, is neither `stop` nor `error` and its driver is not gone, `sprint_log.state_of`; or `env`
    carries the sprint marker) or `<home>/sprint/STATE.md` is unfolded, else []. The rule of `references/roles/assessor.md`, read only."""
    import sprint_log as slog
    why = []
    if (env or {}).get(compact_restore.SPRINT_ENV) == "1":
        why.append("this window's environment carries the sprint marker")
    base = Path(home) / "sprint"
    names = [""]
    try:
        names += sorted(d.name for d in base.iterdir() if d.is_dir() and slog.valid_id(d.name))
    except OSError:
        pass
    for sid in names:
        if slog.state_of(slog.read_records(home, sid), home, sid) == "running":
            why.append(f"sprint {sid} is running" if sid else "the sprint is running")
    if (base / "STATE.md").is_file():
        why.append("sprint/STATE.md is unfolded")
    if not why:
        return []
    return [f"{'; '.join(why)}: an assessment needs a normal window after the sprint is folded"]


class ManagedWindow:
    """One managed interactive window: launch the session with `prompt(0)`, and on every ROTATE signal wait until the session is idle,
    close it (`/exit`), and start the next with `prompt(n)`. The lock is the single-instance rule; the signal files are
    `<home>/managed/ROTATE-<role>` (written by the session at a turn end, asked for by `compact_restore.py`) and its pending marker.
    Returns 0 when the operator ended the session, 1 on an error or the rotation cap, 2 when nothing was launched."""

    def __init__(self, args, root: Path, home: Path, env, ops: Ops, claude: str, *, role: str, prompt, sources: "dict | None" = None,
                 extra_env: "dict | None" = None, rotation_problems=None, prog: "str | None" = None, name: "str | None" = None,
                 lock_info: "dict | None" = None, remote_control: "bool | None" = None, reload=None):
        self.args, self.root, self.home, self.env, self.ops, self.claude = args, root, home, env, ops, claude
        self.reload = reload      # () -> (args, sources, remote_control, extra_env, problem): the driver's values as the saved settings stand now
        self.role, self.prompt, self.sources = role, prompt, sources or {}
        self.extra_env, self.rotation_problems = extra_env or {}, rotation_problems
        self.name, self.lock_info = name, lock_info
        self.remote_control = remote_control              # None: this role has no such setting (not passed, not logged); else whether `--remote-control` is passed
        self.prog = prog or f"gitos-{role}"
        self.rotate_file = compact_restore.managed_file(home, "ROTATE", role)
        self.pending_file = compact_restore.managed_file(home, "ROTATE-PENDING", role)
        self.gate = compact_restore.RotationGate.managed(home, role)      # what holds a rotation: subagents in flight, a checkpoint missing rows (WO-200)
        self.sessions: list = []
        self.live = None
        self.rotations = 0
        self.rotated_at: list = []                        # when each rotation of the last 24 hours was: what --max-rotations counts
        self.keeper_note = ""
        self.reset_close()

    def log(self, kind: str, msg: str, session: str = "") -> None:
        managed_log(self.home, self.role, kind, msg, session)

    def keeper_at_rotation(self) -> str:
        """The memory keeper at a rotation (WO-203): history, the counter and the plan, nothing applied or posted (the orchestrator reviews the
        suggestions and runs the pass). -> one line for the fresh window's prompt (the count and the procedure); "" when it could not run."""
        try:
            import upkeep
            return upkeep.at_rotation(self.home, self.role)
        except Exception:
            return ""

    def say(self, text: str) -> None:
        self.ops.say(f"{self.prog}: {text}")

    def reread(self) -> None:
        """At a rotation: take the saved settings as they are now (a flag still wins). Settings that cannot be read or do not pass the
        preflight's model checks keep every value in use, and the log says why."""
        if self.reload is None:
            return
        try:
            args, sources, remote, extra, problem = self.reload()
            bad = [problem] if problem else model_problems(args, self.home, ceiling_check=self.role != "assessor")
        except Exception as e:  # noqa: BLE001 -- a setting must never be what ends a window
            bad = [f"they could not be read ({type(e).__name__}: {e})"]
        if bad:
            self.log("error", "the saved settings were not taken, the values in use are kept: " + "; ".join(plain_line(b) for b in bad))
            return
        self.args, self.sources, self.remote_control, self.extra_env = args, sources, remote, extra or {}

    def session_env(self) -> dict:
        extra = {compact_restore.MANAGED_ROLE_ENV: self.role, compact_restore.MANAGED_PID_ENV: str(os.getpid()),
                 compact_restore.WINDOW_ENV: str(self.args.autocompact), **self.extra_env}
        ultracode = getattr(self.args, "ultracode", False)
        extra[compact_restore.STARTED_ENV] = f"{self.args.model} {self.args.effort}" + (f" {ULTRACODE_KEY}" if ultracode else "")
        if ultracode:                                     # ultracode wins over `delegate`: builds run here, through workflows
            extra.pop(compact_restore.DELEGATE_ENV, None)
        return child_env(self.env, extra, drop=(*SPRINT_MARKERS, *MANAGED_MARKERS))

    def transcript(self, sid: str) -> Path:
        return project_log_dir(self.root, self.env) / f"{sid}.jsonl"

    def start_text(self, sid: str) -> str:
        rc = "" if self.remote_control is None else f" remote-control={'on' if self.remote_control else 'off'} ({self.sources.get(REMOTE_CONTROL_KEY, 'built-in')})"
        return (f"start role={self.role} {effective_text(self.args, self.sources)}{rc} session={sid}"
                + "".join(f" {k}={v}" for k, v in (self.lock_info or {}).items()))

    def launch(self):
        """A new session: the signal files of the one before are cleared first, so its ROTATE can never close this one."""
        for f in (self.rotate_file, self.pending_file):
            remove_file(f)
        for f in (self.gate.defer, self.gate.nudge, self.gate.bg, self.gate.dirty, self.gate.typed, self.gate.ctx, self.gate.readback):
            remove_file(f)
        for kind in ("SESSION", "TURN", "TYPED", "UNSURE", "COUNTED"):   # the session before them is gone; a forced close's records stay
            remove_file(compact_restore.managed_file(self.home, kind, self.role))
        self.reset_close()
        sid = str(uuid.uuid4())
        self.sessions.append(sid)
        text = self.prompt(self.rotations)
        if self.rotations:                        # a fresh window reads the checkpoint's background inventory first
            text += compact_restore.resume_inventory_text(self.home, self.gate.state, self.root)
            text += (" " + self.keeper_note) if self.keeper_note else ""
        ultracode = getattr(self.args, "ultracode", False)
        if ultracode and self.role == "orchestrator":
            scripts = HERE.as_posix()
            text += (" Ultracode is on: build each confirmed order through a workflow run from this session and start no sprint. Never edit "
                     "code yourself. Every agent that edits is a gitos-implementer (agentType) in its own worktree. Make that worktree first with "
                     f"python {scripts}/worktree.py new NNN and name it in the brief of that agent. Do not use isolation worktree. If you have no Workflow tool, "
                     "dispatch those implementers with the Agent tool in the same kind of worktree and say so. In a fresh session check "
                     "RESUME.md and worktree.py status before starting a workflow, so no build runs twice.")
        if self.rotations:
            text += (f" This session was started with model {self.args.model}, effort {self.args.effort}"
                     + (", ultracode on." if ultracode else "."))
        records = compact_restore.unread_records(self.home, self.role)
        if records:          # no quote or command-shell operator character: this is a command-line argument
            text += (" One thing comes before the resume file, whatever is said above: a window was closed without its own rotation. The "
                     f"record of it is {', '.join(self.rel(p) for p in records)}. Read each record before the resume file. Carry what is "
                     "missing into the resume file, and read git status and the diff of each worktree the record lists. Then dispatch, and tell the "
                     "operator in one line.")
        proc = self.ops.launch(build_command(self.claude, self.args, sid, text, self.name, bool(self.remote_control)), self.session_env())
        self.live = proc
        return proc, sid

    def idle(self, proc, sid: str) -> bool:
        """Wait until the session's log has been still `QUIET_SECONDS` (its turn is over): a reply is never cut. There is no cap: a session
        in a long turn is waited for. -> False when the session exited meanwhile."""
        while proc.poll() is None:
            log = self.transcript(self.current(sid))
            if wait_quiet(log, self.ops) and not mid_turn(log, self.ops):
                return True
        return False

    def current(self, sid: str) -> str:
        """The window's session now: the one the hooks recorded (`/clear` moves it), else the one this driver launched."""
        return compact_restore.current_session(self.home, self.role) or sid

    def rel(self, path: Path) -> str:
        """`path` as the session, started in the repo root, reads it."""
        try:
            return Path(path).relative_to(self.root).as_posix()
        except ValueError:
            return Path(path).as_posix()

    def close(self, proc, sid: str, why: str, proven: bool = False) -> dict:
        """Close the session. `proven` (a rotation): it is killed only when its turn is proved over (`proof`); see `close_session`."""
        log = self.transcript(self.current(sid))
        info = close_session(proc, self.ops, transcript=log, may_kill=self.proof(log) if proven else None)
        if info.get("left"):
            self.log("note", f"close ({why}): {info['method']}")
            return info
        return self.closed_log(why, info)

    def proof(self, log: Path):
        """What allows a rotation's kill, fixed before `/exit` is typed: the window's session is on record, its log shows the turn over,
        the turn stamp that stands now still stands (a submitted prompt removes it before the log has its row) and nothing has put that
        session in doubt (`UNSURE`, looked at when the kill is due)."""
        current = compact_restore.current_session(self.home, self.role)
        if not current:
            return lambda: False        # which log is the window's is not known: nothing proves a turn over
        path = compact_restore.managed_file(self.home, "TURN", self.role)
        before = read_record(path)
        stamped = before is not None and before.get("session") == current
        unsure = compact_restore.managed_file(self.home, "UNSURE", self.role)
        return lambda: stamped and not unsure.exists() and read_record(path) == before and turn_over(log)

    def closed_log(self, why: str, info: dict) -> dict:
        left = info["survivors"]
        self.log("error" if left else "note", f"closed ({why}) by {info['method']} in {info['seconds']} s. "
                 + (f"{len(left)} process(es) survived: {', '.join(map(str, left))}" if left else "no process left"))
        return info

    # -------------------------------------------------------------------------------- a rotation's close, and the forced close
    def reset_close(self) -> None:
        """What is remembered of the session's close: cleared at every launch (one card per rotation)."""
        self.closing = None          # an `/exit` typed and not yet taken
        self.free_since = None       # the first check that found nothing holding, since the last one that did
        self.next_check = 0.0        # git and the transcript are not read again before this
        self.carded, self.noted = False, ""
        self.open_call, self.next_look = False, 0.0      # the log's last look for an open tool call

    def rotate_close(self, proc, sid: str, why: str, reason: str, cut: "dict | None" = None) -> "tuple | None":
        """Close for a rotation, never over a running turn -> (info, reason) once the session is gone, else None. An `/exit` that is
        typed and not yet taken is remembered, so that the exit it brings is this rotation. `cut`: a forced close's facts, as its
        record was written from them."""
        at = self.ops.now()
        # with no session on record no turn stamp is written: the log's turn-end rows past this byte tell whether the `/exit` ran
        since = None if compact_restore.current_session(self.home, self.role) else log_size(self.transcript(sid))
        info = self.close(proc, sid, why, proven=True)
        if not info.get("left"):
            self.late_record(cut, reason)
            return info, reason
        if info["typed"]:
            self.closing = {"at": at, "reason": reason, "why": why, "tree": info["tree"], "newer": None, "cut": cut, "since": since}
        return None

    def late_record(self, cut: "dict | None", reason: str) -> None:
        """A session gone after a forced close: when something ran in it after its record was written (the turn stamp is another, or
        gone), that turn is in no record and the next launch drops the typed prompts: a second record, before it."""
        if cut is None:
            return
        stamp = read_record(compact_restore.managed_file(self.home, "TURN", self.role))
        if stamp == cut["stamp"]:
            return
        mine = stamp if stamp and stamp.get("session") == cut["session"] else None
        try:
            record, _read = self.write_record({**cut, "stamp": mine}, reason, late=True)
            self.log("note", f"something ran after the record of the forced close: a second record {record}")
        except Exception as e:  # noqa: BLE001 -- the session is gone: the relaunch goes on, and the first record stands
            why = f"a turn ran after the record of the forced close and no second record could be written ({type(e).__name__}: {e})"
            self.log("error", why)
            self.card_once(why)

    def after_exit(self, proc, sid: str) -> "tuple | None":
        """A session left running after its `/exit` -> (info, reason) once it is gone. When a newer turn has ended and the session
        still runs UNTYPED_WAIT_SECONDS later, with that turn end still standing, that `/exit` never ran (it joined half-typed
        text): the close is dropped. A newer turn end is a newer turn stamp, or, with no session on record, more turn-end rows in
        the log."""
        c = self.closing
        if proc.poll() is not None:
            self.closing = None
            info = close_session(proc, self.ops)
            left, ended = sweep(*c["tree"], self.ops)
            info["survivors"].update(left)
            info["method"] = f"graceful-/exit, after its turn{f'; ended {ended_text(ended)}' if ended else ''}"
            self.late_record(c["cut"], c["reason"])
            return self.closed_log(c["why"], info), c["reason"]
        now = self.ops.now()
        if c["since"] is None:
            stamp = read_record(compact_restore.managed_file(self.home, "TURN", self.role))
            ended_at = stamp.get("at") if stamp and stamp.get("session") == self.current(sid) else None
            if not isinstance(ended_at, (int, float)) or ended_at <= c["at"]:
                ended_at = None
        else:
            log = self.transcript(sid)
            ended_at = (turn_ends(log, c["since"]) if turn_over(log) else 0) or None      # the count of turn ends since, not a time
        if ended_at is None:
            c["newer"] = None                        # no newer turn end stands: a prompt is under way, or none has come
            if now - c["at"] >= CLOSE_IDLE_SECONDS and self.silent_for(sid) >= CLOSE_IDLE_SECONDS and not self.in_tool_call(sid):
                self.card_once("the /exit typed to close it has not been taken")
        elif c["newer"] is None or c["newer"][0] != ended_at:
            c["newer"] = (ended_at, now)
        elif now - c["newer"][1] >= UNTYPED_WAIT_SECONDS:
            self.closing = None
            self.log("note", "the /exit never ran (a turn ended after it and the session still runs): the close is dropped")
        return None

    def silent_for(self, sid: str) -> float:
        """How long the session's log has not been written (the pending record's age when there is no log)."""
        changed = self.ops.mtime(self.transcript(self.current(sid)))
        if changed is None:
            changed = self.ops.mtime(self.pending_file)
        return 0.0 if changed is None else self.ops.now() - changed

    def in_tool_call(self, sid: str) -> bool:
        """`tool_open` of the session's log, read at most every CLOSE_CHECK_SECONDS: a call that runs long writes nothing, and the
        window is working, not idle."""
        now = self.ops.now()
        if now >= self.next_look:
            self.next_look, self.open_call = now + CLOSE_CHECK_SECONDS, tool_open(self.transcript(self.current(sid)))
        return self.open_call

    def card_once(self, reason: str) -> None:
        """One board card per rotation for a due window that stays open for a reason that is not a hold."""
        if self.carded:
            return
        self.carded = True
        self.log("note", f"not rotated: {reason}. One board card")
        self.gate.card(f"{self.role} window not rotated",
                       f"A rotation of the {self.role} window is due and the driver does not close it: {plain_line(reason)[:400]}. The window "
                       "stays open. It closes at a later turn end once this is resolved, or exit the session and start the driver again.")

    def note_once(self, kind: str, msg: str) -> None:
        if msg != self.noted:
            self.noted = msg
            self.log(kind, msg)

    def forced(self, proc, sid: str) -> "tuple | None":
        """The close of a due window that wrote no ROTATE (references/managed.md) -> (info, reason) once it is closed, else None. A
        fault anywhere in it leaves the window open and the driver running."""
        try:
            verdict, reason, facts = self.forced_check(proc, sid)
            if verdict == "doubt":
                self.note_once("note", f"no forced close: {reason}")
                if self.silent_for(sid) >= CLOSE_IDLE_SECONDS and not self.in_tool_call(sid):
                    self.card_once(reason)
            if verdict != "close":
                return None
            return self.forced_close(proc, sid, reason, facts)
        except Exception as e:  # noqa: BLE001 -- the window stays
            why = f"the forced close failed ({type(e).__name__}: {e})"
            self.note_once("error", f"{why}. The window stays open")
            self.card_once(why)
            return None

    def forced_check(self, proc, sid: str) -> tuple:
        """The forced close's checklist. Every line can say no; anything unread, missing or in doubt leaves the window open.
        -> (verdict, reason, facts): `close` (all of it holds), `doubt` (a source did not answer, or a proof is missing), `hold`
        (something holds), `wait` (only time is missing), "" (no rotation is due, or not read again yet)."""
        if not self.pending_file.exists():
            return "", "", None
        now = self.ops.now()
        if self.gate.held_until(now):                                                     # the operator's typed hold
            self.free_since = None
            return "hold", "the operator's hold", None
        # 1. the due record is the current session's, or names none
        current = compact_restore.current_session(self.home, self.role)
        if not current:
            return "doubt", "no session is on record for this window (did the prompt hook run?)", None
        if compact_restore.managed_file(self.home, "UNSURE", self.role).exists():
            return "doubt", "another session could not be told from a run inside the window, so the window's session is not known. /clear in the window settles it", None
        rec = read_record(self.pending_file)
        if rec is None:
            return "doubt", "the pending rotation cannot be read", None
        if rec.get("session") not in (None, current):
            return "", "", None                                                           # a leftover of an earlier session
        # 2. the turn is over, by positive proof
        stamp = read_record(compact_restore.managed_file(self.home, "TURN", self.role))
        if stamp is None or stamp.get("session") != current or not isinstance(stamp.get("at"), (int, float)):
            return "doubt", "no turn end is on record (a turn that has not ended, an interrupt or an API error)", None
        log = self.transcript(current)
        if mid_turn(log, self.ops) or now < self.next_check:            # the holds are looked at before the stamp is old enough
            return "", "", None
        self.next_check = now + CLOSE_CHECK_SECONDS
        if not turn_over(log):
            return "doubt", "the session's log does not show that its last turn ended", None
        # 4. nothing holds now, and every source answers
        tasks = stamp.get("tasks")
        if not isinstance(tasks, list):
            return "doubt", "the client sent no list of running tasks at the last turn end", None
        why, text = self.gate.holding(tasks, now, rows=False)
        if not why:
            rot = compact_restore.rotation()
            if rot.is_unlisted(self.gate.builder_work(rot, self.home)):
                return "doubt", "the worktree list cannot be read, so uncommitted work cannot be ruled out", None
            text = self.landing(proc, now)
        if why or text:
            self.free_since = None
            return "hold", text, None
        self.free_since = now if self.free_since is None else self.free_since
        # 3. asked three times at a turn end that held nothing, or silent for 30 minutes since it ended and since its holds did
        asked = compact_restore.counted_asks(rec, current)
        if now - stamp["at"] < CLOSE_STAMP_SECONDS:
            return "wait", "", None
        if stamp.get("holding") is False and asked >= compact_restore.MANAGED_ASK_MAX:
            reason = f"asked {asked} times and no ROTATE"
        elif now - max(stamp["at"], self.free_since) >= CLOSE_IDLE_SECONDS:
            reason = f"{CLOSE_IDLE_SECONDS / 60:g} idle minutes after the turn end and the last hold"
        else:
            return "wait", "", None
        # 5. a relaunch is allowed
        if len([t for t in self.rotated_at if now - t < 86400]) + 1 > self.args.max_rotations:
            return "doubt", f"--max-rotations {self.args.max_rotations} within 24 hours is reached, so nothing would be relaunched", None
        bad = self.rotation_problems() if self.rotation_problems else []
        if bad:
            return "doubt", "a relaunch would be refused: " + "; ".join(plain_line(b) for b in bad), None
        return "close", reason, {"session": current, "log": log, "stamp": stamp}

    def landing(self, proc, now: float) -> str:
        """Why a landing holds the forced close, "" when none does: a live merge lock whose holder is this session or a descendant of
        it, for LANDING_HOLD_SECONDS from the lock's `since`. A lock that cannot be read raises."""
        wt = compact_restore.rotation()._worktree()
        rec, state = wt._read_lock(wt.lock_path(wt.main_home(self.root, self.home)))
        if state == "free":
            return ""
        if state != "held":
            raise RuntimeError("the merge lock cannot be read")
        if not compact_restore.record_alive(rec):
            return ""
        if rec["pid"] != proc.pid:
            table = self.ops.table()
            if not table:
                raise RuntimeError("the process table cannot be read, so the merge lock's holder is unknown")
            if rec["pid"] not in compact_restore.real_descendants(proc.pid, table, created=getattr(self.ops, "created", process_created)):
                return ""
        try:
            since = calendar.timegm(time.strptime(str(rec.get("since")), "%Y-%m-%dT%H:%M:%SZ"))
        except ValueError:
            since = now                       # no readable start: it counts from now
        return "a landing holds it (the merge lock)" if now - since < LANDING_HOLD_SECONDS else ""

    def write_record(self, facts: dict, reason: str, late: bool = False) -> "tuple[Path, str]":
        """The record of a forced close, `managed/CUT-<role>-<UTC time>.md`: each source is read or this raises (never an empty list for
        a failed read), written whole to a new file and read back equal. `late`: the record of what ran after the first one; the session
        is gone, so a source that cannot be read is named as unread instead. -> (the file, whether the resume file was read back)."""
        stamp, when = facts["stamp"], time.gmtime(self.ops.now())

        def source(read_it, unread):
            try:
                return read_it()
            except Exception as e:  # noqa: BLE001
                if not late:
                    raise
                return unread(f"not read ({type(e).__name__}: {plain_line(e)})")

        def resume_state():
            state = self.gate.state
            if state.exists():
                state.read_bytes()
            digest, rec = self.gate.state_digest(), compact_restore._file_json(self.gate.readback)
            if digest is None:
                return "there is none"
            if rec.get("sha") != digest:
                return "NOT read back as it stands"
            return "skipped, not read back" if rec.get("waived") else "read back as it stands"

        def typed_lines():
            typed_file = compact_restore.managed_file(self.home, "TYPED", self.role)
            typed = json.loads(typed_file.read_text(encoding="utf-8-sig")) if typed_file.exists() else []
            if not isinstance(typed, list):
                raise ValueError(f"{typed_file.name} does not hold the list of typed prompts")
            lines = []
            for row in typed:
                lines += [f"- at {time.strftime('%H:%M:%S', time.gmtime(row['at']))} UTC", ""]
                lines += [f"      {line}" for line in str(row["text"]).splitlines()] + [""]
            return lines

        def running():
            if stamp is None:                # `late` only: no turn end of this session stands
                return ["- unknown: the last turn had not ended, so the tasks and wakes it started are not listed"]
            crons = stamp.get("crons")
            if not isinstance(crons, list):
                raise ValueError("the client sent no list of scheduled wakes at the last turn end")
            tasks = [f"- {t['kind']}: {plain_line(t.get('description') or t.get('id'))}"
                     + (f" | command: {CONTROL_RUN_RE.sub(' ', t.get('full') or t['command'])}" if t.get("command") else "")
                     for t in stamp["tasks"]]
            return (tasks or ["- no task"]) + ([f"- scheduled wake: {json.dumps(c)}" for c in crons] or ["- no scheduled wake"])

        read = source(resume_state, str)
        why = (f"Why: a turn ran after the record of the forced close ({reason}) was written and before the session left. This adds to "
               "that record." if late else
               f"Why: {reason}. The session wrote no ROTATE, so this stands in for what it did not write down.")
        out = [f"# Forced close of the {self.role} window, {time.strftime('%Y-%m-%d %H:%M:%S', when)} UTC", "", why,
               f"Resume file: {self.rel(self.gate.state)}, {read}.", f"Old session: {facts['session']}", f"Old transcript: {facts['log']}",
               "", "## What the operator typed (newest last)", ""]
        out += source(typed_lines, lambda note: [f"- {note}"])
        out += ["## Running or scheduled at the last turn end (ended by the close)", ""]
        out += source(running, lambda note: [f"- {note}"])
        out += ["", "## Open orders' worktrees", ""] + source(self.worktree_rows, lambda note: [f"- {note}"])
        data = ("\n".join(out) + "\n").encode("utf-8", errors="replace")
        folder, base = ensure_managed_dir(self.home), f"{compact_restore.RECORD_PREFIX}{self.role}-{time.strftime('%Y%m%dT%H%M%SZ', when)}"
        path, n = folder / f"{base}.md", 1
        while path.exists() or path.with_name(f"{path.stem}.read.md").exists():
            n += 1
            path = folder / f"{base}-{n}.md"
        with open(path, "xb") as fh:
            fh.write(data)
        if path.read_bytes() != data:
            raise OSError(f"{path.name} does not read back as written")
        return path, read

    def worktree_rows(self) -> list:
        """One line per open order's worktree: path, branch, uncommitted or not. A list that cannot be read raises."""
        rot = compact_restore.rotation()
        wt = rot._worktree()
        inv = wt.inventory(self.root, self.home)
        if not inv:
            if rot._unlisted(wt, self.root) is None:
                raise OSError("the worktree list cannot be read")
            return ["- none"]
        rows = [f"- {i['path']} (branch {i['branch']}): "
                + ("not read, the worktree is locked" if i["locked"] else
                   f"uncommitted changes, {i['dirty']} file(s)" if i["dirty"] else "nothing uncommitted")
                for i in inv["items"] if i["kind"] == "wo" and i["wo"] == "open" and i["path"]]
        return rows or ["- none"]

    def forced_close(self, proc, sid: str, reason: str, facts: dict) -> "tuple | None":
        """6. The record is written and read back; then the close, as for a ROTATE."""
        record, read = self.write_record(facts, reason)
        line = f"forced close: {reason}, resume file {read}, old transcript {facts['log']}, record {record}"
        if read_record(compact_restore.managed_file(self.home, "TURN", self.role)) != facts["stamp"]:
            self.log("note", f"a turn began while the record was written, nothing closed ({line})")
            return None
        self.log("note", line)
        self.say(f"forced close: {reason}")
        return self.rotate_close(proc, sid, "forced close", f"forced close ({reason})", cut=facts)

    def end(self, kind: str, msg: str, code: int) -> int:
        self.log(kind, msg)
        self.say(f"ended: {msg}. Log: {managed_dir(self.home) / f'log-{self.role}.jsonl'}")
        return code

    def end_session(self) -> None:
        """On every way out: a session still running has its process tree ended (a driver that leaves holds no session). Never raises."""
        proc, self.live = self.live, None
        try:
            if proc is not None and proc.poll() is None:
                ended = self.ops.kill_tree(proc.pid) or []
                self.log("error", "the driver left with its session still running: the session's process tree was ended"
                         + (f" ({ended_text(ended)})" if ended else ""))
        except Exception:
            pass

    def run(self) -> int:
        lock, why = take_lock(self.home, self.role, self.lock_info)
        if lock is None:
            self.say(f"{why}. Nothing was launched")
            return 2
        try:
            with exit_signals(self.prog):
                return self.loop()
        finally:
            self.end_session()
            release_lock(lock)

    def loop(self) -> int:
        a, proc = self.args, None
        try:
            proc, sid = self.launch()
            self.log("start", self.start_text(sid), sid)
            self.say(self.start_text(sid))
            while True:
                self.ops.sleep(POLL_SECONDS)
                if self.closing is not None:     # an `/exit` is typed and the session still runs its turn: its exit is this rotation
                    closed = self.after_exit(proc, sid)
                    if closed is None:
                        continue
                elif self.rotate_file.exists():
                    reason = read_first_line(self.rotate_file) or "no reason given"
                    if not self.idle(proc, sid):
                        return self.end("stop", "the session ended while a rotation was pending (the operator closed it)", 0)
                    if not self.rotate_file.exists():
                        continue                 # the turn-end hook refused it while the session finished its reply
                    why, text = self.gate.blocker(now=self.ops.now())
                    if why:                      # live subagents, or a checkpoint without a row for each: never closed over them
                        self.gate.refuse(why, text)
                        continue
                    closed = self.rotate_close(proc, sid, "ROTATE", reason)
                    if closed is None:
                        continue
                elif proc.poll() is not None:
                    code = proc.returncode - (1 << 32) if proc.returncode > 0x7FFFFFFF else proc.returncode
                    self.close(proc, sid, "exited")
                    if code == 0:
                        return self.end("stop", "the session ended (the operator closed it)", 0)
                    return self.end("error", f"the session exited with code {code}", 1)
                else:
                    closed = self.forced(proc, sid)
                    if closed is None:
                        continue
                info, reason = closed
                if info["survivors"]:
                    return self.end("error", "rotation stopped with processes left", 1)
                self.rotations += 1
                self.log("rotate", f"rotation {self.rotations}: {reason}", sid)
                now = self.ops.now()
                self.rotated_at = [t for t in self.rotated_at if now - t < 86400] + [now]
                if len(self.rotated_at) > a.max_rotations:
                    return self.end("stop", f"--max-rotations {a.max_rotations} within 24 hours reached. Run it again to resume from the checkpoint", 1)
                bad = self.rotation_problems() if self.rotation_problems else []
                if bad:
                    return self.end("error", "refused at a rotation: " + "; ".join(plain_line(b) for b in bad), 1)
                self.reread()
                self.keeper_note = self.keeper_at_rotation()
                proc, sid = self.launch()
                self.log("note", f"relaunched after rotation {self.rotations}: session {sid} {effective_text(self.args, self.sources)}", sid)
                self.say(f"rotation {self.rotations}: {plain_line(reason)[:100]}. Fresh session {sid} resumes from the checkpoint")
        except KeyboardInterrupt:
            if proc is not None:
                self.close(proc, self.sessions[-1], "Ctrl-C")
            return self.end("stop", "Ctrl-C in the terminal", 1)
        except Exception as e:                       # never leave a session running behind a driver that fell over
            if proc is not None:
                self.close(proc, self.sessions[-1], "driver error")
            return self.end("error", f"driver error {type(e).__name__}: {e}", 1)


# ------------------------------------------------------------------------------------------------ start and stop a managed window
# A managed driver starts in a new console (the driver's own `--window`) or is typed into a terminal the owner names by PID (a shell the
# owner already has open, e.g. an editor's integrated terminal): the board's Start and Stop buttons call this command line. The typing is
# `AttachConsole(pid)` then `console_send`, done by a helper process with no console of its own, so the caller's console (a terminal it
# was run from) is never detached.
SHELL_IMAGES = ("powershell", "pwsh", "cmd", "bash", "wsl")        # image names (no .exe) a terminal PID may be
CONSOLE_HOSTS = ("conhost", "openconsole")                         # a shell's children that are not programs it runs
START_TARGETS = ("console", "pid")
TARGETS_FILE = "start-targets.json"                                # `<home>/managed/`: {role: {target, pid, at}}, the last PID used per role
START_WAIT_SECONDS = 20.0
DETACHED_PROCESS = 0x00000008
# what the board and the command call a window -> (driver script, the lock's role, the assessor mode or None, flags the driver needs)
START_ROLES = {"side-assessor": ("gitos-assessor.py", "assessor", "side", ()),
               "assessor": ("gitos-assessor.py", "assessor", "assessment", ("--assessment",)),
               "orchestrator": ("gitos-orchestrator.py", "orchestrator", None, ()),
               "sprint": ("gitos-sprint.py", "sprint", None, ())}


def image_stem(name) -> str:
    """`PowerShell.EXE` -> `powershell`."""
    return os.path.splitext(str(name).strip().lower())[0]


def home_root(home: Path) -> Path:
    """The repo root of a gitos home (`.gitos` -> its parent; the legacy `outputs/debug` and `docs/agents` homes two levels up)."""
    home = Path(home).resolve()
    if (home.name == "debug" and home.parent.name == "outputs") or (home.name == "agents" and home.parent.name == "docs"):
        return home.parent.parent
    return home.parent


def process_owner(pid: int) -> str:
    """The owner of a process as a string that is equal for the same user (the SID on Windows, the uid elsewhere), "" when it cannot be read."""
    if sys.platform != "win32":
        try:
            return str(os.stat(f"/proc/{pid}").st_uid)
        except OSError:
            return ""
    from ctypes import wintypes
    k32, adv = _k32(), ctypes.WinDLL("advapi32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.LocalFree.argtypes = [ctypes.c_void_p]
    adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    adv.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    adv.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    proc = k32.OpenProcess(0x1000, False, pid)             # PROCESS_QUERY_LIMITED_INFORMATION
    if not proc:
        return ""
    token = wintypes.HANDLE()
    try:
        if not adv.OpenProcessToken(proc, 0x8, ctypes.byref(token)):       # TOKEN_QUERY
            return ""
        try:
            need = wintypes.DWORD(0)
            adv.GetTokenInformation(token, 1, None, 0, ctypes.byref(need))   # TokenUser: the size first
            buf = ctypes.create_string_buffer(max(need.value, 64))
            if not adv.GetTokenInformation(token, 1, buf, len(buf), ctypes.byref(need)):
                return ""
            out = ctypes.c_void_p()
            if not adv.ConvertSidToStringSidW(ctypes.c_void_p.from_buffer(buf).value, ctypes.byref(out)):
                return ""
            try:
                return ctypes.wstring_at(out.value)
            finally:
                k32.LocalFree(out)
        finally:
            k32.CloseHandle(token)
    finally:
        k32.CloseHandle(proc)


class Procs:
    """The process facts a terminal PID is judged by; a test replaces them."""

    def table(self) -> dict:
        return process_table()

    def alive(self, pid) -> bool:
        return pid_alive(pid)

    def owner(self, pid) -> str:
        return process_owner(pid)

    def own(self) -> str:
        return process_owner(os.getpid())


class RealConsole:
    """Types into another process's console. The work is done by `python gitos_supervisor.py _console PID STEPS` started with no console
    (DETACHED_PROCESS), so `AttachConsole` can never take this process's own console away. Each call -> "" when it worked, else why not."""

    def run(self, pid: int, steps: list) -> str:
        cmd = [sys.executable, str(Path(__file__).resolve()), "_console", str(pid), json.dumps(steps)]
        try:
            got = subprocess.run(cmd, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL,
                                 creationflags=DETACHED_PROCESS if sys.platform == "win32" else 0)
        except (OSError, subprocess.SubprocessError) as e:
            return f"the console helper could not run ({e.__class__.__name__})"
        if got.returncode == 0:
            return ""
        return plain_line(got.stdout or got.stderr)[:200] or f"the console helper failed (exit {got.returncode})"

    def probe(self, pid: int) -> str:
        return self.run(pid, [])

    def send(self, pid: int, steps: list) -> str:
        return self.run(pid, steps)


def console_helper_main(argv: list) -> int:
    """`_console PID STEPS_JSON`: attach to the console of PID (no console of our own first), type each `[text, enter]` step with a short gap,
    detach. No steps: only the attach (the probe). Windows only. Exit 0 done, 1 not (one line)."""
    if sys.platform != "win32":
        print("typing into another console works on Windows only")
        return 1
    try:
        pid, steps = int(argv[0]), json.loads(argv[1])
    except (IndexError, ValueError):
        print("usage: _console PID STEPS_JSON")
        return 1
    k32 = _k32()
    k32.FreeConsole()
    if not k32.AttachConsole(pid):
        print(f"cannot attach to the console of pid {pid} (error {ctypes.get_last_error()}): it has no console, or belongs to another session")
        return 1
    try:
        for i, (text, enter) in enumerate(steps):
            if i:
                time.sleep(KEY_GAP_SECONDS)
            console_send(str(text), bool(enter))
    except OSError as e:
        print(plain_line(e)[:200])
        return 1
    finally:
        k32.FreeConsole()
    return 0


def pid_target_problem(pid, procs: "Procs | None" = None, console=None, idle: bool = False) -> str:
    """Why `pid` may not be a terminal a driver is typed into, one sentence, "" when it may: it is a running process, its image is one of
    `SHELL_IMAGES`, the current user owns it, it has a console (`console.probe`, when given) and, with `idle`, it runs no program
    (a start command typed now would go to that program)."""
    procs = procs or Procs()
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return f"{pid!r} is not a process id"
    if pid == os.getpid():
        return "that is this process"
    if not procs.alive(pid):
        return f"pid {pid} is not a running process"
    table = procs.table()
    if pid not in table:
        return f"pid {pid} is not in the process table"
    image = table[pid][1]
    if image_stem(image) not in SHELL_IMAGES:
        return f"pid {pid} is {plain_line(image)[:40]}, not a shell ({', '.join(SHELL_IMAGES)})"
    mine, theirs = procs.own(), procs.owner(pid)
    if not theirs or theirs != mine:
        return f"pid {pid} is not owned by the current user" if theirs else f"the owner of pid {pid} cannot be read"
    if console is not None:
        why = console.probe(pid)
        if why:
            return f"pid {pid} has no console to type into ({why})"
    if idle:
        busy = {p: n for p, n in descendants(pid, table).items() if image_stem(n) not in CONSOLE_HOSTS}
        if busy:
            return (f"the shell in pid {pid} is busy (it runs {', '.join(sorted({plain_line(n)[:30] for n in busy.values()}))}): "
                    "a command typed now would go to that program")
    return ""


def typed_start_command(stem: str, argv: list) -> str:
    """The line typed into a shell (`stem`: powershell, pwsh, cmd, bash or wsl) to run `argv`, quoted for that shell. ValueError when an
    argument cannot be typed safely (a control character, or a quote or operator character for cmd)."""
    for a in argv:
        if any(ord(c) < 32 or ord(c) == 127 for c in a):
            raise ValueError("an argument holds a control character")
        if stem == "cmd" and any(c in a for c in '"%^&|<>'):
            raise ValueError(f"{plain_line(a)[:40]!r} holds a character cmd would read as an operator")
    if stem in ("powershell", "pwsh"):
        return "& " + " ".join(ps_quote(a) for a in argv)
    if stem == "cmd":
        return " ".join(f'"{a}"' for a in argv)
    out = []
    for i, a in enumerate(argv):
        if re.match(r"[A-Za-z]:[\\/]", a):
            a = a.replace("\\", "/")
            if stem == "wsl":
                a = f"/mnt/{a[0].lower()}{a[2:]}"
        if stem == "wsl" and i == 0:
            a = "python3"
        out.append("'" + a.replace("'", "'\\''") + "'")
    return " ".join(out)


def targets_path(home: Path) -> Path:
    return managed_dir(home) / TARGETS_FILE


def read_targets(home: Path) -> dict:
    """`{role: {target, pid, at}}`: the last start target and terminal PID used for each role ({} when none was recorded or the file is unreadable)."""
    try:
        doc = load_json(targets_path(home))
    except (OSError, ValueError):
        return {}
    return {r: v for r, v in doc.items() if r in START_ROLES and isinstance(v, dict)} if isinstance(doc, dict) else {}


def note_target(home: Path, role: str, target: str, pid: "int | None") -> None:
    """Record how `role` was last started. The PID is the last terminal PID used: a console start keeps the earlier one."""
    path = targets_path(home)
    try:
        ensure_managed_dir(home)
        with file_guard(path):
            rows = read_targets(home)
            kept = rows.get(role, {}).get("pid")
            rows[role] = {"target": target, "pid": pid if pid is not None else kept, "at": utc_stamp()}
            write_whole(path, (json.dumps(rows, indent=2) + "\n").encode("utf-8"), ".targets-")
    except OSError:
        pass


def run_capture(cmd: list, cwd: Path) -> "tuple[int, str]":
    """Run a driver's launcher, wait for it -> (exit code, its output as one line)."""
    try:
        got = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=90, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        return 1, f"the driver could not be run ({e.__class__.__name__})"
    return got.returncode, plain_line(f"{got.stdout} {got.stderr}")[:600]


def wait_window(home: Path, lock_role: str, want_alive: bool, seconds: float, sleep, clock) -> "dict | None":
    """Poll the managed window's lock for up to `seconds`. -> its record once it is alive (`want_alive`), or {} once it is gone, else None."""
    end = clock() + seconds
    while True:
        rec = compact_restore.window_running(home, lock_role)
        if want_alive and rec is not None:
            return rec
        if not want_alive and rec is None:
            return {}
        if clock() >= end:
            return None
        sleep(1.0)


def _result(ok: bool, role: str, target: str, *problems: str, **more) -> "tuple[int, dict]":
    return (0 if ok else 1), {"ok": ok, "role": role, "target": target, "problems": [plain_line(p)[:400] for p in problems if p], **more}


def start_driver(home: Path, role: str, target: str = "console", pid: "int | None" = None, extra=(), *, repo: "Path | None" = None,
                 procs: "Procs | None" = None, console=None, runner=None, wait: float = START_WAIT_SECONDS, sleep=time.sleep,
                 clock=time.monotonic) -> "tuple[int, dict]":
    """Start the managed window `role` (`START_ROLES`) for `home`: in a new console (the driver's own `--window`, whose preflight refuses
    with its own sentences) or, with target `pid`, typed into the shell with that PID after `pid_target_problem` accepted it. The terminal
    PID used is recorded (`read_targets`) for the board to pre-fill. Then waits up to `wait` seconds for the window's lock. -> (exit code,
    payload): 0 the window runs (or `wait` is 0 and it was launched), 1 refused or not seen, 2 usage."""
    home = Path(home)
    spec = START_ROLES.get(role)
    if spec is None or target not in START_TARGETS or (target == "pid" and pid is None):
        why = (f"{plain_line(role)[:40]} is not a window ({', '.join(START_ROLES)})" if spec is None else
               f"{target} is not a start target ({', '.join(START_TARGETS)})" if target not in START_TARGETS else "--target pid needs --pid")
        return 2, {"ok": False, "role": role, "target": target, "problems": [why]}
    script_name, lock_role, _mode, flags = spec
    root = Path(repo) if repo else home_root(home)
    script = HERE / script_name
    why = lock_problem(home, lock_role)
    if why:
        return _result(False, role, target, why)
    if not script.is_file():
        return _result(False, role, target, f"{script_name} is not beside gitos_supervisor.py")
    if target == "console":
        code, text = (runner or run_capture)([sys.executable, str(script), str(root), "--window", *flags, *extra], root)
        if code != 0:
            return _result(False, role, target, text or f"{script_name} exited {code}")
        note_target(home, role, "console", None)
    else:
        procs, console = procs or Procs(), console or RealConsole()
        why = pid_target_problem(pid, procs, console, idle=True)
        if why:
            return _result(False, role, target, why)
        try:
            typed = typed_start_command(image_stem(procs.table()[pid][1]), [sys.executable, str(script), str(root), *flags, *extra])
        except ValueError as e:
            return _result(False, role, target, f"nothing was typed: {e}")
        why = console.send(pid, [[typed, False], ["", True]])
        if why:
            return _result(False, role, target, f"nothing was started: {why}")
        note_target(home, role, "pid", pid)
    if not wait:
        return _result(True, role, target, note="launched. Not waited for")
    rec = wait_window(home, lock_role, True, wait, sleep, clock)
    if rec is None:
        return _result(False, role, target, f"the {role} window was started but its lock did not appear within {wait:g} s: look at "
                       + ("the terminal, where the driver prints its refusal" if target == "pid" else "the new console window"))
    return _result(True, role, target, window={"pid": rec.get("pid"), "name": rec.get("name"), "mode": rec.get("mode")}, note="running")


def window_transcript(home: Path, root: Path, lock_role: str) -> "Path | None":
    """The log of the managed window's newest session (the last `session` in its driver log), or None."""
    try:
        lines = (managed_dir(home) / f"log-{lock_role}.jsonl").read_text(encoding="utf-8").splitlines()[-200:]
    except OSError:
        return None
    for line in reversed(lines):
        try:
            sid = json.loads(line).get("session")
        except (ValueError, AttributeError):
            continue
        if isinstance(sid, str) and sid:
            return project_log_dir(root, os.environ) / f"{sid}.jsonl"
    return None


def stop_driver(home: Path, role: str, target: "str | None" = None, pid: "int | None" = None, *, repo: "Path | None" = None, force: bool = False,
                procs: "Procs | None" = None, console=None, kill=None, wait: float = START_WAIT_SECONDS, sleep=time.sleep, clock=time.monotonic,
                mtime=None, now=time.time) -> "tuple[int, dict]":
    """End the managed window `role`. A window started into a terminal (the recorded target, or `target`) gets `/exit` typed into that
    shell, which closes the session and so the driver, as the operator exiting would; a window in its own console, a terminal that is no
    longer usable or that does not hold the driver, and `force`, end the driver's process tree (what a close does to a session that is mid
    turn). A typed `/exit` is refused while the session's log is moving (a key typed then may land in a dialog): repeat in a moment, or
    `force`. Waits up to `wait` seconds for the lock to go. -> (exit code, payload): 0 stopped, 1 refused or still running, 2 usage."""
    home = Path(home)
    spec = START_ROLES.get(role)
    if spec is None or (target is not None and target not in START_TARGETS):
        return 2, {"ok": False, "role": role, "target": target, "problems": [f"{plain_line(role)[:40]} is not a window ({', '.join(START_ROLES)})"]}
    _script, lock_role, mode, _flags = spec
    lock = compact_restore.window_running(home, lock_role)
    if lock is None:
        return _result(False, role, target or "", f"no managed {lock_role} window is running for this home")
    running_mode = lock.get("mode") or ("assessment" if lock_role == "assessor" else None)
    if mode is not None and running_mode != mode:
        return _result(False, role, target or "", f"the running {lock_role} is in {running_mode} mode: stop it as "
                       f"`{'side-assessor' if running_mode == 'side' else 'assessor'}`")
    recorded = read_targets(home).get(role, {})
    chosen = target or recorded.get("target") or "console"
    shell = pid if pid is not None else recorded.get("pid")
    procs, console = procs or Procs(), console or RealConsole()
    how, notes = "kill", []
    if chosen == "pid" and not force:
        why = pid_target_problem(shell, procs, console)
        if why:
            notes.append(f"the recorded terminal cannot be used ({why}): the driver's process tree is ended instead")
        elif lock.get("pid") not in descendants(shell, procs.table()):
            notes.append(f"the {role} driver (pid {lock.get('pid')}) does not run in pid {shell}: its process tree is ended instead")
        else:
            log = window_transcript(home, Path(repo) if repo else home_root(home), lock_role)
            try:
                moving = log is not None and now() - (mtime or (lambda p: p.stat().st_mtime))(log) < QUIET_SECONDS
            except OSError:
                moving = False
            if moving:
                return _result(False, role, chosen, f"the {role} session is mid-turn (its log is moving): `/exit` typed now may land in a dialog. "
                               "Stop it again in a moment, or force it")
            why = console.send(shell, [["/exit", False], ["", True]])
            if why:
                return _result(False, role, chosen, f"nothing was typed: {why}")
            how = "exit-typed"
    if how == "kill":
        if kill:
            kill(int(lock["pid"]))
        else:                                                   # the lock's own start time: the number must still be that driver's
            ended = kill_tree(int(lock["pid"]), int(lock["start"]) if str(lock.get("start") or "").isdigit() else None)
            if ended:
                managed_log(home, lock_role, "stop", f"ended the {role} window's process tree: {ended_text(ended)}")
    gone = wait_window(home, lock_role, False, wait, sleep, clock)
    path = compact_restore.managed_file(home, "LOCK", lock_role)
    holder = lock_record(path)
    if holder is not None and not record_alive(holder):
        remove_file(path)
    if gone is None:
        return _result(False, role, chosen, *notes, f"the {role} window is still running {wait:g} s after it was told to end")
    managed_log(home, lock_role, "stop", f"ended on request ({how}): pid {lock.get('pid')}")
    return _result(True, role, chosen, how=how, note="; ".join(notes) or how)


def ping_driver(home: Path, role: str, *, repo: "Path | None" = None, now=time.time, mtime=None) -> "tuple[int, dict]":
    """A liveness check of the managed window `role`, the most a script can do (it cannot message a session): the lock holds a live pid, plus
    the session's name, the mode and how many seconds ago the session's log last changed. -> (exit code, payload): 0 live, 1 not running."""
    home = Path(home)
    spec = START_ROLES.get(role)
    if spec is None or role == "sprint":
        return 2, {"ok": False, "role": role, "problems": [f"{plain_line(role)[:40]} is not a window ({', '.join(r for r in START_ROLES if r != 'sprint')})"]}
    _script, lock_role, mode, _flags = spec
    lock = compact_restore.window_running(home, lock_role)
    if lock is None:
        return 1, {"ok": False, "role": role, "problems": [f"no managed {lock_role} window is running for this home"], "note": ""}
    running_mode = lock.get("mode") or ("assessment" if lock_role == "assessor" else None)
    if mode is not None and running_mode != mode:
        return 1, {"ok": False, "role": role, "problems": [f"the running {lock_role} is in {running_mode} mode, not {mode}"], "note": ""}
    age = None
    try:
        log = window_transcript(home, Path(repo) if repo else home_root(home), lock_role)
        if log is not None:
            age = max(0, int(now() - (mtime or (lambda p: p.stat().st_mtime))(log)))
    except OSError:
        pass
    note = (f"alive: pid {lock.get('pid')}, session {lock.get('name') or 'unnamed'}, mode {running_mode or 'none'}, "
            + (f"its log last changed {age} s ago" if age is not None else "no session log was found"))
    return 0, {"ok": True, "role": role, "problems": [], "note": note, "pid": lock.get("pid"), "name": lock.get("name"), "mode": running_mode,
               "log_age_s": age}


def managed_main(argv: list) -> int:
    """`gitos_supervisor.py start ROLE --home H [--target console|pid] [--pid N] [--wait S] [--json] [-- DRIVER ARGS]`, `stop ROLE --home H
    [--target console|pid] [--pid N] [--force] [--wait S] [--json]` and `ping ROLE --home H [--json]` (a liveness check from the lock: pid, session name, mode, seconds since its log changed; exit 0 live, 1 not running) and `targets --home H`: what the board's buttons run.
    ROLE is `side-assessor`, `assessor` (the whole-direction assessment) or `orchestrator`. Exit 0 done, 1 refused or not seen (every sentence
    printed), 2 usage. `targets` prints `{role: {target, pid, at}}`, the last terminal PID per role."""
    ap = argparse.ArgumentParser(prog="gitos_supervisor.py", description=managed_main.__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="verb", required=True)
    for verb in ("start", "stop", "ping", "targets"):
        p = sub.add_parser(verb)
        if verb != "targets":
            p.add_argument("role", choices=tuple(START_ROLES))
            p.add_argument("--target", choices=START_TARGETS, default=None if verb == "stop" else "console")
            p.add_argument("--pid", type=int, default=None, help="the terminal's PID (a shell you own)")
            p.add_argument("--wait", type=float, default=START_WAIT_SECONDS, metavar="SECONDS")
            p.add_argument("--repo", default=None)
        p.add_argument("--home", required=True)
        p.add_argument("--json", action="store_true")
        if verb == "stop":
            p.add_argument("--force", action="store_true", help="end the driver's process tree instead of typing /exit")
        if verb == "start":
            p.add_argument("extra", nargs="*", help="after --: options passed to the driver")
    a = ap.parse_args(argv)
    home = Path(a.home)
    if not home.is_dir():
        ap.error(f"--home {a.home} is not a folder")
    if a.verb == "targets":
        code, payload = 0, {"targets": read_targets(home)}
    elif a.verb == "ping":
        code, payload = ping_driver(home, a.role, repo=Path(a.repo) if a.repo else None)
    elif a.verb == "start":
        code, payload = start_driver(home, a.role, a.target, a.pid, a.extra, repo=Path(a.repo) if a.repo else None, wait=a.wait)
    else:
        code, payload = stop_driver(home, a.role, a.target, a.pid, repo=Path(a.repo) if a.repo else None, force=a.force, wait=a.wait)
    if a.json:
        print(json.dumps(payload))
    elif a.verb == "targets":
        for r, v in payload["targets"].items():
            print(f"{r}: {v.get('target')} pid {v.get('pid')} at {v.get('at')}")
    else:
        for line in payload.get("problems", []):
            print(line)
        if payload.get("ok"):
            print(payload.get("note") or payload.get("how") or "done")
    return code


if __name__ == "__main__":
    if sys.argv[1:2] == ["defaults"]:
        sys.exit(defaults_main(sys.argv[2:]))
    if sys.argv[1:2] in (["start"], ["stop"], ["ping"], ["targets"]):
        sys.exit(managed_main(sys.argv[1:]))
    if sys.argv[1:2] == ["_console"]:
        sys.exit(console_helper_main(sys.argv[2:]))
    print("gitos_supervisor.py is the core of the sprint and managed-window drivers. Its commands are `defaults`, `start`, `stop`, `ping` and `targets`",
          file=sys.stderr)
    sys.exit(2)
