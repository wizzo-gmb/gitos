#!/usr/bin/env python3
"""flow.py - where each work-order stands, computed from facts, and what to do next (references/flow.md).

    python flow.py status <home> [--json]
    python flow.py next <home> [--json]
    python flow.py read <home> WO-NNN[/SN] clean|sent-back --head SHA [--branch NAME]

`status` and `next` write nothing. `read` records the orchestrator's verdict on a hand-back, the one fact with no other home,
under `<main checkout's home>/flow-state/` (a folder that ignores itself). Everything else is derived: the order files, git's
branches, worktrees and commits, the board's cards and owner actions, and a repo's report when `flow_report.py` gives one.
The same facts give the same output, byte for byte. The shapes of `--json` are a contract: field names are not changed here.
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
import time
import unicodedata
from datetime import datetime
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent

STATES = ("building", "read", "decision", "ready", "queued", "gating", "red", "gated", "merged", "done")
RANK = {s: i for i, s in enumerate(STATES)}
GATE_STATES = ("queued", "gating", "red", "gated")
SETTINGS_FILE = "flow.json"
RECORD_DIR = "flow-state"
DEFAULTS = {"done_days": 5, "workers": 1}
# an order counts as `old` once it has been in its state this many days
OLD_AFTER_DAYS = {"building": 1, "read": 1, "decision": 1, "ready": 1, "queued": 1, "gating": 1, "red": 1, "gated": 1, "merged": 14}
HISTORY_MAX = 20
TITLE_MAX, TEXT_MAX = 200, 200
ACCEPTED_RE = re.compile(r"\d{4}-\d{2}-\d{2}(?!\d)")    # `accepted:` counts only when it starts with a date (board.py and canary.py hold the same rule)
ACT_ORDER = ("resolve", "land", "gate", "fix", "carry-on", "read", "adjudicate")
NO_PASS = ("gated", "no-code")          # the report states of a branch that can land as part of a set
LIMITS = {"done_days": (1, 3650), "workers": (1, 50)}
# a branch reflog line that records a commit made on the branch itself
OWN_COMMIT = re.compile(r"(?:commit(?: \([^)]*\))?|cherry-pick|revert|am|rebase \(pick\)):|merge .*: Merge made by")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


wt = _load("_gitos_flow_worktree", SCRIPTS / "worktree.py")
cn = _load("_gitos_flow_canary", SCRIPTS / "canary.py")
li = _load("_gitos_flow_ledger_index", SCRIPTS / "ledger_index.py")


class FlowError(Exception):
    pass


# ------------------------------------------------------------------------------------------ small helpers
def clean(text, cap: int = TEXT_MAX) -> str:
    """One printable line: no control or invisible characters, at most `cap` characters."""
    line = " ".join(str(text if text is not None else "").split())
    return "".join(ch for ch in line if unicodedata.category(ch)[0] != "C")[:cap]


def stamp(ts) -> "str | None":
    """Epoch seconds as ISO 8601 with the local offset; None when no fact dates it."""
    return None if ts is None else datetime.fromtimestamp(int(ts)).astimezone().isoformat(timespec="seconds")


def seconds(value) -> "int | None":
    """An ISO date or date-time (naive means local) as epoch seconds; None when it is not one."""
    try:
        s = str(value).strip()
        return int(datetime.fromisoformat(s[:-1] + "+00:00" if s.endswith(("Z", "z")) else s).timestamp())
    except (ValueError, OverflowError, OSError):
        return None


def _earliest(values):
    found = [v for v in values if v is not None]
    return min(found) if found else None


def _latest(values):
    found = [v for v in values if v is not None]
    return max(found) if found else None


def _text(path: Path) -> "str | None":
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None


def _jsonl(path: Path) -> list:
    out = []
    for line in (_text(path) or "").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def _ids(value) -> list:
    if isinstance(value, str):
        return [value] if value.strip() else []
    return [str(v) for v in value or []]


SLICE_ID = re.compile(r"[sS]?(\d+)([a-zA-Z]?)")  # the number and its optional letter


def _label(number: str) -> str:
    """`S09B` / `09b` -> `S9b`."""
    m = SLICE_ID.fullmatch(number.strip())
    return f"S{int(m.group(1))}{m.group(2).lower()}" if m else number


def _slice_key(sid: str) -> tuple:
    m = SLICE_ID.fullmatch(sid)
    return (int(m.group(1)), m.group(2).lower()) if m else (0, sid)


def notes_body(text: "str | None") -> list:
    """What an `## Implementer notes` section says, past placeholders, comments and bare headings. "Nothing notable" is
    something said: a worker's answer. [] when there is no section or nothing in it."""
    lines = cn.all_sections_lines(text or "", cn.NOTES_HEADING) or []
    return [s for s in (ln.strip() for ln in lines)
            if s and not cn.NOTE_PLACEHOLDER_RE.match(s) and not s.startswith("<!--") and not cn.NOTE_LABEL_RE.match(s)]


def _digest(notes: dict) -> str:
    return hashlib.sha256(json.dumps(notes, sort_keys=True).encode("utf-8")).hexdigest()[:16]


