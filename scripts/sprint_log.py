#!/usr/bin/env python3
"""sprint_log.py - the sprint log of one gitos home. Standard library only.

    python sprint_log.py add KIND MESSAGE [--ref WO-NNN] [--session ID]    append one line to <home>/sprint/log.jsonl

The log is append-only JSON lines `{"t", "kind", "ref", "msg"}` (plus `session` where a session id is known); KIND is one of
start, done, note, stop, rotate, error, and a message is cut at 140 characters. The board's Sprints view
reads the log; no page is written.

    python sprint_log.py wait-stop [--id NAME ... | --all-live] [--timeout S] [--since ISO-TIME|now]   read-only: block until a sprint stops

`wait-stop` is the orchestrator's stop watch for the sprints it launched: it polls each named sprint's log (`--id` repeatable; none
means the exclusive sprint's) and returns when any has a `stop` or `error` record, printing `<sprint> <time> <kind> <order> <message>`
and exiting 0. It reads each log's current run only (the records after its last `start`), so an earlier run's stop never ends the
watch. It exits 3 with one line when `--timeout` seconds pass first. `--since` ignores records stamped before that time (an earlier
sprint's log can still be there for a few seconds after the window opens); `--since now` is the time of the call, and a time later
than now is refused (exit 1), since every stop would be ignored. `--all-live` watches every live sprint (a claim held by a live
process, the exclusive marker, or a log written since the call), re-read each loop so a sprint launched later is watched too; it
ends on a watched sprint whose driver is gone with no end record, printing an `error` line whose message is `dead: the driver is
gone and wrote no end record`. It writes nothing.

    python sprint_log.py status [--id NAME ...]    read-only: each running or unfolded sprint in a few lines

`status` is the orchestrator's glance at a checkpoint (`--id` repeatable; none means every named sprint with a log or a STATE.md,
and the exclusive sprint when it has a log): per sprint its id, orders, state (`state_of`), last log record and the *Last order* and
*Stop or rotate* lines of its STATE.md. A sprint that stopped and whose STATE.md was folded is not listed. It writes nothing.

The home comes from GITOS_SPRINT_HOME (the sprint driver sets it, so the orchestrator may call this from any directory,
a worktree included), else from the working directory by the router's home detection. A GITOS_SPRINT_HOME that is not a gitos
home (no `work-orders/` folder, no `INDEX.md` beside a `sprint/` folder: a repo root, say) is refused, and nothing is written.

A named sprint (GITOS_SPRINT_ID, set by the driver beside GITOS_SPRINT_HOME) has its own log `<home>/sprint/<id>/log.jsonl`
and archive `<home>/sprint/<id>/archive/`; the commands above act on
that sprint's. Without the id they act on the exclusive sprint's paths, as before.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compact_restore  # noqa: E402  (the router's home list)

KINDS = ("start", "done", "note", "stop", "rotate", "error")
MSG_MAX = 140
DENIED_TRIES = 10                        # attempts at a log file another process holds open (a Windows sharing violation)
LOG_REL = Path("sprint") / "log.jsonl"
ARCHIVE_REL = Path("sprint") / "archive"
HOME_ENV = "GITOS_SPRINT_HOME"
ID_ENV = compact_restore.SPRINT_ID_ENV


def locate(start) -> "tuple[Path, Path] | None":
    """(home, repo root) for a directory by the router's home detection, or None. The walk stops at the repo root."""
    here = Path(start).resolve()
    for directory in (here, *here.parents):
        for rel in compact_restore.HOMES:
            if (directory / rel).is_dir():
                return directory / rel, directory
        if (directory / ".git").exists():
            return None
    return None


def is_gitos_home(path) -> bool:
    """Whether `path` is a gitos home (`.gitos/` or a legacy home): it holds `work-orders/`, or an `INDEX.md` beside a `sprint/`
    folder. A repo root (or any other folder) is not one: a log must never be written into it."""
    p = Path(path)
    return (p / "work-orders").is_dir() or ((p / "INDEX.md").is_file() and (p / "sprint").is_dir())


def valid_id(sid) -> bool:
    return (isinstance(sid, str) and bool(compact_restore.SPRINT_ID_RE.fullmatch(sid))
            and sid not in compact_restore.SPRINT_RESERVED_IDS)


def sprint_folder(home: Path, sid: str = "") -> Path:
    """`<home>/sprint/<id>/` for a named sprint, `<home>/sprint/` for the exclusive one."""
    return compact_restore.sprint_dir(home, sid)


