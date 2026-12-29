"""A rotation waits for live subagents (WO-200) and running workflows: the signal, the holds, the deferral, the inventory and the plan.

SIGNAL. The client's own `Stop` payload carries `background_tasks`, the list of work still running when a turn ends: one
entry per background subagent (`type` "subagent", with `agent_type`, `description`, `id`) and per background shell (`type`
"shell", with the `command`), and one per running workflow (`type` "workflow", with `name` and `description`, no command; its own
agents are not listed). It was probed on the installed client (the evidence is in WO-200's notes): a subagent is listed
while it runs and gone from the next turn's payload once it handed back, and a shell the subagent started is listed apart. That
list, read at every turn end and kept as a snapshot, is the one signal this module uses: no extra hook event, no transcript
parsing. A payload with no `background_tasks` key (an older client) gives no signal: the checkpoint's subagent rows and the
workflows last seen then stand in for it (`compact_restore.RotationGate.holding`), and no inventory row is required by count.

FOUR KINDS. `subagent` holds a rotation up to a cap; a `workflow` holds it with no cap, since ending one loses its work (only
`rotate now` typed in the window cuts it); a `watcher` (a background shell) does not; a `run` (a background shell whose command is
the sprint driver or the local dispatcher) does not and is never restarted. All four are rows of the inventory the checkpoint
carries (`## Background inventory`), so the next window can re-dispatch, restart or follow them.

TWO MORE HOLDS, neither of them in that list. The operator's typed `hold rotation` (managed and plain windows) lasts HOLD_S from
the last time it was typed. Uncommitted work in an open order's worktree is read from git; in a managed window it holds until
`defer_max()` seconds after the last change of those files, in a sprint until it is committed or removed. A managed window is also
held while the worktree list cannot be read.

The managed driver's forced close (`gitos_supervisor.ManagedWindow`), which closes a window that never wrote its ROTATE, asks the same
holds, and more strictly: a listed workflow holds whatever inventory row it has, a client that sends no `background_tasks` list is never
closed this way, and neither is a window whose worktree list cannot be read, `rotate now` or not.

Pure helpers over paths and text: the hook (`compact_restore.py`) and the two drivers call them. Nothing here launches anything.
"""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import time

INVENTORY_HEADING = "## Background inventory"
COLUMNS = ("kind", "order", "worktree", "branch", "last commit", "model", "effort", "still valid if", "command")
KINDS = ("subagent", "workflow", "watcher", "run")
NEEDS = {"subagent": ("order", "worktree", "branch", "last commit", "model", "effort", "still valid if"),
         "workflow": ("order", "still valid if", "command"),
         "watcher": ("order", "still valid if", "command"),
         "run": ("order", "still valid if", "command")}
OVER = ("completed", "failed", "stopped", "killed", "cancelled", "canceled", "error")   # a workflow in any other state (running, paused) is not over
EMPTY_CELLS = ("", "-", "--", "?", "tbd", "todo", "n/a", "none")
DEFER_MAX_ENV = "GITOS_ROTATE_DEFER_MAX_S"       # the longest a rotation is held back for live subagents, in seconds
DEFER_MAX_DEFAULT = 7200.0
HOLD_S = 7200.0                                   # how long one typed `hold rotation` lasts, in seconds
NUDGE_MAX = 2                                    # times the hook sends a session back to fix a refused inventory
RUN_RE = re.compile(r"gitos-sprint\.py|local_dispatch\.py")
ORDER_RE = re.compile(r"WO-\d+(?:/S\d+[a-z]?)?")
HEADER_ALIASES = (("order", "order"), ("still valid", "still valid if"), ("valid", "still valid if"), ("last commit", "last commit"),
                  ("commit", "last commit"), ("worktree", "worktree"), ("branch", "branch"), ("model", "model"),
                  ("effort", "effort"), ("command", "command"), ("kind", "kind"))