# ------------------------------------------------------------------------------------------ the repository
class Repo:
    """The home the picture is read from (the main checkout's, wherever this runs) and git's answers about it."""

    def __init__(self, home_arg):
        home = Path(home_arg).resolve()
        if not home.is_dir():
            raise FlowError(f"no such home: {home_arg}")
        top = wt.toplevel(home)
        self.root, self.home, self.home_rel = None, home, None
        if top is not None:
            self.home = Path(wt.main_home(top, home)).resolve()
            self.root = Path(wt.main_checkout(top) or top).resolve()
            rel = os.path.relpath(os.path.realpath(self.home), os.path.realpath(self.root))
            if not rel.startswith(".."):
                self.home_rel = Path(rel).as_posix()
        if not (self.home / "work-orders").is_dir():
            raise FlowError(f"{home_arg} is not a home: it has no work-orders/ folder")
        self.main, self.main_sha, self.main_time = "", "", None
        self.branches, self.worktrees, self.merged = {}, {}, set()
        self._times, self._names, self._shown, self._sides = {}, {}, {}, None
        self.no_main = False
        if self.root is None:
            return
        self.main, self.main_sha = wt.main_commit(self.root)[:2]
        if not self.main_sha:
            # HEAD stands in for a main branch, unless it is an order branch: that would read as merged into itself
            if order_branch((self.git("symbolic-ref", "-q", "--short", "HEAD") or "").strip()):
                self.no_main = True
            else:
                self.main, self.main_sha = "HEAD", (self.git("rev-parse", "--verify", "-q", "HEAD") or "").strip()
        self.main_time = self.commit(self.main_sha)[0] if self.main_sha else None
        for line in (self.git("for-each-ref", "--format=%(refname:short)%09%(objectname)%09%(committerdate:unix)",
                              "refs/heads/") or "").splitlines():
            name, sha, when = line.split("\t")
            self.branches[name] = (sha, int(when))
        self.merged = set((self.git("for-each-ref", f"--merged={self.main_sha}", "--format=%(refname:short)",
                                    "refs/heads/") or "").split()) if self.main_sha else set()
        for entry in wt._entries(self.root) or []:
            if entry["branch"] and not entry["prunable"] and Path(entry["path"]).is_dir():
                self.worktrees[entry["branch"]] = Path(entry["path"])

    def git(self, *args) -> "str | None":
        # unquoted file names, so that a listed name is the name on disk
        return wt.git_ok(self.root, "-c", "core.quotepath=false", *args) if self.root is not None else None

    def ancestor(self, rev: str, of: str) -> bool:
        """True when commit `rev` is `of` or lies in its history."""
        if not of or not re.fullmatch(r"[0-9A-Za-z]{4,64}", rev or ""):
            return False
        return self.git("merge-base", "--is-ancestor", rev, of) is not None

    def landed_by_merge(self, sha: str, branch: str, nnn: str) -> bool:
        """True when a merge on the main branch took `sha` in as its side parent and names the branch or its order."""
        if self._sides is None:
            self._sides = {}
            for line in (self.git("log", "--merges", f"-n{cn.LANDED_SCAN}", "--format=%P%x09%s", self.main_sha) or "").splitlines():
                parents, _, subject = line.partition("\t")
                for parent in parents.split()[1:]:
                    self._sides.setdefault(parent, []).append(subject)
        named = re.compile(rf"(?<![\w-]){re.escape(branch)}(?![\w-])")
        return any(cn.landed_order(s) == nnn or named.search(s) for s in self._sides.get(sha, []))

    def commit(self, rev: str) -> tuple:
        """(epoch seconds, short sha) of commit `rev`; (None, "") when it is none."""
        if rev not in self._times:
            out = ""
            if re.fullmatch(r"[0-9A-Za-z]{4,64}", rev or ""):
                out = (self.git("show", "-s", "--format=%ct %h", rev + "^{commit}", "--") or "").strip()
            parts = out.split()
            self._times[rev] = (int(parts[0]), parts[1]) if len(parts) == 2 and parts[0].isdigit() else (None, "")
        return self._times[rev]

    def names(self, rev: str) -> list:
        """The order files of commit `rev`, relative to `work-orders/`."""
        if rev not in self._names:
            base = f"{self.home_rel}/work-orders/"
            out = self.git("ls-tree", "-r", "--name-only", rev, "--", base) if self.home_rel else None
            self._names[rev] = [n[len(base):] for n in (out or "").splitlines() if n.startswith(base)]
        return self._names[rev]

    def show(self, rev: str, rel: str) -> "str | None":
        key = (rev, rel)
        if key not in self._shown:
            self._shown[key] = self.git("show", f"{rev}:{self.home_rel}/work-orders/{rel}")
        return self._shown[key]


def order_files(names: list, nnn: str, sid: str) -> list:
    """The files that carry the notes of order `nnn` (of its slice `sid`, "" for all of them), from a listing."""
    found = []
    for name in names:
        head, _, rest = name.partition("/")
        if head == "resolved":
            continue
        if not rest:
            m = li.WO_FILE_RE.match(head)
            if m and m.group(1) == nnn:
                found.append(name)
            continue
        m = li.DIR_RE.match(head)
        if not m or m.group(1) != nnn:
            continue
        sm = re.match(r"^slices/S(\d+[a-z]?)(?:-[^/]*)?\.md$", rest)
        if (rest == "order.md" and not sid) or (sm and (not sid or _label(sm.group(1)) == sid)):
            found.append(name)
    return sorted(found)


class Branch:
    """One order branch `wo-NNN[-sSN]` and the facts about it."""

    def __init__(self, repo: Repo, name: str, nnn: str, sid: str):
        self.repo, self.name, self.nnn, self.sid = repo, name, nnn, sid
        self.head, self.head_time = repo.branches[name]
        self.path = repo.worktrees.get(name)
        self.merged = name in repo.merged
        self.fresh = self.merged and self._never_committed()      # no work of its own: not a landed branch
        # uncommitted changes to tracked files keep a merged branch live (a further round in the same worktree)
        self.dirty = bool(self.merged and not self.fresh and self.path
                          and (wt.git_ok(self.path, "status", "--porcelain", "--untracked-files=no") or "").strip())
        self.live = not self.merged or self.fresh or self.dirty

    def _never_committed(self) -> bool:
        said = (self.repo.git("reflog", "show", "--format=%gs", f"refs/heads/{self.name}") or "").splitlines()
        return (bool(said) and not any(OWN_COMMIT.match(s) for s in said)
                and not self.repo.landed_by_merge(self.head, self.name, self.nnn))

    def created(self) -> int:
        times = re.findall(r"@\{(\d+)", self.repo.git("reflog", "show", "--date=unix", "--format=%gd",
                                                      f"refs/heads/{self.name}") or "")
        return int(times[-1]) if times else self.head_time

    def ahead(self) -> "int | None":
        if not self.repo.main_sha:
            return None
        out = (self.repo.git("rev-list", "--count", f"{self.repo.main_sha}..{self.head}") or "").strip()
        return int(out) if out.isdigit() else 0

    def notes(self, rev: str = "") -> tuple:
        """-> (notes at `rev`, the branch tip by default; notes where it left the main branch), {file: lines}. Committed
        text only: a note still uncommitted in a worktree is a worker writing, not a hand-back."""
        repo, rev = self.repo, rev or self.head
        fork = (repo.git("merge-base", repo.main_sha, rev) or "").strip() if repo.main_sha else ""

        def at(commit):
            found = {rel: notes_body(repo.show(commit, rel)) for rel in order_files(repo.names(commit), self.nnn, self.sid)}
            return {rel: body for rel, body in found.items() if body}
        return at(rev), at(fork) if fork else {}


def order_branch(name: str) -> "tuple | None":
    """(NNN, slice id or "") of an order branch name, else None."""
    m = wt.WO_BRANCH_RE.match(name)
    if not m:
        return None
    s = re.search(r"-s(\d+[a-z]?)$", name)
    return m.group(1), _label(s.group(1)) if s else ""


# ------------------------------------------------------------------------------------------ the read record
def record_path(home: Path, branch: str) -> Path:
    return home / RECORD_DIR / (re.sub(r"[^A-Za-z0-9._-]", "_", branch) + ".json")


def read_records(home: Path) -> dict:
    """{branch: record} of the verdicts on file; an unreadable or incomplete file is no verdict."""
    out = {}
    for f in sorted((home / RECORD_DIR).glob("*.json")):
        try:
            rec = json.loads(_text(f) or "")
        except ValueError:
            continue
        if isinstance(rec, dict) and all(isinstance(rec.get(k), str) for k in ("order", "branch", "head", "verdict", "at")):
            out[rec["branch"]] = rec
    return out


