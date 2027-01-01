#!/usr/bin/env python3
"""board.py - the owner board of one gitos home. Standard library only.

A small web page on a loopback address (127.0.0.1 unless board.json says `host`) where the owner answers what the agent
asks: a plan, a send, a `claim()` approval and anything asked while the operator is away is a card here; a single
in-window question is asked in chat. It lives at <home>/board/: this file and board.json (port, board_id, optional host,
tabs, routes) are tracked; data/, inbox/ and outbox/ are git-ignored.

Agent side. No command here records an answer: only the board page does, through POST /api/answer.
  ensure [--tab T]             start this home's board when it is not answering, then print one line:
                               board: http://127.0.0.1:<port>/ · N open · A new answers · M new notes
                               (a warning goes to stderr when Docker is present and board.json states no `host`)
  serve                        run the board in the foreground (`ensure` starts this detached)
  url                          print the board's address
  add-decision TITLE BODY value=Label... [--details FILE] [--tech FILE] [--tab T] [--replaces ID] [CARD]
  add-plan PLAN_FILE TITLE [--table ROWS.json] [--tech FILE] [--item NAME] [--tab T] [CARD]
  add-send DRAFT_FILE TITLE --to ADDR [--cc ADDR] [--subject TEXT] [--tech FILE] [--item NAME] [--tab T] [CARD]
                               CARD: [--ref WO-NNN] [--where TEXT] [--group close|decision|action|parked];
                               `value=Label*` marks the recommended option
  list [--open] [--tab T]      the cards with their latest answer (locks each answer it shows, so it is no longer new)
  answer-for ID [--tab T]      the card's latest answer as JSON with `valid` and `locked` (exit 1 when none);
                               locks the answer
  close ID OUTCOME [--tab T]   move a card to Closed with what happened
  notes [--tab T]              the owner's notes (marks them read)
  summary [--tab T]            open, unread and not-acted-on counts as JSON (read-only; the waiting view runs it)
  actions [--json] [--tab T]   the owner's open actions from the page (WO-153/S5), marking each read; on a hub --tab T is one repo's
  action-done ID [--rejected REASON] [--tab T]   close one action: applied to the ledger, or rejected with the reason the page shows
  register-tab TAB --repo PATH on a hub: add TAB, routed to the repo at PATH (board.json), and make inbox/ and outbox/TAB/
With --tab T a command sees only that tab's cards and notes; on a hub every repo works in its own tab.

add-plan and add-send store a copy of the file at data/plans/<sha256>.<ext> or data/drafts/<sha256>.<ext>, bind the
card to the full SHA-256 of those exact bytes and print the stored path: dry-run and apply THAT file. A newer card for
the same item (--item, default the file's name) closes the older open one as "replaced by <id>".

Tools load this file BY PATH (importlib.util.spec_from_file_location), never through sys.path, and call:
  approved(kind, key, value, go=None)   the newest card of `kind` whose field `key` equals `value`, when it is not
                                        closed and its latest answer chose the go option (plan: apply, send: send)
                                        against the card's current content and is locked; otherwise None
  consume(card_id, outcome)             close the card BEFORE acting on it, so it never approves twice
  claim(kind, key, value, go, outcome)  approved() and consume() in one step under the board's lock: the card, or
                                        None. Two tools claiming the same approval: exactly one gets it. Use this.
  verify_bytes(card, data)              True only when `data` has exactly the SHA-256 the card bound

The owner answers by pressing an option (saved at once, with the note) or with Save note alone (a note-only answer:
answered, never a go), and may change it until the agent reads it. Reading an answer (`list`, `answer-for`,
`approved()`) LOCKS it: one line in data/read.jsonl, after which the page refuses a new answer to that card. Counting
(`ensure`, the waiting view) never locks.

Every write goes through one cross-process lock (data/.lock): an append, a lock, a close, and the page's check-then-
append of an answer, so an answer and a read, or two closes, never interleave.

Data (data/): cards/<id>.json written by the agent; answers.jsonl, notes.jsonl and actions.jsonl appended only by the board page;
actions-read.jsonl and actions-done.jsonl by `actions` and `action-done`;
read.jsonl (the locks) by the reads above; closed.jsonl by close and consume; plans/ and drafts/ the bound bytes;
read-mark.json, server.json and serve.log are bookkeeping. A card's hash is recomputed from its content on every read, so a card edited after its answer voids that
answer and goes back under Needs you. Files and lines that fail validation are listed on the board, never skipped
silently.

Tabs come from "tabs": [...] in board.json; the default is `decisions` alone, which is always present.

A hub (one board for several repos, each in its own tab; board.json `host` 127.0.0.2, `routes` from register-tab):
seats propose cards by dropping <board dir>/inbox/<name>.json, written under another name and renamed when complete:
{"tab", "title", "body", "options": [{"value", "label"}], "ref"?, "group"?}. The server (and `list`) turns a valid
request into a decision card marked `source: inbox` and moves an invalid one to inbox/rejected/ with a reason (shown as
a problem); a request never answers anything. The owner answers on the page only. The server writes an answer to
outbox/<tab>/<card id>.json once it is a minute old, and that write is the read that locks it; a changed or voided card
loses its file. Nothing in inbox/ or outbox/ is ever a consent.

A repo's own views, data and look (WO-153/S6), three opt-in parts under <board dir>, committed with the repo and never touched by
an upgrade or scaffold: views/<name>.js (name `a-z 0-9 -`, 1-32) is an ES module that exports `meta` and registers the custom
element gb-repo-<name>; the state lists each as `views` ({name, v}) and GET /views/<name>.js serves it from 'self' (no inline or
remote script), so the page puts it in the sidebar and mounts it like an engine view. providers/<name>.py (same names) is run by
the board in its own `python -I -B` process (argument 1 the home, working directory the home; 10 s; one JSON value on stdout, at
most 256 KB), again when the watcher sees a change and at most every 5 s; its output is `state.ext.<name>`, and a crash, a hang
or bad output is an `errors` entry (the last good output stays). views/theme.css is loaded after the engine's styles
(`state.theme` says when it changed). A repo view is repo code in the board's page, trusted like its providers; the contract
(references/owner-board.md) is that it asks for an owner action only through the kit's requestAction. There is no /local/ any more.

Owner actions (WO-153/S5): the owner asks for a change to an order on the page (reprioritize, park with a trigger, unpark, hold,
release, approve for dispatch, add a note, and on an order awaiting accept: accept it, or send it back with a note saying what to
change; WO-183); POST /api/action has the checks an answer has and appends one line to
data/actions.jsonl naming the order and the state the owner saw (its version and the order's hash). The board never writes a
work-order file: the orchestrator reads the actions (`summary` counts the new ones, `actions` lists them and marks them read) and
applies each to the ledger, then closes it with `action-done` (data/actions-done.jsonl; nothing is inferred from the ledger). The
page shows an action as pending until it is closed, and says applied or the rejection reason.

A hub's repos (WO-153/S7): a hub's `routes` name each repo's folder. GET /api/state?tab=T and GET /api/events?tab=T are that repo's
state and stream, built from the repo's own home only (never the board's own, never another repo's); T must be a tab `routes`
lists, else 404. The hub's own state (no `tab`) holds `repos`, one counts-only row per routed repo for the page's `all` view, and
a row whose home cannot be read says why. The stream cap counts every stream of every tab. A repo tab holds none of the hub's
own views, providers, theme or canary. An owner action on a repo's order is asked with its `tab`, checked against that repo's
state and appended to this board's data/actions.jsonl with the tab: `actions --tab T` and `action-done --tab T` are that repo's
orchestrator's. The board writes nothing into a repo.

Live data (WO-153): GET /api/state is the board's own state (cards, notes, tabs, problems) plus the ledger half, built through the
engine's readers (ledger_index, slice, sprint_log, loose_ends): orders with their slices and `depends_on`, resolved orders, sprints,
loose ends, the brain's decision records as metadata, and `errors` (a reader that raised, said and never thrown), with a `version`.
A sprint's Stop card (sprint tab, a `stop` option) is a control: the page's state holds it in `controls`, not in `cards`, and counts and
lists of the owner's cards leave it out; the CLI and the driver still see it as a card.
GET /api/events is a text/event-stream of that state (event `state`, the version as its id, honouring Last-Event-ID), a comment
every 15 s, at most 16 open and a seventeenth gets 503. One watcher thread notices changes in the files the state is built from.
GET /api/stats (WO-281/S8; `?tab=T` on a hub) is the dashboard's figures, read only: see build_stats.
GET /api/order?id=NNN is one order's files as written (a folder order's slices with it), read on request and never part of the
state; a file is read only once its resolved path is inside that repo's work-orders folder.
The readers are found beside this file's repo (the engine's own checkout) or in the installed skill; with none, `errors` says so.
`canary` is {total, at, unrouted}: the engine's canary run in its own process every 5 minutes (the first a few seconds after the start), a
failed run an `errors` entry. `unrouted` is the count of the canary's advisory `unrouted-dispatch` (Agent dispatches of the last 7 days with no model or effort), 0 when it has none.

The page (WO-153/S3): <board dir>/ui/ is the app, an engine file set that scaffold copies beside this file and an upgrade replaces
whole: index.html, app.js and the ES modules and style sheets it imports, views/<name>.js. GET / fills index.html (title, page
token, script nonce); GET /ui/<name>.js|css and /ui/views/<name>.js are served from 'self' by the raw path (no decoding, no `..`).
The page's CSP allows scripts and styles from this origin only (no inline), a fetch to this origin, a frame of this origin.

A named sprint's session (GITOS_SPRINT=1, GITOS_SPRINT_ID, GITOS_SPRINT_HOME) runs in its own worktree: every command there uses the
board of GITOS_SPRINT_HOME (that home's hub, when its board-route.json names one), never the worktree's own copy and data/. When that home is missing, has no board or has a route that cannot be read, board.py refuses (a line naming the home and the fix, exit 2) instead of using the local board.

The honest limit: on a single-user machine the agent runs as the owner, so it could forge a browser request or write
these files itself. The board guards against accidents and against other local pages and programs, not against a
deliberately hostile agent.
"""
from __future__ import annotations

import contextlib
import hashlib
import hmac
import html
import importlib.util
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import socketserver
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.request
from urllib.parse import parse_qs
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import NamedTuple

BOARD_VERSION = 69
DEFAULT_HOST = "127.0.0.1"
PORT_LO, PORT_HI = 8800, 8999
BASE_TABS = ("decisions",)
ACCEPTED_RE = re.compile(r"\d{4}-\d{2}-\d{2}(?!\d)")    # `accepted:` counts only when it starts with a date (flow.py and canary.py hold the same rule)
CONTROL_TAB = "sprint"     # the tab a sprint driver posts its Stop card to
GROUPS = ("close", "decision", "action", "parked")
KINDS = ("decision", "plan", "send")
GO = {"plan": "apply", "send": "send"}
MAX_BODY = 64 * 1024
MAX_NOTE = 4000
INTAKE_KINDS = ("intake-accept", "intake-decline")   # a request about a federation proposal (WO-212): the record's `order` is the proposal's id
ACTION_KINDS = ("severity", "park", "unpark", "hold", "release", "approve", "note", "accept", "send-back") + INTAKE_KINDS
ACTION_SEVERITY = ("critical", "high", "medium", "low")
MAX_OPEN_ACTIONS = 200                               # open owner actions; the next is refused until the orchestrator closes some
ACTIONS_DONE_SHOWN = 20                              # the newest closed actions the state lists (for the toast and the drawer)
ORDER_ID_RE = re.compile(r"^\d{3}$")
PROPOSAL_ID_RE = re.compile(r"^[0-9a-f]{32}$")
PROPOSALS_SHOWN = 50                                 # incoming (pending) and outgoing proposals the state lists, each; the newest first
HASH16_RE = re.compile(r"^[0-9a-f]{16}$")
VERSION_RE = re.compile(r"^[0-9a-f]{6}\.\d{1,9}$")
INBOX_KEYS = ("tab", "title", "body", "options", "ref", "group")
INBOX_BATCH = 20                                     # request files taken per pass
INBOX_EVERY, MIRROR_EVERY, MIRROR_AFTER = 5, 60, 60  # seconds: look at inbox/, mirror, an answer's age before its mirror
ID_RE = re.compile(r"^\d{8}-\d{6}-\d{6}-[0-9a-f]{4}$")
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")
VALUE_RE = re.compile(r"^[a-z0-9_-]{1,32}$")
TAB_RE = re.compile(r"^[a-z][a-z0-9-]{0,23}$")
NAME_RE = re.compile(r"^[a-z0-9-]{1,32}$")            # a repo view's or provider's name
VIEWS_MAX = 32                                       # repo views and providers listed; more are ignored

_LOCK = threading.RLock()
_HELD = threading.local()
LOCK_WAIT = 10.0


class BoardError(Exception):
    """A refused request from the agent side: the CLI prints it and exits 2."""


def set_dir(board_dir) -> None:
    """Point this module at one board directory (default: the one this file sits in, or a named sprint's board: follow_sprint())."""
    global HERE, DATA, CARDS, CONFIG
    HERE = Path(board_dir).resolve()
    DATA = HERE / "data"
    CARDS = DATA / "cards"
    CONFIG = HERE / "board.json"


set_dir(Path(__file__).resolve().parent)

# A named sprint's session (WO-150) runs in its own worktree, whose copy of this board has its own data/. The driver gives the
# main checkout's home as GITOS_SPRINT_HOME: the sprint's cards and page belong to that home's board. The id rule and the
# reserved ids are scripts/compact_restore.py's (this file is copied into every home alone, so it cannot import them).
SPRINT_ID_RE = re.compile(r"[a-z0-9-]{1,32}")
SPRINT_RESERVED_IDS = ("claims", "archive", "stop", "rotate", "busy", "exclusive")


def sprint_board_dir() -> "Path | None":
    """The board directory a named sprint's session must use, or None (no such session, or no home named): GITOS_SPRINT=1, a
    GITOS_SPRINT_ID that is a sprint id and a GITOS_SPRINT_HOME. That home's own routing applies: a hub route in its
    board-route.json leads to the hub's board directory, else it is `<home>/board`. A home that is missing, has no board or has a
    route that cannot be read raises BoardError: a sprint's card never lands on another board (WO-152/S3)."""
    if os.environ.get("GITOS_SPRINT") != "1":
        return None
    sid = os.environ.get("GITOS_SPRINT_ID", "")
    home = os.environ.get("GITOS_SPRINT_HOME", "")
    if not SPRINT_ID_RE.fullmatch(sid) or sid in SPRINT_RESERVED_IDS or not home:
        return None
    fix = "Set GITOS_SPRINT_HOME to the main checkout's .gitos home that holds a board (or unset it outside a sprint)"
    if not Path(home).is_dir():
        raise BoardError(f"GITOS_SPRINT_HOME {home} is not a folder. {fix}")
    try:
        r = route(home)
    except BoardError as e:
        raise BoardError(f"GITOS_SPRINT_HOME {home} has an unusable board route ({e}). {fix}")
    target = Path(r["board"]) if r else Path(home) / "board"
    if not (target / "board.json").is_file():
        raise BoardError(f"GITOS_SPRINT_HOME {home} has no board (no {target / 'board.json'}). {fix}")
    return target


def _os_lock(fd: int, deadline: float) -> None:
    while True:
        try:
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, 0, 0)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except OSError:
            if time.time() > deadline:
                raise BoardError("the board's files are busy (data/.lock held). Try again")
            time.sleep(0.02)


def _os_unlock(fd: int) -> None:
    if os.name == "nt":
        import msvcrt
        os.lseek(fd, 0, 0)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_UN)


@contextlib.contextmanager
def file_lock(wait: float = LOCK_WAIT):
    """The board's one cross-process lock (data/.lock): msvcrt on Windows, flock on POSIX. Re-entrant in a thread, so
    a locked step may call another (claim -> approved -> lock -> append)."""
    with _LOCK:
        if getattr(_HELD, "depth", 0):
            _HELD.depth += 1
            try:
                yield
            finally:
                _HELD.depth -= 1
            return
        DATA.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(DATA / ".lock"), os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
        try:
            _os_lock(fd, time.time() + wait)
            _HELD.depth = 1
            try:
                yield
            finally:
                _HELD.depth = 0
                _os_unlock(fd)
        finally:
            os.close(fd)


def hidden(ch: str) -> bool:
    """A character the owner cannot see: any format character (Cf: bidi marks, zero-width, tag characters) and any
    control character (Cc) but tab, newline and carriage return. clean() and the card warning share this test."""
    cat = unicodedata.category(ch)
    return cat == "Cf" or (cat == "Cc" and ch not in "\t\n\r")


def clean(text) -> str:
    """One printable line: hidden characters (ESC, bidi, zero-width) and line breaks removed, whitespace collapsed."""
    s = "".join(" " if hidden(ch) or unicodedata.category(ch) == "Cc" else ch for ch in str(text))
    return " ".join(s.split())


def home_dir() -> Path:
    return HERE.parent


def now_dt() -> datetime:
    return datetime.now()


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="microseconds")


# ------------------------------------------------------------------ config
def derive_port(home) -> int:
    """The port this home starts from: SHA-256 of its resolved path, folded into 8800-8999."""
    h = hashlib.sha256(str(Path(home).resolve()).encode("utf-8")).hexdigest()
    return PORT_LO + int(h, 16) % (PORT_HI - PORT_LO + 1)


def valid_host(host) -> bool:
    """127.0.0.1 - 127.0.0.254: the loopback addresses a board may bind. A hub leaves 127.0.0.1, which Docker Desktop's
    host gateway forwards a container to, for another one."""
    try:
        ip = ipaddress.IPv4Address(host)
    except ValueError:
        return False
    return isinstance(host, str) and str(ip) == host and ip in ipaddress.ip_network("127.0.0.0/24") \
        and host not in ("127.0.0.0", "127.0.0.255")


def host_of(cfg: dict) -> str:
    return cfg.get("host", DEFAULT_HOST)


def docker_present() -> bool:
    """A `docker` CLI on PATH, or a Docker Desktop install (it forwards a container's host gateway to 127.0.0.1)."""
    desktop = (Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Docker" / "Docker" / "Docker Desktop.exe",
               Path("/Applications/Docker.app"))
    return shutil.which("docker") is not None or any(p.exists() for p in desktop)


def docker_warning(cfg: dict) -> "str | None":
    """The `ensure` warning: board.json states no `host`, so this board listens on 127.0.0.1, and Docker is here, so a container
    can read the page (token included) and answer. None when `host` is stated (127.0.0.1 too) or there is no Docker."""
    if "host" not in cfg and docker_present():
        return ("board: warning: Docker is present and this board listens on 127.0.0.1. A container reaches that address "
                f'through its host gateway. Set "host": "127.0.0.2" in {CONFIG}. Then restart the board')
    return None


def port_free(port: int, host: str = DEFAULT_HOST) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        elif os.name != "nt":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)     # a port in TIME_WAIT is free to a server
        s.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def make_config(board_dir) -> dict:
    """Write <board_dir>/board.json once: the derived port, walked to the first free one, and a random board_id.
    An existing board.json is returned as it is and never rewritten."""
    board_dir = Path(board_dir)
    path = board_dir / "board.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    start = derive_port(board_dir.parent)
    span = PORT_HI - PORT_LO + 1
    for i in range(span):
        port = PORT_LO + (start - PORT_LO + i) % span
        if port_free(port):
            break
    else:
        raise BoardError(f"no free port in {PORT_LO}-{PORT_HI}")
    cfg = {"port": port, "board_id": secrets.token_hex(16)}
    board_dir.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(cfg, indent=2) + "\n").encode("utf-8"))
    return cfg


def load_config() -> dict:
    try:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise BoardError(f"{CONFIG} is missing or unreadable ({type(e).__name__}). The scaffold or an upgrade builds it")
    if not isinstance(cfg, dict) or not isinstance(cfg.get("port"), int) or not 1024 <= cfg["port"] <= 65535 \
            or not isinstance(cfg.get("board_id"), str) or not cfg["board_id"]:
        raise BoardError(f"{CONFIG} needs an integer `port` (1024-65535) and a `board_id`")
    if not valid_host(host_of(cfg)):
        raise BoardError(f"{CONFIG}: `host` must be an address from 127.0.0.1 to 127.0.0.254")
    return cfg


def tabs(cfg: "dict | None" = None) -> tuple:
    try:
        cfg = cfg if cfg is not None else load_config()
    except BoardError:
        return BASE_TABS
    extra = cfg.get("tabs") if isinstance(cfg.get("tabs"), list) else []
    out = list(BASE_TABS)
    for t in extra:
        if isinstance(t, str) and TAB_RE.fullmatch(t) and t not in out:
            out.append(t)
    return tuple(out)


def route(home) -> "dict | None":
    """`<home>/board-route.json` (the one shared reader of it): None when this home keeps its own board (no file, or
    mode `local`); for a hub `{"mode": "hub", "board": <the hub's board dir, absolute>, "tab": <this repo's tab>}`. A file
    that does not parse or lacks what its mode needs raises BoardError."""
    path = Path(home) / "board-route.json"
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    try:
        r = json.loads(raw)
    except ValueError:
        raise BoardError(f"{path} is not JSON")
    if not isinstance(r, dict) or r.get("mode") not in ("local", "hub"):
        raise BoardError(f"{path}: `mode` is `local` or `hub`")
    if r["mode"] == "local":
        return None
    if not isinstance(r.get("board"), str) or not Path(r["board"]).is_absolute() \
            or not isinstance(r.get("tab"), str) or not TAB_RE.fullmatch(r["tab"]):
        raise BoardError(f"{path}: a hub route needs `board` (an absolute path) and `tab` (a-z 0-9 -, 1-24)")
    return r


HOME_DIRS = (".gitos", "outputs/debug", ".pipeline", "docs/agents")   # where a repo's home may be (scaffold.py detect_home, same order)


def routes(cfg: "dict | None" = None) -> dict:
    """A hub's routes as {tab: the repo's root folder}: each `routes` entry of board.json whose tab is one of the board's tabs and
    whose value is an absolute path. {} for a board that routes nothing (not a hub). The only place a tab becomes a folder."""
    try:
        cfg = cfg if cfg is not None else load_config()
    except BoardError:
        return {}
    raw, known = cfg.get("routes"), tabs(cfg)
    if not isinstance(raw, dict):
        return {}
    return {t: Path(p) for t, p in raw.items() if isinstance(t, str) and TAB_RE.fullmatch(t) and t in known
            and isinstance(p, str) and Path(p).is_absolute()}


def repo_home(root: Path) -> "Path | None":
    """The gitos home of a routed repo (its `.gitos/`, else the older homes), or None when the folder has none."""
    for rel in HOME_DIRS:
        if (Path(root) / rel).is_dir():
            return Path(root) / rel
    return None


def _plain_files(folder: Path, suffix: str) -> list:
    """[(name, stat)] of the plain files `<name><suffix>` of `folder` whose name matches NAME_RE, sorted, at most VIEWS_MAX. A
    symbolic link, a directory and any other name are ignored; a missing folder is empty."""
    out = []
    try:
        for p in sorted(folder.iterdir()):
            if p.suffix == suffix and NAME_RE.fullmatch(p.stem) and p.is_file() and not p.is_symlink():
                out.append((p.stem, p.stat()))
    except OSError:
        return out
    return out[:VIEWS_MAX]


def repo_views() -> list:
    """The repo's views: [{name, v}] for each `<board dir>/views/<name>.js` (`v` changes when the file does)."""
    return [{"name": n, "v": f"{st.st_mtime_ns}-{st.st_size}"} for n, st in _plain_files(HERE / "views", ".js")]


def theme_version() -> "str | None":
    """`views/theme.css` as a version string, or None when the repo has none."""
    p = HERE / "views" / "theme.css"
    try:
        st = p.stat()
        return f"{st.st_mtime_ns}-{st.st_size}" if p.is_file() and not p.is_symlink() else None
    except OSError:
        return None


def url(cfg: "dict | None" = None, tab: "str | None" = None) -> str:
    cfg = cfg or load_config()
    return f"http://{host_of(cfg)}:{cfg['port']}/" + (f"#{tab}" if tab else "")


# ------------------------------------------------------------------ files
def valid_answer(e: dict) -> bool:
    """An answer line: an option value, or `option: null` with a non-empty note (a note-only answer)."""
    note = e.get("note", "")
    if not isinstance(note, str):
        return False
    return isinstance(e.get("option"), str) or (e.get("option") is None and "option" in e and bool(note.strip()))


def read_answers(problems: list) -> list:
    out = []
    for n, e in enumerate(read_jsonl("answers.jsonl", ("card", "card_hash"), problems), 1):
        if valid_answer(e):
            out.append(e)
        else:
            problems.append(f"answers.jsonl entry {n} has neither an option nor a note")
    return out


def read_jsonl(name: str, need: tuple, problems: list) -> list:
    """Entries of data/<name> that are objects with string fields `need` and a valid `at`. Each bad line is added to
    `problems` (per call: a threaded server never shares one list between requests)."""
    p = DATA / name
    if not p.is_file():
        return []
    out = []
    with open(p, encoding="utf-8", errors="replace") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                e = None
            if not isinstance(e, dict) or any(not isinstance(e.get(k), str) for k in need + ("at",)) \
                    or not ISO_RE.fullmatch(e["at"]) or ("card" in e and not ID_RE.fullmatch(str(e["card"]))) \
                    or ("card_hash" in e and not SHA_RE.fullmatch(str(e["card_hash"]))):
                problems.append(f"{name} line {n} is malformed")
                continue
            out.append(e)
    return out