# ---------------------------------------------------------------------------------------------------------------- the signal
def tasks_of(payload) -> "list | None":
    """The background work a `Stop` payload names: [{id, kind, description, command, agent_type}], or None when the payload has no
    `background_tasks` list at all (no signal: a client that does not send it)."""
    raw = payload.get("background_tasks") if isinstance(payload, dict) else None
    if not isinstance(raw, list):
        return None
    out = []
    for t in raw:
        if not isinstance(t, dict):
            continue
        typ, status, command = str(t.get("type", "")).lower(), str(t.get("status", "running")).lower(), str(t.get("command") or "")
        if (status in OVER) if "workflow" in typ else status not in ("running", "pending", "started"):
            continue
        kind = "subagent" if typ == "subagent" else ("workflow" if "workflow" in typ else ("run" if RUN_RE.search(command) else "watcher"))
        if kind == "workflow" and not command:
            command = f"workflow {t.get('name') or t.get('description') or t.get('id')}"
        out.append({"id": str(t.get("id") or ""), "kind": kind, "description": " ".join(str(t.get("description") or "").split())[:160],
                    "command": command[:240], "agent_type": str(t.get("agent_type") or "")})
    return out


def orders_text(tasks) -> str:
    """The orders the live subagents name (`WO-199, WO-200/S1`), else their descriptions: what the deferral line shows."""
    seen = []
    for t in tasks:
        found = ORDER_RE.findall(t.get("description", "")) or [t.get("description") or t.get("id") or "?"]
        seen.extend(x for x in found if x not in seen)
    return ", ".join(seen[:6]) + (" ..." if len(seen) > 6 else "")


def write_snapshot(path, session: str, tasks: list, now: "float | None" = None) -> bool:
    """Keep what the last turn end saw, for the driver's check. Never raises."""
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps({"session": session, "at": time.time() if now is None else now, "tasks": tasks}) + "\n", encoding="utf-8")
        return True
    except OSError:
        return False


def read_snapshot(path) -> "dict | None":
    try:
        rec = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return rec if isinstance(rec, dict) and isinstance(rec.get("tasks"), list) else None


def defer_max() -> float:
    """The cap on a deferral: `GITOS_ROTATE_DEFER_MAX_S` (a positive number of seconds) or 7200."""
    try:
        v = float(os.environ.get(DEFER_MAX_ENV, ""))
        return v if v > 0 else DEFER_MAX_DEFAULT
    except ValueError:
        return DEFER_MAX_DEFAULT


# ---------------------------------------------------------------------------------------------------------------- the deferral
def rowed(text: str, tasks: list) -> bool:
    """Whether every running workflow has its inventory row: complete, naming it, and with a `command` that says more than the
    signal's own (the script, the run id and how to restart what is left)."""
    flows = [t for t in tasks if t["kind"] == "workflow"]
    rows = [r for r in parse_inventory(text)[1] if r.get("kind", "").lower() == "workflow" and not _missing(r)]
    return bool(flows) and len(rows) >= len(flows) and all(
        any(t["command"].removeprefix("workflow ") in " ".join(r.values()) and r.get("command") != t["command"] for r in rows) for t in flows)