# ------------------------------------------------------------------------------------------ the board's records
def board_facts(home: Path) -> "tuple[list, str]":
    """-> (decisions that name an order, why there is no board or ""). A decision is an open card (`ref`) or an open owner
    action: {order, sid, at, answered, answered_at, id, word}."""
    route, why = cn.board_route(home)
    if why is not None:
        return [], f"board-route.json {why}"
    base = Path(route["board"]) if route else home / cn.BOARD_DIRNAME
    if not base.is_dir():
        return [], "no board"
    data, tab = base / "data", route["tab"] if route else None
    out = []
    closed = {c.get("card") for c in _jsonl(data / "closed.jsonl")}
    # only a chosen option answers a card: a note alone authorises nothing
    answers = {a.get("card"): a for a in _jsonl(data / "answers.jsonl") if a.get("option") not in (None, "")}
    for f in sorted((data / "cards").glob("*.json")):
        try:
            card = json.loads(_text(f) or "")
        except ValueError:
            continue
        if not isinstance(card, dict) or card.get("id") in closed or (tab is not None and card.get("tab") != tab):
            continue
        answer = answers.get(card.get("id"))
        valid = bool(answer) and answer.get("card_hash") == card.get("card_hash")
        for m in re.finditer(r"\bWO-?(\d{3})(?!\d)(?:\s*/\s*S(\d+[a-z]?))?", str(card.get("ref", ""))):
            out.append({"order": m.group(1), "sid": _label(m.group(2)) if m.group(2) else "", "at": seconds(card.get("created")),
                        "answered": valid, "answered_at": seconds(answer.get("at")) if valid else None,
                        "id": clean(card.get("id"), 60), "word": "card"})
    done = {d.get("action") for d in _jsonl(data / "actions-done.jsonl") if d.get("outcome") in ("applied", "rejected")}
    for a in _jsonl(data / "actions.jsonl"):
        order = str(a.get("order", ""))
        if a.get("id") in done or not re.fullmatch(r"\d{3}", order) or (tab is not None and (a.get("tab") or "decisions") != tab):
            continue
        out.append({"order": order, "sid": "", "at": seconds(a.get("at")), "answered": True, "answered_at": None,
                    "id": clean(a.get("id"), 60), "word": clean(a.get("kind"), 20)})
    return out, ""


def held_orders(home: Path) -> set:
    """The orders the owner holds: from the owner actions closed as applied, as the board derives it."""
    route, why = cn.board_route(home)
    if why is not None:
        return set()
    data = (Path(route["board"]) if route else home / cn.BOARD_DIRNAME) / "data"
    done = {d.get("action"): d.get("outcome") for d in _jsonl(data / "actions-done.jsonl")}
    held = set()
    for a in _jsonl(data / "actions.jsonl"):
        if done.get(a.get("id")) != "applied" or (route and (a.get("tab") or "decisions") != route["tab"]):
            continue
        if a.get("kind") == "hold":
            held.add(str(a.get("order")))
        elif a.get("kind") in ("release", "park"):
            held.discard(str(a.get("order")))
    return held


# ------------------------------------------------------------------------------------------ settings and the repo's report
def read_settings(home: Path) -> "tuple[dict, str]":
    out = dict(DEFAULTS)
    raw = _text(home / SETTINGS_FILE)
    if raw is None:
        return out, ""
    try:
        doc = json.loads(raw)
        if not isinstance(doc, dict):
            raise ValueError
    except (ValueError, RecursionError):
        return out, f"{SETTINGS_FILE} is not a JSON object. The defaults are used"
    why = []
    for key, (low, high) in LIMITS.items():
        if key not in doc:
            continue
        if type(doc[key]) is not int:
            why.append(f"{key} is not a whole number. The default is used")
            continue
        out[key] = min(high, max(low, doc[key]))
        if out[key] != doc[key]:
            why.append(f"{key} is outside {low} to {high}. {out[key]} is used")
    return out, f"{SETTINGS_FILE}: {'; '.join(why)}" if why else ""


NO_REPORT = {"state": "none", "why": "", "at": None, "parts": [], "lands": [], "main_check": None}


def repo_report(home: Path) -> dict:
    """The repo's own gate and land facts, from `flow_report.py` beside this file; without it, none."""
    path = SCRIPTS / "flow_report.py"
    if not path.is_file():
        return dict(NO_REPORT)
    try:
        got = _load("_gitos_flow_report", path).load(home)
        if got["state"] not in ("none", "ok", "failed"):
            raise ValueError(got["state"])
        return dict(NO_REPORT, **got)
    except Exception as e:
        return dict(NO_REPORT, state="failed", why=f"the report could not be read ({type(e).__name__})")


def _rows(report: dict, key: str) -> list:
    return [r for r in report.get(key) or [] if isinstance(r, dict)] if report["state"] == "ok" else []


def _same_head(full: str, short) -> bool:
    short = str(short or "").lower()
    return len(short) >= 4 and full.startswith(short)


# ------------------------------------------------------------------------------------------ the orders
def load_orders(repo: Repo) -> "tuple[dict, dict]":
    """-> ({NNN: order} of the open and parked order files, {NNN: why} of the numbers that cannot be read)."""
    out, bad, names = {}, {}, {}
    for nnn, f in li._orders(repo.home / "work-orders"):
        names.setdefault(nnn, []).append(f.relative_to(repo.home / "work-orders").as_posix())
        if len(names[nnn]) > 1:
            out.pop(nnn, None)
            bad[nnn] = f"two open order files carry this number: {', '.join(names[nnn])}"
            continue
        try:
            out[nnn] = _order_of(nnn, f)
        except Exception as e:          # one bad order never stops the rest
            bad[nnn] = f"{names[nnn][0]} could not be read ({type(e).__name__})"
    return out, bad


def _order_of(nnn: str, f: Path) -> dict:
    info = li._info(f)
    meta = info["meta"]
    order = {"id": nnn, "path": f, "meta": meta, "title": clean(info["title"], TITLE_MAX), "sev": clean(info["severity"], 20),
             "parked": li.is_parked(meta), "pending": clean(_joined(meta.get("pending"))),
             "proof": clean(_joined(meta.get("proof"))), "accepted": bool(ACCEPTED_RE.match(str(meta.get("accepted", "")))), "landed": str(meta.get("landed", "") or "").strip(), "slices": {}}
    if f.name == "order.md":
        for sf in sorted((f.parent / "slices").glob("*.md")):
            m = re.match(r"^S(\d+[a-z]?)(?:-([^/]*))?\.md$", sf.name)
            if not m:
                continue
            sm = li.parse_front_matter(_text(sf) or "")[0]
            order["slices"][_label(m.group(1))] = {
                "path": sf, "title": clean((m.group(2) or "").replace("-", " "), TITLE_MAX),
                "status": str(sm.get("status") or "proposed").strip().lower(),
                "commit": str(sm.get("commit", "") or "").strip(), "deps": _ids(sm.get("depends_on"))}
    return order


def _joined(value) -> str:
    return ", ".join(value) if isinstance(value, list) else str(value or "")


def merge_facts(repo: Repo) -> dict:
    """{NNN: (epoch, short sha)} of the newest merge commit on the main branch whose subject lands that order."""
    out = {}
    for line in (repo.git("log", "--merges", f"-n{cn.LANDED_SCAN}", "--format=%ct%x09%h%x09%s", repo.main_sha) or "").splitlines():
        when, sha, subject = line.split("\t", 2)
        nnn = cn.landed_order(subject)
        if nnn and nnn not in out:
            out[nnn] = (int(when), sha)
    return out


def last_change(repo: Repo, path: Path) -> "int | None":
    out = (repo.git("log", "-1", "--format=%ct", "HEAD", "--", path.relative_to(repo.root).as_posix())
           if repo.home_rel else None) or ""
    return int(out.strip()) if out.strip().isdigit() else None


def part(sid: str, title: str, state: str, since=None, branch: str = "", head: str = "", **more) -> dict:
    out = {"id": sid, "title": title, "state": state, "since": since, "branch": branch, "head": head, "with": [],
           "detail": "", "sent_back": False, "no_code": False}
    out.update(more)
    return out


