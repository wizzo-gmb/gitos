#!/usr/bin/env python3
"""upkeep.py - the memory keeper (WO-203). Standard library only; deterministic (no model call, no network).

Every store a role reads at start (RESUME, a sprint's STATE.md, the assessor's resume file, the brain's rules pages, the handoff, the
repo CLAUDE.md, and, read-only, a harness's project memory and the global CLAUDE.md) holds *entries*; this tool reads them and
reports what no structural check can: an entry past its end, held twice, contradicted, in the wrong store, with no key, over a budget.
Vocabulary: `references/glossary.md` (*Memory kinds*, *Memory operations*, *Entrenchment tier*, *Protected class*); the start-up
manifest and the RESUME checks it builds on are `canary.py`'s (`STARTUP_MANIFEST`, `resume_*`).

    upkeep.py check    [--home H] [--role R] [--json] [--rotation] [--today D]
    upkeep.py add      [--home H] --key K --text T --tier TIER --scope S --applies A [--end E] --why W --origin O [options]
    upkeep.py register [--home H]
    upkeep.py plan     [--home H] [--role R] [--json] [--card] [--today D]
    upkeep.py apply    [--home H] [--role R] [--dry-run] [--today D]
    upkeep.py verify   BEFORE AFTER [--removals FILE] [--home H]
    upkeep.py reject   ROW-ID --reason WHY [--home H] [--role R] [--today D]
    upkeep.py decide   [--confirm CARD-ID... | all] [--veto CARD-ID --reason WHY] [--home H] [--today D]
    upkeep.py pass     [--home H] [--role R] [--dry-run] [--today D]
    upkeep.py directives --role R [--home H] [--json]
    upkeep.py merge-check --base B [--head H] [--record] [--home H]
    upkeep.py review   KEY --by WHO [--home H]
    upkeep.py migrate  [--home H] [--apply] [--card] [--class KEY=ID ...] [--today D]

The entry, one line, in any working or semantic store (the first segment is the key and the text; fields follow, ` · ` apart):

    - [<key>] <text> · tier: directive|standing|cardinal · scope: global|role|sprint:<id>|order:<WO>|resource:<name>
      · applies: <roles|all> · end: <date|WO-N resolved|sprint <id> ends|L<n> closed> · set: <date>, <who> · why: <short>
      · origin: <pointer>        optional: review: <date> · by: owner "<quote>" · class: <protected id>
                                 · reaffirmed: <date>[; <date>] · enforced-by: <pointer> · superseded-by: <key|date>

The end is one of the four kinds; anything else is replaced by the maximum age. A cardinal entry names `by:` or `class:`.
Resolution of two live entries on one key: a cardinal entry beats everything; then the narrower scope (resource > order > sprint
> role > global); then standing over directive; then the newer `set`; an equal rank, or a protected entry, goes to the owner.
The narrower directive holds while it lasts (an overlay: the broader standing entry is not superseded and applies again after).

`check` prints findings, one per line (`--json`: one document), and exits 1 when there is any, 0 when none, 2 on a usage error.
Kinds: expired, duplicate, conflict, misplaced, unkeyed, over-budget, growth, external (report only), malformed, config. Each
carries an `action`: `mechanical` (a later `apply` may do it), `card` (the owner decides) or `advisory`.
`--rotation` also appends each role's start-up total to `<home>/upkeep/history.jsonl` (bounded), the baseline of `growth`.
`add` refuses (exit 2, nothing written) a malformed entry, a key that already exists, and a near key unless `--new-key`.
`register` writes `<home>/upkeep/keys.json`, the key register generated from the stores (`add` refreshes it).
`plan` turns the findings into the exact edit set: remove (expired, a duplicate held in a working store, a log line carried past its
window), point (a duplicate in a semantic store becomes a pointer to the one home), supersede (a conflict's loser is marked
`superseded-by`; its line leaves at the next apply), move (a standing or cardinal entry out of a working store); and the card rows (what
only the owner decides: a protected entry, a review date passed, a true conflict, temporary wording, an unkeyed rule, an external
finding). `apply` does the edit rows and nothing else, as ONE commit in the home's repo (a revert undoes it); it refuses on a dirty
store. `plan --card` posts ONE DECISION CARD PER CARD ROW (overdue reviews: ten at a time) on the home's owner board, its buttons the row's own answers (keep, retire, make
cardinal, supersede; an unkeyed line offers key and retire; a report-only row offers `seen`).
The tool only suggests: the orchestrator is the gate at both ends. Gate 1: `plan` shows every suggestion with a row id; `reject ROW-ID
--reason` records a rejection in `<home>/upkeep/rejected.json` (the row is not raised again while its line is unchanged; the owner sees
the rejections on ONE summary card they can overrule); `pass` and `apply` act on what was not rejected. Gate 2: `decide` alone applies
nothing, it prints each answered card with its checks (owed, fresh); `decide --confirm` takes the named answers with the board's `claim()`
(approved and closed in one step; `all` never covers a flagged one), acts on an offered option only, never reads a note, and edits those
entries (keep sets the next review date) in one commit; `decide --veto CARD-ID --reason` applies nothing, closes the card with the reason
and posts the row again. A card nobody answered stays open.
`verify` refuses a free-text consolidation (a directory or file, before and after) that loses a key with no removal row and a reason, or
loses a protected one at all.
`compile`: a resolved order's optional `## Enforces` (`- <key> · area: <a> · tests: <paths> · by: <pointer>`) moves each listed entry that has tests
or a mechanism out of the working and semantic stores into one lesson line (`enforced-by:` the order and its paths, protected, no review) on the
page `upkeep.json` `lessons` names for the area; no page is a card row, no mechanism leaves the entry standing. `merge-check` (land and merge)
refuses a key the base does not hold that both sides minted with different text, and flags a lesson whose tests or files the diff touches
(`--record`: `upkeep/lesson-flags.json`; the canary is red until `review KEY --by WHO`). `directives --role R` prints the live directives that
apply to R, the one home each; `hand_on` is the same with the keeper's summary, in one line for a start prompt. `pass` is the full pass: the
edit rows not rejected (`apply`), one card per owner row not rejected, the rejection summary card, the key register; it defers whole on a
dirty store and never takes an owner's answer (it reports how many wait for `decide --confirm`). `at_rotation` is what a managed driver
calls at each rotation (history, the counter, then a read-only `plan`: it writes no store and posts no card, its line says how many
suggestions wait and how to review them); `stop_item` is the Stop hook's read-only fast path.
`migrate` keys the rule lines of a rules page that have no key: the key is a slug of the line's bold lead (else the page heading and the first
words), numbered on a clash; the line (its wrapped lines joined, wording untouched) becomes a standing entry (scope global, applies all, `set`
the line's own date, `review` today + the review days; `--class KEY=ID` makes a protected-class member cardinal instead). Without `--apply` it
prints the proposal; `--apply` writes it as ONE commit; `--card` posts the whole set as ONE review card (`seen`). Nothing is dropped.
Never opened: any settings file. Written: the store `add` names, `upkeep/keys.json`, `upkeep/history.jsonl`; `apply` and `decide`
write only the stores their rows name, an external store never.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROLES = ("orchestrator", "sprint", "assessor", "implementer")
TIERS = ("directive", "standing", "cardinal")
TIER_RANK = {t: i for i, t in enumerate(TIERS)}
SCOPES = ("global", "role", "sprint", "order", "resource")          # broadest first: the index is the specificity
FIELD_ORDER = ("tier", "scope", "applies", "end", "set", "review", "by", "class", "enforced-by", "reaffirmed", "superseded-by", "why",
               "origin")
REQUIRED = ("tier", "scope", "applies", "set", "why", "origin")
HOMES = (".gitos", "outputs/debug", ".pipeline", "docs/agents")
# The engine's own protected class (glossary: *Protected class*); a home adds its own in `upkeep.json` `protected`.
ENGINE_PROTECTED = {
    "no-bypass-permissions": "never bypass permissions",
    "no-touch-operator-settings": "never touch the operator's settings",
    "operator-accepts-work": "only the operator accepts work",
    "no-push-without-word": "no push without the word",
    "release-needs-loose-ends-list": "release only with a clear loose-ends list",
}
DEFAULTS = {"resume_chars": 8000, "line_chars": 400, "page_chars": 10000, "role_chars": 40000, "ondemand_chars": 120000, "growth_pct": 25,
            "growth_rotations": 3, "directive_days": 14, "review_days": 60, "history_rotations": 20, "protected": [],
            "pass_rotations": 5, "lessons": {}, "veto_days": 7}
KEY_RE = re.compile(r"[a-z][a-z0-9]*(?:[-._][a-z0-9]+)*")
ENTRY_RE = re.compile(r"^[-*]\s+\[([a-z][a-z0-9]*(?:[-._][a-z0-9]+)*)\](?!\()\s*(.*)$")
FIELD_RE = re.compile(r"^(%s):\s*(.*)$" % "|".join(re.escape(f) for f in FIELD_ORDER))
SET_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:\s*,\s*(\S.*))?$")
SCOPE_RE = re.compile(r"^(?:global|role|(?:sprint|order|resource):\S+)$")
END_RES = (("date", re.compile(r"^(\d{4}-\d{2}-\d{2})$")), ("wo", re.compile(r"^(WO-\d{3,}) resolved$")),
           ("sprint", re.compile(r"^sprint (\S+) ends$")), ("loose", re.compile(r"^(L\d+) closed$")))
# Words that read as temporary in a rule: an advisory, never a refusal (glossary: *Consolidate* needs evidence, not stakes).
TEMPORARY_RE = re.compile(r"\b(?:now|for today|this sprint|be cautious|until)\b", re.IGNORECASE)
NEAR_MAX = 0.35                    # a new key whose normalized edit distance to an existing one is at most this collides
FENCE = re.compile(r"^\s*```")
RULE_BULLET_RE = re.compile(r"^[-*]\s+(?:\*\*|\S)")
POINTER_RE = re.compile(r"^[-*]\s+\(kept once\)")               # what `apply` leaves where a duplicate stood: not a rule, not an entry
REMOVAL_REASONS = ("duplicate-of", "expired", "moved", "history", "compiled")
ANSWERS = ("keep", "retire", "cardinal", "supersede", "key")
KEYED_ANSWERS = ANSWERS[:4]                                         # a keyed entry: `key` makes no sense on a line that already has one
KEY_ANSWERS = ("key", "retire")                                     # an unkeyed line (or a rule in a working store)
REJECTIONS = "rejections"                                           # the kind of the one summary card of the rejections
ACCEPT = "accept"
NL = "\n"
FOREIGN = ("engine:", "harness:", "global:")                       # store labels `apply` and `decide` never write


def _sibling(name: str, fname: str):
    spec = importlib.util.spec_from_file_location(name, HERE / fname)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_CANARY = None
_SCAFFOLD = None


def canary():
    """canary.py, beside this file: the start-up manifest, the rules-page finder and the RESUME shape checks are its."""
    global _CANARY
    if _CANARY is None:
        _CANARY = _sibling("_gitos_canary_for_upkeep", "canary.py")
    return _CANARY


def _iso(s: str) -> "date | None":
    try:
        return date.fromisoformat(s)
    except (ValueError, TypeError):
        return None


def norm(s: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", s.lower()))


# ------------------------------------------------------------------ the entry
@dataclass
class Entry:
    key: str
    text: str
    f: dict
    store: str                 # the store's label
    line: int
    kind: str                  # the store's kind: working | semantic | external | engine

    @property
    def tier(self) -> str:
        return self.f.get("tier", "")

    @property
    def scope(self) -> str:
        return self.f.get("scope", "")

    @property
    def set_date(self) -> "date | None":
        m = SET_RE.match(self.f.get("set", ""))
        return _iso(m.group(1)) if m else None

    def end(self) -> tuple:
        """(kind, value): date | wo | sprint | loose with its value, or ('none', '') / ('bad', raw)."""
        raw = self.f.get("end", "").strip()
        if not raw:
            return ("none", "")
        for kind, rx in END_RES:
            if m := rx.match(raw):
                return (kind, _iso(m.group(1)) if kind == "date" else m.group(1))
        return ("bad", raw)

    def where(self) -> str:
        return f"{self.store}:{self.line}"


def parse_entry(line: str, store: str, n: int, kind: str) -> "Entry | None":
    m = ENTRY_RE.match(line.strip())
    if not m or len(m.group(1)) < 3:
        return None
    parts = m.group(2).split(" · ")
    text, fields = [parts[0]], {}
    for seg in parts[1:]:
        fm = FIELD_RE.match(seg.strip())
        if fm:
            fields[fm.group(1)] = fm.group(2).strip()
        else:
            text.append(seg)
    return Entry(m.group(1), " · ".join(text).strip(), fields, store, n, kind) if fields else None


def render(key: str, text: str, f: dict) -> str:
    return f"- [{key}] {text}" + "".join(f" · {k}: {f[k]}" for k in FIELD_ORDER if f.get(k))


def scope_rank(scope: str) -> int:
    head = scope.split(":", 1)[0]
    return SCOPES.index(head) if head in SCOPES else 0


def temporary_words(text: str) -> list:
    return sorted({m.group(0).lower() for m in TEMPORARY_RE.finditer(text)})


def rank(e: Entry) -> tuple:
    """Higher wins: cardinal, then scope specificity, then standing over directive, then the newer `set`."""
    return (e.tier == "cardinal", scope_rank(e.scope), TIER_RANK.get(e.tier, 0), e.set_date or date.min)


# ------------------------------------------------------------------ configuration
def resolve_home(root) -> Path:
    root = Path(root)
    for rel in HOMES:
        if (root / rel).is_dir():
            return root / rel
    return root


def load_config(home: Path) -> tuple:
    """-> (config, problem): `<home>/upkeep.json` over DEFAULTS. A file that does not parse is a problem, the defaults then hold."""
    cfg, problem = dict(DEFAULTS), None
    p = home / "upkeep.json"
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not an object")
            cfg.update({k: v for k, v in data.items() if k in DEFAULTS})
        except (OSError, ValueError) as e:
            problem = f"upkeep.json is unreadable ({e}) -> the defaults apply"
    return cfg, problem


def protected_ids(cfg: dict) -> dict:
    out = dict(ENGINE_PROTECTED)
    for item in cfg.get("protected") or []:
        if isinstance(item, str):
            out.setdefault(item, item)
        elif isinstance(item, dict) and item.get("id"):
            out[str(item["id"])] = str(item.get("text", item["id"]))
    return out


def is_protected(e: Entry, prot: dict) -> bool:
    """Cardinal, of the protected class, or compiled (a mechanism enforces it: retiring it is the owner's call)."""
    return e.tier == "cardinal" or e.f.get("class", "") in prot or bool(e.f.get("enforced-by"))


# ------------------------------------------------------------------ the stores
@dataclass
class Store:
    path: Path
    label: str
    kind: str                  # working | semantic | external
    budget: "int | None" = None
    rules: bool = False
    startup: bool = True       # False: opened when the work needs it (a linked topic page), counted in the on-demand total, not the start-up one
    text: str = field(default="", repr=False)


def _memory_dir(root: Path, claude_dir: Path) -> Path:
    global _SCAFFOLD
    try:
        _SCAFFOLD = _SCAFFOLD or _sibling("_gitos_scaffold_for_upkeep", "scaffold.py")
        name = _SCAFFOLD.project_memory_dirname(root)
    except Exception:
        name = ""
    return claude_dir / "projects" / name / "memory"


def lesson_pages(home: Path, cfg: dict) -> list:
    """The protected-lessons pages `upkeep.json` `lessons` names (area -> page, relative to the home), existing files inside the home only."""
    out = []
    for area, rel in sorted((cfg.get("lessons") or {}).items()):
        p = home / rel if isinstance(rel, str) and rel else None
        if p and p.is_file() and home.resolve() in p.resolve().parents and "settings" not in p.name.lower() and p not in out:
            out.append(p)
    return out


def elastic(s: Store) -> bool:
    """A RESUME on `## Notes (live)`: it grows with the work, so it has no size budget and no share in the role totals and growth."""
    return s.label == "RESUME.md" and canary().resume_adopted(s.text)


def role_stores(home: Path, role: str, claude_dir: Path, cfg: dict) -> list:
    """The stores a role reads at start, existing ones only. The orchestrator's and the assessor's come from canary's
    STARTUP_MANIFEST (the globs; the budgets are this tool's config); the rest is this tool's manifest. Never a settings file."""
    cn, out = canary(), []
    root = cn.repo_root(home.resolve())

    def put(path: Path, kind: str, budget=None, rules=False, startup=True):
        if startup:
            for s in out:
                if s.path == path:
                    s.startup = True
        if path.is_file() and all(s.path != path for s in out):
            if kind == "external":
                label = f"global:{path.name}" if path.parent == claude_dir else f"harness:{path.name}"
            else:
                label = path.relative_to(home).as_posix() if home in path.parents else path.relative_to(root).as_posix()
            out.append(Store(path, label, kind, budget, rules, startup=startup))

    for pattern, _ in cn.STARTUP_MANIFEST.get({"orchestrator": "orchestrator", "assessor": "side-assessor"}.get(role), ()):
        for p in sorted(home.glob(pattern)):
            if pattern.endswith("RESUME.md"):
                put(p, "working", cfg["resume_chars"])
            else:
                put(p, "semantic", cfg["page_chars"], rules=p.name == cn.RULES_CORE_NAME)
    if role == "sprint":
        for p in sorted(home.glob("sprint/STATE.md")) + sorted(home.glob("sprint/*/STATE.md")):
            put(p, "working", cfg["resume_chars"])
    core, topics = cn.rules_pages(home)
    for p in ([core] if core else []):
        put(p, "semantic", cfg["page_chars"], rules=True)
    for p in topics:
        put(p, "semantic", cfg["page_chars"], rules=True, startup=False)
    if role != "implementer":
        for p in lesson_pages(home, cfg):
            put(p, "semantic", cfg["page_chars"])
        put(home / "HANDOFF.md", "semantic")
    put(root / "CLAUDE.md", "semantic")
    mem = _memory_dir(root, claude_dir)
    for p in sorted(mem.glob("*.md")) if mem.is_dir() else []:
        put(p, "external", startup=p.name == "MEMORY.md")      # the harness loads the index at start; its topic files when relevant
    put(claude_dir / "CLAUDE.md", "external")
    return out


def read_store(s: Store) -> Store:
    try:
        s.text = s.path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        s.text = ""
    return s


def parse_text(text: str, label: str, kind: str) -> list:
    out, fenced = [], False
    for n, raw in enumerate(text.splitlines(), 1):
        if FENCE.match(raw):
            fenced = not fenced
        elif not fenced and (e := parse_entry(raw, label, n, kind)):
            out.append(e)
    return out


def engine_refs(refs_dir: Path) -> tuple:
    """-> (entries of the engine's references, its normalized lines): what a repo entry may restate."""
    entries, lines = [], []
    for p in sorted(refs_dir.rglob("*.md")) if refs_dir.is_dir() else []:
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        label = f"engine:{p.relative_to(refs_dir).as_posix()}"
        entries += parse_text(text, label, "engine")
        lines += [n for ln in text.splitlines() if not ln.lstrip().startswith("#") and len(n := norm(ln)) >= 30]
    return entries, lines


# ------------------------------------------------------------------ the check
def F(kind: str, action: str, e=None, store=None, line=None, detail: str = "", **extra) -> dict:
    d = {"kind": kind, "action": action, "store": e.store if e else store, "line": e.line if e else line,
         "key": e.key if e else None, "detail": detail}
    d.update(extra)
    return d


def problems(e: Entry, prot: dict) -> list:
    out = [f"missing {name}" for name in REQUIRED if not e.f.get(name)]
    if e.tier and e.tier not in TIERS:
        out.append(f"tier {e.tier!r} is not one of {'|'.join(TIERS)}")
    if e.scope and not SCOPE_RE.match(e.scope):
        out.append(f"scope {e.scope!r} is not global|role|sprint:<id>|order:<WO>|resource:<name>")
    if e.f.get("set") and not SET_RE.match(e.f["set"]):
        out.append("set is not `<date>, <who>`")
    if e.f.get("applies") and not all(a.strip() in ROLES + ("all",) for a in e.f["applies"].split(",")):
        out.append(f"applies {e.f['applies']!r} names a role outside {', '.join(ROLES)}, all")
    if e.end()[0] == "bad":
        out.append(f"end {e.f['end']!r} is not one of the four kinds (the maximum age replaces it)")
    if e.tier == "cardinal" and not (e.f.get("by") or e.f.get("class") in prot):
        out.append("a cardinal entry needs `by:` or a `class:` of the protected class")
    if e.tier == "directive" and not e.f.get("end"):
        out.append("a directive needs an end (a date, `WO-N resolved`, `sprint <id> ends` or `L<n> closed`)")
    return out


class Ctx:
    """What the checks share: the home, the date, the config, the protected class and the three event lookups."""

    def __init__(self, home: Path, today: date, cfg: dict):
        self.home, self.today, self.cfg, self.prot = home, today, cfg, protected_ids(cfg)

    def wo_resolved(self, wo: str) -> bool:
        return any((self.home / "work-orders" / "resolved").glob(f"{wo}[-.]*")) or (self.home / "work-orders" / "resolved" / wo).exists()

    def sprint_ended(self, sid: str) -> bool:
        return not (self.home / "sprint" / sid / "STATE.md").is_file()

    def loose_closed(self, lid: str) -> bool:
        p = self.home / "loose-ends.md"
        if not p.is_file():
            return False
        return not re.search(rf"^\|\s*{re.escape(lid)}\s*\|", p.read_text(encoding="utf-8", errors="replace"), re.MULTILINE)


def expiry(e: Entry, c: Ctx) -> "tuple | None":
    """-> (reason, action) when the entry is out of its life, else None. A protected entry is a card, never mechanical."""
    card = is_protected(e, c.prot)
    if e.f.get("superseded-by"):
        return ("superseded by " + e.f["superseded-by"], "card" if card else "mechanical")
    kind, val = e.end()
    gone = {"date": lambda: val is not None and val < c.today, "wo": lambda: c.wo_resolved(val),
            "sprint": lambda: c.sprint_ended(val), "loose": lambda: c.loose_closed(val)}.get(kind)
    if gone and gone():
        return (f"its end passed ({e.f['end']})", "card" if card else "mechanical")
    if e.tier == "directive" and kind in ("none", "bad") and e.set_date:
        age = (c.today - e.set_date).days
        if age > c.cfg["directive_days"]:
            return (f"no valid end and {age} days old, past the {c.cfg['directive_days']}-day maximum age", "mechanical")
    review = _iso(e.f.get("review", "")) or (e.set_date and e.tier == "standing" and not e.f.get("enforced-by")   # a mechanism holds a compiled lesson
                                            and date.fromordinal(e.set_date.toordinal() + c.cfg["review_days"]))
    if review and review < c.today and e.tier in ("standing", "cardinal"):
        return (f"its review date passed ({review})", "card")
    return None


def _group_findings(live: list, c: Ctx) -> list:
    out, by_key = [], {}
    for e in live:
        by_key.setdefault(e.key, []).append(e)
    for key, group in sorted(by_key.items()):
        if len(group) < 2:
            continue
        clusters = {}
        for e in group:
            clusters.setdefault(norm(e.text), []).append(e)
        where = [e.where() for e in group]
        if len(clusters) == 1:
            home = next((e for e in group if e.kind == "engine"), None) or next((e for e in group if e.kind == "semantic"), group[0])
            out.append(F("duplicate", "mechanical", home, detail=f"[{key}] is held {len(group)} times ({', '.join(where)}) -> one home "
                         f"({home.where()}), the others become a pointer or go", home=home.where(), copies=where))
            continue
        ranked = sorted(group, key=rank, reverse=True)
        # the owner decides when a protected-class entry is involved, when a cardinal entry would lose, and on equal ranks
        prot = any(e.f.get("class", "") in c.prot for e in group) or any(e.tier == "cardinal" for e in ranked[1:])
        tie = rank(ranked[0]) == rank(ranked[1])
        winner = None if prot or tie else ranked[0]
        res = {"winner": winner.where() if winner else "owner", "losers": [e.where() for e in ranked if e is not winner]}
        if winner:
            top = max(ranked[1:], key=rank)
            res["by"] = ("tier" if winner.tier == "cardinal" else "scope" if scope_rank(winner.scope) != scope_rank(top.scope)
                         else "tier" if TIER_RANK.get(winner.tier, 0) != TIER_RANK.get(top.tier, 0) else "recent")
            res["overlay"] = (winner.tier == "directive" and any(e.tier == "standing" and scope_rank(e.scope) < scope_rank(winner.scope)
                                                                 for e in ranked[1:]))
        out.append(F("conflict", "card" if winner is None else "mechanical", winner or group[0],
                     detail=f"[{key}] says different things ({', '.join(where)}) -> "
                            + (f"{winner.where()} holds ({res['by']}" + (", while it lasts: the broader entry is kept and applies again after)"
                               if res["overlay"] else "), and the others are marked superseded") + ""
                               if winner else "the owner decides (a protected entry is involved, or the ranks are equal)"),
                     resolution=res, copies=where))
    return out


def check_stores(stores: list, ctx: Ctx, refs: tuple, role_totals: dict, history: dict, ondemand: "dict | None" = None) -> list:
    """All findings over `stores` (read), the engine's references `refs` and per-role start-up totals/history."""
    cfg, prot, today, cn = ctx.cfg, ctx.prot, ctx.today, canary()
    findings, entries = [], []
    for s in stores:
        entries += parse_text(s.text, s.label, s.kind)
    internal = [e for e in entries if e.kind != "external"]
    live, dead = [], set()
    for e in internal:
        if (bad := problems(e, ctx.prot)):
            findings.append(F("malformed", "card" if e.tier == "cardinal" else "advisory", e, detail="; ".join(bad)))
        if (x := expiry(e, ctx)):
            findings.append(F("expired", x[1], e, detail=f"[{e.key}] {x[0]}", reason=x[0]))
            if not x[0].startswith("its review date"):
                dead.add(id(e))
        if id(e) not in dead:
            live.append(e)
    eng_entries, eng_lines = refs
    findings += _group_findings(live + eng_entries, ctx)
    for e in live:                                             # a repo entry restating a line of an engine reference
        t = norm(e.text)
        if len(t) >= 30 and not any(x.key == e.key for x in eng_entries) and any(t in ln for ln in eng_lines):
            findings.append(F("duplicate", "mechanical", e, detail=f"[{e.key}] restates an engine reference line -> point at it",
                              home="engine", copies=[e.where()]))
    for s in stores:                                           # the shape of each store
        lines = s.text.splitlines()
        if s.kind == "working":
            keyed = {e.line: e for e in internal if e.store == s.label}
            for n in sorted({n for n, _ in cn.resume_rule_lines(s.text, elastic(s), today) + cn.resume_rules_section_lines(s.text)}):
                if not (n in keyed and keyed[n].tier == "directive"):
                    findings.append(F("misplaced", "mechanical", store=s.label, line=n, detail=f"{s.label}:{n} states a rule in a working "
                                      f"store -> it belongs in a semantic store (a keyed entry), and RESUME points at it", reason="rule"))
            for it in cn.resume_log_carried_items(s.text, s.label):
                findings.append(F("misplaced", "mechanical", store=s.label, line=it["line"], detail=it["finding"], reason="log-carried"))
            for e in keyed.values():
                if e.tier != "directive":
                    findings.append(F("misplaced", "mechanical", e, detail=f"[{e.key}] is a {e.tier} entry in a working store -> "
                                      f"it belongs in a semantic store", reason="tier"))
        if s.rules:
            keyed = {e.line for e in internal if e.store == s.label}
            fenced = False
            for n, raw in enumerate(lines, 1):
                fenced = fenced != bool(FENCE.match(raw))
                if (not fenced and n not in keyed and RULE_BULLET_RE.match(raw) and not POINTER_RE.match(raw)
                        and (raw.startswith(("- **", "* **")) or cn.RESUME_RULE_RE.search(raw))):
                    findings.append(F("unkeyed", "card", store=s.label, line=n, detail=f"{s.label}:{n} is a rule with no key -> it needs "
                                      f"`[key]` and its fields: {raw.strip()[:80]}"))
        if s.budget and len(s.text) > s.budget and not elastic(s):
            findings.append(F("over-budget", "advisory", store=s.label, detail=f"{s.label} is {len(s.text)} characters, over {s.budget}",
                              chars=len(s.text), budget=s.budget))
        # a line of state is judged by length; a rules page's long lines already stand (`add` refuses a new one), prose is never judged
        if s.kind == "working":
            for n, raw in enumerate(lines, 1):
                if len(raw) > cfg["line_chars"]:
                    findings.append(F("over-budget", "advisory", store=s.label, line=n, chars=len(raw), budget=cfg["line_chars"],
                                      detail=f"{s.label}:{n} is {len(raw)} characters, over the {cfg['line_chars']} a line may hold"))
    for e in live:                                             # a standing entry that reads temporary and has no evidence of lasting
        if (e.tier == "standing" and e.kind != "working" and temporary_words(e.text)
                and not (e.f.get("reaffirmed") or e.f.get("by") or e.f.get("class"))):
            findings.append(F("misplaced", "mechanical", e, reason="temporary", detail=f"[{e.key}] is standing but reads temporary "
                              f"({', '.join(temporary_words(e.text))}) with no reaffirmation -> a candidate to move to working memory"))
    by_key = {}
    for e in live:
        by_key.setdefault(e.key, e)
    for e in (x for x in entries if x.kind == "external"):    # report only: a harness memory file or the global CLAUDE.md
        twin, reason = by_key.get(e.key), None
        if twin is not None and norm(twin.text) != norm(e.text):
            reason = f"contradicts the live [{e.key}] in {twin.where()}"
        elif twin is not None:
            reason = f"repeats the live [{e.key}] held in {twin.where()}"
        elif (x := expiry(e, ctx)):
            reason = x[0]
        if reason:
            findings.append(F("external", "card", e, detail=f"[{e.key}] {reason} -> report only. The file is not edited", reason=reason))
    for role, total in sorted(role_totals.items()):
        if total > cfg["role_chars"]:
            findings.append(F("over-budget", "advisory", store=f"role:{role}", chars=total, budget=cfg["role_chars"],
                              detail=f"the {role}'s start-up stores total {total} characters, over {cfg['role_chars']}"))
        past = history.get(role, [])
        n = cfg["growth_rotations"]
        if len(past) >= n and past[-n] > 0 and total > past[-n] * (1 + cfg["growth_pct"] / 100):
            pct = round(100 * (total - past[-n]) / past[-n])
            findings.append(F("growth", "advisory", store=f"role:{role}", chars=total, was=past[-n], pct=pct,
                              detail=f"the {role}'s start-up total grew {pct}% over {n} rotations ({past[-n]} -> {total}), past the "
                                     f"{cfg['growth_pct']}% advisory"))
    for role, total in sorted((ondemand or {}).items()):
        if total > cfg["ondemand_chars"]:
            findings.append(F("over-budget", "advisory", store=f"role:{role}:on-demand", chars=total, budget=cfg["ondemand_chars"],
                              detail=f"the {role}'s on-demand stores (linked topic pages, harness memory topic files) total {total} characters, over {cfg['ondemand_chars']}"))
    return findings


def read_history(home: Path) -> dict:
    out: dict = {}
    p = home / "upkeep" / "history.jsonl"
    for ln in (p.read_text(encoding="utf-8", errors="replace").splitlines() if p.is_file() else []):
        try:
            row = json.loads(ln)
            out.setdefault(row["role"], []).append(int(row["total"]))
        except (ValueError, KeyError, TypeError):
            continue
    return out


def append_history(home: Path, totals: dict, today: date, keep: int) -> None:
    rows = []
    p = home / "upkeep" / "history.jsonl"
    for ln in (p.read_text(encoding="utf-8", errors="replace").splitlines() if p.is_file() else []):
        try:
            rows.append(json.loads(ln))
        except ValueError:
            continue
    rows += [{"at": today.isoformat(), "role": r, "total": t} for r, t in sorted(totals.items())]
    kept = []
    for role in {r["role"] for r in rows}:
        kept += [r for r in rows if r["role"] == role][-keep:]
    kept.sort(key=lambda r: (r["at"], r["role"]))
    keep_private(p.parent, UPKEEP_IGNORE)
    _atomic(p, "".join(json.dumps(r) + "\n" for r in kept))


def keep_private(folder: Path, rules: str) -> None:
    """Make `folder` (and a `.gitignore` of `rules`, which ignores itself) so its runtime files are never repo content: a sprint worktree with
    an untracked file is refused at land. Never overwrites a `.gitignore` already there."""
    folder.mkdir(parents=True, exist_ok=True)
    ignore = folder / ".gitignore"
    if not ignore.exists():
        ignore.write_bytes(rules.encode("utf-8"))


UPKEEP_IGNORE = "*" + NL + "!lesson-flags.json" + NL           # the keeper's own files stay local; the lesson flags land with the repo


def _atomic(path: Path, text: str, ignore: "str | None" = None) -> None:
    """Write `text` to `path` in one step; `ignore` (the rules of the folder's self-ignoring `.gitignore`) keeps runtime files out of the repo."""
    if ignore:
        keep_private(path.parent, ignore)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(text.encode("utf-8"))
    os.replace(tmp, path)


def run_check(home: Path, roles=ROLES, claude_dir: "Path | None" = None, refs_dir: "Path | None" = None,
              today: "date | None" = None, rotation: bool = False) -> dict:
    cfg, problem = load_config(home)
    ctx = Ctx(home, today or date.today(), cfg)
    claude_dir = claude_dir or Path.home() / ".claude"
    cache, totals, ondemand = {}, {}, {}
    for r in roles:
        rs = role_stores(home, r, claude_dir, cfg)
        for s in rs:
            if s.path not in cache:
                cache[s.path] = read_store(s)
        totals[r] = sum(len(cache[s.path].text) for s in rs if s.startup)
        totals[r] -= sum(len(cache[s.path].text) for s in rs if elastic(cache[s.path]))
        ondemand[r] = sum(len(cache[s.path].text) for s in rs if not s.startup)
    stores = list(cache.values())
    refs = engine_refs(refs_dir or HERE.parent / "references")
    findings = ([F("config", "advisory", store="upkeep.json", detail=problem)] if problem else [])
    findings += check_stores(stores, ctx, refs, totals, read_history(home), ondemand)
    if rotation:
        append_history(home, totals, ctx.today, cfg["history_rotations"])
    counts: dict = {}
    for f in findings:
        counts[f["kind"]] = counts.get(f["kind"], 0) + 1
    return {"home": str(home), "date": ctx.today.isoformat(), "stores": [s.label for s in stores], "roles": totals, "ondemand": ondemand,
            "counts": counts, "findings": findings}


# ------------------------------------------------------------------ the key register and add
def all_entries(home: Path, claude_dir: Path, refs_dir: Path) -> list:
    cfg, _ = load_config(home)
    seen, out = set(), []
    for r in ROLES:
        for s in role_stores(home, r, claude_dir, cfg):
            if s.path not in seen:
                seen.add(s.path)
                out += parse_text(read_store(s).text, s.label, s.kind)
    return out + engine_refs(refs_dir)[0]


def write_register(home: Path, entries: list, today: date) -> Path:
    keys: dict = {}
    for e in entries:
        keys.setdefault(e.key, []).append({"store": e.store, "line": e.line, "tier": e.tier, "scope": e.scope})
    path = home / "upkeep" / "keys.json"
    keep_private(path.parent, UPKEEP_IGNORE)
    _atomic(path, json.dumps({"generated": today.isoformat(), "keys": dict(sorted(keys.items()))}, indent=1) + "\n")
    return path


def edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def near_keys(key: str, existing) -> list:
    """Existing keys within NEAR_MAX normalized edit distance of `key` (the key itself is not near, it is a clash)."""
    return sorted(k for k in set(existing) if k != key and edit_distance(key, k) / max(len(key), len(k)) <= NEAR_MAX)


def validate_new(a: argparse.Namespace, cfg: dict, today: date) -> list:
    f = {"tier": a.tier, "scope": a.scope, "applies": a.applies, "end": a.end or "", "set": f"{a.set_date or today.isoformat()}, {a.who}",
         "why": a.why, "origin": a.origin, "by": a.by or "", "class": a.cls or ""}
    errs = []
    if not KEY_RE.fullmatch(a.key) or len(a.key) < 3:
        errs.append(f"key {a.key!r} is not a lower-case slug of at least 3 characters (letters, digits, - . _)")
    if " · " in a.text or "\n" in a.text or not a.text.strip():
        errs.append("the text is empty, has a line break or holds ` · ` (the field separator)")
    e = Entry(a.key, a.text, {k: v for k, v in f.items() if v}, "", 0, "")
    errs += problems(e, protected_ids(cfg))
    if a.cls and a.cls not in protected_ids(cfg):
        errs.append(f"class {a.cls!r} is not in the protected class ({', '.join(sorted(protected_ids(cfg)))})")
    if len(render(a.key, a.text, f)) > cfg["line_chars"]:
        errs.append(f"the line would be over {cfg['line_chars']} characters -> shorten the text or the why")
    return errs


def insert_entry(text: str, line: str, cn) -> str:
    """After the last entry of the store; else at the end of the notes section of a RESUME; else at the end."""
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    last = max((i for i, ln in enumerate(lines) if parse_entry(ln, "", 0, "")), default=None)
    if last is None:
        for i, ln in enumerate(lines):
            if cn.RESUME_NOTES_HEADING_RE.match(ln.strip()) or cn.RESUME_LIVE_HEADING_RE.match(ln):
                j = i + 1
                while j < len(lines) and not lines[j].lstrip().startswith(("#", "---")):
                    j += 1
                if (ph := next((k for k in range(i + 1, j) if "*No notes.*" in lines[k]), None)) is not None:
                    lines[ph] = line
                    return nl.join(lines)
                last = max((k for k in range(i + 1, j) if lines[k].strip()), default=i)
                break
    if last is None:
        return text.rstrip("\r\n") + nl + line + nl
    lines.insert(last + 1, line)
    return nl.join(lines)


def cmd_add(a: argparse.Namespace, home: Path) -> int:
    cfg, _ = load_config(home)
    today = _iso(a.today) if a.today else date.today()
    errs = validate_new(a, cfg, today)
    if errs:
        print("REFUSED (nothing written):\n  " + "\n  ".join(errs))
        return 2
    claude_dir, refs_dir = Path(a.claude_dir), Path(a.engine_refs)
    existing = all_entries(home, claude_dir, refs_dir)
    keys = {e.key: e for e in existing}
    if a.key in keys:
        print(f"REFUSED (nothing written): [{a.key}] already exists at {keys[a.key].where()} -> one home per key. Revise that entry")
        return 2
    near = near_keys(a.key, keys)
    for k in near:
        print(f"near key: [{k}] at {keys[k].where()}")
    if near and not a.new_key:
        print("REFUSED (nothing written): the key collides with a near key above -> use that key, or pass --new-key if it is a different rule")
        return 2
    if a.store:
        path = Path(a.store) if Path(a.store).is_absolute() else home / a.store
    else:
        path = home / "RESUME.md" if a.tier == "directive" else (canary().rules_pages(home)[0] or home / "none")
    root = canary().repo_root(home.resolve())
    if root not in path.resolve().parents or not path.is_file():
        print(f"REFUSED (nothing written): the store {path} is not an existing file of this repo. Pass --store. A harness memory file "
              f"and the global CLAUDE.md are read-only")
        return 2
    if "settings" in path.name.lower():
        print("REFUSED (nothing written): a settings file is never opened")
        return 2
    fields = {"tier": a.tier, "scope": a.scope, "applies": a.applies, "end": a.end, "set": f"{a.set_date or today.isoformat()}, {a.who}",
              "review": a.review, "by": a.by, "class": a.cls, "enforced-by": a.enforced_by, "why": a.why, "origin": a.origin}
    raw = path.read_bytes().decode("utf-8")
    _atomic(path, insert_entry(raw, render(a.key, a.text, fields), canary()))
    if a.tier != "directive" and temporary_words(a.text) and not a.by:
        print(f"advisory: the text reads temporary ({', '.join(temporary_words(a.text))}) -> a directive with an end (working memory) "
              f"may be the right tier. A {a.tier} entry needs evidence of lasting (the owner's word, the protected class, reaffirmation)")
    write_register(home, all_entries(home, claude_dir, refs_dir), today)
    print(f"OK wrote [{a.key}] to {path.relative_to(root).as_posix()}")
    return 0


# ------------------------------------------------------------------ plan: the findings as an edit set
def store_map(home: Path, claude_dir: Path) -> dict:
    """label -> Store, for every store any role reads (the internal ones are the only ones an edit may name)."""
    cfg, out = load_config(home)[0], {}
    for r in ROLES:
        for s in role_stores(home, r, claude_dir, cfg):
            out.setdefault(s.label, s)
    return out


def editable(label: str) -> bool:
    return not label.startswith(FOREIGN) and "settings" not in label.lower()


def split_where(where: str) -> tuple:
    store, _, n = where.rpartition(":")
    return store, int(n)


def engine_label(refs_dir: Path, text: str) -> str:
    """The engine reference file that holds a line `text` restates (for the pointer), else a plain name."""
    t = norm(text)
    for p in sorted(refs_dir.rglob("*.md")) if refs_dir.is_dir() else []:
        try:
            if any(len(n := norm(ln)) >= 30 and t in n for ln in p.read_text(encoding="utf-8", errors="replace").splitlines()):
                return f"engine:{p.relative_to(refs_dir).as_posix()}"
        except OSError:
            continue
    return "the engine's references"


def fingerprint(raw: str) -> str:
    return "~" + hashlib.sha1(norm(raw).encode("utf-8")).hexdigest()[:8]


ENFORCES_RE = re.compile(r"^##\s+Enforces\s*$", re.MULTILINE)
ENFORCE_ITEM_RE = re.compile(r"^[-*]\s+`?\[?([a-z][a-z0-9]*(?:[-._][a-z0-9]+)*)\]?`?\s*(.*)$")


def parse_enforces(text: str, wo: str) -> list:
    """The items of an order's optional `## Enforces` section: `- <key> · area: <area> · tests: <path>, <path> · files: <path> · by: <pointer>`.
    -> [{key, wo, area, by (the `enforced-by` value), mechanism (tests or a pointer named)}]; an item with no mechanism stays standing."""
    m = ENFORCES_RE.search(text)
    if not m:
        return []
    body = re.split(r"^##\s", text[m.end():], maxsplit=1, flags=re.MULTILINE)[0]
    out = []
    for raw in body.splitlines():
        im = ENFORCE_ITEM_RE.match(raw.strip())
        if not im:
            continue
        fields = {}
        for seg in im.group(2).lstrip("· ").split(" · "):
            k, _, v = seg.partition(":")
            if v.strip() and k.strip() in ("area", "tests", "files", "by"):
                fields[k.strip()] = v.strip()
        by = "; ".join([wo] + [f"{k}: {fields[k]}" for k in ("tests", "files", "by") if k in fields])
        out.append({"key": im.group(1), "wo": wo, "area": fields.get("area", "default"), "by": by,
                    "mechanism": bool(fields.get("tests") or fields.get("by"))})
    return out


def resolved_enforces(home: Path) -> list:
    """The `## Enforces` items of every resolved order (a file `WO-N-*.md`, or a folder order's `order.md`)."""
    out = []
    for p in sorted((home / "work-orders" / "resolved").glob("WO-*")):
        f = p / "order.md" if p.is_dir() else p
        wo = re.match(r"WO-\d+", p.name)
        try:
            text = f.read_text(encoding="utf-8", errors="replace") if wo else ""
        except OSError:
            continue
        if "## Enforces" in text:
            out += parse_enforces(text, wo.group(0))
    return out


def lesson_line(line: str, row: dict, today: date) -> str:
    """The entry as it stands on the lessons page: the same key and text, no end or review, set today by the keeper, pointing at the order and its tests."""
    e = parse_entry(line, "", 0, "")
    f = {k: v for k, v in e.f.items() if k not in ("end", "review", "reaffirmed", "superseded-by")}
    f.update({"tier": "cardinal" if e.tier == "cardinal" else "standing", "set": f"{today.isoformat()}, upkeep", "origin": row["wo"],
              "enforced-by": row["by"]})
    return render(e.key, e.text, f)


def line_fp(raw: str) -> str:
    """A line's fingerprint for a rejection: any change to the line (but its spacing) is a different line."""
    return hashlib.sha1(" ".join(raw.split()).encode("utf-8")).hexdigest()[:12]


def row_id(kind: str, store: str, fp: str) -> str:
    """The short stable id of one suggestion: the first 8 hex of a hash over its kind, its store and its line's fingerprint."""
    return hashlib.sha1(f"{kind}|{store}|{fp}".encode("utf-8")).hexdigest()[:8]


def build_plan(home: Path, roles, claude_dir: Path, refs_dir: Path, today: date, raw: bool = False) -> dict:
    """-> {home, date, rows (edits `apply` makes), card (rows only the owner decides), held (conflicts that need no edit), counts, rejected
    (the rejections that hold a row back), known (the id of every suggestion before the rejections), problem}. Every row carries its `id`.
    A row the orchestrator rejected (`reject`, `<home>/upkeep/rejected.json`) is left out while its line is unchanged; `raw` keeps it. A
    rejection file that cannot be read leaves the plan EMPTY (nothing is suggested, so nothing is applied) and says why in `held`."""
    res = run_check(home, roles, claude_dir, refs_dir, today)
    stores = store_map(home, claude_dir)
    ents, lines = {}, {}
    for s in stores.values():
        if s.kind != "external":
            read_store(s)
            lines[s.label] = s.text.splitlines()
            ents.update({(e.store, e.line): e for e in parse_text(s.text, s.label, s.kind)})
    cfg, prot = load_config(home)[0], protected_ids(load_config(home)[0])
    core = canary().rules_pages(home)[0]
    core_label = core.relative_to(home).as_posix() if core else None
    edits, card, held = {}, [], []
    rank_op = {"remove": 4, "point": 3, "supersede": 2, "compile": 1, "move": 0}

    def edit(op, store, line, key, reason, detail, to=None, **extra):
        old = edits.get((store, line))
        if not old or rank_op[op] > rank_op[old["op"]]:
            edits[(store, line)] = {"op": op, "store": store, "line": line, "key": key, "reason": reason, "detail": detail, "to": to, **extra}

    def ask(kind, store, line, key, detail, answers, by=None):
        text = lines[store][line - 1] if line and store in lines and 0 < line <= len(lines[store]) else ""
        ref = key or (fingerprint(text) if text else "")
        card.append({"kind": kind, "store": store, "line": line, "key": key, "ref": ref, "detail": detail, "answers": list(answers), "by": by})

    def unkeyed_answers(store, line):
        """`key` (the line becomes one keyed entry, as migrate does it) beside retire; a line migrate would skip offers `keep` instead."""
        ls = lines.get(store) or []
        i = line - 1
        item = key_item(ls, i, store, today, today.isoformat(), set())[0] if 0 <= i < len(ls) and RULE_BULLET_RE.match(ls[i]) else None
        return KEY_ANSWERS if item and reads_back(item) and editable(store) else ("keep", "retire")

    for f in res["findings"]:
        kind, store, line, key = f["kind"], f["store"], f["line"], f["key"]
        e = ents.get((store, line))
        if kind == "expired" and e:
            if f["action"] == "mechanical":
                edit("remove", store, line, key, "expired", f["detail"])
            else:
                ask("expired", store, line, key, f["detail"], KEYED_ANSWERS)
                if f["reason"].startswith("its review date"):  # an overdue review: its cards are limited (`_post_cards`); ends in the date
                    card[-1]["due"] = f["reason"]
        elif kind == "duplicate":
            home_where = f["home"]
            for where in f["copies"]:
                if where == home_where or not editable(split_where(where)[0]):
                    continue
                st, n = split_where(where)
                c = ents.get((st, n))
                if c is None:
                    continue
                if is_protected(c, prot):
                    ask("duplicate", st, n, c.key, f"{f['detail']} (a protected entry: the owner decides)", KEYED_ANSWERS)
                    continue
                to = (engine_label(refs_dir, c.text) if home_where == "engine" else split_where(home_where)[0])
                if c.kind == "working":
                    edit("remove", st, n, c.key, "duplicate-of", f"[{c.key}] is held once at {to}", to)
                else:
                    edit("point", st, n, c.key, "duplicate-of", f"[{c.key}] is held once at {to}", to)
        elif kind == "conflict":
            r = f["resolution"]
            if f["action"] == "card":
                for where in f["copies"]:
                    st, n = split_where(where)
                    if editable(st) and (st, n) in ents:
                        rivals = [ents[x].set_date.isoformat() for w in f["copies"] if w != where and (x := split_where(w)) in ents and ents[x].set_date]
                        ask("conflict", st, n, key, f["detail"], KEYED_ANSWERS, max(rivals, default=None))   # `supersede` names the newest rival's set date
                continue
            if r.get("overlay"):
                held.append(f["detail"])
                continue
            wst, wn = split_where(r["winner"])
            win = ents.get((wst, wn))
            when = (win.set_date.isoformat() if win and win.set_date else today.isoformat())
            for where in r["losers"]:
                st, n = split_where(where)
                if editable(st) and (st, n) in ents:
                    edit("supersede", st, n, key, "superseded", f"[{key}] loses to {r['winner']} ({r['by']})", when)
                else:
                    ask("conflict", wst, wn, key, f["detail"] + " (the loser is not editable here: the owner decides)", ())
        elif kind == "misplaced":
            reason = f.get("reason")
            if reason == "log-carried":
                edit("remove", store, line, None, "history", f["detail"])
            elif reason == "rule":
                if e is None:                                  # a keyed entry is judged by its own tier finding (it moves to a semantic store)
                    ask("unkeyed", store, line, None, f["detail"], unkeyed_answers(store, line))
            elif reason == "temporary" and e:
                ask("temporary", store, line, key, f["detail"], KEYED_ANSWERS)
            elif reason == "tier" and e:
                if core_label and store != core_label:
                    edit("move", store, line, key, "moved", f["detail"], core_label)
                else:
                    ask("misplaced", store, line, key, f["detail"] + " (no rules page to move it to)", KEYED_ANSWERS)
        elif kind == "unkeyed":
            ask("unkeyed", store, line, None, f["detail"], unkeyed_answers(store, line))
        elif kind == "external":
            ask("external", store, line, key, f["detail"], ())
        elif kind == "malformed" and f["action"] == "card" and e:
            ask("malformed", store, line, key, f["detail"], KEYED_ANSWERS)
    pages = {p.relative_to(home).as_posix() for p in lesson_pages(home, cfg)}
    for en in resolved_enforces(home):                    # a rule a resolved order enforces is compiled out of the working and semantic stores
        hits = sorted((e for e in ents.values() if e.key == en["key"] and e.kind in ("working", "semantic") and editable(e.store)), key=rank,
                      reverse=True)
        if not hits or any(e.store in pages for e in hits):
            continue
        top = hits[0]
        if (top.store, top.line) in edits and edits[(top.store, top.line)]["op"] == "remove":
            continue
        if not en["mechanism"]:
            held.append(f"[{en['key']}] is listed in {en['wo']}'s Enforces with no tests or mechanism: it stays standing")
            continue
        page = (cfg.get("lessons") or {}).get(en["area"])
        page = Path(page).as_posix() if isinstance(page, str) and page else None
        if page not in pages:
            ask("lesson-page", top.store, top.line, top.key, f"[{en['key']}] is enforced by {en['wo']} (area {en['area']}) and has no protected-lessons "
                f"page to move to: add `lessons: {{{en['area']}: <page>}}` to upkeep.json and create the page", ())
            continue
        edit("compile", top.store, top.line, top.key, "compiled", f"[{top.key}] is enforced by {en['wo']}: one lesson line on {page}", page,
             by=en["by"], wo=en["wo"])
        for e in hits[1:]:                                # the other copies are held by the lesson now
            if not is_protected(e, prot):
                edit("remove", e.store, e.line, e.key, "compiled", f"[{e.key}] is held as a lesson on {page}", page)
    rows = sorted(edits.values(), key=lambda r: (r["store"], r["line"]))
    card.sort(key=lambda r: (r["store"], r["line"] or 0, r["kind"]))
    seen, uniq = set(), []
    for r in card:                                       # one row for one line, whichever finding asked first
        if (r["store"], r["line"], r["kind"]) not in seen:
            seen.add((r["store"], r["line"], r["kind"]))
            uniq.append(r)
    for r in rows + uniq:                                # the id and the line of each suggestion (what `reject` names and records)
        text = lines[r["store"]][r["line"] - 1] if r["line"] and r["store"] in lines and 0 < r["line"] <= len(lines[r["store"]]) else ""
        r["kind_id"] = r.get("op") or r["kind"]
        r["fp"] = line_fp(text or f"{r.get('ref')}|{r['detail']}")
        r["id"] = row_id(r["kind_id"], r["store"], r["fp"])
        r["text"] = " ".join(text.split())[:160]
    known = sorted({r["id"] for r in rows + uniq})
    rejected, problem = [], None
    try:
        saved = read_rejected(home)
    except Refused as e:
        saved, problem = [], str(e)
    if problem:
        held.append(f"{problem}: nothing is suggested until it is fixed")
        rows, uniq = [], []
    elif not raw:
        hold = {(x["kind"], x["store"], x["fp"]): x for x in saved}
        rejected = [hold[k] for k in {(r["kind_id"], r["store"], r["fp"]) for r in rows + uniq} if k in hold]
        rows = [r for r in rows if (r["kind_id"], r["store"], r["fp"]) not in hold]
        uniq = [r for r in uniq if (r["kind_id"], r["store"], r["fp"]) not in hold]
    for i, r in enumerate(uniq, 1):
        r["row"] = i
    return {"home": str(home), "date": today.isoformat(), "rows": rows, "card": uniq, "held": held, "rejected": rejected, "known": known,
            "problem": problem, "counts": {k: sum(1 for r in rows if r["op"] == k) for k in rank_op if any(r["op"] == k for r in rows)}}


def render_plan(plan: dict) -> str:
    """The suggestions, each with its row id (what `reject` takes) and the line it concerns."""
    out = [f"upkeep plan {plan['date']}: {len(plan['rows'])} edits for apply, {len(plan['card'])} rows for the owner's card"]
    for r in plan["rows"]:
        out.append(f"  {r['id']}  {r['op']:<9} {r['store']}:{r['line']}  [{r['key'] or '-'}]  {r['reason']}" + (f" -> {r['to']}" if r["to"] and r["op"] != "supersede" else "")
                   + (f"  line: {r['text'][:90]}" if r.get("text") else ""))
    for r in plan["card"]:
        out.append(f"  {r['id']}  card {r['row']:>2}  {r['kind']:<10} {r['store']}:{r['line']}  [{r['key'] or r['ref'] or '-'}]  {r['detail']}"
                   + (f"  (answers: {', '.join(r['answers'])})" if r["answers"] else "  (report only)")
                   + (f"  line: {r['text'][:90]}" if r.get("text") else ""))
    out += [f"  held: {h}" for h in plan["held"]]
    if plan.get("rejected"):
        out.append(f"  rejected (not raised again while the line is unchanged): " + ", ".join(x["id"] for x in plan["rejected"]))
    return "\n".join(out)


# ------------------------------------------------------------------ apply: the edit rows as one commit
class Refused(Exception):
    pass


def set_field(line: str, name: str, value: "str | None") -> str:
    """The entry line with field `name` set (appended when new) or, with value None, dropped; other segments are kept as written."""
    parts, done = line.split(" · "), False
    for i, seg in enumerate(parts[1:], 1):
        if seg.strip().startswith(name + ":"):
            parts[i], done = (f"{name}: {value}" if value is not None else None), True
    if not done and value is not None:
        parts.append(f"{name}: {value}")
    return " · ".join(p for p in parts if p is not None)


def pointer_line(key: str, to: str) -> str:
    return f"- (kept once) `{key}` is held at `{to}`"


def edit_stores(stores: dict, edits: list, core: "Path | None", home: Path, today: "date | None" = None) -> dict:
    """-> {path: new text}: the line edits of `edits`, bottom-up per store, then the moved entries into the rules page and the compiled
    ones (as lesson lines) into their lessons page."""
    texts, moved, nl = {}, [], {}
    by_store: dict = {}
    for r in edits:
        by_store.setdefault(r["store"], []).append(r)
    for label, rs in by_store.items():
        s = stores.get(label)
        if s is None or not editable(label):
            raise Refused(f"{label} is not a store apply may write")
        raw = s.path.read_bytes().decode("utf-8")
        nl[label] = "\r\n" if "\r\n" in raw else "\n"
        lines = raw.split(nl[label])
        for r in sorted(rs, key=lambda x: -x["line"]):
            i = r["line"] - 1
            if i >= len(lines) or (r["key"] and (parse_entry(lines[i], label, r["line"], s.kind) or Entry("", "", {}, "", 0, "")).key != r["key"]):
                raise Refused(f"{label}:{r['line']} no longer holds [{r['key']}]: the plan is stale, run plan again")
            if r["op"] == "remove":
                del lines[i]
            elif r["op"] == "point":
                lines[i] = pointer_line(r["key"], r["to"])
            elif r["op"] == "supersede":
                lines[i] = set_field(lines[i], "superseded-by", r["to"])
            elif r["op"] == "move":
                moved.append((core, lines.pop(i)))
            elif r["op"] == "compile":
                page = stores.get(r["to"])
                if page is None or not editable(r["to"]):
                    raise Refused(f"{r['to']} is not a lessons page apply may write")
                moved.append((page.path, lesson_line(lines.pop(i), r, today or date.today())))
        texts[s.path] = nl[label].join(lines)
    for target, line in reversed(moved):
        if target is None:
            raise Refused("there is no rules page to move an entry into")
        texts[target] = insert_entry(texts.get(target) or target.read_bytes().decode("utf-8"), line, canary())
    return texts


def git(root: Path, *args, check=True):
    import subprocess
    p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and p.returncode:
        raise Refused(f"git {' '.join(args[:2])} failed: {(p.stderr or p.stdout).strip()}")
    return p


def commit_texts(home: Path, texts: dict, message: str) -> str:
    """Write `texts` and commit exactly those paths. Refuses first (nothing written) when the home is no git work tree or a path is
    already modified, so the one commit holds the keeper's edits alone and one revert undoes them. -> the short commit id."""
    top = git(home, "rev-parse", "--show-toplevel", check=False)
    if top.returncode:
        raise Refused(f"{home} is not in a git work tree: apply makes one commit and has nowhere to make it")
    root = Path(top.stdout.strip())
    rel = [Path(os.path.relpath(p, root)).as_posix() for p in sorted(texts)]
    if git(root, "status", "--porcelain", "--", *rel).stdout.strip():
        raise Refused("a store apply would edit has uncommitted changes (commit or stash them first): " + ", ".join(rel))
    for p, t in texts.items():
        _atomic(p, t)
    git(root, "add", "--", *rel)
    ident = [] if git(root, "config", "user.email", check=False).stdout.strip() else ["-c", "user.name=upkeep", "-c", "user.email=upkeep@localhost"]
    git(root, *ident, "commit", "-m", message, "--", *rel)
    return git(root, "rev-parse", "--short", "HEAD").stdout.strip()


def cmd_apply(a, home: Path, today: date) -> int:
    claude_dir, refs_dir = Path(a.claude_dir), Path(a.engine_refs)
    plan = build_plan(home, (a.role,) if a.role else ROLES, claude_dir, refs_dir, today)
    print(render_plan(plan))
    if not plan["rows"] or a.dry_run:
        print("apply: nothing written" + ("" if plan["rows"] else " (no edit rows)"))
        return 0
    try:
        texts = edit_stores(store_map(home, claude_dir), plan["rows"], canary().rules_pages(home)[0], home, today)
        counts = ", ".join(f"{k} {v}" for k, v in plan["counts"].items())
        sha = commit_texts(home, texts, f"upkeep: apply {len(plan['rows'])} rows ({counts})")
    except Refused as e:
        print(f"REFUSED (nothing written): {e}")
        return 2
    print(f"OK applied {len(plan['rows'])} rows in one commit {sha}. The card rows and the external stores are untouched")
    return 0


# ------------------------------------------------------------------ verify: a consolidation may not lose a key
def keys_in(path: Path) -> dict:
    files = [path] if path.is_file() else sorted(path.rglob("*.md")) if path.is_dir() else []
    out = {}
    for f in files:
        for e in parse_text(f.read_text(encoding="utf-8", errors="replace"), f.name, "semantic"):
            out.setdefault(e.key, e)
    return out


def removal_rows(path: "str | None") -> tuple:
    """-> ({key: reason}, problems) from a JSON list (or an object with `rows`/`edits`/`card`) of {key, reason}."""
    if not path:
        return {}, []
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {}, [f"the removals file {path} is unreadable ({e})"]
    rows = data if isinstance(data, list) else (data.get("rows") or []) if isinstance(data, dict) else []
    out, bad = {}, []
    for r in rows:
        if isinstance(r, dict) and r.get("key"):
            if r.get("reason") in REMOVAL_REASONS:
                out[r["key"]] = r["reason"]
            elif r.get("op") in (None, "remove", "point", "move", "compile"):
                bad.append(f"removal row [{r['key']}] has reason {r.get('reason')!r}, not one of {'/'.join(REMOVAL_REASONS)}")
    return out, bad


def verify(before: Path, after: Path, removals: "str | None", prot: dict) -> list:
    """-> the reasons to refuse (empty = the draft keeps every key it must)."""
    b, a = keys_in(before), keys_in(after)
    rows, problems = removal_rows(removals)
    for key, e in sorted(b.items()):
        if key in a:
            continue
        if is_protected(e, prot):
            problems.append(f"[{key}] is a protected entry and is gone: it is never dropped by a draft (the owner's card decides)")
        elif key not in rows:
            problems.append(f"[{key}] is in the before text and not in the after text, with no removal row and reason "
                            f"({' / '.join(REMOVAL_REASONS)})")
    return problems


# ------------------------------------------------------------------ the card and the owner's answers
def board_cli(home: Path) -> tuple:
    """-> (the board.py to run, the --tab args): this home's own board, or the hub its `board-route.json` names."""
    route = home / "board-route.json"
    if route.is_file():
        try:
            r = json.loads(route.read_text(encoding="utf-8"))
        except ValueError:
            raise Refused(f"{route} is not JSON")
        if isinstance(r, dict) and r.get("mode") == "hub" and r.get("board") and r.get("tab"):
            return Path(r["board"]) / "board.py", ["--tab", r["tab"]]
    return home / "board" / "board.py", []


def run_board(script: Path, *args) -> "subprocess.CompletedProcess":
    import subprocess
    if not script.is_file():
        raise Refused(f"no owner board at {script}")
    return subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env={**os.environ, "PYTHONIOENCODING": "utf-8"})