def append_jsonl(name: str, entry: dict) -> None:
    """One append of one ASCII line under data/, under the board's lock. A file whose last line was torn (no final
    newline) gets one first, so the new line never merges into it."""
    data = (json.dumps(entry, ensure_ascii=True, sort_keys=True) + "\n").encode("ascii")
    with file_lock():
        path = DATA / name
        if path.is_file() and path.stat().st_size:
            with open(path, "rb") as f:
                f.seek(-1, os.SEEK_END)
                if f.read(1) != b"\n":
                    data = b"\n" + data
        fd = os.open(str(path), os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0), 0o600)
        try:
            os.write(fd, data)
            os.fsync(fd)
        finally:
            os.close(fd)


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_bytes((json.dumps(obj, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
    os.replace(tmp, path)


def content_hash(card: dict) -> str:
    """Full SHA-256 of the card's content (everything but card_hash itself)."""
    body = {k: v for k, v in card.items() if k != "card_hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
                          .encode("ascii")).hexdigest()


def card_problem(c, fn: str, tab_set: tuple) -> "str | None":
    """Why card file `fn` is not a valid card, or None."""
    if not isinstance(c, dict):
        return "not a JSON object"
    if not isinstance(c.get("id"), str) or not ID_RE.fullmatch(c["id"]) or fn != c["id"] + ".json":
        return "its id is malformed or is not its file name"
    if c.get("tab") not in tab_set:
        return f"tab {c.get('tab')!r} is not one of {list(tab_set)}"
    if c.get("kind") not in KINDS:
        return f"kind {c.get('kind')!r} is not one of {list(KINDS)}"
    for k in ("title", "body"):
        if not isinstance(c.get(k), str) or not c[k].strip():
            return f"`{k}` is missing"
    for k in ("details", "tech", "item", "to", "cc", "subject", "file", "ref", "where", "warning", "settled_by", "asked_by", "ruling"):
        if k in c and not isinstance(c[k], str):
            return f"`{k}` is not text"
    if "settled_by" in c and c["settled_by"] != "side-assessor":
        return "`settled_by` is only ever `side-assessor`"
    if "source" in c and c["source"] != "inbox":
        return "`source` is only ever `inbox`"
    if not isinstance(c.get("created"), str) or not ISO_RE.fullmatch(c["created"]):
        return "`created` is not an ISO time with microseconds"
    try:
        datetime.fromisoformat(c["created"])
    except ValueError:
        return "`created` is not a real time"
    opts = c.get("options")
    if not isinstance(opts, list) or not opts or not all(
            isinstance(o, dict) and isinstance(o.get("value"), str) and VALUE_RE.fullmatch(o["value"])
            and isinstance(o.get("label"), str) and o["label"].strip() for o in opts):
        return "`options` must be a non-empty list of {value, label}"
    if len({o["value"] for o in opts}) != len(opts):
        return "two options share a value"
    if any("rec" in o and not isinstance(o["rec"], bool) for o in opts):
        return "an option's `rec` is not true or false"
    if "group" in c and c["group"] not in GROUPS:
        return f"group {c.get('group')!r} is not one of {list(GROUPS)}"
    if c["kind"] in GO and (not isinstance(c.get("sha256"), str) or not SHA_RE.fullmatch(c["sha256"])):
        return "a plan or send card needs the full `sha256` of its file"
    if "table" in c and not (isinstance(c["table"], list) and all(
            isinstance(r, list) and len(r) == 3 and all(isinstance(x, (str, int)) for x in r) for r in c["table"])):
        return "`table` must be rows of [label, count, what goes there]"
    return None


def load_cards(problems: list, tab_set: "tuple | None" = None) -> list:
    """Valid cards, oldest first by their microsecond `created`, each with card_hash recomputed from its content."""
    tab_set = tab_set or tabs()
    cards, seen = [], set()
    if CARDS.is_dir():
        for p in sorted(CARDS.iterdir()):
            if not p.name.endswith(".json"):
                continue
            try:
                c = json.loads(p.read_text(encoding="utf-8"))
            except (ValueError, OSError, UnicodeDecodeError):
                problems.append(f"card file {p.name} is not readable JSON (ignored)")
                continue
            why = card_problem(c, p.name, tab_set)
            if why is None and c["id"] in seen:
                why = "a duplicate id"
            if why:
                problems.append(f"card file {p.name}: {why} (ignored)")
                continue
            seen.add(c["id"])
            c["card_hash"] = content_hash(c)
            cards.append(c)
    return sorted(cards, key=lambda c: (c["created"], c["id"]))


def is_control(c: dict) -> bool:
    """A sprint's Stop card: on the sprint tab, with a `stop` option. A stop is a control on the Sprints view, not a decision: it
    stays a card (the driver reads its answer through `answer-for`) but is not one of the owner's open cards."""
    return c.get("tab") == CONTROL_TAB and any(isinstance(o, dict) and o.get("value") == "stop" for o in c.get("options") or [])


def hide_controls(s: dict) -> dict:
    """The page's state: Stop cards move from `cards` to `controls` (the Sprints view answers them), so no count, tab or list of
    the owner's cards holds one; the sprint tab goes when nothing but Stop cards was on it. The CLI and the driver read `state()`."""
    cards = s["cards"]
    s["controls"] = [c for c in cards if is_control(c)]
    s["cards"] = [c for c in cards if not is_control(c)]
    s["copy"] = copy_text(s["cards"])
    if not any(c["tab"] == CONTROL_TAB for c in s["cards"]):
        s["tabs"] = [t for t in s["tabs"] if t != CONTROL_TAB]
    return s


def copy_text(cards: list) -> str:
    """What Copy my answers puts on the clipboard: one `id -> option | note` line per open card with a valid answer.
    Never a title, never a closed card, never an answer the card no longer matches."""
    lines = []
    for c in cards:
        a = c.get("answer")
        if c.get("status") == "closed" or not a:
            continue
        note = " / ".join(x.strip() for x in str(a.get("note") or "").splitlines() if x.strip())
        lines.append(f"{c['id']} -> {a['option'] if a['option'] is not None else '(note only)'}"
                     + (f" | {note}" if note else ""))
    return "\n".join(lines)


def state() -> dict:
    """Everything the board shows. Status: closed, answered (a valid latest answer) or needs (no answer, or an answer
    given to an earlier version of the card: `voided`)."""
    problems: list = []
    tab_set = tabs()
    cards = load_cards(problems, tab_set)
    ids = {c["id"] for c in cards}
    answers, closed, locks = {}, {}, {}
    for a in read_answers(problems):
        answers[a["card"]] = a
    for c in read_jsonl("closed.jsonl", ("card", "outcome"), problems):
        closed.setdefault(c["card"], c)
    for r in read_jsonl("read.jsonl", ("card", "card_hash", "read_at"), problems):
        locks.setdefault((r["card"], r["at"], r["card_hash"]), r["read_at"])
    out = []
    for c in cards:
        c = dict(c)
        a = answers.get(c["id"])
        c["closed"] = closed.get(c["id"])
        c["answer"] = a if a and hmac.compare_digest(a["card_hash"], c["card_hash"]) else None
        c["voided"] = a if a and c["answer"] is None else None
        c["locked"] = locks.get((c["id"], a["at"], a["card_hash"])) if c["answer"] else None
        c["status"] = "closed" if c["closed"] else ("answered" if c["answer"] else "needs")
        out.append(c)
    for cid in sorted(set(answers) - ids):
        problems.append(f"answers.jsonl names card {cid}, which has no valid card file")
    notes = read_jsonl("notes.jsonl", ("note",), problems)
    try:
        cfg = load_config()
    except BoardError:
        cfg = {}
    return {"cards": out, "notes": notes[-20:], "tabs": list(tab_set),
            "problems": problems + inbox_problems(), "copy": copy_text(out), "name": home_dir().parent.name,
            "where": f"{home_dir().name}/{HERE.name}", "host": host_of(cfg), "port": cfg.get("port", ""),
            "now": iso(now_dt())}


def note_tab(n: dict) -> str:
    """The tab a note was saved on; a note from before tabs belongs to the default tab."""
    return n["tab"] if isinstance(n.get("tab"), str) else BASE_TABS[0]


def note_counts() -> dict:
    out: dict = {}
    for n in read_jsonl("notes.jsonl", ("note",), []):
        out[note_tab(n)] = out.get(note_tab(n), 0) + 1
    return out


def read_mark() -> dict:
    """How many notes of each tab the agent has read (`notes`). Answers need no mark: reading one locks it."""
    try:
        return {t: int(n) for t, n in json.loads((DATA / "read-mark.json").read_text(encoding="utf-8"))["tabs"].items()}
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return {}


def counts(tab: "str | None" = None) -> dict:
    """Open cards, and answers and notes the agent has not read yet (one tab's, or all). Read-only. A new answer is the
    current answer of a card that is not closed and that no read has locked: `answer-for`, `list` or a close each clear
    it."""
    s = state()
    cards = [c for c in s["cards"] if tab in (None, c["tab"])]
    cards = [c for c in cards if not is_control(c)]
    mark = read_mark()
    ap: list = []
    live = [a for a in acts_in_tab(read_actions(ap), tab) if not a["closed"]]
    return {"open": sum(1 for c in cards if c["status"] != "closed"),
            "open_actions": len(live), "new_actions": sum(1 for a in live if not a["read"]),
            "needs": [c for c in cards if c["status"] == "needs"],
            "acted": [c for c in cards if c["status"] == "answered"],
            "new_answers": sum(1 for c in cards if c["status"] == "answered" and not c["locked"]),
            "new_notes": sum(max(0, n - mark.get(t, 0)) for t, n in note_counts().items() if tab in (None, t)),
            "problems": s["problems"] + ap}


def summary(tab: "str | None" = None) -> dict:
    """counts() as plain JSON-ready data, every title cleaned: what the waiting view reads (in a subprocess)."""
    c = counts(tab)
    return {"open": c["open"], "new_answers": c["new_answers"], "new_notes": c["new_notes"],
            "new_actions": c["new_actions"], "open_actions": c["open_actions"],
            "needs": [{"id": x["id"], "title": clean(x["title"]), "voided": bool(x["voided"])} for x in c["needs"]],
            "acted": [{"id": x["id"], "title": clean(x["title"]), "locked": bool(x["locked"])} for x in c["acted"]],
            "problems": [clean(p) for p in c["problems"]]}


def set_mark(tab: "str | None" = None) -> None:
    """Mark the notes read (`notes`): one tab's, or every tab's."""
    mark = read_mark()
    mark.update({t: n for t, n in note_counts().items() if tab in (None, t)})
    write_json(DATA / "read-mark.json", {"tabs": mark})


# ------------------------------------------------------------------ owner actions (WO-153/S5)
def read_actions(problems: list) -> list:
    """Every owner action in data/actions.jsonl, oldest first, as plain dicts: id, order, kind, value, at, version and hash (the
    state the owner saw), stale (the order had changed since), `read` (the orchestrator has listed or closed it) and `closed`
    (None, or {outcome, reason, at}). A line that is not an action is a problem, never skipped silently."""
    acts, ids = [], set()
    for n, e in enumerate(read_jsonl("actions.jsonl", ("id", "order", "kind"), problems), 1):
        v = e.get("value")
        if not (ID_RE.fullmatch(e["id"]) and e["kind"] in ACTION_KINDS and (PROPOSAL_ID_RE if e["kind"] in INTAKE_KINDS else ORDER_ID_RE).fullmatch(e["order"])
                and (v is None or isinstance(v, str)) and e["id"] not in ids):
            problems.append(f"actions.jsonl entry {n} is not an owner action")
            continue
        if e.get("tab") is not None and not (isinstance(e["tab"], str) and TAB_RE.fullmatch(e["tab"])):
            problems.append(f"actions.jsonl entry {n} names a tab that is not a tab")
            continue
        ids.add(e["id"])
        acts.append(e)
    done = {}
    for d in read_jsonl("actions-done.jsonl", ("action", "outcome"), problems):
        if d["outcome"] in ("applied", "rejected"):
            done.setdefault(d["action"], d)
    read = {r["action"] for r in read_jsonl("actions-read.jsonl", ("action",), problems)}
    out = []
    for a in acts:
        d = done.get(a["id"])
        out.append({"id": a["id"], "order": a["order"], "kind": a["kind"], "value": a.get("value"), "at": a["at"], "tab": a.get("tab"),
                    "version": str(a.get("version") or ""), "hash": str(a.get("hash") or ""), "stale": bool(a.get("stale")),
                    "read": a["id"] in read or d is not None,
                    "closed": {"outcome": d["outcome"], "reason": str(d.get("reason") or ""), "at": d["at"]} if d else None})
    return out


def acts_of(acts: list, tab: "str | None") -> list:
    """The actions that belong to one place: `tab` None is the board's own home, a tab is the repo a hub routes it to. An action
    carries the tab it was asked on, so a repo's order is never applied to another home's order of the same number."""
    return [a for a in acts if a["tab"] == tab]


def acts_in_tab(acts: list, tab: "str | None") -> list:
    """The actions a command sees under `--tab`: on a hub, those of that tab (the board's own home is its base tab); on a board
    that routes nothing, every action (there is one home)."""
    if tab is None or not routes():
        return acts
    return [a for a in acts if (a["tab"] or BASE_TABS[0]) == tab]


def order_hash(order: dict) -> str:
    """The state of one order as the owner sees it: 16 hex of its content (everything the state holds for it but this hash)."""
    body = {k: v for k, v in order.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("ascii")).hexdigest()[:16]


def action_flags(acts: list, order_ids: set) -> tuple:
    """The orders the owner holds and the ones approved for dispatch, from the actions the orchestrator closed as applied (oldest
    first; a later release or park undoes). The ledger has no field for either, so the record of what was applied is it."""
    held, approved = set(), set()
    for a in acts:
        if not a["closed"] or a["closed"]["outcome"] != "applied":
            continue
        o, k = a["order"], a["kind"]
        if k == "hold":
            held.add(o)
        elif k == "release":
            held.discard(o)
        elif k == "approve":
            approved.add(o)
        elif k == "park":
            held.discard(o)
            approved.discard(o)
    return sorted(held & order_ids), sorted(approved & order_ids)


def work_landed(o: dict) -> bool:
    """Whether an order's work has landed, the rule the page has too (store.js): a `landed` stamp, or at least one slice landed and
    every other slice landed or dropped."""
    live = [x for x in o.get("slices", []) if x["state"] != "dropped"]
    return bool(o.get("landed") or (live and all(x["state"] == "landed" for x in live)))


def landed_orders(st: dict) -> list:
    """The open orders, not held, whose work has landed (`work_landed`)."""
    held = set(st.get("held", []))
    out = []
    for o in st.get("orders", []):
        if o.get("status") == "parked" or o["id"] in held:
            continue
        if work_landed(o):
            out.append(o)
    return out


def awaiting_orders(st: dict) -> list:
    """The orders waiting on the owner's acceptance: landed and not yet accepted (`accepted` in the front matter). One that is also
    owed something (`pending`) is still in the list: the caller decides whether the owner can accept it."""
    return [o for o in landed_orders(st) if not o.get("accepted")]


def accepted_orders(st: dict) -> list:
    """The orders the owner has accepted that are not resolved yet: they wait on the orchestrator, not on the owner."""
    return [o for o in landed_orders(st) if o.get("accepted")]


def awaiting_accept(tab: "str | None" = None) -> "int | None":
    """How many orders wait on the owner's accept now (`ensure` prints it): awaiting, owed nothing (`pending:`) and with no accept
    or send-back already asked and open. Read from the ledger like the page's state is; None when reading it raised."""
    try:
        rt = routes()
        t = tab if tab in rt else None
        home = repo_home(rt[t]) if t else home_dir()
        if home is None or engine_scripts() is None:
            return 0                                   # no ledger to read: the page's `errors` says why, and there is nothing to accept
        st = build_orders(home, [])
        acts = acts_of(read_actions([]), t)
        st["held"], _ = action_flags(acts, {o["id"] for o in st["orders"]})
        busy = {a["order"] for a in acts if not a["closed"] and a["kind"] in ("accept", "send-back")}
        return sum(1 for o in awaiting_orders(st) if not o.get("pending") and o["id"] not in busy)
    except Exception:
        return None


def action_view(acts: list) -> dict:
    """What the live state says of the actions: the open ones, and the newest closed ones (the page toasts when one closes)."""
    opened = [{k: a[k] for k in ("id", "order", "kind", "value", "at", "version", "hash", "stale", "read")} for a in acts if not a["closed"]]
    closed = sorted((a for a in acts if a["closed"]), key=lambda a: a["closed"]["at"], reverse=True)[:ACTIONS_DONE_SHOWN]
    shut = [{**{k: a[k] for k in ("id", "order", "kind", "value", "at")}, "outcome": a["closed"]["outcome"],
             "reason": a["closed"]["reason"], "doneAt": a["closed"]["at"]} for a in closed]
    return {"actions": opened, "actionsDone": shut}


def action_line(a: dict) -> str:
    """One open action as the orchestrator reads it: the order, what is asked, the state the owner saw."""
    v = clean(a["value"] or "")
    if a["kind"] in INTAKE_KINDS:
        what = "accept: author a native work-order, then `federation.py intake --accept ID --work-order NNN`" if a["kind"] == "intake-accept" else f"decline, reason: {v}"
        return f"{a['id']}  " + (f"[{a['tab']}] " if a.get("tab") else "") + f"proposal {a['order']}  {what}  (saw state {a['version'] or '-'})  {a['at']}"
    what = {"severity": f"severity -> {v}", "park": f"park until: {v}", "note": f"note: {v}", "accept": "accept (the owner accepts the landed work)",
            "send-back": f"send back: {v}"}.get(a["kind"], a["kind"])
    seen = f"saw state {a['hash'] or '-'} at {a['version'] or '-'}" + (", and the order had changed since" if a["stale"] else "")
    return f"{a['id']}  " + (f"[{a['tab']}] " if a.get("tab") else "") + f"WO-{a['order']}  {what}  ({seen})  {a['at']}"


def need_tab(tab: "str | None", cmd: str) -> None:
    """On a hub every action belongs to one repo's tab (the hub's own home is `--tab decisions`): without one the command would
    close or mark another repo's action."""
    if tab is None and routes():
        raise BoardError(f"{cmd} on a hub needs --tab T (the repo's tab, and --tab {BASE_TABS[0]} is the hub's own home)")


def cmd_actions(rest: list, tab: "str | None" = None) -> int:
    """List the open actions (oldest first) and mark each read: after this `summary` no longer counts them as new."""
    need_tab(tab, "actions")
    as_json = "--json" in rest
    if as_json:
        rest.remove("--json")
    if rest:
        raise BoardError("usage: actions [--json]")
    problems: list = []
    with file_lock():
        acts = [a for a in acts_in_tab(read_actions(problems), tab) if not a["closed"]]
        for a in acts:
            if not a["read"]:
                append_jsonl("actions-read.jsonl", {"action": a["id"], "at": iso(now_dt())})
    if as_json:
        print(json.dumps([{**a, "value": clean(a["value"]) if a["value"] is not None else None} for a in acts], ensure_ascii=True))
    else:
        for a in acts:
            print(action_line(a))
    for p in problems:
        print(f"problem: {clean(p)}", file=sys.stderr if as_json else sys.stdout)
    return 0


def cmd_action_done(rest: list, tab: "str | None" = None) -> int:
    """Close one open action: applied, or rejected with the reason the page shows the owner."""
    need_tab(tab, "action-done")
    reason = take(rest, "--rejected")
    if len(rest) != 1:
        raise BoardError("usage: action-done ID [--rejected REASON]")
    if reason is not None and not clean(reason):
        raise BoardError("--rejected needs the reason the owner will read")
    with file_lock():                          # one close per action, whoever is closing
        got = {a["id"]: a for a in acts_in_tab(read_actions([]), tab)}.get(rest[0])
        if got is None:
            raise BoardError(f"no action {rest[0]}" + (f" in tab {tab}" if tab else ""))
        if got["closed"]:
            raise BoardError(f"action {rest[0]} is already closed ({got['closed']['outcome']})")
        append_jsonl("actions-done.jsonl", {"action": rest[0], "outcome": "applied" if reason is None else "rejected",
                                            "reason": clean(reason or "")[:MAX_NOTE], "at": iso(now_dt())})
    print(f"closed {rest[0]} ({'applied' if reason is None else 'rejected'})")
    return 0


# ------------------------------------------------------------------ agent side
OPENING_CHARS, OPENING_MAX_IDS = 200, 3
OPENING_ID_RE = re.compile(
    r"\b(?:WO|RL)-\d+\b|\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,}\b"
    r"|\b[\w-]+\.(?:py|md|json|jsonl|js|html|css|txt|yml|yaml|toml|sh|ts|cfg|ini)\b"
    r"|[\w.~-]+(?:[/\\][\w.~-]+){2,}")


def opening_warning(title: str, body: str) -> str:
    """One line when the first OPENING_CHARS of the title and body hold more than OPENING_MAX_IDS identifiers (work-order and
    ruling ids, hex runs, file names, paths), else "". The card is still written: this only tells the writer."""
    n = len(OPENING_ID_RE.findall(f"{title} {body}"[:OPENING_CHARS]))
    return (f"warning: this card opens with {n} identifiers (ids, hashes, file names). Open the title and body with one plain "
            "sentence of what changes for the owner. Keep ids and file names in --where / --tech "
            "(owner-board.md, The agent's side)") if n > OPENING_MAX_IDS else ""


def new_card(tab: str, kind: str, title: str, body: str, options: list, details: str = "",
             extra: "dict | None" = None, tech: str = "") -> dict:
    """Write one card. Its `created` is a microsecond time strictly after every existing card's, so the newest card
    for an item is always the last one written."""
    tab_set = tabs()
    if tab not in tab_set:
        raise BoardError(f"tab must be one of {list(tab_set)}")
    if not options:
        raise BoardError("a card needs at least one option")
    with file_lock():                      # the server's inbox pass and a CLI card never pick the same `created`
        problems: list = []
        newest = max((datetime.fromisoformat(c["created"]) for c in load_cards(problems, tab_set)), default=None)
        dt = now_dt()
        if newest is not None and dt <= newest:
            dt = newest + timedelta(microseconds=1)
        cid = dt.strftime("%Y%m%d-%H%M%S-%f") + "-" + secrets.token_hex(2)
        card = {"id": cid, "tab": tab, "kind": kind, "title": title, "body": body, "details": details,
                "options": options, "created": iso(dt)}
        if tech:
            card["tech"] = tech
        card.update(extra or {})
        why = card_problem(card, cid + ".json", tab_set)
        if why:
            raise BoardError(f"card refused: {why}")
        card["card_hash"] = content_hash(card)
        write_json(CARDS / (cid + ".json"), card)
    why = opening_warning(title, body)
    if why:
        print(why, file=sys.stderr)
    return card


def parse_options(args: list) -> list:
    opts = []
    for a in args:
        if "=" not in a:
            raise BoardError(f"option {a!r} must be value=Label")
        v, label = a.split("=", 1)
        rec = label.endswith("*")
        label = label[:-1] if rec else label
        if not VALUE_RE.fullmatch(v) or not label.strip():
            raise BoardError(f"option {a!r}: the value is 1-32 of a-z 0-9 _ - and the label is not empty")
        opts.append(dict({"value": v, "label": label}, **({"rec": True} if rec else {})))
    return opts


def store_bytes(sub: str, src: str) -> tuple:
    """Copy file `src` to data/<sub>/<sha256>.<ext>. -> (sha256, stored path, the bytes). The bytes must be UTF-8 text,
    so what the card shows is what is bound."""
    data = Path(src).read_bytes()
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        raise BoardError(f"{src} is not UTF-8 text. The card could not show exactly the bytes it binds")
    sha = hashlib.sha256(data).hexdigest()
    ext = Path(src).suffix.lstrip(".")
    ext = ext if re.fullmatch(r"[A-Za-z0-9]{1,10}", ext) else "bin"
    dest = DATA / sub / f"{sha}.{ext}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.is_file() or dest.read_bytes() != data:
        dest.write_bytes(data)
    return sha, dest, data


def invisible_warning(text: str) -> dict:
    """{"warning": ...} when the text holds bidi or zero-width characters the owner cannot see, else {}."""
    return {"warning": "this file contains invisible characters (bidi or zero-width)"} if any(map(hidden, text)) else {}


def card_by_id(cid: str, s: "dict | None" = None) -> "dict | None":
    s = s or state()
    return next((c for c in s["cards"] if c["id"] == cid), None)


def consume(cid: str, outcome: str) -> None:
    """Close a card with what happened. A used approval is closed at once, so it never approves a second time."""
    if not isinstance(cid, str) or not ID_RE.fullmatch(cid) or not (CARDS / (cid + ".json")).is_file():
        raise BoardError(f"no card {cid}")
    if not isinstance(outcome, str) or not outcome.strip():
        raise BoardError("close needs an outcome line")
    with file_lock():
        c = card_by_id(cid)
        if c is not None and c["status"] == "closed":
            raise BoardError(f"card {cid} is already closed")
        append_jsonl("closed.jsonl", {"card": cid, "outcome": clean(outcome)[:500], "at": iso(now_dt())})


def replace_older(card: dict) -> list:
    """Close the older open cards of the same kind and tab for the same item as `card`: "replaced by <id>"."""
    done = []
    for c in state()["cards"]:
        if c["id"] != card["id"] and c["tab"] == card["tab"] and c["kind"] == card["kind"] \
                and c.get("item") == card.get("item") and card.get("item") and c["status"] != "closed" \
                and c["created"] < card["created"]:
            consume(c["id"], f"replaced by {card['id']}")
            done.append(c["id"])
    return done


def lock(card: dict) -> "str | None":
    """The agent has read this card's answer: append one line to data/read.jsonl (card, the answer's `at`, its
    card_hash), after which the page refuses a new answer to the card. A voided or missing answer is not locked.
    -> the lock time, or None."""
    a = card.get("answer")
    if not a:
        return None
    with file_lock():
        cur = card_by_id(card["id"])
        ca = cur and cur["answer"]
        if not ca or ca["at"] != a["at"] or ca["card_hash"] != a["card_hash"]:
            return None                                    # a newer answer arrived: it is pending, not this one
        if cur["locked"]:
            return cur["locked"]
        at = max(iso(now_dt()), a["at"])              # a clock stepped back never makes a read older than the answer
        append_jsonl("read.jsonl", {"card": card["id"], "at": a["at"], "card_hash": a["card_hash"], "read_at": at})
        return at


def agent_read(c: dict) -> None:
    """The agent reads a card's answer: it locks. A seat's card (`source: inbox`) is read by the mirror alone, so the
    owner keeps the minute to change an answer the seat has not been given."""
    if c["answer"] and c["status"] != "closed" and c.get("source") != "inbox":
        lock(c)                                    # None when a newer answer arrived: that one is pending


def answer_for(cid: str, tab: "str | None" = None) -> "dict | None":
    """`answer-for`: read (and so lock) a card's answer, then report the answer as it is NOW, never a superseded one.
    `valid` is true only when that answer is locked and its hash matches the card. With `tab`, a card of another tab
    is not found. -> the answer dict, or None."""
    c = card_by_id(cid)
    if not c or tab not in (None, c["tab"]) or not (c["answer"] or c["voided"]):
        return None
    agent_read(c)
    c = card_by_id(cid) or c
    a = c["answer"] or c["voided"]
    valid = bool(c["answer"] and c["locked"] and c["status"] != "closed"
                 and hmac.compare_digest(a["card_hash"], c["card_hash"]))
    return dict(a, note=clean(a.get("note", "")), valid=valid, status=c["status"], locked=c["locked"])


def _newest(cards: list, kind: str, key: str, value, tab: "str | None" = None) -> "dict | None":
    """A seat's card (`source: inbox`) never counts: a tool acts on what its own repo's agent asked, not on a proposal."""
    return next((c for c in reversed(cards) if c["kind"] == kind and c.get(key) == value
                 and c.get("source") != "inbox" and tab in (None, c["tab"])), None)


def approved(kind: str, key: str, value, go: "str | None" = None, tab: "str | None" = None) -> "dict | None":
    """The newest card of `kind` (in `tab`, on a hub) whose `key` field equals `value`, when it is not closed and its
    latest answer chose the go option against the card's current content AND that answer is locked. Otherwise None.
    Reading locks the
    answer it sees, then the card is read again: an answer that arrived in between is pending, and a pending answer
    never authorizes. A note-only answer is never a go; a newer card for the same item always blocks an older one."""
    go = go or GO.get(kind)
    if not go:
        raise BoardError(f"approved() needs go= for kind {kind!r}")
    c = _newest(state()["cards"], kind, key, value, tab)
    if c is None or c["status"] != "answered":
        return None
    lock(c)
    c = _newest(state()["cards"], kind, key, value, tab)
    if c is None or c["status"] != "answered" or not c["locked"]:
        return None
    a = c["answer"]
    if a["at"] > c["locked"]:
        return None                                        # a lock older than the answer it names is not a read of it
    if a["option"] == go and hmac.compare_digest(a["card_hash"], c["card_hash"]):
        return c
    return None


def claim(kind: str, key: str, value, go: "str | None", outcome: str, tab: "str | None" = None) -> "dict | None":
    """approved() and consume() as one step under the board's lock: the approved card, now closed with `outcome`, or
    None. Of two tools claiming the same approval, exactly one gets it. Act only after claim() returns the card."""
    with file_lock():
        c = approved(kind, key, value, go, tab)
        if c is None:
            return None
        consume(c["id"], outcome)
        return c


def verify_bytes(card: dict, data: bytes) -> bool:
    """True only when `data` hashes to exactly the full SHA-256 the card bound."""
    want = card.get("sha256") if isinstance(card, dict) else None
    if not isinstance(want, str) or not SHA_RE.fullmatch(want) or not isinstance(data, (bytes, bytearray)):
        return False
    return hmac.compare_digest(hashlib.sha256(bytes(data)).hexdigest(), want)


def read_table(path: str) -> list:
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    if not isinstance(rows, list):
        raise BoardError("--table is a JSON list of rows")
    for r in rows:
        if isinstance(r, dict):
            r = [r.get("label"), r.get("count"), r.get("what", "")]
        if not (isinstance(r, list) and len(r) == 3 and isinstance(r[0], str) and isinstance(r[1], (int, str))
                and isinstance(r[2], str)):
            raise BoardError("each --table row is {label, count, what} or [label, count, what]")
        out.append(r)
    return out


def text_of(path: str) -> str:
    return Path(path).read_bytes().decode("utf-8", errors="replace")


# ------------------------------------------------------------------ the hub
def same_path(a, b) -> bool:
    return os.path.normcase(str(Path(a).resolve())) == os.path.normcase(str(Path(b).resolve()))


def register_tab(tab: str, repo: str) -> str:
    """On a hub: add `tab` to board.json `tabs`, routed to `repo` in `routes`, and make inbox/ and outbox/<tab>/ (with a
    .gitignore for both). A tab already routed to another repo is refused; the same repo again changes nothing."""
    if not TAB_RE.fullmatch(tab) or tab in BASE_TABS:
        raise BoardError(f"a tab is a-z 0-9 - (1-24, starting with a letter) and not {BASE_TABS[0]!r}")
    if not Path(repo).is_dir():
        raise BoardError(f"--repo {repo} is not a folder")
    where = str(Path(repo).resolve())
    with file_lock():
        cfg = load_config()
        routes = cfg["routes"] if isinstance(cfg.get("routes"), dict) else {}
        if tab in routes and not same_path(routes[tab], where):
            raise BoardError(f"tab {tab!r} is already routed to {routes[tab]}")
        cfg["routes"] = dict(routes, **{tab: where})
        cfg["tabs"] = list(dict.fromkeys([*(cfg["tabs"] if isinstance(cfg.get("tabs"), list) else []), tab]))
        write_json(CONFIG, cfg)
    (HERE / "outbox" / tab).mkdir(parents=True, exist_ok=True)
    (HERE / "inbox").mkdir(exist_ok=True)
    if not (HERE / ".gitignore").exists():
        (HERE / ".gitignore").write_bytes(b"inbox/\noutbox/\n")
    return f"tab {tab} routed to {where}"


def _texts(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _texts(v)
    elif isinstance(x, list):
        for v in x:
            yield from _texts(v)


def request_problem(req) -> "str | None":
    """Why an inbox request is not a decision-card request, or None. A seat proposes a decision card and nothing else:
    no plan or send (the hub cannot bind files it did not receive), no details, no answer. Tab, title, body, options and
    group are then checked as any card is (`new_card`)."""
    if not isinstance(req, dict):
        return "not a JSON object"
    extra = sorted(set(req) - set(INBOX_KEYS))
    if extra:
        return f"unknown field {extra[0]!r}: a request has only {', '.join(INBOX_KEYS)} (a decision card)"
    opts = req.get("options")
    if not isinstance(opts, list) or not all(isinstance(o, dict) and set(o) == {"value", "label"} for o in opts):
        return "`options` must be a list of {value, label}"
    if len(opts) > 10 or any(len(str(x)) > n for x, n in [(req.get("title", ""), 200), (req.get("body", ""), MAX_NOTE),
                                                         (req.get("ref", ""), 40), *[(o["label"], 100) for o in opts]]):
        return "a field is over its size limit (title 200, body 4000, ref 40, 10 options, label 100)"
    if any(hidden(ch) for t in _texts(req) for ch in t):
        return "it holds invisible (bidi, zero-width or control) characters"
    return None


def reject(p: Path, why: str) -> None:
    """Move an invalid request to inbox/rejected/ and say why beside it; `state()` shows each reason as a problem."""
    folder = p.parent / "rejected"
    folder.mkdir(exist_ok=True)
    name = f"{now_dt():%Y%m%d-%H%M%S-%f}-{secrets.token_hex(2)}.json"
    os.replace(p, folder / name)
    (folder / (name + ".reason")).write_text(clean(f"{p.name}: {why}") + "\n", encoding="utf-8")


def ingest_inbox() -> list:
    """Turn each request file in <board dir>/inbox/ into a decision card marked `source: inbox`, or reject it (see
    `reject`). A request only ever creates a card: it carries no answer and none is made. -> the new card ids."""
    inbox = HERE / "inbox"
    try:
        files = sorted(p for p in inbox.iterdir() if p.suffix == ".json")[:INBOX_BATCH]
    except OSError:
        return []
    made = []
    with file_lock():                              # a busy lock raises here, so it never rejects a valid request
        for p in files:
            try:
                if p.is_symlink() or not p.is_file():
                    raise BoardError("not a plain file")
                with open(p, "rb") as f:
                    raw = f.read(MAX_BODY + 1)
                if len(raw) > MAX_BODY:
                    raise BoardError(f"larger than {MAX_BODY} bytes")
                try:
                    req = json.loads(raw.decode("utf-8"))
                except ValueError:
                    raise BoardError("not UTF-8 JSON")
                why = request_problem(req)
                if why:
                    raise BoardError(why)
                card = new_card(req.get("tab"), "decision", req.get("title"), req.get("body"), req["options"],
                                extra=dict({"source": "inbox"}, **{k: req[k] for k in ("ref", "group") if k in req}))
            except (BoardError, OSError) as e:
                reject(p, str(e))
                continue
            p.unlink()
            made.append(card["id"])
    return made


def inbox_problems() -> list:
    """One problem line per rejected request (the owner or the agent clears them by deleting inbox/rejected/)."""
    try:
        reasons = sorted((HERE / "inbox" / "rejected").glob("*.reason"))
    except OSError:
        return []
    out = []
    for p in reasons[:20]:
        try:
            out.append("inbox request rejected: " + clean(p.read_text(encoding="utf-8", errors="replace")[:300]))
        except OSError:
            continue
    return out + ([f"{len(reasons) - 20} more rejected inbox requests"] if len(reasons) > 20 else [])


def mirror(now: "datetime | None" = None) -> list:
    """Write each answered seat card's answer to outbox/<tab>/<card id>.json once the answer is MIRROR_AFTER seconds old.
    Writing the mirror is the read: the answer is locked (read.jsonl) first, so the owner can change a fresh answer until
    then and never after. A mirror whose card changed, was voided or is gone is deleted. -> the ids newly mirrored."""
    cutoff = iso((now or now_dt()) - timedelta(seconds=MIRROR_AFTER))
    cards = {c["id"]: c for c in state()["cards"]}
    for f in (HERE / "outbox").glob("*/*.json"):
        if f.stem not in cards or cards[f.stem]["answer"] is None:
            f.unlink(missing_ok=True)
    done = []
    for c in cards.values():
        if c.get("source") != "inbox" or c["status"] != "answered" or c["answer"]["at"] > cutoff or lock(c) is None:
            continue
        a = c["answer"]
        entry = {"card": dict({k: clean(c[k]) for k in ("title", "ref") if k in c}, id=c["id"], tab=c["tab"]),
                 "card_hash": c["card_hash"], "answer": {"option": a["option"], "note": clean(a.get("note", ""))},
                 "answered_at": a["at"]}
        path = HERE / "outbox" / c["tab"] / f"{c['id']}.json"
        try:
            same = json.loads(path.read_text(encoding="utf-8")) == entry
        except (OSError, ValueError):
            same = False
        if not same:
            write_json(path, entry)
            done.append(c["id"])
    return done


def maintain() -> None:
    """The serving process's housekeeping: look at inbox/ every few seconds, mirror answers once a minute."""
    last = 0.0
    while True:
        try:
            ingest_inbox()
            if time.time() - last >= MIRROR_EVERY:
                mirror()
                last = time.time()
        except Exception as e:                     # one bad pass never ends the loop; the log says why
            print(f"maintain: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        time.sleep(INBOX_EVERY)


# ------------------------------------------------------------------ the live state (WO-153)
STREAM_MAX = 16          # open /api/events streams; the next one is refused with 503
FIRST_WAIT = 5.0         # seconds a stream request waits for the first state of its tab before it is refused with 503
STREAM_TICK = 0.25       # seconds a stream waits on its socket before it looks at the version again
HEARTBEAT = 15           # seconds of silence before a stream sends a comment line
WATCH_EVERY = 0.5        # seconds between the watcher's looks at the files
RESOLVED_SHOWN = 20      # the newest resolved orders listed (their count is exact)
SLICE_REF_RE = re.compile(r"(?:WO-?)?(\d{3})/(S\d+[a-z]?)", re.IGNORECASE)
CANARY_FIRST = 3         # seconds after the server starts before the first canary run
CANARY_EVERY = 300       # seconds between canary runs: it reads the whole home, so the state shows its last answer
CANARY_LIMIT = 120       # seconds a canary run may take before it is stopped and reported
CANARY_ON = os.environ.get("GITOS_BOARD_CANARY") != "0"   # a test that does not want the runs sets it off
CANARY = {"total": None, "at": None, "unrouted": None, "error": None}   # the last run, replaced whole by the canary thread
PROVIDER_LIMIT = 10      # seconds a provider may run before it is stopped and reported
PROVIDER_MAX_OUT = 256 * 1024   # bytes of JSON a provider may print
PROVIDER_EVERY = 5       # seconds between two sets of provider runs, whatever the watcher sees
PROVIDERS = {"ext": {}, "errors": [], "n": 0}   # the last provider runs, replaced whole by the provider thread
ENGINE_SCRIPTS = None    # the engine's scripts folder, when a caller (a test) names it; else found by engine_scripts()
# CI Flow: the engine's flow.py says where each order stands; the board runs it and passes its two JSON values on, unchanged.
FLOW_SCHEMAS = (("status", "gitos.flow.v1"), ("next", "gitos.flow-next.v1"))     # the commands, and the schema each must print
FLOW_LIMIT = 150         # seconds one of them may run: a repo's own report command, run inside it, may take up to two minutes
FLOW_MAX_OUT = 4 * 1024 * 1024      # bytes of JSON it may print
FLOW_GAP = 2.0           # least seconds between two runs for one repo (three times what the last run took, when that is more)
FLOW_EVERY = 60          # seconds after which a looked-at repo is computed again though nothing watched moved (time passes: ages, expiry)
FLOW_LOOKED = 30         # seconds a repo stays looked at after its last state request or stream turn; with none, nothing runs
FLOWS: dict = {}         # home folder -> its last picture {n, state, why, status, next}, replaced whole by that repo's flow thread
FLOW_FILE = "flow.json"  # in the home: the two settings flow.py reads; absent is the defaults
FLOW_SETTINGS = {"done_days": (5, 1, 3650), "workers": (1, 1, 50)}      # key -> (default, least, most), as flow.py bounds them
_ENGINE_MODS: dict = {}


def engine_scripts() -> "Path | None":
    """The engine's `scripts/` folder, which holds the readers this board does not copy: the repo this home sits in when it is
    the engine's own checkout, the checkout this file sits in, else the installed skill. A folder counts only beside a VERSION."""
    here = Path(__file__).resolve()
    for cand in ([Path(ENGINE_SCRIPTS)] if ENGINE_SCRIPTS else
                 [HERE.parent.parent / "scripts", here.parent.parent.parent / "scripts",
                  Path.home() / ".claude" / "skills" / "gitos" / "scripts"]):
        if (cand / "ledger_index.py").is_file() and (cand.parent / "VERSION").is_file():
            return cand
    return None


def engine(filename: str):
    """An engine script, loaded BY PATH once (this file is copied into a home alone, so it cannot import its readers)."""
    mod = _ENGINE_MODS.get(filename)
    if mod is None:
        scripts = engine_scripts()
        if scripts is None:
            raise BoardError("the engine's scripts (ledger_index.py and the other readers) were not found")
        spec = importlib.util.spec_from_file_location("_gitos_board_" + Path(filename).stem.replace("-", "_"), scripts / filename)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _ENGINE_MODS[filename] = mod
    return mod


def _fail(errors: list, section: str, e: Exception, ref: "str | None" = None) -> None:
    errors.append(dict({"section": section}, **({"ref": ref} if ref else {}), error=clean(f"{type(e).__name__}: {e}")[:300]))


def _dep(ref, nnn: str) -> str:
    """A `depends_on` entry as `S1` (a slice of this order), `NNN/S1` (another order's), else as written."""
    m = SLICE_REF_RE.fullmatch(str(ref).strip())
    if not m:
        return clean(ref)
    sid = "S" + m.group(2)[1:].lower()      # the letter of `S9b` stays lower-case, as the slice's own id has it
    return sid if m.group(1) == nnn else f"{m.group(1)}/{sid}"


def _listed(value) -> list:
    """A front-matter value that is a list, or one bare string, as a list."""
    return [value] if isinstance(value, str) and value else value if isinstance(value, list) else []


def run_canary() -> None:
    """Run the engine's canary on this home in its own process and keep its finding count in CANARY. The canary is read-only. A
    run that fails, times out or prints something else is kept as `error`, with the last good `total` left in place."""
    scripts, at = engine_scripts(), iso(now_dt())
    try:
        if scripts is None or not (scripts / "canary.py").is_file():
            raise BoardError("the engine's canary.py was not found")
        r = subprocess.run([sys.executable, "-I", str(scripts / "canary.py"), str(home_dir()), "--json"],
                           **no_window({"capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace", "timeout": CANARY_LIMIT, "stdin": subprocess.DEVNULL}))
        report = json.loads(r.stdout)
        total = report["total"]
        if not isinstance(total, int) or isinstance(total, bool):
            raise ValueError("no finding count in its output")
        items = report.get("dispatch")
        unrouted = sum(it["count"] for it in items if isinstance(it, dict) and it.get("kind") == "unrouted-dispatch"
                       and isinstance(it.get("count"), int)) if isinstance(items, list) else 0
        CANARY.update(total=total, at=at, unrouted=unrouted, error=None)
    except subprocess.TimeoutExpired:
        CANARY.update(error=f"the canary did not finish in {CANARY_LIMIT} s")
    except Exception as e:
        CANARY.update(error=clean(f"{type(e).__name__}: {e}")[:200])


def _no_constant(name: str):
    raise ValueError(f"{name} is not JSON")


def _finite_float(text: str) -> float:
    """A JSON number with a fraction or exponent, refused when it overflows (`1e999` reads as infinity, which no page can parse)."""
    x = float(text)
    if x != x or x in (float("inf"), float("-inf")):
        raise ValueError(f"{text} is not a finite number")
    return x


PROVIDER_PROCS: dict = {}      # the provider processes running now -> their Windows job (or None), for the board's stop
PROVIDER_LOCK = threading.Lock()


def _kernel32():
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype, k.CreateJobObjectW.argtypes = wintypes.HANDLE, [ctypes.c_void_p, wintypes.LPCWSTR]
    k.OpenProcess.restype, k.OpenProcess.argtypes = wintypes.HANDLE, [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    return k


def provider_job(p):
    """Windows: a job object holding provider `p`, so that its whole tree can be ended even after `p` itself has exited (a tree
    walk from a dead parent finds nothing). None elsewhere (the provider is a process group leader there), or when it fails."""
    if sys.platform != "win32":
        return None
    try:
        k = _kernel32()
        job, h = k.CreateJobObjectW(None, None), k.OpenProcess(0x0101, False, p.pid)   # SET_QUOTA | TERMINATE
        ok = bool(job and h and k.AssignProcessToJobObject(job, h))
        if h:
            k.CloseHandle(h)
        if not ok and job:
            k.CloseHandle(job)
        return job if ok else None
    except (OSError, AttributeError, ValueError):
        return None


def no_window(kw: dict) -> dict:
    """`kw` for a subprocess call, with CREATE_NO_WINDOW added to its creationflags on win32 (kept flags stay): a console child of
    a windowless board otherwise flashes a terminal window. Every subprocess call the board makes goes through this."""
    if sys.platform == "win32":
        kw["creationflags"] = kw.get("creationflags", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0x8000000)
    return kw


def kill_provider_tree(p, job=None) -> None:
    """End provider `p` and everything it started: its job (Windows; with none, the engine's `compact_restore.end_tree`, which
    never goes by parent number alone: a later process may hold it) or its process group. What was ended is named in the log."""
    ended = ""
    try:
        if sys.platform == "win32":
            if job:
                _kernel32().TerminateJobObject(job, 1)
                if not getattr(p, "gitos_job_ended", False):       # the runner asks again while a pipe is held: named once
                    ended, p.gitos_job_ended = f"the job of provider process {p.pid}", True
            else:
                restore = engine("compact_restore.py")
                ended = restore.ended_text(restore.end_tree(p.pid))
        else:
            os.killpg(p.pid, 9)
            ended = f"the process group of provider process {p.pid}"
    except Exception as e:                        # no engine beside this board: the provider alone is ended, below
        print(f"providers: only the provider itself could be ended ({type(e).__name__}: {e})", file=sys.stderr, flush=True)
    if ended:
        print(f"{iso(now_dt())} providers: ended {ended} ({Path(sys.executable).name})", file=sys.stderr, flush=True)
    with contextlib.suppress(OSError):
        p.kill()


def stop_providers() -> None:
    """The board's stop: every provider still running, and its tree, is ended."""
    with PROVIDER_LOCK:
        running = list(PROVIDER_PROCS.items())
    for p, job in running:
        kill_provider_tree(p, job)


def run_provider(path: Path, home: Path, halt: "threading.Event | None" = None, args: "list | None" = None,
                 limit: "float | None" = None, cap: "int | None" = None, cwd: "Path | None" = None) -> tuple:
    """One provider in its own `python -I -B -X utf8` process (argument 1 the home, working directory the home, no stdin; its own
    process group or job) with a time limit and a cap on what it may print. A timeout, a flood and the board's stop (`halt`
    set, `stop_providers`) end its whole tree, and so does a provider that exits and leaves a child holding its pipes. A pump
    thread owns its stream: the runner never closes one. -> (value, None) or (None, why). A provider is repo code run with
    the user's rights, like any tool in the home; this keeps its crash, hang, flood or garbage out of the board, it is not a sandbox.
    The engine's flow script runs the same way, with its own `args`, time `limit`, output `cap` and working directory."""
    limit, cap = limit or PROVIDER_LIMIT, cap or PROVIDER_MAX_OUT
    if halt is not None and halt.is_set():
        return None, "the board is stopping"
    own = {"creationflags": 0x200} if sys.platform == "win32" else {"start_new_session": True}   # CREATE_NEW_PROCESS_GROUP
    try:
        p = subprocess.Popen([sys.executable, "-I", "-B", "-X", "utf8", str(path), *(args or [str(home)])], cwd=str(cwd or home),
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **no_window(own))
    except OSError as e:
        return None, f"could not start: {e}"
    job = provider_job(p)
    with PROVIDER_LOCK:
        PROVIDER_PROCS[p] = job
        stopping = halt is not None and halt.is_set()
    if stopping:
        kill_provider_tree(p, job)
    out, err, flood = bytearray(), bytearray(), []

    def pump_out(stream):
        try:
            while True:
                b = stream.read1(65536)
                if not b:
                    return
                if len(out) + len(b) > cap:
                    flood.append(True)
                    kill_provider_tree(p, job)
                    return
                out.extend(b)
        except (OSError, ValueError):
            return
        finally:
            with contextlib.suppress(OSError, ValueError):
                stream.close()

    def pump_err(stream):
        try:
            while True:
                b = stream.read1(4096)
                if not b:
                    return
                err.extend(b)
                del err[:-2000]
        except (OSError, ValueError):
            return
        finally:
            with contextlib.suppress(OSError, ValueError):
                stream.close()

    threads = [threading.Thread(target=pump_out, args=(p.stdout,), daemon=True),
               threading.Thread(target=pump_err, args=(p.stderr,), daemon=True)]
    for t in threads:
        t.start()
    timed_out = False
    try:
        p.wait(timeout=limit)
    except subprocess.TimeoutExpired:
        timed_out = True
        kill_provider_tree(p, job)
        p.wait()
    finally:
        for wait in (0.2 if timed_out else 2, 2):
            end = time.monotonic() + wait
            for t in threads:
                t.join(max(0.0, end - time.monotonic()))
            if not any(t.is_alive() for t in threads):
                break
            kill_provider_tree(p, job)            # a child of the provider still holds a pipe: it goes too
        with PROVIDER_LOCK:
            PROVIDER_PROCS.pop(p, None)
        if job and not any(t.is_alive() for t in threads):
            with contextlib.suppress(OSError, ValueError):
                _kernel32().CloseHandle(job)
    if timed_out:
        return None, f"did not finish in {limit} s"
    if halt is not None and halt.is_set():
        return None, "the board is stopping"
    if flood:
        return None, f"printed more than {cap // 1024} KB"
    if p.returncode != 0:
        return None, f"exited {p.returncode}: {clean(bytes(err).decode('utf-8', 'replace'))[-200:]}"
    try:
        return json.loads(bytes(out).decode("utf-8"), parse_constant=_no_constant, parse_float=_finite_float), None
    except (ValueError, RecursionError) as e:
        return None, f"printed no single JSON value ({clean(str(e))[:80]})"


def run_providers(home: "Path | None" = None, halt: "threading.Event | None" = None) -> None:
    """Run every `<board dir>/providers/<name>.py` (concurrently) and replace PROVIDERS whole: each output is `ext[name]`; a
    provider that fails keeps its last good output (when it has one) and says why in `errors`; a removed one disappears."""
    home, prev = home or home_dir(), PROVIDERS["ext"]
    found = [n for n, _ in _plain_files(HERE / "providers", ".py")]
    ext, errors = {}, []
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=4) as pool:
        got = list(pool.map(lambda n: run_provider(HERE / "providers" / f"{n}.py", home, halt), found))
    if halt is not None and halt.is_set():
        return                                       # the board stopped during the run: its results are not state
    for n, (value, why) in zip(found, got):
        if why is None:
            ext[n] = value
            continue
        if n in prev:
            ext[n] = prev[n]
        errors.append({"section": "provider", "ref": n, "error": clean(f"{why}" + (" (showing its last good output)" if n in prev else ""))[:300]})
    PROVIDERS.update(ext=ext, errors=errors, n=PROVIDERS["n"] + 1)


# ------------------------------------------------------------------ CI Flow
def flow_script() -> "Path | None":
    scripts = engine_scripts()
    return scripts / "flow.py" if scripts is not None and (scripts / "flow.py").is_file() else None


def flow_picture(state: str, why: str = "", status=None, nxt=None) -> dict:
    """The `flow` key of the state: `absent` (no flow script or no home), `reading` (not computed yet), `ok`, or `failed` (`why`
    says how; `status` and `next` then keep the last good picture, when there is one)."""
    return {"state": state, "why": why, "status": status, "next": nxt}


def flow_view(home: "Path | None") -> dict:
    if home is None:
        return flow_picture("absent", "there is no gitos home to read")
    if flow_script() is None:
        return flow_picture("absent", "this engine has no flow script (flow.py)")
    got = FLOWS.get(str(home))
    return flow_picture("reading") if got is None else flow_picture(got["state"], got["why"], got["status"], got["next"])


def flow_count(home: "Path | None") -> int:
    """How many times the picture of `home` has changed: part of a state's signature, so a new picture is built into the state."""
    return FLOWS.get(str(home), {}).get("n", 0)


def flow_clean(x):
    """Every string of the script's value as clean() leaves it (the script cleans too; this is the board's own rule)."""
    if isinstance(x, str):
        return clean(x)
    if isinstance(x, list):
        return [flow_clean(v) for v in x]
    if isinstance(x, dict):
        return {clean(k): flow_clean(v) for k, v in x.items()}
    return x


def flow_problem(value, key: str, schema: str) -> str:
    """Why `value` is not what the page can draw, or ""."""
    if not isinstance(value, dict) or value.get("schema") != schema:
        return f"flow.py {key} did not print {schema}"
    rows = {"status": (("states", ("id",)), ("orders", ("id", "state")), ("unknown", ("id",))), "next": (("acts", ("act", "order")), ("owner", ("order",)))}[key]
    for name, need in rows:
        got = value.get(name)
        if not isinstance(got, list) or not all(isinstance(r, dict) and all(isinstance(r.get(k), str) for k in need) for r in got):
            return f"flow.py {key} printed no usable list of {name}"
    for name in ("settings", "report", "counts") if key == "status" else ("start", "listed"):
        if not isinstance(value.get(name), dict):
            return f"flow.py {key} printed no {name}"
    return ""


def flow_core(picture: dict) -> str:
    """A picture without the times it was taken at: two runs over the same facts are one picture, so no page is redrawn."""
    out = {k: picture[k] for k in ("state", "why")}
    for k in ("status", "next"):
        v = picture[k]
        if v is not None:
            v = {a: b for a, b in v.items() if a != "at"}
            if isinstance(v.get("report"), dict):
                v["report"] = {a: b for a, b in v["report"].items() if a != "at"}
        out[k] = v
    return json.dumps(out, sort_keys=True, ensure_ascii=False)


def flow_records(home: Path) -> tuple:
    """(path, mtime, size) of flow.py's own records in the home (the read verdicts), which lie a folder below what the state's
    signature watches."""
    out: list = []
    _entries(home / "flow-state", out)
    return tuple(out)


def run_flow(rp: "Repo", halt: "threading.Event | None" = None) -> None:
    """Ask flow.py where the orders of `rp` stand and what is next, and keep the answer in FLOWS. The board computes no state of
    its own. A run that fails keeps the last good answer and says why."""
    script = flow_script()
    if script is None:
        return
    got, why = {}, ""
    for key, schema in FLOW_SCHEMAS:
        value, why = run_provider(script, rp.home, halt, args=[key, str(rp.home), "--json"], limit=FLOW_LIMIT, cap=FLOW_MAX_OUT, cwd=rp.root)
        if why is None:
            try:
                why = flow_problem(value, key, schema)
                got[key] = None if why else flow_clean(value)
            except RecursionError:
                why = f"flow.py {key} printed a value nested too deeply"
        else:
            why = f"flow.py {key} {why}"
        if why:
            break
    if halt is not None and halt.is_set():
        return
    prev = FLOWS.get(str(rp.home))
    if why:
        new = flow_picture("failed", clean(why)[:300], *((prev["status"], prev["next"]) if prev else (None, None)))
    else:
        new = flow_picture("ok", "", got["status"], got["next"])
    if prev is None or flow_core(prev) != flow_core(new):
        FLOWS[str(rp.home)] = dict(new, n=flow_count(rp.home) + 1)


def git_dirs(root: Path) -> "tuple | None":
    """(the git folder, the common git folder) of the checkout `root` is in, or None."""
    for d in (root, *root.parents):
        dot = d / ".git"
        try:
            if dot.is_dir():
                git = dot
            elif dot.is_file():
                git = d / dot.read_text(encoding="utf-8").partition("gitdir:")[2].strip()
            else:
                continue
            link = git / "commondir"
            return git, (git / link.read_text(encoding="utf-8").strip() if link.is_file() else git)
        except (OSError, ValueError):
            return None
    return None


def refs_signature(root: Path) -> tuple:
    """(path, mtime, size) of what moves when a branch or a worktree of the repo does: HEAD, the refs and each worktree's HEAD.
    These lie outside the home, so the state's own signature does not see a new commit."""
    dirs = git_dirs(root)
    if dirs is None:
        return ()
    git, common = dirs
    out: list = []
    files = [git / "HEAD", common / "HEAD", common / "packed-refs", common / "reftable" / "tables.list"]
    folders = [common / "refs"]
    while folders:
        folders.extend(_entries(folders.pop(), out))
    files.extend(w / "HEAD" for w in _entries(common / "worktrees", out))
    for f in files:
        try:
            st = f.stat()
            out.append((str(f), st.st_mtime_ns, st.st_size))
        except OSError:
            pass
    return tuple(out)


def build_orders(home: Path, errors: list) -> dict:
    """The open and parked orders with their slices, the newest resolved ones, and the dependencies orders declare. Read through
    ledger_index (orders) and slice (slice files); a file that cannot be read is an error entry, the rest still show."""
    li, sl = engine("ledger_index.py"), engine("slice.py")
    wo, orders, links = home / "work-orders", [], []
    for nnn, f in sorted(li._orders(wo), key=lambda t: t[0]):
        try:
            info = li._info(f)
            meta = info["meta"]
            o = {"id": nnn, "title": clean(info["title"]), "sev": info["severity"],
                 "status": "parked" if li.is_parked(meta) else "open", "trigger": clean(meta.get("trigger", "")) or None,
                 "evidence": clean(meta.get("evidence", "")), "origin": clean(meta.get("origin", "")),
                 "pending": li.pending_text(meta) or None,
                 "landed": clean(meta.get("landed", "")) or None, "path": f.relative_to(home.parent).as_posix(), "slices": []}
            accepted = str(meta.get("accepted", ""))
            if ACCEPTED_RE.match(accepted):   # only when it counts, so the hash of an order without the key does not change
                o["accepted"] = clean(accepted)
            for d in _listed(meta.get("depends_on")):
                m = re.search(r"\d{3}", str(d))
                if m:
                    links.append({"from": m.group(0), "to": nnn})
            if f.name == "order.md":
                for num, p, m in sl.list_slices(f.parent):
                    name = p.stem.split("-", 1)[1] if "-" in p.stem else p.stem
                    o["slices"].append({"id": f"S{num}", "title": clean(name.replace("-", " ")),
                                        "state": clean(m.get("status") or "proposed"),
                                        "dependsOn": [_dep(d, nnn) for d in _listed(m.get("depends_on"))]})
            orders.append(o)
        except Exception as e:
            _fail(errors, "orders", e, f.relative_to(home).as_posix())
    done = sorted(li._orders(wo / "resolved"), key=lambda t: t[0], reverse=True)
    resolved = []
    for nnn, f in done[:RESOLVED_SHOWN]:
        try:
            info = li._info(f)
            resolved.append({"id": nnn, "title": clean(info["title"]), "sev": info["severity"],
                             "released": li.released(info["meta"]) or None, "path": f.relative_to(home.parent).as_posix()})
        except Exception as e:
            _fail(errors, "orders", e, f.relative_to(home).as_posix())
    parked = sum(1 for o in orders if o["status"] == "parked")
    return {"orders": orders, "links": links, "resolved": resolved, "engine": li._engine_version(home),
            "counts": {"open": len(orders) - parked, "parked": parked, "resolved": len(done)}}


def live_sprints(home: Path) -> frozenset:
    """The sprints whose driver is running now: a named sprint's id from a live claim, "" for a live exclusive sprint."""
    gs, cr = engine("gitos-sprint.py"), engine("compact_restore.py")
    live = {c["sprint"] for _, c, _, _ in gs.all_claims(home) if c and cr.record_alive(c)}
    excl, _ = gs.read_exclusive(home)
    return frozenset(live | ({""} if excl and cr.record_alive(excl) else set()))


def build_sprints(home: Path, cards: list, errors: list) -> list:
    """Each sprint with a log: state (running, closing, stopped, or stale when its log says running and no driver is), the
    orders it touched, its latest records and its open Stop card. Read through sprint_log and the driver's own claim reader."""
    sl, gs = engine("sprint_log.py"), engine("gitos-sprint.py")
    root, live = home / "sprint", live_sprints(home)
    try:
        named = sorted(d.name for d in root.iterdir() if d.is_dir() and sl.valid_id(d.name))
    except OSError:
        named = []
    claims = [(ref, c) for ref, c, _, _ in gs.all_claims(home) if c]
    open_cards = {c["id"] for c in cards if c["status"] != "closed"}
    out = []
    for sid in ([""] if (root / "log.jsonl").is_file() else []) + named:
        try:
            recs, folder = sl.read_records(home, sid), root / sid
            if not recs and sid not in live:
                continue
            refs = [m.group(1) for r in recs for m in [re.search(r"WO-?(\d+)", str(r.get("ref", "")))] if m]
            refs += [ref[3:] for ref, c in claims if c["sprint"] == sid]
            last_start = max((i for i, r in enumerate(recs) if r["kind"] == "start"), default=-1)
            stopped = any(r["kind"] in ("stop", "error") for r in recs[last_start + 1:])
            state_ = "stopped" if stopped else (("closing" if (folder / "STOP").is_file() else "running") if sid in live else "stale")
            try:
                card = (folder / "stop-card.id").read_text(encoding="utf-8").strip()
            except OSError:
                card = ""
            out.append({"id": sid, "name": sid or "exclusive", "exclusive": not sid, "state": state_,
                        "orders": list(dict.fromkeys(refs)),
                        "current": next((clean(r["ref"]) for r in reversed(recs) if r.get("ref")), None),
                        "started": recs[0].get("t") if recs else None, "last": recs[-1].get("t") if recs else None,
                        "message": clean(recs[-1].get("msg", "")) if recs else "",
                        "stopCard": card if card in open_cards else None,
                        "recent": [{"t": r.get("t"), "kind": r["kind"], "ref": clean(r.get("ref", "")), "msg": clean(r.get("msg", ""))}
                                   for r in recs[-8:]]})
        except Exception as e:
            _fail(errors, "sprints", e, sid or "exclusive")
    return out


def build_loose_ends(home: Path) -> dict:
    rows = engine("loose_ends.py").rows_of(home)
    return {"count": len(rows), "rows": [{k: clean(r[k]) for k in ("id", "added", "source", "item", "state")} for r in rows]}


def build_records(home: Path, errors: list) -> list:
    """The brain's decision records as metadata only: title (front matter, else the file name), description, date, status,
    superseded-by. The page body is never kept."""
    li, out = engine("ledger_index.py"), []
    folder = home / "brain" / "wiki" / "decisions"
    for f in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        try:
            meta = li.parse_front_matter(f.read_text(encoding="utf-8", errors="replace"))[0]
            out.append({"slug": f.stem, "title": clean(meta.get("title") or f.stem), "description": clean(meta.get("description", "")),
                        "date": clean(meta.get("updated") or meta.get("date") or "") or None, "status": clean(meta.get("status", "")),
                        "supersededBy": clean(meta.get("superseded_by", "")) or None})
        except Exception as e:
            _fail(errors, "records", e, f.name)
    return out


def build_proposals(home: Path, errors: list) -> dict:
    """The federation proposals of this repo as METADATA ONLY (WO-212): {"proposals": {"incoming": [...], "outgoing": [...]}}, or
    {} when the repo is not federated (no `federation.json`: no key, so no view). Read in this process from `federation.py`'s own
    readers (`list_intake` stops at the proposal's header, so no body is ever read; `outbound_view` reads this repo's own
    outbox) and taken through its human rendering, because the machine one withholds the sender's name and the title, which are
    what the owner reads. A reader that fails is an entry in `errors` and an empty list. The board never accepts or declines."""
    fed = engine("federation.py")
    if fed.read_federation(home) is None:
        return {}
    unq = lambda x, n=200: clean(x)[:n].strip('"')                  # the engine's rendering delimits a foreign span with quotes; the page marks it itself
    day = lambda x: clean(x)[:10]
    out: dict = {"incoming": [], "outgoing": []}
    try:
        view = fed.emit_human(fed.list_intake(home))
        for p in sorted(view["pending"], key=lambda x: x.get("age_seconds", 0))[:PROPOSALS_SHOWN]:
            out["incoming"].append({"id": p["proposal_id"], "from": unq(p["sender_name"], 60), "title": unq(p["title"]), "filed": day(unq(p["filed"])),
                                    "ageDays": None if p.get("age_seconds") is None else p["age_seconds"] // 86400, "overdue": bool(p.get("overdue")),
                                    "registered": bool(p.get("sender_registered")), "state": "pending"})
        for m in view["marked"][:PROPOSALS_SHOWN]:
            out["incoming"].append({"id": m["proposal_id"], "from": unq(m["sender_name"], 60), "title": unq(m["title"]), "filed": "", "ageDays": None,
                                    "overdue": False, "registered": True, "state": clean(m["state"])[:20]})
        out["malformed"] = len(view["malformed"])
    except Exception as e:
        _fail(errors, "proposals", e, "intake")
    try:
        for r in fed.emit_human(fed.outbound_view(home))[:PROPOSALS_SHOWN]:
            secs = fed.age_seconds(r.get("sent"))
            out["outgoing"].append({"id": r["proposal_id"], "to": unq(r.get("target_name", ""), 60), "title": unq(r.get("title", "")), "sent": day(r.get("sent", "")),
                                    "ageDays": None if secs is None else int(secs // 86400), "unseen": bool(r.get("unseen")), "state": "error" if r.get("error") else "delivered"})
    except Exception as e:
        _fail(errors, "proposals", e, "outbox")
    return {"proposals": out}


def work_state(home: "Path | None", cards: list, tab: "str | None" = None, missing: str = "") -> dict:
    """What the live state holds beside the board's own cards (WO-153). Each part is read through the engine's reader of that
    file; a part that raises is an entry in `errors` and stays empty, never an exception. `tab` None is the board's own home;
    a hub's repo tab (WO-153/S7) reads only that repo's `home` (None, with `missing` saying why, when it has none) and holds
    none of the board's own views, providers, theme or canary, and only the actions asked on that tab."""
    errors: list = []
    out = {"orders": [], "links": [], "resolved": [], "engine": "", "counts": {"open": 0, "parked": 0, "resolved": 0},
           "sprints": [], "looseEnds": {"count": 0, "rows": []}, "records": [], "errors": errors,
           "canary": {"total": CANARY["total"], "at": CANARY["at"], "unrouted": CANARY["unrouted"]}, "actions": [], "actionsDone": [], "held": [], "approved": [],
           "actionProblems": [], "flow": flow_view(home)}      # its own key, never on the orders: order_hash covers each whole order
    if tab is None:
        out.update(views=repo_views(), theme=theme_version(), ext=dict(PROVIDERS["ext"]))
        errors.extend(PROVIDERS["errors"])
    else:
        out.update(views=[], theme=None, ext={}, canary={"total": None, "at": None})
    acts: list = []
    try:
        acts = acts_of(read_actions(out["actionProblems"]), tab)
        out.update(action_view(acts))
    except Exception as e:
        _fail(errors, "actions", e)
    if tab is None and CANARY["error"]:
        errors.append({"section": "canary", "error": CANARY["error"]})
    if home is None:
        out["repoError"] = missing
        errors.append({"section": "home", "error": missing})
        return out
    if engine_scripts() is None:
        errors.append({"section": "engine", "error": "the engine's scripts (ledger_index.py and the other readers) were not found"})
        return out
    for name, fn in (("orders", lambda: build_orders(home, errors)), ("sprints", lambda: {"sprints": build_sprints(home, cards, errors)}),
                     ("looseEnds", lambda: {"looseEnds": build_loose_ends(home)}), ("records", lambda: {"records": build_records(home, errors)}),
                     ("proposals", lambda: build_proposals(home, errors))):
        try:
            out.update(fn())
        except Exception as e:
            _fail(errors, name, e)
    for o in out["orders"]:
        o["hash"] = order_hash(o)
    out["held"], out["approved"] = action_flags(acts, {o["id"] for o in out["orders"]})
    return out


def repo_counts(st: dict, tab: str) -> dict:
    """What the hub's `all` view shows of one repo, from that repo's own state: counts only. The statuses are the page's (store.js
    derive): an order is parked, held, awaiting acceptance (`work_landed`), or by its slices in progress, ready
    (a slice can start) or waiting; one with no slice waits on an open order it depends on, else it is ready. `awaiting` counts
    those awaiting acceptance that are not held (L32): open, not parked, not held, work landed, and not accepted."""
    orders = {o["id"]: o for o in st.get("orders", [])}
    held = set(st.get("held", []))
    n = {"open": 0, "active": 0, "ready": 0, "waiting": 0, "parked": 0, "awaiting": 0}
    for oid, o in orders.items():
        if o["status"] == "parked":
            n["parked"] += 1
            continue
        n["open"] += 1
        sl = {x["id"]: x for x in o["slices"]}
        if work_landed(o):
            if oid not in held and not o.get("accepted"):
                n["awaiting"] += 1      # L32 (WO-195): the page's `awaiting` (store.js derive): landed, not held, not accepted
            continue
        if oid in held:
            continue
        if sl:
            states = [("ready" if all(sl.get(d, {}).get("state") == "landed" for d in x["dependsOn"]) else "waiting")
                      if x["state"] == "proposed" else x["state"] for x in sl.values()]
            k = "active" if any(t in ("in-progress", "implemented") for t in states) else "ready" if "ready" in states else "waiting"
        else:
            k = "waiting" if any(l["to"] == oid and l["from"] in orders for l in st.get("links", [])) else "ready"
        n[k] += 1
    return dict(n, sprints=sum(1 for x in st.get("sprints", []) if x["state"] in ("running", "closing")),
                needs=sum(1 for c in st.get("cards", []) if c["tab"] == tab and c["status"] == "needs"),
                errors=len(st.get("errors", [])))


def repo_row(tab: str, root: Path, kid: "Live | None") -> dict:
    """One repo of the hub's `all` view: its tab and name, and (from its own state, which is built from its own home only) its
    counts, or the reason its home cannot be read. A repo that fails says so in its row; the others are built as usual."""
    row = {"tab": tab, "name": clean(root.name or str(root))[:60]}
    if kid is None:
        return row
    try:
        ver, text = kid.cur                      # the kid's last state, read without waiting: its own watcher builds it
        if not ver:
            return dict(row, ok=False, error="reading")
        st = json.loads(text)
        if st.get("repoError"):
            return dict(row, ok=False, error=clean(st["repoError"])[:300])
        return dict(row, ok=True, error=None, **repo_counts(st, tab))
    except Exception as e:
        return dict(row, ok=False, error=clean(f"{type(e).__name__}: {e}")[:300])


RULING_HEAD = re.compile(r"^## (RL-\d{4}-\d{2}-\d{2}-\d+) (\w+) (\S+)[ \t]*$", re.M)
RULING_ASK = re.compile(r"^- Ask: \S+(?: \(([^,)]*), from ([^,)]*), sent ([^)]*)\))?", re.M)
RULING_OWNER = re.compile(r"^- Owner:[ \t]*(.*(?:\n[ \t]+.*)*)", re.M)


def rulings_of(home: "Path | None") -> list:
    """Every ruling in the home's record (`assessments/rulings/*.md`, written by side_assessor.py record-ruling), newest first:
    {id, word, ref, kind, from, at, overridden, owner}. Read only; a missing folder or an unreadable file adds nothing."""
    out: list = []
    try:
        files = sorted((home / "assessments" / "rulings").glob("*.md")) if home is not None else []
    except OSError:
        return out
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        heads = list(RULING_HEAD.finditer(text))
        for i, m in enumerate(heads):
            body = text[m.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)]
            ask, owner = RULING_ASK.search(body), RULING_OWNER.search(body)
            note = " ".join(owner.group(1).split()) if owner else ""
            out.append({k: clean(str(v))[:120] for k, v in (
                ("id", m.group(1)), ("word", m.group(2)), ("ref", m.group(3)),
                ("kind", ask.group(1) if ask and ask.group(1) else ""), ("from", ask.group(2) if ask and ask.group(2) else ""),
                ("at", ask.group(3) if ask and ask.group(3) else ""), ("owner", note))}
                | {"overridden": bool(note) and not note.lower().startswith("not overridden")})
    return sorted(out, key=lambda r: r["id"], reverse=True)


def build_state(live: "Live | None" = None) -> dict:
    """The full live state: the board's own state (cards, notes, tabs, problems; unchanged) plus the ledger half of the board's own
    home. On a hub (`hub`) it also holds `repos`, one row per routed repo with counts only (WO-153/S7); a repo's orders are in its
    own tab's state (build_tab_state), never here."""
    s = state()
    s.update(work_state(home_dir(), s["cards"]))
    hide_controls(s)
    s["problems"] = s["problems"] + s.pop("actionProblems")
    rt = routes()
    s["rulings"] = rulings_of(home_dir())
    s.update(hub=bool(rt), tab=None, repos=[repo_row(t, rt[t], live.kid(t) if live is not None else None) for t in tabs() if t in rt])
    return s


def build_tab_state(tab: str) -> dict:
    """The live state of one routed repo's tab: the board's cards and notes (one board, one owner), and the ledger half built from
    that repo's home only (`routes()[tab]`); nothing of the board's own home, views, providers or canary. A repo whose folder or
    home is gone is a state with `repoError` and no orders."""
    s = state()
    root = routes().get(tab)
    home = repo_home(root) if root is not None else None
    if root is None:
        why = f"{tab} is not a tab this board routes to a repo"
    elif not root.is_dir():
        why = f"the repo folder {root} cannot be read"
    else:
        why = f"{root} has no gitos home (.gitos, outputs/debug, .pipeline or docs/agents)"
    s.update(work_state(home, s["cards"], tab=tab, missing=why))
    s["rulings"] = rulings_of(home)
    hide_controls(s)
    s["problems"] = s["problems"] + s.pop("actionProblems")
    rt = routes()
    s.update(hub=True, tab=tab, name=clean(root.name if root is not None else tab),
             where=(home.relative_to(root).as_posix() if home is not None and root is not None else ""),
             repos=[{"tab": t, "name": clean(rt[t].name or str(rt[t]))[:60]} for t in tabs() if t in rt])
    return s


def _entries(path: Path, out: list) -> list:
    """Add (path, mtime, size) of each entry of `path` to `out`; -> its sub-directories. A missing folder adds nothing."""
    subs = []
    try:
        with os.scandir(path) as it:
            for e in it:
                try:
                    st = e.stat()
                except OSError:
                    continue
                out.append((e.path, st.st_mtime_ns, st.st_size))
                if e.is_dir():
                    subs.append(Path(e.path))
    except OSError:
        pass
    return subs


def _home_signature(home: Path, out: list) -> tuple:
    """Add (path, mtime, size) of what a ledger home's state is built from to `out` (the home, its work-orders and their slices,
    resolved, the sprint folders and claims, the brain's decision pages, the rulings record); -> which sprint drivers are alive."""
    for d in (home, home / "work-orders" / "resolved", home / "sprint" / "claims", home / "brain" / "wiki" / "decisions", home / "assessments" / "rulings",
              home / "intake", home / "intake" / "accepted", home / "intake" / "declined", home / "outbox"):
        _entries(d, out)
    for d in _entries(home / "work-orders", out):
        if d.name != "resolved":
            _entries(d, out)
            _entries(d / "slices", out)
    for d in _entries(home / "sprint", out):
        _entries(d, out)
    try:
        return tuple(sorted(live_sprints(home))) if (home / "sprint").is_dir() else ()
    except Exception:
        return ("?",)


def tab_signature(tab: str) -> tuple:
    """What one repo tab's state is built from: the board's cards and data, and that repo's home only."""
    out: list = []
    for d in (HERE, DATA, CARDS, HERE / "inbox" / "rejected"):
        _entries(d, out)
    root = routes().get(tab)
    home = repo_home(root) if root is not None else None
    alive = _home_signature(home, out) if home is not None else ()
    return tuple(out), alive, str(home or ""), flow_count(home)


def hub_signature(live: "Live") -> tuple:
    """watch_signature(), and on a hub the version each repo tab's state is at (so a change in one repo's home changes the hub's
    `all` view). It reads each tab's last version without waiting (a tab's own watcher builds it), so a repo whose home stalls
    never holds the hub."""
    sig = watch_signature()
    rt = routes()
    return sig + (tuple((t, live.kid(t).cur[0]) for t in sorted(rt)),) if rt else sig


def watch_signature() -> tuple:
    """Everything the live state is built from, as (path, mtime, size) of the files and folders it reads: the work-orders and
    their slices, INDEX and loose ends, the sprint folders, the brain's decision pages, the board's cards and data; plus which
    sprint drivers are alive, how many provider runs have finished and what the last canary run said. A change anywhere in it is a reason to build again (the new state may still equal the old one)."""
    out: list = []
    for d in (HERE, DATA, CARDS, HERE / "views", HERE / "providers", HERE / "inbox" / "rejected"):
        _entries(d, out)
    alive = _home_signature(home_dir(), out)
    return tuple(out), alive, PROVIDERS["n"], flow_count(home_dir()), tuple(CANARY.values())


class Live:
    """The live state of this board, shared by every request and stream: built once per change, by one watcher thread (or by a
    `/api/state` request that finds the files changed since the last build). `version` is `<boot>.<n>`, bumped only when the
    state itself differs from the last build (its `now` aside), and never repeated by a restarted server."""

    def __init__(self, build=None, signature=None, every: "float | None" = None, root: "Live | None" = None, tab: "str | None" = None):
        self.root = root or self                     # a hub's repo tab is a Live of its own under the hub's (see kid)
        self.build = build or (lambda: build_state(self))
        self.signature = signature or (lambda: hub_signature(self))
        self.every = every or WATCH_EVERY
        self.lock, self.sig, self.cmp = threading.Lock(), None, None
        self.cur = ("", "")                          # (version, the state as JSON text): replaced whole, read without the lock
        self.boot, self.n = (root.boot if root else secrets.token_hex(3)), 0
        self.halt, self.thread, self.canary, self.provider = threading.Event(), None, None, None
        self.tab, self.flow, self.looked = tab, None, 0.0    # looked: when a request last asked for this state (see look)
        self.slots, self.streams = threading.Lock(), 0
        self.kids, self.kids_lock = {}, threading.Lock()

    def kid(self, tab: str) -> "Live | None":
        """The live state of one routed repo's tab (a hub), built from that repo's home only and started on first use; None for a
        tab this board does not route. Every kid shares this one's boot, stream slots and version counter, so a version names
        one state of one tab and the 16-stream cap counts across the hub."""
        if self.root is not self or tab not in routes():
            return None
        with self.kids_lock:
            k = self.kids.get(tab)
            if k is None:
                k = self.kids[tab] = Live(build=lambda t=tab: build_tab_state(t), signature=lambda t=tab: tab_signature(t),
                                          every=self.every, root=self, tab=tab)
                if not self.halt.is_set():
                    k.start()
            return k

    def bump(self) -> int:
        """The next version number: one counter for the hub and all its tabs."""
        with self.root.slots:
            self.root.n += 1
            return self.root.n

    def refresh(self) -> tuple:
        """Build when the watched files changed (and the first time). -> (version, JSON text). A build that raises keeps the
        last state with an error entry and is tried again at the next look."""
        with self.lock:
            sig = self.signature()
            if sig == self.sig and self.cur[0]:
                return self.cur
            try:
                body, failed = self.build(), False
            except Exception as e:
                body, failed = json.loads(self.cur[1]) if self.cur[1] else {}, True
                body["errors"] = [x for x in body.get("errors", []) if x.get("section") != "state"]
                _fail(body["errors"], "state", e)
            body.pop("version", None)
            cmp = json.dumps({k: v for k, v in body.items() if k != "now"}, ensure_ascii=False)
            if cmp != self.cmp or not self.cur[0]:
                self.cmp = cmp
                body["version"] = f"{self.boot}.{self.bump()}"
                self.cur = (body["version"], json.dumps(body, ensure_ascii=False))
            self.sig = None if failed else sig
            return self.cur

    def start(self) -> None:
        with self.slots:
            if self.thread is None:
                self.thread = threading.Thread(target=self._watch, name="board-watcher", daemon=True)
                self.thread.start()
                self.flow = threading.Thread(target=self._flow, name="board-flow", daemon=True)
                self.flow.start()
                if self.root is not self:
                    return                           # a repo tab has no canary and no providers: those are the board's own
                if CANARY_ON:
                    self.canary = threading.Thread(target=self._canary, name="board-canary", daemon=True)
                    self.canary.start()
                self.provider = threading.Thread(target=self._provide, name="board-providers", daemon=True)
                self.provider.start()

    def _watch(self) -> None:
        while not self.halt.wait(self.every):
            try:
                self.refresh()
            except Exception as e:                   # one bad look never ends the watcher; the log says why
                print(f"watcher: {type(e).__name__}: {e}", file=sys.stderr, flush=True)

    def look(self) -> None:
        """A request or a stream asked for this state: its CI Flow picture is wanted for the next FLOW_LOOKED seconds."""
        self.looked = time.monotonic()

    def _flow(self) -> None:
        """This repo's flow.py, off the watcher's thread and only while the state is looked at: again when the files the state is
        built from, flow.py's records or the repo's git refs have moved, else every FLOW_EVERY seconds; never within FLOW_GAP of the last run."""
        seen, ran, due = None, 0.0, 0.0
        while not self.halt.wait(self.every):
            now = time.monotonic()
            if now - self.looked > FLOW_LOOKED or now < due or flow_script() is None:
                continue
            try:
                rp = settings_repo(self.tab)
                sig = self.sig
                key = (sig[:2] if isinstance(sig, tuple) else None, flow_records(rp.home), refs_signature(rp.root))
                if key == seen and now - ran < FLOW_EVERY:
                    continue
                seen, ran = key, now
                run_flow(rp, self.halt)
                due = time.monotonic() + max(FLOW_GAP, 3 * (time.monotonic() - now))
            except Exception as e:                   # one bad pass (a tab with no home) never ends the thread; the log says why
                print(f"flow: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
                due = time.monotonic() + FLOW_EVERY

    def _canary(self) -> None:
        """The canary, off the watcher's thread (a run takes seconds): after a short wait, then every CANARY_EVERY seconds."""
        wait = CANARY_FIRST
        while not self.halt.wait(wait):
            run_canary()
            wait = CANARY_EVERY

    def _provide(self) -> None:
        """The providers, off the watcher's thread (a run takes up to PROVIDER_LIMIT s): run them once the watcher has built a
        state, and again whenever the files it watches have changed, but not within PROVIDER_EVERY seconds of the last run."""
        seen, last = None, -PROVIDER_EVERY
        while not self.halt.wait(self.every):
            sig = self.sig
            key = sig[:2] if isinstance(sig, tuple) else None     # the files and the live sprints, not the runs' own count
            if key is None or key == seen or time.monotonic() - last < PROVIDER_EVERY:
                continue
            seen, last = key, time.monotonic()
            try:
                run_providers(halt=self.halt)
            except Exception as e:                   # one bad pass never ends the thread; the log says why
                print(f"providers: {type(e).__name__}: {e}", file=sys.stderr, flush=True)

    def stop(self) -> None:
        self.halt.set()
        for k in list(self.kids.values()):
            k.halt.set()
        if self.root is not self:
            return
        stop_providers()                             # a provider still running is ended with its tree

    def ready(self, wait: "float | None" = None) -> bool:
        """True once this Live holds a state, and on a hub once each of its tabs does. The watchers build them: wait for that for at
        most `wait` s (FIRST_WAIT) without taking any lock (a repo whose home stalls holds its own). A tab with no state by then is a
        "reading" row of the hub, not a reason to hold the hub. A Live with no watcher builds its first state here."""
        end = time.monotonic() + (FIRST_WAIT if wait is None else wait)
        for k in ([self] + [self.kid(t) for t in sorted(routes())] if self.root is self else [self]):
            if k is None or k.cur[0]:
                continue
            if k.thread is None:
                k.refresh()
            while not k.cur[0] and time.monotonic() < end and not k.halt.wait(0.05):
                pass
        return bool(self.cur[0])

    def take_slot(self) -> bool:
        if self.root is not self:
            return self.root.take_slot()             # one cap for the hub, whatever tab a stream is on
        with self.slots:
            if self.streams >= STREAM_MAX:
                return False
            self.streams += 1
            return True

    def free_slot(self) -> None:
        if self.root is not self:
            return self.root.free_slot()
        with self.slots:
            self.streams -= 1


# ------------------------------------------------------------------ the page (WO-153/S3)
# The page is the app in <board dir>/ui/ (index.html, app.js and the modules it imports, the style sheets). This file serves
# them as static files from 'self' and fills three placeholders in index.html: the title, the page token and the nonce of the
# script tags. Nothing else is served from there: a name is matched on the raw path (no decoding, no `..`).
UI_FILE_RE = re.compile(r"((?:views/)?[a-z0-9-]{1,40})\.(js|css)")
UI_TYPES = {"js": "text/javascript; charset=utf-8", "css": "text/css; charset=utf-8"}
UI_MISSING = ("<!doctype html><meta charset=utf-8><title>Owner board</title><body>"
              "<h1>The board's page files are missing</h1><p>This board.py expects its page in a <code>ui/</code> folder beside it, "
              "and there is none. Run the engine's upgrade (<code>scaffold.py</code>) so it copies <code>ui/</code> next to "
              "board.py.</p></body>")


def page_csp(nonce: str) -> str:
    """The board page's policy: scripts and styles only from this origin (modules need 'self'; the nonce is on the entry tags),
    no inline style, a fetch only back to this origin, no frame at all, never framed itself."""
    return (f"default-src 'none'; script-src 'self' 'nonce-{nonce}'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def ui_file(rel: str) -> "bytes | None":
    """A file of ui/ named by the raw path after `/ui/`: only `name.js|css` or `views/name.js|css` of [a-z0-9-]; else None."""
    m = UI_FILE_RE.fullmatch(rel)
    if not m:
        return None
    folder, _, name = f"{m.group(1)}.{m.group(2)}".rpartition("/")
    folder = HERE / "ui" / folder if folder else HERE / "ui"
    try:
        if name not in os.listdir(folder) or not (folder / name).is_file():   # a device name (nul.js, con.css) is no file of ui/
            return None
        return (folder / name).read_bytes()
    except OSError:
        return None


def repo_file(rel: str) -> "tuple[bytes, str] | None":
    """A file of the repo's own `views/` named by the raw path after `/views/`: `<name>.js` of a listed view, or `theme.css`;
    else None (no decoding, no `..`, no sub-folder, no other file). -> (bytes, content type)."""
    if rel == "theme.css":
        if theme_version() is None:
            return None
        name, ctype = "theme.css", UI_TYPES["css"]
    else:
        m = re.fullmatch(r"([a-z0-9-]{1,32})\.js", rel)
        if not m or m.group(1) not in [n for n, _ in _plain_files(HERE / "views", ".js")]:
            return None
        name, ctype = rel, UI_TYPES["js"]
    try:
        return (HERE / "views" / name).read_bytes(), ctype
    except OSError:
        return None



# ------------------------------------------------------------------ settings (WO-174)
# The Settings tab reads each section from its owning script and writes only through that script's CLI; the board never
# opens a settings file itself. A save re-reads first (a value changed underneath is refused with the current one), writes via
# the script, re-reads after, and appends one audit line per changed field to data/settings-audit.jsonl.
SETTINGS_LIMIT = 30      # seconds an owning script may run
SETTINGS_MAX_OUT = 512 * 1024
MEASURE_LIMIT = 90       # seconds `claude -p "/context"` may run
CLAUDE_CMD = None        # the argv prefix that starts the client; None finds `claude` on PATH (a selftest sets a fake)
SETTINGS_SECTIONS = ("lenses", "models", "local", "sessions", "windows", "managed", "federation", "harness", "cleanup", "flow", "readonly")
GROUP_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,39}")
SKILL_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")
LENS_KEY_RE = re.compile(r"(repo|global):([A-Za-z0-9][A-Za-z0-9._-]{0,79})")
CHOICE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
HARNESS_NAMES = ("claude", "codex")
SESSION_ROLES = ("sprint", "orchestrator", "assessor")
WINDOW_ROLES = ("orchestrator", "assessor")                 # the managed windows (WO-173): a sprint is not a window
WINDOW_ACTIONS = ("rotate", "quiet", "wake")
SESSION_KEYS = ("autocompact", "effort", "model", "delegate", "remote_control")
SESSION_VALUE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:\[\]/-]{0,79}")


LOCAL_MACHINE = ("enabled", "base_url", "model", "api_key", "thinking", "max_tier", "slots", "max_turns", "timeout_s", "context_window", "compact_at", "close_when_done")   # the local-model keys every repo on this machine shares (WO-192)
SETTINGS_MACHINE = {"lenses": ("global_dir", "global_found"), "federation": ("known_groups",), "readonly": ("board",), "local": LOCAL_MACHINE}   # the data keys one machine shares: the same under any tab


class Repo(NamedTuple):
    """The repo a settings request acts on: its hub tab (None: the board's own home), its root folder and its gitos home. Every read, save and
    owning-script call takes one, so none can fall back to the board's own home."""
    tab: "str | None"
    root: Path
    home: Path


def own_repo() -> Repo:
    return Repo(None, home_dir().parent, home_dir())


def settings_repo(tab: "str | None") -> Repo:
    """The repo `?tab=T` names: a tab a hub routes to a repo with a home. No tab is the board's own home. Anything else is refused."""
    if tab is None:
        return own_repo()
    root = routes().get(tab)
    if root is None:
        raise SettingsRefused(404, "That tab is not a repo this board routes to.")
    home = repo_home(root)
    if home is None:
        raise SettingsRefused(503, "That repo has no gitos home, so there is nothing to read or change.")
    return Repo(tab, root, home)


def query_tab(path: str) -> "str | None":
    """The one `tab` of a request's query, None when it has none; a repeated, blank or malformed one is a 400."""
    q = path.partition("?")[2]
    want = parse_qs(q, keep_blank_values=True).get("tab") if q else None
    if want is None:
        return None
    if len(want) != 1 or not TAB_RE.fullmatch(want[0]):
        raise SettingsRefused(400, "tab must be one tab name")
    return want[0]


class SettingsRefused(Exception):
    """A settings request the board refuses: an HTTP code, a message and extra fields for the reply."""
    def __init__(self, code: int, msg: str, **extra):
        super().__init__(msg)
        self.code, self.msg, self.extra = code, msg, extra


def owner_run(rp: "Repo", script: str, args: list, allow: tuple = (0,), limit: int = SETTINGS_LIMIT, stdin_text: "str | None" = None) -> str:
    """One owning script, in its own process, over the repo `rp` names (its root is the working folder). Returns stdout; a failure raises SettingsRefused with the
    script's own sentence. `stdin_text` is what the script reads on stdin (a secret travels this way, never in `args`); otherwise stdin is closed."""
    scripts = engine_scripts()
    if scripts is None or not (scripts / script).is_file():
        raise SettingsRefused(503, f"the engine's {script} was not found")
    stdin_kw = {"stdin": subprocess.DEVNULL} if stdin_text is None else {"input": stdin_text.encode("utf-8")}
    try:
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(scripts / script), *args], **no_window({"capture_output": True, "timeout": limit,
                           **stdin_kw, "cwd": str(rp.root)}))   # -X utf8: a Windows console code page cannot print every character a setting holds
    except (OSError, subprocess.TimeoutExpired) as e:
        raise SettingsRefused(503, clean(f"{script} did not run: {type(e).__name__}: {e}")[:300])
    out = r.stdout[:SETTINGS_MAX_OUT].decode("utf-8", "replace")
    if r.returncode not in allow:
        err = clean(r.stderr.decode("utf-8", "replace") or out)[:400]
        raise SettingsRefused(422, err or f"{script} refused the change (exit {r.returncode})")
    return out


def repo_version(rp: "Repo", version: str) -> str:
    """A page's version for one repo: a repo tab's version also hashes the tab, so a page read under one repo is stale under another."""
    return version if rp.tab is None else _digest([rp.tab, version])


def settings_raw(section: str, rp: "Repo") -> tuple:
    """(data, version) from the owning script's JSON; `version` hashes the script's own output (and a repo tab), which is what a save
    compares. A failed or unreadable read raises SettingsRefused (the panel shows it and disables save)."""
    data, version = settings_raw_of(section, rp)
    return data, repo_version(rp, version)


def settings_raw_of(section: str, rp: "Repo") -> tuple:
    root = str(rp.root)
    if section == "lenses":
        # L35 (WO-195): pass the home the board resolved, not the root: lenses.py only finds a home named `.gitos` inside its argument, so a legacy home (outputs/debug, .pipeline, docs/agents) would otherwise be missed.
        out = owner_run(rp, "lenses.py", ["status", str(rp.home), "--json"])
    elif section == "models":
        out = owner_run(rp, "model_optimization.py", ["status", root, "--json"])
    elif section == "readonly":
        return settings_raw_readonly(rp)
    elif section == "flow":
        return settings_raw_flow(rp)
    elif section in ("local", "sessions", "windows", "managed", "federation", "harness", "cleanup"):
        try:
            return {"local": settings_raw_local, "sessions": settings_raw_sessions, "windows": settings_raw_windows, "managed": settings_raw_managed, "federation": settings_raw_federation,
                    "harness": settings_raw_harness, "cleanup": settings_raw_cleanup}[section](rp)
        except SettingsRefused as e:
            raise SettingsRefused(503 if e.code == 422 else e.code, e.msg)    # a read that failed is shown, never an error of the request
    else:
        raise SettingsRefused(404, "no such settings section")
    try:
        data = json.loads(out)
    except ValueError:
        raise SettingsRefused(503, f"the {section} script printed something that is not JSON")
    if not isinstance(data, dict):
        raise SettingsRefused(503, f"the {section} script printed something that is not a JSON object")
    if section == "lenses" and data.get("error"):
        raise SettingsRefused(503, clean(data["error"])[:300])
    if section == "models":     # what Claude Code last reported about the lead moves with every dispatch: it is no change of the setting
        return data, _digest({k: v for k, v in data.items() if k != "claude_lead"})
    return data, hashlib.sha256(out.strip().encode("utf-8")).hexdigest()[:16]


def _json_of(out: str, what: str) -> dict:
    try:
        data = json.loads(out)
    except ValueError:
        raise SettingsRefused(503, f"{what} printed something that is not JSON")
    if not isinstance(data, dict):
        raise SettingsRefused(503, f"{what} printed something that is not a JSON object")
    return data


def _digest(x) -> str:
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("ascii")).hexdigest()[:16]


def flow_file(rp: "Repo") -> dict:
    """The home's flow.json as an object, {} when there is none. A link, or a file that is not a JSON object, is refused: it is
    shown, and nothing is saved over it."""
    path = rp.home / FLOW_FILE
    if not os.path.lexists(path):
        return {}
    if inside(path, rp.home.resolve()) is None:
        raise SettingsRefused(503, f"{FLOW_FILE} is a link, or leads outside this repo's home")
    try:
        data = json.loads(path.read_bytes().decode("utf-8"))
    except (OSError, ValueError, RecursionError) as e:
        raise SettingsRefused(503, clean(f"{FLOW_FILE} cannot be read: {type(e).__name__}: {e}")[:300])
    if not isinstance(data, dict):
        raise SettingsRefused(503, f"{FLOW_FILE} is not a JSON object")
    return data


def settings_raw_flow(rp: "Repo") -> tuple:
    """CI Flow: the two numbers in the home's flow.json. An engine with no flow script has nothing to read them."""
    if flow_script() is None:
        raise SettingsRefused(503, "this engine has no flow script (flow.py), so it has no CI Flow")
    have = flow_file(rp)
    data = {}
    for k, (default, lo, hi) in FLOW_SETTINGS.items():
        v = have.get(k, default)
        data[k] = min(hi, max(lo, v)) if type(v) is int else default     # the form shows what flow.py uses for a hand-edited value
    return dict(data, file=FLOW_FILE), _digest(have)


def settings_raw_readonly(rp: "Repo") -> tuple:
    """What the Settings page shows for reference and never edits: the board's address (and the Docker note), the federation id, the model
    catalog's evidence line and the model-optimization session record. Each part that cannot be read says why; none fails the others."""
    parts = {}
    try:
        cfg = load_config()
        parts["board"] = {"host": host_of(cfg), "port": cfg["port"], "docker": bool(docker_warning(cfg)), "file": "board/board.json"}
    except BoardError as e:
        parts["board"] = {"error": clean(str(e))[:200]}
    try:
        fed = settings_raw_federation(rp)[0]
        parts["federation"] = {"federated": fed["federated"], "id": (fed["config"] or {}).get("id")}
    except SettingsRefused as e:
        parts["federation"] = {"error": clean(e.msg)[:200]}
    try:
        mo = _json_of(owner_run(rp, "model_optimization.py", ["status", str(rp.root), "--json"]), "model_optimization.py status")
        hs = mo.get("harnesses") or {}
        cat = (hs.get("claude") or {}).get("catalog") or {}
        parts["catalog"] = {"enabled": bool(mo.get("enabled")), "source": clean(str(cat.get("source", "")))[:300],
                            "models": sorted(m for m in (cat.get("models") or {}) if isinstance(m, str))[:20],
                            "harnesses": sorted(h for h in hs if isinstance(h, str))[:5]}
    except SettingsRefused as e:
        parts["catalog"] = {"error": clean(e.msg)[:200]}
    try:
        mod = engine("model_optimization.py")
        sess = mod.load_session(rp.home)
        cur = (sess or {}).get("current") or {}
        model, effort = cur.get("model") or {}, cur.get("effort") or {}
        parts["session"] = {"recorded": bool(sess), "harness": (sess or {}).get("harness"), "model": model.get("value"), "effort": effort.get("value"),
                            "source": model.get("source") or effort.get("source")}
    except Exception as e:
        parts["session"] = {"recorded": False, "error": clean(f"{type(e).__name__}: {e}")[:200]}
    return parts, _digest(parts)


def settings_raw_federation(rp: "Repo") -> tuple:
    """Federation from `federation.py status --json`. The version hashes only the config (the status also carries ages that change
    by the second); of the fleet listing only its group names are sent (`known_groups`, for the groups picker)."""
    st = _json_of(owner_run(rp, "federation.py", ["status", str(rp.root), "--home", str(rp.home), "--json"]), "federation.py status")
    cfg = st.get("config") if isinstance(st.get("config"), dict) else None
    if st.get("federated") and cfg is None:
        raise SettingsRefused(503, "federation.py status reported no configuration for a federated repo")
    cfg = {k: cfg.get(k) for k in ("id", "name", "groups", "consultable", "accept_proposals")} if cfg else None
    fleet = (st.get("fleet") or {}).get("groups") if isinstance(st.get("fleet"), dict) else None
    known = {g for g in (fleet if isinstance(fleet, dict) else ()) if isinstance(g, str) and GROUP_RE.fullmatch(g)}
    data = {"federated": bool(st.get("federated")), "config": cfg, "registered": bool((st.get("tenant") or {}).get("registered")),
            "intake_pending": st.get("intake_pending"),
            "known_groups": sorted(known)[:200]}   # the registry's groups, display only (this repo's own are in config)
    return data, _digest({"federated": data["federated"], "config": cfg})


def settings_raw_harness(rp: "Repo") -> tuple:
    """Harness from `harness.py set --json` (the declared switches), `update --json` (pins awaiting review) and `audit --json`
    (the proposals, display only). A repo with no harness.json is shown as such, with saving off."""
    home = str(rp.home)
    st = _json_of(owner_run(rp, "harness.py", ["set", "--home", home, "--json"], allow=(0, 2)), "harness.py set")
    if st.get("error"):
        if st.get("declaration") == "none" and str(st["error"]).startswith("no harness.json"):
            return {"declaration": "none", "adopted": False, "sync_skills": None, "sync_plugins": None, "pins": [], "proposals": []}, _digest("none")
        raise SettingsRefused(503, clean(str(st["error"]))[:300])
    up = _json_of(owner_run(rp, "harness.py", ["update", "--home", home, "--json"]), "harness.py update")
    pins = [{"name": n, "diff": [clean(x)[:200] for x in (d or [])[:40]]} for n, d in sorted((up.get("diffs") or {}).items())
            if isinstance(n, str) and SKILL_NAME_RE.fullmatch(n)]
    au = _json_of(owner_run(rp, "harness.py", ["audit", "--home", home, "--json"]), "harness.py audit")
    proposals = [clean(x)[:300] for x in (au.get("proposals") or []) if isinstance(x, str)][:30]
    data = {k: st.get(k) for k in ("declaration", "adopted", "sync_skills", "sync_plugins")}
    data.update(pins=pins, proposals=proposals)
    return data, _digest({"a": data["adopted"], "s": data["sync_skills"], "p": data["sync_plugins"], "d": data["declaration"], "pins": pins})


CLEANUP_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@-]{0,119}")     # a candidate is a skill or `plugin@marketplace`
CLEANUP_SYNC = {"skills": ("syncClaudeAiSkills", "--accept-sync-skills", "--restore-sync-skills"),
                "plugins": ("syncClaudeAiPlugins", "--accept-sync-plugins", "--restore-sync-plugins")}


def settings_raw_cleanup(rp: "Repo") -> tuple:
    """Context cleanup from `harness.py offer --measure --json` (the gauge) and `audit --json` (candidates ranked by budget reclaimed,
    the two claude.ai sync switches, the MCP servers). Nothing here is ticked; `gitos` is never a candidate (the audit's protected
    list says so and the apply step refuses it again)."""
    home = str(rp.home)
    off = _json_of(owner_run(rp, "harness.py", ["offer", "--measure", "--json", "--home", home]), "harness.py offer")
    au = _json_of(owner_run(rp, "harness.py", ["audit", "--home", home, "--json"], allow=(0, 2)), "harness.py audit")
    if au.get("declaration_error"):
        raise SettingsRefused(503, clean(str(au["declaration_error"]))[:300])
    ms = off.get("measure") if isinstance(off.get("measure"), dict) else {}
    if not ms.get("measured"):
        raise SettingsRefused(503, "the listing could not be measured: " + clean(str(ms.get("reason", "no reason given")))[:200])
    rm = au.get("removal") if isinstance(au.get("removal"), dict) else {}
    cands = []
    for c in rm.get("candidates") or []:
        n = c.get("name")
        if not isinstance(n, str) or not CLEANUP_NAME_RE.fullmatch(n) or n.split("@")[0].split(":")[-1].lower() == "gitos":
            continue
        cands.append({"name": n, "kind": "plugin" if c.get("mechanism") == "enabledPlugins" else "skill", "chars": int(c.get("desc_chars") or 0),
                      "skills": c.get("skill_count"), "synced": n.endswith("@synced")})
    cands.sort(key=lambda c: (-c["chars"], c["name"]))
    sync = {}
    for k, (flag, _a, _r) in CLEANUP_SYNC.items():
        s = (au.get("claude_ai_sync") or {}).get(flag) or {}
        sync[k] = {"on": bool(s.get("on")), "local_false": bool(s.get("local_false")), "state": clean(str(s.get("state", "")))[:120]}
    td = au.get("tool_definitions") or {}
    servers = [{"name": clean(str(s.get("name")))[:80], "tools": int(s.get("tools") or 0), "calls": int(s.get("calls") or 0)}
               for s in td.get("servers") or [] if isinstance(s, dict)][:40]
    ctx = ms.get("context") if isinstance(ms.get("context"), dict) else None
    if ctx:                                       # the client's own token count: a candidate's saving is the tokens /context reports for it
        per = ctx.get("skills") or {}
        for c in cands:
            toks = [v for k, v in per.items() if (k == c["name"] if c["kind"] == "skill" else k.startswith(c["name"].split("@")[0] + ":"))]
            c["tokens"] = sum(toks) if toks else None
        ctx = {k: ctx.get(k) for k in ("at", "model", "window", "used_tokens", "skills_tokens")}
    span = clean(str(rm.get("span", "")))[:400]
    data = {"measure": {k: ms.get(k) for k in ("used_chars", "used_source", "budget_chars", "headroom", "over_budget", "listed")},
            "context": ctx, "window": {"tokens": ms.get("context_window"), "source": clean(str(ms.get("window_source", "")))[:80]},
            "candidates": cands, "protected": ["gitos"], "span": span, "span_short": span.split(";")[0],
            "vouched": bool(rm.get("vouched")),
            "why_not": [clean(str(x))[:200] for x in rm.get("why_not") or []][:5], "sync": sync,
            "mcp": {"servers": servers, "lower_bound": int(td.get("lower_bound") or 0), "deferred": (au.get("tool_search") or {}).get("mode") in ("deferring", "auto")},
            "declaration": au.get("declaration")}
    return data, _digest({"c": [(c["name"], c["chars"]) for c in cands], "s": {k: (v["on"], v["local_false"]) for k, v in sync.items()},
                          "u": data["measure"]["used_chars"], "d": data["declaration"], "m": [(s["name"], s["calls"]) for s in servers],
                          "x": (ctx or {}).get("at")})


def settings_raw_sessions(rp: "Repo") -> tuple:
    """Managed sessions from `gitos_supervisor.py defaults status --json`: the saved rows, the built-ins, and per role the driver's
    own preflight dry run on the effective values (the Check column). The version hashes the saved rows only, so a mapping change
    between open and save shows as a flag, not as a stale page."""
    st = _json_of(owner_run(rp, "gitos_supervisor.py", ["defaults", "status", "--home", str(rp.home), "--json"], allow=(0, 2)), "gitos_supervisor.py defaults status")
    if st.get("error"):
        raise SettingsRefused(503, clean(str(st["error"]))[:300])
    return st, _digest(st.get("rows") or {})


def settings_raw_windows(rp: "Repo") -> tuple:
    """The managed orchestrator and assessor windows from `compact_restore.py windows` (read from the drivers' lock, quiet and rotation
    files). The version hashes what a button acts on (running, quiet, a rotation pending or under way), so a click on a page that is out
    of date is refused and shows the window as it is now."""
    st = _json_of(owner_run(rp, "compact_restore.py", ["windows", "--home", str(rp.home)]), "compact_restore.py windows")
    wins = st.get("windows")
    if not isinstance(wins, dict) or sorted(wins) != sorted(WINDOW_ROLES):
        raise SettingsRefused(503, "compact_restore.py windows did not name both managed windows")
    return st, _digest({r: [bool(w.get(k)) for k in ("running", "quiet", "pending", "rotating", "deferred")] for r, w in sorted(wins.items())})


def settings_sessions_flags(rp: "Repo") -> tuple:
    """(the saved managed-session rows that no longer pass the driver's preflight, why they could not be checked): what a change to the
    model-optimization mapping did to them. A failed read is reported, never a pass."""
    try:
        data, _version = settings_raw("sessions", rp)
    except SettingsRefused as e:
        return [], clean(e.msg)[:200]
    return [{"role": r, "problems": [clean(x)[:300] for x in data["checks"][r]["problems"]]} for r in SESSION_ROLES
            if r in (data.get("rows") or {}) and not data["checks"][r]["ok"]], ""


def settings_read(section: str, rp: "Repo") -> dict:
    """{section, data, version} for the page. The model catalog's evidence text is large and read-only, so it is not sent. The
    model-optimization section also carries `defaults_flags`: the saved managed-session defaults the mapping now refuses."""
    data, version = settings_raw(section, rp)
    out = {"section": section, "data": data, "version": version, "tab": rp.tab, "scope": "mixed" if section in SETTINGS_MACHINE else "repo"}
    if section in SETTINGS_MACHINE:
        out["machine"] = list(SETTINGS_MACHINE[section])
    if section == "models":
        for m in (data.get("harnesses") or {}).values():
            if isinstance(m, dict) and isinstance(m.get("catalog"), dict):
                m["catalog"] = {k: v for k, v in m["catalog"].items() if k != "source"}
        out["defaults_flags"], out["defaults_flags_error"] = settings_sessions_flags(rp)
    return out


def settings_audit(setting: str, old, new, client: dict) -> None:
    append_jsonl("settings-audit.jsonl", dict({"setting": setting, "old": old, "new": new, "at": iso(now_dt()), "source": "board"},
                                              **client))


def settings_save_lenses(body: dict, client: dict, rp: "Repo") -> dict:
    home = str(rp.home)               # L35 (WO-195): the same home the lenses read is given
    cur, version = settings_raw("lenses", rp)
    if body.get("expect") != version:
        raise SettingsRefused(409, "lenses changed since you opened them. Nothing was saved", current=settings_read("lenses", rp))
    enabled, lenses, imports = body.get("enabled"), body.get("lenses", {}), body.get("import", [])
    if (enabled is not None and not isinstance(enabled, bool)) or not isinstance(lenses, dict):
        raise SettingsRefused(400, "enabled must be true or false and lenses an object of lens: on/off")
    if not isinstance(imports, list) or len(imports) > 40 or not all(isinstance(n, str) and SKILL_NAME_RE.fullmatch(n) for n in imports):
        raise SettingsRefused(400, "import is a list of global lens names")
    # a lens is on by its setting, not by whether lenses are enabled at all: a global lens is on when selected, a repo lens unless in repo_off
    rows = {f"{r['layer']}:{r['name']}": (r["name"] in cur.get("global", []) if r["layer"] == "global" else r["name"] not in cur.get("repo_off", []))
            for r in cur.get("active", []) + cur.get("inactive", [])}
    steps, audit = [], []
    here = {r["name"] for r in cur.get("active", []) + cur.get("inactive", []) if r["layer"] == "repo"}
    library = {r["name"] for r in cur.get("active", []) + cur.get("inactive", []) if r["layer"] == "global"}
    for n in dict.fromkeys(imports):                  # "Use in this repo": the script copies the global lens into this repo's agents/
        if n not in library:
            raise SettingsRefused(404, f"not in the global library: {clean(n)[:60]}")
        if n in here:
            raise SettingsRefused(409, f"{clean(n)[:60]} is already a lens of this repo")
        steps.append(["import", "--root", home, n])
        audit.append((f"lenses.import.{n}", "global library only", "copied into this repo"))
    for key, want in lenses.items():
        if not isinstance(key, str) or not LENS_KEY_RE.fullmatch(key) or not isinstance(want, bool):
            raise SettingsRefused(400, "a lens is named layer:name and set to true or false")
        if key not in rows:
            raise SettingsRefused(404, f"no such lens: {key}")
        if rows[key] != want:
            layer, name = key.split(":", 1)
            # a global lens is selected by name; a repo lens is switched off by name (repo_off)
            cmd = ("select" if want else "deselect") if layer == "global" else ("repo-on" if want else "repo-off")
            steps.append([cmd, "--root", home, name])
            audit.append((f"lenses.{key}", rows[key], want))
    if enabled is not None and enabled != cur.get("enabled"):
        steps.insert(0, ["enable" if enabled else "disable", "--root", home])
        audit.insert(0, ("lenses.enabled", cur.get("enabled"), enabled))
    for st in steps:
        owner_run(rp, "lenses.py", st)
    new = settings_read("lenses", rp)                     # after: what the script reports, not what was typed
    for a in audit:
        settings_audit(*a, client)
    return new


def settings_save_models(body: dict, client: dict, rp: "Repo") -> dict:
    root = str(rp.root)
    cur, version = settings_raw("models", rp)
    if body.get("expect") != version:
        raise SettingsRefused(409, "model optimization changed since you opened it. Nothing was saved", current=settings_read("models", rp))
    enabled, harness, choices = body.get("enabled"), body.get("harness"), body.get("choices", {})
    if enabled is not None and not isinstance(enabled, bool):
        raise SettingsRefused(400, "enabled must be true or false")
    if not isinstance(choices, dict):
        raise SettingsRefused(400, "choices must be an object")
    audit, mapping = [], None
    if choices:
        if harness not in HARNESS_NAMES or not isinstance((cur.get("harnesses") or {}).get(harness), dict):
            raise SettingsRefused(400, "name a harness that is configured")
        mapping = json.loads(json.dumps(cur["harnesses"][harness]))
        for name, want in choices.items():
            if not isinstance(name, str) or not CHOICE_RE.fullmatch(name) or name not in mapping.get("choices", {}) \
                    or not isinstance(want, dict) or set(want) - {"model", "effort"} \
                    or not all(isinstance(v, str) and v for v in want.values()):
                raise SettingsRefused(400, f"not a choice of the {harness} mapping, or not a model and effort: {clean(name)[:40]}")
            for k, v in want.items():
                if mapping["choices"][name].get(k) != v:
                    audit.append((f"models.{harness}.choices.{name}.{k}", mapping["choices"][name].get(k), v))
                    mapping["choices"][name][k] = v
    if enabled is not None and enabled != cur.get("enabled"):
        audit.insert(0, ("models.enabled", cur.get("enabled"), enabled))
    if mapping is not None and any(a[0].startswith("models." + str(harness)) for a in audit):
        with tempfile.TemporaryDirectory(prefix="gitos_board_models_") as tmp:
            f = Path(tmp) / "mapping.json"
            f.write_text(json.dumps(mapping), encoding="utf-8")
            try:
                owner_run(rp, "model_optimization.py", ["configure", root, "--harness", harness, "--file", str(f)])
            except SettingsRefused as e:
                raise SettingsRefused(e.code, e.msg.removeprefix("model_optimization: "))
    if enabled is not None and enabled != cur.get("enabled"):
        owner_run(rp, "model_optimization.py", ["enable" if enabled else "disable", root])
    new = settings_read("models", rp)
    for a in audit:
        settings_audit(*a, client)
    return new


# ------------------------------------------------------------------ local model (WO-192/S2)
# The Local model card on the Models page. Everything goes through scripts/local_dispatch.py's CLI (`settings --json --repo HOME`, `set`,
# `test --json`, `status HOME --json`, `stop ORDER HOME`); the board opens neither the machine file nor a run record. The API key is
# write-only: it reaches the script on stdin and is never in an argument list, a reply, a page state, an audit line or a message.
LOCAL_TEST_LIMIT = 200           # seconds the Test may run (its one Messages request waits up to 180)
LOCAL_MODES = ("inherit", "off", "default-local")
LOCAL_RUN_RE = re.compile(r"WO-\d{3,}(?:/S\d+[a-z]?)?")
LOCAL_URL_RE = re.compile(r"https?://[^\s/]+(?:/\S*)?", re.IGNORECASE)
LOCAL_LOG_CHUNK = 128 * 1024     # bytes of a run log one read returns
LOCAL_RUNS_SHOWN = 50
LOCAL_LIVE = ("starting", "running", "lost")      # a run `stop` still acts on
LOCAL_UNSETTABLE = ("max_turns", "timeout_s", "context_window", "compact_at", "close_when_done")     # null in a save removes these from the machine file, so the built-in applies again (L40)
LOCAL_ENDPOINT_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")   # the script's endpoint-name rule, checked here too so a bad name is refused before the CLI is called (WO-255)
LOCAL_ENDPOINT_KEYS = ("base_url", "model", "api_key", "thinking", "max_tier", "slots", "context_window", "compact_at")   # the keys one listed endpoint may carry (the script's ENDPOINT_KEYS)


def local_key_free(text, key: str) -> str:
    """`text` as one printable line with a key this request carried taken out (a script's or a server's message may repeat what it was sent)."""
    s = clean(text)
    return s.replace(key, "***") if key and len(key) >= 3 else s


def local_endpoint_row(r) -> "dict | None":
    """One endpoint row of `settings --json`, reduced to the fields the card shows (WO-255): the name, the values the card shows, `api_key`
    only as `set`/`unset`, and `sources` saying which values are the endpoint's own and which the top level's or the built-in. A row that is
    not shaped like one is dropped; the script's judgement stands — this only strips what the card does not show, and the key with it."""
    if not isinstance(r, dict) or not isinstance(r.get("name"), str) or not LOCAL_ENDPOINT_RE.fullmatch(r["name"]):
        return None
    row = {"name": r["name"]}
    for k in LOCAL_ENDPOINT_KEYS:
        row[k] = ("unset" if r.get(k) in (None, "", "unset") else "set") if k == "api_key" else r.get(k)
    src = r.get("sources") if isinstance(r.get("sources"), dict) else {}
    row["sources"] = {k: v for k, v in src.items() if k in LOCAL_ENDPOINT_KEYS and v in ("own", "top", "default")}
    return row


def settings_raw_local(rp: "Repo") -> tuple:
    """`local_dispatch.py settings --json --repo HOME`, reduced to the fields the card shows. The key is only ever `set` or `unset`, whatever the
    script printed. The version hashes this data, so a save made on a page that is out of date is refused."""
    out = _json_of(owner_run(rp, "local_dispatch.py", ["settings", "--json", "--repo", str(rp.home)]), "local_dispatch.py settings")
    m = out.get("machine") if isinstance(out.get("machine"), dict) else {}
    machine = {k: m.get(k) for k in LOCAL_MACHINE}
    machine["api_key"] = "unset" if m.get("api_key") in (None, "", "unset") else "set"
    repo = out.get("repo") if isinstance(out.get("repo"), dict) else {}
    here = out.get("local_here") if isinstance(out.get("local_here"), dict) else {}
    data = {"configured": bool(out.get("configured")), "machine": machine, "repo": {"mode": repo.get("mode") if repo.get("mode") in LOCAL_MODES else "inherit"},
            "local_here": {"enabled": bool(here.get("enabled")), "automatic": bool(here.get("automatic")), "max_tier": here.get("max_tier")}}
    data["default"] = [k for k in LOCAL_MACHINE if k in (out.get("default") if isinstance(out.get("default"), list) else [])]   # keys at their built-in value (machine shows it)
    eps = out.get("endpoints") if isinstance(out.get("endpoints"), list) else []
    data["endpoints"] = [row for row in (local_endpoint_row(e) for e in eps) if row]   # the pool (WO-255): the implicit `default` row first, then the listed ones, each reduced like the machine
    for k in ("problem", "repo_problem", "endpoint_problem"):
        if isinstance(out.get(k), str) and out[k]:
            data[k] = clean(out[k])[:200]
    return data, _digest(data)


def local_setting(key: str, v):
    """One settable value of the card, as the text `set KEY=VALUE` takes. The script judges the value; this only refuses a wrong kind of value."""
    if key == "enabled":
        if not isinstance(v, bool):
            raise SettingsRefused(400, "enabled must be true or false")
        return "true" if v else "false"
    if key in ("slots", "max_turns", "timeout_s", "context_window", "compact_at", "close_when_done"):
        if isinstance(v, bool) or not isinstance(v, int):
            raise SettingsRefused(400, f"{key} takes a whole number")
        return str(v)
    if key == "thinking" and isinstance(v, int) and not isinstance(v, bool):
        return str(v)
    if not isinstance(v, str) or len(v) > 500 or "\n" in v or "\r" in v:
        raise SettingsRefused(400, f"{key} must be one line of text")
    return v.strip()


def settings_save_local(body: dict, client: dict, rp: "Repo") -> dict:
    """The Local model card: a save (re-read first, written by the script, re-read after, one audit line per field), the Test, or a Stop."""
    action = body.get("action")
    if action == "test":
        return local_test(body, rp)
    if action == "stop":
        return local_stop(body, client, rp)
    if action is not None:
        raise SettingsRefused(400, "action is test or stop, or none for a save")
    cur, version = settings_raw("local", rp)
    if body.get("expect") != version:
        raise SettingsRefused(409, "the local model settings changed since you opened them. Nothing was saved", current=settings_read("local", rp))
    if "endpoint" in body or "endpoint_remove" in body:
        return settings_save_endpoint(body, client, rp, cur)   # WO-255: one endpoint of the pool, added, edited or removed
    extra = set(body) - set(LOCAL_MACHINE) - {"expect", "mode", "clear_key"}
    if extra:
        raise SettingsRefused(400, "not a local model setting: " + ", ".join(sorted(clean(k)[:40] for k in extra)))
    key = body.get("api_key")
    if key is not None and (not isinstance(key, str) or not key.strip()):
        raise SettingsRefused(400, "api_key is a non-empty token. To remove the key, use clear_key")
    key = key.strip() if key else None
    clear = body.get("clear_key")
    if clear is not None and clear is not True:
        raise SettingsRefused(400, "clear_key is true or absent")
    if clear and key:
        raise SettingsRefused(400, "give a new api_key or clear_key, not both")
    pairs, audit, unsets = [], [], []
    for k in LOCAL_MACHINE:
        if k == "api_key" or k not in body:
            continue
        if body[k] is None and k in LOCAL_UNSETTABLE:       # back to the built-in: `set --unset KEY`, a no-op when it is already there
            if k not in cur["default"]:
                unsets.append(k)
                audit.append((f"local.{k}", k))
            continue
        text, now = local_setting(k, body[k]), cur["machine"][k]
        if now is None or text != local_setting(k, now):
            pairs.append(f"{k}={text}")
            audit.append((f"local.{k}", k))
    mode = body.get("mode")
    if mode is not None:
        if mode not in LOCAL_MODES:
            raise SettingsRefused(400, "mode is one of " + ", ".join(LOCAL_MODES))
        if mode != cur["repo"]["mode"]:
            pairs.append(f"mode={mode}")
            audit.append(("local.mode", "mode"))
    for k in unsets:
        pairs += ["--unset", k]
    if key or clear:
        audit.append(("local.api_key", "api_key"))
    if not pairs and not (key or clear):
        return settings_read("local", rp)
    args = ["set", "--repo", str(rp.home), *pairs] + (["--key-stdin"] if (key or clear) else [])
    try:
        owner_run(rp, "local_dispatch.py", args, stdin_text=(key or "") if (key or clear) else None)
    except SettingsRefused as e:
        raise SettingsRefused(e.code, local_key_free(e.msg, key or ""))
    new = settings_read("local", rp)                       # after: what the script reports, not what was typed
    for name, k in audit:
        if k == "api_key":
            old_k, new_k = cur["machine"]["api_key"], new["data"]["machine"]["api_key"]
            settings_audit(name, old_k, "replaced" if key and old_k == new_k == "set" else new_k, client)    # presence only, never the key
        elif k == "mode":
            settings_audit(name, cur["repo"]["mode"], new["data"]["repo"]["mode"], client)
        elif k in LOCAL_UNSETTABLE:                        # a limit at its built-in value is recorded as `default`, not as the number it shows
            settings_audit(name, "default" if k in cur["default"] else cur["machine"][k], "default" if k in new["data"]["default"] else new["data"]["machine"][k], client)
        else:
            settings_audit(name, cur["machine"][k], new["data"]["machine"][k], client)
    return new


def settings_save_endpoint(body: dict, client: dict, rp: "Repo", cur: dict) -> dict:
    """One endpoint of the pool (WO-255): add or edit it (`endpoint`: {name, set: {key: value}, api_key, clear_key}) or remove it
    (`endpoint_remove`: name). Everything goes through `local_dispatch.py set --endpoint NAME KEY=VALUE ...`; a `context_window` or
    `compact_at` sent as null is unset (WO-260: the card shows each value, so clearing one is a change). The board never opens the
    machine file. The key is write-only: it reaches the script on stdin and is never in an argument list, a reply, a page state, an audit
    line or a message. `default` is stored at the top of the machine file and saved by the route above: refused on both routes here."""
    rows = {e["name"]: e for e in cur.get("endpoints", []) if isinstance(e, dict) and e.get("name") != "default"}
    if "endpoint_remove" in body:
        if set(body) - {"expect", "endpoint_remove"}:
            raise SettingsRefused(400, "a remove names only the endpoint to remove")
        name = body["endpoint_remove"]
        if not isinstance(name, str) or not LOCAL_ENDPOINT_RE.fullmatch(name):
            raise SettingsRefused(400, "an endpoint name is 1-32 of [a-z0-9_-], starting with a letter or digit")
        if name == "default":
            raise SettingsRefused(400, "`default` is saved through the top-level settings, and there is nothing to remove")
        if name not in rows:
            raise SettingsRefused(404, f"there is no endpoint named {name}")
        owner_run(rp, "local_dispatch.py", ["set", "--remove-endpoint", name])
        new = settings_read("local", rp)
        settings_audit(f"local.endpoint.{name}.listed", "listed", "removed", client)
        return new
    spec = body.get("endpoint")
    if not isinstance(spec, dict) or set(spec) - {"name", "set", "api_key", "clear_key"}:
        raise SettingsRefused(400, "an endpoint carries its name, the keys to set, and at most one of api_key or clear_key")
    name = spec.get("name")
    if not isinstance(name, str) or not LOCAL_ENDPOINT_RE.fullmatch(name):
        raise SettingsRefused(400, "an endpoint name is 1-32 of [a-z0-9_-], starting with a letter or digit")
    if name == "default":
        raise SettingsRefused(400, "`default` is saved through the top-level settings, not as a listed endpoint")
    want = spec.get("set", {})
    if not isinstance(want, dict) or set(want) - (set(LOCAL_ENDPOINT_KEYS) - {"api_key"}):
        raise SettingsRefused(400, "set carries endpoint keys, the key itself excepted: " + ", ".join(k for k in LOCAL_ENDPOINT_KEYS if k != "api_key"))
    key = spec.get("api_key")
    if key is not None and (not isinstance(key, str) or not key.strip()):
        raise SettingsRefused(400, "api_key is a non-empty token. To run keyless, use clear_key")
    key = key.strip() if key else None
    clear = spec.get("clear_key")
    if clear is not None and clear is not True:
        raise SettingsRefused(400, "clear_key is true or absent")
    if clear and key:
        raise SettingsRefused(400, "give a new api_key or clear_key, not both")
    row = rows.get(name)
    pairs, audit, unsets = [], [], []
    for k, v in want.items():
        now = row.get(k) if row else None
        if v is None and k in ("context_window", "compact_at"):     # cleared: `--unset`, a no-op when the endpoint holds none
            if now is not None:
                unsets += ["--unset", k]
                audit.append((f"local.endpoint.{name}.{k}", k))
            continue
        text = local_setting(k, v)                    # the kind check; the script judges the value
        if now is not None and text == local_setting(k, now):
            continue                                  # the value it already resolves to: nothing to write (as the flat card)
        pairs.append(f"{k}={text}")
        audit.append((f"local.endpoint.{name}.{k}", k))
    if key or clear:
        audit.append((f"local.endpoint.{name}.api_key", "api_key"))
    if not pairs and not unsets and not (key or clear):
        return settings_read("local", rp)
    args = ["set", "--endpoint", name, *pairs, *unsets] + (["--key-stdin"] if (key or clear) else [])
    try:
        owner_run(rp, "local_dispatch.py", args, stdin_text=(key or "") if (key or clear) else None)
    except SettingsRefused as e:
        raise SettingsRefused(e.code, local_key_free(e.msg, key or ""))
    new = settings_read("local", rp)                  # after: what the script reports, not what was typed
    after = next((e for e in new["data"]["endpoints"] if isinstance(e, dict) and e.get("name") == name), {})
    for a, k in audit:
        if k == "api_key":
            old_k = row["api_key"] if row else None
            settings_audit(a, old_k, "replaced" if key and old_k == after.get("api_key") == "set" else after.get("api_key"), client)   # presence only, never the key
        else:
            settings_audit(a, row.get(k) if row else None, after.get(k), client)
    return new


def local_test_view(res: dict, key: str) -> dict:
    """One result line of `test --json`, reduced (WO-255): every string the key this request carried is taken out of, the window the server
    reports kept as a number or None, and the endpoint's name when the line carries one (the CLI names it when one endpoint was pinned or
    every endpoint was walked)."""
    models = [local_key_free(x, key)[:200] for x in (res.get("models") or []) if isinstance(x, str)][:50]
    lat, cw = res.get("latency_ms"), res.get("context_window")
    view = {"ok": res.get("ok") is True, "models": models, "model": local_key_free(res.get("model") or "", key)[:200],
            "latency_ms": lat if isinstance(lat, int) and not isinstance(lat, bool) else None,
            "thinking": local_key_free(res.get("thinking", ""), key)[:20], "cap": local_key_free(res.get("cap") or "", key)[:20],
            "context_window": cw if isinstance(cw, int) and not isinstance(cw, bool) and cw > 0 else None,
            "context_source": local_key_free(res.get("context_source") or "", key)[:20],
            "message": local_key_free(res.get("message") or "", key)[:400]}
    if isinstance(res.get("endpoint"), str) and res["endpoint"]:
        view["endpoint"] = local_key_free(res["endpoint"], key)[:40]
    return view


def local_test(body: dict, rp: "Repo") -> dict:
    """A Test button: `local_dispatch.py test --json`. With `endpoint` it tests that one, on its saved values with the typed ones over them;
    with typed values and no `endpoint` (an endpoint not yet saved) it is one test of those alone; with neither it walks every endpoint.
    A key typed in the form goes on stdin, and `clear_key` sends an empty one (a keyless test); without either the script uses the saved
    key, which this board never sees, and only at the address it is saved with (WO-259). Nothing is saved and no audit line is written.
    One result line is `{"test": ...}`, several are `{"tests": [...]}` — one per endpoint, each naming it."""
    if set(body) - {"action", "base_url", "model", "thinking", "api_key", "clear_key", "endpoint"}:
        raise SettingsRefused(400, "a test takes base_url, model, thinking, api_key, clear_key and endpoint")
    name = body.get("endpoint")
    if name is not None and (not isinstance(name, str) or not LOCAL_ENDPOINT_RE.fullmatch(name)):
        raise SettingsRefused(400, "endpoint is one endpoint's name")
    args, key = ["test", "--json"] + (["--endpoint", name] if name is not None else []), body.get("api_key")
    for flag, field in (("--url", "base_url"), ("--model", "model"), ("--thinking", "thinking")):
        v = body.get(field)
        if v in (None, ""):
            continue
        v = local_setting(field, v)
        if field == "base_url" and not LOCAL_URL_RE.fullmatch(v):
            raise SettingsRefused(400, "base_url must be an http:// or https:// address")
        args += [flag, v]
    if key is not None and (not isinstance(key, str) or not key.strip()):
        raise SettingsRefused(400, "api_key is a non-empty token")
    key = key.strip() if key else ""
    clear = body.get("clear_key")
    if clear is not None and clear is not True:
        raise SettingsRefused(400, "clear_key is true or absent")
    if clear and key:
        raise SettingsRefused(400, "give a new api_key or clear_key, not both")
    if key or clear:
        args.append("--key-stdin")
    out = owner_run(rp, "local_dispatch.py", args, allow=(0, 1), limit=LOCAL_TEST_LIMIT if name is not None else LOCAL_TEST_LIMIT * 4,
                    stdin_text=key if (key or clear) else None)   # a walk tests every endpoint; each waits up to 180 s on its own Messages request
    objs = []
    for ln in out.splitlines():                           # one JSON line per endpoint tested (WO-255); a line that is not an object is not an answer
        if not ln.strip():
            continue
        try:
            o = json.loads(ln)
        except ValueError:
            continue
        if isinstance(o, dict):
            objs.append(o)
    if not objs:
        raise SettingsRefused(422, "the test gave no answer: check the server address")
    if len(objs) == 1:
        return {"test": local_test_view(objs[0], key)}
    return {"tests": [local_test_view(o, key) for o in objs]}


def local_runs(rp: "Repo") -> list:
    """The repo's local runs from `local_dispatch.py status HOME --json`: order, state, seconds elapsed, model, mode (visible / headless), thinking, tier, exit code."""
    try:
        rows = json.loads(owner_run(rp, "local_dispatch.py", ["status", "--json", str(rp.home)]))
    except ValueError:
        raise SettingsRefused(503, "local_dispatch.py status printed something that is not JSON")
    if not isinstance(rows, list):
        raise SettingsRefused(503, "local_dispatch.py status printed something that is not a JSON list")
    out = []
    for r in rows:
        if not isinstance(r, dict) or not isinstance(r.get("order"), str) or not LOCAL_RUN_RE.fullmatch(r["order"]):
            continue
        el, ec = r.get("elapsed_s"), r.get("exit_code")
        out.append({"order": r["order"], "state": clean(r.get("state", ""))[:20], "elapsed_s": el if isinstance(el, int) and not isinstance(el, bool) else 0,
                    "model": clean(r.get("model", ""))[:200], "mode": clean(r.get("mode", ""))[:20], "thinking": clean(r.get("thinking", ""))[:20], "tier": clean(r.get("tier", ""))[:20],
                    "exit_code": ec if isinstance(ec, int) and not isinstance(ec, bool) else None})
    return sorted(out, key=lambda r: r["order"])[-LOCAL_RUNS_SHOWN:]


def local_run_of(rp: "Repo", order) -> dict:
    """The recorded run named `order` (WO-NNN or WO-NNN/SN); nothing else names a file or a process."""
    if not isinstance(order, str) or not LOCAL_RUN_RE.fullmatch(order):
        raise SettingsRefused(400, "order is WO-NNN or WO-NNN/SN")
    run = next((r for r in local_runs(rp) if r["order"] == order), None)
    if run is None:
        raise SettingsRefused(404, "no local run is recorded for that order")
    return run


def local_log(rp: "Repo", order, after) -> dict:
    """One read of a run's log (`<home>/local-runs/<stem>.log`, the script's scrubbed stream-json): from byte `after`, or the end of the log when none
    is given. Whole lines only while the run is live, so a line is never shown torn; `next` is where the following read starts."""
    run = local_run_of(rp, order)
    path = rp.home / "local-runs" / (order.replace("/", "-") + ".log")
    try:
        size = path.stat().st_size
    except OSError:
        return {"order": order, "state": run["state"], "text": "", "next": 0, "size": 0}
    if after is not None and not 0 <= after <= size:
        after = None                                           # a log that started over: read its end again
    start = max(0, size - LOCAL_LOG_CHUNK) if after is None else after
    with open(path, "rb") as f:
        f.seek(start)
        raw = f.read(LOCAL_LOG_CHUNK)
    if after is None and start > 0:                             # the end of a long log begins in the middle of a line
        cut = raw.find(b"\n")
        start, raw = start + cut + 1, (raw[cut + 1:] if cut >= 0 else b"")
    if run["state"] in LOCAL_LIVE or start + len(raw) < size:
        cut = raw.rfind(b"\n")
        raw = raw[:cut + 1]
    return {"order": order, "state": run["state"], "text": raw.decode("utf-8", "replace"), "next": start + len(raw), "size": size}


def local_stop(body: dict, client: dict, rp: "Repo") -> dict:
    """Stop: `local_dispatch.py stop ORDER HOME`, for a run that is live. A run that is over is refused (409), a name that is no run is a 404."""
    if set(body) - {"action", "order"}:
        raise SettingsRefused(400, "a stop names only its order")
    run = local_run_of(rp, body.get("order"))
    if run["state"] not in LOCAL_LIVE:
        raise SettingsRefused(409, f"{run['order']} is not running ({run['state']})")
    out = owner_run(rp, "local_dispatch.py", ["stop", run["order"], str(rp.home)])
    settings_audit(f"local.run.{run['order']}", run["state"], "stop requested", client)
    return {"message": clean(out)[:200], "runs": local_runs(rp)}


def settings_save_sessions(body: dict, client: dict, rp: "Repo") -> dict:
    """Managed-session defaults save directly (no card). The change goes to `gitos_supervisor.py defaults set`, which runs the driver's
    own preflight on every row and writes only when nothing is refused; a refusal comes back with the driver's sentences."""
    cur, version = settings_raw("sessions", rp)
    if body.get("expect") != version:
        raise SettingsRefused(409, "the managed-session defaults changed since you opened them. Nothing was saved", current=settings_read("sessions", rp))
    rows = body.get("rows")
    if not isinstance(rows, dict) or not rows:
        raise SettingsRefused(400, "rows must name the roles that changed")
    change, audit = {}, []
    for role, edit in rows.items():
        if role not in SESSION_ROLES or not isinstance(edit, dict) or not edit:
            raise SettingsRefused(400, "a row is one of sprint, orchestrator, assessor, with the settings that changed")
        for key, value in edit.items():
            if key == "ultracode":
                if not (value is True or value is None):
                    raise SettingsRefused(400, "ultracode is true or null (off)")
                old = ((cur.get("rows") or {}).get(role) or {}).get(key)
                change.setdefault(role, {})[key] = value
                audit.append((f"sessions.{role}.{key}", "built-in" if old is None else old, "built-in" if value is None else value))
                continue
            if key == "remote_control":
                if role != "orchestrator" or not (value is None or value is False):
                    raise SettingsRefused(400, "remote_control is the orchestrator row's, and is false or null (the built-in, on)")
                old = ((cur.get("rows") or {}).get(role) or {}).get(key)
                change.setdefault(role, {})[key] = value
                audit.append((f"sessions.{role}.{key}", "built-in" if old is None else old, "built-in" if value is None else value))
                continue
            if key not in SESSION_KEYS or not (value is None or (isinstance(value, str) and SESSION_VALUE_RE.fullmatch(value.strip()))):
                raise SettingsRefused(400, f"{clean(str(key))[:30]} must be autocompact, effort, model, delegate or remote_control, set to text or null (built-in)")
            if key == "delegate" and (role != "orchestrator" or value not in (None, "sprint")):
                raise SettingsRefused(400, "delegate is the orchestrator row's, and is sprint or null (off)")
            old = ((cur.get("rows") or {}).get(role) or {}).get(key)
            change.setdefault(role, {})[key] = value.strip() if isinstance(value, str) else None
            audit.append((f"sessions.{role}.{key}", old if old is not None else "built-in", value.strip() if isinstance(value, str) else "built-in"))
    with tempfile.TemporaryDirectory(prefix="gitos_board_sessions_") as tmp:
        f = Path(tmp) / "change.json"
        f.write_text(json.dumps(change), encoding="utf-8")
        res = _json_of(owner_run(rp, "gitos_supervisor.py", ["defaults", "set", "--home", str(rp.home), "--file", str(f), "--json"], allow=(0, 2)),
                       "gitos_supervisor.py defaults set")
    if res.get("error") or not res.get("ok"):
        probs = res.get("problems") or {}
        text = " ".join(f"{r}: {clean(str(x))[:300]}" for r, xs in probs.items() for x in xs) or clean(str(res.get("error", "")))[:300]
        raise SettingsRefused(422, "Not saved. " + text, problems=probs)
    new = settings_read("sessions", rp)                    # after: what the script reports, not what was typed
    shown = (new["data"].get("rows") or {})
    for name, old, want in audit:
        _s, role, key = name.split(".")
        got = (shown.get(role) or {}).get(key, "built-in")
        if got != old:
            settings_audit(name, old, got, client)
    return new


def settings_save_windows(body: dict, client: dict, rp: "Repo") -> dict:
    """One button on a managed window: `rotate` (Rotate now: the window rotates at its next turn end), `quiet` or `wake`. Each is the owning
    script's own command (`compact_restore.py rotate|quiet ROLE ...`), run as a subprocess: the board never writes a marker file itself. The
    script refuses a window that is not running and the refusal is shown; a done action leaves one audit line."""
    cur, version = settings_raw("windows", rp)
    if body.get("expect") != version:
        raise SettingsRefused(409, "the managed windows changed since you opened them. Nothing was done", current=settings_read("windows", rp))
    role, action = body.get("role"), body.get("action")
    if role not in WINDOW_ROLES or action not in WINDOW_ACTIONS:
        raise SettingsRefused(400, "role is orchestrator or assessor, action is rotate, quiet or wake")
    was = cur["windows"][role]
    home = str(rp.home)
    if action == "rotate":
        owner_run(rp, "compact_restore.py", ["rotate", role, "--home", home])
        audit = (f"windows.{role}.rotate", "running", "rotate requested for the next turn end")
    else:
        owner_run(rp, "compact_restore.py", ["quiet", role, "on" if action == "quiet" else "off", "--home", home])
        audit = (f"windows.{role}.quiet", "quiet" if was.get("quiet") else "awake", "quiet" if action == "quiet" else "awake")
    new = settings_read("windows", rp)                     # after: what the script reports, not what was asked
    if action == "rotate" and not (new["data"]["windows"][role].get("pending") or new["data"]["windows"][role].get("rotating")):
        raise SettingsRefused(503, "the rotation was not marked pending: the window's files do not show it", current=new)
    if audit[1] != audit[2]:
        settings_audit(*audit, client)
    return new


# ------------------------------------------------------------------ managed windows (WO-180 S6)
# The Managed windows page: the family line, a table row per window (side assessor, orchestrator, sprint), what the side assessor works from and
# has done, the ask timings, Start/Stop into a new console or a terminal PID, and Run assessment. Every read and every change goes through
# the owning script (gitos_supervisor.py start|stop|ping|targets, side_ask.py, side_assessor.py, compact_restore.py); the board writes no
# managed file. The one thing the board starts itself is the assessment console, on the owner's click.
MANAGED_ROLES = ("side-assessor", "orchestrator", "sprint")     # Start: the windows with a card
MANAGED_STOP_ROLES = ("side-assessor", "assessor", "orchestrator")   # Stop names the running mode: `assessor` is the assessment-mode window
MANAGED_TARGETS = ("console", "pid")
MANAGED_ACTIONS = ("start", "stop", "ping", "reframe", "assess", "settings")
MANAGED_PING_ROLES = ("side-assessor", "orchestrator")
SIDE_KEYS = ("resend_min", "card_min", "idle_min", "auto_start", "model", "effort")
SIDE_MODEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:\[\]/-]{0,79}")
SIDE_EFFORTS = ("low", "medium", "high", "xhigh", "max")   # gitos_supervisor.EFFORTS (a test pins them equal)
PID_MIN, PID_MAX = 5, 4194304
SUPERVISOR_WAIT = "15"            # s the supervisor may wait to see the window (the owning script's own bound; SETTINGS_LIMIT is 30)


def _read_json_file(path: Path) -> dict:
    try:
        d = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def managed_family(home: Path) -> dict:
    """{id, source}: the first 6 characters of the family id, read as the canary names it (federation.json, else family.json); read only."""
    for name in ("federation.json", "family.json"):
        v = _read_json_file(home / name).get("id")
        if isinstance(v, str) and len(v) >= 6:
            return {"id": v[:6], "source": name}
    return {"id": "", "source": ""}


def managed_targets(rp: "Repo") -> dict:
    """{role: {target, pid}}: where each window last ran, from `gitos_supervisor.py targets --home H --json` (the record is
    managed/start-targets.json). A read that fails is an empty answer: the page then pre-fills nothing."""
    try:
        res = _json_of(owner_run(rp, "gitos_supervisor.py", ["targets", "--home", str(rp.home), "--json"], allow=(0, 1, 2)), "gitos_supervisor.py targets")
    except SettingsRefused:
        return {}
    rows = res.get("targets") if isinstance(res.get("targets"), dict) else res
    out = {}
    for role, v in rows.items():
        pid = v.get("pid") if isinstance(v, dict) else v
        if isinstance(pid, int) and not isinstance(pid, bool):
            out[str(role)] = {"target": v.get("target") if isinstance(v, dict) else "pid", "pid": pid}
    return out


def managed_activity(rp: "Repo") -> dict:
    rows = json.loads(owner_run(rp, "side_ask.py", ["list", str(rp.home), "--json"]) or "[]")
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    ruled = sorted((r for r in rows if r.get("ruling")), key=lambda r: str(r["ruling"]))
    last = ruled[-1] if ruled else None
    keep = lambda r: {k: clean(str(r.get(k, "")))[:120] for k in ("id", "kind", "ref", "state", "from", "sent_at", "at", "resends")}
    return {"open": [keep(r) for r in rows if r.get("state") in ("sent", "pushback", "need")],
            "rulings_today": sum(1 for r in ruled if str(r["ruling"]).startswith("RL-" + today)),
            "carded_today": sum(1 for r in rows if r.get("state") == "carded" and str(r.get("at", "")).startswith(today)),
            "last": {k: clean(str(last.get(k, "")))[:120] for k in ("ruling", "word", "ref", "from", "at")} if last else None,
            "record": f"assessments/rulings/{today[:7]}.md"}


def settings_raw_managed(rp: "Repo") -> tuple:
    """Everything the Managed windows page shows. The version hashes what a button acts on (which windows run, the sprints, the open asks,
    the saved settings, a waiting re-frame), so a click on a page that is out of date is refused and shows the page as it is now."""
    home = rp.home
    wins, wversion = settings_raw_windows(rp)
    wversion = repo_version(rp, wversion)            # the windows page posts this one to /api/settings/windows, which checks the repo's version
    assessor = wins["windows"]["assessor"]
    mode = _read_json_file(home / "managed" / "LOCK-assessor").get("mode") if assessor.get("running") else ""
    sprints_unknown = ""
    try:
        live = sorted(live_sprints(home))
    except Exception as e:                               # a sprint read that fails must not hide the windows, nor read as "no sprint"
        live, sprints_unknown = [], clean(f"{type(e).__name__}: {e}")[:160]
    try:
        cfg = _json_of(owner_run(rp, "side_ask.py", ["settings-full", str(home)]), "side_ask.py settings-full")
        fr = _json_of(owner_run(rp, "side_assessor.py", ["framing", str(home)]), "side_assessor.py framing")
        activity = managed_activity(rp)
    except (ValueError, KeyError) as e:
        raise SettingsRefused(503, clean(f"the side assessor's scripts printed something unreadable ({type(e).__name__})")[:200])
    data = {"family": managed_family(home), "windows": wins["windows"], "windows_version": wversion,
            "side": dict(assessor, mode=mode if mode in ("side", "assessment") else "side", running=bool(assessor.get("running") and mode == "side")),
            "assessment_running": bool(assessor.get("running") and mode != "side"),
            "sprints_live": live, "sprints_unknown": sprints_unknown, "targets": managed_targets(rp), "framing": fr, "activity": activity, "settings": cfg}
    return data, _digest({"w": wversion, "m": mode, "l": live, "u": sprints_unknown, "o": [a["id"] + a["state"] for a in activity["open"]], "s": cfg, "r": fr.get("reframe")})


def _supervisor(args: list, rp: "Repo") -> dict:
    """One `gitos_supervisor.py` call that answers JSON `{ok, problems[], note|how}`. A refusal comes back as the script's own sentences."""
    res = _json_of(owner_run(rp, "gitos_supervisor.py", args + ["--home", str(rp.home), "--json"], allow=(0, 1, 2)), "gitos_supervisor.py " + args[0])
    if res.get("ok") is not True:
        probs = [clean(str(x))[:300] for x in res.get("problems") or []] or [clean(str(res.get("error") or res.get("note") or "refused"))[:300]]
        raise SettingsRefused(422, "Not done. " + " ".join(probs))
    return res


def settings_save_managed(body: dict, client: dict, rp: "Repo") -> dict:
    """One owner click on the Managed windows page: start, stop, ping (Check), reframe, assess or settings. Checked against the page's
    version first; the work is the owning script's. A done click leaves one audit line."""
    cur, version = settings_raw("managed", rp)
    if body.get("expect") != version:
        raise SettingsRefused(409, "the managed page changed since you opened it. Nothing was done", current=settings_read("managed", rp))
    action, role = body.get("action"), body.get("role")
    if action not in MANAGED_ACTIONS:
        raise SettingsRefused(400, "action is start, stop, ping, reframe, assess or settings")
    home = str(rp.home)
    running = {"side-assessor": cur["side"]["running"], "assessor": cur["assessment_running"], "orchestrator": cur["windows"]["orchestrator"]["running"],
               "sprint": bool(cur["sprints_live"])}
    note = ""
    if action == "start":
        target, pid = body.get("target", "console"), body.get("pid")
        if role not in MANAGED_ROLES or target not in MANAGED_TARGETS:
            raise SettingsRefused(400, "role is side-assessor, orchestrator or sprint, and target is console or pid")
        if running[role] and role != "sprint":
            raise SettingsRefused(409, "that window is running. Stop it on its row first")
        args = ["start", role, "--target", target, "--wait", "0" if role == "sprint" else SUPERVISOR_WAIT]   # a sprint writes no lock to wait for
        if target == "pid":
            if not isinstance(pid, int) or isinstance(pid, bool) or not PID_MIN <= pid <= PID_MAX:
                raise SettingsRefused(400, "enter the terminal's PID (a whole number)")
            args += ["--pid", str(pid)]
        res = _supervisor(args, rp)
        note = clean(str(res.get("note") or res.get("how") or "started"))[:200]
        audit = (f"managed.{role}.start", "stopped", f"{target}" + (f" {pid}" if target == "pid" else ""))
    elif action == "stop":
        if role not in MANAGED_STOP_ROLES:
            raise SettingsRefused(400, "role is side-assessor, assessor or orchestrator")
        if not running[role]:
            raise SettingsRefused(409, "that window is not running (a side assessor and an assessment window are different: stop the one that runs)")
        res = _supervisor(["stop", role, "--wait", SUPERVISOR_WAIT], rp)
        note = clean(str(res.get("note") or res.get("how") or "stopped"))[:200]
        audit = (f"managed.{role}.stop", "running", "stopped")
    elif action == "ping":
        if role not in MANAGED_PING_ROLES or not running[role]:
            raise SettingsRefused(409, "a test message goes to a running side assessor or orchestrator")
        res = _supervisor(["ping", role, "--wait", SUPERVISOR_WAIT], rp)        # a liveness check
        note = clean(str(res.get("note") or res.get("how") or "sent"))[:200]
        audit = None
    elif action == "reframe":
        note = clean(owner_run(rp, "side_assessor.py", ["reframe", home]).strip())[:200]
        audit = ("managed.side-assessor.reframe", "-", "requested")
    elif action == "assess":
        if cur["sprints_unknown"]:
            raise SettingsRefused(409, f"the sprint state is unknown ({cur['sprints_unknown']}): an assessment reads a moving repo, so it is refused until the sprint reader works")
        if cur["sprints_live"]:
            raise SettingsRefused(409, "a sprint is running: an assessment reads a moving repo, so run it after the sprint stops")
        if cur["assessment_running"] or cur["side"]["running"]:
            raise SettingsRefused(409, "an assessor window is already running. Stop it first")
        res = _supervisor(["start", "assessor", "--target", "console", "--wait", SUPERVISOR_WAIT], rp)    # the assessor driver: its model, effort, window, name and lock
        note = clean(str(res.get("note") or res.get("how") or "started"))[:200]
        audit = ("managed.assessor.start", "stopped", "console")
    else:
        values = body.get("values")
        if not isinstance(values, dict) or not values or any(k not in SIDE_KEYS for k in values):
            raise SettingsRefused(400, "values names the settings that changed: " + ", ".join(SIDE_KEYS))
        change = {}
        for k, v in values.items():
            if k == "auto_start":
                ok = isinstance(v, bool)
            elif k == "effort":
                v = v.strip() if isinstance(v, str) else v
                ok = v == "" or v in SIDE_EFFORTS
                v = v or None
            elif k == "model":
                v = v.strip() if isinstance(v, str) else v
                ok = v == "" or (isinstance(v, str) and SIDE_MODEL_RE.fullmatch(v) is not None)
                v = v or None
            else:
                ok = isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v <= 10080
            if not ok:
                raise SettingsRefused(400, f"{k} is not a valid value")
            change[k] = v
        with tempfile.TemporaryDirectory(prefix="gitos_board_side_") as tmp:
            f = Path(tmp) / "change.json"
            f.write_text(json.dumps(change), encoding="utf-8")
            owner_run(rp, "side_ask.py", ["write-settings", home, "--file", str(f)])
        new = settings_read("managed", rp)
        for k, v in change.items():
            old, got = cur["settings"].get(k), new["data"]["settings"].get(k)
            if old != got:
                settings_audit(f"managed.side.{k}", old, got, client)
        return new
    new = settings_read("managed", rp)
    if audit:
        settings_audit(*audit, client)
    new["note"] = note
    return new


def settings_consent(section: str, version: str, change: dict, lines: list, grants: list, rp: "Repo") -> dict:
    """The consent gate for a change to what other repos may do here or what the harness installs. The request (section, the state
    it was made against, the change) is bound to a plan card by its hash. Returns the claimed card once the owner chose Apply it
    on exactly that card (claim() closes it, so one approval is one change); otherwise makes or finds the card and raises
    SettingsRefused(202) naming it. Nothing is applied until this returns a card."""
    where = f"repo {rp.root.name} (tab {rp.tab})" if rp.tab else "this repo"
    text = "\n".join([f"Change to {where}'s " + section + " settings:", *["  - " + x for x in lines], "", "What it grants or changes:",
                      *["  - " + x for x in grants], "", "Exact request (the card binds this and nothing else):",
                      json.dumps(dict({"section": section, "expect": version, "change": change}, **({"repo": rp.tab} if rp.tab else {})), sort_keys=True, indent=2)]) + "\n"
    with tempfile.TemporaryDirectory(prefix="gitos_board_plan_") as tmp:
        f = Path(tmp) / "change.txt"
        f.write_text(text, encoding="utf-8")
        sha, stored, _ = store_bytes("plans", str(f))
    key = section if not rp.tab else f"{section}@{rp.tab}"     # one pending card per repo and section
    item = f"settings:{key}:{sha[:16]}"
    with file_lock():
        done = claim("plan", "item", item, "apply", f"settings change applied ({section})")
        if done is not None:
            return done
        card = next((c for c in reversed(state()["cards"]) if c["kind"] == "plan" and c.get("item") == item and c["status"] != "closed"
                     and c.get("source") != "inbox"), None)
        if card is not None and card["answer"] and card["answer"]["option"] != "apply":
            consume(card["id"], f"owner chose {card['answer']['option']}: settings change not applied ({section})")
            raise SettingsRefused(403, f"You answered {card['answer']['option']!r} on the card. Nothing was applied. Save again to ask afresh.")
        if card is None:
            card = new_card(BASE_TABS[0], "plan", f"Settings: change {section}" + (f" in {rp.root.name}" if rp.tab else ""),
                            "Nothing changes until you pick Apply it, and then only exactly this change.",
                            [{"value": "apply", "label": "Apply it"}, {"value": "change", "label": "Change it (say how in the note)"},
                             {"value": "skip", "label": "Skip"}],
                            details=text, extra={"sha256": sha, "file": str(stored), "item": item})
            for c in state()["cards"]:                     # an older, unanswered request for this section is replaced by the new one
                if c["id"] != card["id"] and c["kind"] == "plan" and str(c.get("item", "")).startswith(f"settings:{key}:") and c["status"] != "closed":
                    consume(c["id"], f"replaced by {card['id']}")
        raise SettingsRefused(202, "This change needs your approval. Answer the card on the Decisions tab. Then save again.",
                              pending=True, card=card["id"], grants=grants, lines=lines)


def _on(b) -> str:
    return "on" if b else "off"


def settings_save_federation(body: dict, client: dict, rp: "Repo") -> dict:
    root = str(rp.root)
    cur, version = settings_raw("federation", rp)
    if body.get("expect") != version:
        raise SettingsRefused(409, "federation changed since you opened it. Nothing was saved", current=settings_read("federation", rp))
    ch = body.get("change")
    if not isinstance(ch, dict) or not ch or set(ch) - {"federated", "groups", "consultable", "accept_proposals"}:
        raise SettingsRefused(400, "a change names federated, groups, consultable or accept_proposals (the id is read-only)")
    for k in ("federated", "consultable", "accept_proposals"):
        if k in ch and not isinstance(ch[k], bool):
            raise SettingsRefused(400, f"{k} must be true or false")
    if "groups" in ch and (not isinstance(ch["groups"], list) or not ch["groups"] or len(ch["groups"]) > 20
                           or not all(isinstance(g, str) and GROUP_RE.fullmatch(g) for g in ch["groups"])):
        raise SettingsRefused(400, "groups is a list of 1-20 names (a-z 0-9 . _ -)")
    was, want = cur["federated"], ch.get("federated", cur["federated"])
    old = cur["config"] or {}
    flags = {k: ch[k] for k in ("groups", "consultable", "accept_proposals") if k in ch}
    if "groups" in flags:
        flags["groups"] = sorted(set(flags["groups"]))
    audit, lines, grants = [], [], []
    if was and not want:
        if flags:
            raise SettingsRefused(400, "turning federation off takes no other change")
        step = "disable"
        audit.append(("federation.enabled", True, False))
        lines.append("Turn federation off for this repo")
        grants.append("Removes this repo from the machine registry. Other repos can no longer see, consult or file into this repo. Turning federation on again mints a NEW id.")
    else:
        if not was and not want:
            raise SettingsRefused(400, "this repo is not federated. Turn federation on first")
        step = "set" if was else "enable"
        if not was:
            audit.append(("federation.enabled", False, True))
            lines.append("Turn federation on for this repo")
            grants.append("Opts this repo in: a new id is minted. The repo becomes visible to other repos in its groups once its next heartbeat registers it.")
        for k, v in flags.items():
            o = old.get(k)
            if was and o == v:
                continue
            audit.append((f"federation.{k}", o, v))
            lines.append(f"{k}: {o if o is not None else 'unset'} -> {v}")
            if k == "groups":
                grants.append("Repos that share one of these groups can see this repo in the registry: " + ", ".join(v) + ".")
            elif k == "consultable":
                grants.append("Other repos in a shared group MAY consult this repo (ask it questions and read its answers)." if v else "Other repos can no longer consult this repo.")
            else:
                grants.append("Other repos in a shared group MAY file proposals into this repo's intake (you still accept or decline each one)." if v else "Other repos can no longer file proposals into this repo.")
        if was and not audit:
            raise SettingsRefused(400, "nothing changed")
    settings_consent("federation", version, {k: (flags[k] if k in flags else ch[k]) for k in sorted(ch)}, lines, grants, rp)
    args = [step, root, "--home", str(rp.home)]
    if step != "disable":
        if "groups" in flags:
            args += ["--groups", ",".join(flags["groups"])]
        for k, flag in (("consultable", "--consultable"), ("accept_proposals", "--accept-proposals")):
            if k in flags:
                args += [flag, _on(flags[k])]
    owner_run(rp, "federation.py", args + ["--json"])
    new = settings_read("federation", rp)
    for a in audit:
        settings_audit(*a, client)
    return new


def settings_save_flow(body: dict, client: dict, rp: "Repo") -> dict:
    cur, version = settings_raw("flow", rp)
    if body.get("expect") != version:
        raise SettingsRefused(409, "the CI Flow settings changed since you opened them. Nothing was saved", current=settings_read("flow", rp))
    ch = {k: v for k, v in body.items() if k != "expect"}
    if set(ch) - set(FLOW_SETTINGS):
        raise SettingsRefused(400, "a change names done_days or workers")
    for k, v in ch.items():
        _default, lo, hi = FLOW_SETTINGS[k]
        if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
            raise SettingsRefused(400, f"{k} is a whole number from {lo} to {hi}")
    if not ch:
        raise SettingsRefused(400, "nothing changed")
    write_json(rp.home / FLOW_FILE, dict(flow_file(rp), **ch))      # a key this board does not know stays
    for k, v in sorted(ch.items()):
        settings_audit(f"flow.{k}", cur[k], v, client)
    return settings_read("flow", rp)


def settings_save_harness(body: dict, client: dict, rp: "Repo") -> dict:
    cur, version = settings_raw("harness", rp)
    if body.get("expect") != version:
        raise SettingsRefused(409, "the harness settings changed since you opened them. Nothing was saved", current=settings_read("harness", rp))
    ch = body.get("change")
    if not isinstance(ch, dict) or not ch or set(ch) - {"approve", "decline"}:
        raise SettingsRefused(400, "a change names approve or decline")
    if cur["declaration"] == "none":
        raise SettingsRefused(409, "this repo has no harness.json. There is nothing to change")
    pins = {p["name"] for p in cur["pins"]}
    for k in ("approve", "decline"):
        if k in ch and (not isinstance(ch[k], list) or not ch[k] or not all(isinstance(n, str) and n in pins for n in ch[k])):
            raise SettingsRefused(404, f"{k} names skills whose library content is awaiting review")
    if set(ch.get("approve", [])) & set(ch.get("decline", [])):
        raise SettingsRefused(400, "a skill cannot be approved and declined at once")
    audit, lines, grants = [], [], []
    for n in ch.get("approve", []):
        audit.append((f"harness.pin.{n}", "review", "approved"))
        lines.append(f"approve the library content of skill {n}")
        grants.append(f"Moves the pin of skill {n} to the library's current content: that content is what the repo's declaration then trusts.")
    declines = ch.get("decline", [])
    if not audit and not declines:
        raise SettingsRefused(400, "nothing changed")
    if audit:                                           # a decline writes nothing; anything else waits for the card
        settings_consent("harness", version, {k: ch[k] for k in sorted(ch)}, lines, grants, rp)
    home = str(rp.home)
    if ch.get("approve"):
        owner_run(rp, "harness.py", ["update", "--home", home, *sum((["--approve", n] for n in ch["approve"]), []), "--apply", "--json"])
    new = settings_read("harness", rp)
    for a in audit:
        settings_audit(*a, client)
    for n in declines:
        settings_audit(f"harness.pin.{n}", "review", "declined", client)
    return new


def _sync_json(out: str) -> tuple:
    """(verdict line, plan dict) from `harness.py sync --json`, which prints its verdict before the JSON object."""
    i = 0 if out.startswith("{") else out.find("\n{") + 1
    if i <= 0 and not out.startswith("{"):
        raise SettingsRefused(503, "harness.py sync printed something that is not JSON")
    obj = _json_of(out[i:], "harness.py sync")
    return clean(out[:i]).strip(), obj


def cleanup_sync_args(home: str, ticks: list, sync: dict, apply: bool) -> list:
    args = ["sync", "--home", home]
    for n in ticks:
        args += ["--confirm", n]
    for k, v in sorted(sync.items()):
        if v != "keep":
            args.append(CLEANUP_SYNC[k][1 if v == "off" else 2])
    return args + (["--apply"] if apply else []) + ["--json"]


def cleanup_mcp_args(home: str, mcp: list, force: list, apply: bool) -> list:
    args = ["mcp", "--home", home]
    for n in mcp:
        args += ["--disable", n]
    for n in force:
        args += ["--force-used", n]
    return args + (["--apply"] if apply else []) + ["--json"]


def cleanup_mcp_run(rp: "Repo", mcp: list, force: list, apply: bool) -> dict:
    """`harness.py mcp` as the owning path: its dry run is where a used server is refused (exit 2, its own sentence)."""
    out = _json_of(owner_run(rp, "harness.py", cleanup_mcp_args(str(rp.home), mcp, force, apply), allow=(0, 2)), "harness.py mcp")
    plan = out.get("plan") if isinstance(out.get("plan"), dict) else {}
    if plan.get("refused"):
        raise SettingsRefused(422, clean(str(plan["refused"]))[:400])
    return out


def cleanup_mcp_lines(out: dict) -> list:
    plan = out.get("plan") or {}
    return [clean(f"~/.claude.json disabledMcpServers (this project): {plan.get('before')} -> {plan.get('after')}")[:300]] +            [clean(f"disable MCP server {n}" + (f" (USED {plan['used'][n]}x in this repo's logs, and you ticked it)" if n in (plan.get("forced") or []) else ""))[:240] for n in plan.get("disable") or []]


def cleanup_plan_lines(plan: dict) -> list:
    lines = [f"settings.local.json {k}: {json.dumps(v, ensure_ascii=False)[:200]}" for k, v in (plan.get("local") or {}).items() if v]
    lines += [f"~/.claude.json disabledMcpServers {'+=' if k == 'disable_mcp' else '-='} {plan[k]}" for k in ("disable_mcp", "enable_mcp") if plan.get(k)]
    lines += [f"copy skill {c.get('name')}" for c in plan.get("copies") or []] + [f"pin skill {n}" for n, _ in plan.get("pins") or []]
    return [clean(x)[:240] for x in lines]


def claude_argv() -> list:
    """The argv that starts the client (no shell). A missing client is a refusal that names it."""
    if CLAUDE_CMD:
        return list(CLAUDE_CMD)
    exe = shutil.which("claude")
    if not exe:
        raise SettingsRefused(503, "the claude client was not found on PATH, so /context cannot be measured here")
    return [exe]


def cleanup_measure(client: dict, rp: "Repo") -> dict:
    """"Measure now": run `claude -p "/context"` headless in the repo root (an argv list, no shell, so `/context` is not rewritten into a
    path; no window; stdin closed; a time limit), hand its output to `harness.py context`, which parses and records it, and show what
    the client reported. A parse failure is the refusal, with the reason; the estimate stays shown."""
    argv = claude_argv() + ["-p", "/context"]
    try:
        r = subprocess.run(argv, **no_window({"capture_output": True, "timeout": MEASURE_LIMIT, "stdin": subprocess.DEVNULL, "cwd": str(rp.root)}))
    except subprocess.TimeoutExpired:
        raise SettingsRefused(504, f"/context did not answer within {MEASURE_LIMIT} seconds. The estimate is shown")
    except OSError as e:
        raise SettingsRefused(503, clean(f"/context did not run: {type(e).__name__}: {e}")[:300])
    out = r.stdout[:SETTINGS_MAX_OUT].decode("utf-8", "replace")
    if r.returncode != 0 or not out.strip():
        raise SettingsRefused(422, clean(r.stderr.decode("utf-8", "replace") or out)[:300] or f"/context exited with {r.returncode} and printed nothing")
    try:
        old = (settings_raw("cleanup", rp)[0].get("context") or {}).get("skills_tokens")
    except SettingsRefused:
        old = None                                    # the estimate may be what failed: measuring is still allowed
    with tempfile.TemporaryDirectory(prefix="gitos_board_ctx_") as tmp:
        f = Path(tmp) / "context.txt"
        f.write_text(out, encoding="utf-8")
        res = _json_of(owner_run(rp, "harness.py", ["context", "--home", str(rp.home), "--file", str(f), "--json"], allow=(0, 2)), "harness.py context")
    if not res.get("ok"):
        raise SettingsRefused(422, "The /context output could not be read: " + clean(str(res.get("error", "no reason given")))[:200] + ". The estimate is shown.")
    new = settings_read("cleanup", rp)
    settings_audit("cleanup.context_measure", old if old is not None else "estimated", (new["data"].get("context") or {}).get("skills_tokens"), client)
    return new


def settings_save_cleanup(body: dict, client: dict, rp: "Repo") -> dict:
    """Two steps, one request shape. action `preview` is the dry run (`harness.py sync --confirm ... --json`, writes nothing) and
    answers with what would change; `apply` runs that same dry run, waits for the approval card, then `sync ... --apply`,
    re-measures and records the saving. Unticked is kept; an empty tick set and `keep` answers change nothing (a 400)."""
    home = str(rp.home)
    if body.get("action") == "measure":
        return cleanup_measure(client, rp)
    cur, version = settings_raw("cleanup", rp)
    if body.get("expect") != version:
        raise SettingsRefused(409, "the context listing changed since you opened it. Nothing was applied", current=settings_read("cleanup", rp))
    action, ticks, sync = body.get("action"), body.get("ticks", []), body.get("sync", {})
    mcp, force = body.get("mcp", []), body.get("mcp_force", [])
    if action not in ("preview", "apply"):
        raise SettingsRefused(400, "action is preview or apply")
    if not isinstance(ticks, list) or len(ticks) > 200 or not all(isinstance(n, str) for n in ticks) or len(set(ticks)) != len(ticks):
        raise SettingsRefused(400, "ticks is a list of distinct candidate names")
    for what, v in (("mcp", mcp), ("mcp_force", force)):
        if not isinstance(v, list) or len(v) > 40 or not all(isinstance(n, str) for n in v) or len(set(v)) != len(v):
            raise SettingsRefused(400, f"{what} is a list of distinct MCP server names")
    if set(force) - set(mcp):
        raise SettingsRefused(400, "mcp_force names a server that is not ticked")
    live = {s["name"]: s for s in cur["mcp"]["servers"]}
    for n in mcp:
        if n not in live:
            raise SettingsRefused(404, f"not a live MCP server in the current audit: {clean(n)[:60]}")
    if not isinstance(sync, dict) or set(sync) - set(CLEANUP_SYNC) or any(v not in ("keep", "off", "on") for v in sync.values()):
        raise SettingsRefused(400, "sync answers name skills and plugins, each keep, off or on")
    sync = {k: sync.get(k, "keep") for k in CLEANUP_SYNC}
    by = {c["name"]: c for c in cur["candidates"]}
    for n in ticks:
        if n.split("@")[0].split(":")[-1].lower() == "gitos":
            raise SettingsRefused(403, "gitos is protected and is never a candidate")
        if n not in by:
            raise SettingsRefused(404, f"not a removal candidate in the current audit: {clean(n)[:60]}")
    for k, v in sync.items():
        if v == "off" and not cur["sync"][k]["on"]:
            raise SettingsRefused(400, f"claude.ai {k} sync is already off here ({cur['sync'][k]['state']})")
        if v == "on" and not cur["sync"][k]["local_false"]:
            raise SettingsRefused(400, f"claude.ai {k} sync is not turned off by this repo's settings.local.json, so there is nothing to turn back on here")
    if not ticks and not mcp and all(v == "keep" for v in sync.values()):
        raise SettingsRefused(400, "nothing is ticked and both sync answers are Keep as is: nothing would change")
    do_sync = bool(ticks) or any(v != "keep" for v in sync.values())     # `sync` with nothing confirmed would materialise the declaration: never run it for an MCP-only change
    verdict, plan = _sync_json(owner_run(rp, "harness.py", cleanup_sync_args(home, sorted(ticks), sync, False))) if do_sync else ("", {})   # the dry run: also where the script's own refusals surface
    if plan.get("refused") or plan.get("error"):
        raise SettingsRefused(422, clean(str(plan.get("refused") or plan.get("error")))[:300])
    mdry = cleanup_mcp_run(rp, sorted(mcp), sorted(force), False) if mcp else {}
    lines = cleanup_plan_lines(plan) + (cleanup_mcp_lines(mdry) if mcp else [])
    if not lines:
        raise SettingsRefused(400, "the dry run found nothing to change")
    reclaimed = sum(by[n]["chars"] for n in ticks)
    if action == "preview":
        return {"preview": {"verdict": verdict, "reclaimed": reclaimed, "lines": lines, "used_chars": cur["measure"]["used_chars"],
                            "after_chars": max(0, int(cur["measure"]["used_chars"] or 0) - reclaimed), "backup": "a timestamped backup of the touched settings is made first",
                            "mcp": sorted(mcp), "mcp_forced": sorted(force)}}
    grants = [f"Turns off {by[n]['kind']} {n} in THIS repo only ({by[n]['chars']} listing chars). A plugin goes whole, with its {by[n]['skills']} skills." for n in sorted(ticks)]
    grants += [f"Turns claude.ai {k} sync {'off' if v == 'off' else 'back on'} for this repo's settings.local.json." for k, v in sorted(sync.items()) if v != "keep"]
    grants += [f"Disables MCP server {n} in THIS repo only (~/.claude.json, this project's disabledMcpServers). A backup is made first. A deferred server saves little."
               + (f" Server {n} IS USED: {live[n]['calls']} call(s) in this repo's session logs, and you ticked it anyway." if n in force else "") for n in sorted(mcp)]
    grants.append("Takes effect in the next window: the system prompt is built when a session starts (a managed window picks it up at its next rotation).")
    settings_consent("cleanup", version, {"ticks": sorted(ticks), "sync": {k: v for k, v in sorted(sync.items()) if v != "keep"}, "mcp": sorted(mcp), "mcp_force": sorted(force)},
                     lines + ([verdict] if verdict else []), grants, rp)
    mres = cleanup_mcp_run(rp, sorted(mcp), sorted(force), True) if mcp else {}
    _v, res = _sync_json(owner_run(rp, "harness.py", cleanup_sync_args(home, sorted(ticks), sync, True))) if do_sync else ("", {})
    new = settings_read("cleanup", rp)
    before, after = cur["measure"]["used_chars"], new["data"]["measure"]["used_chars"]
    for n in sorted(ticks):
        settings_audit(f"cleanup.{by[n]['kind']}.{n}", "on", "off", client)
    for k, v in sorted(sync.items()):
        if v != "keep":
            settings_audit(f"cleanup.sync_{k}", "on" if cur["sync"][k]["on"] else "off", "off" if v == "off" else "on", client)
    for n in sorted(mcp):
        settings_audit(f"cleanup.mcp.{n}", "on (used, ticked anyway)" if n in force else "on", "off", client)
    settings_audit("cleanup.listing_chars", before, after, client)
    new["result"] = {"before": before, "after": after, "saved": (before - after) if isinstance(before, int) and isinstance(after, int) else None,
                     "verdict": verdict, "lines": lines, "wrote": [clean(str(x))[:200] for x in (res.get("wrote") or []) + (mres.get("wrote") or [])][:20],
                     "backup": clean("; ".join(str(b) for b in (res.get("backup"), mres.get("backup")) if b))[:300], "takes_effect": "next window"}
    return new


# ------------------------------------------------------------------ an order as written (GET /api/order)
ORDER_LINKED = "Not shown: this file is a link, or leads outside this repo's work-orders folder."


def inside(path: Path, folder: Path) -> "Path | None":
    """`path` resolved, when that is inside `folder` and, for a file, its only name (a hard link is a link too); else None.
    `folder` is taken as given, so a link at any level of it refuses as well."""
    try:
        real = path.resolve()
        if not real.is_relative_to(folder) or (real.is_file() and real.stat().st_nlink > 1):
            return None
    except (OSError, RuntimeError):
        return None
    return real


def order_files(rp: Repo, oid: str) -> "list | None":
    """The files of order `oid` of one repo as [{key, title, text, error?}]: the order, then a folder order's slices in ledger
    order; None when the repo has no such order. Files are named by listing alone, and one is read only once its resolved path
    is inside that repo's own work-orders folder. A title comes from the file's name; the text is as written, never cleaned."""
    li, sl = engine("ledger_index.py"), engine("slice.py")
    wo = rp.home / "work-orders"
    found = next((f for d in (wo, wo / "resolved") for n, f in li._orders(d) if n == oid), None)
    if found is None:
        return None
    base = rp.root.resolve() / rp.home.relative_to(rp.root) / "work-orders"

    def entry(key: str, title: str, path: Path) -> dict:
        out = {"key": key, "title": clean(title), "text": ""}
        real = inside(path, base)
        if real is None:                             # a refused order's name may be an outside file's: only its number is told
            return dict(out, title=f"WO-{oid}" if key == "order" else out["title"], error=ORDER_LINKED)
        try:
            return dict(out, text=real.read_bytes().decode("utf-8-sig", errors="replace"))
        except OSError:
            return dict(out, error="Not shown: the file could not be read.")

    folder = found.name == "order.md"
    files = [entry("order", found.parent.name if folder else found.stem, found)]
    if not folder:
        return files
    slices = inside(found.parent / "slices", base)      # before it is listed
    if slices is None:
        return files + [{"key": "slices", "title": "slices", "text": "", "error": ORDER_LINKED}]
    named = [(sl.slice_label(m.group(1)), p) for p in (slices.iterdir() if slices.is_dir() else ())
             for m in [sl.SLICE_FILE_RE.match(p.name)] if m]
    for label, p in sorted(named, key=lambda t: (sl.slice_key(t[0]), t[1].name)):
        files.append(entry(f"S{label}", (p.stem.split("-", 1)[1] if "-" in p.stem else p.stem).replace("-", " "), p))
    return files


# ------------------------------------------------------------------ the dashboard's figures (GET /api/stats, WO-281/S8)
# Every figure is observed: from the ledger's files, from the git history that dates them, from the board's own cards and from the
# records a home keeps of its windows, sprints and dispatches. A source a home lacks is told as `absent` with its reason, and a
# reader that fails as `absent` with `failed`, so the page never shows a zero for something nobody recorded. Nothing is written.
STATS_GIT_LIMIT = 10                       # seconds one git call may take
STATS_WEEKS = 12
STATS_DAYS = 30                            # the window of "resolved in the last 30 days" and of the cards
STATS_LAST = 30                            # resolved orders the median of days to resolve is taken over
STATS_SPRINTS = 10                         # the newest sprint logs listed
AGE_BUCKETS = ((1, "under 1"), (3, "1 to 3"), (10, "3 to 10"), (30, "10 to 30"), (None, "over 30"))                  # days open
CLOSE_BUCKETS = ((300, "under 5 min"), (3600, "5 to 60 min"), (21600, "1 to 6 h"), (86400, "6 to 24 h"), (None, "over 1 d"))  # seconds
STATS_SEVERITY = ("critical", "high", "medium", "low")
_STATS: dict = {}                          # tab -> (signature, JSON text)
_STATS_LOCKS: dict = {}                    # tab -> the lock of its build: one repo's slow git never holds another tab's page


class StatsAbsent(Exception):
    """This home does not record what a figure needs."""


def stats_git(home: Path, *args) -> str:
    """One read-only git call in `home`, bounded by STATS_GIT_LIMIT."""
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
    try:
        cp = subprocess.run(["git", "-C", str(home), "-c", "core.quotepath=off", *args], capture_output=True, encoding="utf-8",
                            errors="replace", timeout=STATS_GIT_LIMIT, env=env, stdin=subprocess.DEVNULL, **no_window({}))
    except FileNotFoundError:
        raise StatsAbsent("git is not on this machine")
    except subprocess.TimeoutExpired:
        raise BoardError(f"git took over {STATS_GIT_LIMIT} s")
    if cp.returncode:
        said = cp.stderr.strip()
        if "not a git repository" in said:
            raise StatsAbsent("the home is not in a git repository")
        if "ambiguous argument 'HEAD'" in said or "does not have any commits" in said:
            raise StatsAbsent("the repository has no commit")
        raise BoardError("git: " + (said.splitlines() or ["failed"])[0][:160])
    return cp.stdout


def order_of(li, path: str) -> "tuple | None":
    """(order number, is under resolved/) for a repo path that is an order's own file (`WO-N-*.md` or `WO-N/order.md`)."""
    rest = path.partition("work-orders/")[2]
    done = rest.startswith("resolved/")
    rest = rest[len("resolved/"):] if done else rest
    folder, sep, tail = rest.partition("/")
    m = (li.DIR_RE.match(folder) if tail == "order.md" else None) if sep else li.WO_FILE_RE.match(rest)
    return (m.group(1), done) if m else None


def ledger_dates(home: Path) -> dict:
    """{"opened": {N: time}, "resolved": {N: time}, "first": time} from the commits that added and removed order files: opened is
    the first commit that holds the order, resolved the last one that moved it under resolved/. An order already in the ledger's
    first commit has no opened date (already resolved there, no resolved date either), one first seen resolved has no opened:
    those dates were never recorded."""
    li = engine("ledger_index.py")
    got = stats_git(home, "rev-parse", "--show-toplevel", "--show-prefix", "--is-shallow-repository", "HEAD").split("\n")
    top, prefix, shallow = Path(got[0]), got[1], got[2]
    if shallow == "true":
        raise StatsAbsent("a shallow clone does not hold the full history")
    here = prefix.rstrip("/")
    own = next((d for d in HOME_DIRS if here == d or here.endswith("/" + d)), None)
    folders = [prefix + "work-orders"]
    if own:                                  # a home that moved: the folder it left counts too, when it is gone from the disk
        base = here[:-len(own)]
        folders += [f"{base}{d}/work-orders" for d in HOME_DIRS if d != own and not (top / base / d / "work-orders").exists()]
    out = stats_git(home, "log", "--no-renames", "--name-status", "--reverse", "--date-order", "--no-show-signature",
                    "--format=%x01%at", "--", *[":(top)" + f for f in folders])
    present: dict = {}
    seen: set = set()
    opened, resolved, first = {}, {}, None
    for i, block in enumerate(out.split("\x01")[1:]):
        head, *lines = block.split("\n")
        at = int(head)
        first = at if first is None else first
        changes = []
        for line in lines:
            st, _, path = line.partition("\t")
            hit = order_of(li, path) if st in ("A", "D") else None
            if hit:
                changes.append((st, hit[0], hit[1], path))
        was = {n: any(r for _, r in present.get(n, ())) for _, n, _, _ in changes}
        for st, n, done, path in changes:
            files = present.setdefault(n, set())
            files.add((path, done)) if st == "A" else files.discard((path, done))
        for n, before in was.items():
            done = any(r for _, r in present[n])
            if n not in seen and present[n]:
                seen.add(n)
                if not done and i:           # open in the first commit: it was opened before the history starts
                    opened[n] = at
            if done and not before and i:
                resolved[n] = at
            elif not done:
                resolved.pop(n, None)
    if first is None:
        raise StatsAbsent("the ledger is not committed to git")
    return {"opened": opened, "resolved": resolved, "first": first}


def stats_orders(home: Path) -> tuple:
    """([(N, file) of the open and parked orders], [(N, file) of the resolved ones]), from the files."""
    li, wo = engine("ledger_index.py"), home / "work-orders"
    if not wo.is_dir():
        raise StatsAbsent("the home has no work-orders folder")
    return li._orders(wo), li._orders(wo / "resolved")


def stats_cards(tab: "str | None") -> list:
    """The owner's cards of one tab, or of the board's own home (every tab no repo is routed to). Stop cards are controls."""
    routed = routes()
    return [c for c in state()["cards"] if not is_control(c) and (c["tab"] == tab if tab else c["tab"] not in routed)]


def stats_jsonl(path: Path) -> list:
    """The objects of a JSON-lines log, in file order; a missing file is no record, a line that is not an object is skipped."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except FileNotFoundError:
        return []
    out = []
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def stats_dispatch(home: Path) -> dict:
    """The dispatches the canary counts (its own reading of the record, so both say the same), with the record's first and last day."""
    canary = engine("canary.py")
    log = engine("dispatch_guard.py").log_path(canary.repo_root(home))
    if not log.is_file():
        raise StatsAbsent("no dispatch is recorded for this repo on this machine")
    if not (home / "model-optimization.json").is_file():
        raise StatsAbsent("no model-optimization.json names the tiers")
    recs = [r for r in stats_jsonl(log) if isinstance(r.get("model"), str) and isinstance(r.get("effort"), str)]
    if not recs:
        raise StatsAbsent("the dispatch record holds no dispatch")
    got = canary.dispatch_counts(home, engine_scripts().parent)
    if not got:
        raise BoardError("the dispatch record or the tier map could not be read")
    tiers = [{"tier": clean(k)[:40], "n": n} for k, n in got["tiers"].items()]
    times = [r["ts"] for r in recs if isinstance(r.get("ts"), (int, float))]
    day = lambda t: datetime.fromtimestamp(t).date().isoformat()
    return {"n": got["n"], "from": day(min(times)) if times else None, "to": day(max(times)) if times else None,
            "tiers": sorted(tiers, key=lambda t: (-t["n"], t["tier"]))}


def stats_runs(home: Path) -> dict:
    """Rotations per managed window, and per sprint log the orders it took and landed, from the logs the drivers keep."""
    sl = engine("sprint_log.py")

    def day(r, k):                                  # the local date, as every other period: a window log is stamped in UTC
        text = clean(r.get(k, ""))
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone().date().isoformat()
        except (ValueError, OverflowError, OSError):
            return text[:10]

    windows = []
    for f in sorted((home / "managed").glob("log-*.jsonl")):
        recs = stats_jsonl(f)
        if recs:
            windows.append({"role": clean(f.stem[4:])[:24], "starts": sum(r.get("kind") == "start" for r in recs),
                            "rotations": sum(r.get("kind") == "rotate" for r in recs), "from": day(recs[0], "ts"), "to": day(recs[-1], "ts")})
    root, sprints = home / "sprint", []
    named = sorted(d for d in root.iterdir() if d.is_dir() and d.name != "archive" and sl.valid_id(d.name)) if root.is_dir() else []
    for sid, folder in [("", root)] + [(d.name, d) for d in named]:
        for f in [folder / "log.jsonl", *sorted((folder / "archive").glob("*.jsonl"))]:
            recs = [r for r in stats_jsonl(f) if r.get("kind") in sl.KINDS]
            if not recs:
                continue
            refs = lambda kinds: {m.group(1) for r in recs if r["kind"] in kinds
                                  for m in [re.search(r"WO-?(\d+)", str(r.get("ref", "")))] if m}
            sprints.append({"key": f.relative_to(root).as_posix(), "name": sid or "exclusive", "from": day(recs[0], "t"),
                            "to": day(recs[-1], "t"), "taken": len(refs(("start", "done"))), "landed": len(refs(("done",))),
                            "rotations": sum(r["kind"] == "rotate" for r in recs)})
    if not windows and not sprints:
        raise StatsAbsent("no managed window or sprint log")
    sprints.sort(key=lambda s: (s["from"], s["to"], s["key"]), reverse=True)
    return {"windows": windows, "sprints": sprints[:STATS_SPRINTS], "sprintLogs": len(sprints)}


def stats_part(fn) -> dict:
    """fn()'s figures, or why there are none."""
    try:
        return fn()
    except StatsAbsent as e:
        return {"absent": str(e)}
    except Exception as e:
        return {"absent": clean(f"{type(e).__name__}: {e}")[:200], "failed": True}


def stats_once(fn):
    """`fn`, run at most once: every figure that needs it gets the same answer or the same failure."""
    got: list = []

    def call():
        if not got:
            try:
                got.append((True, fn()))
            except Exception as e:
                got.append((False, e))
        ok, value = got[0]
        if ok:
            return value
        raise value
    return call


def build_stats(rp: "Repo", now: "datetime | None" = None) -> dict:
    """The dashboard of one repo: `strip` (the headline figures) and `panels`, each part with its own figures or why it has none."""
    home, now = rp.home, now or now_dt()
    since = now - timedelta(days=STATS_DAYS)
    orders = stats_once(lambda: stats_orders(home))
    dates = stats_once(lambda: ledger_dates(home))
    cards = stats_once(lambda: stats_cards(rp.tab))
    infos = stats_once(lambda: [(n, f, engine("ledger_index.py")._info(f)) for n, f in orders()[0]])
    li_parked = lambda info: engine("ledger_index.py").is_parked(info["meta"])
    day = lambda t: datetime.fromtimestamp(t).date()
    monday = lambda d: d - timedelta(days=d.weekday())

    def dated() -> list:
        """(resolved time, days it was open or None, N) of the resolved orders git dates, the newest first."""
        d, done = dates(), [n for n, _ in orders()[1]]
        return sorted(((d["resolved"][n], (d["resolved"][n] - d["opened"][n]) / 86400 if n in d["opened"] else None, n)
                       for n in done if n in d["resolved"]), key=lambda t: (t[0], t[2]), reverse=True)

    def open_cell():
        parked = sum(li_parked(i) for _, _, i in infos())
        return {"n": len(infos()) - parked, "parked": parked}

    def resolved_cell():
        return {"n": len(orders()[1])}

    def recent_cell():
        got = dated()
        return {"n": sum(t >= since.timestamp() for t, _, _ in got), "undated": len(orders()[1]) - len(got)}

    def median_cell():
        known = [d for _, d, _ in dated() if d is not None]
        took = known[:STATS_LAST]
        return {"days": statistics.median(took) if took else None, "n": len(took), "undated": len(orders()[1]) - len(known)}

    def slices_cell():
        sl, landed, of = engine("slice.py"), 0, 0
        for _, f, info in infos():
            if li_parked(info) or f.name != "order.md":
                continue
            for _, _, meta in sl.list_slices(f.parent):
                state_ = str(meta.get("status") or "proposed").strip()
                if state_ != "dropped":
                    of += 1
                    landed += state_ == "landed"
        return {"landed": landed, "of": of}

    def loose_cell():
        doc = engine("loose_ends.py").load(home)
        if doc is None:
            raise StatsAbsent("the home has no loose-ends.md")
        if doc["table"] is None:
            raise BoardError("loose-ends.md has no list table")
        return {"n": len(doc["rows"])}

    def needs_cell():
        return {"n": sum(c["status"] == "needs" for c in cards())}

    def closes() -> list:
        """Seconds from the owner's answer to the card's close, of the cards closed in the window."""
        out = []
        for c in cards():
            if c["status"] != "closed" or not c["answer"]:
                continue
            end, start = datetime.fromisoformat(c["closed"]["at"]), datetime.fromisoformat(c["answer"]["at"])
            if end >= since and end >= start:
                out.append((end - start).total_seconds())
        return out

    def close_cell():
        took = closes()
        return {"seconds": statistics.median(took) if took else None, "n": len(took)}

    def buckets(values: list, edges: tuple) -> list:
        out, low = [], None
        for high, label in edges:
            out.append({"label": label, "n": sum((low is None or v >= low) and (high is None or v < high) for v in values)})
            low = high
        return out

    def throughput():
        first = monday(day(dates()["first"]))
        this = monday(now.date())
        weeks = [w for w in (this - timedelta(weeks=i) for i in range(STATS_WEEKS - 1, -1, -1)) if w >= first]
        got = [monday(day(t)) for t, _, _ in dated()]
        rows = [{"week": w.isoformat(), "n": got.count(w)} for w in weeks]
        per = [r["n"] for r in rows] or [0]
        return {"weeks": rows, "n": sum(per), "median": statistics.median(per), "mean": sum(per) / len(per), "max": max(per),
                "undated": len(orders()[1]) - len(dated())}

    def age():
        opened = dates()["opened"]
        live = [(n, i) for n, _, i in infos() if not li_parked(i)]
        aged = sorted(((max(0.0, (now.timestamp() - opened[n]) / 86400), n, clean(i["title"])[:120]) for n, i in live if n in opened),
                      reverse=True)
        oldest = {"id": aged[0][1], "title": aged[0][2], "days": aged[0][0]} if aged else None
        return {"n": len(aged), "undated": len(live) - len(aged), "buckets": buckets([a for a, _, _ in aged], AGE_BUCKETS), "oldest": oldest}

    def severity():
        got = [(i["severity"], "parked" if li_parked(i) else "open") for _, _, i in infos()]
        extra = sorted({s for s, _ in got} - set(STATS_SEVERITY))
        rows = [{"sev": clean(s)[:24], "open": got.count((s, "open")), "parked": got.count((s, "parked"))} for s in (*STATS_SEVERITY, *extra)]
        return {"rows": rows, "n": len(got)}

    def decisions():
        got = cards()
        within = lambda at: datetime.fromisoformat(at) >= since
        took = closes()
        return {"asked": sum(within(c["created"]) for c in got), "answered": sum(bool(c["answer"]) and within(c["answer"]["at"]) for c in got),
                "closed": sum(bool(c["closed"]) and within(c["closed"]["at"]) for c in got), "n": len(took), "buckets": buckets(took, CLOSE_BUCKETS)}

    def tests():
        raise StatsAbsent("no check run is recorded with per-area times")

    strip = {k: stats_part(fn) for k, fn in (("open", open_cell), ("resolved", resolved_cell), ("recent", recent_cell), ("median", median_cell),
                                              ("slices", slices_cell), ("loose", loose_cell), ("needs", needs_cell), ("close", close_cell))}
    panels = {k: stats_part(fn) for k, fn in (("throughput", throughput), ("age", age), ("severity", severity),
                                               ("dispatch", lambda: stats_dispatch(home)), ("runs", lambda: stats_runs(home)),
                                               ("decisions", decisions), ("tests", tests))}
    return {"now": iso(now), "tab": rp.tab, "days": STATS_DAYS, "weeks": STATS_WEEKS, "strip": strip, "panels": panels}


def stats_signature(rp: "Repo", version: str) -> tuple:
    """What the figures were computed from beyond the live state: HEAD (git dates the orders), the logs the state does not watch,
    and the hour, as ages and windows move with the clock."""
    seen: list = []
    root = rp.home / "sprint"
    for d in (rp.home, rp.home / "managed", root / "archive", *[d / "archive" for d in _entries(root, seen)]):
        _entries(d, seen)
    try:
        log = engine("dispatch_guard.py").log_path(engine("canary.py").repo_root(rp.home)).stat()
        seen.append(("dispatch", log.st_mtime_ns, log.st_size))
    except Exception:
        pass
    try:
        head = stats_git(rp.home, "rev-parse", "HEAD").strip()
    except Exception as e:
        head = str(e)
    return str(rp.home), version, head, tuple(seen), now_dt().strftime("%Y%m%d%H")


def stats_json(rp: "Repo", version: str) -> str:
    """build_stats as JSON text, computed again only when what it was computed from has changed. A build with a failed part is
    not kept: a one-off failure (a git call over its limit) is tried again by the next request."""
    with _STATS_LOCKS.setdefault(rp.tab, threading.Lock()):
        sig = stats_signature(rp, version)
        got = _STATS.get(rp.tab)
        if got is not None and got[0] == sig:
            return got[1]
        built = build_stats(rp)
        text = json.dumps(built, ensure_ascii=False)
        if not any(p.get("failed") for part in (built["strip"], built["panels"]) for p in part.values()):
            _STATS[rp.tab] = (sig, text)
        return text


class Handler(BaseHTTPRequestHandler):
    token = ""
    host = DEFAULT_HOST
    port = 0
    board_id = ""
    live = None
    timeout = 10
    server_version = "gitos-board"
    sys_version = ""

    def log_message(self, *a):
        pass

    def _names(self) -> tuple:
        """The Host values this server answers to: the address it is bound to, and `localhost` only for 127.0.0.1."""
        return (f"{self.host}:{self.port}",) + ((f"localhost:{self.port}",) if self.host == DEFAULT_HOST else ())

    def _host_ok(self) -> bool:
        return self.headers.get("Host") in self._names()

    def _send(self, code: int, body, ctype: str = "application/json; charset=utf-8", nonce: str = "none"):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", page_csp(nonce))
        self.end_headers()
        self.wfile.write(data)

    def _err(self, code: int, msg: str):
        return self._send(code, json.dumps({"error": msg}))

    def do_GET(self):
        if not self._host_ok():
            return self._err(421, "wrong host")
        path = self.path.split("?", 1)[0]
        if path == "/":
            nonce = secrets.token_urlsafe(16)
            try:
                page = (HERE / "ui" / "index.html").read_text(encoding="utf-8")
            except OSError:
                return self._send(503, UI_MISSING, "text/html; charset=utf-8", nonce=nonce)
            page = page.replace("__TITLE__", html.escape("Owner board · " + home_dir().parent.name))                        .replace("__TOKEN__", self.token).replace("__NONCE__", nonce)
            return self._send(200, page, "text/html; charset=utf-8", nonce=nonce)
        if path.startswith("/ui/"):
            m = UI_FILE_RE.fullmatch(path[len("/ui/"):])
            data = ui_file(path[len("/ui/"):])
            if data is None:
                return self._err(404, "not found")
            return self._send(200, data, UI_TYPES[m.group(2)])
        if path == "/api/state":
            live = self._live()
            if live is None:
                return None
            live.ready()                                 # the first states, bounded; then the answer is the state as of now
            live.look()
            return self._send(200, live.refresh()[1])
        if path == "/api/events":
            return self._events()
        if path.startswith("/views/"):
            got = repo_file(path[len("/views/"):])
            if got is None:
                return self._err(404, "not found")
            return self._send(200, got[0], got[1])
        if path == "/api/order":                          # a number, never a path: `?id=NNN`, and on a hub `&tab=T`
            try:
                repo = settings_repo(query_tab(self.path))
                ids = parse_qs(self.path.partition("?")[2], keep_blank_values=True).get("id") or []
                if len(ids) != 1 or not ORDER_ID_RE.fullmatch(ids[0]):
                    return self._err(400, "id is a three-digit order number.")
                files = order_files(repo, ids[0])
                if files is None:
                    return self._err(404, "No order with that number.")
                return self._send(200, json.dumps({"id": ids[0], "files": files}))
            except SettingsRefused as e:
                return self._err(e.code, e.msg)
            except (BoardError, OSError) as e:
                return self._err(503, clean(e))
        if path == "/api/stats":                          # the dashboard's figures; `tab` is the only query, never a path
            try:
                if set(parse_qs(self.path.partition("?")[2], keep_blank_values=True)) - {"tab"}:
                    return self._err(400, "the only query is tab")
                repo = settings_repo(query_tab(self.path))
                live = self._live()
                if live is None:
                    return None
                live.ready()
                return self._send(200, stats_json(repo, live.refresh()[0]))
            except SettingsRefused as e:
                return self._err(e.code, e.msg)
            except (BoardError, OSError) as e:
                return self._err(503, clean(e))
        if path in ("/api/local/runs", "/api/local/log"):
            try:
                tab = query_tab(self.path)
                rp = settings_repo(tab)
                if path == "/api/local/runs":
                    return self._send(200, json.dumps({"runs": local_runs(rp)}))
                q = parse_qs(self.path.partition("?")[2], keep_blank_values=True)
                after = q.get("after", [None])[0]
                if after is not None and not re.fullmatch(r"\d{1,12}", after):
                    return self._err(400, "after is a byte offset")
                return self._send(200, json.dumps(local_log(rp, (q.get("order") or [None])[0], None if after is None else int(after))))
            except SettingsRefused as e:
                return self._err(e.code, e.msg)
        if path.startswith("/api/settings/"):
            section = path[len("/api/settings/"):]
            if section not in SETTINGS_SECTIONS:
                return self._err(404, "no such settings section")
            try:
                return self._send(200, json.dumps(settings_read(section, settings_repo(query_tab(self.path)))))
            except SettingsRefused as e:
                return self._err(e.code, e.msg)
        if path == "/api/identity":
            return self._send(200, json.dumps({"board_id": self.board_id, "home": str(home_dir()), "board_version": BOARD_VERSION}))
        return self._err(404, "not found")

    def _live(self) -> "Live | None":
        """The live state this request names: the board's own, or with `?tab=T` (a hub) the state of the repo T is routed to,
        built from that repo's home only. T is never a path: it must be a tab `routes()` lists. Answers 400 or 404 itself and
        returns None when it names none."""
        q = self.path.partition("?")[2]
        want = parse_qs(q, keep_blank_values=True).get("tab") if q else None
        if want is None:
            return self.live
        if len(want) != 1 or not TAB_RE.fullmatch(want[0]):
            self._err(400, "tab must be one tab name")
            return None
        got = self.live.kid(want[0])
        if got is None:
            self._err(404, "no such repo tab")
        return got

    def _events(self):
        """The live stream (server-sent events): a `state` event with the version as its id on connect (unless the client's
        Last-Event-ID is already that version) and on each change, a comment every HEARTBEAT seconds of quiet. The stream waits
        on its own socket in STREAM_TICK turns, which both notices a closed tab and replaces the 10 s timeout every other
        request has; at most STREAM_MAX are open."""
        live = self._live()
        if live is None:
            return None
        if not live.ready():                             # the first state first: a slot is never held while a repo's home stalls
            return self._err(503, "state not ready")
        if not live.take_slot():
            return self._err(503, "too many open streams")
        try:
            sent, quiet = self.headers.get("Last-Event-ID") or "", time.monotonic()
            self.send_response(200)
            for k, v in (("Content-Type", "text/event-stream; charset=utf-8"), ("Cache-Control", "no-store"),
                         ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "same-origin"), ("X-Frame-Options", "DENY"),
                         ("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")):
                self.send_header(k, v)
            self.end_headers()
            self.close_connection = True
            self.connection.settimeout(STREAM_TICK)
            self.wfile.write(b"retry: 3000\n\n")
            while not live.halt.is_set():
                live.look()
                version, text = live.cur
                if version != sent:
                    self.wfile.write(f"id: {version}\nevent: state\ndata: {text}\n\n".encode("utf-8"))
                    sent, quiet = version, time.monotonic()
                elif time.monotonic() - quiet >= HEARTBEAT:
                    self.wfile.write(b": heartbeat\n\n")
                    quiet = time.monotonic()
                try:
                    if not self.connection.recv(1):      # the client sends nothing after its request: empty means it left
                        break
                except socket.timeout:
                    pass
        except OSError:                                  # a reset, an abort or a send that timed out: the client is gone
            pass
        finally:
            live.free_slot()

    def do_POST(self):
        # Read a modest body before any refusal: a reply sent while the client is still writing makes Windows reset
        # the connection, and the client would see an abort instead of the refusal.
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        raw = b""
        if 0 < n <= 4 * MAX_BODY:
            try:
                raw = self.rfile.read(n)
            except OSError:
                return None
        else:
            self.close_connection = True
        if not self._host_ok():
            return self._err(421, "wrong host")
        if self.headers.get("Origin") not in [f"http://{n}" for n in self._names()]:
            return self._err(403, "cross-origin request refused")
        # a browser sends these on a same-origin fetch(); a script sends them only by forging them
        if self.headers.get("Sec-Fetch-Site") != "same-origin" or self.headers.get("Sec-Fetch-Mode") != "cors":
            return self._err(403, "answers are accepted only from the board page in a browser")
        if not hmac.compare_digest(self.headers.get("X-Board-Token", "").encode("utf-8", "surrogateescape"),
                                   self.token.encode("utf-8")):
            return self._err(403, "missing or stale page token. Reload the board")
        if n <= 0 or n > MAX_BODY or len(raw) != n:
            return self._err(413, "body size")
        try:
            body = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self._err(400, "bad json")
        if not isinstance(body, dict):
            return self._err(400, "the body must be a JSON object")
        client = {"ua": str(self.headers.get("User-Agent", ""))[:200],
                  "sec_fetch": "/".join(str(self.headers.get(h)) for h in
                                        ("Sec-Fetch-Site", "Sec-Fetch-Mode", "Sec-Fetch-Dest"))}
        path = self.path.split("?", 1)[0]
        if path == "/api/answer":
            try:
                with file_lock():                          # re-check and append as one step against lock() and close
                    return self._answer(body, client)
            except BoardError as e:
                return self._err(503, str(e))
        if path == "/api/action":
            try:
                return self._action(body, client)
            except BoardError as e:
                return self._err(503, str(e))
        if path == "/api/note":
            note, tab = body.get("note"), body.get("tab", BASE_TABS[0])
            if not isinstance(note, str) or not note.strip():
                return self._err(400, "empty note")
            if tab not in tabs():
                return self._err(400, "not one of the board's tabs")
            try:
                append_jsonl("notes.jsonl", dict({"note": note.strip()[:MAX_NOTE], "tab": tab, "at": iso(now_dt()),
                                                  "via": "board"}, **client))
            except BoardError as e:
                return self._err(503, str(e))
            return self._send(200, '{"ok":true}')
        if path.startswith("/api/settings/"):
            saver = {"lenses": settings_save_lenses, "models": settings_save_models, "local": settings_save_local, "federation": settings_save_federation,
                                                       "harness": settings_save_harness, "cleanup": settings_save_cleanup, "flow": settings_save_flow,
                                                       "sessions": settings_save_sessions, "windows": settings_save_windows, "managed": settings_save_managed}.get(path[len("/api/settings/"):])
            if saver is None:
                return self._err(404, "no such settings section")
            try:
                rp = settings_repo(query_tab(self.path))     # a tab the board does not route is refused here, before anything is done
                if rp.tab:
                    client = dict(client, tab=rp.tab)       # each audit line says which repo it was done in
                if saver is settings_save_cleanup and body.get("action") == "measure":
                    return self._send(200, json.dumps(saver(body, client, rp)))     # up to 90 s in the client: never under the lock that holds the owner's answers
                if saver is settings_save_local and body.get("action") in ("test", "stop"):
                    return self._send(200, json.dumps(saver(body, client, rp)))     # a Test waits up to 200 s on the server: never under the lock that holds the owner's answers
                if saver is settings_save_managed and body.get("action") in ("start", "stop", "ping"):
                    return self._send(200, json.dumps(saver(body, client, rp)))     # waits up to 15 s for the window
                with file_lock():                          # re-read, write through the script, re-read: one step
                    return self._send(200, json.dumps(saver(body, client, rp)))
            except SettingsRefused as e:
                return self._send(e.code, json.dumps(dict({"error": e.msg}, **e.extra)))
            except BoardError as e:
                return self._err(503, str(e))
        return self._err(404, "not found")

    def _action(self, body: dict, client: dict):
        """One owner action: checked against the live state, then appended to data/actions.jsonl. No work-order file is touched."""
        kind, order = body.get("kind"), body.get("order")
        if kind not in ACTION_KINDS:
            return self._err(400, "not an action the board knows")
        if kind in INTAKE_KINDS:
            return self._intake_action(body, client)
        if not isinstance(order, str) or not ORDER_ID_RE.fullmatch(order):
            return self._err(404, "no such order")
        tab = body.get("tab")
        if tab is not None and (not isinstance(tab, str) or tab not in routes()):
            return self._err(404, "no such repo tab")
        st = json.loads(self.live.kid(tab).refresh()[1] if tab else self.live.refresh()[1])
        o = next((x for x in st.get("orders", []) if x.get("id") == order), None)
        if o is None:
            return self._err(404, "no such order")
        value = body.get("value")
        if kind == "severity":
            if value not in ACTION_SEVERITY:
                return self._err(400, "not a severity")
        elif kind in ("park", "note", "send-back"):
            if not isinstance(value, str) or not value.strip():
                return self._err(400, "a park, a note or a send-back needs text")
            value = value.strip()[:MAX_NOTE]
        elif value is not None:
            return self._err(400, "this action takes no value")
        if kind == "park" and o.get("status") != "open":
            return self._err(409, "the order is not open")
        if kind == "unpark" and o.get("status") != "parked":
            return self._err(409, "the order is not parked")
        if kind in ("accept", "send-back") and order in {x["id"] for x in accepted_orders(st)}:
            return self._err(409, "the order is already accepted. It waits for the orchestrator to close it")
        if kind in ("accept", "send-back") and order not in {x["id"] for x in awaiting_orders(st)}:
            return self._err(409, "the order is not awaiting accept")
        if kind == "accept" and o.get("pending"):
            return self._err(409, "the order is owed something first (its pending: or proof: line). The order cannot be accepted yet")
        version, seen = body.get("version"), body.get("order_hash")
        if not isinstance(version, str) or not VERSION_RE.fullmatch(version) or not isinstance(seen, str) or not HASH16_RE.fullmatch(seen):
            return self._err(400, "the action must name the state the owner saw")
        with file_lock():
            if sum(1 for a in acts_of(read_actions([]), tab) if not a["closed"]) >= MAX_OPEN_ACTIONS:
                return self._err(429, "too many open actions. The orchestrator has to close some")
            if kind in ("accept", "send-back") and any(a["order"] == order and not a["closed"] and a["kind"] in ("accept", "send-back")
                                                       for a in acts_of(read_actions([]), tab)):
                return self._err(409, "an accept or a send-back on this order is already waiting for the orchestrator")
            dt = now_dt()
            aid = dt.strftime("%Y%m%d-%H%M%S-%f") + "-" + secrets.token_hex(2)
            append_jsonl("actions.jsonl", dict({"id": aid, "order": order, "kind": kind, "value": value, "version": version,
                                                "hash": seen, "stale": not hmac.compare_digest(seen, str(o.get("hash"))),
                                                "at": iso(dt), "via": "board"}, **({"tab": tab} if tab else {}), **client))
        return self._send(200, json.dumps({"ok": True, "id": aid}))

    def _intake_action(self, body: dict, client: dict):
        """An owner request about a federation proposal (WO-212): `intake-accept` (no value) or `intake-decline` (a reason). It names a proposal
        that is pending in the live state now, one open request at a time. Recorded like an order action, the proposal's id in `order`;
        the board never runs the federation command and never touches intake/."""
        kind, pid, value = body.get("kind"), body.get("proposal"), body.get("value")
        if not isinstance(pid, str) or not PROPOSAL_ID_RE.fullmatch(pid):
            return self._err(404, "no such proposal")
        tab = body.get("tab")
        if tab is not None and (not isinstance(tab, str) or tab not in routes()):
            return self._err(404, "no such repo tab")
        st = json.loads((self.live.kid(tab) if tab else self.live).refresh()[1])
        if not any(x.get("id") == pid and x.get("state") == "pending" for x in (st.get("proposals") or {}).get("incoming", [])):
            return self._err(404, "no such pending proposal")
        if kind == "intake-decline":
            if not isinstance(value, str) or not value.strip():
                return self._err(400, "a decline needs a reason")
            value = value.strip()[:MAX_NOTE]
        elif value is not None:
            return self._err(400, "this action takes no value")
        version = body.get("version")
        if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
            return self._err(400, "the action must name the state the owner saw")
        with file_lock():
            acts = acts_of(read_actions([]), tab)
            if sum(1 for a in acts if not a["closed"]) >= MAX_OPEN_ACTIONS:
                return self._err(429, "too many open actions. The orchestrator has to close some")
            if any(a["order"] == pid and not a["closed"] and a["kind"] in INTAKE_KINDS for a in acts):
                return self._err(409, "an accept or a decline on this proposal is already waiting for the orchestrator")
            dt = now_dt()
            aid = dt.strftime("%Y%m%d-%H%M%S-%f") + "-" + secrets.token_hex(2)
            rec = {"id": aid, "order": pid, "kind": kind, "value": value, "version": version, "hash": "", "stale": False, "at": iso(dt), "via": "board"}
            if tab:
                rec["tab"] = tab                                   # on a hub, the repo the request was asked in
            append_jsonl("actions.jsonl", dict(rec, **client))
        return self._send(200, json.dumps({"id": aid, "ok": True}))

    def _answer(self, body: dict, client: dict):
        cid = body.get("card")
        if not isinstance(cid, str) or not ID_RE.fullmatch(cid):
            return self._err(404, "no such card")
        c = card_by_id(cid)
        if c is None:
            return self._err(404, "no such card")
        if c["status"] == "closed":
            return self._err(409, "the card is closed")
        if c["locked"] and c["answer"].get("option") is not None:      # a note-only answer authorises nothing: it stays open to an option
            return self._err(409, f"locked: Claude read this at {c['locked']}")
        note = body.get("note")
        if note is not None and not isinstance(note, str):
            return self._err(400, "the note must be text")
        option = body.get("option")
        if option is None:
            if not (note or "").strip():
                return self._err(400, "a note-only answer needs a note")
        elif not isinstance(option, str) or option not in [o["value"] for o in c["options"]]:
            return self._err(400, "not one of the card's options")
        h = body.get("card_hash")
        if not isinstance(h, str) or not SHA_RE.fullmatch(h) or not hmac.compare_digest(h, c["card_hash"]):
            return self._err(409, "the card changed. Reload and answer again")
        append_jsonl("answers.jsonl", dict({"card": cid, "option": option, "note": (note or "")[:MAX_NOTE],
                                            "card_hash": c["card_hash"], "at": iso(now_dt()), "via": "board"},
                                           **client))
        return self._send(200, '{"ok":true}')


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128                  # the default 5 refuses a page's six module requests at once when the serving thread is late: app.js then never runs (blank page)
    allow_reuse_address = os.name != "nt"     # on Windows SO_REUSEADDR would let a second server share the port

    def __init__(self, address, handler):
        self.live = handler.live                  # the live state its requests share (see Live)
        super().__init__(address, handler)

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)  # skip HTTPServer's getfqdn(), which can stall for seconds
        self.server_name, self.server_port = self.server_address[:2]

    def serve_forever(self, poll_interval=0.5):
        self.live.start()
        super().serve_forever(poll_interval)

    def server_close(self):
        self.live.stop()                          # the open streams end at their next turn
        super().server_close()