def branch_part(b: Branch, rec: "dict | None", title: str) -> "tuple[dict, list]":
    """The position of one live order branch, from the first thing that has not happened yet, and its history lines."""
    now, base = b.notes()
    state, since, sent_back = "building", None, False
    # a verdict is for a branch at a head, whichever of its orders it was recorded through, and only for work it read
    if rec and (b.repo.ancestor(rec["head"], b.repo.main_sha) or not b.repo.ancestor(rec["head"], b.head)):
        rec = None
    if rec:
        verdict_at = seconds(rec["at"])
        if rec["verdict"] == "clean":
            if rec["head"] == b.head:
                state, since = "ready", verdict_at
            else:
                state = "read"
        elif now and rec.get("notes") != _digest(now):
            state = "read"
        else:
            sent_back, since = True, verdict_at
    elif now and now != base:
        state = "read"
    created = b.created()
    if state == "read":
        since = b.head_time
    elif since is None:
        since = created
    history = [(created, "building", "orchestrator", f"branch {b.name}")]
    if state == "read" or rec:
        count = b.ahead()
        said = "" if count is None else f", {count} commit{'' if count == 1 else 's'}"
        history.append((b.head_time, "handed back", "worker", f"branch {b.name}{said}"))
    if rec:
        history.append((seconds(rec["at"]), "read: clean" if rec["verdict"] == "clean" else "read: sent back",
                        "orchestrator", f"head {rec['head'][:9]}"))
    return part(b.sid, title, state, since, b.name, b.head[:9], sent_back=sent_back, full=b.head), history


def apply_report(p: dict, row: dict) -> None:
    """A repo's word on a part's gate state. It moves a part that is read clean, and (except `gated`) one still building;
    a hand-back nobody has read, or one sent back, stays where it is. So no unread order branch is called to land."""
    said = str(row.get("state", ""))
    movable = ("ready",) if said == "gated" else ("ready", "building")
    if said in GATE_STATES and p["state"] in movable and not p["sent_back"]:
        p["state"], p["since"] = said, seconds(row.get("since"))
    elif said in ("gate-again", "conflict") and p["state"] == "ready":
        p["detail"] = said.replace("-", " ")
    p["no_code"] = said == "no-code"
    p["with"] = [clean(x, 80) for x in row.get("with") or []]


def carried_part(row: dict) -> "dict | None":
    """A part that only the report knows: a branch that is no order branch here."""
    said = str(row.get("state", ""))
    if said not in GATE_STATES + ("gate-again", "conflict", "no-code", "not-gated"):
        return None
    state = said if said in GATE_STATES else "ready" if said in ("gate-again", "conflict", "no-code") else "building"
    head = str(row.get("head") or "")
    return part("", "", state, seconds(row.get("since")), clean(row.get("branch"), 80), clean(head, 9), full=head,
                detail=said.replace("-", " ") if said in ("gate-again", "conflict") else "",
                no_code=said == "no-code", **{"with": [clean(x, 80) for x in row.get("with") or []]})


def together(parts: list) -> str:
    """The words naming the set these landing parts belong to, "" when each lands on its own; `next` and `status` say them."""
    sets = [p for p in parts if p["with"]]
    if not sets:
        return ""
    names = list(sets[0]["with"])
    for p in sets[1:]:
        names += [n for n in p["with"] if n != sets[0]["branch"] and n not in names]
    return f" together with {', '.join(names)}"