def cell(s) -> str:
    return " ".join(str(s).replace("|", "/").split())


LABELS = {"keep": "Keep it (ask again at its review date)", "retire": "Retire it (remove the line)", "cardinal": "Make it cardinal",
          "supersede": "Mark it superseded", "key": "Keep it as a named rule", "seen": "Seen (nothing changes)",
          ACCEPT: "Accept the rejections (nothing changes)"}
ROW_TAG = "upkeep-row"
VETOED = "This card is back because"
PLAN_ONLY = ("id", "kind_id", "fp", "text", "due", "row")      # what a plan row carries for `reject` and `plan`, not what a card binds
REVIEW_CARDS = 10                                             # overdue-rule reviews open at once; the rest stay in force and wait


def row_identity(r: dict) -> str:
    return f"{r['kind']}|{r['store']}|{r['line']}|{r['ref']}"


ROW_PLAIN = {"expired": ("a note is past its date", "One note in the agents' memory is past its end or review date. You decide whether it stays."),
             "duplicate": ("the same note is held twice", "The same note is written in more than one place in the agents' memory. You decide what happens to this copy."),
             "conflict": ("two notes disagree", "Two notes in the agents' memory say different things. You decide which one stands."),
             "unkeyed": ("a line reads as a rule with no name", "One line in the agents' memory reads like a rule but has no name, so it cannot be tracked. You decide whether to keep it as a named rule or remove it."),
             "temporary": ("a standing note reads as temporary", "A standing note in the agents' memory reads as if it were temporary. You decide whether it stays."),
             "misplaced": ("a note is in the wrong place", "A note sits in a place that should not hold it. You decide what happens to it."),
             "external": ("a note outside this repo needs a look", "A note in the agents' own settings needs a look. Nothing here edits it, so you only acknowledge it."),
             "malformed": ("a note is written wrongly", "A note in the agents' memory is written in a way that cannot be tracked. You decide whether it stays."),
             "migration": ("rules were given names", "Rules that had no name were given one. You only confirm you have seen them."),
             REJECTIONS: ("suggestions were turned down", "The assistant that reviews the memory keeper turned down some of its suggestions. "
                          "You can accept that, or ask for any of them to be raised again.")}