def log_path(home: Path, sid: str = "") -> Path:
    return sprint_folder(home, sid) / LOG_REL.name


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def clean_msg(msg) -> str:
    """One line, cut at MSG_MAX characters."""
    return " ".join(str(msg).split())[:MSG_MAX]


def retry_denied(fn):
    """`fn()`, again (bounded: `DENIED_TRIES`, 20 to 150 ms apart) while it raises PermissionError: on Windows a file another process
    holds open (the board serving the page, a reader of the log) is denied to a replace, a move or an open for a moment."""
    for attempt in range(DENIED_TRIES):
        try:
            return fn()
        except PermissionError:
            if attempt == DENIED_TRIES - 1:
                raise
            time.sleep(min(0.02 * (attempt + 1), 0.15) + random.uniform(0, 0.02))


def add_record(home: Path, kind: str, msg, ref: "str | None" = None, session: "str | None" = None,
               when: "str | None" = None, sid: str = "") -> dict:
    """Append one line to the log (creating `sprint/`), return the record. ValueError for a kind outside KINDS. `sid` is the
    named sprint whose log it is ("" for the exclusive sprint's)."""
    if kind not in KINDS:
        raise ValueError(f"kind is one of {', '.join(KINDS)}, not {kind!r}")
    rec = {"t": when or now_iso(), "kind": kind, "ref": ref or "", "msg": clean_msg(msg)}
    if session:
        rec["session"] = session
    path = log_path(home, sid) if sid else Path(home) / LOG_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(rec, ensure_ascii=False) + "\n"
    with retry_denied(lambda: open(path, "a", encoding="utf-8", newline="\n")) as fh:
        fh.write(line)
    return rec


def read_records(home: Path, sid: str = "") -> list:
    """The log's records in file order; a line that is not a JSON object is skipped."""
    path = log_path(home, sid) if sid else Path(home) / LOG_REL
    out = []
    try:
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict) and rec.get("kind") in KINDS:
            out.append(rec)
    return out


def archive_previous(home: Path, stamp: "str | None" = None, sid: str = "") -> "Path | None":
    """Move a non-empty log to `sprint/archive/<stamp>.jsonl` (`sprint/<id>/archive/` for a named sprint). -> the new path, or
    None when there was nothing to move."""
    log = log_path(home, sid) if sid else Path(home) / LOG_REL
    if not log.is_file() or log.stat().st_size == 0:
        return None
    dest = (sprint_folder(home, sid) / ARCHIVE_REL.name if sid else Path(home) / ARCHIVE_REL) / f"{stamp or datetime.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
    dest.parent.mkdir(parents=True, exist_ok=True)
    n = 1
    while dest.exists():
        dest = dest.with_name(f"{dest.stem.split('+')[0]}+{n}.jsonl")
        n += 1
    retry_denied(lambda: os.replace(log, dest))
    return dest


def open_orders(home: Path) -> list:
    """The open (not parked) order numbers, from the ledger's own reader."""
    try:
        import ledger_index
        return [row.split("|")[1].strip() for row in ledger_index.open_rows(Path(home))]
    except Exception:
        return []


def open_order_marks(home: Path) -> dict:
    """{order number: its front matter `sprint:` value, lower case, "" when it has none} of the open (not parked) orders, read
    with the ledger's own reader. An unreadable ledger gives {}."""
    try:
        import ledger_index as li
        out = {}
        for nnn, f in li._orders(Path(home) / "work-orders"):
            meta = li._info(f)["meta"]
            if not li.is_parked(meta):
                out[int(nnn)] = str(meta.get("sprint", "")).strip().lower()
        return out
    except Exception:
        return {}


def sprint_mark_values(home: Path) -> list:
    """[(order number, the order file's path below the home, its front matter `sprint:` value as written)] of the open (not
    parked) orders, an order without the key giving "". Unlike `open_order_marks` it raises when the ledger cannot be read,
    so a caller can refuse instead of reading nothing as no mark."""
    import ledger_index as li
    home = Path(home)
    out = []
    for nnn, f in li._orders(home / "work-orders"):
        meta = li._info(f)["meta"]
        if not li.is_parked(meta):
            out.append((int(nnn), Path(f).relative_to(home).as_posix(), str(meta.get("sprint", "")).strip()))
    return out


def session_ids(records: list) -> list:
    seen = []
    for r in records:
        s = r.get("session")
        if isinstance(s, str) and s and s not in seen:
            seen.append(s)
    return seen


