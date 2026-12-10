#!/usr/bin/env python3
"""side_assessor.py - the mechanics of the side assessor: find it, record and check its rulings. Standard library only.

    python side_assessor.py find HOME                  the live side assessor's session name (exit 0), else `none: <reason>` (exit 1)
    python side_assessor.py record-ruling HOME FILE    append the ruling in FILE to `<HOME>/assessments/rulings/<YYYY-MM>.md` and commit that file
    python side_assessor.py verify-ruling HOME FILE    `OK` (exit 0) or `OWNER: <reason>` (exit 1): may this ruling bind without the owner?
    python side_assessor.py reframe HOME               the owner's Re-frame: write `reframe requested <date> (owner)` into assessments/RESUME.md
    python side_assessor.py framing HOME               the goal sources, the framed date and a waiting re-frame, as JSON (read only)
    python side_assessor.py parse FILE                 the message in FILE (an ask, a ruling or a pushback) as JSON

find. The side assessor is the live managed assessor whose lock (`<HOME>/managed/LOCK-*`, role `assessor`) records `"mode": "side"` and its
session `"name"`. Exactly one live match gives its name. None, a lock whose process is gone, a lock in another mode, a lock without a name,
or more than one live match gives `none: <the reason>`: the asker then raises the question as a card for the owner (never guesses a name).

The messages (plain text; the first line is the header, `key=value` words; the rest is `Label: text` sections, a section runs to the next label).
The header line ends at its last `key=value` word (for a ruling, `read=<sha>`): nothing follows it, not even a parenthetical. A remark goes in a section:
  GITOS-ASK <id> kind=<KIND> ref=<ref> from=<session> reply-to=<session> [card=<card id>] [tab=<tab>]   Finding / Options / Recommend / Commit
  GITOS-RULING <id> <WORD> ref=<ref> read=<sha>                                              Serves / Checked by me / Bounds / [Recorded in / Owner]
  GITOS-PUSHBACK <id> ref=<ref> [from=<session>]                                             Reason / Evidence
KIND is one of side_ask.KINDS. WORD is SIGNED, RULED <x>, REFUSED, OWNER, NEED <fact> (a question back, never recorded or binding), and in
answer to a pushback REAFFIRMED or CHANGED. Bounds are the lines starting with `-`, `*` or `1.`.

record-ruling. One block per ruling, appended (the file is never rewritten above its end), the whole append and its commit done under the merge
lock of the home (`worktree.py lock`, holder `side-assessor`, one retry on contention) and the commit takes that one file only. Block:
  ## RL-<date>-<n> <WORD> <ref>            then: Ask, Serves, Read (sha), Checked by me, Bounds, Recorded in (pending: the asker fills the
  order or slice it wrote the ruling into), Owner (not overridden). A ruling missing what it needs to be checked (Serves, a read sha, Checked
  by me for a SIGNED, RULED, REAFFIRMED or CHANGED word; the ref) is refused, nothing written. The same ask and word again is not appended twice.
  If the commit fails the file is put back exactly as it was.

verify-ruling. A deterministic authority bound, in this order, first hit wins; `OK` only when none hits:
  not a binding ruling (word is not SIGNED, RULED, REAFFIRMED, CHANGED); the ask is not in the ask ledger or its ref differs; the ask's kind is
  not in side_ask.KINDS; the ask came from a Decisions-tab card (its `tab`, or its `card` found on the board in tab `decisions`, or its card
  not found); `Serves` missing or naming an id that is not a goal source (ids come from `<HOME>/goal-sources.json`, or the `Framing` section
  of `<HOME>/assessments/RESUME.md`) or one marked stale; no `Checked by me`; a bound that touches an outward or irreversible action, or a goal
  source, the brain, a standing rule or a role; an owner card for the ref in `<HOME>/board/data/cards/` (still open: not one closed in `<HOME>/board/data/closed.jsonl`,
  and not one a side assessor settled: `settled_by` `side-assessor`), the same order or slice, or the parent order. Whether `Serves` truly supports the ruling stays a judgement
  the owner reviews on the board.
goal-sources.json: a list of `{"id", "path", "stale"?}`, or `{"sources": [...]}`, or `{id: {...} | "path"}`. Framing: a bullet or table row per
source, the id first, a word `stale` on the line marks it stale.
Exit status: 0 done / OK / found, 1 refused / OWNER / none, 2 usage or an unreadable home.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import compact_restore  # noqa: E402  (record_alive: the pid is running and has the recorded start time)
import side_ask  # noqa: E402
import worktree  # noqa: E402  (the merge lock, `toplevel`, `main_home`, git)

HOLDER = "side-assessor"
ROLE_PREFIXES = ("assessor", "side-assessor")
MODE = "side"
LOCK_WAIT_S = 15.0                     # one try of the merge lock waits this long; a refused try is made once more
RETRY_PAUSE_S = 2.0
RULINGS_REL = Path("assessments") / "rulings"
RESUME_REL = Path("assessments") / "RESUME.md"
GOAL_SOURCES = "goal-sources.json"
BOARD_CARDS_REL = Path("board") / "data" / "cards"
BOARD_CLOSED_REL = Path("board") / "data" / "closed.jsonl"
DECISIONS_TAB = "decisions"
SETTLED_BY = "side-assessor"
BINDING = ("SIGNED", "RULED", "REAFFIRMED", "CHANGED")
WORDS = BINDING + ("REFUSED", "OWNER", "NEED")
NEEDS_ARG = ("RULED", "NEED")
HEADS = {"GITOS-ASK": "ask", "GITOS-RULING": "ruling", "GITOS-PUSHBACK": "pushback"}
LABELS = {"ask": ("Finding", "Options", "Recommend", "Commit"),
          "ruling": ("Serves", "Checked by me", "Bounds", "Recorded in", "Owner"),
          "pushback": ("Reason", "Evidence")}
REQUIRED_KEYS = {"ask": ("kind", "ref", "from", "reply-to"), "ruling": ("ref",), "pushback": ("ref",)}
KEY_RE = re.compile(r"^([a-z][a-z-]*)=(.*)$")
ID_RE = side_ask.ID_RE
SHA_RE = re.compile(r"[0-9a-fA-F]{7,64}")
BULLET_RE = re.compile(r"^\s*(?:[-*]|\d+[.)])\s+(.*)$")
SOURCE_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
NOT_SOURCE_IDS = ("framed", "fingerprint", "until", "note", "notes", "id", "source", "sources")   # a Framing line (or table head) that is not a source
BOUND_CLASSES = (
    ("an outward action", re.compile(
        r"\b(push\w*|publish\w*|deploy\w*|release\w*|send\w*|e-?mail\w*|upload\w*|announce\w*|tweet\w*|post(?:s|ed|ing)? to|"
        r"submit\w*|invoice\w*|pay(?:s|ing|ments?)?|purchas\w*|transfer\w*|withdraw\w*)\b", re.I)),
    ("an irreversible action", re.compile(
        r"(\b(delet\w*|destroy\w*|wip(?:e|es|ed|ing)|purg\w*|truncat\w*|drop(?:s|ped|ping)?|irreversib\w*|overwrit\w*|eras\w*|shred\w*)\b|"
        r"\brm\s+-rf\b|\breset\s+--hard\b|\brotat\w*\s+(?:the\s+)?(?:keys?|secrets?|tokens?))", re.I)),
    ("the brain, a standing rule, a role or a goal source", re.compile(
        r"(\bbrain\b|\bwiki/|\bHANDOFF\b|\bstanding\s+rules?\b|\brules\.json\b|\broles?\b|\bdirectives?\b|\bCLAUDE\.md\b|\bSKILL\.md\b|"
        r"\bgoal[- ]sources?\b)", re.I)),
)


# ---------------------------------------------------------------------------------------------------------------- the messages
def parse_message(text: str) -> dict:
    """A GITOS-ASK, GITOS-RULING or GITOS-PUSHBACK message as {"type", "id", "keys", "sections", ...}. ValueError (one line) for anything else.
    Syntax only: a kind outside side_ask.KINDS or a ruling with no Serves parses; `verify-ruling` and `record-ruling` judge them."""
    lines = (text or "").lstrip("﻿").splitlines()
    first = next((i for i, ln in enumerate(lines) if ln.strip()), None)
    if first is None:
        raise ValueError("the message is empty")
    words = lines[first].split()
    kind = HEADS.get(words[0]) if words else None
    if kind is None:
        raise ValueError(f"the first line must start with {', '.join(HEADS)}, not {lines[first].strip()[:40]!r}")
    if len(words) < 2 or not ID_RE.fullmatch(words[1]):
        raise ValueError(f"{words[0]} needs an id (letters, digits, `.`, `_`, `-`) as its second word")
    keys, phrase = {}, []
    for w in words[2:]:
        m = KEY_RE.match(w)
        if m:
            keys[m.group(1)] = m.group(2)
        elif keys:
            raise ValueError(f"{w!r} follows a key=value word: the header ends at its last key=value word (for a ruling, read=); "
                             f"put a remark in a section, not on the header line")
        else:
            phrase.append(w)
    msg = {"type": kind, "id": words[1], "keys": keys, "sections": {}, "bounds": []}
    if kind == "ruling":
        if not phrase or phrase[0] not in WORDS + ("REAFFIRMED", "CHANGED"):
            raise ValueError(f"a ruling needs a word first: {', '.join(WORDS)}")
        word, arg = phrase[0], " ".join(phrase[1:])
        if word in NEEDS_ARG and not arg:
            raise ValueError(f"{word} needs what follows it ({'the decision' if word == 'RULED' else 'the fact that is missing'})")
        msg.update(word=word, arg=arg)
    elif phrase:
        raise ValueError(f"unexpected words after the id: {' '.join(phrase)!r}")
    missing = [k for k in REQUIRED_KEYS[kind] if not keys.get(k)]
    if missing:
        raise ValueError(f"{words[0]} needs {', '.join(k + '=' for k in missing)}")
    if not ref_ok(keys.get("ref", "")):
        raise ValueError(f"ref {keys.get('ref')!r} is not a reference (an order or slice, e.g. WO-123 or WO-123/S1)")
    label_re = re.compile(r"^(" + "|".join(re.escape(x) for x in LABELS[kind]) + r")\s*:\s*(.*)$", re.I)
    canon = {x.lower(): x for x in LABELS[kind]}
    cur = None
    for ln in lines[first + 1:]:
        m = label_re.match(ln)
        if m:
            cur = canon[m.group(1).lower()]
            msg["sections"][cur] = [m.group(2)]
        elif cur is not None:
            msg["sections"][cur].append(ln)
    msg["sections"] = {k: "\n".join(v).strip() for k, v in msg["sections"].items()}
    if kind == "ruling":
        msg["bounds"] = bound_items(msg["sections"].get("Bounds", ""))
    return msg


def ref_ok(ref: str) -> bool:
    return bool(side_ask.REF_RE.fullmatch(ref or ""))


def bound_items(text: str) -> list:
    """The bounds of a ruling: one item per bullet (`-`, `*`, `1.`), a line that is not one continues the item above; no bullets, one per line."""
    items = []
    for ln in (text or "").splitlines():
        m = BULLET_RE.match(ln)
        if m:
            items.append(m.group(1).strip())
        elif ln.strip() and items:
            items[-1] += " " + ln.strip()
        elif ln.strip():
            items.append(ln.strip())
    return items


# ---------------------------------------------------------------------------------------------------------------------- find
def find_side(home) -> "tuple[str | None, str]":
    """-> (session name, "") for exactly one live side assessor, else (None, why not)."""
    folder = Path(home) / compact_restore.MANAGED_DIR
    seen, live, notes = [], [], []
    for path in sorted(folder.glob("LOCK-*")) if folder.is_dir() else []:
        if path.suffix in (".retire", ".takeover") or path.name.endswith(".gitos-lock"):
            continue
        try:
            rec = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            notes.append(f"{path.name} cannot be read as a lock")
            continue
        if not isinstance(rec, dict) or not str(rec.get("role", "")).startswith(ROLE_PREFIXES):
            continue
        seen.append(path.name)
        if not compact_restore.record_alive(rec):
            notes.append(f"{path.name} is stale (pid {rec.get('pid')} is gone)")
        elif rec.get("mode") != MODE:
            notes.append(f"{path.name} is a live assessor in {rec.get('mode') or 'assessment'} mode, not side mode")
        elif not isinstance(rec.get("name"), str) or not side_ask.NAME_RE.fullmatch(rec["name"]):
            notes.append(f"{path.name} is a live side assessor whose lock has no session name")
        else:
            live.append(rec["name"])
    if len(live) == 1:
        return live[0], ""
    if len(live) > 1:
        return None, f"{len(live)} live side assessors ({', '.join(live)}): the session to message is ambiguous"
    if not seen:
        return None, "no managed assessor lock in this home: no side assessor is running"
    return None, "; ".join(notes)


# ------------------------------------------------------------------------------------------------------------- the authority bound
def _source_entries(doc) -> dict:
    """{id: {"path", "stale"}} from the parsed goal-sources.json document."""
    rows = doc.get("sources", doc) if isinstance(doc, dict) else doc
    out = {}
    items = rows.items() if isinstance(rows, dict) else ((r.get("id") if isinstance(r, dict) else r, r) for r in (rows or []))
    for sid, row in items:
        if not isinstance(sid, str) or not SOURCE_ID_RE.fullmatch(sid):
            continue
        if isinstance(row, dict):
            out[sid] = {"path": str(row.get("path", "")).split("#")[0], "stale": row.get("stale") is True}
        else:
            out[sid] = {"path": str(row).split("#")[0] if isinstance(row, str) and row != sid else "", "stale": False}
    return out


def _framing_entries(text: str) -> dict:
    """{id: {"path", "stale"}} from the `Framing` section of the side resume (a bullet or a table row per source, the id first)."""
    out, level, inside = {}, 0, False
    for ln in text.splitlines():
        h = re.match(r"^(#{1,6})\s+(.*?)\s*$", ln)
        if h:
            if inside and len(h.group(1)) <= level:
                break
            if not inside and h.group(2).lower().startswith("framing"):
                inside, level = True, len(h.group(1))
            continue
        if not inside:
            continue
        m = BULLET_RE.match(ln) or re.match(r"^\s*\|\s*(.*)$", ln)
        if not m:
            continue
        body = m.group(1).strip().lstrip("|").strip()
        first = re.split(r"[\s|]+", body, maxsplit=1)[0].strip("`*:,;·—-")
        if not SOURCE_ID_RE.fullmatch(first) or first.lower() in NOT_SOURCE_IDS:
            continue
        path = next((t.strip("`|,;()").split("#")[0] for t in re.split(r"[\s|]+", body)[1:] if "/" in t or "\\" in t), "")
        out[first] = {"path": path, "stale": bool(re.search(r"\bstale\b", body, re.I))}
    return out


def goal_sources(home) -> dict:
    """{id: {"path", "stale"}} of the goal sources this home names: `goal-sources.json` first, then the resume's Framing for ids not in it."""
    out = {}
    try:
        out = _source_entries(json.loads((Path(home) / GOAL_SOURCES).read_text(encoding="utf-8-sig")))
    except (OSError, ValueError):
        pass
    try:
        framing = _framing_entries((Path(home) / RESUME_REL).read_text(encoding="utf-8-sig"))
    except OSError:
        framing = {}
    for sid, row in framing.items():
        out.setdefault(sid, row)
    return out