def hold(path, tasks: list, now: float, override: bool, cap: float, cut: bool = False, ready: bool = False) -> "tuple[bool, list]":
    """Whether live subagents or workflows hold a rotation now, and the log lines this check adds. `path` is the deferral record (the
    time the hold began and what it named). The operator's `rotate now` (`override`) and the cap end a subagents' hold; so does the
    last hand-back. A running workflow holds with no cap until each has its inventory row (`ready`, `rowed`); without one only the word
    typed in the window (`cut`, with `override`) rotates over it. -> (held, [log line]). The first line of a hold is `rotation deferred: N agent(s) in flight (<orders>)`."""
    path = Path(path)
    live = [t for t in tasks if t["kind"] in ("subagent", "workflow")]
    subs, flows = [t for t in live if t["kind"] == "subagent"], [t for t in live if t["kind"] == "workflow"]
    state = _json(path)
    if not live:
        if state:
            _drop(path)
            return False, [f"rotation deferral over: the {'workflow returned' if state.get('flowed') else 'agent(s) handed back'}"]
        return False, []
    ids = sorted(t["id"] for t in live)
    what = f"{len(subs)} agent(s) in flight ({orders_text(subs)})"
    running = ", ".join(t["command"] for t in flows)
    if flows:
        what = f"workflow(s) running ({running})" + (f" and {what}" if subs else "")
    override = override and (cut or not flows)
    if override:
        _drop(path)
        return False, [f"rotation deferral overridden by rotate now: {what}" + (f". Running {running} is cut and cannot be resumed" if flows else "")]
    if flows and ready:                 # the rows say how to bring them back: only the subagents beside them still hold
        if not subs:
            _drop(path)
            return False, [f"rotation goes ahead over {running}: its inventory row says how to restart it"] if state else []
        flows, what = [], f"{len(subs)} agent(s) in flight ({orders_text(subs)})"
    if flows:
        _put(path, {**state, "first": state.get("first", now), "since": now, "ids": ids, "capped": False, "flowed": True})
        return True, [] if ids == state.get("ids") else [f"rotation deferred: {what}. No cap while a workflow runs"]
    if state.get("flowed"):             # the cap's clock starts at the first check that sees subagents alone
        _put(path, {**state, "ids": ids, "since": now, "capped": False, "flowed": False})
        return True, [f"rotation still deferred: {what}. Cap {cap:g} s from now ({DEFER_MAX_ENV})"]
    if "since" not in state:            # no record, or one a typed hold left without a clock
        _put(path, {**state, "since": now, "ids": ids, "capped": False})
        return True, [f"rotation deferred: {what}. Cap {cap:g} s ({DEFER_MAX_ENV})"]
    if state.get("capped"):
        return False, []
    if now - float(state.get("since", now)) >= cap:
        _put(path, {**state, "capped": True})
        return False, [f"rotation defer cap of {cap:g} s reached: rotating with {what}"]
    if ids != state.get("ids"):
        _put(path, {**state, "ids": ids})
        return True, [f"rotation still deferred: {what}"]
    return True, []


# ------------------------------------------------------------------------------------------------------------- the operator's typed hold
def typed_until(path, now: float) -> float:
    """When the typed hold recorded at `path` ends, or 0.0 when none stands at `now`. A record that is there and cannot be read holds
    HOLD_S from its file time: no answer is not the end of a hold."""
    until = _json(path).get("until")
    if not isinstance(until, (int, float)):
        try:
            until = Path(path).stat().st_mtime + HOLD_S
        except OSError:
            return 0.0
    return float(until) if now < until else 0.0


def put_typed(path, now: float) -> float:
    """Record `hold rotation` typed at `now`; typed again it starts over. -> when it ends, or 0.0 when the record could not be written."""
    _put(path, {"until": now + HOLD_S})
    return now + HOLD_S if _json(path).get("until") == now + HOLD_S else 0.0