def sprint_cost(root: Path, sessions: list, env=None) -> str:
    """The sprint's cost line from cost_report.py for these session ids ("" when there is nothing to read). The projects
    folder is under CLAUDE_CONFIG_DIR when `env` (default: this process's environment) sets it, else under ~/.claude."""
    if not sessions:
        return ""
    try:
        import cost_report as cr
        cfg = (os.environ if env is None else env).get("CLAUDE_CONFIG_DIR")
        project = cr.project_dir_for_repo(Path(root), (Path(cfg) if cfg else Path.home() / ".claude") / "projects")
        orch = workers = 0.0
        unpriced = False
        for sid in sessions:
            f = project / f"{sid}.jsonl"
            if not f.is_file():
                continue
            seen: set = set()
            main = cr.summarise(cr.read_file(f, seen), cr.DEFAULT_PRICES)
            orch += main["usd"]
            unpriced = unpriced or not main["priced"]
            for wf in sorted((project / sid / "subagents").glob("*.jsonl")):
                w = cr.summarise(cr.read_file(wf, seen), cr.DEFAULT_PRICES)
                workers += w["usd"]
                unpriced = unpriced or not w["priced"]
        text = f"${orch + workers:.2f} (approximate: orchestrator ${orch:.2f}, workers ${workers:.2f})"
        return text + (", some models unpriced" if unpriced else "")
    except Exception:
        return ""


END_KINDS = ("stop", "error")
WAIT_POLL = 2.0
EXIT_TIMEOUT = 3


def ended_record(records: list, since: "datetime | None" = None) -> "dict | None":
    """The first `stop` or `error` record of the log's current run (the records after its last `start`; a log with no `start` is one
    run), at or after `since` when given, or None. A record whose time cannot be read counts."""
    last_start = max((i for i, r in enumerate(records) if r.get("kind") == "start"), default=-1)
    for rec in records[last_start + 1:]:
        if rec.get("kind") not in END_KINDS:
            continue
        if since is not None:
            try:
                if datetime.fromisoformat(str(rec.get("t"))) < since:
                    continue
            except (TypeError, ValueError):
                pass
        return rec
    return None


def _written_since(records: list, since: "datetime | None") -> bool:
    """Whether the log holds a record stamped at or after `since` (a record whose time cannot be read counts)."""
    for rec in records:
        try:
            if since is None or datetime.fromisoformat(str(rec.get("t"))) >= since:
                return True
        except (TypeError, ValueError):
            return True
    return False


def wait_stop(home: Path, sids: list, timeout: "float | None" = None, since: "datetime | None" = None,
              poll: float = WAIT_POLL, sleep=time.sleep, clock=time.monotonic, all_live: bool = False) -> "tuple[str, dict] | None":
    """Block until one of the sprints (`sids`, "" for the exclusive one) has a stop or error record in its current run: -> (its id,
    the record), or None when `timeout` seconds pass first. With `all_live` the sprints are also re-read each loop (those holding
    a live claim or the exclusive marker, and any with a log), so one launched after the call is watched, and `since` defaults to
    the call's own time so an earlier run's end is ignored; a sprint seen live (or written to since then) whose driver is gone
    without an end record ends the wait as an `error` record whose message is `DEAD_STATE`. Read only."""
    deadline = None if timeout is None else clock() + timeout
    if all_live and since is None:
        since = datetime.now().astimezone().replace(microsecond=0)
    seen: set = set()
    while True:
        if all_live:
            live = live_sprints(home)
            seen.update(live)
            names = list(dict.fromkeys([*sids, *live, *status_ids(home)]))
        else:
            names = sids
        for sid in names:
            records = read_records(home, sid)
            rec = ended_record(records, since)
            if rec is not None:
                return sid, rec
            if all_live and (sid in seen or (bool(records) and _written_since(records, since))):
                seen.add(sid)
                if driver_gone(home, sid):
                    records = read_records(home, sid)                  # it may have logged its end between the read and the check
                    rec = ended_record(records, since)
                    if rec is not None:
                        return sid, rec
                    ref = next((r.get("ref", "") for r in reversed(records) if r.get("ref")), "")
                    return sid, {"t": now_iso(), "kind": "error", "ref": ref, "msg": DEAD_STATE}
        if deadline is not None and clock() >= deadline:
            return None
        sleep(poll if deadline is None else max(0.0, min(poll, deadline - clock())))


DEAD_STATE = "dead: the driver is gone and wrote no end record"


