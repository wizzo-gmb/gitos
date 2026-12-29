"""Restore working state after a compaction or a `/clear`, and back-stop a missed resolution.

Two hooks in one file, one entry: `SessionStart` matched on `compact|clear|resume` restores, and `Stop`
asks when a work-order has landed unresolved or an implementer's notes wait for adjudication (a BLOCKING ask: it re-opens the
turn, at most once per operator message), and queues the ADVISORY findings (RESUME behind the ledger or its stamp off the clock,
a reapable worktree, the memory keeper's clause, the seam line, the delegate and capacity lines) in a per-session temp file; the
`UserPromptSubmit` entry hands them to the model once, at the operator's next message, so a finished reply stays the last message
the operator sees (WO-236; see `stop_output`). A sprint session has no operator message to carry a deferred line, so it keeps
every finding as a blocking ask. The text below describes the restore half.

A sprint session (GITOS_SPRINT=1) keeps its state in `<home>/sprint/STATE.md` and never writes RESUME.md: its restore also
prints STATE.md, its rotation line says to checkpoint there, its `Stop` entry never calls RESUME behind and prints nothing
once `<home>/sprint/STOP` or `ROTATE` exists. A named sprint (the driver also sets GITOS_SPRINT_ID) keeps all of these under
`<home>/sprint/<id>/` of the main checkout (GITOS_SPRINT_HOME; the session itself runs in its own worktree) instead. The client documents that a `Stop` hook which prints nothing and exits 0 lets the
turn end, and that `hookSpecificOutput.additionalContext` from a `Stop` hook continues the conversation
(https://code.claude.com/docs/en/hooks, Stop).

A managed window (the driver sets GITOS_MANAGED_ROLE and GITOS_MANAGED_PID; `gitos-orchestrator.py`, `gitos-assessor.py`) is an interactive session the operator
works in: once it has compacted twice and its context reaches ROTATE_PERCENT of the window (WO-215), or at its third compaction whatever the size, the `Stop` hook marks a rotation pending
(`<home>/managed/ROTATE-PENDING-<role>`), and at every turn end while it is pending and nothing holds it (`RotationGate.holding`: the operator's typed `hold rotation`, running agents or workflows, uncommitted builder work) the hook asks for a notice line, the resume checkpoint and `<home>/managed/ROTATE-<role>`; the
driver then closes the idle session and starts a fresh one. That check runs before the `Stop` hook's orchestrator-marker gate. While a rotation is due, every turn end of a managed or plain window also shows the operator one status line (`status_line`, the `Stop` output's `systemMessage`).
Its restore prints the role's own resume file (`MANAGED_RESUME`), never another role's.
The driver also sets GITOS_MANAGED_MODE (`side` or `assessment` for the assessor): in a side-assessor window every start, compaction and
clear also prints the open asks of `managed/side-asks.jsonl` (`side_ask.py`) and points at `assessments/RESUME.md`. Every start, compaction and
clear of every gitos window prints the canary's family line (`canary.family_line`, read only, never minted here), so each role keeps the
session-name prefix after a compaction or a `/clear`.

QUIET MODE (managed windows only). The flag file `<home>/managed/QUIET-<role>` (set and cleared with `compact_restore.py quiet ROLE on|off`)
makes every reply of that window its role marker line and nothing else (`[gitos \u00b7 <role> \u00b7 <focus> \u00b7 quiet]`). The
`UserPromptSubmit` entry clears the flag when the operator types to THAT window (the one whose GITOS_MANAGED_ROLE matches), sets it when
the prompt is exactly `quiet`, and leaves it alone for the driver's own start and resume prompts; the directive is injected on every prompt
that leaves it set and in the post-compaction restore, so the flag (a file, not the conversation) survives compaction and rotation.

See references/orchestrator/checkpoint.md, *Rotation triggers*. Compaction summarizes the conversation
and everything a hook added earlier, so the state the engine depends on (the live resume, the
standing rules, the role marker, this repo's federation presence) is lost exactly when a long
window needs it. The client documents that a `SessionStart` hook whose matcher is the `compact`
source runs after compaction and that its plain stdout is added to the compacted context. This
is that hook. It runs at EVERY compaction, not once, because what a hook added earlier is itself
summarized away.

OWNER ACTIONS. On all three sources the output names the owner actions open on the board for this home (a note, an unpark...;
`canary.open_owner_actions`), because only a fresh window's first action reads them otherwise. A `resume` keeps its
conversation, so it prints that one line and nothing else: no marker, RESUME or live facts, and no count.

WHAT IT NEVER DOES. It does not trigger compaction. It counts the compactions a session has had (the times IT ran for it); the
`Stop` entry reads the context size from the end of the transcript the payload names (`transcript_context`), and after the second
compaction, at ROTATE_PERCENT of the window, or at the third compaction outside a sprint, tells the window to rotate (`context_backstop`, `plain_notice`).
A plain window's size comes from `plain_window`; when it cannot be known no percentage is given.

ALWAYS EXITS 0 AND FAILS SILENT. Output is plain stdout and nothing else. No home, a malformed
payload, an unreadable file or a crash all print nothing, and the session proceeds. The entry is
registered without `onFailure: "block"`.

CAPPED. The client caps a hook's plain stdout at 10,000 characters and replaces anything over
that with a file path and a short preview, which would defeat the purpose. The total is held
under OUTPUT_CAP, and the live resume is the one part made to fit: without its HTML comments, and then in whole
items, the most important first, naming every item it leaves out (`resume_section`).

DEFEATABLE BY CONFIGURATION. `disableAllHooks` in any settings file, and `allowManagedHooksOnly`
in a managed organization, switch hooks off. Claude Code only: a Codex session never runs this.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime

EVENT = "SessionStart"
STOP_EVENT = "Stop"
# A matcher of plain names is a list of exact strings, so this fires on exactly these four sources. `startup` prints only the quiet
# directive of a managed window whose flag is set (`startup_output`); every other window prints nothing on it.
MATCHER = "compact|clear|resume|startup"
SOURCES = ("compact", "clear", "resume")
START_SOURCE = "startup"
OLD_MATCHERS = ("compact", "compact|clear", "compact|clear|resume")    # earlier registrations of this hook, widened in place by `_widen_matcher`
OWNER_ACTION_CAP = 5
HOOK_MATCHERS = {EVENT: MATCHER}
STOP_MATCHERS = {STOP_EVENT: None}
# The client truncates plain stdout over 10,000 characters; stay well under it.
OUTPUT_CAP = 9000
RESUME_FILENAME = "RESUME.md"
STANDING_RULES_REL = Path("brain") / "wiki" / "concepts" / "standing-rules.md"
COUNT_PREFIX = "gitos-compact-count-"
STOP_PREFIX = "gitos-stop-seen-"
PENDING_PREFIX = "gitos-stop-pending-"
REOPENED_PREFIX = "gitos-stop-reopened-"
OPEN_WO_CAP = 10
WORKTREE_CAP = 8
ROTATE_AT = 2
ROTATE_DUE_AT = 3                           # compactions at which a managed or plain window is due to rotate whatever its size (never a sprint)
ROTATE_PERCENT = 75                         # after ROTATE_AT compactions, the share of the window at which the window rotates (WO-215)
DEFAULT_WINDOW = 400_000                    # a managed or sprint window when nothing gives one (a plain window has no guess: `plain_window`)
HARNESS_WINDOW_ENV = "CLAUDE_CODE_AUTO_COMPACT_WINDOW"   # the client's documented auto-compact window variable (a hook inherits the parent environment)
SETTINGS_REL = "upkeep.json"                # the home config file whose `rotation.window_tokens` gives the window
SEAM_RE = re.compile(r"\b(WO-\d+)\b[^\n]{0,120}(?<!not )(?<!nothing )\bresolved\b|(?<!not )(?<!nothing )\bresolved\b[^\n]{0,120}\b(WO-\d+)\b", re.IGNORECASE)
SPRINT_ENV = "GITOS_SPRINT"     # set to 1 by the sprint driver for the session it starts (references/sprint.md)
STATE_REL = Path("sprint") / "STATE.md"     # a sprint's own state, in place of RESUME.md (references/orchestrator/sprint.md)
SPRINT_SIGNALS = ("STOP", "ROTATE")         # the files under <home>/sprint/ that mean the session is ending
SPRINT_ID_ENV = "GITOS_SPRINT_ID"           # set by the driver for a named sprint's session: `[a-z0-9-]{1,32}`
SPRINT_PID_ENV = "GITOS_SPRINT_PID"         # the sprint driver's pid (named or exclusive), set in every sprint session
SPRINT_ORDERS_ENV = "GITOS_SPRINT_ORDERS"   # the sprint's orders, `WO-NNN,WO-NNN`: the only orders its `Stop` hook asks about
PARSE_TRIES = 5                             # attempts at a shared JSON file that does not parse yet (another process is writing it)
DENIED_TRIES = 10                           # attempts at a shared file another process holds open (a Windows sharing violation)
ANCESTOR_CAP = 8                            # most levels a hook walks up from itself to find its session's root (hook, shell, client, a node host)
SPRINT_ID_RE = re.compile(r"[a-z0-9-]{1,32}")
SPRINT_RESERVED_IDS = ("claims", "archive", "stop", "rotate", "busy", "exclusive")  # names under <home>/sprint/ that are not a sprint (the signal files fold to these on a case-insensitive disk)
SPRINT_HOME_ENV = "GITOS_SPRINT_HOME"       # a named sprint's session: the main checkout's home, where `sprint/<id>/` lives
SPRINT_WORKTREE_ENV = "GITOS_SPRINT_WORKTREE"   # a named sprint's session: its own worktree (the one place a linked worktree speaks)
MANAGED_ROLE_ENV = "GITOS_MANAGED_ROLE"     # set by a managed driver for the interactive session it starts: which role the window is
MANAGED_PID_ENV = "GITOS_MANAGED_PID"       # that driver's pid: a hook whose driver is gone asks for no rotation
MANAGED_MODE_ENV = "GITOS_MANAGED_MODE"     # the assessor driver's mode for its session: `side` (a ruling window beside sprints) or `assessment`
DELEGATE_ENV = "GITOS_DELEGATE"             # the managed orchestrator driver's `delegate` row value (`sprint`): the repo sends builds to named sprints
SIDE_MODE = "side"
ASK_CAP = 8                                  # open asks a side-assessor restore names
MANAGED_DIR = "managed"                     # `<home>/managed/`: the managed drivers' lock, rotation and (later) quiet files
NOTES_SAVED = "NOTES-orchestrator"          # there, the notes of the last recorded read-back. Not the READBACK record: a driver removes that one at each launch
NOTE_SHOWN = 160                            # characters of a gone note that the read-back quotes
MANAGED_RESUME = {"orchestrator": RESUME_FILENAME, "assessor": "assessments/RESUME.md"}     # role -> its resume file, relative to the home
MANAGED_ASK_MAX = 3                         # times a sprint session is asked to rotate before the hook stops. A managed window is asked at every turn end that nothing holds and its count only climbs; from this count the ask calls itself the last one and the board stops showing an unmarked rotation as pending
WINDOW_ENV = "GITOS_WINDOW_TOKENS"          # the auto-compact window, in tokens, the driver launched a managed or sprint session with: the first yardstick of the window
STARTED_ENV = "GITOS_STARTED_PAIR"           # `<model> <effort>[ ultracode]` a managed driver started its session with: what a change made in the session is told against
COMPACT_MARGIN = 33_000                      # an automatic compaction runs about this far under the compaction window (WO-204 probe)
BACKSTOP_PERCENT = 110                      # a session whose context passes this share of its window is rotated whether or not it compacted (WO-204)
ROTATE_WHY_CONTEXT = "context past budget"  # the reason a rotation marked by the context backstop carries in its pending record
READ_BACK_MAX_AGE_S = 3600.0                # a read-back older than this when the rotation signal is written does not count (WO-261)
CONTEXT_TAIL_BYTES = (1 << 20, 8 << 20)     # how much of a transcript's end is read for the last request's usage (the second try only when the first held none)
PROMPT_EVENT = "UserPromptSubmit"
PROMPT_MATCHERS = {PROMPT_EVENT: None}
DRIVER_PROMPT = "/gitos resume, managed "   # how every prompt a managed driver sends begins: it is not the operator typing
ROTATE_WORD = "rotate now"                  # the operator's prompt, exactly this (case and a final . or ! aside), marks the window's rotation pending
ROTATE_WHY_NOW = "rotate now"               # the reason a rotation asked for by the operator (typed, or the board) carries in its pending record
ROTATE_WHY_ASKED = "operator asked to rotate, then held"   # the reason of one only `rotate now` had asked for, after `hold rotation` withdrew it
HOLD_WORD = "hold rotation"                 # the operator's prompt, exactly this (case and a final . or ! aside), puts the rotation off (`rotation_gate.HOLD_S`)
HOLD_PREFIX = "gitos-rotation-hold-"        # a plain window's hold record, a per-user temp file (a managed window's is `<home>/managed/HOLD-<role>`)
QUIET_WORD = "quiet"                        # the operator's prompt, exactly this (case and a final . or ! aside), sets the window's quiet flag
# The engine's detection order (model_optimization.HOMES).
HOMES = (".gitos", "outputs/debug", ".pipeline", "docs/agents")


def find_home(cwd):
    """The gitos home for a working directory, walking up to the repo root. -> Path or None.

    Checks each directory from `cwd` upward in the engine's home order, and stops after the
    first directory holding a `.git` entry (the repo root). Nothing found means no output.
    """
    if not isinstance(cwd, str) or not cwd:
        return None
    here = Path(cwd).resolve()
    if not here.is_dir():
        return None
    for directory in (here, *here.parents):
        for rel in HOMES:
            candidate = directory / rel
            if candidate.is_dir():
                return candidate
        if (directory / ".git").exists():
            return None
    return None


def count_path(root, session_id):
    """Per-user temp file counting compactions for one session in one repo.

    Outside the repo on purpose, keyed by a digest like the dispatch receipt: it is session
    state, not repo content, and a clone must never arrive holding it.
    """
    key = f"{Path(root).resolve()}|{session_id}"
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return Path(tempfile.gettempdir()) / f"{COUNT_PREFIX}{digest[:16]}.txt"


def bump_count(root, session_id):
    """Record one more compaction for this session. -> the new count (1 on any failure)."""
    path = count_path(root, session_id)
    try:
        current = int(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        current = 0
    try:
        path.write_text(str(current + 1), encoding="utf-8")
    except OSError:
        pass
    return current + 1


def compactions(root, session_id):
    """The compactions this session has had so far (0 when unknown)."""
    try:
        return int(count_path(root, session_id).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return 0


def count_root(payload, root=None):
    """The root a session's compaction count is kept under: in a plain window the project's (`project_home`), as its hold record,
    else `root` (the call's folder)."""
    if not managed_role() and not in_sprint():
        with contextlib.suppress(OSError, ValueError):
            found = project_home(payload)
            if found is not None:
                return found[1]
    return root


def _tokens(text):
    """`400000`, `400k` or `1m` as a token count, else 0."""
    m = re.fullmatch(r"(\d+)([km]?)", str(text).strip().lower())
    return int(m.group(1)) * {"": 1, "k": 1000, "m": 1_000_000}[m.group(2)] if m else 0


def window_tokens(home):
    """-> (the compaction window in tokens, where it came from): the driver's GITOS_WINDOW_TOKENS, the client's own
    CLAUDE_CODE_AUTO_COMPACT_WINDOW (a hook inherits the client's environment), the home's `rotation.window_tokens`, else DEFAULT_WINDOW."""
    for name in (WINDOW_ENV, HARNESS_WINDOW_ENV):
        if _tokens(os.environ.get(name, "")):
            return _tokens(os.environ[name]), name
    section = _file_json(Path(home) / SETTINGS_REL).get("rotation")
    n = _tokens(section.get("window_tokens", "")) if isinstance(section, dict) else 0
    return (n, f"{SETTINGS_REL} rotation.window_tokens") if n else (DEFAULT_WINDOW, "the default")


def plain_model(name):
    """A model id as `modelSettings` keys it: without a `[1m]` suffix, a provider prefix, a date or a version tail."""
    n = re.sub(r"\[[^\]]*\]$", "", str(name).strip().lower())
    return re.sub(r"[-@]\d{8}|-v\d+(?::\d+)?$", "", re.sub(r"^.*anthropic\.", "", n))


def transcript_model(path):
    """The model of the newest assistant row in the transcript's end (for a client whose `Stop` payload names none), else ""."""
    try:
        with open(path, "rb") as fh:
            fh.seek(max(0, os.path.getsize(path) - CONTEXT_TAIL_BYTES[0]))
            lines = fh.read().splitlines()
    except (OSError, TypeError, ValueError):
        return ""
    for raw in reversed(lines):
        if b'"model"' not in raw:
            continue
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("type") == "assistant" and not row.get("isSidechain") and isinstance(row.get("message"), dict):
            model = row["message"].get("model")
            if isinstance(model, str) and model and not model.startswith("<"):
                return model
    return ""


def saved_window(model):
    """The `autoCompactWindow` the client saved for `model` in its settings folder (`CLAUDE_CONFIG_DIR`, else `~/.claude`): the model's
    `modelSettings` entry, else the top-level key. 0 for `auto`, nothing saved or an unreadable file."""
    try:
        rec = _file_json(Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "settings.json")
    except (OSError, RuntimeError):
        return 0
    entries = rec.get("modelSettings")
    for key, entry in (entries.items() if model and isinstance(entries, dict) else ()):
        if plain_model(key) == plain_model(model) and isinstance(entry, dict) and "autoCompactWindow" in entry:
            return _tokens(entry["autoCompactWindow"])
    return _tokens(rec.get("autoCompactWindow"))


def plain_window(home, payload):
    """-> (the compaction window of a plain window in tokens, where it came from), (0, "") when it cannot be known: `window_tokens`
    without its default, else the client's saved setting for the running model; an automatic compaction above that shows a larger
    window, and nothing saved leaves the last automatic compaction. Never above the model's window when the payload names it."""
    path = payload.get("transcript_path")
    path = path if isinstance(path, str) else ""
    window, source = window_tokens(home)
    if source == "the default":
        model = payload.get("model")
        window = saved_window(model if isinstance(model, str) and model else transcript_model(path))
        source = "the saved autoCompactWindow" if window else ""
    pre = last_auto_compaction(path)[0]
    if pre > window:
        window, source = pre + COMPACT_MARGIN, "the last automatic compaction"
    cw = payload.get("context_window")
    size = cw.get("context_window_size") if isinstance(cw, dict) else None
    if isinstance(size, int) and 0 < size < window:
        window = size                                  # the client caps a saved window at the model's
    return window, source


def plain_measure(payload, home, root):
    """What a plain window's rotation is judged on -> (compactions, context tokens or None, window or 0, its source, due). Nothing is
    read before ROTATE_AT compactions; due at ROTATE_PERCENT of a known window after that, and from ROTATE_DUE_AT compactions on."""
    session = payload.get("session_id")
    count = compactions(count_root(payload, root), session if isinstance(session, str) else "")
    if count < ROTATE_AT:
        return count, None, 0, "", False
    path = payload.get("transcript_path")
    tokens = transcript_context(path) if isinstance(path, str) and path else None
    window, source = plain_window(home, payload)
    over = bool(window) and tokens is not None and tokens * 100 >= window * ROTATE_PERCENT
    return count, tokens, window, source, over or count >= ROTATE_DUE_AT


def size_text(tokens, window, source):
    """How full a plain window is, in words; no percentage, and said as unknown when it is."""
    if tokens is None:
        return "context size unreadable"
    return f"context {tokens} of {window} tokens ({source})" if window else f"context {tokens} tokens, window size unknown"


def _git(root, *args):
    """-> stdout text, or None when git is absent, fails or times out."""
    try:
        cp = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return cp.stdout if cp.returncode == 0 else None


def is_linked_worktree(root):
    """True when `root` is a linked git worktree (its git dir differs from the common one)."""
    out = _git(root, "rev-parse", "--absolute-git-dir", "--git-common-dir")
    lines = out.splitlines() if out else []
    if len(lines) < 2:
        return False
    try:
        git_dir = Path(lines[0]).resolve()
        common = Path(lines[1])
        common = (common if common.is_absolute() else Path(root) / common).resolve()
    except OSError:
        return False
    return git_dir != common


_ROTATION = None


def rotation():
    """The sibling rotation_gate.py loaded by path (the signal, the deferral, the inventory), or None."""
    global _ROTATION
    if _ROTATION is None:
        _ROTATION = _sibling("rotation_gate")
    return _ROTATION


def _canary():
    """The sibling canary.py loaded by path, or None. Shared logic lives there, not here."""
    path = Path(__file__).resolve().parent / "canary.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location("_gitos_restore_canary", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module
    except Exception:
        return None


def _upkeep():
    """The sibling upkeep.py loaded by path, or None: the memory keeper's read-only fast path runs at the Stop hook."""
    path = Path(__file__).resolve().parent / "upkeep.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location("_gitos_restore_upkeep", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module
    except Exception:
        return None


def upkeep_stop_item(home, sprint):
    """-> (state key, one clause) when the memory keeper's `check` finds something the session can act on, else None. Read only and under a
    second (WO-203): a pass that commits or posts cards is never run from here; the clause points at `upkeep.py check`/`pass`."""
    up = _upkeep()
    if up is None:
        return None
    role = "sprint" if sprint else managed_role() if managed_role() in up.ROLES else "orchestrator"
    return up.stop_item(Path(home), role)


def _worktree_lines(root, home):
    """The live-facts lines for worktrees and lingering branches, classed by worktree.py (through
    the canary, which owns the shared classification). -> list of lines, [] when there is nothing
    to say, or None when the classification is unavailable (the caller falls back to a bare list).
    """
    canary = _canary()
    if canary is None:
        return None
    try:
        mod, inv = canary.worktree_inventory(home)
    except Exception:
        return None
    if inv is None:
        return None
    items = inv["items"]
    with_tree = [i for i in items if i["path"]]
    branch_only = [i for i in items if not i["path"]]
    out = []
    if with_tree:
        shown = ", ".join(f"{Path(i['path']).name} [{i['branch']}] {i['class']}"
                          for i in with_tree[:WORKTREE_CAP])
        more = len(with_tree) - WORKTREE_CAP
        out.append(f"Worktrees: {shown}{f' (+{more} more)' if more > 0 else ''}.")
    if branch_only:
        parts = []
        for cls in ("reapable", "abandoned"):
            names = [i["name"] for i in branch_only if i["class"] == cls]
            if names:
                parts.append(f"{cls} {', '.join(names[:WORKTREE_CAP])}"
                             f"{f' (+{len(names) - WORKTREE_CAP} more)' if len(names) > WORKTREE_CAP else ''}")
        if parts:
            out.append("Branches with no worktree: " + "; ".join(parts) + ".")
    return out


def owner_action_line(home):
    """One line naming this home's open owner actions, or None when there are none (or they cannot be read)."""
    canary = _canary()
    if canary is None:
        return None
    try:
        acts = canary.open_owner_actions(home)
    except Exception:
        return None
    if not acts:
        return None
    shown = ", ".join(f"WO-{a['order']} {a['kind']}" for a in acts[:OWNER_ACTION_CAP])
    more = len(acts) - OWNER_ACTION_CAP
    tab = f" --tab {acts[0]['tab']}" if acts[0]["tab"] else ""
    return (f"owner board: {len(acts)} open owner action(s) ({shown}{f', +{more} more' if more > 0 else ''}) - "
            f"run board.py actions{tab}, apply, action-done")


def board_wait(home):
    """WO-241: the owner's answers this home has not yet acted on. -> (key, count text, how to clear) or None when there are none or the
    board cannot be read (a check that cannot look says nothing). Cards: a valid answer, not closed (`canary.answered_open_cards`, the
    board's own read-only `summary`, never a locking read). Actions: `canary.open_owner_actions`. The key carries the ids, so a newly
    answered card is a new state."""
    canary = _canary()
    if canary is None or not hasattr(canary, "answered_open_cards"):
        return None
    try:
        cards = canary.answered_open_cards(home)
        acts = canary.open_owner_actions(home)
        route, _why = canary.board_route(home)
    except Exception:
        return None
    if not cards and not acts:
        return None
    tab = f" --tab {route['tab']}" if route else ""
    how = []
    if cards:
        how.append(f"answered: {', '.join(cards[:OWNER_ACTION_CAP])}{f' +{len(cards) - OWNER_ACTION_CAP} more' if len(cards) > OWNER_ACTION_CAP else ''}"
                   f" (act on each, then `board.py close ID OUTCOME{tab}`)")
    if acts:
        how.append(f"actions: {', '.join(a['id'] for a in acts[:OWNER_ACTION_CAP])}{f' +{len(acts) - OWNER_ACTION_CAP} more' if len(acts) > OWNER_ACTION_CAP else ''}"
                   f" (`board.py actions{tab}`, apply, then `board.py action-done ID{tab}`)")
    key = "board:" + ",".join(cards) + "|" + ",".join(a["id"] for a in acts)
    return key, f"board: {len(cards)} answered card(s) still open, {len(acts)} open owner action(s)", "; ".join(how)


def board_wait_line(home):
    """The one line `UserPromptSubmit` carries while `board_wait` has anything, or None."""
    w = board_wait(home)
    return None if w is None else f"gitos compact_restore: {w[1]} - {w[2]}. If you are the orchestrator, act on it now. Any other role ignores this."


def live_facts(root, home):
    """Current branch, worktrees and open work-orders, read now. -> a list of lines.

    Read fresh at hook time because they are exactly what the RESUME text may have outlived.
    A git failure is stated and the rest carries on.
    """
    lines = []
    branch = _git(root, "branch", "--show-current")
    if branch is None:
        lines.append("Live facts: git could not be read, so the branch and worktrees are unknown.")
    else:
        branch = branch.strip()
        if not branch:
            head = (_git(root, "rev-parse", "--short", "HEAD") or "").strip()
            branch = f"(detached HEAD{' at ' + head if head else ''})"
        lines.append(f"Live facts: branch {branch}.")
        classed = _worktree_lines(root, home)
        listing = _git(root, "worktree", "list", "--porcelain") if classed is None else None
        if classed:
            lines.extend(classed)
        if listing is not None:
            trees, current = [], None
            for line in listing.splitlines():
                if line.startswith("worktree "):
                    current = [Path(line[9:]).name, "(detached)"]
                    trees.append(current)
                elif line.startswith("branch ") and current is not None:
                    current[1] = line[7:].replace("refs/heads/", "", 1)
            if len(trees) > 1:
                shown = ", ".join(f"{n} [{b}]" for n, b in trees[:WORKTREE_CAP])
                more = len(trees) - WORKTREE_CAP
                lines.append(f"Worktrees: {shown}{f' (+{more} more)' if more > 0 else ''}.")
    canary = _canary()
    if canary is not None:
        try:
            by_nnn, _ = canary._wo_files(home / "work-orders")
            names = [f"{n} {names[0]}" for n, names in sorted(by_nnn.items())]
        except Exception:
            names = None
        if names is not None:
            if names:
                more = len(names) - OPEN_WO_CAP
                lines.append("Open work-orders (work-orders/): " + "; ".join(names[:OPEN_WO_CAP])
                             + (f" (+{more} more)" if more > 0 else "") + ".")
            else:
                lines.append("Open work-orders (work-orders/): none.")
    return lines


def refreshed_value(text):
    """The `Refreshed:` value a RESUME states, or None."""
    for line in text.splitlines():
        stripped = line.strip().lstrip("*_> ").strip()
        if stripped.lower().startswith("refreshed:"):
            return stripped.split(":", 1)[1].strip().strip("*_ ") or None
    return None


def freshness_lines(root, resume_path, text, cleared=False):
    """RESUME freshness from git. -> a list of lines (one or two)."""
    stamp = re.sub(r"\s*<!--.*?-->", "", refreshed_value(text) or "")        # the template's comment trails the value
    head = f"RESUME freshness: Refreshed: {stamp if stamp else 'not stated'}."
    status = _git(root, "status", "--porcelain", "--", str(resume_path))
    last = _git(root, "log", "-1", "--format=%H", "--", str(resume_path))
    if status is None or last is None:
        return [head + " Freshness is unknown (git could not be read)."]
    dirty = bool(status.strip())
    last = last.strip()
    behind = None
    if last:
        count = _git(root, "rev-list", "--count", f"{last}..HEAD")
        if count is None or not count.strip().isdigit():
            return [head + " Freshness is unknown (git could not be read)."]
        behind = int(count.strip())
    detail = []
    if behind is not None:
        detail.append(f"{behind} commit(s) since it last changed")
    else:
        detail.append("it has no commit history")
    if dirty:
        detail.append("it has uncommitted edits")
    lines = [head + " " + "; ".join(detail) + "."]
    if dirty or behind or behind is None:
        lines.append("RESUME.md is behind the work it points at: check it against the live facts "
                     "below and refresh it before relying on it." if cleared else
                     "Refresh RESUME.md now, while this summary is fresh: it is behind the "
                     "work it points at.")
    return lines


def background_rows(text):
    """Data rows of the table under RESUME's `## Serving / running`. -> int (0 for old free text)."""
    m = re.search(r"^##\s+Serving / running\s*$(.*?)(?=^##\s|^---\s*$|\Z)", text, re.M | re.S)
    if not m:
        return 0
    rows = [l.strip() for l in m.group(1).splitlines() if l.strip().startswith("|")]
    return len([r for r in rows[2:] if re.search(r"[^|\s-]", r)]) if len(rows) > 2 else 0


def in_sprint():
    """True in a session the sprint driver started (it sets GITOS_SPRINT=1 in that session's environment)."""
    return os.environ.get(SPRINT_ENV) == "1"


def sprint_id():
    """The named sprint this session belongs to (GITOS_SPRINT_ID), "" for the exclusive sprint, for no sprint and for a
    value that is not a sprint id (it would otherwise reach a path)."""
    sid = os.environ.get(SPRINT_ID_ENV, "") if in_sprint() else ""
    return sid if SPRINT_ID_RE.fullmatch(sid) and sid not in SPRINT_RESERVED_IDS else ""


def sprint_dir(home, sid=""):
    """A sprint's own folder under the home: `<home>/sprint/<id>/` when named, `<home>/sprint/` for the exclusive sprint."""
    return Path(home) / "sprint" / sid if sid else Path(home) / "sprint"


def sprint_home(home):
    """The home that holds this session's `sprint/` folder. A named sprint's session runs in its own worktree (the `home` the hook
    finds is that worktree's copy of the ledger) while its claims, state, signals and log are in the main checkout's home, which
    the driver gives as GITOS_SPRINT_HOME; a session with no id, or no such folder, keeps the home it was found in."""
    if sprint_id():
        env = os.environ.get(SPRINT_HOME_ENV, "")
        if env and Path(env).is_dir():
            return Path(env)
    return home


def own_sprint_worktree(root):
    """True when `root` is the worktree the driver made for this named sprint (GITOS_SPRINT_WORKTREE): the one linked worktree whose
    session is a sprint's orchestrator and not an implementer's window."""
    env = os.environ.get(SPRINT_WORKTREE_ENV, "")
    if not env or not sprint_id():
        return False
    try:
        return os.path.normcase(os.path.realpath(root)) == os.path.normcase(os.path.realpath(env))
    except OSError:
        return False


def managed_role():
    """The role of the managed window this process belongs to (GITOS_MANAGED_ROLE), "" for a value that is no managed role."""
    role = os.environ.get(MANAGED_ROLE_ENV, "")
    return role if role in MANAGED_RESUME else ""


def managed_mode():
    """The mode of the managed window this process belongs to (GITOS_MANAGED_MODE), "" when none is set."""
    return os.environ.get(MANAGED_MODE_ENV, "")


def is_side_window():
    """Whether this session is the managed side assessor: the assessor role in side mode, never in a sprint session."""
    return managed_role() == "assessor" and managed_mode() == SIDE_MODE and not in_sprint()


def _sibling(name):
    """A sibling script loaded by path (a hook runs from the skill's scripts folder, which holds them all), or None."""
    path = Path(__file__).resolve().parent / f"{name}.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location(f"_gitos_restore_{name}", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module
    except Exception:
        return None


def family_text(home):
    """The canary's family line for this home (`canary.family_line(canary.family_info(home, mint=False))`), or None when the canary cannot
    be loaded. Never mints: a hook writes no file. A home with no id says so in the line itself."""
    canary = _canary()
    if canary is None or not hasattr(canary, "family_line"):
        return None
    try:
        return canary.family_line(canary.family_info(Path(home), mint=False))
    except Exception:
        return None


def side_lines(home):
    """What a side-assessor window is told at every start, compaction and clear: its resume file and the asks still waiting for a ruling
    (`sent` or `pushback` in the ask ledger, `side_ask.py`). -> a list of lines."""
    resume = Path(home) / MANAGED_RESUME["assessor"]
    out = [f"Side assessor: read {resume} first ({'it exists' if resume.is_file() else 'not written yet: this is a first framing'}). Rule only on asks "
           "that reach this window. Never volunteer a direction report."]
    ledger = _sibling("side_ask")
    if ledger is None:
        out.append("Open asks: the ask ledger (side_ask.py) could not be loaded. Ask the orchestrator what is open.")
        return out
    try:
        asks = [r for r in ledger.read_ledger(home).values() if r.get("state") in ledger.OPEN_STATES]
    except Exception:
        out.append("Open asks: the ask ledger could not be read. Ask the orchestrator what is open.")
        return out
    if not asks:
        out.append("Open asks: none in the ledger.")
        return out
    shown = "; ".join(f"{r.get('id')} {r.get('kind')} {r.get('ref')} from {r.get('from')} ({r.get('state')} since {r.get('sent_at') or r.get('at') or '?'})"
                      for r in asks[:ASK_CAP])
    more = len(asks) - ASK_CAP
    out.append(f"Open asks ({len(asks)}): {shown}{f' (+{more} more)' if more > 0 else ''}.")
    return out


def managed_file(home, kind, role):
    """`<home>/managed/<kind>-<role>`: LOCK, ROTATE, ROTATE-PENDING (and, later, QUIET) of one managed window."""
    return Path(home) / MANAGED_DIR / f"{kind}-{role}"


def managed_driver_alive():
    """Whether the managed driver that started this session (GITOS_MANAGED_PID) still runs: with no driver nothing would act on a rotation."""
    raw = os.environ.get(MANAGED_PID_ENV, "")
    return raw.isdigit() and int(raw) > 0 and pid_alive(int(raw))


# ------------------------------------------------------------------------------------------------ what the forced close reads
# A managed driver may close a window that never wrote its ROTATE (`gitos_supervisor.ManagedWindow`, references/managed.md). What it
# goes by is written here: which session is the window's (`SESSION-<role>`), that its turn is over (`TURN-<role>`) and what the operator
# typed (`TYPED-<role>`).
TYPED_KEEP = 20                  # operator prompts kept, the newest
TYPED_CHARS = 2000               # each cut at this length, with a mark
TYPED_CUT = " [cut]"
NOT_TYPED = ("<task-notification", "<agent-message", "<cross-session-message", "<teammate-message",   # reports the client submits as prompts
             "Another Claude session sent a message")
CLIENT_IMAGE = "claude"          # the client's process name, any extension aside: how a run inside the window is told from the window
RECORD_PREFIX = "CUT-"           # `CUT-<role>-<UTC time>.md`, a forced close's record; `.read.md` once a read-back succeeded


def current_session(home, role):
    """The session id `managed/SESSION-<role>` names, "" when there is no such file or it cannot be read."""
    try:
        return managed_file(home, "SESSION", role).read_text(encoding="utf-8-sig").strip()
    except OSError:
        return ""


def foreign_session(home, role, session):
    """Whether `session` is not the window's own: a `claude -p` started inside the window inherits its environment."""
    current = current_session(home, role)
    return bool(current) and isinstance(session, str) and session != current


def _window_of(payload):
    """(role, home, session) of a hook in a managed window with a live driver, else None."""
    role = managed_role()
    if not role or in_sprint() or not isinstance(payload, dict) or not managed_driver_alive():
        return None
    found, session = locate(payload), payload.get("session_id")
    return (role, found[0], session) if found is not None and isinstance(session, str) and session else None


def client_depth(driver) -> "int | None":
    """How many client processes stand between this hook and the managed driver `driver`: 1 in the window's own session, 2 or more in a
    `claude` run inside it. None when that cannot be told: the walk does not reach the driver, or it meets no client."""
    table, cur, found = process_table(), os.getpid(), 0
    for _ in range(ANCESTOR_CAP * 2):
        parent = table.get(cur, (0, ""))[0]
        if parent == driver:
            return found or None
        if parent not in table or parent <= 4:
            return None
        found += Path(table[parent][1]).stem.casefold() == CLIENT_IMAGE
        cur = parent
    return None


def window_depth() -> "int | None":
    raw = os.environ.get(MANAGED_PID_ENV, "")
    return client_depth(int(raw)) if raw.isdigit() else None


def nested_run(home, role) -> bool:
    """Whether this hook belongs to a client run inside the window: `claude -p --continue` keeps the window's own session id, so the id
    alone does not tell. Only once a session is on record, which a run inside the window never creates."""
    return bool(current_session(home, role)) and (window_depth() or 0) >= 2


def _own_window(payload):
    """`_window_of` for the window's own session only: the one on record, and not a run inside the window."""
    window = _window_of(payload)
    if window is None or current_session(window[1], window[0]) != window[2] or nested_run(window[1], window[0]):
        return None
    return window


def foreign_payload(payload):
    """Whether a hook's payload is another session's inside a managed window: it writes nothing for the window and is asked nothing."""
    window = _window_of(payload)
    return window is not None and (foreign_session(window[1], window[0], window[2]) or nested_run(window[1], window[0]))


def put_record(path, text):
    """Replace a small file under `managed/` whole, so that a reader never sees half of it."""
    make_rotation_folder(path.parent, runtime=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    for attempt in range(DENIED_TRIES):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:          # a reader holds it open (Windows)
            if attempt == DENIED_TRIES - 1:
                raise
            time.sleep(0.05)


def clear_turn(payload):
    """Remove the turn stamp of the window's own session: a turn is under way, or its end is still being judged."""
    window = _own_window(payload)
    if window is not None:
        managed_file(window[1], "TURN", window[0]).unlink(missing_ok=True)


def stamp_turn(payload, now=None):
    """After a `Stop` whose output continues nothing: keep when the turn ended, what it saw running and scheduled, and whether anything
    held a pending rotation then."""
    window = _own_window(payload)
    if window is None:
        return
    role, home, session = window
    gate, rot = RotationGate.managed(home, role), rotation()
    tasks = rot.tasks_of(payload) if rot else None
    if tasks:                      # the record of a forced close wants each command as the client sends it: the list cuts it
        whole = {str(t.get("id")): str(t.get("command") or "") for t in payload["background_tasks"] if isinstance(t, dict) and t.get("id")}
        for t in tasks:
            if len(whole.get(t["id"], "")) > len(t["command"]):
                t["full"] = whole[t["id"]]
    held =bool(gate.pending.is_file() and gate.holding(tasks, now, rows=False)[0])
    crons = payload.get("session_crons")
    put_record(managed_file(home, "TURN", role), json.dumps(
        {"session": session, "at": time.time() if now is None else now, "tasks": tasks,
         "crons": crons if isinstance(crons, list) else None, "holding": held}) + "\n")


def keep_typed(home, role, prompt, now=None):
    """Append an operator's prompt to `TYPED-<role>`. A driver's prompt, another session's message and an agent's or task's report are
    not typed. A file that cannot be read is left as it is, so that the record that needs it fails."""
    if prompt.startswith(DRIVER_PROMPT) or is_inbound_message(prompt) or prompt.lstrip().startswith(NOT_TYPED):
        return
    path = managed_file(home, "TYPED", role)
    rows = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else []
    if not isinstance(rows, list):
        return
    text = prompt if len(prompt) <= TYPED_CHARS else prompt[:TYPED_CHARS] + TYPED_CUT
    rows = [r for r in rows if not (isinstance(r, dict) and r.get("text") == text)]     # a repeated prompt takes one slot
    put_record(path, json.dumps([*rows, {"at": time.time() if now is None else now, "text": text}][-TYPED_KEEP:]) + "\n")


CRON_CUT = re.compile(r"\u2026 \[\+\d+ chars\]$")   # how the client marks a scheduled wake's prompt that its `Stop` list cut


def woke(prompt, crons) -> bool:
    """Whether `prompt` is a scheduled wake's own: one the last turn end listed, or one that starts as a listed prompt the list cut."""
    text = prompt.strip()
    for cron in crons or []:
        listed = str(cron.get("prompt") or "").strip() if isinstance(cron, dict) else ""
        head = CRON_CUT.sub("", listed)
        if text == listed or (head and head != listed and text.startswith(head)):
            return True
    return False


def note_prompt(home, role, payload):
    """The `UserPromptSubmit` part of the window's records. The driver's own first prompt names the window's session (which also proves
    that this hook runs) and records, as `COUNTED`, that the window's own client can be counted. A prompt of another session moves the
    record to it when both that prompt and the first one could count the client (`/branch` fires no `SessionStart` this hook takes);
    any other leaves the window in doubt. A prompt of the session on record ends its turn stamp and, when typed, is kept. A scheduled
    wake's prompt is submitted bare: it is told by the wakes the last turn end listed. -> True when the prompt is such a wake's."""
    session, prompt = payload.get("session_id"), payload["prompt"]
    if not isinstance(session, str) or not session or not managed_driver_alive() or nested_run(home, role):
        return
    path = managed_file(home, "SESSION", role)
    with contextlib.suppress(OSError, ValueError):
        if prompt.startswith(DRIVER_PROMPT) and not path.exists():
            if window_depth() == 1:
                put_record(managed_file(home, "COUNTED", role), session + "\n")
            put_record(path, session + "\n")
    current = current_session(home, role)
    if not current:
        return
    stamp = _file_json(managed_file(home, "TURN", role))      # read before it goes: it lists the scheduled wakes
    if current != session:
        # only the window's own client moves the record, and only where it can be told from a client run inside the window
        if window_depth() != 1 or not managed_file(home, "COUNTED", role).is_file():
            doubt_session(home, role, session)
            return
        take_session(home, role, session, carry=True)          # a run inside the window returned above
    with contextlib.suppress(OSError):
        managed_file(home, "TURN", role).unlink(missing_ok=True)
    with contextlib.suppress(OSError, ValueError):
        if not woke(prompt, stamp.get("crons")):
            keep_typed(home, role, prompt)
            return False
        return True
    return False


def doubt_session(home, role, session):
    """The turn end on record proves nothing from here on, and `UNSURE` keeps every kill away until the window's session is known."""
    try:
        managed_file(home, "TURN", role).unlink(missing_ok=True)
    finally:
        put_record(managed_file(home, "UNSURE", role), session + "\n")


def take_session(home, role, session, carry=False):
    """The window's session is now this one; it stays in doubt until every step is done, so that a failed one closes nothing. The holds'
    records and the list of running tasks of the session before go, as at a launch. With `carry` (a new session's prompt, as after
    `/branch`, which copies the context) the due rotation goes with it and keeps its count, not the typed cut. Without it the operator's
    own `rotate now` mark reaches the new session (the count and the typed cut stayed with the session they were made in) and any other
    pending record of the session before goes."""
    before = current_session(home, role)
    doubt_session(home, role, session)
    gate = RotationGate.managed(home, role)
    gate.defer.unlink(missing_ok=True)
    gate.dirty.unlink(missing_ok=True)
    gate.bg.unlink(missing_ok=True)
    put_record(managed_file(home, "SESSION", role), session + "\n")
    managed_file(home, "UNSURE", role).unlink(missing_ok=True)
    pending = managed_file(home, "ROTATE-PENDING", role)
    rec = _file_json(pending) if pending.is_file() else None
    if rec is None or rec.get("session") == session:
        return
    if carry and rec and (rec.get("session") or rec.get("counted")) in (None, before):     # an unreadable record is not carried
        kept = {k: v for k, v in rec.items() if k not in ("counted", "cut")}
        put_record(pending, json.dumps({**kept, "session": session}) + "\n")
        return
    if rec.get("why") != ROTATE_WHY_NOW:
        pending.unlink(missing_ok=True)
        managed_note(home, role, "note", "the pending rotation of the session before is dropped: the window has a new session")
        return
    was = ROTATE_WHY_ASKED if rec.get("session") or rec.get("counted") else rec.get("was")
    put_record(pending, json.dumps({"session": session, "asked": 0, "why": ROTATE_WHY_NOW, **({"was": was} if was else {})}) + "\n")


def move_session(payload):
    """`SessionStart` on `/clear` or `/resume`: the window's session is now this one (`take_session`). A `claude -p --resume` or
    `--continue` run inside the window starts with `resume` too and moves nothing. A `resume` whose process cannot be told from such a
    run (it cannot be counted, or the window's own client could not be: no `COUNTED`) moves and drops nothing, and leaves the window
    in doubt (`doubt_session`)."""
    window = _window_of(payload)
    if window is None:
        return
    role, home, session = window
    path = managed_file(home, "SESSION", role)
    if not path.is_file() or current_session(home, role) == session:
        return
    depth = window_depth()
    if (depth or 0) >= 2:
        return
    if not managed_file(home, "COUNTED", role).is_file():
        depth = None                  # the window's own client could not be counted, so this count tells nothing
    if depth is None and payload.get("source") == "resume":
        doubt_session(home, role, session)
        return
    take_session(home, role, session)


def unread_records(home, role):
    """The records of forced closes of this role's window that no read-back has marked read, oldest first."""
    return sorted(p for p in (Path(home) / MANAGED_DIR).glob(f"{RECORD_PREFIX}{role}-*.md") if not p.name.endswith(".read.md"))


def mark_records_read(home, role):
    """A read-back succeeded: each unread record becomes `*.read.md`. Nothing is overwritten or removed. A record of the current
    session's own forced close stays unread: the session being closed may still be asked to read back, and the next one must be
    told. -> how many were marked."""
    done, current = 0, current_session(home, role)
    for path in unread_records(home, role):
        with contextlib.suppress(OSError):
            if current and f"\nOld session: {current}\n" in path.read_text(encoding="utf-8", errors="replace"):
                continue
        target, n = path.with_name(f"{path.stem}.read.md"), 1
        while target.exists():
            n += 1
            target = path.with_name(f"{path.stem}-{n}.read.md")
        with contextlib.suppress(OSError):
            path.rename(target)
            done += 1
    return done


def close_line(home, role, tasks, asked, held=False):
    """What the ask and the status line say of the forced close, "" when none can follow: no session on record or one in doubt, a client
    that sends no task list, or a workflow running."""
    if (not current_session(home, role) or managed_file(home, "UNSURE", role).exists() or tasks is None
            or any(t["kind"] == "workflow" for t in tasks)):
        return ""
    if held:
        return "30 idle minutes after the hold ends close it"
    if asked >= MANAGED_ASK_MAX:
        return f"this window closes about a minute after this turn ends unless you type `{HOLD_WORD}`"
    return "30 idle minutes close it"


def quiet_file(home, role):
    return managed_file(home, "QUIET", role)


def is_quiet(home, role):
    """Whether this managed window is quiet: its flag file exists (a file, so compaction and a rotation keep it)."""
    return bool(role) and quiet_file(home, role).is_file()


def set_quiet(home, role, on, why="set"):
    """Set or clear one window's quiet flag, and no other window's. -> True when the flag is now as asked."""
    path = quiet_file(home, role)
    try:
        if on:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"{why}\n", encoding="utf-8")
        elif path.exists():
            path.unlink()
        return path.is_file() == bool(on)
    except OSError:
        return False


QUIET_ASSESSOR_TAIL = (" A side assessor's ruling is the work, not chat: send it to the asker with SendMessage and record it with "
                       "`side_assessor.py record-ruling` (tool calls), then answer with the marker line only.")
INBOUND_HEADS = ("GITOS-ASK", "GITOS-RULING", "GITOS-PUSHBACK")   # the first word of a side-assessor message (scripts/side_assessor.py)
INBOUND_WRAPPER = re.compile(r"(?i)^\W{0,4}(message from @|cross-session[- ]message|a message from another session)")


def is_inbound_message(prompt):
    """Whether a prompt is a message another session sent rather than the operator typing. The first-party docs say such a message fires
    `UserPromptSubmit` but not what its `prompt` text looks like, so the rule is the conservative one: a line that opens with a side-assessor
    message head, or text that opens with an inbound-message wrapper. Anything else counts as typing."""
    if not isinstance(prompt, str):
        return False
    return any(line.strip().startswith(INBOUND_HEADS) for line in prompt.splitlines()) or bool(INBOUND_WRAPPER.match(prompt.lstrip()))


def quiet_text(role):
    """The directive a quiet window is given on every prompt that leaves the flag set (references/managed.md, Quiet mode)."""
    return (f"gitos quiet mode ({role}): the operator is not reading this window now. So answer with your role marker line and nothing "
            f"else, `[gitos \u00b7 {role} \u00b7 <focus> \u00b7 quiet]` (recompute <focus>, never drop the marker). Then do the work with tools. "
            "Anything the operator must see or decide goes to a card on the owner board (references/owner-board.md). A rotation notice goes "
            f"to the board and to {Path(MANAGED_DIR) / f'log-{role}.jsonl'}, not into chat. When the operator types here the flag clears and you "
            "answer in full again. To go quiet again they say `quiet`." + (QUIET_ASSESSOR_TAIL if role == "assessor" else ""))


def inventory_ask(live=None):
    """The checkpoint's inventory rule, as a clause of the ask: the section, its columns and, when the signal names live items, their rows."""
    rot = rotation()
    if rot is None:
        return "The checkpoint carries a `Background inventory` section with one row per background item"
    base = (f"The checkpoint carries a `{rot.INVENTORY_HEADING}` section: a table of {' | '.join(rot.COLUMNS)} with one row per background "
            "item (subagent, workflow, watcher, run). A workflow gets a row only while it is still running. The rotation is refused without a complete row for "
            "each item still running")
    if live:
        base += ". These are running now, fill their rows: " + "; ".join(f"{t['kind']} {t['description'] or t['id']}" for t in live[:6])
    return base


def ledger_findings(home, state):
    """What canary's two ledger checks say of one resume or state file (`resume-trigger-met`, `resume-record-overtaken`) -> a list of
    lines, a check that could not look said as one of them. Never raises."""
    canary = _canary()
    try:
        label = Path(state).resolve().relative_to(Path(home).resolve()).as_posix()
    except (OSError, ValueError):
        label = Path(state).name
    try:
        items, why = canary.resume_ledger_items(Path(home), Path(state), label)
    except Exception as e:  # noqa: BLE001 -- an ask or a read-back must never be lost to a check
        return [f"the two ledger checks could not run ({e.__class__.__name__})"]
    return [i["finding"] for i in items] + ([why] if why else [])


def owed_problems(home, state):
    """canary's gating findings on the `## Owed` list of one resume file (`resume-owed-shape`) -> (findings, "") or ([], why the check
    could not run). Never raises."""
    canary = _canary()
    try:
        try:
            label = Path(state).resolve().relative_to(Path(home).resolve()).as_posix()
        except ValueError:
            label = Path(state).name
        items = canary.resume_owed_items(Path(state).read_text(encoding="utf-8-sig", errors="replace"), label)
        return [i["finding"] for i in items if not i.get("advisory")], ""
    except Exception as e:  # noqa: BLE001 -- a read-back must never be lost to a check
        return [], f"the owed-list check could not run ({e.__class__.__name__}). The read-back is recorded without it"


def notes_compared(home, state):
    """The notes half of the orchestrator's read-back -> (whether `## Notes (live)` is or was in use, whether an earlier read-back saved
    notes, those of them now word for word (ending aside) neither in the resume nor in an `evidence/*-state.md` file, what the next
    read-back compares with). Raises when a file cannot be read: a comparison that did not run is no pass."""
    canary = _canary()

    def items(path, under=None):
        return [note for _, note, _ in canary.resume_note_items(Path(path).read_text(encoding="utf-8-sig", errors="replace"), under)]

    saved = Path(home) / MANAGED_DIR / NOTES_SAVED
    rec = json.loads(saved.read_text(encoding="utf-8")) if saved.exists() else {"live": False, "notes": []}
    live = canary.resume_adopted(Path(state).read_text(encoding="utf-8-sig", errors="replace")) or bool(rec["live"])
    keep = items(state, canary.RESUME_ANY_NOTES_RE)
    gone = {}
    if live:
        key = canary.resume_note_key
        noted, here = {key(t) for t in keep}, {key(t) for t in items(state)}
        filed = {key(t) for f in sorted((Path(home) / "evidence").glob("*-state.md")) for t in items(f)}
        for note in rec["notes"]:
            if key(note) in here:
                if key(note) not in noted:      # moved to another section: still compared, so a later removal shows
                    keep.append(note)
                    noted.add(key(note))
            elif key(note) not in filed:
                gone.setdefault(key(note), note)
    return live, saved.exists(), list(gone.values()), {"live": live, "notes": keep}


def read_back_ask(home, state, who):
    """The step before a rotation signal (WO-261): read the whole file back and correct it, then record that. `who` is the command's
    argument (`orchestrator`, `assessor`, `sprint [ID]`). Names what the ledger already contradicts."""
    found = ledger_findings(home, state)
    does = "prints the file"
    if who == "orchestrator":
        with contextlib.suppress(Exception):
            if notes_compared(home, state)[0]:
                does = "prints no copy of it, lists what the ledger contradicts and each note gone since the last read-back,"
    listed = "" if not found else (" The ledger already contradicts it: " + "; ".join(found[:6])
                                   + (f" (+{len(found) - 6} more)" if len(found) > 6 else "") + ".")
    return (f"read {state} back whole, from the first line to the last. Judge each record and line true, changed, done or expired against "
            f"the ledger and git, not your memory. Correct or delete each one that needs it. Then run `python \"{Path(__file__).resolve()}\" read-back {who} "
            f"--home \"{home}\"`, which {does} and records that read-back (run it again after any later edit).{listed}")


def managed_rotation_text(home, role, why="", live=None, card=True, asked=1, close=""):
    """What a managed session is told at the turn end of a pending rotation (references/managed.md). `why` is ROTATE_WHY_NOW for a rotation
    the operator asked for, ROTATE_WHY_ASKED for one asked for and then held, ROTATE_WHY_CONTEXT for one the context backstop marked, ""
    for the third compaction. `live` are the background
    items the turn end saw; `card` is False once a quiet window has been asked for its board card; `asked` is this ask's number."""
    resume = Path(home) / MANAGED_RESUME[role]
    now, ctx, held = why == ROTATE_WHY_NOW, why == ROTATE_WHY_CONTEXT, why == ROTATE_WHY_ASKED
    reason = "operator asked to rotate now" if now else why if ctx or held else "third compaction"
    if is_quiet(home, role):
        notice = (f"(1) the window is quiet, so no chat line. Put the notice on the owner board as one card (`python <home>/board/board.py "
                  f"add-decision \"{role} window rotating\" \"{reason.capitalize()}: the window restarts and resumes from {resume.name}.\" seen=Seen`). "
                  f"Append the same sentence to {Path(home) / MANAGED_DIR / f'log-{role}.jsonl'}, then reply with your marker line only. ") if card else (
                  "(1) the window is quiet and its board card was already asked for, so no chat line and no further card: reply with your marker line only. ")
    else:
        notice = (f"(1) say one line to the operator, `[gitos \u00b7 {role} \u00b7 rotating] "
                  f"{'This window restarts now, as you asked,' if now or held else 'This window is full: it restarts now'} and the fresh one resumes from {resume.name}.`. ")
    cut = "; ".join(t.get("command") or t.get("id") or "a workflow" for t in live or [] if t["kind"] == "workflow")
    cut = f". This rotation cuts {cut}. " + ("Record it as cut" if now else "Keep its workflow row") if cut else ""      # typed, or its row is written
    lead = ("was asked to rotate now, so it rotates" if now else
            "was asked to rotate now and then held, so it rotates now" if held else
            "has grown past its context budget, so it rotates now" if ctx else "has reached its third compaction, so it rotates now")
    count = "last ask" if asked >= MANAGED_ASK_MAX else f"ask {asked} of {MANAGED_ASK_MAX}"
    return (f"gitos compact_restore: this {role} window {lead}, at the end of this turn and not in the middle of "
            f"one ({count}). To carry on in this window instead, the operator must type `{HOLD_WORD}` exactly. "
            + (f"In the operator's words: {close}. " if close else "") +
            f"Do exactly this, in order, and nothing else: {notice}(2) checkpoint {resume} (edit its records and sections in place). {inventory_ask(live)}{cut}. "
            f"(3) {read_back_ask(home, resume, role)} {'This rotation is not refused without it.' if now else 'The rotation is refused without it.'} "
            f"(4) write {managed_file(home, 'ROTATE', role)} with one line, the reason: {reason}. (5) end your turn. "
            "The managed driver closes this window once it is idle and starts the next one. Do not start any other work.")


def managed_rotation_output(payload, now=None):
    """The `Stop` JSON asking a managed session to rotate, or None. A rotation is pending (`ROTATE-PENDING-<role>` for this session), no
    ROTATE is written yet, the driver is alive and nothing holds it (`RotationGate.holding`); the ask is made at every such turn end until
    the session rotates, and is counted and logged before it is printed, so a record that cannot be written asks nothing. The count only
    goes up within a session. A mark from the command or the board that names no session is taken here by the session whose turn ended.
    The count, the reason, the quiet window's card request and the typed cut stay with the session they were made in (`counted`): another
    session has only been asked by `rotate now`. Runs before the orchestrator-marker gate: a managed window rotates whether or not its
    last reply carried a marker."""
    role = managed_role()
    if not role or in_sprint() or not managed_driver_alive():
        return None
    found = locate(payload)
    if found is None:
        return None
    home = found[0]
    pending, rotate = managed_file(home, "ROTATE-PENDING", role), managed_file(home, "ROTATE", role)
    if rotate.exists() or not pending.is_file():
        return None
    try:
        rec = json.loads(pending.read_text(encoding="utf-8-sig"))
        rec = rec if isinstance(rec, dict) else {}
    except (OSError, ValueError):
        rec = {}
    session = payload.get("session_id")
    if isinstance(session, str) and isinstance(rec.get("session"), str) and rec["session"] != session:
        return None                          # a leftover of an earlier session
    owner = rec.pop("counted", None)
    if owner is not None and isinstance(session, str):
        if owner != session:
            rec["asked"] = 0
            rec.pop("cut", None)
            rec.pop("carded", None)
            # the reason the mark replaced, or the one `hold rotation` already put back, was the earlier session's
            rec["was" if rec.get("why") == ROTATE_WHY_NOW else "why"] = ROTATE_WHY_ASKED
        rec["session"] = session
        try:
            pending.write_text(json.dumps(rec) + "\n", encoding="utf-8")   # before the holds are judged: they read the mark
        except OSError:
            return None
    now = time.time() if now is None else now
    gate = RotationGate.managed(home, role)
    tasks = gate.record(payload)
    held = gate.holding(tasks, now)[0]       # every hold is judged before an ask is counted, at every turn end
    if held:
        wait = gate.workflow_wait(tasks, now) if held == "defer" else ""     # once per new workflow: what to do while it runs
        return json.dumps({"hookSpecificOutput": {"hookEventName": STOP_EVENT, "additionalContext": wait}}, ensure_ascii=False) if wait else None
    live = list(tasks or [])
    asked = rec.get("asked") if isinstance(rec.get("asked"), int) and not isinstance(rec.get("asked"), bool) else 0
    rec["asked"] = asked + 1
    if isinstance(session, str):
        rec["session"] = session             # the count is this session's from here on
    card = not rec.get("carded")             # a flag of its own: one board card for the whole session, however many asks
    if is_quiet(home, role):
        rec["carded"] = True
    try:
        pending.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    except OSError:
        return None
    managed_note(home, role, "note", f"the session is asked to rotate (ask {rec['asked']})")
    why = rec.get("why") if rec.get("why") in (ROTATE_WHY_NOW, ROTATE_WHY_ASKED, ROTATE_WHY_CONTEXT) else ""
    close = close_line(home, role, tasks, rec["asked"])
    return json.dumps({"hookSpecificOutput": {"hookEventName": STOP_EVENT,
                                              "additionalContext": managed_rotation_text(home, role, why, live, card, rec["asked"], close)}},
                      ensure_ascii=False)


def clock_text(moment) -> str:
    """A time of the clock as the operator reads it: local HH:MM."""
    return time.strftime("%H:%M", time.localtime(moment))


def plain_hold_path(root, session_id):
    """A plain window's `hold rotation` record."""
    return _session_file(root, session_id, HOLD_PREFIX)


def plain_held_until(payload, root, now=None) -> float:
    """When a plain window's typed hold ends, 0.0 when none stands. The record is the project's (`project_home`), `root` without one."""
    rot = rotation()
    session = payload.get("session_id")
    if rot is None:
        return 0.0
    found = project_home(payload)
    path = plain_hold_path(found[1] if found else root, session if isinstance(session, str) else "")
    return rot.typed_until(path, time.time() if now is None else now)


def _linked_by_files(root) -> bool:
    """`is_linked_worktree` read from the files alone: the nearest `.git` is a file whose git dir holds a `commondir`."""
    top = Path(root).resolve()
    for folder in (top, *top.parents):
        dot = folder / ".git"
        if dot.is_dir():
            return False
        if dot.is_file():
            text = dot.read_text(encoding="utf-8-sig").strip()
            return text.startswith("gitdir:") and (folder / text[len("gitdir:"):].strip() / "commondir").is_file()
    return False


def project_home(payload, or_cwd=False):
    """(home, repo root) of the session's project, by `CLAUDE_PROJECT_DIR`, else the payload's `cwd`; None with no home or in a linked
    worktree. A lead that changed folder keeps one record: the refusal reads it, and the typed `hold rotation` and `rotate now` write it.
    With `or_cwd` (those typed words) a project folder with no home, a window opened above the repo root, gives way to the `cwd`."""
    found = _home_root(os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd")) or (_home_root(payload.get("cwd")) if or_cwd else None)
    if found is None or _linked_by_files(found[1]):
        return None
    return found


ROTATION_REFUSAL = ("a rotation of this window is due, so no new agent or workflow starts. Finish what runs (`SendMessage` still reaches a "
                    "running worker), checkpoint, and record this dispatch as an Owed item. To carry on here instead, the operator types "
                    f"`{HOLD_WORD}` (two hours): tell them so, they do not see this text.")


def counted_asks(rec, session) -> int:
    """The asks a pending record holds for `session`: none while its count is another session's (`counted`)."""
    return rec.get("asked") if isinstance(rec.get("asked"), int) and rec.get("counted") in (None, session) else 0


def rotation_refusal(payload, now=None):
    """Why a lead may start no new agent or workflow now, or None (the dispatch gate asks; `agent_id` is its business). Refused: a
    managed window with a live driver whose ROTATE is written, or whose pending record (this session's or none) has been asked twice,
    has a hold on record (`DEFER`, a cue-only one too, or `DIRTY`) or stands while the last turn end saw a workflow running; a plain
    window that is due (`plain_measure`). Only a typed
    `hold rotation` lifts it. Never in a sprint session or a linked worktree. Reads files only, runs no git, and any error is None."""
    try:
        if in_sprint():
            return None
        found = project_home(payload)
        if found is None:
            return None
        home, root = found
        now = time.time() if now is None else now
        role, session = managed_role(), payload.get("session_id")
        if not role:
            due = plain_measure(payload, home, root)[4] and not plain_held_until(payload, root, now)
            return ROTATION_REFUSAL if due else None
        if not managed_driver_alive() or foreign_session(home, role, session):
            return None
        gate = RotationGate.managed(home, role)
        if gate.held_until(now):
            return None
        if gate.signal.exists():
            return ROTATION_REFUSAL
        if not gate.pending.is_file():
            return None
        rec = json.loads(gate.pending.read_text(encoding="utf-8-sig"))
        if isinstance(session, str) and isinstance(rec.get("session"), str) and rec["session"] != session:
            return None                          # a leftover of an earlier session
        if counted_asks(rec, session) >= 2 or gate.defer.is_file() or gate.dirty.is_file():
            return ROTATION_REFUSAL
        # a restart row drops the hold's record and the ask counts from 1: the workflow the last turn end saw still runs
        return ROTATION_REFUSAL if any(t["kind"] == "workflow" for t in gate.tasks() or []) else None
    except Exception:
        return None


REFUSED_LINE = "New agents and workflows are refused."


def status_line(payload, now=None):
    """The one line the operator is shown at a turn end (the `Stop` output's `systemMessage`) while a rotation is due, or while a plain
    window's size cannot be judged after ROTATE_AT compactions; else None. It names `hold rotation` while a rotation is due, says
    until when one holds, and says when new agents and workflows are refused (`rotation_refusal`). Read only, continuation turn ends
    too, no role-marker gate; never in a sprint or a linked worktree. Never raises."""
    try:
        if not isinstance(payload, dict) or in_sprint():
            return None
        found = locate(payload)
        role = managed_role()
        if not role:
            found = project_home(payload) or found      # a plain window's line is its project's, as its hold record is
        if found is None:
            return None
        home, root = found
        if role:
            pending = managed_file(home, "ROTATE-PENDING", role)
            if not pending.is_file() or managed_file(home, "ROTATE", role).exists() or not managed_driver_alive():
                return None
            rec, session = _file_json(pending), payload.get("session_id")
            if foreign_session(home, role, session) or (isinstance(session, str) and isinstance(rec.get("session"), str)
                                                        and rec["session"] != session):
                return None
            now = time.time() if now is None else now
            gate = RotationGate.managed(home, role)
            waiting = gate.waits(payload, now)
            asked = counted_asks(rec, session)
            state = waiting or (f"asked {asked} time{'' if asked == 1 else 's'}" if asked else "not yet asked")
            hint = (f"Typing `{ROTATE_WORD}` ends the hold." if gate.held_until(now) else
                    f"To put it off for 2 hours, type `{HOLD_WORD}`.")
            refused = f" {REFUSED_LINE}" if rotation_refusal(payload, now) else ""
            rot = rotation()
            close = close_line(home, role, rot.tasks_of(payload) if rot else None, asked, bool(waiting))
            if close.startswith("this window closes"):
                hint = f"{close[0].upper()}{close[1:]}."
            elif close:
                hint = f"{hint} {close[0].upper()}{close[1:]}."
            return f"gitos: a rotation of this {role} window is due, {state}.{refused} {hint}"
        count, tokens, window, source, due = plain_measure(payload, home, root)
        if due:
            until = plain_held_until(payload, root, now)
            how = (f", held until {clock_text(until)} (you typed `{HOLD_WORD}`). Typing `{ROTATE_WORD}` ends the hold." if until else
                   f". Checkpoint, then open a fresh window, or type `{HOLD_WORD}` to put it off for 2 hours.")
            refused = f" {REFUSED_LINE}" if rotation_refusal(payload, now) else ""
            return f"gitos: a rotation is due ({count} compactions, {size_text(tokens, window, source)}){how}{refused}"
        if count >= ROTATE_AT and (not window or tokens is None):
            return (f"gitos: {count} compactions, {size_text(tokens, window, source)}, so it cannot be judged by size. "
                    f"A rotation is due at compaction {ROTATE_DUE_AT}.")
        return None
    except Exception:
        return None


def note_managed_rotation(home, role, session, why=""):
    """The third compaction of a managed window (a manual `/compact` counts like an automatic one), or with `why` the context backstop,
    marks the rotation pending (once per session); the next `Stop` acts on it. -> True when a pending record is there for this session."""
    pending = managed_file(home, "ROTATE-PENDING", role)
    try:
        if pending.is_file() and json.loads(pending.read_text(encoding="utf-8-sig")).get("session") == session:
            return True
        pending.parent.mkdir(parents=True, exist_ok=True)
        pending.write_text(json.dumps({"session": session, "asked": 0, **({"why": why} if why else {})}) + "\n", encoding="utf-8")
        return True
    except (OSError, ValueError, AttributeError):
        return False


def managed_log_path(home, role):
    return Path(home) / MANAGED_DIR / f"log-{role}.jsonl"


def window_running(home, role):
    """-> the lock record of the managed `role` driver when that driver still runs for this home, else None (a lock whose process is gone,
    or a pid some other process reused, is not a running window)."""
    try:
        rec = load_json(managed_file(home, "LOCK", role))
    except (OSError, ValueError):
        return None
    return rec if isinstance(rec, dict) and record_alive(rec) else None


def _file_json(path):
    try:
        rec = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return rec if isinstance(rec, dict) else {}


def window_status(home, role):
    """What the board shows of one managed window, read from its files only: whether its driver runs, whether it is quiet, whether a rotation
    is pending (a pending record asked fewer than MANAGED_ASK_MAX times, or marked `rotate now` at any count; the hook goes on asking
    either way) or under way (ROTATE written), its resume file's age, how many rotations its driver has made, and when the operator's
    typed hold ends (`held_until`, epoch seconds, 0 when none stands)."""
    lock = window_running(home, role)
    pending = managed_file(home, "ROTATE-PENDING", role)
    rec = _file_json(pending) if pending.is_file() else None
    resume = Path(home) / MANAGED_RESUME[role]
    rotations = 0
    gate = RotationGate.managed(home, role)
    try:
        lines = managed_log_path(home, role).read_text(encoding="utf-8").splitlines()[-400:]
        for line in lines:
            kind = _json_line(line).get("kind")
            rotations = 0 if kind == "start" else rotations + (kind == "rotate")
    except OSError:
        pass
    return {"role": role, "running": lock is not None, "pid": lock.get("pid") if lock else None, "since": str(lock.get("since", ""))[:30] if lock else "",
            "mode": lock.get("mode") if lock else None, "name": lock.get("name") if lock else None, "quiet": is_quiet(home, role), "pending": rec is not None and (int(rec.get("asked") or 0) < MANAGED_ASK_MAX or rec.get("why") == ROTATE_WHY_NOW),
            "why": "" if rec is None else (rec["why"] if rec.get("why") in (ROTATE_WHY_NOW, ROTATE_WHY_ASKED, ROTATE_WHY_CONTEXT) else "third compaction"),
            "context": context_status(gate.ctx), "held_until": int(gate.held_until(time.time())),
            "rotating": managed_file(home, "ROTATE", role).exists(), "deferred": "since" in _file_json(managed_file(home, "DEFER", role)), "rotations": rotations, "resume": MANAGED_RESUME[role],
            "resume_at": int(resume.stat().st_mtime) if resume.is_file() else 0}


def _json_line(line):
    try:
        rec = json.loads(line)
    except ValueError:
        return {}
    return rec if isinstance(rec, dict) else {}


def managed_note(home, role, kind, msg):
    """One line of `<home>/managed/log-<role>.jsonl` ({ts, kind, msg}, the driver's own format). Never raises."""
    try:
        path = managed_log_path(home, role)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "kind": kind, "msg": msg}) + "\n")
    except OSError:
        pass