# ---------------------------------------------------------------------------------------------------------------- uncommitted work (WO-224)
def newest_change(path) -> "float | None":
    """The newest change time of the changed or untracked files of the worktree at `path`, or None when git's status or a time cannot
    be read. A file's own time does not say when it was moved, so a folder's time counts too: for a deleted path and a rename's source
    the nearest existing folder's, for an untracked or added file that of the folder it is in."""
    top = Path(path)
    try:
        cp = subprocess.run(["git", "--no-optional-locks", "-C", str(top), "-c", "core.longpaths=true", "status", "--porcelain", "-z", "-uall"],
                            capture_output=True, timeout=20)
        if cp.returncode != 0:
            return None
        fields = iter(cp.stdout.decode("utf-8", "surrogateescape").split("\0"))
        newest = None
        for entry in fields:
            if len(entry) < 4:
                continue
            source = next(fields, "") if "R" in entry[:2] or "C" in entry[:2] else ""     # the second field: where it came from
            target = top / entry[3:]
            if "D" in entry[:2]:
                while target != top and not os.path.lexists(target):
                    target = target.parent
            looked = [target]
            if entry[:2] == "??" or "A" in entry[:2]:   # moved or copied in with its old time
                looked.append(target.parent)
            if "R" in entry[:2] and source:             # a copy leaves its source as it was
                left = (top / source).parent
                while left != top and not os.path.lexists(left):
                    left = left.parent
                looked.append(left)
            for one in looked:
                changed = os.lstat(one).st_mtime
                newest = changed if newest is None else max(newest, changed)
        return newest
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def _worktree():
    """`worktree.py`, loaded from beside this file."""
    spec = importlib.util.spec_from_file_location("_gitos_rg_worktree", Path(__file__).resolve().parent / "worktree.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def dirty_worktrees(root, home, sid="") -> list:
    """The worktrees of open orders this window owns that hold uncommitted or untracked files: [{name, order, count, changed}], `changed`
    the newest change time of those files (`newest_change`; None when it cannot be read). Read from git
    (`worktree.inventory`), never from the `Stop` payload, so a missing or stale `background_tasks` list cannot hide them. A managed
    window (`sid` "") owns the worktrees of orders no live sprint claims; a sprint window owns those its own claim names; a sprint's
    own worktree is no one's builder. Never raises. -> None when the worktree list cannot be read (git fails, or `worktrees.json` is
    not valid) and a linked worktree may be there, so that no answer is not read as no work; a folder outside git, and a repo with no
    linked worktree, give []."""
    wt = None
    try:
        wt = _worktree()
        root = wt.root_for_home(home) if root is None else root
        inv = wt.inventory(root, home)
        if not inv:
            return _unlisted(wt, root)
        claims = wt.live_claims(wt.main_home(root, home), "")
        out = []
        for it in inv["items"]:
            if it["kind"] != "wo" or it["wo"] != "open" or it.get("sprint") or not it["path"] or not it["dirty"]:
                continue
            claim = claims.get(it["nnn"], "")
            if (f'sprint "{sid}"' in claim) if sid else not claim:
                out.append({"name": it["name"], "order": f"WO-{it['nnn']}", "count": int(it["dirty"]), "changed": newest_change(it["path"])})
        return out
    except Exception:  # noqa: BLE001 -- a hold must never be what breaks a rotation check
        return _unlisted(wt, root) if wt is not None and root is not None else None


def _unlisted(wt, root) -> "list | None":
    """What `dirty_worktrees` gives when the inventory could not be read: [] where there is certainly no linked worktree (no git
    checkout, or git lists the main one alone), else None."""
    try:
        top = Path(root).resolve()
        if not any((p / ".git").exists() for p in (top, *top.parents)):
            return []
        listed = wt.git_ok(top, "worktree", "list", "--porcelain")
        return [] if listed is not None and sum(ln.startswith("worktree ") for ln in listed.splitlines()) < 2 else None
    except Exception:  # noqa: BLE001
        return None


UNLISTED = "unlisted worktrees"                       # the name of the item that stands for a worktree list nobody could read
UNREAD = "the worktree list, which cannot be read"    # how a hold on that item begins (`held_by`)


def unlisted(home) -> dict:
    """The item that stands for a worktree list nobody could read. `fault` is what `worktree.py` says of `<home>/worktrees.json` when
    that file is not valid, else ""."""
    fault = ""
    try:
        wt = _worktree()
        try:
            wt.load_layout(home)
        except wt.LayoutError as e:
            fault = str(e)
    except Exception:  # noqa: BLE001 -- the hold stands without the file's name
        pass
    return {"name": UNLISTED, "order": "", "count": None, "changed": None, "fault": fault}


def is_unlisted(items: list) -> bool:
    return [i["name"] for i in items] == [UNLISTED]


def dirty_text(items: list) -> str:
    return ", ".join(f"{i['name']} ({i['count']} file(s))" for i in items[:6]) + (" ..." if len(items) > 6 else "")


def held_by(items: list) -> str:
    """What a hold on `items` is said to be held by."""
    if is_unlisted(items):
        return UNREAD + (" (worktrees.json is not valid)" if items[0]["fault"] else "")
    return f"uncommitted work in {dirty_text(items)}"


def dirty_ends(items: list, now: float, cap: float) -> float:
    """When a managed window's hold on this uncommitted work ends: `cap` seconds after the newest change of any of its files. A time
    that could not be read counts as `now`."""
    return max(now if i.get("changed") is None else i["changed"] for i in items) + cap


def dirty_hold(path, items: list, now: float, override: bool, cap: float, release: bool = False) -> "tuple[bool, list, bool]":
    """Whether uncommitted builder work holds a rotation now: -> (held, [log line], card). The operator's `rotate now` (`override`) and
    a clean tree end the hold. With `release` (a managed window) it also ends `cap` seconds after the last change of those files
    (`dirty_ends`), and the files are left as they are; without it (a sprint) the cap never ends it. A hold that still stands `cap`
    seconds after it began asks for one board card (`card` True, once per hold). `path` is the hold record (when it began, whether the
    card was asked for, or that it was released)."""
    path = Path(path)
    state = _json(path)
    if not items:
        if state:
            _drop(path)
            over = ("the worktree list can be read again" if state.get("names") == [UNLISTED] else
                    "the uncommitted work is committed or gone")
            return False, [f"rotation hold over: {over}"], False
        return False, [], False
    what = held_by(items)
    if override:
        _drop(path)
        return False, [f"rotation hold overridden by rotate now: {what}"], False
    names = sorted(i["name"] for i in items)
    if release and now >= dirty_ends(items, now, cap):
        if state.get("released"):
            return False, [], False
        _put(path, {"released": True, "names": names})
        return False, [f"rotation goes ahead over {what}, unchanged for {cap:g} s or more. The files stay as they are"], False
    if not state or state.get("released"):
        _put(path, {"since": now, "names": names, "carded": False})
        return True, [f"rotation held: {what}"], False
    lines = []
    if names != state.get("names"):
        state = {**state, "names": names}
        _put(path, state)
        lines.append(f"rotation still held: {what}")
    if not state.get("carded") and now - float(state.get("since", now)) >= cap:
        _put(path, {**state, "carded": True})
        return True, lines + [f"rotation hold past {cap:g} s: {what}. One board card, still held"], True
    return True, lines, False


def _json(path) -> dict:
    try:
        rec = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return rec if isinstance(rec, dict) else {}


def _put(path, rec: dict) -> None:
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(rec) + "\n", encoding="utf-8")
    except OSError:
        pass