def claim_records(home: Path) -> "list | None":
    """The readable claim records (`sprint/claims/*.json`) of the home, an unreadable file skipped; None when the folder cannot be listed."""
    try:
        files = sorted((Path(home) / "sprint" / "claims").glob("*.json"))
    except OSError:
        return None
    out = []
    for f in files:
        try:
            rec = compact_restore.load_json(f)
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def driver_gone(home: Path, sid: str = "") -> bool:
    """Whether the driver of sprint `sid` ("" the exclusive one) is known to be gone: the exclusive sprint has no live
    `sprint/EXCLUSIVE` marker, a named sprint holds claims (`sprint/claims/*.json` naming it) and none is a live process. A named
    sprint that holds no claim cannot be told from one between orders, so it is not gone. Read only."""
    if not sid:
        try:
            return not compact_restore.record_alive(compact_restore.load_json(Path(home) / "sprint" / "EXCLUSIVE"))
        except (OSError, ValueError):
            return True
    claims = claim_records(home)
    if claims is None:
        return False
    mine = [r for r in claims if r.get("sprint") == sid]
    return bool(mine) and not any(compact_restore.record_alive(r) for r in mine)


def live_sprints(home: Path) -> list:
    """The sprints whose driver is live now: each named sprint with a claim held by a live process, and "" when the exclusive
    sprint's marker is live. Read only."""
    out = []
    if not driver_gone(home, ""):
        out.append("")
    for rec in claim_records(home) or []:
        sid = rec.get("sprint")
        if valid_id(sid) and sid not in out and compact_restore.record_alive(rec):
            out.append(sid)
    return out


def state_of(records: list, home: "Path | None" = None, sid: str = "") -> str:
    """The sprint's state from its log records. With `home` given, a log that reads as running is checked against the driver's
    liveness (`driver_gone`): a driver that died without an end record reads `DEAD_STATE`, not running. Without `home` it is a
    records-only reader."""
    if not records:
        return "no log yet"
    last = next((r for r in reversed(records) if r["kind"] != "note"), records[-1])    # a note after the stop is not a restart
    if last["kind"] == "stop":
        return "stopped: " + last.get("msg", "")
    if last["kind"] == "error":
        return "stopped on an error: " + last.get("msg", "")
    if home is not None and driver_gone(home, sid):
        return DEAD_STATE
    return "running"


class NotAHome(Exception):
    """GITOS_SPRINT_HOME names a folder that is not a gitos home."""


def home_from_env_or_cwd() -> "tuple[Path, Path] | None":
    env = os.environ.get(HOME_ENV)
    if env and Path(env).is_dir():
        home = Path(env)
        if not is_gitos_home(home):
            raise NotAHome(f"{HOME_ENV} {env!r} is not a gitos home (no work-orders/ folder, no INDEX.md beside a sprint/ folder): "
                           "refusing to write a sprint log there")
        return home, home.parent
    return locate(Path.cwd())


def wait_stop_cli(home: Path, a) -> int:
    bad = [i for i in a.ids if not valid_id(i)]
    if bad:
        print(f"sprint_log: {bad[0]!r} is not a sprint id", file=sys.stderr)
        return 1
    since = None
    if a.since.strip().lower() == "now":
        since = datetime.now().astimezone().replace(microsecond=0)          # stamps are whole seconds
    elif a.since:
        try:
            since = datetime.fromisoformat(a.since)
        except ValueError:
            print(f"sprint_log: --since {a.since!r} is not an ISO time (2026-11-27T10:00:00+01:00) or `now`", file=sys.stderr)
            return 1
        if since.tzinfo is None:
            since = since.astimezone()
        if since > datetime.now().astimezone():
            print(f"sprint_log: --since {a.since!r} is later than now. No record is stamped after it, so every stop would be "
                  "ignored (use `now` for the time of the watch)", file=sys.stderr)
            return 1
    names = a.ids or ([] if a.all_live else [""])
    try:
        got = wait_stop(home, names, a.timeout, since, a.poll, all_live=a.all_live)
    except KeyboardInterrupt:
        return 130
    if got is None:
        what = ", ".join([*(i or "exclusive" for i in names), *(["every live sprint"] if a.all_live else [])])
        print(f"sprint_log: no stop in {what} within {a.timeout:g} s", file=sys.stderr)
        return EXIT_TIMEOUT
    sid, rec = got
    print(f"{sid or 'exclusive'} {rec['t']} {rec['kind']} {rec.get('ref', '')} {rec.get('msg', '')}".replace("  ", " ").rstrip())
    return 0