# ------------------------------------------------------------------------------------------ the picture
class Picture:
    """Everything derived once; `status` and `next` are two readings of it."""

    def __init__(self, home_arg, now: "float | None" = None):
        repo = self.repo = Repo(home_arg)
        self.now = time.time() if now is None else now
        self.settings, self.settings_why = read_settings(repo.home)
        self.report = repo_report(repo.home)
        self.decisions, self.board_why = board_facts(repo.home)
        self.open, self.bad = load_orders(repo)
        self.resolved = {nnn for nnn, _ in li._orders(repo.home / "work-orders" / "resolved")} - set(self.open) - set(self.bad)
        held = held_orders(repo.home)
        self.held = {n for n, o in self.open.items() if n in held and not o["parked"]}
        self.records = read_records(repo.home)
        self.waiting = {i["wo"] for i in cn.open_notes_waiting(repo.home)}
        self.merges = merge_facts(repo) if repo.root else {}
        self.branches, self.report_rows = self._branches(), {}
        for row in _rows(self.report, "parts"):
            self.report_rows[str(row.get("branch", ""))] = row
        self.entries, self.unknown, self.not_started, self.pipeline_parts = {}, dict(self.bad), [], []
        self.branch_states, self.carriers = {}, {}
        carried = self._carried()
        for nnn in sorted(self.open):
            self._place(nnn, carried.get(nnn, []))
        for p, _ in self.pipeline_parts:
            if p["state"] == "gated" or (p["state"] == "ready" and p["no_code"]):
                p["detail"] = self.blocked(p)
        self.done = self._done()

    def _branches(self) -> dict:
        """{NNN: [Branch]} of the order branches of open orders."""
        out = {}
        for name in sorted(self.repo.branches):
            found = order_branch(name)
            if found and found[0] in self.open and name != self.repo.main:
                out.setdefault(found[0], []).append(Branch(self.repo, name, *found))
        return out

    def _carried(self) -> dict:
        """{NNN: [report rows]} for the orders a reported branch carries besides the one its own name says."""
        out = {}
        for branch, row in sorted(self.report_rows.items()):
            own = order_branch(branch)
            for nnn in _ids(row.get("orders")):
                if nnn in self.open and not (own and own[0] == nnn and branch in self.repo.branches):
                    out.setdefault(nnn, []).append(row)
        return out

    def _place(self, nnn: str, carried: list) -> None:
        repo, order = self.repo, self.open[nnn]
        parts, history, merged_at, unknown = [], [], [], []
        branches = self.branches.get(nnn, [])
        live, landed_branch = {}, {}
        lands = [r for r in _rows(self.report, "lands") if nnn in _ids(r.get("orders"))]
        for b in branches:
            if order["slices"].get(b.sid, {}).get("status") == "dropped":
                continue
            if b.live and not self._leftover(order, b, lands):
                live.setdefault(b.sid if order["slices"] else "", []).append(b)
            elif not b.fresh:
                landed_branch[b.sid if order["slices"] else ""] = b
        for sid, group in sorted(live.items(), key=lambda kv: _slice_key(kv[0])):
            for b in group:
                title = order["slices"].get(sid, {}).get("title", "")
                p, lines = branch_part(b, self.records.get(b.name), title)
                row = self.report_rows.get(b.name)
                if row and _same_head(b.head, row.get("head")):
                    apply_report(p, row)
                parts.append(p)
                history += lines
        for row in carried:
            branch = str(row.get("branch", ""))
            own = order_branch(branch)
            found = None
            if own and branch in repo.branches:
                if own[0] in self.open:
                    b = next((x for x in self.branches.get(own[0], []) if x.name == branch), None)
                else:                   # the order in its name is closed; the branch carries this one
                    b = Branch(repo, branch, nnn, "")
                if b is not None and b.live:
                    found = dict(branch_part(b, self.records.get(branch), "")[0], id="")
                    if _same_head(b.head, row.get("head")):
                        apply_report(found, row)
            elif not repo.ancestor(str(row.get("head") or ""), repo.main_sha):
                found = carried_part(row)
            if found and all(p["branch"] != found["branch"] for p in parts):
                parts.append(found)

        for sid, s in sorted(order["slices"].items(), key=lambda kv: _slice_key(kv[0])):
            if s["status"] == "dropped" or sid in live:
                continue
            b = landed_branch.get(sid)
            name = b.name if b else ""
            if s["status"] == "landed":
                when, sha = repo.commit(s["commit"]) if s["commit"] else (None, "")
                when = when if when is not None else last_change(repo, s["path"])
                parts.append(part(sid, s["title"], "merged", when, name))
                merged_at.append(when)
                history.append((when, "merged", "orchestrator", f"{sid}, commit {sha}" if sha else sid))
            elif b is not None:
                parts.append(part(sid, s["title"], "merged", b.head_time, name, b.head[:9]))
                merged_at.append(b.head_time)
                history.append((b.head_time, "merged", "orchestrator", f"branch {name}"))
            elif s["status"] == "implemented" and "" not in live:
                parts.append(part(sid, s["title"], "merged", last_change(repo, s["path"])))
                merged_at.append(parts[-1]["since"])
            elif s["status"] == "in-progress" and "" not in live:
                unknown.append(f"slice {sid} is in-progress and no branch or worktree carries it")
            elif f"WO-{nnn}/{sid}" in self.waiting and "" not in live:
                parts.append(part(sid, s["title"], "merged", last_change(repo, s["path"])))
                merged_at.append(parts[-1]["since"])

        if order["landed"]:
            when, sha = repo.commit(order["landed"])
            merged_at.append(when)
            history.append((when, "merged", "orchestrator", f"commit {sha or clean(order['landed'], 40)}"))
        if nnn in self.merges:
            when, sha = self.merges[nnn]
            merged_at.append(when)
            if not any(h[1] == "merged" and h[3].endswith(sha) for h in history):
                history.append((when, "merged", "orchestrator", f"commit {sha}"))
        b = landed_branch.get("")
        if b is not None:
            merged_at.append(b.head_time)
        for r in lands:
            when = seconds(r.get("at"))
            merged_at.append(when)
            history.append((when, "landed", "repo", clean(f"{r.get('branch', '')} commit {r.get('commit', '')}", 80)))
        landed = bool(order["landed"] or nnn in self.merges or b is not None or lands
                      or any(s["status"] == "landed" for s in order["slices"].values()))
        texts = [order["path"]] + [s["path"] for s in order["slices"].values()]
        noted = any(cn.notes_filled(cn.all_sections_lines(_text(f) or "", cn.NOTES_HEADING) or [], True) for f in texts)
        if noted and not landed and not live:
            merged_at.append(last_change(repo, order["path"]))
        on_main = landed or (noted and not live)
        if b is not None and not order["slices"] and not live:
            parts.append(part("", "", "merged", _latest(merged_at), b.name, b.head[:9]))

        mine = [d for d in self.decisions if d["order"] == nnn]
        for d in mine:
            history.append((d["at"], "card opened" if d["word"] == "card" else f"owner action: {d['word']}",
                            "orchestrator" if d["word"] == "card" else "owner", d["id"]))
            if d["word"] == "card" and d["answered"]:
                history.append((d["answered_at"], "card answered", "owner", d["id"]))

        for p in parts:
            if p["branch"]:
                self.carriers.setdefault(p["branch"], set()).add(nnn)
        if order["parked"] or nnn in self.held:
            return
        asked_at = _earliest(d["at"] for d in mine)
        for p in parts:
            held_up = [d for d in mine if d["sid"] in ("", p["id"])]
            if held_up and RANK[p["state"]] > RANK["decision"]:
                p["state"], p["since"], p["detail"] = "decision", _earliest(d["at"] for d in held_up), ""
        self.pipeline_parts += [(p, nnn) for p in parts]
        for p in parts:
            if p["branch"]:
                self.branch_states.setdefault(p["branch"], set()).add(p["state"])

        positions = [p["state"] for p in parts]
        if mine:
            positions.append("decision")
        if on_main and not parts:
            positions.append("merged")
        state = min(positions, key=RANK.get) if positions else None
        if unknown and state != "building":
            self.unknown[nnn] = "; ".join(unknown)
            return
        if unknown:
            self.unknown[nnn] = "; ".join(unknown) + " (the order is placed by its other parts)"
        if state is None:
            self.not_started.append(nnn)
            return
        since = _earliest(p["since"] for p in parts if p["state"] == state)
        if state == "decision" and since is None:
            since = asked_at
        if state == "merged" and since is None:
            since = _latest(merged_at)
        entry = {"order": order, "state": state, "since": since, "parts": parts, "history": history, "mine": mine,
                 "kind": None, "owed": None, "detail": ""}
        self._kind(entry, landed, lands)
        if state == "ready":
            entry["detail"] = next((p["detail"] for p in parts if p["state"] == "ready" and p["detail"]), "")
        self.entries[nnn] = entry

    def _leftover(self, order: dict, b: Branch, lands: list) -> bool:
        """True when a branch git does not show as merged has landed all the same (a squash, a pick, a repo's own lander):
        the record of its landing is no older than its last commit."""
        if b.merged:
            return False
        # a slice branch has its slice's record; a branch for the whole order, `landed:` or else its newest landed slice
        slices = [order["slices"].get(b.sid)] if b.sid and order["slices"] else order["slices"].values()
        commits = [s["commit"] for s in slices if s and s["status"] == "landed" and s["commit"]]
        if order["landed"] and not (b.sid and order["slices"]):
            commits = [order["landed"]]
        when = _latest([self.repo.commit(c)[0] for c in commits])
        when = _latest([when] + [seconds(r.get("at")) for r in lands if str(r.get("branch", "")) == b.name])
        return when is not None and when >= b.head_time

    def adjudicate(self, nnn: str) -> list:
        """The parts of an order whose worker notes wait for adjudication: slice ids, or [""] for the order itself."""
        sids = sorted((w.split("/")[1] for w in self.waiting if w.startswith(f"WO-{nnn}/")), key=_slice_key)
        return sids or ([""] if f"WO-{nnn}" in self.waiting else [])

    def _kind(self, entry: dict, landed: bool, lands: list) -> None:
        if entry["state"] != "merged":
            return
        order = entry["order"]
        unbuilt = [sid for sid, s in sorted(order["slices"].items(), key=lambda kv: _slice_key(kv[0]))
                   if s["status"] not in ("landed", "dropped")]
        if self.adjudicate(order["id"]):
            entry["kind"], entry["owed"] = "adjudicate", "the worker's notes, not adjudicated"
        elif order["proof"]:
            entry["kind"], entry["owed"] = "proof", order["proof"]
        elif landed and not order["pending"] and not unbuilt and order["accepted"]:
            entry["kind"], entry["owed"] = "resolve", "accepted, not resolved"
        elif landed and not order["pending"] and not unbuilt:
            entry["kind"], entry["owed"] = "accept", "your accept"
        else:
            entry["kind"] = "other"
            entry["owed"] = order["pending"] or (clean(f"slices not landed: {', '.join(unbuilt)}") if unbuilt else
                                                 "a worker's notes on the main branch, with no merge on record")
        newest = max(lands, key=lambda r: seconds(r.get("at")) or 0, default=None)
        if newest and newest.get("no_code"):
            entry["detail"] = "no code"

    def _done(self) -> dict:
        """{NNN: entry} of the orders resolved within `done_days`, dated by the commit that put each there."""
        repo, out = self.repo, {}
        if repo.root is None or repo.home_rel is None:
            return out
        base = f"{repo.home_rel}/work-orders/resolved"
        cutoff = self.now - self.settings["done_days"] * 86400
        added = {}
        log = repo.git("log", "--no-renames", "--diff-filter=A", f"--since={stamp(cutoff)}", "--format=%x01%ct %h",
                       "--name-only", "HEAD", "--", base) or ""
        when = sha = None
        for line in log.splitlines():
            if line.startswith("\x01"):
                when, sha = line[1:].split()
            elif line and line not in added:
                added[line] = (int(when), sha)
        committed = set((repo.git("ls-tree", "-r", "--name-only", "HEAD", "--", base) or "").splitlines())
        for nnn, f in li._orders(repo.home / "work-orders" / "resolved"):
            rel = f.relative_to(repo.root).as_posix()
            found = added.get(rel)
            if nnn in self.open or (found is None and rel in committed) or (found and found[0] < cutoff):
                continue
            try:
                info = li._info(f)
            except Exception as e:
                self.unknown[nnn] = f"resolved/{f.name} could not be read ({type(e).__name__})"
                continue
            history =[(found[0], "closed", "orchestrator", f"commit {found[1]}")] if found else []
            out[nnn] = {"order": {"id": nnn, "title": clean(info["title"], TITLE_MAX), "sev": clean(info["severity"], 20)},
                        "state": "done", "since": found[0] if found else None, "parts": [], "history": history, "mine": [],
                        "kind": None, "owed": None, "detail": ""}
        return out

    # ---- readings ---------------------------------------------------------------------------
    def sort_key(self, nnn: str) -> tuple:
        sev = (self.open.get(nnn) or (self.done.get(nnn) or {}).get("order") or {}).get("sev", "")
        rank = li.SEVERITY_ORDER.index(sev) if sev in li.SEVERITY_ORDER else len(li.SEVERITY_ORDER)
        return rank, nnn

    def unreported(self) -> list:
        out = [] if self.report["state"] == "ok" else list(GATE_STATES)
        if self.repo.root is None:
            out += ["building", "read", "ready", "done"]
        if self.board_why:
            out.append("decision")
        return [s for s in STATES if s in out]

    def blocked(self, p: dict) -> str:
        """Why a part that has passed may not land yet, "" when nothing holds it. Every order its branch carries must be
        free; a set that lands together needs each branch known here, read clean and passed at its present head."""
        names = [p["branch"]] + p["with"]
        for name in [n for n in names if n]:
            own = order_branch(name)
            orders = set(_ids(self.report_rows.get(name, {}).get("orders"))) | self.carriers.get(name, set())
            for n in sorted(orders | ({own[0]} if own else set())):
                if n in self.bad:
                    return f"WO-{n} cannot be read"
                if n not in self.open:
                    continue
                if self.open[n]["parked"] or n in self.held:
                    return f"WO-{n} is {'parked' if self.open[n]['parked'] else 'held'}"
                sid = own[1] if own and own[0] == n else ""
                if any(d["order"] == n and (not d["sid"] or not sid or d["sid"] == sid) for d in self.decisions):
                    return f"WO-{n} awaits a decision"
            if self.branch_states.get(name, set()) - {"gated", "ready", "merged"}:
                return f"{name} is not ready"
        for name in names if p["with"] else []:
            if name not in self.repo.branches:
                return f"{name} is not a branch known here"
            if name in self.repo.merged:
                continue                # already on the main branch: nothing of it is left to land
            head = self.repo.branches[name][0]
            rec, row = self.records.get(name) or {}, self.report_rows.get(name, {})
            if rec.get("verdict") != "clean" or rec.get("head") != head:
                return f"{name} is not read clean at its head"
            if str(row.get("state", "")) not in NO_PASS or not _same_head(head, row.get("head")):
                return f"{name} has no pass for its head"
        return ""

    def next_of(self, entry: dict) -> dict:
        state, order = entry["state"], entry["order"]
        here = [p for p in entry["parts"] if p["state"] == state]
        if state == "building":
            back = any(p["sent_back"] for p in here)
            who, what = "worker", "fix what the read found and hand back" if back else "finish and hand back"
        elif state == "read":
            who, what = "orchestrator", "read the hand-back"
        elif state == "decision":
            acted = [d["word"] for d in entry["mine"] if d["word"] != "card"]
            if any(not d["answered"] for d in entry["mine"]):
                who, what = "owner", "answer the card"
            elif acted:
                who, what = "orchestrator", f"apply the owner's {acted[0]}"
            else:
                who, what = "orchestrator", "carry on: the decision is answered"
        elif state == "ready":
            who = "orchestrator"
            if entry["detail"] == "conflict":
                what = "merge the main branch, then gate it"
            elif entry["detail"] == "gate again":
                what = "gate it again"
            elif any(p["no_code"] for p in here):
                held_up = next((p["detail"] for p in here if p["no_code"] and p["detail"]), "")
                what = f"wait: {held_up}" if held_up else clean("land it" + together([p for p in here if p["no_code"]]))
            else:
                what = "gate it" if self.report["state"] == "ok" else "gate and land it"
        elif state in ("queued", "gating"):
            who, what = "repo", "wait for its turn at the gate" if state == "queued" else "wait for the gate"
        elif state == "red":
            who, what = "orchestrator", "fix what failed"
        elif state == "gated":
            held_up = next((p["detail"] for p in here if p["detail"]), "")
            who, what = ("repo", f"wait: {held_up}") if held_up else ("orchestrator", clean("land it" + together(here)))
        elif state == "merged":
            who, what = {"adjudicate": ("orchestrator", "adjudicate the notes"), "proof": ("orchestrator", "take the proof"),
                         "accept": ("owner", "accept it"), "resolve": ("orchestrator", "resolve it")}.get(entry["kind"], ("orchestrator", "settle what is owed"))
        else:
            who, what = "orchestrator", "nothing: closed"
        return {"who": who, "what": what}

    def old(self, entry: dict) -> bool:
        days = OLD_AFTER_DAYS.get(entry["state"])
        return days is not None and entry["since"] is not None and self.now - entry["since"] > days * 86400

    def at(self) -> "str | None":
        """The time of the newest fact the picture rests on (not the time it was asked for, so the same facts print the same)."""
        times = [self.repo.main_time, seconds(self.report["at"]) if self.report["at"] else None]
        for entry in list(self.entries.values()) + list(self.done.values()):
            times += [entry["since"]] + [h[0] for h in entry["history"]]
        times += [d["at"] for d in self.decisions]
        return stamp(_latest(times))

    def status(self) -> dict:
        entries = dict(self.done, **self.entries)
        off = self.unreported()
        states = []
        for state in STATES:
            if state in off:
                states.append({"id": state, "reported": False, "orders": None, "parts": None, "old": None})
                continue
            here = [e for e in entries.values() if e["state"] == state]
            seen = {(p["branch"] or (n, p["id"])) for p, n in self.pipeline_parts if p["state"] == state}
            states.append({"id": state, "reported": True, "orders": len(here), "parts": len(seen),
                           "old": sum(1 for e in here if self.old(e))})
        orders = []
        for nnn in sorted(entries, key=lambda n: (RANK[entries[n]["state"]],) + self.sort_key(n)):
            e = entries[nnn]
            history = sorted({h for h in e["history"] if h[0] is not None}, key=lambda h: (-h[0], h[1], h[3]))
            orders.append({
                "id": nnn, "title": e["order"]["title"], "sev": e["order"]["sev"], "state": e["state"], "since": stamp(e["since"]),
                "old": e["state"] not in off and self.old(e),
                "next": self.next_of(e), "kind": e["kind"], "owed": e["owed"], "detail": e["detail"], "unused": off,
                "parts": [{"id": p["id"], "title": p["title"], "state": p["state"], "branch": p["branch"], "head": p["head"],
                           "with": p["with"]} for p in e["parts"]],
                "history": [{"at": stamp(h[0]), "what": clean(h[1], 80), "by": h[2], "ref": clean(h[3], 120)}
                            for h in history[:HISTORY_MAX]]})
        check = self.report["main_check"] if self.report["state"] == "ok" else None
        if isinstance(check, dict):
            check = {"at": clean(check.get("at"), 40), "status": clean(check.get("status"), 20),
                     "reds": [clean(r, 120) for r in (check.get("reds") or [])[:20]]}
        return {"schema": "gitos.flow.v1", "at": self.at(), "settings": self.settings,
                "report": {"state": self.report["state"], "why": clean(self.report["why"], 300), "at": self.report["at"]},
                "main_check": check if isinstance(check, dict) else None,
                "counts": {"not_started": len(self.not_started), "parked": sum(1 for o in self.open.values() if o["parked"]),
                           "held": len(self.held)},
                "states": states, "orders": orders,
                "unknown": [{"id": n, "why": clean(self.unknown[n], 300)} for n in sorted(self.unknown)]}

    def acts(self) -> list:
        found, seen, named = [], set(), set()
        parts = sorted(self.pipeline_parts, key=lambda t: self.sort_key(t[1]) + (_slice_key(t[0]["id"]), t[0]["branch"]))

        def add(act, nnn, sid, text, key):
            if (act, key) not in seen:
                seen.add((act, key))
                found.append({"act": act, "order": nnn, "part": sid, "text": clean(text)})

        for p, nnn in parts:
            name = f"WO-{nnn}/{p['id']}" if p["id"] else f"WO-{nnn}"
            key = p["branch"] or (nnn, p["id"])
            state = p["state"]
            lands = state == "gated" or (state == "ready" and p["no_code"])
            if lands:
                if p["detail"] or p["branch"] and p["branch"] in named:
                    continue
                if p["with"]:
                    named.update([p["branch"]] + p["with"])
                add("land", nnn, p["id"], f"Land {name}{together([p])}", key)
            elif state == "ready":
                text = (f"Merge the main branch into {name}, then gate it" if p["detail"] == "conflict"
                        else f"Gate {name} again" if p["detail"] == "gate again"
                        else f"Gate {name}" if self.report["state"] == "ok" else f"Gate and land {name}")
                add("gate", nnn, p["id"], text, key)
            elif state == "red":
                add("fix", nnn, p["id"], f"Fix what failed on {name}", key)
            elif state == "read":
                add("read", nnn, p["id"], f"Read the hand-back of {name}", key)
        for nnn in sorted(self.open, key=self.sort_key):
            if self.open[nnn]["parked"] or nnn in self.held:
                continue
            for d in self.decisions:
                if d["order"] == nnn and d["answered"]:
                    name = f"WO-{nnn}/{d['sid']}" if d["sid"] else f"WO-{nnn}"
                    text = (f"Carry on with {name}: the decision is answered" if d["word"] == "card"
                            else f"Apply the owner's {d['word']} on {name}")
                    add("carry-on", nnn, d["sid"], text, (nnn, d["sid"], text))
            if self.entries.get(nnn, {}).get("kind") == "resolve":
                add("resolve", nnn, "", f"Resolve WO-{nnn}: the owner accepted it", (nnn, "resolve"))
            for sid in self.adjudicate(nnn):
                name = f"WO-{nnn}/{sid}" if sid else f"WO-{nnn}"
                add("adjudicate", nnn, sid, f"Adjudicate the notes of {name}", (nnn, sid))
        return sorted(found, key=lambda a: ACT_ORDER.index(a["act"]))

    def _startable(self, nnn: str) -> bool:
        order = self.open[nnn]
        if order["pending"] or order["proof"] or nnn in self.unknown:
            return False          # a parked or held order is in neither list below
        if any(self._waits_on(nnn, d) for d in _ids(order["meta"].get("depends_on"))):
            return False
        ready = [s for s in order["slices"].values() if s["status"] == "ready"]
        free = any(all(self._landed(nnn, d) for d in s["deps"]) for s in ready)
        if nnn in self.not_started:
            return free or not ready          # a folder order whose every ready slice waits is not offered
        entry = self.entries.get(nnn)
        return bool(entry) and entry["state"] == "merged" and free

    def _waits_on(self, nnn: str, dep: str) -> bool:
        """True while a linked order (`depends_on`) is open, or the slice it names has not landed."""
        if "/" in dep:
            return not self._landed(nnn, dep)
        m = re.search(r"\d{3}", dep)
        return bool(m) and m.group(0) != nnn and (m.group(0) in self.open or m.group(0) in self.bad)

    def _landed(self, nnn: str, dep: str) -> bool:
        m = re.search(r"(?:WO-?(\d{3})/)?(S\d+[a-z]?)$", dep.strip(), re.IGNORECASE)
        if not m:
            return False
        other = m.group(1) or nnn
        if other in self.resolved:
            return True
        found = self.open.get(other, {}).get("slices", {}).get(_label(m.group(2)))
        return bool(found) and found["status"] in ("landed", "dropped")

    def nexts(self) -> dict:
        building = {p["branch"] or (n, p["id"]) for p, n in self.pipeline_parts if p["state"] in ("building", "read", "red")}
        workers = self.settings["workers"]
        k = max(0, workers - len(building))
        startable = sorted((n for n in self.open if self._startable(n)), key=self.sort_key)
        owner = []
        for nnn in sorted(self.open, key=self.sort_key):
            asked = {d["id"] for d in self.decisions if d["order"] == nnn and not d["answered"]}
            if asked:
                owner.append({"order": nnn, "what": "answer the card" if len(asked) == 1 else f"answer {len(asked)} cards"})
            if self.entries.get(nnn, {}).get("kind") == "accept":
                owner.append({"order": nnn, "what": "accept it"})
        kinds = [e["kind"] for e in self.entries.values()]
        return {"schema": "gitos.flow-next.v1", "at": self.at(), "acts": self.acts(),
                "start": {"workers": workers, "busy": len(building), "k": k, "orders": startable[:k]},
                "listed": {"proof": kinds.count("proof"), "other": kinds.count("other")}, "owner": owner}

    def notes(self) -> list:
        """What this home cannot show, said in words."""
        out = []
        if self.repo.root is None:
            out.append("git: none (no branch, merge or closing date can be read)")
        elif not self.branches:
            out.append("branches: no order has a branch")
        if self.repo.no_main:
            out.append("main: no main branch can be told (no main or master, and an order branch is checked out)")
        if self.board_why:
            out.append(f"board: {self.board_why} (decisions are not visible)")
        if self.report["state"] == "none":
            out.append("gate: no report declared (the gate states are not reported)")
        elif self.report["why"]:
            out.append(f"report {self.report['state']}: {clean(self.report['why'], 300)}")
        if self.settings_why:
            out.append(self.settings_why)
        return out