def _drop(path) -> None:
    try:
        Path(path).unlink()
    except OSError:
        pass


# ---------------------------------------------------------------------------------------------------------------- the inventory
def _section(text: str) -> "list | None":
    lines = (text or "").splitlines()
    for i, ln in enumerate(lines):
        if ln.strip().lower().startswith(INVENTORY_HEADING.lower()):
            out = []
            for nxt in lines[i + 1:]:
                if re.match(r"^#{1,2}\s", nxt):
                    break
                out.append(nxt)
            return out
    return None


def parse_inventory(text: str) -> "tuple[bool, list]":
    """(the section is there, its rows). A row is {column: cell}; the header row names the columns (any order, `COLUMNS` words)."""
    body = _section(text)
    if body is None:
        return False, []
    head, rows = None, []
    for ln in body:
        s = ln.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
            continue
        if head is None:
            names = []
            for c in cells:
                low = c.lower()
                names.append(next((canon for key, canon in HEADER_ALIASES if key in low), low))
            head = names
            continue
        row = {head[i]: cells[i].strip("` ") if i < len(cells) else "" for i in range(len(head))}
        if row.get("kind", "").lower().startswith("sprint"):      # a sprint is a run, however it was written
            row["kind"] = "run"
        rows.append(row)
    return True, rows