def ref_parts(ref: str) -> "tuple[str, str]":
    order, _, rest = (ref or "").upper().partition("/")
    return order.strip(), rest.strip()


def refs_overlap(a: str, b: str) -> bool:
    """The same order or slice, or one is the order the other is a slice of."""
    (oa, sa), (ob, sb) = ref_parts(a), ref_parts(b)
    return bool(oa) and oa == ob and (sa == sb or not sa or not sb)


def board_cards(home) -> list:
    """The board's card files under `<home>/board/data/cards/`, as parsed objects (read only; an unreadable file is skipped)."""
    out = []
    folder = Path(home) / BOARD_CARDS_REL
    for p in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            c = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(c, dict) and isinstance(c.get("id"), str):
            out.append(c)
    return out


def closed_card_ids(home) -> set:
    """The ids of the board's closed cards, from `<home>/board/data/closed.jsonl` (read only; a bad line or a missing file adds nothing).
    The board never removes a closed card's file: closing appends a line here."""
    out = set()
    try:
        lines = (Path(home) / BOARD_CLOSED_REL).read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict) and isinstance(rec.get("card"), str):
            out.add(rec["card"])
    return out


def bound_hits(bounds: list, sources: dict) -> "str | None":
    """Why a bound touches what the assessor may not decide alone (the class and the bound), or None."""
    paths = [s["path"].replace("\\", "/") for s in sources.values() if s.get("path")]
    for item in bounds:
        for label, rx in BOUND_CLASSES:
            m = rx.search(item)
            if m:
                return f"a bound touches {label} ({m.group(0).strip()!r}): {item[:80]}"
        flat = item.replace("\\", "/")
        hit = next((p for p in paths if p in flat), None)
        if hit:
            return f"a bound touches the goal source {hit}: {item[:80]}"
    return None


