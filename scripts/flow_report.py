#!/usr/bin/env python3
"""flow_report.py - a repo's own gate and land facts, from one read-only command it declares. Standard library only.

`load(home_path)` is the whole interface. The declaration is `<home>/flow-report.json` as the main branch has it (never the
working tree); the command is an argv list run with no shell in the main checkout, with a timeout and an output cap, at most
once per cache period. Its text is cleaned and length-capped. The engine records nothing in the repo: the cache sits under
git's own directory. `load` never raises. The contract is `references/flow-report.md`.

    flow_report.py HOME        print what load() returns, as JSON
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from importlib import util as importlib_util
from pathlib import Path

DECL_FILE = "flow-report.json"
SCHEMA = "gitos.flow-report.v1"
CACHE_DIR = "gitos-flow-report"                       # under git's common directory: never tracked, shared by the worktrees
TIMEOUT_DEFAULT_S, TIMEOUT_MAX_S = 30, 120
CACHE_DEFAULT_S, CACHE_MIN_S, CACHE_MAX_S = 60, 10, 3600
MAX_BYTES = 1024 * 1024                               # of the command's standard output
MAX_PARTS, MAX_LANDS, MAX_ORDERS, MAX_WITH, MAX_REDS = 500, 2000, 500, 20, 50
WHY_CAP = 300
STDERR_GRACE_S = 0.5                                  # after the command has exited and its output is read
FUTURE_SLACK_S = 5                                    # a lock dated further ahead than this is a leftover
_WHEN = re.compile(r"(\d{4})-(\d\d)-(\d\d)(?:[T ](\d\d):(\d\d)(?::(\d\d)(?:\.(\d+))?)?(Z|[+-]\d\d:?\d\d)?)?", re.ASCII)
PART_STATES = ("queued", "gating", "red", "gated", "gate-again", "conflict", "no-code", "not-gated")


def _sibling(modname: str, filename: str):
    mod = sys.modules.get(modname)
    if mod is None:
        spec = importlib_util.spec_from_file_location(modname, Path(__file__).resolve().with_name(filename))
        mod = importlib_util.module_from_spec(spec)
        sys.modules[modname] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            sys.modules.pop(modname, None)
            raise
    return mod


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _clean(value, cap: int = 200) -> str:
    """One printable, capped line from the command's text: control, format and surrogate characters dropped."""
    if not isinstance(value, str):
        return ""
    s = "".join(" " if unicodedata.category(ch) in ("Cc", "Cf", "Cs") else ch for ch in value[:cap * 4])
    return " ".join(s.split())[:cap]


def _when(value) -> "str | None":
    """A date or date-time in the one accepted form (the same on every Python), rewritten so that every Python reads it."""
    m = _WHEN.fullmatch(value) if isinstance(value, str) and len(value) <= 40 else None
    if not m:
        return None
    year, month, day, hour, minute, second, frac, zone = m.groups()
    try:
        tz = None
        if zone:
            off = timedelta() if zone == "Z" else timedelta(hours=int(zone[1:3]), minutes=int(zone[-2:]))
            if zone != "Z" and int(zone[-2:]) > 59:
                return None
            tz = timezone(-off if zone[0] == "-" else off)
        got = datetime(int(year), int(month), int(day), int(hour or 0), int(minute or 0), int(second or 0),
                       int((frac or "0")[:6].ljust(6, "0")), tz)
    except ValueError:
        return None
    return got.isoformat() if hour else got.date().isoformat()


def _result(state: str, why: str = "", at=None, parts=None, lands=None, main_check=None) -> dict:
    return {"state": state, "why": _clean(why, WHY_CAP), "at": at, "parts": parts or [], "lands": lands or [], "main_check": main_check}


class _Failed(Exception):
    pass


