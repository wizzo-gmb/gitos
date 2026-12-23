#!/usr/bin/env python3
"""side_ask.py - the ask ledger of the side assessor. Standard library only.

    python side_ask.py add HOME [--id ID] --kind KIND --ref REF --from NAME [--reply-to NAME] [--card ID] [--tab TAB] [--not-sent] [--at ISO]
    python side_ask.py mark HOME ID ruled|pushback|carded|recorded|resent|need|answered [--ruling RL-ID] [--word WORD] [--recorded-in PATH] [--at ISO]
    python side_ask.py list HOME [--state STATE] [--json]
    python side_ask.py due HOME [--now ISO] [--json]       asks that need a re-send or a card (read only)
    python side_ask.py ready HOME [--json]                 asks with a ruling not yet written into their order or slice (read only)
    python side_ask.py settings HOME                       the timings in force, as JSON (read only)
    python side_ask.py settings-full HOME                  the timings plus `auto_start`, `model` and `effort`, as JSON (read only)
    python side_ask.py write-settings HOME --file F.json   the board's writer: validates and writes side-settings.json (F is a JSON object)

The ledger is `<HOME>/managed/side-asks.jsonl` (`managed/` is runtime state: never tracked). One JSON line per change; each line is the whole
record of one ask after that change and the last line of an id is its current state:
  {id, kind, ref, from, reply_to, card, tab, sent_at, state, at, resends, pushbacks, ruling, word, recorded_in, ...}
State: `sent` (accepted, waiting for a ruling), `need` (the assessor answered NEED <fact>: the asker owes the fact, then marks `answered`
and the ask is back in the state it was in; a `need` ask waits for a card as `sent` does, but is never re-sent), `not-sent` (the message was not delivered: a card is due at once), `ruled` (a ruling came,
not yet written into the order), `pushback` (the asker pushed back once, waiting for the answer), `carded` (handed to the owner as a card),
`recorded` (the ruling is written into the order or slice the ask belongs to). A second pushback on one ask is refused: it goes to the owner.

Timings are `<HOME>/managed/side-settings.json` `{"resend_min": 10, "card_min": 30, "idle_min": 10}` (every key optional; a value that is
not a positive number is ignored and the default holds). `resend_min`: an ask still `sent` or in `pushback` this long is due for ONE
re-send; `card_min`: this long, it is due for a card; `idle_min`: how long a sprint with only waiting orders left idles before it stops
(read by the sprint driver, not here). `due` and `ready` read the clock from `--now` (tests) else from the system.
Exit status: 0 done / listed, 1 refused (one line), 2 usage or an unreadable home.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

LEDGER_REL = Path("managed") / "side-asks.jsonl"
SETTINGS_REL = Path("managed") / "side-settings.json"
DEFAULT_SETTINGS = {"resend_min": 10, "card_min": 30, "idle_min": 10}
EXTRA_DEFAULTS = {"auto_start": False, "model": "", "effort": ""}     # also in side-settings.json; "" = the driver's own default model / effort
MODEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:\[\]/-]{0,79}")
KINDS = ("sign-plan", "rule", "clear-blocker", "parked-decision", "steer")     # what an ask may be; anything else is the owner's
STATES = ("sent", "not-sent", "ruled", "pushback", "carded", "recorded", "need")
MARKS = ("ruled", "pushback", "carded", "recorded", "resent", "need", "answered")
OPEN_STATES = ("sent", "pushback")                                              # waiting for the assessor
ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
REF_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/#-]{0,79}")
NAME_RE = re.compile(r"[^\x00-\x1f\x7f]{1,100}")
RULING_RE = re.compile(r"RL-\d{4}-\d{2}-\d{2}-\d+")
DENIED_TRIES = 10                    # attempts at a ledger another process holds open (a Windows sharing violation)


class AskError(Exception):
    """A refusal with its one-line reason (exit 1)."""


class UsageError(AskError):
    """A call that cannot be run at all: a home that is not a directory, a time that is not a time (exit 2)."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def stamp(when: "datetime | None" = None) -> str:
    return (when or utc_now()).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(text) -> "datetime | None":
    """An ISO time (a `Z` or an offset; none = UTC) as an aware datetime, or None when it is not one."""
    if not isinstance(text, str) or not text.strip():
        return None
    try:
        t = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def ledger_path(home) -> Path:
    return Path(home) / LEDGER_REL