def _missing(row: dict) -> list:
    kind = row.get("kind", "").lower()
    if kind not in KINDS:
        return [f"kind {kind!r} is none of {', '.join(KINDS)}"]
    return [f"{kind} row {row.get('order') or '?'}: no {col}" for col in NEEDS[kind] if row.get(col, "").strip().lower() in EMPTY_CELLS]


def inventory_problems(text: str, tasks: "list | None") -> list:
    """Why a checkpoint may not go with its rotation: [] when it may. Every row present is complete (`NEEDS`), and for each kind
    there are at least as many rows as live items the last turn end saw (None: no signal, so only the rows present are checked)."""
    present, rows = parse_inventory(text)
    out = []
    for row in rows:
        out.extend(_missing(row))
    if tasks:
        live = {k: sum(1 for t in tasks if t["kind"] == k) for k in KINDS}
        if not present:
            out.append(f"no `{INVENTORY_HEADING}` section, and {sum(live.values())} item(s) run in the background")
        else:
            have = {k: sum(1 for r in rows if r.get("kind", "").lower() == k) for k in KINDS}
            out.extend(f"{live[k]} live {k}(s) but {have[k]} {k} row(s)" for k in KINDS if live[k] > have[k])
    if tasks is not None:             # a finished run's workflow row would read as cut in the fresh window
        named = sum(1 for r in rows if r.get("kind", "").lower() == "workflow")
        running = sum(1 for t in tasks if t["kind"] == "workflow")
        if named > running:
            out.append(f"{named} workflow row(s) but {running} running: remove the finished run's row")
    return out


# ---------------------------------------------------------------------------------------------------------------- the re-dispatch plan
def _git(root, *args) -> "str | None":
    try:
        cp = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return cp.stdout if cp.returncode == 0 else None


def resolve_worktree(root, home, name) -> "Path | None":
    """The directory a row's `worktree` column names, or None. The column holds a path or a short name: an existing absolute or
    root-relative path is taken as is; otherwise the name is matched by basename against git's worktree list for `root`, then
    against the layout root (`<root>.worktrees/` unless the layout names another)."""
    name = str(name or "").strip()
    if not name or name == "-":
        return None
    p = Path(name)
    for cand in ([p] if p.is_absolute() else [Path(root) / p]):
        if cand.is_dir():
            return cand
    want = name.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1].lower()
    for line in (_git(root, "worktree", "list", "--porcelain") or "").splitlines():
        if line.startswith("worktree "):
            cand = Path(line[9:])
            if cand.name.lower() == want and cand.is_dir():
                return cand
    base = Path(root).parent / f"{Path(root).name}.worktrees"
    try:
        import worktree
        base = worktree.layout_root(root, worktree.load_layout(home))
    except Exception:  # noqa: BLE001 -- a missing or unreadable layout falls back to the default root
        pass
    cand = base / want
    return cand if cand.is_dir() else None


def _pid_alive(pid: int, alive) -> bool:
    return bool(alive(pid)) if alive else False