def row_card(r: dict, cfg: dict, note: "str | None" = None) -> tuple:
    """-> (title, body, options, tech) of the one decision card a card row becomes: its options are the row's own answers (a report-only
    row offers `seen`); `tech` is the row itself as JSON (without what only the plan uses), so the card's hash binds exactly what `decide`
    will act on. The title and body open with one plain sentence of what the owner's choice does; the row's detail (file names, keys)
    follows it, never leads. `note` (a veto's reason) comes first: why the card is back."""
    what = r["ref"] if r["ref"] and not r["ref"].startswith("~") else "an unkeyed line"
    short, plain = ROW_PLAIN.get(r["kind"], ("a note needs your decision", "The memory keeper needs your decision on one note."))
    again = f"{VETOED} the assistant that reviews your answers held the first one back: {note}. " if note else ""
    if r["kind"] == REJECTIONS:
        title = cell(f"Memory keeper: {short} ({len(r['rejected'])})")[:120]
        body = cell(f"{again}{plain} Nothing changes if you accept. Raising one again only lets the keeper suggest it afresh. Details: "
                    + "; ".join(f"{x['id']}: {x['line']} (turned down because: {x['reason']})" for x in r["rejected"]) + ".")
        labels = {f"again-{x['id']}": f"Raise it again: {x['id']} {x['line'][:60]}" for x in r["rejected"]}
        options = [f"{a}={LABELS.get(a) or labels[a]}" for a in r["answers"]]
    else:
        title = cell(f"Memory keeper: {short} ({what})")[:120]
        body = cell(f"{again}{plain} "
                    + ("Nothing was dropped or reworded and one git revert undoes it. `seen` only acknowledges it, and each rule comes back on its own "
                       f"card at its review date ({cfg['review_days']} days)." if r["kind"] == "migration" else
                       f"Nothing changes until you pick an answer, and then only this entry ({cfg['review_days']} days is the next review if you keep it).")
                    + f" Details: {r['detail']} Where: {r['store']} line {r['line']}.")
        options = [f"{a}={LABELS[a]}" for a in (r["answers"] or ("seen",))]
    return title, body, options, json.dumps({ROW_TAG: 1, "row": {k: v for k, v in r.items() if k not in PLAN_ONLY}}, sort_keys=True)