def make_rotation_folder(folder, runtime=False):
    """Make a rotation state folder. A runtime folder (`<home>/managed/`, a sprint's) also gets the `.gitignore` of `*` the supervisor
    writes (WO-264): its files are runtime state, and a read-back must not leave an untracked file in the repo (a probe of a sprint's
    folder showed the same leak). An existing `.gitignore` is left alone."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if runtime and not (folder / ".gitignore").exists():
        try:
            (folder / ".gitignore").write_text("*\n", encoding="utf-8")
        except OSError:
            pass
    return folder


class RotationGate:
    """What stops a rotation (WO-200): live subagents and running workflows hold it, and a checkpoint without an inventory row for each
    live item is refused.
    One object for a managed window (`RotationGate.managed`) and a sprint (`RotationGate.sprint`); the `Stop` hook and the two drivers
    ask the same question of the same files: the snapshot of what the last turn end saw (`BG`), the deferral record (`DEFER`) and the
    checkpoint (`RESUME.md`, the assessor's resume file, or the sprint's `STATE.md`)."""

    def __init__(self, signal, state, folder, tag, log, pending=None, sprint_root=None, sid="", home=None, who="", runtime=False):
        self.home, self.who, self.runtime = home, who, runtime            # the ledger's home and the `read-back` command's argument for this window
        self.signal, self.state, self.pending, self.log, self.sid, self.sprint_root = Path(signal), Path(state), pending, log, sid, sprint_root
        self.bg, self.defer, self.nudge, self.ctx, self.dirty, self.readback, self.typed = (Path(folder) / (f"{n}{tag}" if tag else f"ROTATE-{n}.json") for n in ("BG", "DEFER", "NUDGE", "CTX", "DIRTY", "READBACK", "HOLD"))   # a sprint's are not valid ids

    @classmethod
    def managed(cls, home, role):
        return cls(managed_file(home, "ROTATE", role), Path(home) / MANAGED_RESUME[role], Path(home) / MANAGED_DIR, f"-{role}",
                   lambda kind, msg: managed_note(home, role, kind, msg), pending=managed_file(home, "ROTATE-PENDING", role), home=Path(home), who=role, runtime=True)

    @classmethod
    def sprint(cls, home, sid=""):
        """`home` is the one that holds `sprint/` (the main checkout's)."""
        sdir = sprint_dir(home, sid)

        def log(kind, msg):
            try:
                mod = _sibling("sprint_log")
                mod.add_record(Path(home), kind, msg, sid=sid)
            except Exception:
                pass
        return cls(sdir / "ROTATE", sdir / STATE_REL.name, sdir, "", log, sprint_root=home, sid=sid, home=Path(home), who=f"sprint {sid}".rstrip(), runtime=True)

    def own_pending(self) -> dict:
        """The pending record when it is the current session's or names none; {} for one an earlier session left."""
        rec, current = _file_json(self.pending), current_session(self.home, self.who)
        return {} if current and isinstance(rec.get("session"), str) and rec["session"] != current else rec

    def override(self):
        """Whether the operator's `rotate now` is what asked for this rotation (a sprint has no operator to type it)."""
        return self.pending is not None and self.own_pending().get("why") == ROTATE_WHY_NOW

    def cut(self):
        """Whether the word typed in the window asked for this rotation: the one thing that cuts a running workflow."""
        if self.pending is None:
            return False
        rec, current = self.own_pending(), current_session(self.home, self.who)
        return rec.get("cut") is True and (not current or rec.get("counted") in (None, current))

    def held_until(self, now) -> float:
        """When the operator's typed `hold rotation` ends, 0.0 when none stands (a sprint has no operator to type it)."""
        rot = rotation()
        return rot.typed_until(self.typed, now) if rot is not None and self.pending is not None else 0.0

    def grant_hold(self, now) -> float:
        """The operator typed `hold rotation`: record it (typed again it starts over), withdraw an earlier `rotate now` (its mark and its
        cut) and restart the subagents' clock. The rotation keeps the reason it had before that mark, and a workflow's cue and card are
        not sent again. -> when the hold ends, 0.0 when it could not be recorded."""
        rot = rotation()
        if rot is None:
            return 0.0
        try:
            make_rotation_folder(self.typed.parent, self.runtime)
        except OSError:
            return 0.0
        until = rot.put_typed(self.typed, now)
        if not until:
            return 0.0
        rec = _file_json(self.pending)
        if rec.get("why") == ROTATE_WHY_NOW or "cut" in rec:
            was = rec.pop("was", "")
            rec = {k: v for k, v in rec.items() if k != "cut" and not (k == "why" and v == ROTATE_WHY_NOW)}
            if was and "why" not in rec:
                rec["why"] = was
            try:
                self.pending.write_text(json.dumps(rec) + "\n", encoding="utf-8")
            except OSError:
                pass
        kept = {k: v for k, v in _file_json(self.defer).items() if k in ("told", "carded", "flowed")}    # no clock and no `capped`
        with contextlib.suppress(OSError):
            if "told" in kept or "carded" in kept:
                self.defer.write_text(json.dumps(kept) + "\n", encoding="utf-8")
            else:
                self.defer.unlink()
        self.log("note", f"hold rotation granted until {clock_text(until)}")
        return until

    def lift_hold(self):
        """The typed `rotate now` ends a typed hold."""
        with contextlib.suppress(OSError):
            self.typed.unlink()

    def record(self, payload):
        """At a turn end: keep what the client says still runs. -> the tasks, or None when the payload carries no such list."""
        rot = rotation()
        tasks = rot.tasks_of(payload) if rot else None
        if tasks is not None:
            rot.write_snapshot(self.bg, str(payload.get("session_id") or ""), tasks)
        return tasks

    def tasks(self, newer_than=0.0):
        """The live items of the last snapshot, None when there is none or it is older than `newer_than` (it says nothing of now)."""
        rot = rotation()
        snap = rot.read_snapshot(self.bg) if rot else None
        return snap["tasks"] if snap and float(snap.get("at", 0)) >= newer_than else None

    def hold_now(self, tasks, now=None, rows=True):
        """Whether live subagents or workflows hold the rotation now; the deferral's log lines are written as they come. Without `rows`
        a workflow's restart row ends nothing."""
        rot = rotation()
        if rot is None or tasks is None:
            return False
        now = time.time() if now is None else now
        ready = False
        if self.pending is not None and rows:   # a sprint's hold is unchanged: its sessions run no ultracode
            try:
                ready = rot.rowed(self.state.read_text(encoding="utf-8-sig", errors="replace"), tasks)
            except OSError:
                pass
        held, lines = rot.hold(self.defer, tasks, now, self.override(), rot.defer_max(), self.cut(), ready)
        for line in lines:
            self.log("note", line)
        flows = [t for t in tasks if t["kind"] == "workflow"]
        if held and flows:
            self.card_long_workflow(rot, flows, now)
        return held

    def card_long_workflow(self, rot, flows, now):
        """A workflow holds with no cap, so a hold older than the subagent cap puts one card on the board and stays."""
        rec = _file_json(self.defer)
        cap = rot.defer_max()
        if rec.get("carded") or not rec or now - float(rec.get("first") or now) < cap:
            return
        try:
            self.defer.write_text(json.dumps({**rec, "carded": True}) + "\n", encoding="utf-8")
        except OSError:
            return
        names = ", ".join(t["command"] for t in flows)
        self.log("note", f"rotation held past {cap:g} s by {names}. One board card, still held")
        way = "Stop the sprint" if self.pending is None else "type `rotate now` in the window to cut it"
        self.card(f"rotation held: {names}", f"A rotation has been held for {cap:g} s by {names}. It rotates when the workflow returns, or {way}.")

    def card(self, title, body):
        """One decision card on the home's board; a board that does not answer changes nothing."""
        home = Path(self.sprint_root) if self.sprint_root is not None else self.bg.parent.parent
        board = home / "board" / "board.py"
        if not board.is_file():
            return
        try:
            subprocess.run([sys.executable, str(board), "add-decision", title, body, "seen=Seen"],
                           cwd=str(home.parent if home.name == ".gitos" else home), capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            pass

    def workflow_wait(self, tasks, now=None) -> str:
        """The cue a managed session is given the first time its due rotation waits on a workflow, once for each new one: let it finish,
        or write the inventory row that brings it back; "" otherwise."""
        flows = [t for t in tasks or [] if t["kind"] == "workflow"]
        if not flows or not self.hold_now(tasks, now):
            return ""
        rec = _file_json(self.defer)
        told, ids = set(rec.get("told") or []), {t["id"] for t in flows}
        if ids <= told:
            return ""
        try:
            self.defer.write_text(json.dumps({**rec, "told": sorted(told | ids)}) + "\n", encoding="utf-8")
        except OSError:
            return ""
        return (f"gitos compact_restore: a rotation of this window is due. It waits for {', '.join(t['command'] for t in flows)}. Choose one. "
                f"Start no other workflow or agent, because a new one is refused. To carry on here instead, the operator types `{HOLD_WORD}`. (a) It is close to finishing: leave it running. When it returns, record its result in "
                f"{self.state} and end your turn. The rotation waits for it, with no cap. (b) It is not. In {self.state}, write one "
                "`Background inventory` row per running workflow, with these fields. Kind: `workflow`. `order/slice`: the workflow's name. `worktree` and `branch`: those "
                "of each agent that edits files. `still valid if`: what has finished and what remains. `command`: the script path, the run id "
                "and where its journal is. `command` also holds the instruction that restarts the remaining work. Then end your turn. The rotation goes ahead "
                "and cuts the workflow. A workflow cannot be resumed by its run id from another session. So the row must say how to run what is left.")

    def state_digest(self):
        """The sha256 of the resume or state file's text, or None when there is no file or nothing in it (nothing to read back)."""
        try:
            text = self.state.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            return None
        return hashlib.sha256(text.encode("utf-8")).hexdigest() if text.strip() else None

    def read_back_current(self):
        """Whether the file as it stands was read back for this rotation (WO-261): the record names this content, and was made no more
        than READ_BACK_MAX_AGE_S before the signal (or the check was waived for it)."""
        digest = self.state_digest()
        if digest is None:
            return True
        rec = _file_json(self.readback)
        if rec.get("sha") != digest:
            return False
        try:
            signed = self.signal.stat().st_mtime
        except OSError:
            signed = time.time()
        return bool(rec.get("waived")) or signed - float(rec.get("at") or 0) <= READ_BACK_MAX_AGE_S

    def record_read_back(self, **extra):
        """Keep that the file as it stands now was read back (`extra`: `waived`). The count of refusals stays. -> True when written."""
        rec = {"refused": int(_file_json(self.readback).get("refused") or 0), "sha": self.state_digest(), "at": time.time(), **extra}
        try:
            make_rotation_folder(self.readback.parent, self.runtime)
            self.readback.write_text(json.dumps(rec) + "\n", encoding="utf-8")
            return True
        except OSError:
            return False

    def read_back_blocker(self, ask):
        """-> ("readback", why) when the session is to be sent back for its read-back, else ("", ""). Only the `Stop` hook asks (`ask`):
        it can tell the session, at most NUDGE_MAX times. A driver's refusal would be told to nobody, so it only logs. `rotate now` and
        the cap let the rotation go: a stale resume is better than a stuck window."""
        if self.read_back_current():
            return "", ""
        if self.override():
            self.log("note", f"rotating without a read-back of {self.state.name}: rotate now")
            return "", ""
        if ask and int(_file_json(self.readback).get("refused") or 0) < rotation().NUDGE_MAX:
            return "readback", f"{self.state.name} as it stands was not read back"
        self.log("note", f"read-back skipped: rotating although {self.state.name} as it stands was not read back")
        self.record_read_back(waived=True)
        return "", ""

    def holding(self, tasks, now=None, rows=True):
        """-> ("", "") when nothing holds this rotation now, else (why, text), judged in this order: `hold` (the operator's typed `hold
        rotation`), `defer` (subagents in flight or a workflow running), `dirty` (uncommitted builder work, read from git). `tasks` is
        the client's list, or None when there is none: the checkpoint's subagent rows and the workflows the last turn end saw then
        stand in for it, so no answer is never read as nothing running. The forced close asks without `rows`: there a listed workflow
        holds whatever restart row it has (the typed `rotate now` still cuts it), and that answer writes no hold record."""
        rot = rotation()
        if rot is None:
            return "", ""
        now = time.time() if now is None else now
        until = self.held_until(now)
        if until:
            return "hold", f"the operator holds the rotation until {clock_text(until)}"
        held_tasks = tasks if tasks is not None else self.row_tasks()
        if tasks is None:     # no current list: a workflow the last turn end saw still holds (a checkpoint row never does: with no cap a stale one would hold for ever)
            held_tasks = [*(held_tasks or []), *[t for t in (self.tasks() or []) if t["kind"] == "workflow"]]
        flows = [t for t in held_tasks or [] if t["kind"] == "workflow"]
        # a record written without `rows` would restart the subagents' clock at the next check that reads the restart rows
        if (flows and not rows and not (self.override() and self.cut())) or self.hold_now(held_tasks, now, rows):
            subs = [t for t in held_tasks if t["kind"] == "subagent"]
            if flows:
                return "defer", (f"workflow(s) still running ({', '.join(t['command'] for t in flows)})"
                                 + (f" and {len(subs)} agent(s) in flight" if subs else ""))
            return "defer", f"{len(subs)} agent(s) are still in flight ({rot.orders_text(subs)})"
        items = self.dirty_items(rot, now)
        if items is not None:
            return "dirty", rot.held_by(items)
        return "", ""

    def blocker(self, tasks="snapshot", ask=False, now=None):
        """-> ("", "") when the signal file may stand, else (why, text): what `holding` says (`hold`, `defer`, `dirty`), `inventory`
        (rows missing) or, for the hook (`ask`), `readback` (`read_back_blocker`)."""
        rot = rotation()
        if rot is None:
            return "", ""
        if tasks == "snapshot":
            try:
                tasks = self.tasks(self.signal.stat().st_mtime - 2)
            except OSError:
                tasks = None
        why, text = self.holding(tasks, now)
        if why:
            return why, text
        try:
            text = self.state.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            text = ""
        bad = rot.inventory_problems(text, tasks)
        if bad:
            return "inventory", "; ".join(bad[:4]) + (f" (+{len(bad) - 4} more)" if len(bad) > 4 else "")
        return self.read_back_blocker(ask)

    def row_tasks(self):
        """With no live list (a client that sends none, or a snapshot older than the signal): the checkpoint's `subagent` rows that
        `rotation_gate.plan` calls `redispatch` (order open, worktree there, no hand-back, branch unmerged), as the live subagents they are
        taken for. A live list, when present, is never replaced by these."""
        home = Path(self.sprint_root) if self.sprint_root is not None else self.bg.parent.parent
        try:
            root = (_home_root(str(home)) or (home, home.parent))[1]
            return [{"id": f"row:{v['row'].get('order', '')}:{v['row'].get('worktree', '')}", "kind": "subagent",
                     "description": v["row"].get("order", ""), "command": "", "agent_type": ""}
                    for v in inventory_plan(home, self.state, root) if v["verdict"] == "redispatch" and v["row"].get("kind", "").lower() == "subagent"]
        except Exception:  # noqa: BLE001 -- a row that cannot be read holds nothing
            return []

    def builder_work(self, rot, home):
        """`rotation_gate.dirty_worktrees` for this window. A worktree list that cannot be read holds a managed window's rotation, as an
        unreadable status does; a sprint reads it as no work."""
        items = rot.dirty_worktrees(None, home, self.sid)
        if items is None:
            return [rot.unlisted(home)] if self.pending is not None else []
        return items

    def dirty_items(self, rot, now):
        """The dirty builder worktrees that hold the rotation now, or None when nothing does. A managed window's hold ends a cap after the
        last change of their files; a sprint's does not. One board card per hold, once the hold is past the defer cap (a board that does
        not answer changes nothing)."""
        home = Path(self.sprint_root) if self.sprint_root is not None else self.bg.parent.parent
        items = self.builder_work(rot, home)
        managed = self.pending is not None
        held, lines, card = rot.dirty_hold(self.dirty, items, now, self.override(), rot.defer_max(), managed)
        for line in lines:
            self.log("note", line)
        if card:
            if rot.is_unlisted(items):
                fault = items[0]["fault"]
                title = rot.held_by(items)
                why = f"the worktree list cannot be read{f' ({fault})' if fault else ''}, so uncommitted work cannot be ruled out"
                fix = f" (correct {home / 'worktrees.json'})" if fault else ""
                ends = f"The hold ends when the list can be read again{fix}. Typing `{ROTATE_WORD}` in the window ends it at once."
            else:
                title = f"uncommitted work in {', '.join(i['name'] for i in items)}"
                why = f"a builder worktree has uncommitted work ({rot.dirty_text(items)})"
                ends = (f"The hold ends {rot.defer_max():g} s after the last change to those files, or when they are committed or removed. "
                        f"Typing `{ROTATE_WORD}` in the window ends it at once." if managed else
                        "The hold stays until the builder commits and hands back, or you type `rotate now`.")
            self.card(f"rotation held: {title}", f"A rotation has been held for {rot.defer_max():g} s because {why}. {ends}")
        return items if held else None

    def waits(self, payload, now=None) -> str:
        """For the status line (read only): what holds this rotation now, in the words the line prints (`held until HH:MM (reason)`, or
        `held while <workflow> runs` or `held while the worktree list cannot be read`), "" when nothing does. The holds are read in `holding`'s
        order."""
        rot = rotation()
        if rot is None:
            return ""
        now = time.time() if now is None else now
        until = self.held_until(now)
        if until:
            return f"held until {clock_text(until)} (you typed `{HOLD_WORD}`)"
        return self.deferral_wait(rot, payload, now) or self.uncommitted_wait(rot, now)

    def deferral_wait(self, rot, payload, now) -> str:
        """The subagents' or workflow's part of `waits`. A deferral's record is dropped only when a ROTATE or a task list is next judged,
        so it can outlive the work: it stands only while the list in `payload` (with none, a checkpoint row or a workflow last seen)
        names a subagent or a workflow that `rotation_gate.hold` would still hold for."""
        rec = _file_json(self.defer)
        if not self.defer.is_file() or rec.get("capped"):
            return ""
        live = rot.tasks_of(payload)
        if live is None:
            live = self.row_tasks() + [t for t in self.tasks() or [] if t["kind"] == "workflow"]
        live = [t for t in live if t["kind"] in ("subagent", "workflow")]
        flows = [t for t in live if t["kind"] == "workflow"]
        subs = [t for t in live if t["kind"] != "workflow"]
        if self.override() and (self.cut() or not flows):
            return ""
        try:
            if flows and rot.rowed(self.state.read_text(encoding="utf-8-sig", errors="replace"), live):
                flows = []                      # a workflow with its restart row holds nothing
        except OSError:
            pass
        if flows:
            return f"held while {', '.join(t['command'] for t in flows)} {'runs' if len(flows) == 1 else 'run'}"
        if not subs:
            return ""
        since = now if rec.get("flowed") else float(rec.get("since", now))     # after a workflow the clock starts at the next check
        end = since + rot.defer_max()
        return f"held until {clock_text(end)} ({len(subs)} agent(s) running)" if now < end else ""

    def uncommitted_wait(self, rot, now) -> str:
        """The uncommitted work's part of `waits`: the tree is read again, since the hold's record can outlive the work."""
        if self.dirty.is_file() and not self.override() and (items := self.builder_work(rot, self.home)):
            if rot.is_unlisted(items):
                return f"held while the worktree list cannot be read{' (worktrees.json is not valid)' if items[0]['fault'] else ''}"
            end = rot.dirty_ends(items, now, rot.defer_max())
            if now < end:
                return f"held until {clock_text(end)} (uncommitted work in {', '.join(i['name'] for i in items[:6])})"
        return ""

    def refuse(self, why, text):
        """Remove the rotation signal, log it, and -> how many times the session has now been sent back for this (the hook nudges at most
        NUDGE_MAX times)."""
        try:
            self.signal.unlink()
        except OSError:
            pass
        path, key = (self.readback, "refused") if why == "readback" else (self.nudge, "n")     # the read-back has its own count
        rec = _file_json(path) if why == "readback" else {}
        n = int(_file_json(path).get(key) or 0) + 1
        try:
            make_rotation_folder(path.parent, self.runtime)
            path.write_text(json.dumps({**rec, key: n}) + "\n", encoding="utf-8")
        except OSError:
            pass
        self.log("note", f"rotation refused ({why}): {text}")
        return n

    def clear_nudges(self):
        try:
            self.nudge.unlink()
        except OSError:
            pass
        rec = _file_json(self.readback)
        if rec.get("refused"):                  # the signal stands: the next rotation counts its own refusals
            try:
                self.readback.write_text(json.dumps({**rec, "refused": 0}) + "\n", encoding="utf-8")
            except OSError:
                pass


def refusal_text(gate, why, text, sprint=False):
    rot = rotation()
    if why == "readback":
        fix = f"Now {read_back_ask(gate.home, gate.state, gate.who)} Then write {gate.signal} again"
    elif why == "hold":
        fix = f"Carry on with your work: the rotation is asked for again after that. Only the operator typing `{ROTATE_WORD}` ends the hold sooner"
    elif why == "dirty" and text.startswith(rot.UNREAD):
        fix = (f"correct what keeps it from being read ({Path(gate.home) / 'worktrees.json'} when the reason names that file, else what git "
               f"reports), then write {gate.signal} again. The operator's `{ROTATE_WORD}` overrides")
    else:
        fix = (f"wait for them. Their hand-back wakes you. Then checkpoint {gate.state} and write {gate.signal} again" if why == "defer" else
               f"let the builder commit and hand back (never close over its worktree), then write {gate.signal} again. The operator's `rotate now` overrides" if why == "dirty" else
               f"add the rows to the `{rot.INVENTORY_HEADING}` section of {gate.state} (one row per background item: kind, order, worktree, branch, last commit, "
               f"model, effort, still valid if, and for a watcher or a run its command), then write {gate.signal} again")
    kept = ("Do not tell the operator anything. A subagent or a running workflow is never cut off by a rotation" if sprint else
            f"A rotation never cuts a reply. A running workflow is cut only by the operator's typed `{ROTATE_WORD}` or over its restart rows, "
            f"and a subagent only past its hold or after `{ROTATE_WORD}`")
    return (f"gitos compact_restore: the rotation was refused and {gate.signal.name} removed: {text}. {fix}. "
            f"{kept} (references/orchestrator/checkpoint.md).")


def snapshot_stop(payload):
    """At every turn end of a managed window or a sprint session: the snapshot of the background work. Never raises."""
    try:
        gate = stop_gate(payload)
        if gate is not None:
            gate.record(payload)
    except BaseException:
        pass


def stop_gate(payload):
    """The RotationGate of the window or sprint session this `Stop` belongs to, or None (an ordinary window, no home)."""
    role = managed_role() if not in_sprint() else ""
    if not role and not in_sprint():
        return None
    found = locate(payload)
    if found is None:
        return None
    if in_sprint():
        gate = RotationGate.sprint(sprint_home(found[0]), sprint_id())
        gate.home = found[0]            # a named sprint's ledger is its worktree's, its sprint files are in the main home
        return gate
    return RotationGate.managed(found[0], role) if managed_driver_alive() else None


def rotation_refusal_output(payload):
    """The `Stop` JSON that sends a session back when it wrote its rotation signal while subagents or a workflow run or its checkpoint
    lacks an inventory row. Runs even on a continuation (`stop_hook_active`): the turn that writes the signal is that continuation. The signal
    is always removed (the drivers check the same thing); the session is sent back at most NUDGE_MAX times, then left refused."""
    gate = stop_gate(payload)
    if gate is None or not gate.signal.exists():
        return None
    tasks = gate.record(payload)
    why, text = gate.blocker(tasks if tasks is not None else "snapshot", ask=True)
    if not why:
        gate.clear_nudges()
        return None
    n = gate.refuse(why, text)
    if why == "inventory" and n > rotation().NUDGE_MAX:
        return None
    return json.dumps({"hookSpecificOutput": {"hookEventName": STOP_EVENT, "additionalContext": refusal_text(gate, why, text, in_sprint())}}, ensure_ascii=False)


def sprint_rotation_text(lead, home, sid, reason):
    """What a sprint session is told when its window must rotate: the steps (hold for a live subagent, checkpoint STATE.md with the inventory,
    write ROTATE with `reason`, end the session), after `lead`, the sentence that says why (the second compaction, or the context backstop)."""
    inventory = rotation().INVENTORY_HEADING if rotation() else "Background inventory"
    state = sprint_dir(sprint_home(home), sid) / STATE_REL.name
    return (f"{lead}: first, a subagent or workflow of yours that is still running holds the rotation (it is never cut "
            f"off). Wait for its hand-back and start no other workflow. Then continue. Then checkpoint {state} (never RESUME.md). Give the checkpoint a "
            f"`{inventory}` section, one row per subagent, workflow, watcher or run "
            f"still going. The rotation is refused without that section. Then, before the signal, {read_back_ask(home, state, f'sprint {sid}'.rstrip())} "
            f"The rotation is refused without it. Then write {sprint_dir(sprint_home(home), sid) / 'ROTATE'} (one line, the "
            f"reason: {reason}) and end the session. Do not tell the operator a "
            "fresh window is ready: the sprint driver starts the next one "
            "(references/orchestrator/sprint.md, Rotation).")


# ------------------------------------------------------------------------------------------------ the context backstop (WO-204)
def _tokens_of(usage):
    """The context a request carried: its `input + cache_creation + cache_read` tokens (what the client itself counts as the window's use), or 0."""
    return sum(v for k, v in usage.items() if k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
               and isinstance(v, int) and not isinstance(v, bool))


def transcript_context(path):
    """The context size a session's transcript ends with: the last request's tokens (`_tokens_of`), or, when a compaction record is
    the newer line, what the compaction kept (`postTokens`). -> tokens, or None (no path, no readable file, nothing usable in the last
    CONTEXT_TAIL_BYTES). A subagent's own rows (`isSidechain`) and a row with no usage are not the window's. Only the file's end is read."""
    try:
        size = os.path.getsize(path)
    except (OSError, TypeError, ValueError):
        return None
    for span in CONTEXT_TAIL_BYTES:
        try:
            with open(path, "rb") as fh:
                fh.seek(max(0, size - span))
                lines = fh.read().splitlines()
        except OSError:
            return None
        for raw in reversed(lines[1:] if size > span else lines):          # the first line of a cut read is a fragment
            if b'"usage"' not in raw and b"compact_boundary" not in raw:
                continue
            try:
                row = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(row, dict) or row.get("isSidechain"):
                continue
            if row.get("subtype") == "compact_boundary":
                kept = (row.get("compactMetadata") or {}).get("postTokens")
                if isinstance(kept, int) and not isinstance(kept, bool) and kept > 0:
                    return kept
                continue
            message = row.get("message")
            usage = message.get("usage") if row.get("type") == "assistant" and isinstance(message, dict) else None
            if isinstance(usage, dict) and _tokens_of(usage) > 0:
                return _tokens_of(usage)
        if size <= span:
            break
    return None


def last_auto_compaction(path):
    """-> (the context the newest automatic compaction in the transcript's end ran at, that record's mark), (0, "") when there is none."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            fh.seek(max(0, size - CONTEXT_TAIL_BYTES[1]))
            lines = fh.read().splitlines()
    except (OSError, TypeError, ValueError):
        return 0, ""
    for raw in reversed(lines):
        if b"compact_boundary" not in raw:
            continue
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(row, dict) or row.get("isSidechain") or row.get("subtype") != "compact_boundary":
            continue
        meta = row.get("compactMetadata") or {}
        pre = meta.get("preTokens")
        if meta.get("trigger") == "auto" and isinstance(pre, int) and not isinstance(pre, bool) and pre > 0:
            return pre, str(row.get("uuid") or pre)
    return 0, ""


def session_window(gate, payload, session, path, launch, tokens):
    """The compaction window a managed session really runs with -> (window, the model's window, the mark of the compaction read). No
    hook field names it, so it is read from what the session does, under `context_window.context_window_size` (the model's window):
    an automatic compaction above the launch value shows a larger one; a context above it with no compaction shows the same; a later
    automatic compaction at or below it withdraws that. Without the field: the launch value, and no model window."""
    cw = payload.get("context_window")
    size = cw.get("context_window_size") if isinstance(cw, dict) else None
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
        return launch, 0, ""
    size = max(size, launch)
    old = _file_json(gate.ctx)
    held, seen = (int(old.get("window") or 0), str(old.get("mark") or "")) if old.get("session") == session else (0, "")
    pre, mark = last_auto_compaction(path)
    if pre > launch:
        window = min(size, pre + COMPACT_MARGIN)
        return (window if tokens <= window else size), size, mark
    if held > launch and held >= tokens and not (pre and mark != seen):
        return held, size, mark
    return (size if tokens > launch else launch), size, mark


def note_drift(gate, payload, rec):
    """A model or effort changed in the session (`/model`, `/effort`) is said once in the log. No settings file is written: a rotation
    comes back with the saved settings, and the fresh session's prompt names them. A sprint launched from a managed window inherits
    that window's markers, so it is told nothing."""
    started = [] if in_sprint() else os.environ.get(STARTED_ENV, "").split()
    sup = _sibling("gitos_supervisor")
    if len(started) < 2 or sup is None:
        return
    model, effort = started[:2]
    seen, level = payload.get("model"), payload.get("effort")
    level = level.get("level") if isinstance(level, dict) else None
    now_model = seen if isinstance(seen, str) and seen and not sup.same_model(seen, model) else model
    now_effort = level if isinstance(level, str) and level else effort
    drift = "" if (now_model, now_effort) == (model, effort) else f"{now_model}/{now_effort}"
    if drift == (rec.get("drift") or ""):
        return
    if drift:
        gate.log("note", f"the session runs {drift}. The session was started with {model}/{effort}: a rotation comes back with the saved settings")
    rec["drift"] = drift
    try:
        gate.ctx.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    except OSError:
        pass


def context_status(ctx_file):
    """{tokens, window, pct, at} of the context record a turn end left (what the board and a later reader show), or None."""
    rec = _file_json(ctx_file)
    if not isinstance(rec.get("tokens"), int) or isinstance(rec.get("tokens"), bool):
        return None
    return {k: rec.get(k) for k in ("tokens", "window", "pct", "at")}


def note_context(gate, session, tokens, window, bad="", mark=""):
    """Keep the session's context size where a later reader finds it (`gate.ctx`, rewritten at every turn end) and log it, bounded: one line when
    the session first reports, one each time the size moves to another tenth of the window, one when it cannot be read. -> the record."""
    old = _file_json(gate.ctx)
    same = old.get("session") == session
    pct = round(100 * tokens / window) if tokens is not None and window else None
    rec = {"session": session, "tokens": tokens, "window": window or None, "pct": pct, "band": None if pct is None else pct // 10, "at": int(time.time()),
           "asked": int(old.get("asked") or 0) if same else 0, "bad": bad, "mark": mark, "drift": (old.get("drift") or "") if same else ""}
    try:
        gate.ctx.parent.mkdir(parents=True, exist_ok=True)
        gate.ctx.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    except OSError:
        pass
    if not same or old.get("band") != rec["band"] or old.get("bad") != bad:
        if tokens is None:
            gate.log("note", f"context unreadable: {bad}")
        else:
            gate.log("note", f"context {tokens} tokens of {window} ({pct}%)")
    return rec


def pending_stands(pending, session):
    """Whether a pending record is not to be written over: this session's, or one with no session (the board's `rotate now`)."""
    return pending.is_file() and _file_json(pending).get("session") in (None, session)


def context_backstop(payload):
    """WO-204. At the turn end of a managed window or a sprint session: read the context size from the transcript the `Stop` payload names,
    keep it (`note_context`), and past ROTATE_PERCENT of the window (`window_tokens`, in a managed window `session_window`) once the session has compacted ROTATE_AT times, or past
    BACKSTOP_PERCENT of it whatever the count (the safety net), start the rotation (WO-215): a managed window is marked pending (`managed_rotation_output` asks for it in this same turn end, held for a live
    subagent as ever), a sprint session is asked directly (at most MANAGED_ASK_MAX times, held for a live subagent). It needs no compaction to
    have happened. From ROTATE_DUE_AT compactions a managed window is marked whatever the size, also when it cannot be read.
    -> the `Stop` JSON for a sprint session's ask, else None. Never raises."""
    try:
        gate, session = stop_gate(payload), payload.get("session_id")
        found = locate(payload)
        if gate is None or found is None or not isinstance(session, str) or not session:
            return None
        window, source = window_tokens(found[0])
        launch, size, mark = window, 0, ""
        old = _file_json(gate.ctx)
        old = old if old.get("session") == session else {}
        if (not in_sprint() and compactions(found[1], session) >= ROTATE_DUE_AT and not gate.signal.exists()
                and not pending_stands(gate.pending, session) and note_managed_rotation(found[0], managed_role(), session)):
            gate.log("note", f"{ROTATE_DUE_AT} compactions: rotation marked pending, whatever the context size")
        pct = ROTATE_PERCENT if compactions(found[1], session) >= ROTATE_AT else BACKSTOP_PERCENT
        path = payload.get("transcript_path")
        tokens = transcript_context(path) if isinstance(path, str) and path else None
        if tokens is None:
            rec = note_context(gate, session, None, max(int(old.get("window") or 0), window),
                               "the Stop payload names no transcript" if not path else "no request usage at the end of the transcript", old.get("mark") or "")
            note_drift(gate, payload, rec)
            return None
        if not in_sprint() and source == WINDOW_ENV:
            window, size, mark = session_window(gate, payload, session, path, launch, tokens)
            held = int(old.get("window") or launch)
            if abs(window - held) > COMPACT_MARGIN:          # said once per conclusion, not for every compaction's few tokens
                gate.log("note", f"this session runs a larger window than it was started with ({launch}): {window} tokens. A rotation comes "
                                 "back with the saved size, so save it on the board to keep it" if window > launch else
                                 f"this session is back to the window it was started with ({launch} tokens)")
        rec = note_context(gate, session, tokens, window, mark=mark)
        note_drift(gate, payload, rec)
        if size:                              # the model's window is known: a session at 98 % of it rotates, however large its compaction window
            pct = min(pct, size * 98 // window)
        if tokens * 100 < window * pct or gate.signal.exists():
            return None
        why = (f"context {tokens} tokens is past the budget of {window * pct // 100} ({pct}% of the {window}-token window"
               + (f", after {ROTATE_AT} compactions)" if pct == ROTATE_PERCENT else ")"))
        if not in_sprint():
            pending = gate.pending
            if not pending_stands(pending, session) and note_managed_rotation(found[0], managed_role(), session, ROTATE_WHY_CONTEXT):
                gate.log("note", f"{why}: rotation marked pending")
            return None
        sid = sprint_id()
        if any((sprint_dir(sprint_home(found[0]), sid) / name).exists() for name in SPRINT_SIGNALS) or driver_gone():
            return None
        tasks = gate.record(payload)
        if tasks is not None and gate.hold_now(tasks):
            return None
        if rec["asked"] >= MANAGED_ASK_MAX:
            return None
        rec["asked"] += 1
        gate.ctx.write_text(json.dumps(rec) + "\n", encoding="utf-8")
        gate.log("note", f"{why}: the session is asked to rotate ({rec['asked']} of {MANAGED_ASK_MAX})")
        return json.dumps({"hookSpecificOutput": {"hookEventName": STOP_EVENT, "additionalContext": "gitos compact_restore: " + sprint_rotation_text(
            f"this sprint session's {why}, which is a rotation trigger", found[0], sid, ROTATE_WHY_CONTEXT)}}, ensure_ascii=False)
    except BaseException:
        return None


def request_rotation(home, role, source, session="", cut=False, now=None):
    """Rotate now: mark the rotation of the managed `role` window pending, so that the next `Stop` (the turn end, never mid-turn) asks the
    session for the notice, the resume checkpoint and ROTATE, exactly as the second compaction does. `source` names who asked (the log
    line); `session`, when known, binds the mark to that session. The command and the board know none: their mark names no session, so
    whichever session of the window next ends a turn takes it. A record already pending is marked `rotate now` whatever its count, and
    keeps the count for the session it was made in; another session starts from none. `was` keeps the reason the mark replaces. The mark
    ends a subagents' hold and one on uncommitted work. A running workflow holds all the same, and so does a typed `hold rotation`: only `cut` (the word `rotate now` typed in the window, never the board or the command) rotates over the one and
    lifts the other. Writes nothing for a window whose driver is not running. -> (True, sentence) or (False, why not)."""
    if role not in MANAGED_RESUME:
        return False, f"no managed role {role!r}"
    if window_running(home, role) is None:
        return False, f"no managed {role} window is running for this home, so nothing was marked"
    gate = RotationGate.managed(home, role)
    if cut:
        gate.lift_hold()
    if managed_file(home, "ROTATE", role).exists():
        return False, f"the {role} window is already rotating"
    flows = [t for t in gate.tasks() or [] if t["kind"] == "workflow"]
    held = gate.held_until(time.time() if now is None else now)
    pending = managed_file(home, "ROTATE-PENDING", role)
    old = _file_json(pending) if pending.is_file() else None
    owner = (old or {}).get("session") or (old or {}).get("counted")
    if session and owner and owner != session:
        old = None                              # a leftover of an earlier session: this one counts from the start
    elif old is not None and old.get("session") and not session:     # the session may be gone (`/clear`): the mark is not left on it
        old = {**{k: v for k, v in old.items() if k != "session"}, "counted": old["session"]}
    if old is not None and old.get("why") == ROTATE_WHY_NOW and (old.get("cut") or not cut):
        if not session:
            try:
                pending.write_text(json.dumps(old) + "\n", encoding="utf-8")
            except OSError as e:
                return False, f"could not mark the rotation ({e.__class__.__name__})"
        when = (f"after {clock_text(held)}, when `{HOLD_WORD}` ends" if held else
                "when the running workflow returns" if flows and not gate.cut() else "at the next turn end")
        return False, f"a rotation of the {role} window is already pending: it happens {when}"
    deferred, uncommitted = "since" in _file_json(gate.defer), gate.dirty.is_file() and not _file_json(gate.dirty).get("released")
    was = ROTATE_WHY_ASKED if old is None else old.get("was") if old.get("why") == ROTATE_WHY_NOW else old.get("why")
    rec = {**(old or {"asked": 0}), "why": ROTATE_WHY_NOW, **({"was": was} if was else {}), **({"session": session} if session else {}),
           **({"cut": True} if cut else {})}
    if session:
        rec.pop("counted", None)
    try:
        pending.parent.mkdir(parents=True, exist_ok=True)
        pending.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    except OSError as e:
        return False, f"could not mark the rotation ({e.__class__.__name__})"
    over = " (a running workflow is cut)" if flows and cut else ""
    if held:
        note = "It waits for the typed hold"
        said = f"`{HOLD_WORD}` holds the {role} window until {clock_text(held)}, so it rotates after that. Type {ROTATE_WORD} in the window to rotate sooner"
    elif flows and not cut:
        note = "It waits for the running workflow"
        said = f"the {role} window rotates when the running workflow returns. Type {ROTATE_WORD} in the window to cut it"
    elif deferred:
        note = f"It overrides the deferral and happens at the next turn end{over}"
        said = f"the {role} window rotates at its next turn end, subagents in flight or not{over}"
    elif uncommitted:
        note = f"It ends the hold on uncommitted work and happens at the next turn end{over}"
        said = f"the {role} window rotates at its next turn end. The uncommitted files stay as they are{over}"
    else:
        note = f"It happens at the next turn end{over}"
        said = f"the {role} window rotates at its next turn end{over}"
    managed_note(home, role, "rotate-requested", f"rotate now asked by {source}. {note}")
    return True, said


def _take_home(argv):
    """(argv without `--home X`, the home that names or None): the commands below take the home itself (the board knows it) or a repo root."""
    out, home, i = [], None, 0
    while i < len(argv):
        if argv[i] == "--home" and i + 1 < len(argv):
            home, i = Path(argv[i + 1]).resolve(), i + 2
        else:
            out.append(argv[i])
            i += 1
    return out, home


def _command_home(argv, root_at):
    """-> (home, "") or (None, the sentence) from the argv left by `_take_home` (root at index `root_at`, default `.`)."""
    rest, home = _take_home(argv)
    if home is None:
        home = find_home(str(Path(rest[root_at] if len(rest) > root_at else ".").resolve()))
    return (home, "") if home is not None and home.is_dir() else (None, "gitos compact_restore: no gitos home found from here. Nothing was changed")


def inventory_plan(home, state_path, root, card=False):
    """The fresh window's first reading of the checkpoint's `Background inventory` (WO-200): [verdict] from `rotation_gate.plan`, each
    stale row also put on the owner board as a card when `card` (a board that does not answer changes nothing)."""
    rot = rotation()
    try:
        text = Path(state_path).read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return []
    if rot is None or not rot.parse_inventory(text)[1]:
        return []
    canary, ledger = _canary(), _sibling("ledger_index")

    def open_orders(h):
        try:
            return [r.split("|")[1].strip() for r in ledger.open_rows(Path(h))]
        except Exception:
            return []

    def notes_waiting(worktree):
        wt_home = find_home(str(worktree))
        try:
            return [f["wo"] for f in canary.open_notes_waiting(wt_home)] if wt_home is not None and canary else []
        except Exception:
            return []

    verdicts = rot.plan(text, home, root, open_orders, notes_waiting, pid_alive)
    board = Path(home) / "board" / "board.py"
    for v in verdicts if card else ():
        if v["verdict"] in ("stale", "cut") and board.is_file():
            r = v["row"]
            was = (f"a workflow for {r.get('order')} ({r.get('command')}) that was running and was cut. Check its worktrees." if v["verdict"] == "cut" else
                   f"a {r.get('kind')} for {r.get('order')} (worktree {r.get('worktree')}, branch {r.get('branch')}) that is no longer valid: {v['why']}. "
                   "It was not re-dispatched.")
            try:
                subprocess.run([sys.executable, str(board), "add-decision", f"{'cut' if v['verdict'] == 'cut' else 'stale'} background item: {r.get('order')}",
                                f"The rotation checkpoint listed {was}", "seen=Seen"], cwd=str(root), capture_output=True, timeout=60)
            except (OSError, subprocess.SubprocessError):
                pass
    return verdicts


def resume_inventory_text(home, state_path, root, card=True):
    """One line for the prompt of a fresh session after a rotation: what the inventory of the checkpoint says to do first. "" when there is
    no inventory (the prompt is then unchanged)."""
    try:
        verdicts = inventory_plan(home, state_path, root, card)
        text = rotation().plan_text(verdicts) if verdicts else ""
    except Exception:
        return ""
    if not text:
        return ""
    flat = "; ".join(" ".join(x.split()) for x in text.splitlines()).replace('"', " ").replace("'", " ")
    return (f" The checkpoint carries a background inventory, and the earlier session was rotated with this work running. Read the inventory before anything "
            f"else and act on it: {flat}. A stale or cut row is already on the board as a card.")


def inventory_command(argv):
    """`compact_restore.py inventory check|plan orchestrator|assessor|sprint [SID] [root | --home H] [--card]`: `check` tests a checkpoint's
    inventory against what the last turn end saw still running (exit 1 with the sentences when a row is missing); `plan` prints what a fresh
    window does with each row (redispatch, stale, restart, skip, follow, check), and with `--card` cards the stale ones."""
    card = "--card" in argv
    rest, _h = _take_home([a for a in argv if a != "--card"])
    if len(rest) < 2 or rest[0] not in ("check", "plan") or rest[1] not in (*MANAGED_RESUME, "sprint"):
        print("usage: compact_restore.py inventory check|plan orchestrator|assessor|sprint [SID] [root | --home H] [--card]", file=sys.stderr)
        return 2
    sprint = rest[1] == "sprint"
    sid = rest[2] if sprint and len(rest) > 2 and SPRINT_ID_RE.fullmatch(rest[2]) else ""
    home, why = _command_home([a for a in argv if a != "--card"], 3 if sprint and sid else 2)
    if home is None:
        print(why, file=sys.stderr)
        return 3
    gate = RotationGate.sprint(home, sid) if sprint else RotationGate.managed(home, rest[1])
    if rest[0] == "plan":
        root = (_home_root(str(home)) or (home, home.parent))[1]
        text = rotation().plan_text(inventory_plan(home, gate.state, root, card))
        print(text or "gitos compact_restore: no inventory rows in " + str(gate.state))
        return 0
    try:
        body = gate.state.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        body = ""
    bad = rotation().inventory_problems(body, gate.tasks())
    print("gitos compact_restore: " + ("; ".join(bad) if bad else f"the inventory in {gate.state} is complete for what is running"), file=sys.stderr if bad else None)
    return 1 if bad else 0


def read_back_command(argv):
    """`compact_restore.py read-back orchestrator|assessor|sprint [SID] [root | --home H] [--dropped N]`: the step before a rotation
    (WO-261). Prints the whole resume (a sprint: its STATE.md) with line numbers and what the ledger contradicts, and records that this
    content was read back. A later edit makes the record stale. An orchestrator RESUME on `## Notes (live)` is not printed: the command
    lists each note saved by the last recorded read-back that is gone, and records nothing until the notes are restored or `--dropped N`
    names exactly that many."""
    usage = "usage: compact_restore.py read-back orchestrator|assessor|sprint [SID] [root | --home H] [--dropped N]"
    dropped = None
    if "--dropped" in argv:
        at = argv.index("--dropped")
        value = argv[at + 1] if at + 1 < len(argv) else ""
        if not value.isdigit():
            print(usage, file=sys.stderr)
            return 2
        dropped, argv = int(value), argv[:at] + argv[at + 2:]
    rest, _h = _take_home(argv)
    if not rest or rest[0] not in (*MANAGED_RESUME, "sprint"):
        print(usage, file=sys.stderr)
        return 2
    sprint = rest[0] == "sprint"
    given = rest[1] if sprint and len(rest) > 1 and SPRINT_ID_RE.fullmatch(rest[1]) and rest[1] not in SPRINT_RESERVED_IDS else ""
    home, why = _command_home(argv, 2 if given else 1)
    if home is None:
        print(why, file=sys.stderr)
        return 3
    gate = RotationGate.sprint(sprint_home(home), given or sprint_id()) if sprint else RotationGate.managed(home, rest[0])
    with contextlib.suppress(AttributeError, ValueError):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if gate.state_digest() is None:
        print(f"gitos compact_restore: {gate.state} is not there or is empty, so there is nothing to read back")
        return 0
    lines = gate.state.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    live, saved, gone, keep, unread = False, False, [], None, ""
    orchestrator = rest[0] == "orchestrator"
    if orchestrator:
        try:
            live, saved, gone, keep = notes_compared(home, gate.state)
        except Exception as e:  # noqa: BLE001 -- said, and nothing recorded
            unread = f"{e.__class__.__name__}: {e}"
    print(f"gitos compact_restore: {gate.state}, {len(lines)} lines{' (not printed: read the file itself)' if live else ''}:")
    if not live:
        print("\n".join(f"{n:4} | {line}" for n, line in enumerate(lines, 1)))
    found = ledger_findings(home, gate.state)
    print("The ledger checks:" + ("" if found else " nothing they can see. They cannot tell whether a line is true."))
    for finding in found:
        print(f"- {finding}")
    if live and not saved:
        print("No earlier read-back saved any note, so none can be compared.")
    elif gone:
        print(f"{len(gone)} note(s) gone since the last recorded read-back, in neither {gate.state.name} nor an evidence/*-state.md file:")
        for note in gone:
            print(f"- {RESUME_BULLET_ITEM_RE.sub('', note)[:NOTE_SHOWN]}")
    if rest[0] == "orchestrator":                 # a broken owed list is not signed off as read (WO-276)
        broken, why = owed_problems(home, gate.state)
        if why:
            print(why)
        if broken:
            print("The owed list check:")
            for finding in broken:
                print(f"- {finding}")
            print("gitos compact_restore: nothing was recorded: `## Owed` is malformed. Correct it, then run this again.")
            return 1
    if unread:
        print(f"gitos compact_restore: nothing was recorded: the notes could not be compared ({unread}). If {home / MANAGED_DIR / NOTES_SAVED} "
              "is what cannot be read, delete it to compare from the resume as it stands.")
        return 1
    if live and (dropped != len(gone) if dropped is not None else gone):
        print(f"gitos compact_restore: nothing was recorded: {len(gone)} note(s) are gone. Restore them, or, when every one was dropped or "
              f"reworded on purpose, run this again with `--dropped {len(gone)}`." if gone else
              f"gitos compact_restore: nothing was recorded: no note is gone, so `--dropped {dropped}` is wrong. Run this again without it.")
        return 1
    try:
        if keep is not None:
            put_record(gate.readback.with_name(NOTES_SAVED), json.dumps(keep) + "\n")
    except OSError as e:
        print(f"gitos compact_restore: nothing was recorded: the notes could not be saved ({e})", file=sys.stderr)
        return 1
    if not gate.record_read_back():
        print(f"gitos compact_restore: the read-back could not be recorded in {gate.readback}", file=sys.stderr)
        return 1
    print(f"Recorded as read back, {'the file as it stands' if live else 'exactly as printed above'}. Judge each line against the ledger and "
          "git. If you change anything, run this again.")
    if not sprint and (marked := mark_records_read(home, rest[0])):
        print(f"{marked} record(s) of a forced close marked read.")
    return 0


def rotate_command(argv):
    """`compact_restore.py rotate ROLE [root | --home H]`: mark the rotation of one managed window pending (the typed command a session runs,
    and what the board's Rotate now button calls). The rotation itself happens at the window's next turn end."""
    rest, _h = _take_home(argv)
    if not rest or rest[0] not in MANAGED_RESUME:
        print(f"usage: compact_restore.py rotate {'|'.join(MANAGED_RESUME)} [root | --home H]", file=sys.stderr)
        return 2
    home, why = _command_home(argv, 1)
    if home is None:
        print(why, file=sys.stderr)
        return 3
    ok, text = request_rotation(home, rest[0], "the rotate command")
    print(f"gitos compact_restore: {text}", file=None if ok else sys.stderr)
    return 0 if ok else 1


def windows_command(argv):
    """`compact_restore.py windows [root | --home H]`: the state of both managed windows as one JSON object (what the board reads)."""
    home, why = _command_home(argv, 0)
    if home is None:
        print(why, file=sys.stderr)
        return 3
    print(json.dumps({"windows": {r: window_status(home, r) for r in MANAGED_RESUME}}))
    return 0


def pid_alive(pid) -> bool:
    """Whether a process with this pid is running now. (`os.kill(pid, 0)` would terminate it on Windows, so it is not used there.)"""
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        h = k32.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ctypes.get_last_error() == 5          # access denied: it exists
        try:
            code = wintypes.DWORD(0)
            return bool(k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259     # STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _win_process(pid, access):
    """(kernel32, a handle on process `pid` with `access`, or None when it cannot be opened). The caller closes the handle."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.GetProcessTimes.restype = wintypes.BOOL
    k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    k32.TerminateProcess.restype = wintypes.BOOL
    k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    return k32, k32.OpenProcess(access, False, pid)


def _win_created(k32, handle):
    """The creation time (FILETIME) of the process `handle` is open on, as a number; None when it cannot be read."""
    import ctypes
    from ctypes import wintypes
    created, left, kernel, user = (wintypes.FILETIME() for _ in range(4))
    if not k32.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(left), ctypes.byref(kernel), ctypes.byref(user)):
        return None
    return (created.dwHighDateTime << 32) | created.dwLowDateTime


def process_start(pid) -> str:
    """When the process with this pid started, as an opaque string that is the same for as long as that process runs and differs
    for the next process that gets the pid: the creation time (`GetProcessTimes`) on Windows, field 22 of `/proc/<pid>/stat`, else
    `ps -o lstart=`. "" when it cannot be read (no such process, no access, no tool): a record then falls back to the pid alone."""
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return ""
    if sys.platform == "win32":
        k32, h = _win_process(pid, 0x1000)               # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            made = _win_created(k32, h)
            return "" if made is None else str(made)
        finally:
            k32.CloseHandle(h)
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
        return stat[stat.rindex(")") + 2:].split()[19]   # field 22 (the fields after `comm` start at field 3)
    except (OSError, ValueError, IndexError):
        pass
    try:
        out = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    return " ".join(out.split())


def record_alive(rec) -> bool:
    """Whether the process a record names (`{"pid": N, "start": ...}`: a claim, the exclusive marker, a lock) is still that process:
    the pid is running and, when the record carries a `start`, the process now has that start time (a reused pid is another
    process, so the record is dead). A record without a readable `start`, or a start that cannot be read now, is judged by the pid."""
    pid = rec.get("pid") if isinstance(rec, dict) else None
    if not pid_alive(pid):
        return False
    start = rec.get("start")
    if not isinstance(start, str) or not start:
        return True
    now = process_start(pid)
    return not now or now == start


# A parent number alone proves no parentage: Windows keeps it after the parent ends and gives it to a later process, so a walk by
# number takes an old, unrelated process for a child of the new one. `taskkill /T` walks by number alone. Everything that ends a
# process tree goes through these.
def process_created(pid):
    """When the process with this pid was created, as a number (`process_start`'s one source, so two of them compare); None when it
    cannot be read."""
    text = process_start(pid)
    if text.isdigit():
        return int(text)
    try:
        return int(time.mktime(time.strptime(text, "%a %b %d %H:%M:%S %Y")))      # the `ps -o lstart=` form
    except (ValueError, OverflowError):
        return None


def real_descendants(pid, table, born=None, created=process_created):
    """{pid: (image name, creation time)} of the processes below `pid` in `table` ({pid: (parent pid, image name)}) that are really
    its own, each after its parent. A child was created at or after its parent (`born`: `pid`'s own creation time, read when not
    given); one whose creation time cannot be read is left out, with what hangs below it. Times are read for candidates only."""
    found, todo = {}, [(pid, created(pid) if born is None else born)]
    while todo:
        cur, since = todo.pop(0)
        if since is None:
            continue
        for p, (parent, name) in table.items():
            if parent == cur and p != pid and p not in found:
                made = created(p)
                if made is not None and made >= since:
                    found[p] = (name, made)
                    todo.append((p, made))
    return found


def end_process(pid, born=None):
    """End process `pid` only while it is still the one created at `born`, compared here, right before the end (on Windows on the
    same handle that ends it, so nothing can take the number in between). `born` None: the caller started or recorded this very
    process. -> True when it was told to end."""
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return False
    if sys.platform != "win32":
        if born is not None and process_created(pid) != born:
            return False
        try:
            os.kill(pid, 9)
        except OSError:
            return False
        return True
    k32, h = _win_process(pid, 0x1001)                   # PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    try:
        if born is not None and _win_created(k32, h) != born:
            return False
        return bool(k32.TerminateProcess(h, 1))
    finally:
        k32.CloseHandle(h)


def end_tree(pid, born=None, table=None, created=process_created):
    """End `pid` and the processes really below it (`real_descendants`), each compared again right before its end. `born`: the
    creation time the caller recorded for `pid`, and then nothing is ended when the number is no longer that process's; None: the
    caller holds the process it started, so the number is its own. -> [(pid, image name)] of those ended."""
    if born is not None and created(pid) != born:
        return []
    table = process_table() if table is None else table
    since = created(pid) if born is None else born
    below = real_descendants(pid, table, since, created) if since is not None else {}
    order = [(pid, table.get(pid, (0, "?"))[1], since)] + [(p, name, made) for p, (name, made) in below.items()]     # parents first
    order.sort(key=lambda e: e[0] == os.getpid())        # a caller inside the tree goes last, so that the rest are still ended
    return [(p, name) for p, name, made in order if end_process(p, made)]


def ended_text(ended):
    """The log form of `end_tree`'s result: `<pid> <image name>, ...` (the record it goes into carries the time)."""
    return ", ".join(f"{p} {name}" for p, name in ended)


def load_json(path):
    """The JSON in `path` (UTF-8, a BOM allowed) of a file another process may be writing or holding open, read again (bounded, a short
    jittered pause) while the read is denied (a Windows sharing violation) or the text does not parse yet. FileNotFoundError at once; the
    last PermissionError or ValueError when it stays so. The one reader the hooks use for the sprints' shared files (claims, markers)."""
    denied = parsed = 0
    while True:
        try:
            return json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except PermissionError:
            denied += 1
            if denied >= DENIED_TRIES:
                raise
        except ValueError:
            parsed += 1
            if parsed >= PARSE_TRIES:
                raise
        time.sleep(min(0.02 * (denied + parsed), 0.15) + random.uniform(0, 0.02))


def sprint_orders():
    """The orders the driver gave this sprint's session (`GITOS_SPRINT_ORDERS`), as a set of numbers; empty when none are named."""
    out = set()
    for ref in os.environ.get(SPRINT_ORDERS_ENV, "").split(","):
        m = re.fullmatch(r"\s*WO-(\d+)\s*", ref)
        if m:
            out.add(int(m.group(1)))
    return out


def process_table():
    """{pid: (parent pid, image name)} of every process now (empty when it cannot be read)."""
    try:
        if sys.platform != "win32":
            out = subprocess.run(["ps", "-e", "-o", "pid=,ppid=,comm="], capture_output=True, text=True, timeout=10).stdout
            table = {}
            for line in out.splitlines():
                p = line.split(None, 2)
                if len(p) == 3 and p[0].isdigit() and p[1].isdigit():
                    table[int(p[0])] = (int(p[1]), p[2].strip())
            return table
        import ctypes
        from ctypes import wintypes

        class Entry(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                        ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                        ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                        ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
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
    except Exception:
        return {}


def driver_gone():
    """True when this is a sprint's session (`GITOS_SPRINT=1`, named or exclusive) whose driver's pid (`GITOS_SPRINT_PID`) is set and that
    driver process no longer runs: a driver killed hard leaves its session behind, holding no claim."""
    if not in_sprint():
        return False
    raw = os.environ.get(SPRINT_PID_ENV, "")
    return raw.isdigit() and int(raw) > 0 and not pid_alive(int(raw))


def session_tree(table, driver_pid, me, created=process_created):
    """(the session's root pid, [every pid to end]) found from this hook process `me` by walking up the parents. The root is the process
    whose recorded parent IS `driver_pid` (a dead driver's children keep its pid as their parent, the driver itself is no longer in the
    table). Any other ending of the walk is no session of this driver and ends nothing: (None, []): a parent that is gone but is not the
    driver, a parent that is a system pid (`<= 4`), a loop, or more than `ANCESTOR_CAP` levels. A live parent that is not the driver is
    walked through (the shell and the client sit between the hook and the root). A link holds only when the parent was created at or
    before its child (`created`), on the way up and on the way down (`real_descendants`): a number alone may be a later process's."""
    if not isinstance(driver_pid, int) or driver_pid <= 4:
        return None, []
    root, seen = me, {me}
    for _ in range(ANCESTOR_CAP + 1):
        parent = table.get(root, (0, ""))[0]
        if parent == driver_pid:
            break
        if parent in seen or parent not in table or parent <= 4:
            return None, []
        since, made = created(parent), created(root)
        if since is None or made is None or since > made:
            return None, []
        seen.add(parent)
        root = parent
    else:
        return None, []
    below = {root, *real_descendants(root, table, created=created)}
    return root, sorted(below - {me})


def _log_orphan_end(names):
    """One line of the sprint's log naming what the hook is about to end: written first, the client that runs this hook is among
    them. Never raises."""
    try:
        home = os.environ.get(SPRINT_HOME_ENV, "")
        if home and Path(home).is_dir():
            _sibling("sprint_log").add_record(Path(home), "error", "the driver is gone: ending its session's processes: "
                                              + ended_text(names), sid=sprint_id())
    except Exception:
        pass


def end_orphan_session():
    """A sprint's hook (named or exclusive) that finds its driver gone ends the whole session: the process tree from the session's root down is killed,
    this hook's own process last (it is only a leaf). -> True when the session was found orphaned (a kill was tried). Never raises."""
    try:
        if not driver_gone():
            return False
        me, driver = os.getpid(), int(os.environ.get(SPRINT_PID_ENV, "0"))
        table = process_table()
        if me not in table:
            return True
        seen = {}

        def created(pid):                                 # one read each: the end compares against what the walk judged
            if pid not in seen:
                seen[pid] = process_created(pid)
            return seen[pid]

        root, victims = session_tree(table, driver, me, created)
        if root is None:
            return True
        if victims:
            _log_orphan_end([(pid, table[pid][1]) for pid in victims])
        for pid in victims:
            end_process(pid, created(pid))
        return True
    except BaseException:
        return False


def clip_section(name, body, budget, path):
    """`--- name ---` section holding `body` cut to `budget` characters (the cut is stated, with the file's path)."""
    body = body.strip()
    if len(body) > budget:
        cut = len(body) - budget
        body = (body[:budget].rstrip() + f"\n[{name.removesuffix('.md')} truncated: {cut} of {len(body)} "
                f"characters cut. Full file at {path}]")
    return f"--- {name} ---\n{body}\n--- end {name} ---"


# The printed copy of a resume file (WO-276): no HTML comments and, when it does not fit, whole items only. Where a line could be read
# two ways it is ordinary text: the splitter errs towards printing, never towards dropping.
RESUME_FENCE_RE = re.compile(r"^\s*(?:(`{3,})[^`]*|(~{3,}).*)$")        # backticks: none may follow on the line
RESUME_HEADING_RE = re.compile(r"^ {0,3}(#{1,6})\s+(\S.*)$")
RESUME_BULLET_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
RESUME_ORDERED_RE = re.compile(r"^\s*(\d+)[.)]\s+")
RESUME_DIVIDER_RE = re.compile(r"^\s*([-*_])(?:\s*\1){2,}\s*$")
RESUME_TABLE_RULE_RE = re.compile(r"^\s*\|?[\s:|-]*-[\s:|-]*\|?\s*$")
RESUME_OWED_ID_RE = re.compile(r"^-\s+\[([^\]\s][^\]]*)\]\s")
# the sections a trimmed restore prints first, in this order; the preamble is 0 and any other section comes last
RESUME_PRIORITY = tuple(re.compile(p + r"\b", re.IGNORECASE)
                        for p in ("owed", "notes", "in flight", "background inventory", "serving"))


def _is_refreshed(line):
    return line.strip().lstrip("*_> ").lower().startswith("refreshed:")


def _fence_end(lines, i, indent=-1):
    """The index past the fenced block that opens at `lines[i]`; 0 when that line opens none, and is ordinary text: it is no fence line,
    or no line closes it (inside a bullet indented `indent`, none before the next line indented that little)."""
    opener = RESUME_FENCE_RE.match(lines[i])
    if not opener:
        return 0
    mark = opener.group(1) or opener.group(2)
    closer = re.compile(r"^\s*" + mark[0] + "{%d,}\\s*$" % len(mark))
    for j in range(i + 1, len(lines)):
        if lines[j].strip() and len(lines[j]) - len(lines[j].lstrip()) <= indent:
            break
        if closer.match(lines[j]):
            return j + 1
    return 0


def _comment_end(lines, i):
    """(index of the line closing the comment that opens at `lines[i]`, what follows the `-->` there), or None: the `<!--` is ordinary
    text. It closes on its own line, or on a later line that ENDS with `-->`, with no heading and no second opener in between (so an
    arrow in prose closes nothing)."""
    at = lines[i].find("-->", lines[i].find("<!--") + 4)
    if at >= 0:
        return i, lines[i][at + 3:].strip()
    for j in range(i + 1, len(lines)):
        if RESUME_HEADING_RE.match(lines[j]) or lines[j].lstrip().startswith("<!--"):
            break
        if "-->" in lines[j]:
            return (j, "") if lines[j].rstrip().endswith("-->") else None
    return None


def resume_shown_lines(text):
    """[(file line number, line)] of a resume as a restore prints it: an HTML comment that opens at the start of a line is removed
    (`_comment_end`), and so is the one trailing the `Refreshed:` value. A `<!--` inside a sentence or in a fenced block is text."""
    lines = text.splitlines()
    out, dropped, i = [], False, 0
    while i < len(lines):
        line = lines[i]
        comment = _comment_end(lines, i) if line.lstrip().startswith("<!--") else None
        if comment:
            end, rest = comment
            dropped = True
            if rest:                                        # what follows the comment on its line stays
                lines[end] = line[:len(line) - len(line.lstrip())] + rest
            i = end if rest else end + 1
            continue
        fence = _fence_end(lines, i)
        if fence:
            out.extend((n + 1, lines[n]) for n in range(i, fence))
            dropped, i = False, fence
            continue
        if _is_refreshed(line):
            line = re.sub(r"\s*<!--.*?-->", "", line, count=1)
        if line.strip():
            dropped = False
            out.append((i + 1, line))
        elif not (dropped and (not out or not out[-1][1].strip())):    # no double blank where a comment was
            out.append((i + 1, line))
        i += 1
    return out


def _starts_block(lines, j, sibling=None):
    """True when `lines[j]` ends a paragraph, or a bullet's unindented continuation, that runs into it. A number starts a new item there
    only as `1.` / `1)`, or as `sibling`, the next number of the ordered item it follows: a wrapped sentence may start with any other.
    A `|` line does only as a table's header."""
    line = lines[j]
    ordered = RESUME_ORDERED_RE.match(line)
    if ordered:
        return int(ordered.group(1)) in (1, sibling)
    if line.lstrip().startswith("|"):
        return j + 1 < len(lines) and bool(RESUME_TABLE_RULE_RE.match(lines[j + 1]))
    return (not line.strip() or _is_refreshed(line) or bool(_fence_end(lines, j))
            or any(r.match(line) for r in (RESUME_HEADING_RE, RESUME_BULLET_ITEM_RE, RESUME_DIVIDER_RE)))


def _bullet_end(lines, i, records):
    """The index past the bullet that starts at `lines[i]`: its indented lines (a blank one included when indented text follows) and the
    plain lines that run straight on from it. In `## Owed` (`records`) a record starts its own item, however far it is indented."""
    indent = len(lines[i]) - len(lines[i].lstrip())
    number = RESUME_ORDERED_RE.match(lines[i])
    sibling = int(number.group(1)) + 1 if number else None
    j = i + 1
    while j < len(lines):
        k = j
        while k < len(lines) and not lines[k].strip():
            k += 1
        if k == len(lines) or records and RESUME_OWED_ID_RE.match(lines[k].strip()):
            break
        if len(lines[k]) - len(lines[k].lstrip()) > indent:
            j = _fence_end(lines, k, indent) or k + 1
        elif k == j and not _starts_block(lines, j, sibling):
            j += 1
        else:
            break
    return j


def resume_items(shown):
    """The items of a printed resume, in file order. An item is a bullet with its indented lines, a table row, a fenced block, a
    paragraph, or a heading with nothing under it -> [{"lines": [(n, line)], "gap": blank before it, "rank": its section's place in a
    trimmed restore, "leads": the headings and table header printed with the first item under them, "owed": the record's id or None}]."""
    lines = [line for _n, line in shown]
    items, headings, rank, gap, i = [], [], 0, False, 0

    def block(part, **extra):
        return {"lines": part, "gap": gap, **extra}

    def above():
        for _level, head in headings:
            head["led"] = True
        return [head for _level, head in headings]

    def add(part, leads=()):
        owed = RESUME_OWED_ID_RE.match(part[0][1].strip()) if rank == 1 else None
        items.append(block(part, rank=rank, owed=owed.group(1).strip() if owed else None, leads=above() + list(leads)))

    def close(level):
        """Drop the headings at `level` and deeper; one that led nothing is an item itself, so it is printed or named."""
        while headings and headings[-1][0] >= level:
            head = headings.pop()[1]
            if not head["led"]:
                items.append({**head, "owed": None, "leads": above()})

    while i < len(shown):
        line = lines[i]
        heading = RESUME_HEADING_RE.match(line)
        if not line.strip() or RESUME_DIVIDER_RE.match(line):
            gap, i = True, i + 1
            continue
        fence = _fence_end(lines, i)
        if heading:
            level = len(heading.group(1))
            close(level)
            if level == 2:
                rank = next((n for n, r in enumerate(RESUME_PRIORITY, 1) if r.match(heading.group(2))), len(RESUME_PRIORITY) + 1)
            headings.append((level, {"lines": shown[i:i + 1], "gap": True, "rank": rank, "led": False}))
            j = i + 1
        elif fence:
            j = fence
            add(shown[i:j])
        elif line.lstrip().startswith("|"):
            j = i + 1
            while j < len(shown) and lines[j].lstrip().startswith("|"):
                j += 1
            ruled = j - i > 1 and RESUME_TABLE_RULE_RE.match(lines[i + 1])
            if ruled and j - i == 2:
                add(shown[i:j])                                  # a table with no rows yet
            else:
                header = [block(shown[i:i + 2])] if ruled else []
                if ruled:
                    gap = False                                  # no blank between the rule row and the first row
                for k in range(i + 2 * len(header), j):
                    add(shown[k:k + 1], header)
                    gap = False
        elif RESUME_BULLET_ITEM_RE.match(line):
            j = _bullet_end(lines, i, rank == 1)
            add(shown[i:j])
        else:
            j = i + 1
            while not _is_refreshed(line) and j < len(shown) and not _starts_block(lines, j):
                j += 1
            add(shown[i:j])
        gap, i = False, j
    close(1)
    return items


def _left_out_line(name, items, skipped, path):
    """The last line of a trimmed resume: every skipped owed record by id, every other skipped item by its line numbers."""
    out = {id(it) for it in skipped}
    ids, spans, run = [], [], False
    for it in items:
        if id(it) not in out:
            run = False
        elif it["owed"]:
            ids.append(f"[{it['owed']}]")
        else:
            first, last = it["lines"][0][0], it["lines"][-1][0]
            if run:
                spans[-1][1] = last
            else:
                spans.append([first, last])
            run = True
    named = [f"owed record(s) {', '.join(ids)}"] if ids else []
    if spans:
        named.append("line(s) " + ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in spans))
    return (f"[{name.removesuffix('.md')} truncated: not printed: {'; '.join(named)}. Read {path} whole with the Read tool before your "
            "next action.]")


def _pick_items(items, room):
    """-> (the text of the whole items that fit `room` characters, taken by section rank, the items skipped). One that does not fit is
    skipped whole and the next is tried; a heading is printed with its first printed item."""
    body, printed, skipped = "", set(), []
    for it in sorted(items, key=lambda x: x["rank"]):
        add = body
        for part in [lead for lead in it["leads"] if id(lead) not in printed] + [it]:
            add += ("" if not add else "\n\n" if part["gap"] else "\n") + "\n".join(line for _n, line in part["lines"])
        if len(add) > room:
            skipped.append(it)
            continue
        body = add
        printed.update(id(lead) for lead in it["leads"])
    return body, skipped


def resume_section(name, text, budget, path):
    """`--- name ---` section of a resume file, at most `budget` characters of it, never cut inside an item. Without its HTML comments it
    is printed in file order when it fits; else whole items by section (`RESUME_PRIORITY`), ending in a line that names what was left
    out. That line is counted in the budget and never cut. The file is not changed."""
    shown = resume_shown_lines(text)
    body = "\n".join(line for _n, line in shown).strip()
    if len(body) > budget:
        items = resume_items(shown)
        reserve = 0
        while True:
            body, skipped = _pick_items(items, budget - reserve)
            if not skipped:
                break
            line = _left_out_line(name, items, skipped, path)
            if not body or len(body) + 1 + len(line) <= budget:
                body = f"{body}\n{line}" if body else line
                break
            reserve = max(reserve, len(line)) + 1        # grows each pass, so it ends
    return f"--- {name} ---\n{body}\n--- end {name} ---"


def startup_output(payload):
    """The text for a fresh start (`SessionStart` source `startup`): the family line of this home (every role), the quiet directive of a
    managed window whose flag is set (so a session the driver starts after a rotation is told it is quiet without relying on
    `UserPromptSubmit`), and in a side-assessor window its open asks. None (no output) when there is no home."""
    found = locate(payload)
    if found is None:
        return None
    home = found[0]
    parts = []
    line = family_text(home)
    if line:
        parts.append(line)
    role = managed_role()
    if role and not in_sprint():
        if is_quiet(home, role):
            parts.append(quiet_text(role))
        if is_side_window():
            parts.extend(side_lines(home))
    return "\n".join(parts) or None


def build_output(payload):
    """The text to print for a compact payload, or None for no output at all."""
    if not isinstance(payload, dict):
        return None
    source = payload.get("source")
    if source == START_SOURCE:
        return startup_output(payload)
    if source is not None and source not in SOURCES:
        return None
    cleared = source == "clear"
    found = locate(payload)
    if found is None:
        kept = None if source in ("clear", "resume") else count_root(payload)
        if kept is not None:          # a plain window whose call is outside any home: the compaction is still its project's
            session = payload.get("session_id")
            bump_count(kept, session if isinstance(session, str) else "")
        return None
    home, root = found
    if source in ("clear", "resume"):
        with contextlib.suppress(OSError):       # the restore text must be printed whatever happens here
            move_session(payload)
    if source == "resume":
        return owner_action_line(home)

    skill = Path(__file__).resolve().parent.parent
    why = ("this fresh window starts with neither the router nor the brief" if cleared else
           "a compaction keeps only a summary of files read and the start of an invoked skill")
    marker = (f"The conversation was just {'cleared' if cleared else 'compacted'}. Before anything "
              f"else, re-read in full, with the Read tool, the gitos router {skill / 'SKILL.md'}. "
              "Then re-read the brief for the role you are working in, with <role> one of orchestrator, "
              "implementer, diagnostic, assessor or inception (the router tells you which): "
              f"{skill / 'references' / 'roles'}{os.sep}<role>.md. The directives must be re-read: "
              f"{why}. Keep your first-line role marker (`[gitos · <role> · <focus>]`) in every "
              "reply and run canary.py to confirm state.")
    tail = []
    sprint = in_sprint()
    role = managed_role() if not sprint else ""
    resume = home / MANAGED_RESUME[role] if role else home / RESUME_FILENAME      # a managed window restores from its own role's file
    resume_label = MANAGED_RESUME[role] if role else RESUME_FILENAME
    foreign = bool(role) and MANAGED_RESUME[role] != RESUME_FILENAME        # not the orchestrator's RESUME.md: its ledger checks do not apply
    resume_text = None
    try:
        resume_text = resume.read_text(encoding="utf-8-sig")
    except OSError:
        resume_text = None
    sid = sprint_id()
    state = sprint_dir(sprint_home(home), sid) / STATE_REL.name
    state_text = None
    if sprint:
        try:
            state_text = state.read_text(encoding="utf-8-sig")
        except OSError:
            state_text = None
        tail.append(f"Sprint state: this sprint keeps its checkpoints in {state} "
                    f"({'printed above' if state_text is not None else 'not written yet'}). The sprint never writes RESUME.md, "
                    "which is the interactive orchestrator's and is printed here to read only.")
    elif foreign:
        tail.append(f"Your resume file is {resume} ({'printed above' if resume_text is not None else 'not written yet'}). The "
                    "orchestrator's RESUME.md is not yours and is read only.")
    elif resume_text is not None:
        tail.extend(freshness_lines(root, resume, resume_text, cleared))
    family = family_text(home)
    if family:
        tail.append(family)
    if is_side_window():
        tail.extend(side_lines(home))
    tail.extend(live_facts(root, home))
    owner = owner_action_line(home)
    if owner:
        tail.append(owner)
    rules = home / STANDING_RULES_REL
    if rules.is_file():
        tail.append(f"Re-read the standing rules now: {rules}. \"Don't do X\" constraints are "
                    f"what {'a clear' if cleared else 'compaction'} loses.")
    # A clear starts a fresh window: it is not a compaction, so it neither counts nor rotates.
    count = 0
    if not cleared:
        session = payload.get("session_id")
        count = bump_count(count_root(payload, root), session if isinstance(session, str) else "")
        tail.append(f"Compaction count for this session: {count}.")
    if count >= ROTATE_DUE_AT and not sprint:
        tail.append(f"This is the third compaction or later in this window: a rotation is due now, whatever the context size. The Stop hook says so "
                    "(references/orchestrator/checkpoint.md, Rotation triggers).")
    elif count >= ROTATE_AT:
        tail.append(f"This is the second compaction or later in this window: it is survived, not a rotation trigger. The window rotates once its context "
                    f"reaches {ROTATE_PERCENT}% of the compaction window. The Stop hook measures that and tells you, so do not estimate your own size "
                    "(references/orchestrator/checkpoint.md, Rotation triggers).")

    if is_quiet(home, role):
        tail.append(quiet_text(role))
    rows = background_rows(resume_text) if resume_text is not None and not sprint and not foreign else 0
    if rows:
        tail.append(f"Background: {rows} row(s) in RESUME → Serving / running. Check each is still "
                    "wanted, stop it or re-record it.")
    parts = [marker]
    fixed = len(marker) + sum(len(t) for t in tail) + 200
    budget = max(0, OUTPUT_CAP - fixed - 250)
    if state_text is not None:
        # The sprint's state comes first and may take up to half of what there is; RESUME gets the rest.
        section = clip_section(state.name, state_text, budget // 2, state)
        parts.append(section)
        budget = max(0, budget - len(section) - 100)
    if resume_text is not None:
        parts.append(resume_section(resume_label, resume_text, budget, resume))
    parts.extend(tail)
    out = "\n".join(parts)
    return out[:OUTPUT_CAP - 1]


def _home_root(cwd):
    """(home, repo root) for a folder, or None when it has no home."""
    home = find_home(cwd)
    if home is None:
        return None
    root = home.parent
    if home.name == "debug" and home.parent.name == "outputs":
        root = home.parent.parent
    elif home.name == "agents" and home.parent.name == "docs":
        root = home.parent.parent
    return home, root


def locate(payload):
    """(home, repo root) for a payload's cwd, or None when the hook must stay silent.

    Silent with no home and in a linked worktree: an implementer's window is not the orchestrator's,
    and the worktree holds its own copy of the ledger that would only mislead. The one exception is a named
    sprint's own worktree (GITOS_SPRINT_WORKTREE): that session is the sprint's orchestrator, its ledger is the
    worktree's, and its sprint files are in the main home (`sprint_home`).
    """
    found = _home_root(payload.get("cwd"))
    if found is None:
        return None
    home, root = found
    if is_linked_worktree(root) and not own_sprint_worktree(root):
        return None
    return home, root


# The role signal for the `Stop` backstop. The hook cannot know the role directly; the one
# per-turn signal it is handed is `last_assistant_message`, and every gitos reply opens with a
# role marker. COST: an orchestrator whose marker slipped, or a window that never used one, gets no
# backstop (it fails quiet); the instruction is also worded to be ignored by any other role.
ORCHESTRATOR_MARKER_RE = re.compile(r"\[gitos[^A-Za-z0-9\]]{1,8}orchestrator\b", re.IGNORECASE)


SLICE_STATUS_RE = re.compile(r"^status:\s*([A-Za-z-]+)", re.MULTILINE)
CLOSED_STATUSES = ("landed", "dropped")


def order_has_open_slice(home, order):
    """True when the folder order directory name `order` under work-orders/ has a slice not landed or dropped.
    An unreadable slice counts as open."""
    sdir = Path(home) / "work-orders" / order / "slices"
    if not sdir.is_dir():
        return False
    for f in sdir.glob("*.md"):
        try:
            head = f.read_text(encoding="utf-8", errors="replace")[:600]
        except OSError:
            return True
        m = SLICE_STATUS_RE.search(head)
        if m is None or m.group(1).lower() not in CLOSED_STATUSES:
            return True
    return False


def has_open_slice(home, rel):
    """True when `rel` (a path under the home) sits inside a folder order that has an open slice, or sits outside
    every order (INDEX.md, a state file) while some open folder order (not resolved/) has one. A path in resolved/
    is not open."""
    parts = Path(rel).parts
    if len(parts) >= 3 and parts[0] == "work-orders":
        if parts[1] == "resolved":
            return False
        if parts[1].startswith("WO-"):
            return order_has_open_slice(home, parts[1])
    wdir = Path(home) / "work-orders"
    if not wdir.is_dir():
        return False
    return any(d.is_dir() and d.name.startswith("WO-") and order_has_open_slice(home, d.name)
               for d in wdir.iterdir())


def own_order(item, orders):
    """Whether a canary finding is this sprint's to be asked about: no order list (not a sprint, or none named), a finding that names
    no order, or one whose order number (`WO-NNN`, `WO-NNN/SN`) is in `orders`."""
    if not orders:
        return True
    m = re.match(r"WO-(\d+)", str(item.get("wo") or ""))
    return m is None or int(m.group(1)) in orders


def stop_state(home, canary, sprint=False, sid="", orders=frozenset(), part="all"):
    """The unresolved-state findings for a home. -> (state key, instruction) or None. Two classes (WO-236). BLOCKING: an order landed
    and still open, notes waiting for adjudication; these re-open the turn at `Stop`. ADVISORY: RESUME.md behind the ledger or its
    `Refreshed:` stamp off the clock, a reapable worktree, the memory keeper's clause; these are queued and delivered at the operator's
    next message (`defer_advisories`, `prompt_output`). `part` picks "blocking", "advisory" or "all" (a sprint session, which has no
    operator message to carry a deferred line, takes "all": today's behaviour). In a sprint (`sprint` true) RESUME.md is not the
    sprint's file: it is never called behind and never asked to be rewritten, and the state to update is
    `<home>/sprint/STATE.md` (`<home>/sprint/<id>/STATE.md` for a named sprint, `sid`). A sprint with named `orders` (the numbers of
    `GITOS_SPRINT_ORDERS`) is asked only about those orders: another order's landing or notes are not its business. The "finish the
    resolution" instruction is given only when an order has landed: a stale RESUME alone asks only for a refresh."""
    want = {"blocking": (True,), "advisory": (False,)}.get(part, (True, False))
    items = []          # (blocking, key, ask, tail instruction or None)
    landed = [i for i in canary.landed_unresolved(home) if own_order(i, orders)]
    for item in landed:
        items.append((True, f"landed:{item['wo']}", f"{item['wo']} has landed but is still open in work-orders/", None))
    stale = None if sprint else canary.resume_stale_item(home)
    # RESUME behind a ledger file of an order that still has an open slice is only a stale resume: the order is
    # not ready to resolve, so the resolution text is for the landed orders and the closed-slice case.
    stale_open = stale is not None and has_open_slice(home, stale["newer"])
    if stale is not None:
        if stale_open:
            tail = ("RESUME.md is out of date: refresh it (edit its records in place). The order has an open slice, "
                    "so do not resolve it yet")
        elif landed:
            tail = None             # the resolution instruction already updates RESUME.md
        else:
            tail = "refresh RESUME.md (edit its records in place). No order has landed, so there is nothing to resolve"
        items.append((False, f"stale:{stale['newer']}@{stale.get('newer_mtime', 0)}", f"RESUME.md is older than {stale['newer']}", tail))
    skew = None if sprint else canary.resume_stamp_skew_item(home)
    if skew is not None:
        items.append((False, f"skew:{skew['stamp']}", f"RESUME.md `Refreshed:` is {skew['skew_minutes']} minutes off the clock",
                      "re-stamp RESUME.md `Refreshed:` with the output of `python <skill>/scripts/compact_restore.py now`"))
    # An implementer's report that landed: Implementer notes filled, no adjudication yet (the canary's own test).
    # A check that cannot look says nothing.
    try:
        waiting = [f["wo"] for f in canary.open_notes_waiting(home) if own_order(f, orders)]
    except Exception:
        waiting = []
    if waiting:
        shown = ", ".join(waiting[:3]) + (f" and {len(waiting) - 3} more" if len(waiting) > 3 else "")
        items.append((True, "notes:" + ",".join(waiting),
                      f"{shown} {'has' if len(waiting) == 1 else 'have'} notes waiting for adjudication",
                      "adjudicate each note point now, in this turn (ACCEPT, DEFER or REJECT, then route it)"))
    # A reapable worktree that is still on disk. Branch-only leftovers are the canary's to report
    # (it also covers abandoned ones, which need the operator and are never raised here).
    try:
        reap = [f for f in canary.worktree_items(home) if f["kind"] == "worktree-reapable"
                and f.get("has_worktree") and own_order(f, orders)]
    except Exception:
        reap = []
    for f in reap:
        items.append((False, f"reap:{f['name']}", f"the worktree {f['name']} is merged and clean", None))
    if reap:
        target = reap[0]["wo"].replace("WO-", "") if len(reap) == 1 and reap[0]["wo"] else "--merged"
        items.append((False, None, None, f"reap {'it' if len(reap) == 1 else 'them'} with "
                                          f"`python <skill>/scripts/worktree.py reap {target}`"))
    keeper = upkeep_stop_item(home, sprint)
    if keeper is not None:
        items.append((False, keeper[0], keeper[1],
                      "list the memory keeper's findings with `python <skill>/scripts/upkeep.py check` (read only). Review its suggestions with "
                      "`upkeep.py plan`. Turn down what is wrong with `upkeep.py reject <row-id> --reason <why>`. Then run `upkeep.py pass` once "
                      "your checkpoint is committed (it applies and posts only what you did not reject)"))
    wait = board_wait(home)         # WO-241: an answered card or an owner action the owner left, not yet acted on and closed
    if wait is not None:
        items.append((True, wait[0], wait[1], "act on it now: " + wait[2]))
    if landed:
        regen = "run `python <skill>/scripts/ledger_index.py <home>` (hand-kept INDEX: edit its row)"   # one short message
        if sprint:
            res = (f"finish the resolution now: move the order to work-orders/resolved/, {regen}, "
                   f"record the state in {sprint_dir(sprint_home(home), sid) / STATE_REL.name} (never RESUME.md), then run canary.py")
        else:
            res = (f"finish the resolution now: move the order to work-orders/resolved/, {regen}, "
                   "update RESUME.md in place (retire the order's `## Owed` record), then run canary.py")
        items.append((True, None, None, res))
    # tail order as before: resolution, stale, skew, notes, reap, keeper
    order = {"finish": 0, "RESUME.md is out": 1, "refresh": 1, "re-stamp": 2, "adjudicate": 3, "reap": 4, "list": 5}
    chosen = [it for it in items if it[0] in want]
    keys = [it[1] for it in chosen if it[1]]
    asks = [it[2] for it in chosen if it[2]]
    tails = sorted((it[3] for it in chosen if it[3]), key=lambda t: next((v for k, v in order.items() if t.startswith(k)), 9))
    if not keys:
        return None
    text = "gitos compact_restore: " + "; ".join(asks) + "."
    if tails:
        text += " If you are the orchestrator, " + ", then ".join(tails) + "."
    text += " An implementer or any other role ignores this."
    return "|".join(keys), text


def plain_notice(payload, home, root, message, clean):
    """WO-215. For a plain orchestrator window (managed and sprint windows have the context backstop): -> (key, text) or None. The rotation
    line while a rotation is due (`plain_measure`), once per compaction count and tenth of the window (the key carries both); else, when the
    state is `clean` (nothing unresolved, no background task) and the reply says an order was resolved, a seam line once per order.
    Neither is said while the operator's `hold rotation` stands."""
    if managed_role() or in_sprint() or plain_held_until(payload, root):
        return None
    home = (project_home(payload) or (home, root))[0]     # the window size and the RESUME.md named are the project's, as the count is
    count, tokens, window, source, due = plain_measure(payload, home, root)
    if due:
        over = bool(window) and tokens is not None and tokens * 100 >= window * ROTATE_PERCENT
        lead = (f"context {tokens} of {window} tokens ({source}) after {count} compactions, past {ROTATE_PERCENT}% of the window" if over else
                f"{count} compactions, and from compaction {ROTATE_DUE_AT} a rotation is due whatever the size ({size_text(tokens, window, source)})")
        return f"ctx:{tokens * 10 // window if over else 'due'}:{count}", (
            f"gitos compact_restore: {lead}: if you are the orchestrator, checkpoint RESUME.md now (with its `Background inventory` section). Then "
            f"{read_back_ask(home, Path(home) / RESUME_FILENAME, 'orchestrator')} Then offer the operator a fresh window in one line. Say "
            f"that typing `{HOLD_WORD}` exactly puts this off for 2 hours. Any other role ignores this.")
    m = SEAM_RE.search(re.sub(r"^\s*\[gitos[^\]]*\]", "", message)) if clean and not payload.get("background_tasks") else None
    if m:
        wo = (m.group(1) or m.group(2)).upper()
        return f"seam:{wo}", (f"gitos compact_restore: {wo} is resolved and nothing is in flight, a good seam. If you are the orchestrator, "
                              f"checkpoint RESUME.md. Then {read_back_ask(home, Path(home) / RESUME_FILENAME, 'orchestrator')} "
                              "Then offer the operator a fresh window in one line. Any other role ignores this.")
    return None


def delegate_notice(payload):
    """A managed orchestrator window whose repo delegates (`GITOS_DELEGATE` is `sprint`) and whose turn ends with a running implementer
    subagent: -> (key, one ask to send build work to a named sprint) or None. No threshold, no timing; the seen-file shows it once a session."""
    if managed_role() != "orchestrator" or os.environ.get(DELEGATE_ENV) != "sprint" or in_sprint():
        return None
    gate = rotation()
    tasks = gate.tasks_of(payload) if gate is not None else None
    if not any(t["kind"] == "subagent" and t["agent_type"] == "gitos-implementer" for t in tasks or []):
        return None
    return "delegate:builder", ("gitos compact_restore: a builder is running in this window. This repo delegates build work to a sprint "
                                "(`python <skill>/scripts/gitos-sprint.py --window --id NAME --orders WO-NNN`). Start one for the confirmed order. "
                                "Keep this window for the goal. Any other role ignores this.")


def capacity_notice(payload, home):
    """The orchestrator row of `managed-defaults.json` sets `parallelism` (2..8); a turn that ends with fewer running implementer
    subagents than that while slices are ready -> (key, one ask naming up to three) or None. No setting, no ready slice, a sprint session
    or an unreadable file: None. Whether the slices' files are disjoint is the orchestrator's to check, not computed here."""
    if in_sprint() or "ultracode" in os.environ.get(STARTED_ENV, "").split()[2:]:
        return None                # an ultracode window builds through workflows: asking it for more builders would double the work
    gate, sup, sl = rotation(), _sibling("gitos_supervisor"), _sibling("slice")
    tasks = gate.tasks_of(payload) if gate is not None else None
    if sup is None or sl is None or tasks is None:
        return None
    limit = sup.managed_defaults(home, "orchestrator")[0].get(sup.PARALLELISM_KEY)
    running = sum(1 for t in tasks if t["kind"] == "subagent" and t["agent_type"] == "gitos-implementer")
    if not limit or running >= limit:
        return None
    try:
        ready = [sid for sid, _ in sl.ready_slices(home)]
    except Exception:
        return None
    if not ready:
        return None
    return "capacity:" + ",".join(sorted(ready)), (
        f"gitos compact_restore: this repo allows {limit} builders and {running} run. Ready slices wait: {', '.join(ready[:3])}"
        f"{' and more' if len(ready) > 3 else ''}. Check their files are disjoint before dispatching, then dispatch them. Any other role ignores this.")


def stop_seen_path(root, session_id):
    """Per-user temp file listing the states this session was already told about."""
    key = f"{Path(root).resolve()}|{session_id}"
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return Path(tempfile.gettempdir()) / f"{STOP_PREFIX}{digest[:16]}.txt"


def _session_file(root, session_id, prefix):
    key = f"{Path(root).resolve()}|{session_id}"
    return Path(tempfile.gettempdir()) / f"{prefix}{hashlib.sha256(key.encode('utf-8')).hexdigest()[:16]}.txt"


def stop_pending_path(root, session_id):
    """Per-user temp file of the advisory lines this session has queued for the operator's next message (WO-236)."""
    return _session_file(root, session_id, PENDING_PREFIX)


def stop_reopened_path(root, session_id):
    """Per-user temp flag: a blocking ask already re-opened the turn since the operator's last message (WO-236)."""
    return _session_file(root, session_id, REOPENED_PREFIX)


def _advisory_dedupe_key(key):
    """A stale-RESUME key carries the newer file's mtime; the deferred line is once per file per session, not once per edit."""
    return key.split("@", 1)[0] if key.startswith("stale:") else key


def defer_advisories(path, seen, pending_path, advisories):
    """Queue each advisory (key, text) not yet told this session: the key is recorded in the seen-file BEFORE the line is queued, and a
    record that cannot be written queues nothing. Returns False when the seen-file could not be written."""
    for key, text in advisories:
        dkey = _advisory_dedupe_key(key)
        if dkey in seen:
            continue
        try:
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(dkey + "\n")
            with open(pending_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(text, ensure_ascii=False) + "\n")
        except OSError:
            return False
        seen.append(dkey)
    return True


def drain_deferred(payload):
    """The `UserPromptSubmit` half of WO-236: clear this session's re-opened flag (the operator spoke) and return the queued advisory
    lines once, or None. Silent in a sprint session (its Stop keeps the one-bundle behaviour) and in a linked worktree. Never raises."""
    try:
        if in_sprint() or not isinstance(payload, dict):
            return None
        found = locate(payload)
        if found is None:
            return None
        session = payload.get("session_id")
        session = session if isinstance(session, str) else ""
        root = found[1]
        try:
            stop_reopened_path(root, session).unlink()
        except OSError:
            pass
        pending = stop_pending_path(root, session)
        try:
            lines = [json.loads(x) for x in pending.read_text(encoding="utf-8").splitlines() if x.strip()]
        except (OSError, ValueError):
            return None
        try:
            pending.unlink()
        except OSError:
            return None             # a queue that cannot be cleared is not printed: it would repeat at every prompt
        lines = [x for x in lines if isinstance(x, str)]
        return "\n".join(lines) if lines else None
    except Exception:
        return None


def stop_output(payload):
    """The JSON for a `Stop` payload, or None for no output at all.

    Blocking findings re-open the turn; advisory ones are queued for the next `UserPromptSubmit` (WO-236), and in a non-sprint window
    a blocking ask re-opens at most once between two operator messages (a flag the next prompt clears).

    LOOP GUARD, two layers. `stop_hook_active` true means the client is already continuing
    because of a stop hook, so nothing is asked (a refused rotation signal aside; a managed window's due rotation is still marked,
    so the status line shows it). Independently, each distinct state is raised
    once per session: the state is recorded BEFORE anything is printed, and a record that cannot
    be written means no output, so a failing temp dir can never turn into a nag every turn. The
    client also caps consecutive stop-hook continuations. Uses `additionalContext`, the
    non-error way to ask Claude for one more action. Never writes to the repo.
    """
    if not isinstance(payload, dict):
        return None
    if foreign_payload(payload):
        return None          # a `claude -p` inside a managed window: it takes no mark, is asked nothing and writes nothing for the window
    refusal = rotation_refusal_output(payload)          # a rotation signal written over live subagents or a missing inventory (also on a continuation)
    continuing, backstop = payload.get("stop_hook_active"), None
    # The context size, and past the budget a rotation without a compaction (WO-204). A managed window is only marked, so this runs at
    # every turn end and the status line is true; a sprint session may be asked, so it is not judged on a continuation or a refusal.
    if not in_sprint() or (refusal is None and not continuing):
        backstop = context_backstop(payload)
    if refusal is not None:
        return refusal
    if continuing:
        snapshot_stop(payload)          # a workflow started in a continuation turn must still be on record
        return None
    if backstop is not None:
        return backstop
    rotation = managed_rotation_output(payload)         # a managed window's pending rotation, before the marker gate
    if rotation is not None:
        return rotation
    snapshot_stop(payload)
    message = payload.get("last_assistant_message")
    if not isinstance(message, str) or not ORCHESTRATOR_MARKER_RE.search(message[:400]):
        return None
    found = locate(payload)
    if found is None:
        return None
    home, root = found
    sprint = in_sprint()
    sid = sprint_id()
    if sid and any((sprint_dir(sprint_home(home), sid) / name).exists() for name in SPRINT_SIGNALS):
        return None         # a named sprint's own STOP or ROTATE (the exclusive sprint's files below are not this session's)
    if sprint and not sid and any((home / "sprint" / name).exists() for name in SPRINT_SIGNALS):
        return None         # the sprint session wrote STOP or ROTATE: it is ending, and nothing here may hold it one more turn
    if not (home / RESUME_FILENAME).is_file() and not (sprint and (sprint_dir(sprint_home(home), sid) / STATE_REL.name).is_file()):
        return None
    canary = _canary()
    if canary is None:
        return None
    orders = sprint_orders() if sprint else frozenset()
    session = payload.get("session_id")
    session = session if isinstance(session, str) else ""
    path = stop_seen_path(root, session)
    try:
        seen = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        seen = []
    if sprint:          # no operator message arrives to carry a deferred line: every finding re-opens, as before WO-236
        state = stop_state(home, canary, sprint, sid, orders)
        notice = plain_notice(payload, home, root, message, state is None)
        blocking = [c for c in (state, notice, delegate_notice(payload), capacity_notice(payload, home)) if c is not None]
        advisory = []
    else:
        state = stop_state(home, canary, sprint, sid, orders, "blocking")
        advisory_state = stop_state(home, canary, sprint, sid, orders, "advisory")
        notice = plain_notice(payload, home, root, message, state is None and advisory_state is None)
        blocking = [c for c in (state, notice if notice and notice[0].startswith("ctx:") else None) if c is not None]
        advisory = [c for c in (advisory_state, notice if notice and not notice[0].startswith("ctx:") else None,
                                delegate_notice(payload), capacity_notice(payload, home)) if c is not None]
    if advisory and not defer_advisories(path, seen, stop_pending_path(root, session), advisory):
        return None
    reopened = stop_reopened_path(root, session)
    if blocking and not sprint and reopened.exists():
        return None         # one re-opening per operator message
    for key, text in blocking:
        if key in seen:
            continue
        try:
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(key + "\n")
            if not sprint:
                reopened.write_text("1", encoding="utf-8")
        except OSError:
            return None
        return json.dumps({"hookSpecificOutput": {"hookEventName": STOP_EVENT,
                                                  "additionalContext": text}}, ensure_ascii=False)
    return None


def is_quiet_word(prompt):
    """Whether a typed prompt is exactly the word `quiet` (case, surrounding space and one final . or ! aside)."""
    return isinstance(prompt, str) and prompt.strip().rstrip(".!").strip().lower() == QUIET_WORD


def is_rotate_word(prompt):
    """Whether a typed prompt is exactly `rotate now` (case, surrounding space and one final . or ! aside)."""
    return isinstance(prompt, str) and prompt.strip().rstrip(".!").strip().lower() == ROTATE_WORD


def is_hold_word(prompt):
    """Whether a typed prompt is exactly `hold rotation` (case, surrounding space and one final . or ! aside)."""
    return isinstance(prompt, str) and prompt.strip().rstrip(".!").strip().lower() == HOLD_WORD


def _prompt_context(text):
    return json.dumps({"hookSpecificOutput": {"hookEventName": PROMPT_EVENT, "additionalContext": "gitos compact_restore: " + text}}, ensure_ascii=False)


def hold_reply(until):
    """What the session is told when `hold rotation` was typed: `until` the hold's end, 0.0 when it could not be recorded."""
    if not until:
        return f"`{HOLD_WORD}` could not be recorded, so the rotation is not held. Reply with one short line saying so."
    return (f"the rotation is held until {clock_text(until)} local time: none is asked for before then, and typing `{ROTATE_WORD}` ends the "
            "hold. Reply with one short line saying so, with that time.")


def plain_hold_output(payload):
    """The `UserPromptSubmit` JSON for `hold rotation`, or the `rotate now` that lifts it, typed in a plain window; else None. Never in
    a managed window (`managed_prompt_output`), a sprint or a linked worktree."""
    if managed_role() or in_sprint() or not isinstance(payload, dict):
        return None
    hold = is_hold_word(payload.get("prompt"))
    if not hold and not is_rotate_word(payload.get("prompt")):
        return None
    found, rot = project_home(payload, or_cwd=True), rotation()
    if found is None or rot is None:
        return None
    session = payload.get("session_id")
    path = plain_hold_path(found[1], session if isinstance(session, str) else "")
    if hold:
        return _prompt_context(hold_reply(rot.put_typed(path, time.time())))
    stood = rot.typed_until(path, time.time())
    with contextlib.suppress(OSError):
        path.unlink()
    return _prompt_context("the hold on this window's rotation is lifted. Reply with one short line saying so.") if stood else None


def managed_prompt_output(payload):
    """The `UserPromptSubmit` JSON for a prompt typed in a managed window, or None for no output. Only the window whose GITOS_MANAGED_ROLE
    names the role is touched, and only its own flag: the operator typing `quiet` sets it (and the directive is given); any other typed
    prompt clears it; the driver's own prompts (DRIVER_PROMPT), a message another session sent (`is_inbound_message`), an agent's or
    task's report (NOT_TYPED) and a scheduled wake leave it as it is and, when it is set, carry the directive again, which is
    how a fresh session after a rotation is quiet. An unmanaged window, a sprint session and a payload with no text touch nothing."""
    role = managed_role()
    if not role or in_sprint() or not isinstance(payload, dict) or not isinstance(payload.get("prompt"), str):
        return None
    found = project_home(payload, or_cwd=True)
    if found is None:
        return None
    home = found[0]
    prompt = payload["prompt"]
    wake = note_prompt(home, role, payload)
    if managed_driver_alive() and (foreign_session(home, role, payload.get("session_id")) or nested_run(home, role)):
        return None
    if prompt.startswith(DRIVER_PROMPT) or is_inbound_message(prompt):
        quiet = is_quiet(home, role)                 # the driver's own prompt or another session's message: not the operator typing
    elif is_quiet_word(prompt):
        quiet = set_quiet(home, role, True, "operator said quiet")
    elif is_hold_word(prompt):
        if is_quiet(home, role):
            set_quiet(home, role, False)             # the operator typed here: the window wakes, as for any typed prompt
        if not managed_driver_alive():
            return None
        return _prompt_context(hold_reply(RotationGate.managed(home, role).grant_hold(time.time())))
    elif is_rotate_word(prompt):
        if is_quiet(home, role):
            set_quiet(home, role, False)             # the operator typed here: the window wakes, as for any typed prompt
        if not managed_driver_alive():
            return None
        ok, text = request_rotation(home, role, "the operator's typed command", payload.get("session_id") if isinstance(payload.get("session_id"), str) else "",
                                    cut=True)
        return json.dumps({"hookSpecificOutput": {"hookEventName": PROMPT_EVENT, "additionalContext": (
            f"gitos compact_restore: {text}. Reply with one short line saying so. The rotation itself is asked for at the end of this turn." if ok else
            f"gitos compact_restore: {text}. Reply with one short line saying so.")}}, ensure_ascii=False)
    else:
        typed = not (wake or prompt.lstrip().startswith(NOT_TYPED))     # a report or a scheduled wake is not the operator typing
        if typed and is_quiet(home, role):
            set_quiet(home, role, False)
        quiet = not typed and is_quiet(home, role)
    if not quiet:
        return None
    return json.dumps({"hookSpecificOutput": {"hookEventName": PROMPT_EVENT, "additionalContext": quiet_text(role)}}, ensure_ascii=False)


def prompt_output(payload):
    """The `UserPromptSubmit` JSON, or None for no output: the managed-window part (`managed_prompt_output`) plus, in any window, the
    advisory lines `Stop` queued since the last message (WO-236), as `additionalContext` (the model reads it; the chat does not show it)."""
    deferred = drain_deferred(payload)
    try:
        found = None if in_sprint() or not isinstance(payload, dict) else locate(payload)
        line = board_wait_line(found[0]) if found is not None else None
    except Exception:
        line = None
    if line:
        deferred = f"{deferred}\n{line}" if deferred else line
    out = managed_prompt_output(payload) or plain_hold_output(payload)
    if deferred is None:
        return out
    if out is None:
        return json.dumps({"hookSpecificOutput": {"hookEventName": PROMPT_EVENT, "additionalContext": deferred}}, ensure_ascii=False)
    try:
        data = json.loads(out)
        data["hookSpecificOutput"]["additionalContext"] += "\n" + deferred
        return json.dumps(data, ensure_ascii=False)
    except (ValueError, KeyError, TypeError):
        return out


def quiet_command(argv):
    """`compact_restore.py quiet ROLE on|off [root | --home H]`: the command a managed session runs to set or clear its own window's flag (the
    board's Quiet and Wake buttons call it too)."""
    rest, _h = _take_home(argv)
    if len(rest) < 2 or rest[0] not in MANAGED_RESUME or rest[1] not in ("on", "off"):
        print(f"usage: compact_restore.py quiet {'|'.join(MANAGED_RESUME)} on|off [root | --home H]", file=sys.stderr)
        return 2
    home, why = _command_home(argv, 2)
    if home is None:
        print(why.replace("nothing was changed", "no flag was set"), file=sys.stderr)
        return 3
    on = rest[1] == "on"
    if not set_quiet(home, rest[0], on, "set by the session"):
        print(f"gitos compact_restore: could not {'set' if on else 'clear'} {quiet_file(home, rest[0])}", file=sys.stderr)
        return 1
    print(f"gitos compact_restore: {rest[0]} window is {'quiet' if on else 'not quiet'} ({quiet_file(home, rest[0])})")
    return 0


def heartbeat_own(payload):
    """Refresh THIS repo's own federation record through the existing code. Never raises.

    Only when `<home>/federation.json` exists. All of its output is swallowed and a failure
    changes nothing else; nothing but this repo's own record is written.
    """
    try:
        home = find_home(payload.get("cwd")) if isinstance(payload, dict) else None
        if home is None or not (home / "federation.json").is_file():
            return
        path = Path(__file__).resolve().parent / "federation.py"
        if not path.is_file():
            return
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            spec = importlib.util.spec_from_file_location("_gitos_compact_federation", path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            module.heartbeat(home)
    except BaseException:
        pass


def hook_command(stream):
    """The client-event entry point. ALWAYS returns 0; stdout carries the restore text or nothing."""
    try:
        if end_orphan_session():              # a sprint whose driver is gone: the session ends here, before anything else runs
            return 0
        # The client writes UTF-8; a Windows console stream decodes it with the locale codepage,
        # which garbles the role marker's separator. Read the bytes when the stream has them.
        raw = (stream.buffer.read().decode("utf-8-sig", errors="replace")
               if hasattr(stream, "buffer") else stream.read())
        payload = json.loads(raw or "null")
        if isinstance(payload, dict) and payload.get("hook_event_name") == PROMPT_EVENT:
            text = prompt_output(payload)
            if text is not None:
                sys.stdout.buffer.write((text + "\n").encode("utf-8", errors="replace"))
                sys.stdout.buffer.flush()
            return 0
        if isinstance(payload, dict) and payload.get("hook_event_name") == STOP_EVENT:
            with contextlib.suppress(Exception):
                clear_turn(payload)              # first, so that a turn end that fails below leaves no stamp
            text = stop_output(payload)
            if text is None:                     # this hook continues nothing, so the turn may be over
                with contextlib.suppress(Exception):
                    stamp_turn(payload)
            line = status_line(payload)          # after it, so the count of this turn end's ask is the one shown
            if line is not None:
                text = json.dumps({**(json.loads(text) if text else {}), "systemMessage": line}, ensure_ascii=False)
            if text is not None:
                sys.stdout.buffer.write((text + "\n").encode("utf-8", errors="replace"))
                sys.stdout.buffer.flush()
            return 0
        text = build_output(payload)
        if text is not None:
            heartbeat_own(payload)
            sys.stdout.buffer.write((text + "\n").encode("utf-8", errors="replace"))
            sys.stdout.buffer.flush()
    except BaseException:
        pass
    return 0


# --------------------------------------------------------------------------- registration
# SELF-LOCATING, like the dispatch gate's bootstrap: the file it lands in is committed, so an
# absolute path would be one machine's truth travelling to every clone. Any failure is swallowed.
HOOK_BOOTSTRAP = (
    "import importlib.util, pathlib, sys\n"
    "try:\n"
    "    p = pathlib.Path.home() / '.claude/skills/gitos/scripts/compact_restore.py'\n"
    "    spec = importlib.util.spec_from_file_location('gitos_compact_restore', p)\n"
    "    mod = importlib.util.module_from_spec(spec)\n"
    "    spec.loader.exec_module(mod)\n"
    "    mod.hook_command(sys.stdin)\n"
    "except BaseException:\n"
    "    pass\n"
)


def hook_entry(event=EVENT):
    """The entry this hook registers: the same `args` on every event, which is its identity.

    Neither `async` nor `onFailure` is set. The `Stop` entry carries no status message, which
    would flash at the end of every turn.
    """
    engine = _engine()                     # the one interpreter choice all four hook writers share (WO-166)
    command, args = engine.hook_python(["-c", HOOK_BOOTSTRAP]) if engine else (sys.executable or "python",
                                                                               ["-I", "-c", HOOK_BOOTSTRAP])
    entry = {"type": "command", "command": command, "args": args,
             "statusMessage": "gitos compact_restore: restoring working state after compaction or clear"}
    if event in (STOP_EVENT, PROMPT_EVENT):
        del entry["statusMessage"]
    return entry


def _engine():
    path = Path(__file__).resolve().parent / "model_optimization.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location("_gitos_compact_model_optimization", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception:
        return None


def ensure_hook(root, engine=None):
    """Register this hook in `<root>/.claude/settings.json`. -> (status, detail).

    Reuses the optimization helper's writer, which appends beside whatever it finds and is
    idempotent on the entry's `args`.
    """
    engine = _engine() if engine is None else engine
    if engine is None:
        return "skipped", "model_optimization.py not found beside compact_restore.py"
    status, detail = engine.ensure_settings_hook(root, entry=hook_entry(), matchers=HOOK_MATCHERS)
    if status == "skipped":
        return status, detail
    stop_status, _ = engine.ensure_settings_hook(root, entry=hook_entry(STOP_EVENT),
                                                 matchers=STOP_MATCHERS)
    prompt_status, _ = engine.ensure_settings_hook(root, entry=hook_entry(PROMPT_EVENT), matchers=PROMPT_MATCHERS)
    migrated = _widen_matcher(root, engine, EVENT, hook_entry(), OLD_MATCHERS, MATCHER)
    added = []
    if status != "present":
        added.append(detail)
    if stop_status in ("appended", "created"):
        added.append(STOP_EVENT)
    if prompt_status in ("appended", "created"):
        added.append(PROMPT_EVENT)
    if migrated:
        added.append(f"matcher widened to {MATCHER}")
    if not added:
        return "present", detail
    return ("created" if status == "created" else "appended"), ", ".join(added)


def _widen_matcher(root, engine, event, entry, old, new):
    """Upgrade a registration of the hook `entry` on `event` from one of the `old` matchers to `new`, in place. -> True if changed.

    The engine's writer recognises an entry by its `args` and then leaves it alone, so an entry
    registered under an earlier matcher would stay on it for ever. Rewriting its matcher here
    keeps it one entry firing once per event. If the old group also holds some other command, ours
    is moved into a group of its own so that command's scope does not widen with it. The dispatch
    gate calls this too.
    """
    path = Path(root) / ".claude" / "settings.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
        groups = doc["hooks"][event]
    except (OSError, ValueError, KeyError, TypeError):
        return False
    if not isinstance(groups, list):
        return False
    changed, result = False, []
    for group in groups:
        mine = isinstance(group, dict) and group.get("matcher") in old \
            and isinstance(group.get("hooks"), list) \
            and [h for h in group["hooks"] if engine.same_hook(h, entry)]
        if not mine:
            result.append(group)
            continue
        changed = True
        others = [h for h in group["hooks"] if h not in mine]
        if others:
            result.append({**group, "hooks": others})
            result.append({"matcher": new, "hooks": mine})
        else:
            result.append({**group, "matcher": new})
    if not changed:
        return False
    doc["hooks"][event] = result
    engine.write_json_atomic(path, doc)
    return True


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["quiet"]:
        return quiet_command(argv[1:])
    if argv[:1] == ["rotate"]:
        return rotate_command(argv[1:])
    if argv[:1] == ["inventory"]:
        return inventory_command(argv[1:])
    if argv[:1] == ["read-back"]:
        return read_back_command(argv[1:])
    if argv[:1] == ["windows"]:
        return windows_command(argv[1:])
    if argv[:1] == ["now"]:
        print(datetime.now().astimezone().isoformat(timespec="seconds"))
        return 0
    parser = argparse.ArgumentParser(description="Restore working state after compaction.")
    parser.add_argument("command", choices=("hook", "install"))
    parser.add_argument("root", nargs="?", default=".")
    args = parser.parse_args(argv)
    if args.command == "hook":
        return hook_command(sys.stdin)
    root = Path(args.root).resolve()
    status, detail = ensure_hook(root)
    print(f"gitos compact_restore: {status} in {root / '.claude' / 'settings.json'}"
          f"{f' - {detail}' if detail else ''}")
    return 0 if status != "skipped" else 3


if __name__ == "__main__":
    raise SystemExit(main())