def state_line(home: Path, sid: str, label: str) -> str:
    """The text of the `label` section of the sprint's STATE.md (the rest of its heading line, else its next non-blank line), cut at
    120 characters; "" when there is no file or no such section. Read only."""
    try:
        lines = (sprint_folder(home, sid) / compact_restore.STATE_REL.name).read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError:
        return ""
    for i, line in enumerate(lines):
        head = line.lstrip("#*- \t")
        if head.lower().startswith(label.lower()):
            rest = head[len(label):].lstrip("*:- \t") or next((x for x in lines[i + 1:] if x.strip()), "")
            return " ".join(rest.split())[:120]
    return ""


def status_ids(home: Path) -> list:
    """The sprints `status` lists when no `--id` is given: the named sprints with a log or a STATE.md, then "" (the exclusive one) when it has a log."""
    base = Path(home) / "sprint"
    try:
        named = sorted(d.name for d in base.iterdir() if d.is_dir() and valid_id(d.name)
                       and ((d / LOG_REL.name).is_file() or (d / compact_restore.STATE_REL.name).is_file()))
    except OSError:
        named = []
    return named + ([""] if (Path(home) / LOG_REL).is_file() else [])


def status_text(home: Path, sids: "list | None" = None) -> str:
    """One block per sprint: `<id>: <state>`, its orders, its last log record and the two STATE.md lines. A sprint that stopped and has
    no STATE.md left (folded) is skipped when the ids were not asked for. Read only."""
    asked = bool(sids)
    out = []
    for sid in (sids if asked else status_ids(home)):
        records = read_records(home, sid)
        state = state_of(records, home, sid)
        has_state = (sprint_folder(home, sid) / compact_restore.STATE_REL.name).is_file()
        if not asked and state.startswith("stopped") and not has_state:
            continue
        orders = sorted({r["ref"] for r in records if r.get("ref")})
        last = records[-1] if records else None
        out.append(f"{sid or 'exclusive'}: {state}")
        out.append(f"  orders: {', '.join(orders) or '-'}")
        if last:
            out.append("  last: " + " ".join(x for x in (last["t"], last["kind"], last.get("ref", ""), last.get("msg", "")) if x))
        for label in ("Last order", "Stop or rotate"):
            out.append(f"  {label.lower()}: {state_line(home, sid, label) or '-'}")
    return "\n".join(out)


def status_cli(home: Path, a) -> int:
    bad = [i for i in a.ids if not valid_id(i)]
    if bad:
        print(f"sprint_log: {bad[0]!r} is not a sprint id", file=sys.stderr)
        return 1
    print(status_text(home, a.ids) or "no running or unfolded sprint")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="sprint_log.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add", help="append a log line")
    add.add_argument("kind", choices=KINDS)
    add.add_argument("message")
    add.add_argument("--ref", default="", help="the order, WO-NNN")
    add.add_argument("--session", default="")
    wait = sub.add_parser("wait-stop", help="block until one of the sprints has a stop or error record (read only)")
    wait.add_argument("--id", action="append", default=[], dest="ids", metavar="NAME", help="a named sprint (repeatable). None: the exclusive one")
    wait.add_argument("--timeout", type=float, default=None, metavar="S", help="give up after this many seconds (exit 3)")
    wait.add_argument("--since", default="", metavar="ISO-TIME", help="ignore records stamped before this time (`now`: the time of the call, and a later time is refused)")
    wait.add_argument("--all-live", action="store_true", dest="all_live", help="watch every live sprint, re-read each loop (one launched later too), and end on a dead driver")
    wait.add_argument("--poll", type=float, default=WAIT_POLL, metavar="S", help=argparse.SUPPRESS)
    stat = sub.add_parser("status", help="each running or unfolded sprint in a few lines (read only)")
    stat.add_argument("--id", action="append", default=[], dest="ids", metavar="NAME", help="a named sprint (repeatable). None: all of them")
    a = ap.parse_args(argv)
    try:
        found = home_from_env_or_cwd()
    except NotAHome as e:
        print(f"sprint_log: {e}", file=sys.stderr)
        return 1
    if found is None:
        print(f"sprint_log: no gitos home here (set {HOME_ENV} or run inside the repo)", file=sys.stderr)
        return 1
    home, root = found
    if a.cmd == "wait-stop":
        return wait_stop_cli(home, a)
    if a.cmd == "status":
        return status_cli(home, a)
    sid = os.environ.get(ID_ENV, "")
    if sid and not valid_id(sid):
        print(f"sprint_log: {ID_ENV} {sid!r} is not a sprint id", file=sys.stderr)
        return 1
    try:
        rec = add_record(home, a.kind, a.message, a.ref, a.session, sid=sid)
        print(f"{rec['t']} {rec['kind']} {rec['ref']} {rec['msg']}".rstrip())
    except OSError as e:
        print(f"sprint_log: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