def plan(text: str, home, root, open_orders, notes_waiting, alive=None) -> list:
    """The fresh window's first reading of the inventory: one verdict per row, [{verdict, row, why}], verdict in `redispatch`,
    `stale`, `restart`, `skip`, `follow`, `check`, `cut` (a workflow row: it ended with the session and is never restarted as it was). A subagent row is `redispatch` when its order is open, its worktree holds no
    hand-back (`notes_waiting(worktree)` -> the orders whose notes are filled there) and its branch is unmerged; otherwise `stale`.
    A watcher restarts only when its target still runs (`pid:N`, `order:WO-N`, `branch:NAME`); a run is followed, never restarted.
    `open_orders(home)` -> the open order refs; `alive(pid)` -> bool."""
    _present, rows = parse_inventory(text)
    out = []
    for row in rows:
        kind, order = row.get("kind", "").lower(), row.get("order", "")
        ref = (ORDER_RE.findall(order) or [""])[0]
        nnn = re.match(r"WO-(\d+)", ref).group(1) if ref else ""
        opens = {str(x).lstrip("0") for x in open_orders(home)}
        if kind == "subagent":
            why = []
            if _missing(row):
                why.append("its row is incomplete")
            if not nnn or nnn.lstrip("0") not in opens:
                why.append(f"{ref or order or 'the order'} is not open")
            wt = resolve_worktree(root, home, row.get("worktree", ""))
            if wt is None:
                why.append("its worktree is gone")
            elif ref and any(w.split("/")[0] == ref.split("/")[0] for w in notes_waiting(wt)):
                why.append("it already handed back (its Implementer notes are filled)")
            branch = row.get("branch", "")
            if not branch or _git(root, "rev-parse", "--verify", "-q", f"refs/heads/{branch}") is None:
                why.append(f"branch {branch or '?'} does not exist")
            elif subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", branch, "HEAD"], capture_output=True).returncode == 0:
                why.append(f"branch {branch} is already merged")
            out.append({"verdict": "stale" if why else "redispatch", "row": row, "why": "; ".join(why)})
        elif kind == "watcher":
            test = row.get("still valid if", "")
            m = re.match(r"\s*(pid|order|branch)\s*:\s*(\S+)", test)
            if not m:
                out.append({"verdict": "check", "row": row, "why": f"read the test yourself: {test}"})
                continue
            what, val = m.groups()
            ok = (_pid_alive(int(val), alive) if what == "pid" and val.isdigit() else
                  val.split("/")[0].replace("WO-", "").lstrip("0") in opens if what == "order" else
                  _git(root, "rev-parse", "--verify", "-q", f"refs/heads/{val}") is not None if what == "branch" else False)
            out.append({"verdict": "restart" if ok else "skip", "row": row, "why": f"{what}:{val} {'still runs' if ok else 'is gone'}"})
        elif kind == "workflow":
            out.append({"verdict": "cut", "row": row, "why": "a workflow running at the checkpoint ended with the session"})
        elif kind == "run":
            out.append({"verdict": "follow", "row": row, "why": "a self-contained run: follow it, never restart it"})
    return out


def plan_text(verdicts: list) -> str:
    """The verdicts as the lines a fresh window reads first (empty when there are none)."""
    if not verdicts:
        return ""
    lines = []
    for v in verdicts:
        r = v["row"]
        if v["verdict"] == "redispatch":
            lines.append(f"redispatch {r.get('order')}: same model {r.get('model')} and effort {r.get('effort')}. Brief it with the order plus what "
                         f"branch {r.get('branch')} already holds (git log from the main branch, last commit {r.get('last commit')}). Worktree {r.get('worktree')}")
        elif v["verdict"] == "stale":
            lines.append(f"stale {r.get('kind')} {r.get('order')}: {v['why']}. Do not dispatch it. Put a board card marked stale")
        elif v["verdict"] == "restart":
            lines.append(f"restart watcher {r.get('order')}: {v['why']}. Command {r.get('command')}")
        elif v["verdict"] == "skip":
            lines.append(f"drop watcher {r.get('order')}: {v['why']}. Do not restart it")
        elif v["verdict"] == "cut":
            lines.append(f"workflow {r.get('order')} ({r.get('command')}) was running at the checkpoint and was cut by the rotation. Do not assume "
                         "it can resume (never by run id from another session). Restart what is left as the row says, and report a row "
                         "that cannot be restarted. The workflow's result is not received unless the checkpoint records it. Check git log and status in its worktrees, "
                         "then decide on a new run.")
        elif v["verdict"] == "follow":
            lines.append(f"follow run {r.get('order')}: {r.get('command')} ({v['why']})")
        else:
            lines.append(f"check {r.get('kind')} {r.get('order')}: {v['why']}")
    return "\n".join(lines)