# ------------------------------------------------------------------------------------------ text
def _when(value: "str | None") -> str:
    return value[:16].replace("T", " ") if value else "no date"


def status_text(picture: Picture) -> str:
    data = picture.status()
    c = data["counts"]
    live = sum(1 for o in data["orders"] if o["state"] != "done")
    lines = [f"flow: {live} order{'' if live == 1 else 's'} in the pipeline. Not started {c['not_started']}, "
             f"parked {c['parked']}, held {c['held']}",
             "states: " + ", ".join(f"{s['id']} {s['orders'] if s['reported'] else 'not reported'}" for s in data["states"])]
    for s in data["states"]:
        here = [o for o in data["orders"] if o["state"] == s["id"]]
        if not here:
            continue
        if s["id"] == "done":
            lines.append(f"done, last {data['settings']['done_days']} days: " + ", ".join("WO-" + o["id"] for o in here))
            continue
        lines.append(f"{s['id']}:")
        for o in here:
            extra = "".join([f" [{o['kind']}: {o['owed']}]" if o["kind"] else "", f" ({o['detail']})" if o["detail"] else ""])
            lines.append(f"  WO-{o['id']} {o['sev']}, since {_when(o['since'])}, {o['next']['who']}: {o['next']['what']}{extra}"
                         f" - {o['title']}")
            for p in o["parts"]:
                lines.append(f"      {p['id'] + ' ' if p['id'] else ''}{p['state']}"
                             + (f", branch {p['branch']}" if p["branch"] else ""))
    if data["unknown"]:
        lines.append("unknown:")
        lines += [f"  WO-{u['id']}: {u['why']}" for u in data["unknown"]]
    if data["main_check"]:
        m = data["main_check"]
        lines.append(f"last check of main: {m['at']} {m['status']} {', '.join(m['reds'])}".rstrip())
    lines += picture.notes()
    return "\n".join(lines) + "\n"