# ------------------------------------------------------------------------------ declaration
def _declaration(wt, home: Path):
    """-> (main checkout, {command, timeout_s, cache_s}, key) or None when the repo declares nothing."""
    top = wt.toplevel(home)
    if top is None:
        return None
    rel = wt._under(home, top)
    main = wt.main_checkout(top)
    if rel is None or main is None:
        return None
    mbranch = wt.default_branch(main)
    if not mbranch:
        return None
    path = DECL_FILE if rel == "." else f"{rel}/{DECL_FILE}"
    label = f"{mbranch}:{path}"
    rc, listed, _ = wt.git(main, "ls-tree", "--name-only", f"refs/heads/{mbranch}", "--", path)
    if rc != 0:
        raise _Failed(f"{label} could not be looked up")
    if not listed.strip():
        return None
    rc, text, _ = wt.git(main, "show", f"refs/heads/{mbranch}:{path}")
    if rc != 0:
        raise _Failed(f"{label} could not be read")
    try:
        data = json.loads(text.lstrip(chr(0xFEFF)))
    except (ValueError, RecursionError):
        raise _Failed(f"{label} is not valid JSON")
    cmd = data.get("command") if isinstance(data, dict) else None
    if not (isinstance(cmd, list) and cmd and all(isinstance(c, str) and c and "\0" not in c for c in cmd)):
        raise _Failed(f'{label} needs "command": a non-empty list of strings')
    decl = {"command": cmd}
    for field, default, low, high in (("timeout_s", TIMEOUT_DEFAULT_S, 1, TIMEOUT_MAX_S),
                                      ("cache_s", CACHE_DEFAULT_S, CACHE_MIN_S, CACHE_MAX_S)):
        v = data.get(field, default)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not v > 0:
            raise _Failed(f'{label}: "{field}" must be a positive number')
        decl[field] = min(max(v, low), high)
    return main, decl, path


# ------------------------------------------------------------------------------ the command
def _on_path(name: str) -> str:
    """A bare program name from the absolute entries of PATH only: never from the caller's current directory, which both
    `shutil.which` and Windows' own process start look in first."""
    win = sys.platform == "win32"
    ends = [""]
    if win:
        ends = [e for e in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(os.pathsep) if e]
        ends = [""] + ends if os.path.splitext(name)[1] else ends
    for entry in os.environ.get("PATH", "").split(os.pathsep):
        entry = entry.strip('"')
        if not os.path.isabs(entry) or (win and not os.path.splitdrive(entry)[0]):
            continue
        for end in ends:
            full = os.path.join(entry, name + end)
            if os.path.isfile(full) and (win or os.access(full, os.X_OK)):
                return full
    raise _Failed(f"cannot run {name!r}: not found on PATH")


def _run(wt, argv: list, cwd: Path, timeout: float) -> bytes:
    """The command's standard output, read up to MAX_BYTES. On a timeout or too much output the process tree is ended."""
    exe = argv[0]
    if ("/" in exe or os.sep in exe) and not os.path.isabs(exe):
        exe = str(cwd / exe)
    elif not os.path.isabs(exe):
        exe = _on_path(exe)
    if sys.platform == "win32" and exe.lower().rstrip(" .").endswith((".bat", ".cmd")):
        raise _Failed("a .bat or .cmd file runs through a shell: name the program itself")
    kw = {} if sys.platform == "win32" else {"start_new_session": True}
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        proc = subprocess.Popen([exe, *argv[1:]], cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, **kw)
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        raise _Failed(f"cannot run {argv[0]!r}: {e}")
    out, err, over = bytearray(), bytearray(), threading.Event()

    def read_out():
        for chunk in iter(lambda: proc.stdout.read1(65536), b""):
            out.extend(chunk)
            if len(out) > MAX_BYTES:
                over.set()
                return

    def read_err():
        for chunk in iter(lambda: proc.stderr.read1(65536), b""):
            err.extend(chunk)
            del err[:-2000]

    readers = [threading.Thread(target=f, daemon=True) for f in (read_out, read_err)]
    for t in readers:
        t.start()
    deadline = time.monotonic() + timeout
    clean = False
    try:
        while not over.is_set() and time.monotonic() < deadline and (proc.poll() is None or readers[0].is_alive()):
            time.sleep(0.02)
        late = proc.poll() is None or readers[0].is_alive()
        if not late and not over.is_set():
            readers[1].join(STDERR_GRACE_S)
        clean = not late and not over.is_set() and not readers[1].is_alive()
    finally:
        if not clean:                                 # timed out, too much output, a leftover child or an interrupted caller
            wt._kill_tree(proc)
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    for t, pipe in zip(readers, (proc.stdout, proc.stderr)):
        t.join(timeout=2)
        if not t.is_alive():                          # closing under a blocked read would block here too
            pipe.close()
    if over.is_set():
        raise _Failed(f"the output is over {MAX_BYTES} bytes")
    if late:
        raise _Failed(f"timed out after {timeout:g}s")
    if proc.returncode != 0:
        last = bytes(err).decode("utf-8", "replace").strip().splitlines()
        raise _Failed(f"the command exited {proc.returncode}" + (f": {_clean(last[-1])}" if last else ""))
    return bytes(out)


# ------------------------------------------------------------------------------- the output
def _why(notes: list) -> str:
    """The notes joined within the cap; the ones that do not fit are counted, never silently lost."""
    text = "; ".join(notes)
    if len(text) <= WHY_CAP:
        return text
    kept = []
    for note in notes:
        if len("; ".join(kept + [note])) > WHY_CAP - 20:
            break
        kept.append(note)
    return "; ".join(kept + [f"and {len(notes) - len(kept)} more"])