def make_server(cfg: dict) -> Server:
    handler = type("BoardHandler", (Handler,), {"token": secrets.token_urlsafe(24), "host": host_of(cfg),
                                                "port": cfg["port"], "board_id": cfg["board_id"], "live": Live()})
    return Server((host_of(cfg), cfg["port"]), handler)


def serve() -> int:
    cfg = load_config()
    srv = make_server(cfg)
    write_json(DATA / "server.json", {"pid": os.getpid(), "port": cfg["port"], "started": iso(now_dt())})
    print(f"owner board at {url(cfg)} (Ctrl+C to stop)", flush=True)
    threading.Thread(target=maintain, daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


# ------------------------------------------------------------------ ensure
def identity(host: str, port: int, timeout: float = 1.5) -> "dict | None":
    req = urllib.request.Request(f"http://{host}:{port}/api/identity", headers={"Host": f"{host}:{port}"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=timeout) as r:
            got = json.loads(r.read().decode("utf-8"))
            return got if isinstance(got, dict) else None
    except (OSError, ValueError):
        return None


def is_mine(ident, cfg: dict) -> bool:
    return isinstance(ident, dict) and ident.get("board_id") == cfg["board_id"] and ident.get("home") == str(home_dir())


def stale_note(ident) -> str:
    """A clause for `ensure`'s line when the running board serves an older BOARD_VERSION than this file on disk: it
    names both versions and says to restart. '' when the running board is current or newer. A `board_version` missing
    from /api/identity is a board from before the key existed: older. ensure never restarts anything — that is the
    operator's call."""
    v = ident.get("board_version") if isinstance(ident, dict) else None
    if isinstance(v, int) and v >= BOARD_VERSION:
        return ""
    served = f"board v{v}" if isinstance(v, int) else "an older board"
    return f" · serving {served} (files v{BOARD_VERSION}): restart the board"


def start_detached() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    kw: dict = {"stdin": subprocess.DEVNULL, "close_fds": True, "cwd": str(HERE)}
    if os.name == "nt":
        kw["creationflags"] = (getattr(subprocess, "DETACHED_PROCESS", 0x8)
                               | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
                               | getattr(subprocess, "CREATE_NO_WINDOW", 0x8000000))
    else:
        kw["start_new_session"] = True
    with open(DATA / "serve.log", "ab") as log:
        subprocess.Popen([sys.executable, str(HERE / "board.py"), "serve"], stdout=log, stderr=log, **no_window(kw))


def ensure_line(cfg: dict, tab: "str | None" = None) -> str:
    """The one line `ensure` prints: the board's address and its counts (one tab's with --tab)."""
    c = counts(tab)
    line = (f"board: {url(cfg, tab)} · {c['open']} open · {c['new_answers']} new answers · {c['new_notes']} new notes")
    if c["new_actions"]:
        line += f" · {c['new_actions']} new action{'s' if c['new_actions'] != 1 else ''}"
    if c["acted"]:
        line += f" · {len(c['acted'])} waiting to be acted on"
    w = awaiting_accept(tab)
    if w is None:
        line += " · awaiting-accept count unreadable"
    elif w:
        line += f" · {w} awaiting your accept"
    if c["problems"]:
        line += f" · {len(c['problems'])} problem(s) in its files"
    return line


def cmd_ensure(tab: "str | None" = None) -> int:
    """Start this home's board when it is not answering; never stops or restarts anything. Prints one line (that tab's
    counts, with --tab), a `restart the board` clause when a board already running serves an older BOARD_VERSION than
    these files, and a Docker warning on stderr."""
    cfg = load_config()
    host, port = host_of(cfg), cfg["port"]
    started = False
    ident = identity(host, port)
    if ident is None and not port_free(port, host):
        time.sleep(0.5)                      # a board that is still starting answers in a moment
        ident = identity(host, port)
    if ident is None:
        started = True
        if not port_free(port, host):
            print(f"board: port {cfg['port']} is held by another program. The board was not started "
                  f"(free the port, or give this home a new port in {CONFIG})")
            return 1
        start_detached()
        deadline = time.time() + 15
        while time.time() < deadline and not is_mine(ident, cfg):
            time.sleep(0.2)
            ident = identity(host, port)
        if not is_mine(ident, cfg):
            print(f"board: did not start on port {cfg['port']}. See {DATA / 'serve.log'}")
            return 1
    elif not is_mine(ident, cfg):
        print(f"board: port {cfg['port']} answers for another board (not this home's board_id). "
              f"This board was not started")
        return 1
    print(ensure_line(cfg, tab) + ("" if started else stale_note(ident)))
    warning = docker_warning(cfg)
    if warning:
        print(warning, file=sys.stderr)
    return 0


# ------------------------------------------------------------------ CLI
def take(rest: list, flag: str) -> "str | None":
    if flag not in rest:
        return None
    i = rest.index(flag)
    if i + 1 >= len(rest):
        raise BoardError(f"{flag} needs a value")
    val = rest[i + 1]
    del rest[i:i + 2]
    return val


def no_flags(rest: list) -> None:
    bad = [a for a in rest if a.startswith("--")]
    if bad:
        raise BoardError(f"unknown option {bad[0]}")


TAB_COMMANDS = ("ensure", "add-decision", "add-plan", "add-send", "list", "answer-for", "close", "notes", "summary", "actions", "action-done")


def card_flags(rest: list) -> dict:
    """The shared card flags: --ref, --where, --group, and for a decision settled with the side assessor --settled-by side-assessor,
    --asked-by NAME and --ruling RL-ID (the card is then closed at once with `close`; the Sprint decisions view lists it as settled)."""
    out = {}
    for flag, key in (("--ref", "ref"), ("--where", "where"), ("--group", "group"), ("--settled-by", "settled_by"), ("--asked-by", "asked_by"), ("--ruling", "ruling")):
        val = take(rest, flag)
        if val is not None:
            out[key] = val
    if "group" in out and out["group"] not in GROUPS:
        raise BoardError(f"--group is one of {', '.join(GROUPS)}")
    return out


def print_card_line(c: dict) -> None:
    a, v = c["answer"], c["voided"]
    tail = ""
    if a:
        tail = f"-> {a['option'] if a['option'] is not None else '(note only)'}" \
               + (f" | note: {clean(a['note'])[:80]}" if a.get("note") else "")
    elif v:
        tail = f"(the card changed after the answer {clean(v['option']) if v['option'] is not None else '(note only)'}, " \
               f"so the card is asked again)"
    print(f"{c['id']}  {c['tab']:<9} {c['status']:<8} {clean(c['title'])[:50]:<50} {tail}".rstrip())


def main(argv: "list | None" = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass
    a = list(sys.argv[1:] if argv is None else argv)
    if not a or a[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd, rest = a[0], a[1:]
    try:
        tab = take(rest, "--tab")
        if tab is not None and cmd not in TAB_COMMANDS:
            raise BoardError(f"{cmd} takes no --tab")
        if tab is not None and tab not in tabs():
            raise BoardError(f"tab must be one of {list(tabs())}")
        if cmd == "serve" and not rest:
            return serve()
        if cmd == "ensure" and not rest:
            return cmd_ensure(tab)
        if cmd == "url" and not rest:
            print(url())
            return 0
        if cmd == "register-tab":
            repo = take(rest, "--repo")
            if len(rest) != 1 or not repo:
                raise BoardError("usage: register-tab TAB --repo PATH")
            print(register_tab(rest[0], repo))
            return 0
        if cmd == "add-decision":
            details, tech, old = take(rest, "--details"), take(rest, "--tech"), take(rest, "--replaces")
            tab = tab or BASE_TABS[0]
            extra = card_flags(rest)
            no_flags(rest)
            if len(rest) < 3:
                raise BoardError("usage: add-decision TITLE BODY value=Label ...")
            if old:
                prev = card_by_id(old)
                if prev is None or prev["status"] == "closed" or prev["tab"] != tab:
                    raise BoardError(f"--replaces: {old} is not an open card of tab {tab}. Nothing was written")
            card = new_card(tab, "decision", rest[0], rest[1], parse_options(rest[2:]),
                            text_of(details) if details else "", extra=extra, tech=text_of(tech) if tech else "")
            if old:
                consume(old, f"replaced by {card['id']}")
            print(f"card {card['id']} added to {tab}: {card['title']}")
            return 0
        if cmd == "add-plan":
            table, tech, item = take(rest, "--table"), take(rest, "--tech"), take(rest, "--item")
            flags = card_flags(rest)
            no_flags(rest)
            if len(rest) != 2:
                raise BoardError("usage: add-plan PLAN_FILE TITLE [--table ROWS.json] [--tech FILE] [--item NAME]")
            sha, stored, data = store_bytes("plans", rest[0])
            extra = dict({"sha256": sha, "file": str(stored), "item": item or Path(rest[0]).name}, **flags,
                         **invisible_warning(data.decode("utf-8")))
            if table:
                extra["table"] = read_table(table)
            card = new_card(tab or BASE_TABS[0], "plan", rest[1],
                            "Nothing changes until you pick Apply it, and then only exactly this plan.",
                            [{"value": "apply", "label": "Apply it"},
                             {"value": "change", "label": "Change it (say how in the note)"},
                             {"value": "skip", "label": "Skip"}],
                            details=data.decode("utf-8"), extra=extra,
                            tech=text_of(tech) if tech else "")
            replaced = replace_older(card)
            print(f"card {card['id']} added to {card['tab']}: {card['title']}")
            print(f"stored: {stored}\n  dry-run and apply THIS file (sha256 {sha})")
            if replaced:
                print(f"  replaced: {', '.join(replaced)}")
            return 0
        if cmd == "add-send":
            to, cc, subject = take(rest, "--to"), take(rest, "--cc"), take(rest, "--subject")
            tech, item = take(rest, "--tech"), take(rest, "--item")
            flags = card_flags(rest)
            no_flags(rest)
            if len(rest) != 2 or not to:
                raise BoardError("usage: add-send DRAFT_FILE TITLE --to ADDR [--cc ADDR] [--subject TEXT] "
                                 "[--tech FILE] [--item NAME]")
            sha, stored, data = store_bytes("drafts", rest[0])
            body = (f"To {to}" + (f" | Cc {cc}" if cc else "") + (f" | Subject: {subject}" if subject else "")
                    + ". Read the whole draft below. It is sent only if it is still exactly this text.")
            extra = dict({"sha256": sha, "file": str(stored), "item": item or Path(rest[0]).name, "to": to}, **flags,
                         **invisible_warning(data.decode("utf-8")))
            if cc:
                extra["cc"] = cc
            if subject:
                extra["subject"] = subject
            card = new_card(tab or ("email" if "email" in tabs() else BASE_TABS[0]), "send", rest[1], body,
                            [{"value": "send", "label": "Send it"},
                             {"value": "change", "label": "Change it (say how in the note)"},
                             {"value": "dont", "label": "Don't send"}],
                            details=data.decode("utf-8"), extra=extra,
                            tech=text_of(tech) if tech else "")
            replaced = replace_older(card)
            print(f"card {card['id']} added to {card['tab']}: {card['title']}")
            print(f"stored: {stored}\n  send THIS file only (sha256 {sha})")
            if replaced:
                print(f"  replaced: {', '.join(replaced)}")
            return 0
        if cmd == "list" and rest in ([], ["--open"]):
            ingest_inbox()
            s = state()
            for c in s["cards"]:
                if tab not in (None, c["tab"]) or (rest and c["status"] == "closed"):
                    continue
                print_card_line(c)
                agent_read(c)
            for p in s["problems"]:
                print(f"problem: {clean(p)}")
            return 0
        if cmd == "answer-for" and len(rest) == 1:
            got = answer_for(rest[0], tab)
            print(json.dumps(got, ensure_ascii=True) if got else "null")
            return 0 if got else 1
        if cmd == "summary" and not rest:
            print(json.dumps(summary(tab), ensure_ascii=True))
            return 0
        if cmd == "actions":
            return cmd_actions(rest, tab)
        if cmd == "action-done":
            return cmd_action_done(rest, tab)
        if cmd == "close" and len(rest) == 2:
            if tab and (card_by_id(rest[0]) or {}).get("tab") != tab:
                raise BoardError(f"no card {rest[0]} in tab {tab}")
            consume(rest[0], rest[1])
            print(f"closed {rest[0]}")
            return 0
        if cmd == "notes" and not rest:
            problems: list = []
            for n in read_jsonl("notes.jsonl", ("note",), problems):
                if tab in (None, note_tab(n)):
                    print(f"{n['at']}  {clean(n['note'])}")
            for p in problems:
                print(f"problem: {clean(p)}")
            set_mark(tab)
            return 0
    except BoardError as e:
        print(f"board: {e}", file=sys.stderr)
        return 2
    print(__doc__)
    return 2


def follow_sprint() -> None:
    """Resolve the board directory the way a named sprint's session needs it (see sprint_board_dir): called once when the module is
    loaded, so the CLI and a tool that loads this file by path and calls approved() / claim() reach the same board. An explicit
    set_dir() afterwards still wins."""
    target = sprint_board_dir()
    if target is not None and not same_path(target, HERE):
        set_dir(target)


try:
    follow_sprint()
except BoardError as _refusal:
    if __name__ != "__main__":
        raise
    print(f"board: {_refusal}", file=sys.stderr)
    raise SystemExit(2)

if __name__ == "__main__":
    raise SystemExit(main())
