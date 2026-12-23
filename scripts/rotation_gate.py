"""A rotation never cuts off a live subagent (WO-200) or a running workflow: the signal, the deferral, the inventory and the plan.

SIGNAL. The client's own `Stop` payload carries `background_tasks`, the list of work still running when a turn ends: one
entry per background subagent (`type` "subagent", with `agent_type`, `description`, `id`) and per background shell (`type`
"shell", with the `command`), and one per running workflow (`type` "workflow", with `name` and `description`, no command; its own
agents are not listed). It was probed on the installed client (the evidence is in WO-200's notes): a subagent is listed
while it runs and gone from the next turn's payload once it handed back, and a shell the subagent started is listed apart. That
list, read at every turn end and kept as a snapshot, is the one signal this module uses: no extra hook event, no transcript
parsing. A payload with no `background_tasks` key (an older client) gives no signal, and nothing is then deferred or required.

FOUR KINDS. `subagent` holds a rotation up to a cap; a `workflow` holds it with no cap, since ending one loses its work (only
`rotate now` typed in the window cuts it); a `watcher` (a background shell) does not; a `run` (a background shell whose command is
the sprint driver or the local dispatcher) does not and is never restarted. All four are rows of the inventory the checkpoint
carries (`## Background inventory`), so the next window can re-dispatch, restart or follow them.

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
NUDGE_MAX = 2                                     # times the hook sends a session back to fix a refused inventory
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
        return False, [f"rotation deferral overridden by rotate now: {what}" + (f"; running {running} is cut and cannot be resumed" if flows else "")]
    if flows and ready:                 # the rows say how to bring them back: only the subagents beside them still hold
        if not subs:
            _drop(path)
            return False, [f"rotation goes ahead over {running}: its inventory row says how to restart it"] if state else []
        flows, what = [], f"{len(subs)} agent(s) in flight ({orders_text(subs)})"
    if flows:
        _put(path, {**state, "first": state.get("first", now), "since": now, "ids": ids, "capped": False, "flowed": True})
        return True, [] if ids == state.get("ids") else [f"rotation deferred: {what}; no cap while a workflow runs"]
    if not state:
        _put(path, {"since": now, "ids": ids, "capped": False})
        return True, [f"rotation deferred: {what}; cap {cap:g} s ({DEFER_MAX_ENV})"]
    if state.get("flowed"):             # the cap's clock starts at the first check that sees subagents alone
        _put(path, {**state, "ids": ids, "since": now, "capped": False, "flowed": False})
        return True, [f"rotation still deferred: {what}; cap {cap:g} s from now ({DEFER_MAX_ENV})"]
    if state.get("capped"):
        return False, []
    if now - float(state.get("since", now)) >= cap:
        _put(path, {**state, "capped": True})
        return False, [f"rotation defer cap of {cap:g} s reached: rotating with {what}"]
    if ids != state.get("ids"):
        _put(path, {**state, "ids": ids})
        return True, [f"rotation still deferred: {what}"]
    return True, []


# ---------------------------------------------------------------------------------------------------------------- uncommitted work (WO-224)
def dirty_worktrees(root, home, sid="") -> list:
    """The worktrees of open orders this window owns that hold uncommitted or untracked files: [{name, order, count}]. Read from git
    (`worktree.inventory`), never from the `Stop` payload, so a missing or stale `background_tasks` list cannot hide them. A managed
    window (`sid` "") owns the worktrees of orders no live sprint claims; a sprint window owns those its own claim names; a sprint's
    own worktree is no one's builder. Never raises: unreadable git gives []."""
    try:
        path = Path(__file__).resolve().parent / "worktree.py"
        spec = importlib.util.spec_from_file_location("_gitos_rg_worktree", path)
        wt = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(wt)
        root = wt.root_for_home(home) if root is None else root
        inv = wt.inventory(root, home)
        if not inv:
            return []
        claims = wt.live_claims(wt.main_home(root, home), "")
        out = []
        for it in inv["items"]:
            if it["kind"] != "wo" or it["wo"] != "open" or it.get("sprint") or not it["path"] or not it["dirty"]:
                continue
            claim = claims.get(it["nnn"], "")
            if (f'sprint "{sid}"' in claim) if sid else not claim:
                out.append({"name": it["name"], "order": f"WO-{it['nnn']}", "count": int(it["dirty"])})
        return out
    except Exception:  # noqa: BLE001 -- a hold must never be what breaks a rotation check
        return []