def _rows(value, cap: int, name: str, notes: list) -> list:
    if len(value) > cap:
        notes.append(f"{name} cut to {cap}")
    return value[:cap]


def _list(value, cap: int, name: str, notes: list) -> list:
    """An optional list: absent or null is empty; anything else that is not a list is said."""
    if value is None:
        return []
    if not isinstance(value, list):
        notes.append(f"{name} ignored: not a list")
        return []
    return _rows(value, cap, name, notes)


def _text(row: dict, field: str, cap: int, name: str, notes: list) -> str:
    value = row.get(field)
    if value is not None and not isinstance(value, str):
        notes.append(f"{field} of {name} ignored: not text")
    return _clean(value, cap)


def _date(value, name: str, notes: list) -> "str | None":
    got = _when(value)
    if got is None and value is not None:
        notes.append(f"{name} ignored: not a date")
    return got


def _orders(value, name: str, notes: list) -> list:
    found = []
    for o in _list(value, MAX_ORDERS, f"orders of {name}", notes):
        s = str(o) if isinstance(o, int) and not isinstance(o, bool) else o
        if not (isinstance(s, str) and re.fullmatch(r"[0-9]{1,3}", s)):
            notes.append(f"order of {name} ignored: {_clean(repr(o), 30)}")
        elif s.zfill(3) not in found:
            found.append(s.zfill(3))
    return found


def _parse(raw: bytes) -> dict:
    """The command's output as the contract's fields, nothing else carried over. `notes` lists what was ignored or cut."""
    try:
        data = json.loads(raw.decode("utf-8-sig", "replace"))
    except (ValueError, RecursionError):
        raise _Failed("the output is not one JSON value")
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise _Failed(f"the output is not schema {SCHEMA}")
    if not isinstance(data.get("parts"), list) or not isinstance(data.get("lands"), list):
        raise _Failed('the output needs "parts" and "lands" lists')
    parts, lands, notes = [], [], []
    for p in _rows(data["parts"], MAX_PARTS, "parts", notes):
        p = p if isinstance(p, dict) else {}
        branch, head, state = _clean(p.get("branch")), _clean(p.get("head"), 64), _clean(p.get("state"), 20)
        if not branch or not head or state not in PART_STATES:
            notes.append(f"part ignored: {branch or 'no branch'} ({'unknown state ' + repr(state) if branch and head else 'no branch or head'})")
            continue
        together = p.get("with", [])                  # a shortened or emptied list would read as "lands alone"
        names = [_clean(x) for x in together] if isinstance(together, list) and len(together) <= MAX_WITH else None
        if names is None or not all(names):
            notes.append(f'part ignored: {branch} ("with" is not a list of up to {MAX_WITH} branch names)')
            continue
        parts.append({"branch": branch, "head": head, "orders": _orders(p.get("orders"), branch, notes),
                      "key": _text(p, "key", 64, branch, notes), "state": state,
                      "since": _date(p.get("since"), f"since of {branch}", notes),
                      "detail": _text(p, "detail", 200, branch, notes), "with": names})
    for row in _rows(data["lands"], MAX_LANDS, "lands", notes):
        row = row if isinstance(row, dict) else {}
        at, branch, commit = _when(row.get("at")), _clean(row.get("branch")), _clean(row.get("commit"), 64)
        name = branch or commit or "no branch"
        if not at or not commit:
            notes.append(f"land ignored: {name} (no time or commit)")
            continue
        if not isinstance(row.get("no_code", False), bool):
            notes.append(f"no_code of {name} ignored: not true or false")
        lands.append({"at": at, "branch": branch, "commit": commit, "key": _text(row, "key", 64, name, notes),
                      "no_code": row.get("no_code") is True, "orders": _orders(row.get("orders"), name, notes)})
    check, mc = None, data.get("main_check")
    if mc is not None:
        mc = mc if isinstance(mc, dict) else {}
        status = _clean(mc.get("status"), 20)
        if status:
            reds = []
            for x in _list(mc.get("reds"), MAX_REDS, "reds", notes):
                if _clean(x, 100):
                    reds.append(_clean(x, 100))
                else:
                    notes.append(f"red ignored: {_clean(repr(x), 30)}")
            check = {"at": _date(mc.get("at"), "main check time", notes), "status": status, "reds": reds}
        else:
            notes.append("main check ignored: no status")
    at = _now_iso() if data.get("at") is None else _date(data["at"], "report time", notes)
    return dict(_result("ok", "", at, parts, lands, check), notes=notes)