def next_text(picture: Picture) -> str:
    data = picture.nexts()
    acts, start = data["acts"], data["start"]
    lines = [f"now: {acts[0]['text']}" if acts else "now: nothing to resolve, land, gate, fix, read or adjudicate"]
    lines += [f"then: {a['text']}" for a in acts[1:]]
    chosen = f": {', '.join('WO-' + n for n in start['orders'])}" if start["orders"] else ""
    lines.append(f"start {len(start['orders'])}{chosen} (workers {start['workers']}, busy {start['busy']})")
    lines.append(f"listed, not ordered: proofs {data['listed']['proof']}, other {data['listed']['other']}")
    lines.append("waiting on the owner: " + ("; ".join(f"WO-{o['order']} {o['what']}" for o in data["owner"]) or "nothing"))
    lines += [f"unknown: WO-{n}: {why}" for n, why in sorted(picture.unknown.items())]
    lines += picture.notes()
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------------------------------ the verdict
def record_verdict(home_arg, ref: str, verdict: str, head: str, branch: str = "") -> list:
    """Record what the orchestrator's read of a hand-back found -> the lines to print. The record is keyed to the branch and
    the head read, so a later commit voids it. Records of resolved orders and gone branches are dropped here."""
    repo = Repo(home_arg)
    if repo.root is None or repo.home_rel is None:
        raise FlowError("no git repository holds this home, so there is no head to record a verdict for")
    m = re.fullmatch(r"(?:WO-?)?(\d{3})(?:/(S\d+[a-z]?))?", ref.strip(), re.IGNORECASE)
    if not m:
        raise FlowError(f"'{ref}' is not an order (WO-NNN) or a slice (WO-NNN/SN)")
    nnn, sid = m.group(1), _label(m.group(2)) if m.group(2) else ""
    orders, bad = load_orders(repo)
    if nnn not in orders:
        raise FlowError(f"WO-{nnn}: {bad[nnn]}" if nnn in bad else f"WO-{nnn} is not an open order")
    if not branch:
        branch = f"wo-{nnn}-{sid.lower()}" if sid else f"wo-{nnn}"
        if sid:
            branch = next((b for b in sorted(repo.branches) if order_branch(b) == (nnn, sid)), f"wo-{nnn}")
    if branch not in repo.branches:
        raise FlowError(f"there is no branch {branch} (name it with --branch)")
    full = (repo.git("rev-parse", "--verify", "-q", head + "^{commit}") or "").strip()
    if not full:
        raise FlowError(f"'{head}' is not a commit of this repository")
    own = order_branch(branch)
    # the notes read are those of the order in the branch's name, at the head read, not at the tip
    b = Branch(repo, branch, own[0] if own and own[0] in orders else nnn, own[1] if own else sid)
    now = b.notes(full)[0]
    record = {"order": nnn, "part": sid, "branch": branch, "head": full, "verdict": verdict, "at": stamp(time.time()),
              "notes": _digest(now)}
    for old_branch, old in read_records(repo.home).items():
        if old.get("order") not in orders or old_branch not in repo.branches:
            record_path(repo.home, old_branch).unlink(missing_ok=True)
    target = record_path(repo.home, branch)
    target.parent.mkdir(parents=True, exist_ok=True)
    ignore = target.parent / ".gitignore"
    if not ignore.exists():
        ignore.write_bytes(b"*\n")
    handle, temp = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
    with os.fdopen(handle, "wb") as fh:
        fh.write((json.dumps(record, indent=1) + "\n").encode("utf-8"))
    os.replace(temp, target)
    said = [f"recorded: WO-{nnn}{'/' + sid if sid else ''} {verdict} at {full[:9]} on {branch}"]
    if full != b.head:
        said.append(f"note: {branch} is at {b.head[:9]}, past the head read. This verdict does not cover it")
    if b.path and (wt.git_ok(b.path, "status", "--porcelain") or "").strip():
        said.append(f"note: the worktree of {branch} has uncommitted changes, which no verdict covers")
    return said


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="flow.py", description="Where each work-order stands, and what to do next.")
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("status", "next"):
        s = sub.add_parser(name)
        s.add_argument("home")
        s.add_argument("--json", action="store_true")
    s = sub.add_parser("read")
    s.add_argument("home")
    s.add_argument("order", help="WO-NNN or WO-NNN/SN")
    s.add_argument("verdict", choices=("clean", "sent-back"))
    s.add_argument("--head", required=True, help="the commit that was read")
    s.add_argument("--branch", default="")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        if args.command == "read":
            print("\n".join(record_verdict(args.home, args.order, args.verdict, args.head, args.branch)))
            return 0
        picture = Picture(args.home)
        if args.json:
            print(json.dumps(picture.status() if args.command == "status" else picture.nexts(), indent=1))
            if picture.settings_why:
                print(f"flow.py: {picture.settings_why}", file=sys.stderr)
        else:
            sys.stdout.write(status_text(picture) if args.command == "status" else next_text(picture))
    except (FlowError, OSError, subprocess.SubprocessError) as e:
        print(f"flow.py: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