def verify_ruling(home, text: str) -> "tuple[bool, str]":
    """-> (True, "") when the ruling may bind without the owner, else (False, why it goes to the owner). First hit wins, in the order of the module doc."""
    try:
        msg = parse_message(text)
    except ValueError as e:
        return False, f"not a readable ruling: {e}"
    if msg["type"] != "ruling":
        return False, f"the message is a GITOS-{msg['type'].upper()}, not a ruling"
    if msg["word"] not in BINDING:
        return False, f"the word is {msg['word']}: that is not a ruling that binds"
    ask = side_ask.read_ledger(home).get(msg["id"])
    if ask is None:
        return False, f"ask {msg['id']} is not in the ask ledger"
    if ask.get("ref") and not refs_overlap(ask["ref"], msg["keys"]["ref"]):
        return False, f"the ruling is on {msg['keys']['ref']} but the ask was on {ask['ref']}"
    if ask.get("kind") not in side_ask.KINDS:
        return False, f"the ask's kind {ask.get('kind')!r} is not one the assessor rules on ({', '.join(side_ask.KINDS)})"
    cards = board_cards(home)
    by_id = {c["id"]: c for c in cards}
    if ask.get("tab") == DECISIONS_TAB:
        return False, "the ask came from a Decisions-tab card: those are the owner's"
    if ask.get("card"):
        card = by_id.get(ask["card"])
        if card is None:
            return False, f"the ask's card {ask['card']} is not on the board, so its tab cannot be checked"
        if card.get("tab") == DECISIONS_TAB:
            return False, f"the ask came from the Decisions-tab card {card['id']}: those are the owner's"
    sources = goal_sources(home)
    serves = msg["sections"].get("Serves", "")
    ids = [part.split()[0].strip("`*") for part in re.split(r"[,;]", serves) if part.strip()]
    if not ids:
        return False, "the ruling has no Serves: it must name the goal source it serves"
    unknown = [i for i in ids if i not in sources]
    if unknown:
        return False, f"Serves names {', '.join(unknown)}, which is not a goal source of this home"
    stale = [i for i in ids if sources[i].get("stale")]
    if stale:
        return False, f"Serves names {', '.join(stale)}, a goal source marked stale: the goal is to be re-framed first"
    if not msg["sections"].get("Checked by me"):
        return False, "the ruling has no `Checked by me`: it carries no evidence of what the assessor looked at"
    why = bound_hits(msg["bounds"], sources)
    if why:
        return False, why
    closed = closed_card_ids(home)
    mine = [c for c in cards if c["id"] not in closed and c.get("settled_by") != SETTLED_BY and isinstance(c.get("ref"), str) and refs_overlap(c["ref"], msg["keys"]["ref"])]
    if mine:
        return False, f"the owner has a card on {msg['keys']['ref']} ({mine[0]['id']}, tab {mine[0].get('tab')}): the owner's answer wins"
    return True, ""