# -------------------------------------------------------------------------------- the cache
def _cache_path(wt, main: Path, key: str) -> "Path | None":
    out = wt.git_ok(main, "rev-parse", "--git-common-dir")
    if not out or not out.strip():
        return None
    common = Path(out.strip())
    common = common if common.is_absolute() else main / common
    return common / CACHE_DIR / (hashlib.sha1(key.encode("utf-8")).hexdigest()[:16] + ".json")


def _read_cache(path, decl) -> "dict | None":
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
        return got if got["decl"] == decl and isinstance(got["result"], dict) else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _claim(lock: Path, stale_s: float) -> bool:
    """One run at a time: False while another process holds a fresh lock."""
    try:
        lock.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return True                                   # no lock can be made here: run without one
    for _ in range(5):
        try:
            os.close(os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return True
        except FileExistsError:
            try:
                if -FUTURE_SLACK_S <= time.time() - lock.stat().st_mtime < stale_s:
                    return False
                lock.unlink()
            except OSError:
                time.sleep(0.02)
        except PermissionError:                       # Windows: a lock being deleted by its holder
            time.sleep(0.02)
        except OSError:
            return True
    return False


def _fresh(path, decl: dict):
    """-> (the cached entry or None, whether it is within the cache period)."""
    got = _read_cache(path, decl) if path else None
    return got, bool(got) and 0 <= time.time() - got.get("ran", 0) < decl["cache_s"]


def _store(path: Path, entry: dict) -> None:
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(entry), encoding="utf-8")
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:                   # Windows: a reader has the old file open
                time.sleep(0.05)
    except OSError:
        pass
    try:
        tmp.unlink()
    except OSError:
        pass


def _cached(wt, main: Path, decl: dict, key: str) -> dict:
    """The last result while it is fresh, else one run of the command (a failure is cached like a success)."""
    path = _cache_path(wt, main, key)
    got, fresh = _fresh(path, decl)
    if fresh:
        return got["result"]
    lock = path.with_suffix(".lock") if path else None
    if lock and not _claim(lock, decl["timeout_s"] + 15):
        return got["result"] if got else _result("failed", "another run of the command has not finished yet", _now_iso())
    try:
        got, fresh = _fresh(path, decl)               # a run may have finished between the first read and the claim
        if fresh:
            return got["result"]
        try:
            result = _parse(_run(wt, decl["command"], main, decl["timeout_s"]))
        except _Failed as e:
            result = _result("failed", str(e), _now_iso())
        if path:
            _store(path, {"ran": time.time(), "decl": decl, "result": result})
        return result
    finally:
        if lock:
            try:
                lock.unlink()
            except OSError:
                pass


# -------------------------------------------------------------------------------- the orders
def _known_orders(wt, home: Path) -> set:
    found = set()
    for base in (home / "work-orders", home / "work-orders" / "resolved"):
        for entry in base.iterdir() if base.is_dir() else ():
            if entry.is_dir():
                m = wt.WO_DIR_RE.match(entry.name) if (entry / "order.md").is_file() else None
            else:
                m = wt.WO_FILE_RE.match(entry.name)
            if m:
                found.add(m.group(1))
    return found


def _drop_unknown(result: dict, known: set) -> dict:
    """`result` without the order numbers that name no order file in the home; `why` says which."""
    out = dict(result)
    notes = out.pop("notes", [])
    missing = sorted({o for row in result["parts"] + result["lands"] for o in row["orders"] if o not in known})
    if missing:
        for name in ("parts", "lands"):
            out[name] = [dict(row, orders=[o for o in row["orders"] if o in known]) for row in result[name]]
        notes = ["no such order, ignored: " + ", ".join(missing)] + notes
    if notes:
        out["why"] = _clean(_why(notes), WHY_CAP)
    return out


def load(home_path) -> dict:
    """-> {"state": "none|ok|failed", "why", "at", "parts", "lands", "main_check"}. "none": the repo declares no command."""
    try:
        wt = _sibling("_gitos_flow_worktree", "worktree.py")
        home = Path(home_path).resolve()
        if not home.is_dir():
            return _result("none")
        declared = _declaration(wt, home)
        if declared is None:
            return _result("none")
        main, decl, key = declared
        return _drop_unknown(_cached(wt, main, decl, key), _known_orders(wt, home))
    except _Failed as e:
        return _result("failed", str(e), _now_iso())
    except Exception as e:                            # the caller's page must still print
        return _result("failed", f"{type(e).__name__}: {e}", _now_iso())


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: flow_report.py HOME", file=sys.stderr)
        return 2
    print(json.dumps(load(args[0]), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