def dirty_text(items: list) -> str:
    return ", ".join(f"{i['name']} ({i['count']} file(s))" for i in items[:6]) + (" ..." if len(items) > 6 else "")


def dirty_hold(path, items: list, now: float, override: bool, cap: float) -> "tuple[bool, list, bool]":
    """Whether uncommitted builder work holds a rotation now: -> (held, [log line], card). Unlike `hold` the cap does not end it: past
    `cap` seconds the first check asks for one board card (`card` True, once per hold) and the hold stays. The operator's `rotate now`
    (`override`) and a clean tree end it. `path` is the hold record (when it began, whether the card was asked for)."""
    path = Path(path)
    state = _json(path)
    if not items:
        if state:
            _drop(path)
            return False, ["rotation hold over: the uncommitted work is committed or gone"], False
        return False, [], False
    what = dirty_text(items)
    if override:
        _drop(path)
        return False, [f"rotation hold overridden by rotate now: uncommitted work in {what}"], False
    names = sorted(i["name"] for i in items)
    if not state:
        _put(path, {"since": now, "names": names, "carded": False})
        return True, [f"rotation held: uncommitted work in {what}"], False
    lines = []
    if names != state.get("names"):
        state = {**state, "names": names}
        _put(path, state)
        lines.append(f"rotation still held: uncommitted work in {what}")
    if not state.get("carded") and now - float(state.get("since", now)) >= cap:
        _put(path, {**state, "carded": True})
        return True, lines + [f"rotation hold past {cap:g} s: uncommitted work in {what}; one board card, still held"], True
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
        rows.append({head[i]: cells[i].strip("` ") if i < len(cells) else "" for i in range(len(head))})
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


def inventory_template(tasks: list) -> str:
    """The section the session fills, one row per live item, the ids and descriptions filled in from the signal."""
    head = "| " + " | ".join(COLUMNS) + " |\n|" + "---|" * len(COLUMNS) + "\n"
    rows = "".join(f"| {t['kind']} | {t['description'] or t['id']} | | | | | | | {t['command']} |\n" for t in tasks)
    return f"{INVENTORY_HEADING}\n\n{head}{rows}"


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
            lines.append(f"redispatch {r.get('order')}: same model {r.get('model')} and effort {r.get('effort')}; brief it with the order plus what "
                         f"branch {r.get('branch')} already holds (git log from the main branch, last commit {r.get('last commit')}); worktree {r.get('worktree')}")
        elif v["verdict"] == "stale":
            lines.append(f"stale {r.get('kind')} {r.get('order')}: {v['why']}; do not dispatch it, put a board card marked stale")
        elif v["verdict"] == "restart":
            lines.append(f"restart watcher {r.get('order')}: {v['why']}; command {r.get('command')}")
        elif v["verdict"] == "skip":
            lines.append(f"drop watcher {r.get('order')}: {v['why']}; do not restart it")
        elif v["verdict"] == "cut":
            lines.append(f"workflow {r.get('order')} ({r.get('command')}) was running at the checkpoint and was cut by the rotation. Do not assume "
                         "it can resume (never by run id from another session): restart what is left as the row says, and report a row "
                         "that cannot be restarted; its result is not received unless the checkpoint records it. Check git log and status in its worktrees, "
                         "then decide on a new run.")
        elif v["verdict"] == "follow":
            lines.append(f"follow run {r.get('order')}: {r.get('command')} ({v['why']})")
        else:
            lines.append(f"check {r.get('kind')} {r.get('order')}: {v['why']}")
    return "\n".join(lines)