# ------------------------------------------------------------------------------------------------------------------ the record
def ruling_gaps(msg: dict) -> list:
    """What a ruling lacks to be recorded (and later checked), as a list of short phrases; [] when complete."""
    if msg["type"] != "ruling":
        return [f"it is a GITOS-{msg['type'].upper()}, not a ruling"]
    if msg["word"] == "NEED":
        return ["NEED is a question back to the asker, not a ruling"]
    gaps = []
    if msg["word"] in BINDING:
        if not SHA_RE.fullmatch(msg["keys"].get("read", "")):
            gaps.append("read=<commit sha> (the commit the assessor read)")
        for label in ("Serves", "Checked by me"):
            if not msg["sections"].get(label):
                gaps.append(label)
    return gaps


def month_file(home, day: str) -> Path:
    return Path(home) / RULINGS_REL / f"{day[:7]}.md"


def render_block(msg: dict, rl: str, ask: "dict | None") -> str:
    def indent(text):
        return text.replace("\n", "\n  ")
    word = msg["word"] + (f" {msg['arg']}" if msg["arg"] else "")
    who = f" ({ask['kind']}, from {ask['from']}, sent {ask['sent_at']})" if ask and ask.get("sent_at") else ""
    out = [f"## {rl} {msg['word']} {msg['keys']['ref']}", f"- Ask: {msg['id']}{who}; ruling {word}"]
    out.append(f"- Serves: {indent(msg['sections'].get('Serves') or '-')}")
    out.append(f"- Read: {msg['keys'].get('read') or '-'}")
    out.append(f"- Checked by me: {indent(msg['sections'].get('Checked by me') or '-')}")
    out.append("- Bounds:")
    out += [f"  {n}. {indent(b)}" for n, b in enumerate(msg["bounds"], 1)] or ["  (none)"]
    out.append(f"- Recorded in: {indent(msg['sections'].get('Recorded in') or 'pending (the asker writes the ruling into the order or slice)')}")
    out.append(f"- Owner: {indent(msg['sections'].get('Owner') or 'not overridden')}")
    return "\n".join(out) + "\n"