def _retry(fn):
    for attempt in range(DENIED_TRIES):
        try:
            return fn()
        except PermissionError:
            if attempt == DENIED_TRIES - 1:
                raise
            time.sleep(min(0.02 * (attempt + 1), 0.15))


def read_ledger(home) -> dict:
    """{id: current record} in first-seen order; a line that is not a JSON object with an `id` is skipped."""
    path = ledger_path(home)
    try:
        text = _retry(lambda: path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return {}
    out: dict = {}
    for line in text.splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict) and isinstance(rec.get("id"), str):
            out[rec["id"]] = rec
    return out


def _append(home, rec: dict) -> None:
    path = ledger_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    gi = path.parent / ".gitignore"
    if not gi.exists():
        try:
            gi.write_text("*\n", encoding="utf-8")
        except OSError:
            pass
    line = json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n"
    with _retry(lambda: open(path, "a", encoding="utf-8", newline="\n")) as fh:
        fh.write(line)


def settings(home) -> "tuple[dict, list]":
    """-> (the timings in force, problems). The defaults hold for a missing file, a missing key or a value that is not a positive number."""
    out, problems = dict(DEFAULT_SETTINGS), []
    path = Path(home) / SETTINGS_REL
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return out, problems
    except (OSError, ValueError) as e:
        return out, [f"{SETTINGS_REL.as_posix()} cannot be read ({e.__class__.__name__}): the defaults hold"]
    if not isinstance(doc, dict):
        return out, [f"{SETTINGS_REL.as_posix()} is not a JSON object: the defaults hold"]
    for key in DEFAULT_SETTINGS:
        if key not in doc:
            continue
        v = doc[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not v > 0:
            problems.append(f"{key} is {v!r}, not a positive number: the default {DEFAULT_SETTINGS[key]} holds")
        else:
            out[key] = v
    return out, problems


def _efforts() -> tuple:
    """The effort words the drivers accept (`gitos_supervisor.EFFORT_WORDS`), imported on use: the supervisor reaches this module through compact_restore."""
    here = str(Path(__file__).resolve().parent)
    if here not in sys.path:                      # the board runs this script isolated (-I): its own folder is not on the path
        sys.path.insert(0, here)
    from gitos_supervisor import EFFORT_WORDS
    return tuple(EFFORT_WORDS)


def _as_stored(doc: dict) -> None:
    """The word `ultracode` as the effort is kept as what it stands for: `effort` `xhigh` with `ultracode` true."""
    if str(doc.get("effort", "")).strip() == "ultracode":
        doc["effort"], doc["ultracode"] = "xhigh", True


def settings_full(home) -> "tuple[dict, list]":
    """-> (the timings plus `auto_start` (default off: the sprint launcher starts a side assessor only when true), `model` and `effort`, problems).
    `ultracode` is there, true, only when the effort word asked for it."""
    out, problems = settings(home)
    out.update(EXTRA_DEFAULTS)
    try:
        doc = json.loads((Path(home) / SETTINGS_REL).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return out, problems
    if isinstance(doc, dict):
        _as_stored(doc)
        if doc.get("ultracode") is True:
            out["ultracode"] = True
        if doc.get("auto_start") is True:
            out["auto_start"] = True
        if isinstance(doc.get("model"), str) and MODEL_RE.fullmatch(doc["model"].strip()):
            out["model"] = doc["model"].strip()
        if isinstance(doc.get("effort"), str) and doc["effort"].strip() in _efforts():
            out["effort"] = doc["effort"].strip()
    return out, problems


def write_settings(home, change: dict) -> dict:
    """The board's writer for `side-settings.json`: merges `change` into the file (a value of None removes the key, so the default holds),
    refusing a key it does not know, a timing that is not a positive number, an `auto_start` that is not true/false, a `model` that is not
    one word and an `effort` that is not one of `gitos_supervisor.EFFORT_WORDS`. The effort `ultracode` is stored as `xhigh` with `ultracode`
    true; any later effort, or its removal, drops that. Written whole in one replace. -> the settings in force after the write."""
    if not isinstance(change, dict) or not change:
        raise AskError("nothing to write: the change must be a non-empty JSON object")
    for key, v in change.items():
        if key in DEFAULT_SETTINGS:
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v <= 10080):
                raise AskError(f"{key} must be a positive number of minutes (at most 10080)")
        elif key == "auto_start":
            if v is not None and not isinstance(v, bool):
                raise AskError("auto_start must be true or false")
        elif key == "model":
            if v is not None and not (isinstance(v, str) and MODEL_RE.fullmatch(v.strip())):
                raise AskError("model must be one word such as fable or opus")
        elif key == "effort":
            if v is not None and not (isinstance(v, str) and v.strip() in _efforts()):
                raise AskError("effort must be one of " + ", ".join(_efforts()))
        else:
            raise AskError(f"{key!r} is not a side assessor setting")
    path = Path(home) / SETTINGS_REL
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
        doc = doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        doc = {}
    for key, v in change.items():
        if key == "effort":
            doc.pop("ultracode", None)
        if v is None:
            doc.pop(key, None)
        else:
            doc[key] = v.strip() if isinstance(v, str) else v
    _as_stored(doc)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    tmp.replace(path)
    return settings_full(home)[0]


def new_id(home, now: "datetime | None" = None) -> str:
    """`AK-<date>-<n>`: n is one past the highest number of that date in the ledger."""
    day = (now or utc_now()).astimezone(timezone.utc).strftime("%Y-%m-%d")
    nums = [int(m.group(1)) for i in read_ledger(home) if (m := re.fullmatch(rf"AK-{day}-(\d+)", i))]
    return f"AK-{day}-{max(nums, default=0) + 1}"


def add_ask(home, *, kind, ref, sender, reply_to="", card="", tab="", ask_id="", sent=True, now: "datetime | None" = None) -> dict:
    """Append a new ask and return its record. AskError for an id in use, a kind outside KINDS or a malformed field."""
    if kind not in KINDS:
        raise AskError(f"kind {kind!r} is not one of {', '.join(KINDS)}: such a question is the owner's")
    if not REF_RE.fullmatch(ref or ""):
        raise AskError(f"ref {ref!r} is not a reference (an order or slice, e.g. WO-123 or WO-123/S1)")
    if not NAME_RE.fullmatch(sender or ""):
        raise AskError(f"from {sender!r} is not a session name")
    if reply_to and not NAME_RE.fullmatch(reply_to):
        raise AskError(f"reply-to {reply_to!r} is not a session name")
    if card and not ID_RE.fullmatch(card):
        raise AskError(f"card {card!r} is not a card id")
    if tab and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", tab):
        raise AskError(f"tab {tab!r} is not a tab name")
    when = stamp(now)
    ask_id = ask_id or new_id(home, now)
    if not ID_RE.fullmatch(ask_id):
        raise AskError(f"id {ask_id!r} is not an ask id")
    if ask_id in read_ledger(home):
        raise AskError(f"ask {ask_id} is in the ledger already")
    rec = {"id": ask_id, "kind": kind, "ref": ref, "from": sender, "sent_at": when, "state": "sent" if sent else "not-sent",
           "at": when, "resends": 0, "pushbacks": 0}
    for key, value in (("reply_to", reply_to), ("card", card), ("tab", tab)):
        if value:
            rec[key] = value
    _append(home, rec)
    return rec


def mark_ask(home, ask_id, what, *, ruling="", word="", recorded_in="", now: "datetime | None" = None) -> dict:
    """Move one ask: ruled | pushback | carded | recorded | resent. AskError for an unknown ask or a move that is not allowed."""
    cur = read_ledger(home).get(ask_id)
    if cur is None:
        raise AskError(f"no ask {ask_id} in the ledger")
    if what not in MARKS:
        raise AskError(f"{what!r} is not one of {', '.join(MARKS)}")
    if ruling and not RULING_RE.fullmatch(ruling):
        raise AskError(f"ruling {ruling!r} is not a ruling id (RL-<date>-<n>)")
    state, when = cur.get("state"), stamp(now)
    rec = dict(cur, at=when)
    if what == "resent":
        if state not in OPEN_STATES:
            raise AskError(f"ask {ask_id} is {state}: only an ask that waits for a ruling is re-sent")
        rec.update(resends=int(cur.get("resends", 0)) + 1, resent_at=when)
    elif what == "pushback":
        if int(cur.get("pushbacks", 0)) >= 1:
            raise AskError(f"ask {ask_id} was pushed back once already: a second pushback goes to the owner as a card")
        if state != "ruled":
            raise AskError(f"ask {ask_id} is {state}: only a ruling is pushed back")
        rec.update(state="pushback", pushbacks=int(cur.get("pushbacks", 0)) + 1, pushback_at=when)
    elif what == "need":
        if state not in OPEN_STATES:
            raise AskError(f"ask {ask_id} is {state}: only an ask that waits for a ruling gets a question back")
        rec.update(state="need", need_from=state, need_at=when)
    elif what == "answered":
        if state != "need":
            raise AskError(f"ask {ask_id} is {state}: only an ask with a question back is answered")
        back = cur.get("need_from") if cur.get("need_from") in OPEN_STATES else "sent"
        rec.update(state=back, answered_at=when, **{"pushback_at" if back == "pushback" else "sent_at": when})
    elif what == "recorded":
        if state != "ruled":
            raise AskError(f"ask {ask_id} is {state}: only a ruled ask is recorded into its order")
        rec.update(state="recorded", recorded_at=when)
        if recorded_in:
            rec["recorded_in"] = recorded_in
    elif what == "ruled":
        if state in ("recorded",):
            raise AskError(f"ask {ask_id} is recorded already")
        rec.update(state="ruled", ruled_at=when)
    else:
        if state in ("recorded",):
            raise AskError(f"ask {ask_id} is recorded already")
        rec.update(state="carded", carded_at=when)
    if ruling:
        rec["ruling"] = ruling
    if word:
        rec["word"] = word
    _append(home, rec)
    return rec


def waiting_since(rec: dict) -> "datetime | None":
    """The time an open ask started waiting: its pushback while in `pushback`, else when it was sent."""
    return parse_time(rec.get("pushback_at") if rec.get("state") == "pushback" else rec.get("sent_at"))


def due(home, now: "datetime | None" = None) -> list:
    """The asks that need an action now: [{id, action: "resend" | "card", ref, kind, age_min, why}]. A card beats a re-send; one re-send
    per ask; a `not-sent` ask is due for a card at once; an ask whose time cannot be read is due for a card (never silently waiting)."""
    now, (cfg, _) = now or utc_now(), settings(home)
    out = []
    for rec in read_ledger(home).values():
        state = rec.get("state")
        base = {"id": rec["id"], "ref": rec.get("ref", ""), "kind": rec.get("kind", "")}
        if state == "not-sent":
            out.append({**base, "action": "card", "age_min": 0.0, "why": "the message was not delivered"})
            continue
        if state not in OPEN_STATES + ("need",):
            continue
        since = parse_time(rec.get("need_at")) if state == "need" else waiting_since(rec)
        if since is None:
            out.append({**base, "action": "card", "age_min": None, "why": "its time cannot be read"})
            continue
        age = (now - since).total_seconds() / 60.0
        if age >= cfg["card_min"]:
            out.append({**base, "action": "card", "age_min": round(age, 1), "why": f"no ruling after {cfg['card_min']:g} min"})
        elif state != "need" and age >= cfg["resend_min"] and int(rec.get("resends", 0)) < 1:
            out.append({**base, "action": "resend", "age_min": round(age, 1), "why": f"no ruling after {cfg['resend_min']:g} min"})
    return out


def ready(home) -> list:
    """The asks whose ruling is not yet written into the order or slice: [{id, ref, kind, ruling, word, from}]."""
    return [{"id": r["id"], "ref": r.get("ref", ""), "kind": r.get("kind", ""), "ruling": r.get("ruling", ""),
             "word": r.get("word", ""), "from": r.get("from", "")}
            for r in read_ledger(home).values() if r.get("state") == "ruled"]


def _home_arg(text) -> Path:
    p = Path(text)
    if not p.is_dir():
        raise UsageError(f"{text} is not a directory (the gitos home is the first argument)")
    return p


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="side_ask.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add")
    p.add_argument("home")
    p.add_argument("--id", default="")
    p.add_argument("--kind", required=True)
    p.add_argument("--ref", required=True)
    p.add_argument("--from", dest="sender", required=True)
    p.add_argument("--reply-to", default="")
    p.add_argument("--card", default="")
    p.add_argument("--tab", default="")
    p.add_argument("--not-sent", action="store_true")
    p.add_argument("--at", default="")
    p = sub.add_parser("mark")
    p.add_argument("home")
    p.add_argument("id")
    p.add_argument("what", choices=MARKS)
    p.add_argument("--ruling", default="")
    p.add_argument("--word", default="")
    p.add_argument("--recorded-in", default="")
    p.add_argument("--at", default="")
    p = sub.add_parser("list")
    p.add_argument("home")
    p.add_argument("--state", choices=STATES)
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("due")
    p.add_argument("home")
    p.add_argument("--now", default="")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("ready")
    p.add_argument("home")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("settings")
    p.add_argument("home")
    p = sub.add_parser("settings-full")
    p.add_argument("home")
    p = sub.add_parser("write-settings")
    p.add_argument("home")
    p.add_argument("--file", required=True)
    a = ap.parse_args(argv)
    try:
        home = _home_arg(a.home)
        at = None
        for raw in (getattr(a, "at", ""), getattr(a, "now", "")):
            if raw:
                at = parse_time(raw)
                if at is None:
                    raise UsageError(f"{raw!r} is not an ISO time")
        if a.cmd == "add":
            rec = add_ask(home, kind=a.kind, ref=a.ref, sender=a.sender, reply_to=a.reply_to, card=a.card, tab=a.tab,
                          ask_id=a.id, sent=not a.not_sent, now=at)
            print(f"side_ask: {rec['id']} {rec['state']}")
        elif a.cmd == "mark":
            rec = mark_ask(home, a.id, a.what, ruling=a.ruling, word=a.word, recorded_in=a.recorded_in, now=at)
            print(f"side_ask: {rec['id']} {rec['state']}")
        elif a.cmd == "list":
            rows = [r for r in read_ledger(home).values() if not a.state or r.get("state") == a.state]
            if a.json:
                print(json.dumps(rows, indent=1, sort_keys=True))
            else:
                for r in rows:
                    print(f"{r['id']} {r.get('state')} {r.get('kind')} {r.get('ref')} from={r.get('from')}")
        elif a.cmd == "due":
            rows = due(home, at)
            if a.json:
                print(json.dumps(rows, indent=1))
            else:
                for r in rows:
                    print(f"{r['id']} {r['action']} {r['ref']} {r['why']}")
        elif a.cmd == "ready":
            rows = ready(home)
            if a.json:
                print(json.dumps(rows, indent=1))
            else:
                for r in rows:
                    print(f"{r['id']} {r['ruling'] or '-'} {r['ref']}")
        elif a.cmd == "write-settings":
            try:
                change = json.loads(Path(a.file).read_text(encoding="utf-8-sig"))
            except (OSError, ValueError) as e:
                raise AskError(f"cannot read the change file ({e.__class__.__name__})")
            print(json.dumps(write_settings(home, change)))
        else:
            cfg, problems = settings_full(home) if a.cmd == "settings-full" else settings(home)
            print(json.dumps(cfg))
            for line in problems:
                print(f"side_ask: {line}", file=sys.stderr)
    except AskError as e:
        print(f"side_ask: {e}", file=sys.stderr)
        return 2 if isinstance(e, UsageError) else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