def read_record(home: Path) -> dict:
    try:
        rec = json.loads((home / "upkeep" / "card.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return rec if isinstance(rec, dict) and isinstance(rec.get("cards"), dict) else {}


def write_record(home: Path, cards: dict, today: date, tab: list) -> None:
    _atomic(home / "upkeep" / "card.json", json.dumps({"date": today.isoformat(), "tab": tab[1] if tab else None, "cards": cards}, indent=1,
                                                      sort_keys=True) + "\n", UPKEEP_IGNORE)


# ------------------------------------------------------------------ gate 1: what the orchestrator turned down
REJECTED_REL = Path("upkeep") / "rejected.json"


def read_rejected(home: Path) -> list:
    """The rejections on file: [{id, kind, store, fp, line, reason, date, seen}]. No file is no rejection; a file that cannot be read is
    REFUSED (the caller then suggests nothing: a rejection must never lapse because its file was damaged)."""
    p = home / REJECTED_REL
    if not p.is_file():
        return []
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Refused(f"{REJECTED_REL.as_posix()} is unreadable ({e})")
    rows = doc.get("rejections") if isinstance(doc, dict) else None
    if not isinstance(rows, list) or not all(isinstance(x, dict) and all(isinstance(x.get(k), str) and x[k] for k in ("id", "kind", "store", "fp"))
                                             for x in rows):
        raise Refused(f"{REJECTED_REL.as_posix()} is not a list of rejections")
    return rows


def write_rejected(home: Path, rows: list) -> None:
    _atomic(home / REJECTED_REL, json.dumps({"rejections": rows}, indent=1, sort_keys=True) + "\n", UPKEEP_IGNORE)


def cmd_reject(a, home: Path, today: date) -> int:
    """`reject ROW-ID --reason WHY`: the orchestrator turns one suggestion of `plan` down. Recorded in `<home>/upkeep/rejected.json`; the row
    is not raised again while its line is unchanged, and the owner sees it on the one summary card. A missing reason or an id the plan does not
    hold is refused (nothing written)."""
    reason = " ".join((a.reason or "").split())
    if not reason:
        print("REFUSED (nothing written): a rejection needs --reason, the owner reads it")
        return 2
    plan = build_plan(home, (a.role,) if a.role else ROLES, Path(a.claude_dir), Path(a.engine_refs), today, raw=True)
    if plan["problem"]:
        print(f"REFUSED (nothing written): {plan['problem']}")
        return 2
    row = next((r for r in plan["rows"] + plan["card"] if r["id"] == a.row_id), None)
    if row is None:
        print(f"REFUSED (nothing written): no suggestion has the row id {a.row_id!r} (run `plan`): an id changes when its line does")
        return 2
    saved = read_rejected(home)
    if any(x["id"] == row["id"] for x in saved):
        print(f"reject: {row['id']} is already rejected. Nothing written")
        return 0
    saved.append({"id": row["id"], "kind": row["kind_id"], "store": row["store"], "fp": row["fp"], "line": row["text"] or row["detail"][:160],
                  "reason": reason, "date": today.isoformat(), "seen": False})
    write_rejected(home, saved)
    print(f"OK rejected {row['id']} ({row['kind_id']} {row['store']}:{row['line']}): it is not raised again while its line is unchanged. "
          f"The owner sees it on the next summary card (`pass`)")
    return 0


def prune_rejected(home: Path, known: list) -> int:
    """Drop the rejections whose suggestion is gone (its line changed or left). -> how many."""
    saved = read_rejected(home)
    kept = [x for x in saved if x["id"] in known]
    if len(kept) != len(saved):
        write_rejected(home, kept)
    return len(saved) - len(kept)


def rejection_row(unseen: list) -> dict:
    """The one summary row: every rejection the owner has not seen, each with its reason; its answers accept them all or raise one again."""
    return {"kind": REJECTIONS, "store": REJECTED_REL.as_posix(), "line": None, "key": None, "ref": REJECTIONS, "by": None,
            "answers": [ACCEPT] + [f"again-{x['id']}" for x in unseen], "detail": "",
            "rejected": [{"id": x["id"], "line": x.get("line", ""), "reason": x.get("reason", "")} for x in unseen]}


def post_summary(home: Path, today: date) -> str:
    """Post (or refresh, or close) the ONE summary card of the rejections the owner has not seen. An unchanged open card is kept; a changed one
    is replaced (`--replaces`); an answered one is left for the orchestrator's `decide`. -> one line for the report, "" when there is nothing."""
    cfg = load_config(home)[0]
    unseen = [x for x in read_rejected(home) if not x.get("seen")]
    rec = read_record(home)
    cards = dict(rec.get("cards") or {})
    prev = next((cid for cid, ident in cards.items() if ident.startswith(REJECTIONS + "|")), None)
    if not unseen and not prev:
        return ""
    script, tab = board_cli(home)
    shown = {c["id"]: c for c in load_board(script).state()["cards"]}
    c = shown.get(prev) if prev else None
    if c and c["status"] == "answered":
        return "the rejection summary card has an answer waiting for your confirmation (`decide`)"
    if not unseen:
        if c and c["status"] == "needs":
            run_board(script, "close", prev, "no rejection waits for the owner", *tab)
        cards.pop(prev, None)
        write_record(home, cards, today, tab)
        return ""
    row = rejection_row(unseen)
    card = row_card(row, cfg)
    if card_unchanged(c, card):
        return f"the rejection summary card ({len(unseen)}) is on the board"
    new = add_card(script, tab, card, f"upkeep pass {today}", prev if c and c["status"] == "needs" else None)
    cards.pop(prev, None)
    cards[new] = row_identity(row)
    write_record(home, cards, today, tab)
    return f"the rejection summary card ({len(unseen)}) is on the board"


def card_unchanged(c: "dict | None", card: tuple) -> bool:
    """The board's card `c` is still open and says exactly what `card` (title, body, options, tech) would say, a veto's reason ahead of it
    aside: it is kept, not asked again."""
    title, body, options, tech = card
    vetoed = bool(c) and c["body"].startswith(VETOED) and c["body"].endswith(body)
    return bool(c and c["status"] == "needs" and c["title"] == title and (c["body"] == body or vetoed) and json.loads(c.get("tech") or "null") == json.loads(tech)
                and [o["value"] for o in c["options"]] == [o.split("=", 1)[0] for o in options])


def add_card(script: Path, tab: list, card: tuple, where: str, replaces: "str | None" = None) -> str:
    """Post one decision card (title, body, options, tech) -> its id; `replaces` closes that open card as replaced."""
    import tempfile
    title, body, options, tech = card
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "tech.json"
        f.write_bytes(tech.encode("utf-8"))
        p = run_board(script, "add-decision", title, body, *options, "--tech", str(f), "--group", "decision", "--where", where, *tab,
                      *(["--replaces", replaces] if replaces else []))
    m = re.search(r"^card (\S+) added", p.stdout, re.MULTILINE)
    if p.returncode or not m:
        raise Refused(f"no card posted: {(p.stderr or p.stdout).strip()}")
    return m.group(1)


def post_card(home: Path, plan: dict, today: date) -> int:
    try:
        return _post_cards(home, plan, today)
    except Refused as e:
        print(f"REFUSED: {e}")
        return 2


def _post_cards(home: Path, plan: dict, today: date) -> int:
    """One decision card per card row, grouped as `decision`, all marked `upkeep pass <date>`. A card of an earlier pass for the same row is
    replaced (the owner is asked again); one for a row no longer on the plan is closed. `upkeep/card.json` lists the cards (card id -> row).
    Overdue reviews (rows with `due`) are limited to REVIEW_CARDS: a row whose card is open or answered keeps it, free places go to the
    oldest, the rest get no card this time and are counted in `plan["waiting"]`."""
    import tempfile
    cfg = load_config(home)[0]
    script, tab = board_cli(home)
    old = dict(read_record(home)["cards"]) if read_record(home) else {}
    posted: dict = {}
    try:
        shown = {c["id"]: c for c in load_board(script).state()["cards"]}      # a card still open and unchanged is kept, not asked again
    except Refused:
        shown = {}
    asked = {ident for cid, ident in old.items() if (shown.get(cid) or {}).get("status") in ("needs", "answered")}
    reviews = sorted((r for r in plan["card"] if "due" in r), key=lambda r: (row_identity(r) not in asked, r["due"], r["store"], r["line"]))
    room = max(REVIEW_CARDS, sum(row_identity(r) in asked for r in reviews))     # a card already asked is never taken back
    wait = {row_identity(r) for r in reviews[room:]}
    plan["waiting"] = len(wait)
    try:
        with tempfile.TemporaryDirectory() as td:
            for r in plan["card"]:
                if row_identity(r) in wait:
                    continue
                title, body, options, tech = row_card(r, cfg)
                f = Path(td) / "tech.json"
                f.write_bytes(tech.encode("utf-8"))
                args = ["add-decision", title, body, *options, "--tech", str(f), "--group", "decision", "--where", f"upkeep pass {today}", *tab]
                prev = next((cid for cid, ident in old.items() if ident == row_identity(r)), None)
                c = shown.get(prev) if prev else None
                if c and c["status"] == "answered":              # an answer waits for the orchestrator's confirm or veto (`decide`): never replaced
                    posted[prev] = row_identity(r)
                    old.pop(prev)
                    continue
                if card_unchanged(c, (title, body, options, tech)):
                    posted[prev] = row_identity(r)
                    old.pop(prev)
                    continue
                p = run_board(script, *args, *(["--replaces", prev] if prev else []))
                if prev and p.returncode:                       # the old card is already closed: the row is simply asked again
                    p = run_board(script, *args)
                m = re.search(r"^card (\S+) added", p.stdout, re.MULTILINE)
                if p.returncode or not m:
                    raise Refused(f"no card posted for row {r['row']}: {(p.stderr or p.stdout).strip()}")
                posted[m.group(1)] = row_identity(r)
                old.pop(prev, None)
        for cid, ident in old.items():                           # a card of a row that has left the plan
            if ident.startswith(("migration|", REJECTIONS + "|")):   # a migration review, or the rejection summary, stays open until the owner answers it
                posted[cid] = ident
            elif (shown.get(cid) or {}).get("status") == "answered":   # an answered card of a row that left the plan: its answer is still the orchestrator's to read
                posted[cid] = ident
            else:
                run_board(script, "close", cid, "no longer on the keeper's plan", *tab)
    finally:
        if posted:
            _atomic(home / "upkeep" / "card.json", json.dumps({"date": today.isoformat(), "tab": tab[1] if tab else None, "cards": posted},
                                                              indent=1, sort_keys=True) + "\n", UPKEEP_IGNORE)
    print(f"OK {len(posted)} decision cards posted (one per row), overdue reviews waiting: {len(wait)}. The owner answers each on the board. "
          "Then read them with `upkeep.py decide` and confirm")
    return 0


def load_board(script: Path):
    """The board's own module, loaded by its path: `claim()` takes an approval and closes its card in one step."""
    if not script.is_file():
        raise Refused(f"no owner board at {script}")
    spec = importlib.util.spec_from_file_location("upkeep_board", script)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as e:                                       # the board's own refusal (an unusable route or home) is reported, not raised
        raise Refused(f"the board at {script} could not be loaded ({e})")
    return mod


def card_row(card: dict) -> "dict | None":
    """The row a decision card carries in its own bound `tech`, or None when the card is not one of ours."""
    try:
        doc = json.loads(card.get("tech") or "")
    except ValueError:
        return None
    r = doc.get(ROW_TAG) and doc.get("row") if isinstance(doc, dict) else None
    return r if isinstance(r, dict) and all(k in r for k in ("kind", "store", "line", "ref", "answers")) else None


def locate(lines: list, label: str, kind: str, row: dict) -> "int | None":
    """The line index of a card row now: its key nearest the line it had, or (an unkeyed line) its fingerprint."""
    ref = row["ref"]
    hits = [i for i, ln in enumerate(lines) if (ref.startswith("~") and ref == fingerprint(ln) and ln.strip())
            or (not ref.startswith("~") and (e := parse_entry(ln, label, i + 1, kind)) and e.key == ref)]
    return min(hits, key=lambda i: abs(i + 1 - row["line"])) if hits else None


def answer_line(line: str, answer: str, arg: "str | None", today: date, cfg: dict, card_id: str, kind: str, c: Ctx) -> "str | None":
    """The entry line after an owner's answer (None = the line goes). `key` returns `arg`, the keyed line the caller built the way `migrate`
    does; with none given the line is left as it is (it never falls through to a removal)."""
    if answer == "key":
        return arg or line
    if answer == "retire":
        return None
    e = parse_entry(line, "", 0, kind)
    if e is None:
        return line
    if answer == "keep":
        line = set_field(line, "review", date.fromordinal(today.toordinal() + cfg["review_days"]).isoformat())
        if (x := expiry(e, c)) and x[0].startswith("its end passed"):
            line = set_field(line, "end", date.fromordinal(today.toordinal() + cfg["directive_days"]).isoformat()
                             if e.tier == "directive" else None)
        if e.tier != "directive":
            line = set_field(line, "reaffirmed", "; ".join(x for x in (e.f.get("reaffirmed"), today.isoformat()) if x))
        return line
    if answer == "cardinal":
        line = set_field(line, "tier", "cardinal")
        return line if e.f.get("by") else set_field(line, "by", f'owner "card {card_id}"')
    return set_field(line, "superseded-by", arg or today.isoformat())


# ------------------------------------------------------------------ gate 2: the orchestrator confirms or vetoes an answer before it is applied
OWED_HEADING_RE = re.compile(r"^##\s+(?:Owed|In flight)\b", re.IGNORECASE)


def line_changed(home: Path, path: Path, n: int) -> "date | None":
    """The date of the last commit that changed line n of `path`, or None when git cannot say (no repo, an untracked file)."""
    top = git(home, "rev-parse", "--show-toplevel", check=False)
    if top.returncode:
        return None
    root = Path(top.stdout.strip())
    p = git(root, "log", "-1", "--format=%cs", f"-L{n},{n}:{Path(os.path.relpath(path, root)).as_posix()}", check=False)
    return next((_iso(x.strip()) for x in p.stdout.splitlines() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x.strip())), None) if not p.returncode else None


def answer_flags(home: Path, s: Store, lines: list, i: int, cfg: dict, today: date) -> list:
    """The tool's own checks on the line an answer would change -> ['owed'] when it is an owed record (the canary's reader) or sits under a
    working store's `## Owed` or `## In flight`; ['fresh (...)'] when its `set:` (else the last commit that changed it) is within `veto_days`,
    or cannot be told (a flag, never a pass)."""
    out = []
    if s.kind == "working":
        under, fenced = None, False
        for ln in lines[:i + 1]:
            if FENCE.match(ln):
                fenced = not fenced
            elif not fenced and ln.startswith("#"):
                under = bool(OWED_HEADING_RE.match(ln))
        if under or (i + 1) in canary().resume_owed_record_lines(NL.join(lines)):
            out.append("owed")
    e = parse_entry(lines[i], s.label, i + 1, s.kind)
    d, src = (e.set_date, "set") if e and e.set_date else (line_changed(home, s.path, i + 1), "last commit")
    try:
        days = int(cfg["veto_days"])
    except (TypeError, ValueError):
        days = DEFAULTS["veto_days"]
    if d is None:
        out.append("fresh (age unknown)")
    elif (today - d).days <= days:
        out.append(f"fresh ({src} {d.isoformat()})")
    return out


def waiting_answers(board, rec: dict, tabname: "str | None") -> list:
    """-> [(card id, row, option)]: each card of the record holding an answer to act on (answered, one of the offered options, one of the row's
    own answers), judged on the card's own bound row. A note is never read."""
    by_id = {c["id"]: c for c in board.state()["cards"]}
    out = []
    for cid in sorted(rec["cards"]):
        c = by_id.get(cid)
        row = card_row(c) if c and c["status"] == "answered" and tabname in (None, c["tab"]) else None
        offered = {o["value"] for o in (c or {}).get("options", ())}
        opt = c["answer"]["option"] if row else None
        if row and opt in offered and (opt in row["answers"] or (opt == "seen" and not row["answers"])) and (
                opt in (*ANSWERS, "seen") or row["kind"] == REJECTIONS):
            out.append((cid, row, opt))
    return out


def waiting_count(home: Path) -> int:
    """How many answered cards wait for the orchestrator's confirm (0 when the board cannot be read: the pass says nothing it does not know)."""
    try:
        rec = read_record(home)
        script, tab = board_cli(home)
        return len(waiting_answers(load_board(script), rec, tab[1] if tab else None)) if rec else 0
    except Refused:
        return 0


def cmd_decide(a, home: Path, today: date) -> int:
    """Gate 2. `decide` alone reads the answered cards and applies NOTHING: it prints each answer with its line and the tool's checks (owed,
    fresh). `--confirm ID...|all` takes the named answers with the board's `claim()` (approved and closed in one step), acts on an offered option
    only (a note is never read) and applies them in one commit; `all` never covers a flagged answer. `--veto ID --reason WHY` applies nothing:
    it closes the card with the reason and posts the row again. Every refusal that needs no board comes before an answer is taken."""
    confirm, veto = list(getattr(a, "confirm", None) or []), getattr(a, "veto", None)
    reason = " ".join((getattr(a, "reason", None) or "").split())
    if (confirm and veto) or (veto and not reason) or (reason and not veto):
        print("REFUSED (nothing done): --confirm and --veto are separate calls. A veto needs --reason, and --reason belongs to --veto")
        return 2
    claude_dir, refs_dir = Path(a.claude_dir), Path(getattr(a, "engine_refs", None) or HERE.parent / "references")
    rec = read_record(home)
    if not rec:
        print("decide: no card is open (upkeep/card.json is missing). Run `plan --card` first")
        return 2
    try:
        script, tab = board_cli(home)
        tabname = tab[1] if tab else None
        board = load_board(script)
        by_id = {c["id"]: c for c in board.state()["cards"]}
        stores = store_map(home, claude_dir)
        cfg = load_config(home)[0]
        want = waiting_answers(board, rec, tabname)
        if not want:
            print("decide: no card holds an answer to act on yet (unanswered, changed since, or already closed): nothing done")
            return 1
        files, looks = {}, {}                                    # path -> (lines, nl); card id -> what the answer would change
        for cid, row, opt in want:
            look = looks[cid] = {"row": row, "opt": opt, "i": None, "s": None, "flags": [], "text": "", "problem": None}
            if opt == "seen" or row["kind"] == REJECTIONS:
                look["text"] = opt if row["kind"] != REJECTIONS else "the rejection summary: " + ("accepted" if opt == ACCEPT else "raise " + opt[6:] + " again")
                continue
            s = look["s"] = stores.get(row["store"])
            if s is None or not editable(row["store"]):
                look["problem"] = f"{row['store']} is not a store decide may write"
                continue
            if s.path not in files:
                raw = s.path.read_bytes().decode("utf-8")
                nl = "\r\n" if "\r\n" in raw else "\n"
                files[s.path] = (raw.split(nl), nl)
            look["i"] = locate(files[s.path][0], s.label, s.kind, row)
            if look["i"] is not None:
                look["text"] = " ".join(files[s.path][0][look["i"]].split())[:100]
                look["flags"] = answer_flags(home, s, files[s.path][0], look["i"], cfg, today)
        if veto:
            if veto not in looks:
                print(f"REFUSED (nothing done): no answered card {veto!r} waits (run `decide` to list them)")
                return 2
            row = looks[veto]["row"]
            new = add_card(script, tab, row_card(row, cfg, reason), f"upkeep decide veto {today}")      # the same row, the same options
            closed = run_board(script, "close", veto, f"vetoed by the orchestrator: {reason}", *tab)
            cards = dict(rec["cards"])
            cards[new] = cards.pop(veto, row_identity(row))
            write_record(home, cards, today, tab)
            print(f"OK vetoed {veto}: nothing applied. The row is asked again on card {new} with the reason"
                  + ("" if not closed.returncode else f" (the old card was not closed: {(closed.stderr or closed.stdout).strip()})"))
            return 0
        if not confirm:
            print(f"decide: {len(want)} answered cards wait for your confirmation. NOTHING is applied")
            for cid, row, opt in want:
                lk = looks[cid]
                print(f"  card {cid}  {row['kind']} [{row['ref']}]  answered {opt}  {row['store']}:{row['line']}  \"{lk['text']}\""
                      + (f"  FLAGGED: {', '.join(lk['flags'])}" if lk["flags"] else "") + (f"  PROBLEM: {lk['problem']}" if lk["problem"] else ""))
            print("decide: read each line, then `decide --confirm <card-id>...` (`all` skips a flagged answer, which must be named one by one). "
                  "Or `decide --veto <card-id> --reason \"<why>\"` to ask the owner again")
            return 0
        named = [x for x in confirm if x != "all"]
        unknown = [x for x in named if x not in looks]
        if unknown:
            print(f"REFUSED (nothing done): no answered card {', '.join(unknown)} waits (run `decide` to list them)")
            return 2
        chosen = list(dict.fromkeys(named + ([cid for cid, _, _ in want if not looks[cid]["flags"] and not looks[cid]["problem"]] if "all" in confirm else [])))
        skipped = [cid for cid, _, _ in want if "all" in confirm and cid not in chosen]
        want = [w for w in want if w[0] in chosen]
        if not want:
            print("decide: nothing to confirm" + (f". Flagged answers are skipped by `all` ({', '.join(skipped)}): name them one by one after reading them" if skipped else ""))
            return 1
        taken = {e.key for e in all_entries(home, claude_dir, refs_dir)} if any(opt == "key" for _, _, opt in want) else set()
        review = date.fromordinal(today.toordinal() + cfg["review_days"]).isoformat()
        for cid, row, opt in list(want):
            lk = looks[cid]
            if lk["problem"]:
                raise Refused(lk["problem"])
            if opt == "key" and lk["i"] is not None:            # an answer that cannot be applied is not taken: the card stays for a veto
                item = key_item(files[lk["s"].path][0], lk["i"], lk["s"].label, today, review, taken)[0]
                if item is None or not reads_back(item) or not RULE_BULLET_RE.match(files[lk["s"].path][0][lk["i"]]):
                    print(f"card {cid}: `key` cannot be applied to {row['store']}:{row['line']} (not a plain rule bullet that reads back), so it is not taken. Veto it or ask again")
                    want.remove((cid, row, opt))
        saved = None
        def kept_unkeyed(row, opt):                              # `keep` on a line with no entry changes nothing: it is remembered, not edited
            return opt == "keep" and not row.get("key") and row["kind"] != REJECTIONS
        if any(row["kind"] == REJECTIONS or kept_unkeyed(row, opt) for _, row, opt in want):
            saved = read_rejected(home)                          # an unreadable file refuses before any answer is taken
        edited = sorted({row["store"] for _, row, opt in want if opt != "seen" and row["kind"] != REJECTIONS and not kept_unkeyed(row, opt)})
        top = git(home, "rev-parse", "--show-toplevel", check=False)
        if edited:                                               # every refusal that needs no board comes BEFORE an answer is taken
            if top.returncode:
                raise Refused(f"{home} is not in a git work tree: decide makes one commit and has nowhere to make it")
            rel = [Path(os.path.relpath(stores[x].path, top.stdout.strip())).as_posix() for x in edited]
            if git(Path(top.stdout.strip()), "status", "--porcelain", "--", *rel).stdout.strip():
                raise Refused("a store decide would edit has uncommitted changes (commit or stash them first): the cards stay open")
        ctx = Ctx(home, today, cfg)
        report, done, claimed, rej_after, kept = [], {}, [], [], []
        for cid, row, opt in want:
            got = board.claim("decision", "id", cid, opt, f"answered {opt}: applied by upkeep.py decide", tab=tabname)
            if got is None:
                report.append(f"card {cid}: not taken (its answer is not locked, not approved, or another tool took it)")
                continue
            claimed.append(cid)
            row = card_row(got) or row                           # act on the claimed card's own bound row
            if row["kind"] == REJECTIONS:
                rej_after.append((opt, row))
                report.append(f"rejection summary: {'accepted' if opt == ACCEPT else 'raise ' + opt[6:] + ' again'}")
                continue
            if opt == "seen":
                report.append(f"{row['kind']} [{row['ref']}]: seen")
                continue
            s = stores[row["store"]]
            i = locate(files[s.path][0], s.label, s.kind, row)
            if i is None:
                report.append(f"{row['kind']} [{row['ref']}]: the entry is no longer in {row['store']}")
            else:
                done[(s.path, i)] = (row, opt, cid, s)
        final = {}
        for (path, i), (row, opt, cid, s) in sorted(done.items(), key=lambda kv: (str(kv[0][0]), -kv[0][1])):
            lines = files[path][0]
            if kept_unkeyed(row, opt):                           # the owner looked and kept it: not raised again until the line changes
                fp = line_fp(lines[i])
                kept.append({"id": row_id(row["kind"], row["store"], fp), "kind": row["kind"], "store": row["store"], "fp": fp,
                             "line": " ".join(lines[i].split())[:160], "reason": f"owner kept it (card {cid})", "date": today.isoformat(), "seen": True})
                report.append(f"{row['kind']} [{row['ref']}]: keep (remembered, and not raised again until the line changes)")
                continue
            keyed = None
            if opt == "key":                                     # the rule's own lines (wrapped ones joined) become the one keyed line
                keyed = key_item(lines, i, s.label, today, review, taken)[0]
                keyed = keyed if keyed and reads_back(keyed) else None
                if keyed:
                    taken.add(keyed["key"])
            new = answer_line(lines[i], opt, (keyed["new"] if keyed else None) if opt == "key" else row.get("by"), today, cfg, cid, s.kind, ctx)
            if new is None:
                del lines[i]
            elif keyed and new == keyed["new"]:
                lines[i:keyed["last"]] = [new]
            else:
                lines[i] = new
            final[path] = files[path][1].join(lines)
            report.append(f"{row['kind']} [{row['ref']}]: {opt}")
        sha = commit_texts(home, final, f"upkeep: owner answers on {len(done)} entries") if final else None
        if rej_after or kept:
            saved = read_rejected(home)
            saved += [k for k in kept if not any(x["id"] == k["id"] for x in saved)]
            for opt, row in rej_after:
                ids = [x["id"] for x in row["rejected"]]
                if opt == ACCEPT:
                    saved = [dict(x, seen=True) if x["id"] in ids else x for x in saved]
                else:
                    saved = [x for x in saved if x["id"] != opt[6:]]
            write_rejected(home, saved)
    except Refused as e:
        print(f"REFUSED (nothing written): {e}")
        return 2
    left = {c: i for c, i in rec["cards"].items() if c not in claimed and (by_id.get(c) or {}).get("status") != "closed"}
    if left:
        _atomic(home / "upkeep" / "card.json", json.dumps(dict(rec, cards=left), indent=1, sort_keys=True) + "\n", UPKEEP_IGNORE)
    else:
        (home / "upkeep" / "card.json").unlink(missing_ok=True)
    if rej_after:
        try:
            said = post_summary(home, today)
            report += [said] if said else []
        except Refused as e:
            report.append(f"rejection summary not refreshed: {e}")
    print("\n".join(report + ([f"skipped by `all` (flagged: read each, then name it): {', '.join(skipped)}"] if skipped else [])
                    + [f"OK {len(claimed)} answers taken" + (f", applied in one commit {sha}" if sha else ", no store changed")
                       + f". {len(left)} cards still open"]))
    return 0


# ------------------------------------------------------------------ lessons: the files a landing may not touch unreviewed
FLAGS_REL = Path("upkeep") / "lesson-flags.json"


def lesson_files(e: Entry) -> list:
    """The repo paths a compiled lesson names: the `tests:` and `files:` lists of its `enforced-by` pointer."""
    out = []
    for seg in e.f.get("enforced-by", "").split(";"):
        k, _, v = seg.strip().partition(":")
        if k.strip() in ("tests", "files"):
            out += [x.strip().replace("\\", "/") for x in v.split(",") if x.strip()]
    return out


def read_flags(home: Path) -> dict:
    try:
        doc = json.loads((home / FLAGS_REL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    return doc if isinstance(doc, dict) and isinstance(doc.get("flags"), list) else {"flags": []}


def changed_files(home: Path, base: str, head: str) -> "list | None":
    """The repo paths `head` changed since it left `base` (git's three-dot diff), or None when git cannot say."""
    top = git(home, "rev-parse", "--show-toplevel", check=False)
    if top.returncode:
        return None
    p = git(Path(top.stdout.strip()), "diff", "--name-only", f"{base}...{head}", check=False)
    return None if p.returncode else [x.strip() for x in p.stdout.splitlines() if x.strip()]


def flag_landing(home: Path, base: str, head: str, claude_dir: Path, refs_dir: Path, today: date, record: bool) -> tuple:
    """-> (flags, problem): the lessons whose tests or files the diff base...head touches. With `record` they are written to
    `<home>/upkeep/lesson-flags.json` (an open flag of the same key gains the files; the canary is red while a flag has no review)."""
    changed = changed_files(home, base, head)
    if changed is None:
        return [], f"git could not tell what {head} changed since {base}"
    hits = []
    for e in all_entries(home, claude_dir, refs_dir):
        if e.kind in ("working", "semantic") and e.f.get("enforced-by") and (files := lesson_files(e)):
            touched = sorted(f for f in changed if any(f == p or (p.endswith("/") and f.startswith(p)) for p in files))
            if touched:
                hits.append({"key": e.key, "files": touched, "wo": e.f.get("origin", ""), "flagged": today.isoformat(), "reviewed": None})
    if record and hits:
        doc = read_flags(home)
        for h in hits:
            old = next((x for x in doc["flags"] if x.get("key") == h["key"] and not x.get("reviewed")), None)
            if old:
                old["files"] = sorted(set(old.get("files", [])) | set(h["files"]))
            else:
                doc["flags"].append(h)
        _atomic(home / FLAGS_REL, json.dumps(doc, indent=1) + "\n", UPKEEP_IGNORE)
    return hits, None


def reread_pages(home: Path, base: str, head: str) -> list:
    """-> [(page, files)]: the brain pages whose `rests_on` names a file the diff base...head changed (a named directory covers its
    files; `#anchor` ignored; commit ids and superseded pages skipped). Read only; nothing when git cannot say what changed."""
    changed = changed_files(home, base, head)
    if not changed:
        return []
    lint = _sibling("_gitos_brain_lint_for_upkeep", "brain_lint.py")
    out = []
    for path in sorted((home / "brain" / "wiki").rglob("*.md")):
        page = lint.parse_page(path, path.parent.name)
        if page.fm.get("status", "").strip() == "superseded":
            continue
        refs = [r.split("#")[0].rstrip("/") for r in lint.fm_list(page.fm.get("rests_on", "")) if not lint.COMMIT.match(r)]
        touched = sorted(f for f in changed if any(r and (f == r or f.startswith(r + "/")) for r in refs))
        if touched:
            out.append((path.relative_to(home).as_posix(), touched))
    return out


def review_lesson(home: Path, key: str, by: str, today: date) -> tuple:
    """Record the independent review of a flagged lesson. -> (ok, one line)."""
    doc = read_flags(home)
    open_ = [x for x in doc["flags"] if x.get("key") == key and not x.get("reviewed")]
    if not by.strip():
        return False, "a review names who made it (--by)"
    if not open_:
        return False, f"no open lesson flag for [{key}]"
    for x in open_:
        x["reviewed"] = {"by": by.strip(), "date": today.isoformat()}
    _atomic(home / FLAGS_REL, json.dumps(doc, indent=1) + "\n", UPKEEP_IGNORE)
    return True, f"recorded: [{key}] reviewed by {by.strip()} on {today.isoformat()}"


def key_clashes(home: Path, base: str, claude_dir: Path, refs_dir: Path, today: date) -> list:
    """Conflict findings in the stores on disk (the merged tree) for a key `base` does not hold at all: both sides minted it with different text."""
    cfg = load_config(home)[0]
    ctx = Ctx(home, today, cfg)
    stores = [s for s in store_map(home, claude_dir).values() if s.kind != "external"]
    for s in stores:
        read_store(s)
    now = check_stores(stores, ctx, ([], []), {}, {})
    top = git(home, "rev-parse", "--show-toplevel", check=False)
    root = Path(top.stdout.strip()) if not top.returncode else None
    base_keys = set()
    for s in stores:
        shown = git(root, "show", f"{base}:{Path(os.path.relpath(s.path, root)).as_posix()}", check=False) if root else None
        base_keys |= {e.key for e in parse_text(shown.stdout if shown is not None and not shown.returncode else "", s.label, s.kind)}
    return [f for f in now if f["kind"] == "conflict" and f["key"] not in base_keys]


# ------------------------------------------------------------------ the hand-on: live directives, the summary, the triggers
def live_directives(home: Path, role: str, claude_dir: Path, today: date) -> list:
    """The live directive entries that apply to `role` (its name or `all`), from every store a role reads; on one key the higher rank holds."""
    cfg = load_config(home)[0]
    ctx, best, seen = Ctx(home, today, cfg), {}, set()
    for r in ROLES:
        for s in role_stores(home, r, claude_dir, cfg):
            if s.kind == "external" or s.path in seen:
                continue
            seen.add(s.path)
            for e in parse_text(read_store(s).text, s.label, s.kind):
                who = [a.strip() for a in e.f.get("applies", "").split(",")]
                if (e.tier == "directive" and (role in who or "all" in who) and not expiry(e, ctx)
                        and (e.key not in best or rank(e) > rank(best[e.key]))):
                    best[e.key] = e
    return sorted(best.values(), key=lambda e: (e.set_date or date.min, e.key))


def directive_text(e: Entry) -> str:
    return f"[{e.key}] {e.text}" + (f" (ends: {e.f['end']})" if e.f.get("end") else "")


def directives_block(home: Path, role: str, claude_dir: "Path | None" = None, today: "date | None" = None) -> str:
    """The live directives for `role` as a block a brief can carry (markdown, the one home of each named); "" when none applies or on any failure."""
    try:
        dirs = live_directives(home, role, claude_dir or Path.home() / ".claude", today or date.today())
    except Exception:
        return ""
    if not dirs:
        return ""
    return (f"## Live directives that apply to the {role} (`upkeep.py directives --role {role}`: each is held once, in the store named)" + NL * 2
            + NL.join(f"- {directive_text(e)} ({e.where()})" for e in dirs) + NL)


def summary(res: dict) -> str:
    tail = ", ".join(f"{k} {v}" for k, v in sorted(res["counts"].items()))
    return (f"upkeep: {len(res['findings'])} findings ({tail}) over {len(res['stores'])} stores" if res["findings"]
            else f"upkeep: clean over {len(res['stores'])} stores")


def one_line(text: str, limit: int = 2400) -> str:
    """One line with no quote mark or backtick: what a start prompt passed on a command line may carry."""
    t = " ".join(re.sub(r"[\"'`]", "", text).split())
    return t if len(t) <= limit else t[:limit - 3] + "..."


def hand_on(home: Path, role: str, claude_dir: "Path | None" = None, refs_dir: "Path | None" = None, today: "date | None" = None) -> str:
    """What a start prompt or a brief carries for `role` (one line): the keeper's summary of `check --role` and the live directives that apply
    to it, the one home of each. Never raises: a keeper that cannot read says so in a few words."""
    today, claude_dir = today or date.today(), claude_dir or Path.home() / ".claude"
    try:
        res = run_check(home, (role,), claude_dir, refs_dir, today)
        dirs = live_directives(home, role, claude_dir, today)
    except Exception as e:
        return f"Memory keeper: not read ({type(e).__name__})."
    skill = HERE.parent.as_posix()
    out = f"Memory keeper: {summary(res).removeprefix('upkeep: ')}. List them with python {skill}/scripts/upkeep.py check --role {role}."
    out += (" Run python " + f"{skill}/scripts/upkeep.py directives --role {role} to list the live directives that apply to you. Each is held once, in its own store. They are: "
            + "; ".join(directive_text(e) for e in dirs) + "." if dirs else " No live directive applies to you.")
    return one_line(out)


def stop_item(home: Path, role: str, claude_dir: "Path | None" = None, refs_dir: "Path | None" = None) -> "tuple | None":
    """The Stop hook's fast path: (state key, text) when `check` finds anything the role can act on, else None. Read only; never raises."""
    try:
        res = run_check(home, (role,), claude_dir or Path.home() / ".claude", refs_dir, date.today())
    except Exception:
        return None
    found = [f for f in res["findings"] if f["kind"] not in ("external", "config")]
    if not found:
        return None
    sig = hashlib.sha1("|".join(sorted(f"{f['kind']}:{f['store']}:{f['key'] or f['line']}" for f in found)).encode("utf-8")).hexdigest()[:10]
    kinds = ", ".join(f"{k} {n}" for k, n in sorted({k: sum(1 for f in found if f["kind"] == k) for k in {f['kind'] for f in found}}.items()))
    return f"upkeep:{sig}", f"the memory keeper finds {len(found)} things to look at in the stores you read ({kinds})"


def run_pass(home: Path, roles, claude_dir: Path, refs_dir: Path, today: date, dry_run: bool = False) -> tuple:
    """The pass the orchestrator runs AFTER it has reviewed `plan` and rejected what is wrong: apply the edit rows not rejected as one commit,
    post one decision card per owner row not rejected, post (or refresh) the one summary card of the rejections the owner has not seen, refresh
    the key register. It takes no owner's answer: how many answered cards wait is reported, and `decide --confirm` takes them. A store with
    uncommitted changes defers the whole pass (nothing is posted: the rows would be judged on text the commit does not hold).
    -> (status `done` | `deferred` | `dry-run`, report lines)."""
    lines = []
    waiting = waiting_count(home)
    if waiting:
        lines.append(f"{waiting} answered cards wait for your confirmation: `upkeep.py decide` lists them, `decide --confirm` applies, `decide --veto` asks again")
    plan = build_plan(home, roles, claude_dir, refs_dir, today)
    if dry_run:
        return "dry-run", [render_plan(plan)]
    if plan["problem"]:
        return "deferred", lines + [f"deferred (nothing written, no card posted): {plan['problem']}"]
    if plan["rows"]:
        try:
            texts = edit_stores(store_map(home, claude_dir), plan["rows"], canary().rules_pages(home)[0], home, today)
            counts = ", ".join(f"{k} {v}" for k, v in plan["counts"].items())
            msg = f"upkeep: apply {len(plan['rows'])} rows ({counts})"
            lines.append(f"applied {len(plan['rows'])} rows in one commit {commit_texts(home, texts, msg)}")
        except Refused as e:
            return "deferred", lines + [f"deferred (nothing written, no card posted): {e}"]
        plan = build_plan(home, roles, claude_dir, refs_dir, today)
    if plan["card"] or read_record(home):
        try:
            _post_cards(home, plan, today)
            held_back = plan["waiting"]
            lines.append(f"{len(plan['card']) - held_back} decision cards for the owner are on the board"
                         + (f", overdue reviews waiting: {held_back} (at most {REVIEW_CARDS} are asked at a time)" if held_back else ""))
        except Refused as e:
            lines.append(f"cards not posted: {e}")
    try:
        if not plan["problem"] and prune_rejected(home, plan["known"]):
            lines.append("rejections whose line changed or left were dropped")
        said = post_summary(home, today)
        lines += [said] if said else []
    except Refused as e:
        lines.append(f"rejection summary not posted: {e}")
    write_register(home, all_entries(home, claude_dir, refs_dir), today)
    return "done", lines or ["nothing to do"]


def at_rotation(home: Path, role: str, run: bool = True, claude_dir: "Path | None" = None, refs_dir: "Path | None" = None,
                today: "date | None" = None) -> str:
    """What a driver does at a managed rotation (all three drivers): one `check --rotation` (the totals join the history), a counter in
    `<home>/managed/upkeep-<role>.json`, and a read-only `plan`. It never applies, commits or posts (the memory keeper only suggests: the
    orchestrator reviews first): when suggestions wait, the line says how many and gives the review procedure (`plan`, `reject`, then
    `pass` after the checkpoint commit). `run` is kept for the drivers' call and changes nothing: no driver runs the pass.
    -> one line for the fresh window's start prompt; "" when the keeper could not run (never raises)."""
    today, claude_dir, refs_dir = today or date.today(), claude_dir or Path.home() / ".claude", refs_dir or HERE.parent / "references"
    try:
        if not home.is_dir():
            return ""
        cfg = load_config(home)[0]
        roles = (role,) if role in ROLES else ROLES
        res = run_check(home, roles, claude_dir, refs_dir, today, rotation=True)
        path = home / "managed" / f"upkeep-{role}.json"
        try:
            n = int(json.loads(path.read_text(encoding="utf-8")).get("since_pass", 0)) + 1
        except (OSError, ValueError, TypeError, AttributeError):
            n = 1
        trigger = [k for k in ("over-budget", "growth")
                   if any(f["kind"] == k and not str(f["store"]).endswith(":on-demand") for f in res["findings"])]
        why = (f"rotation {n} since the last review" if n >= cfg["pass_rotations"] else "") or (", ".join(trigger) + " reported" if trigger else "")
        text = f"Memory keeper at this rotation: {summary(res)}."
        plan = build_plan(home, roles, claude_dir, refs_dir, today)
        waits = len(plan["rows"]) + len(plan["card"])
        if waits:
            skill = HERE.parent.as_posix()
            text += (f" {waits} suggestions wait for your review ({len(plan['rows'])} edits, {len(plan['card'])} questions for the owner)"
                     + (f" ({why})" if why else "") + f": nothing was applied or posted. List them with python {skill}/scripts/upkeep.py plan --role {role}."
                     f" Reject what is wrong with `reject <row-id> --reason <why>`. Then, after your checkpoint commit, run python {skill}/scripts/upkeep.py pass --role {role}.")
            n = 0 if why else n
        _atomic(path, json.dumps({"since_pass": n, "at": today.isoformat()}) + "\n", "*" + NL)
        return one_line(text)
    except Exception:
        return ""


def cmd_pass(a, home: Path, today: date) -> int:
    status, lines = run_pass(home, (a.role,) if a.role else ROLES, Path(a.claude_dir), Path(a.engine_refs), today, a.dry_run)
    print("\n".join(f"upkeep pass: {ln}" for ln in lines) + f"\nupkeep pass: {status}")
    return 3 if status == "deferred" else 0


def cmd_merge_check(a, home: Path, today: date) -> int:
    """At land or merge: refuse a key clash (a key the base does not hold, minted with different text on both sides); flag the lessons whose
    tests or files the diff touches (advisory here; `--record` writes the flags the canary holds red until a review is recorded)."""
    claude_dir, refs_dir = Path(a.claude_dir), Path(a.engine_refs)
    try:
        clashes = key_clashes(home, a.base, claude_dir, refs_dir, today)
    except Refused as e:
        print(f"upkeep merge-check: {e}")
        return 2
    for f in clashes:
        print(f"upkeep merge-check: KEY CLASH {f['detail']}")
    flags, problem = flag_landing(home, a.base, a.head, claude_dir, refs_dir, today, a.record and not clashes)
    for h in flags:
        print(f"upkeep merge-check: lesson [{h['key']}] names {', '.join(h['files'])}, which this landing touches -> an independent review "
              f"(`upkeep.py review {h['key']} --by <who>`)" + ("; flag recorded" if a.record and not clashes else ""))
    if problem:
        print(f"upkeep merge-check: {problem}")
    for page, files in reread_pages(home, a.base, a.head):
        print(f"upkeep merge-check: re-read {page} (rests on {', '.join(files)})")
    if clashes:
        print(f"upkeep merge-check: REFUSED: {len(clashes)} key clash(es): give one side another key (or the same text), then land again")
        return 1
    print(f"upkeep merge-check: ok ({len(flags)} lesson flags)")
    return 0


# ------------------------------------------------------------------ migrate: key the rule lines a home holds without a key
STOPWORDS = frozenset("a an the of to in on for and or is are be by it its with from at as".split())
LEAD_RE = re.compile(r"^[-*]\s+\*\*(.+?)\*\*")
HEADING_RE = re.compile(r"^#{1,6}\s+(\S.*)$")
ISO_IN_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
SUB_BULLET_RE = re.compile(r"^\s*[-*]\s")
MIGRATE_ORIGIN = "migrate "
KEY_MAX = 48


def slug_words(text: str) -> list:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower().replace("'", "")) if w not in STOPWORDS]


def propose_key(heading: str, raw: str, taken: set) -> str:
    """A deterministic key: the first five significant words of the line's bold lead; with no lead, the heading's first two words and the line's
    first four. A clash with a held key (or one proposed earlier) is numbered -2, -3, ..."""
    lead = LEAD_RE.match(raw.strip())
    words = slug_words(lead.group(1))[:5] if lead else slug_words(heading)[:2] + slug_words(re.sub(r"^[-*]\s+", "", raw.strip()))[:4]
    key = ""
    for w in words:
        if len((key + "-" + w).strip("-")) > KEY_MAX:
            break
        key = (key + "-" + w).strip("-")
    if not KEY_RE.fullmatch(key) or len(key) < 3:
        key = ("rule-" + key).strip("-")
    out, n = key, 1
    while out in taken:
        n += 1
        out = f"{key}-{n}"
    return out


def rule_block_end(lines: list, i: int) -> int:
    """The index one past the bullet at lines[i] and its wrapped (indented) lines; a blank line, a fence or a nested bullet ends it."""
    j = i + 1
    while j < len(lines) and lines[j][:1] in (" ", "\t") and lines[j].strip() and not SUB_BULLET_RE.match(lines[j]) and not FENCE.match(lines[j]):
        j += 1
    return j


def key_item(lines: list, i: int, store: str, today: date, review: str, taken: set) -> tuple:
    """-> (item, why-not): the rule at lines[i] (with its wrapped lines) as `migrate` keys it: one standing entry, its wording untouched, the
    line's own date as `set`, the review date given. None and the reason when its text holds ` · ` (the field separator) or is empty. The
    key is not added to `taken`: the caller does that."""
    raw = lines[i:rule_block_end(lines, i)]
    text = " ".join([re.sub(r"^[-*]\s+", "", raw[0].strip())] + [x.strip() for x in raw[1:]]).strip()
    if " · " in text or not text:
        return None, "its text holds ` · ` (the field separator): key it by hand"
    heading = next((m.group(1) for ln in reversed(lines[:i]) if (m := HEADING_RE.match(ln))), "")
    key = propose_key(heading, raw[0], taken)
    dated = ISO_IN_RE.search(text)
    fields = {"tier": "standing", "scope": "global", "applies": "all", "set": f"{dated.group(1) if dated else today.isoformat()}, migrate",
              "review": review, "why": "in the text", "origin": f"{MIGRATE_ORIGIN}{Path(store).name} {today.isoformat()}"}
    new = render(key, text, fields)
    return {"store": store, "line": i + 1, "last": i + len(raw), "key": key, "tier": "standing", "class": None,
            "new": new, "raw": raw, "text": text, "fields": fields, "chars": len(new)}, ""


def reads_back(it: dict) -> bool:
    """The keyed line parses back to the same key and the same wording (else nothing is written)."""
    e = parse_entry(it["new"], it["store"], it["line"], "semantic")
    return e is not None and e.key == it["key"] and norm(e.text) == norm(it["text"])


def migrate_plan(home: Path, claude_dir: Path, refs_dir: Path, today: date, classes: "dict | None" = None) -> dict:
    """-> {items (one per unkeyed rule: store, line, last, key, tier, new, raw, chars), skipped, long, bad, review}. Reads only. The lines are the
    ones `check` calls `unkeyed`; an entry that would not parse back to the same wording is skipped, never written."""
    cfg, classes = load_config(home)[0], dict(classes or {})
    prot = protected_ids(cfg)
    review = date.fromordinal(today.toordinal() + cfg["review_days"]).isoformat()
    stores = store_map(home, claude_dir)
    taken = {e.key for e in all_entries(home, claude_dir, refs_dir)}
    items, skipped = [], []
    found = [f for f in run_check(home, ROLES, claude_dir, refs_dir, today)["findings"] if f["kind"] == "unkeyed" and editable(f["store"])]
    for f in sorted(found, key=lambda f: (f["store"], f["line"])):
        lines = read_store(stores[f["store"]]).text.splitlines()
        i = f["line"] - 1
        item, why = key_item(lines, i, f["store"], today, review, taken)
        if item is None:
            skipped.append({"where": f"{f['store']}:{f['line']}", "reason": why})
            continue
        taken.add(item["key"])
        items.append(item)
    bad = [f"no proposed key {k!r} to make a member of the protected class" for k in classes if k not in {x["key"] for x in items}]
    bad += [f"class {v!r} is not in the protected class ({', '.join(sorted(prot))})" for v in classes.values() if v not in prot]
    for it in items:
        if classes.get(it["key"]) in prot:                       # a member of the protected class is cardinal, by its class, with no review date
            it["fields"] = dict({k: v for k, v in it["fields"].items() if k != "review"}, tier="cardinal", **{"class": classes[it["key"]]})
            it.update({"tier": "cardinal", "class": classes[it["key"]], "new": render(it["key"], it["text"], it["fields"])})
            it["chars"] = len(it["new"])
        if not reads_back(it):
            bad.append(f"{it['store']}:{it['line']} would not read back as the same rule: nothing is written")
    return {"items": items, "skipped": skipped, "long": [(x["key"], x["chars"]) for x in items if x["chars"] > cfg["line_chars"]], "bad": bad,
            "review": review, "line_chars": cfg["line_chars"]}


def render_migration(mp: dict, today: date) -> str:
    out = [f"upkeep migrate {today}: {len(mp['items'])} unkeyed rules -> keyed entries (standing, review {mp['review']}). Nothing is dropped or reworded"]
    for it in mp["items"]:
        out.append(f"  {it['store']}:{it['line']}-{it['last']}  [{it['key']}]  {it['tier']}" + (f" (class {it['class']})" if it["class"] else "")
                   + f"  {re.sub(r'[*]+', '', it['text'])[:60]}")
    out += [f"  not migrated: {s['where']}: {s['reason']}" for s in mp["skipped"]]
    if mp["long"]:
        out.append(f"  longer than {mp['line_chars']} characters once keyed (for information: no check reports a long rules-page line): "
                   + ", ".join(f"{k} ({n})" for k, n in mp["long"]))
    return "\n".join(out + [f"  refused: {b}" for b in mp["bad"]])


def migrate_texts(stores: dict, mp: dict) -> dict:
    """-> {path: new text}: each unkeyed rule's lines replaced by its one keyed line, bottom-up per store; refuses a stale proposal."""
    texts, by_store = {}, {}
    for it in mp["items"]:
        by_store.setdefault(it["store"], []).append(it)
    for label, its in by_store.items():
        s = stores.get(label)
        if s is None or not editable(label):
            raise Refused(f"{label} is not a store migrate may write")
        raw = s.path.read_bytes().decode("utf-8")
        nl = "\r\n" if "\r\n" in raw else "\n"
        lines = raw.split(nl)
        for it in sorted(its, key=lambda x: -x["line"]):
            if lines[it["line"] - 1:it["last"]] != it["raw"]:
                raise Refused(f"{label}:{it['line']} is not what the proposal read: run migrate again")
            lines[it["line"] - 1:it["last"]] = [it["new"]]
        texts[s.path] = nl.join(lines)
    return texts


def migration_row(home: Path, claude_dir: Path, refs_dir: Path) -> "dict | None":
    """The ONE review row for every entry a migration keyed (origin `migrate ...`); report-only (`seen`), so the owner sees the whole set once."""
    ents = [e for e in all_entries(home, claude_dir, refs_dir) if e.kind == "semantic" and e.f.get("origin", "").startswith(MIGRATE_ORIGIN)]
    if not ents:
        return None
    ents.sort(key=lambda e: (e.store, e.line))
    listed = ", ".join(f"{e.key} ({e.tier})" for e in ents)
    return {"kind": "migration", "store": ents[0].store, "line": ents[0].line, "key": None, "ref": f"{len(ents)} rules keyed", "answers": [], "by": None,
            "detail": f"{len(ents)} rules that had no key were keyed: {listed}. Each is a standing entry (a cardinal one names its class) with its "
                      f"own wording, date and reason."}


def cmd_migrate(a, home: Path, today: date) -> int:
    claude_dir, refs_dir = Path(a.claude_dir), Path(a.engine_refs)
    classes = dict(spec.partition("=")[::2] for spec in (a.cls or []))
    mp = migrate_plan(home, claude_dir, refs_dir, today, classes)
    print(render_migration(mp, today))
    if mp["bad"]:
        print("REFUSED (nothing written)")
        return 2
    if a.apply and mp["items"]:
        try:
            texts = migrate_texts(store_map(home, claude_dir), mp)
            sha = commit_texts(home, texts, f"upkeep: migrate {len(mp['items'])} rules to keyed entries (standing, review {mp['review']})")
        except Refused as e:
            print(f"REFUSED (nothing written): {e}")
            return 2
        write_register(home, all_entries(home, claude_dir, refs_dir), today)
        print(f"OK keyed {len(mp['items'])} rules in one commit {sha}")
    elif not a.apply:
        print("migrate: nothing written (pass --apply)")
    row = migration_row(home, claude_dir, refs_dir)
    if a.card and row:
        plan = build_plan(home, ROLES, claude_dir, refs_dir, today)
        plan["card"].append(dict(row, row=len(plan["card"]) + 1))
        return post_card(home, plan, today)
    if row:
        title, body, options, _ = row_card(row, load_config(home)[0])
        print(f"review card (not posted: `migrate --card` posts it): {title} | {body} | options: {', '.join(options)}")
    return 0


# ------------------------------------------------------------------ command line
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="upkeep.py", description=__doc__.split("\n")[0])
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", help="the home directory (default: found from the current directory)")
    common.add_argument("--today", help="the date to judge by, YYYY-MM-DD (default: today)")
    common.add_argument("--claude-dir", default=str(Path.home() / ".claude"), help="the harness's user directory (read only)")
    common.add_argument("--engine-refs", default=str(HERE.parent / "references"), help="the engine's references directory")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", parents=[common])
    c.add_argument("--role", choices=ROLES)
    c.add_argument("--json", action="store_true")
    c.add_argument("--rotation", action="store_true", help="also append the role totals to upkeep/history.jsonl")
    sub.add_parser("register", parents=[common])
    pl = sub.add_parser("plan", parents=[common])
    pl.add_argument("--role", choices=ROLES)
    pl.add_argument("--json", action="store_true")
    pl.add_argument("--card", action="store_true", help="post one decision card per owner row on the home's board")
    ap_ = sub.add_parser("apply", parents=[common])
    ap_.add_argument("--role", choices=ROLES)
    ap_.add_argument("--dry-run", action="store_true", dest="dry_run")
    v = sub.add_parser("verify", parents=[common])
    v.add_argument("before")
    v.add_argument("after")
    v.add_argument("--removals", help="JSON: the plan's rows (or a list of {key, reason}) that explain every key the draft drops")
    dc = sub.add_parser("decide", parents=[common])
    dc.add_argument("--confirm", nargs="+", metavar="CARD-ID", help="apply the named answers (`all`: every one not flagged owed or fresh)")
    dc.add_argument("--veto", metavar="CARD-ID", help="apply nothing for this card: close it with --reason and post the row again")
    dc.add_argument("--reason", help="why a card is vetoed (the owner reads it)")
    rj = sub.add_parser("reject", parents=[common])
    rj.add_argument("row_id", metavar="ROW-ID", help="the row id `plan` prints")
    rj.add_argument("--reason", help="why the suggestion is wrong (the owner reads it)")
    rj.add_argument("--role", choices=ROLES)
    d = sub.add_parser("directives", parents=[common])
    d.add_argument("--role", choices=ROLES, required=True)
    d.add_argument("--json", action="store_true")
    ps = sub.add_parser("pass", parents=[common])
    ps.add_argument("--role", choices=ROLES)
    ps.add_argument("--dry-run", action="store_true", dest="dry_run")
    mc = sub.add_parser("merge-check", parents=[common])
    mc.add_argument("--base", required=True, help="the branch or commit the landing merges into")
    mc.add_argument("--head", default="HEAD")
    mc.add_argument("--record", action="store_true", help="write the lesson flags (the canary is red until each has a review)")
    mg = sub.add_parser("migrate", parents=[common])
    mg.add_argument("--apply", action="store_true", help="write the keyed lines as one commit (default: print the proposal)")
    mg.add_argument("--card", action="store_true", help="post the one review card for every migrated entry")
    mg.add_argument("--class", dest="cls", action="append", metavar="KEY=ID", help="make the proposed KEY a member of protected class ID (cardinal)")
    rv = sub.add_parser("review", parents=[common])
    rv.add_argument("key")
    rv.add_argument("--by", required=True)
    a = sub.add_parser("add", parents=[common])
    for name in ("key", "text", "tier", "scope", "applies", "why", "origin"):
        a.add_argument(f"--{name}", required=True)
    a.add_argument("--end")
    a.add_argument("--who", default="orchestrator")
    a.add_argument("--set-date", dest="set_date")
    a.add_argument("--review")
    a.add_argument("--by")
    a.add_argument("--class", dest="cls")
    a.add_argument("--enforced-by", dest="enforced_by")
    a.add_argument("--store", help="the file to write (default: RESUME.md for a directive, else the core rules page)")
    a.add_argument("--new-key", action="store_true", help="accept a key that is near an existing one")
    return ap


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    a = build_parser().parse_args(argv)
    home = Path(a.home) if a.home else resolve_home(Path.cwd())
    today = _iso(a.today) if a.today else date.today()
    if not home.is_dir() or today is None:
        print(f"upkeep: {'no home directory at ' + str(home) if not home.is_dir() else 'bad --today'}", file=sys.stderr)
        return 2
    if a.cmd == "add":
        return cmd_add(a, home)
    if a.cmd == "register":
        p = write_register(home, all_entries(home, Path(a.claude_dir), Path(a.engine_refs)), today)
        print(f"OK wrote {p}")
        return 0
    if a.cmd == "plan":
        plan = build_plan(home, (a.role,) if a.role else ROLES, Path(a.claude_dir), Path(a.engine_refs), today)
        print(json.dumps(plan, indent=1) if a.json else render_plan(plan))
        return post_card(home, plan, today) if a.card and plan["card"] else 0
    if a.cmd == "apply":
        return cmd_apply(a, home, today)
    if a.cmd == "decide":
        return cmd_decide(a, home, today)
    if a.cmd == "reject":
        return cmd_reject(a, home, today)
    if a.cmd == "directives":
        dirs = live_directives(home, a.role, Path(a.claude_dir), today)
        if a.json:
            print(json.dumps([{"key": e.key, "text": e.text, "end": e.f.get("end", ""), "scope": e.scope, "where": e.where()} for e in dirs], indent=1))
        else:
            print(NL.join(f"- {directive_text(e)}" for e in dirs) if dirs else f"no live directive applies to {a.role}")
        return 0
    if a.cmd == "pass":
        return cmd_pass(a, home, today)
    if a.cmd == "merge-check":
        return cmd_merge_check(a, home, today)
    if a.cmd == "migrate":
        return cmd_migrate(a, home, today)
    if a.cmd == "review":
        ok, said = review_lesson(home, a.key, a.by, today)
        print(f"upkeep review: {said}")
        return 0 if ok else 2
    if a.cmd == "verify":
        why = verify(Path(a.before), Path(a.after), a.removals, protected_ids(load_config(home)[0]))
        print(("REFUSED: the draft loses what it may not:\n  " + "\n  ".join(why)) if why else "OK the draft keeps every key it must")
        return 1 if why else 0
    res = run_check(home, (a.role,) if a.role else ROLES, Path(a.claude_dir), Path(a.engine_refs), today, a.rotation)
    if a.json:
        print(json.dumps(res, indent=1))
    else:
        print(summary(res))
        for f in res["findings"]:
            print(f"[{f['kind']}/{f['action']}] {f['detail']}")
        for r_, n_ in res["roles"].items():
            print(f"{r_}: start-up {n_}, on-demand {res['ondemand'].get(r_, 0)}")
    return 1 if res["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