def _git_commit(root: Path, rel: str, message: str, sleep) -> "tuple[bool, str]":
    """Stage and commit exactly `rel`; one retry (git's own index lock is the contention). -> (ok, the new commit's short id or the error)."""
    err = ""
    for attempt in range(2):
        rc, _, e = worktree.git(root, "add", "--", rel)
        if rc == 0:
            rc, _, e = worktree.git(root, "commit", "-q", "--only", "-m", message, "--", rel)
            if rc == 0:
                return True, (worktree.git_ok(root, "rev-parse", "--short", "HEAD") or "").strip()
        lines = [ln for ln in (e or "").strip().splitlines() if ln.strip() and not ln.startswith("warning:")]
        err = lines[-1].strip() if lines else "git did not run"
        if attempt == 0:
            sleep(RETRY_PAUSE_S)
    worktree.git(root, "reset", "-q", "--", rel)
    return False, err


def record_ruling(home, text: str, *, today: "str | None" = None, sleep=time.sleep, lock_wait: float = LOCK_WAIT_S) -> "tuple[bool, str]":
    """Append the ruling in `text` to the month's record and commit it. -> (ok, message: the RL id and commit, or why not)."""
    try:
        msg = parse_message(text)
    except ValueError as e:
        return False, f"not a readable ruling: {e}"
    gaps = ruling_gaps(msg)
    if gaps:
        return False, "not recorded, the ruling lacks: " + "; ".join(gaps)
    root = worktree.toplevel(home)
    if root is None:
        return False, f"{home} is not inside a git work tree: a ruling is committed, so nothing was written"
    day = today or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path = month_file(home, day)
    rel = Path(os.path.relpath(path.resolve(), root.resolve())).as_posix()
    mhome = worktree.main_home(root, Path(home))
    pid, got, why = os.getpid(), False, ""
    for attempt in range(2):
        got, why, _ = worktree.lock_acquire(mhome, HOLDER, pid, lock_wait)
        if got:
            break
        if attempt == 0:
            sleep(RETRY_PAUSE_S)
    if not got:
        return False, f"not recorded, the merge lock could not be had after a retry: {why}"
    old = path.read_bytes() if path.is_file() else None
    try:
        body = old.decode("utf-8") if old is not None else f"# Rulings {day[:7]}\n\nAppend-only: one block per ruling of the side assessor, never edited above its end.\n"
        pat = re.compile(rf"^## (RL-\d{{4}}-\d{{2}}-\d{{2}}-\d+) {re.escape(msg['word'])} {re.escape(msg['keys']['ref'])}\n- Ask: {re.escape(msg['id'])}[ ;(]", re.M)
        dup = pat.search(body)
        if dup:
            return True, f"already recorded as {dup.group(1)}; nothing was appended"
        n = 1 + max([int(m.group(1)) for m in re.finditer(rf"^## RL-{re.escape(day)}-(\d+) ", body, re.M)] or [0])
        rl = f"RL-{day}-{n}"
        block = render_block(msg, rl, side_ask.read_ledger(home).get(msg["id"]))
        new = body + ("" if body.endswith("\n\n") else "\n") + block
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        tmp.write_text(new, encoding="utf-8", newline="\n")
        os.replace(tmp, path)
        ok, detail = _git_commit(root, rel, f"rulings: {rl} {msg['word']} {msg['keys']['ref']} (side assessor)", sleep)
        if not ok:
            if old is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(old)
            return False, f"not recorded, the commit failed ({detail}); the file is as it was"
        return True, f"recorded {rl} (commit {detail})"
    finally:
        worktree.lock_release(mhome, HOLDER, pid, True)


# ------------------------------------------------------------------------------------------------------------- owner re-frame
def reframe_request(home, today: "str | None" = None) -> "tuple[bool, str]":
    """The owner's Re-frame: append `reframe requested <date> (owner)` to `assessments/RESUME.md`, which the side assessor reads at its next
    load (and then does a first framing). Idempotent for one date. A home with no resume file has nothing to re-frame: the next load frames
    anyway, so this refuses and writes nothing. -> (ok, one line)."""
    path = Path(home) / RESUME_REL
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return False, f"{RESUME_REL.as_posix()} does not exist: the side assessor has not framed yet, so its first load does it"
    line = f"reframe requested {today or datetime.now(timezone.utc).strftime('%Y-%m-%d')} (owner)"
    if line in text.splitlines():
        return True, f"already requested: {line}"
    path.write_text(text.rstrip("\n") + "\n\n" + line + "\n", encoding="utf-8", newline="\n")
    return True, line


def framing(home) -> dict:
    """What the side assessor works from, for the board: `sources` ({id: {path, stale}}, see goal_sources) and `framed` (the date on the
    resume's `framed:` line, "" when none), `reframe` (an owner re-frame line is waiting)."""
    framed, pending = "", False
    try:
        text = (Path(home) / RESUME_REL).read_text(encoding="utf-8-sig")
    except OSError:
        text = ""
    m = re.search(r"(?im)^\W*framed\W*(?:on\W+)?(\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2})?)", text)
    if m:
        framed = m.group(1)
    pending = bool(re.search(r"(?m)^reframe requested \S+ \(owner\)\s*$", text))
    return {"sources": goal_sources(home), "framed": framed, "reframe": pending}


# ------------------------------------------------------------------------------------------------------------------------- cli
def _read(path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except OSError as e:
        raise SystemExit(f"side_assessor: cannot read {path} ({e.__class__.__name__})") from None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="side_assessor.py", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("find", "record-ruling", "verify-ruling", "reframe", "framing"):
        p = sub.add_parser(name)
        p.add_argument("home")
        if name in ("record-ruling", "verify-ruling"):
            p.add_argument("file")
    sub.add_parser("parse").add_argument("file")
    a = ap.parse_args(argv)
    if a.cmd != "parse" and not Path(a.home).is_dir():
        print(f"side_assessor: {a.home} is not a directory (the gitos home is the first argument)", file=sys.stderr)
        return 2
    if a.cmd == "find":
        name, why = find_side(a.home)
        print(name if name else f"none: {why}")
        return 0 if name else 1
    if a.cmd == "reframe":
        ok, said = reframe_request(a.home)
        print(f"side_assessor: {said}", file=None if ok else sys.stderr)
        return 0 if ok else 1
    if a.cmd == "framing":
        print(json.dumps(framing(a.home)))
        return 0
    if a.cmd == "parse":
        try:
            print(json.dumps(parse_message(_read(a.file)), indent=1))
        except ValueError as e:
            print(f"side_assessor: {e}", file=sys.stderr)
            return 1
        return 0
    if a.cmd == "verify-ruling":
        ok, why = verify_ruling(a.home, _read(a.file))
        print("OK" if ok else f"OWNER: {why}")
        return 0 if ok else 1
    ok, said = record_ruling(a.home, _read(a.file))
    print(f"side_assessor: {said}", file=None if ok else sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
