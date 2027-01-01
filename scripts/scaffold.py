"""Scaffold a project's GitOS pipeline (+ optional brain).

Lays the working-system structure into a target repo: the `.gitos/` work-order
ledger, the three role pointers, the handoff skeleton, and — by default — the
per-repo brain. Also writes a project-scoped memory pointer so the role survives
context compaction.

The script lays empty/skeleton files and — unless `--git skip` — ensures the repo is
under version control: with `--git ensure` (default) it reports its intent, then runs
`git init` + lays a starter `.gitignore`/`.gitattributes` when no repo is detected
(robust detection: `.git` as a dir or file, or a parent work-tree). It does NOT ingest,
fill the handoff, or COMMIT — those are agent/operator actions (see
references/roles/inception.md; the initial baseline commit is the inception agent's step).
It is idempotent: it creates missing files but never overwrites existing ones, and never
re-inits a repo that is already under git, so re-running fills gaps without clobbering state.

Usage:
    python scaffold.py <PROJECT_ROOT>
        [--home {auto,.gitos,.pipeline,outputs/debug,docs/agents}]   default: auto
        [--brain {on,off}]                                    default: on
        [--roles {all,diagnostic}]                            default: all
        [--domain <hint>]                                     default: none (generic)
        [--git {ensure,offer,skip}]                           default: ensure

Home detection (`--home auto`, first match wins):
    1. existing <root>/.gitos/         -> use it (unified home)
    2. existing <root>/outputs/debug/  -> adopt in place (LEGACY back-compat)
    3. existing <root>/.pipeline/      -> use it (LEGACY)
    4. existing <root>/docs/agents/    -> use it
    5. none of the above               -> create <root>/.gitos/  (unified default)

`--roles diagnostic --brain off` reproduces the legacy diagnostic-only file set.
"""

from __future__ import annotations

import argparse
import difflib
import importlib.util
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
ASSETS = SKILL_DIR / "assets"

ROLES = ("inception", "orchestrator", "diagnostic", "assessor")


VERSION_TEXT_RE = re.compile(r"[vV]?(\d+)(?:\.(\d{2}))?")


def parse_version(text: str) -> "int | None":
    """A release number as the integer it is stamped as: `99`, `1.00` (= 100), `v1.07` (= 107); else None."""
    m = VERSION_TEXT_RE.fullmatch(text.strip())
    if m is None:
        return None
    return int(m.group(1)) if m.group(2) is None else int(m.group(1)) * 100 + int(m.group(2))


def engine_version() -> "int | None":
    """The engine's ENGINE_VERSION from the skill's VERSION file, as an integer (None if unreadable)."""
    try:
        return parse_version((SKILL_DIR / "VERSION").read_text(encoding="utf-8"))
    except OSError:
        return None


def find_bridge(root: Path, home: Path) -> "str | None":
    """Return the repo-relative POSIX path to a BRIDGE.md, or None.

    Mirrors the upgrade Step-0 scan precedence (references/upgrade.md / WO-005):
    <root>/BRIDGE.md -> <root>/prompts/BRIDGE.md -> <home>/BRIDGE.md. First hit wins.
    A bridge marks the repo as a profiled (Custom) product; its absence means Standard.
    """
    for cand in (root / "BRIDGE.md", root / "prompts" / "BRIDGE.md", home / "BRIDGE.md"):
        if cand.is_file():
            try:
                return cand.resolve().relative_to(root).as_posix()
            except ValueError:
                return str(cand).replace("\\", "/")
    return None


ROLE_SUMMARIES = {
    "inception": (
        "One-time bootstrapper. Runs a short interview, scaffolds the pipeline + the "
        "brain, seeds the brain at the chosen depth, fills HANDOFF.md, ensures version "
        "control (auto-inits git if absent). Then hands control to the orchestrator. Sets "
        "up the working SYSTEM, not application source."
    ),
    "orchestrator": (
        "Persistent coordinator. Each session reads INDEX.md + RESUME.md + "
        "the brain, and HANDOFF.md until the first order is resolved and before "
        "acceptance criteria or hold-out work. Drives the project with the operator. Authors and prioritizes "
        "work-orders. Invokes the diagnostic finder for evidence. Dispatches and "
        "verifies implementer agents. Stewards the brain (inline upsert -> checkpoint "
        "reconcile -> brain_lint), recording a decision page for a non-trivial "
        "choice that passes the write test. May authorize edits."
    ),
    "diagnostic": (
        "Read-only finder. Scans the nine anomaly families and writes "
        "evidence-first work-orders into the INDEX. Never edits "
        "production code. Invoked by the orchestrator for evidence, or directly by the "
        "operator ('audit this')."
    ),
    "assessor": (
        "Read-only judge of direction, started only by the operator ('assess this "
        "project'). Asks whether the work serves the goal and what the project is "
        "fooling itself about. Verifies claims against code and tests. Asks the live "
        "orchestrator by direct message. Writes one durable report under "
        "<home>/assessments/. Edits nothing else. Refuses while a sprint runs."
    ),
}


def project_memory_dirname(project_root: Path) -> str:
    """Convert an absolute project path to the auto-memory directory name.

    Examples:
        D:\\projects\\my-app       ->  d--projects-my-app
        /home/user/projects/foo    ->  home-user-projects-foo
    """
    abs_str = str(project_root.resolve()).replace("\\", "/")
    if ":" in abs_str:
        drive, rest = abs_str.split(":", 1)
        drive = drive.lower()
        rest = rest.lstrip("/").rstrip("/").replace("/", "-")
        return f"{drive}--{rest}"
    rest = abs_str.lstrip("/").rstrip("/").replace("/", "-")
    return rest


def write_if_missing(path: Path, content: str) -> bool:
    """Write content to path only if it doesn't exist. Returns True if written."""
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True


def gitkeep(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    keep = path / ".gitkeep"
    if not keep.exists():
        keep.write_text("", encoding="utf-8")


def read_template(rel: str) -> str:
    tpl = ASSETS / rel
    if not tpl.exists():
        raise FileNotFoundError(f"missing template: {tpl}")
    return tpl.read_text(encoding="utf-8")


_RULE_TAG_RE = re.compile(r"<!-- rule:([a-z0-9][a-z0-9-]*) -->")
_RULE_ITEM_RE = re.compile(r"^\s*([-*]|\d+[a-z]?\.)\s")
_RULE_PLACEHOLDER_RE = re.compile(r"\{\{RULE:([a-z0-9][a-z0-9-]*)\}\}")


def rule_text(rule_id: str, skill_dir: "Path | None" = None) -> str:
    """The canonical text of the paragraph that carries `<!-- rule:ID -->`, as a copy-ready single line: the tag, the
    list marker and a leading bold label removed, whitespace collapsed, `<home>` left as written. A copy that must survive
    compaction (the CLAUDE.md anchor) is generated from this, never typed a second time; `.gitos/tools/rules.json`
    `copies` pins its hash. Raises when the tag is absent or present more than once under SKILL.md and references/."""
    base = skill_dir or SKILL_DIR
    found = []
    for path in [base / "SKILL.md", *sorted((base / "references").rglob("*.md"))]:
        lines = path.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
        for i, line in enumerate(lines):
            if f"<!-- rule:{rule_id} -->" in line:
                found.append((lines, i))
    if len(found) != 1:
        raise ValueError(f"rule:{rule_id} is present {len(found)} times, expected once")
    lines, i = found[0]
    s = i
    while s > 0 and not _RULE_ITEM_RE.match(lines[s]) and lines[s - 1].strip() != "":
        s -= 1
    e = i
    while e + 1 < len(lines) and lines[e + 1].strip() != "" and not _RULE_ITEM_RE.match(lines[e + 1]) \
            and not lines[e + 1].startswith("#"):
        e += 1
    para = " ".join(_RULE_TAG_RE.sub("", "\n".join(lines[s:e + 1])).split())
    para = re.sub(r"^([-*]|\d+[a-z]?\.)\s+", "", para)
    return re.sub(r"^\*\*[^*]+\*\*\s*", "", para)


def render(text: str, **tokens: str) -> str:
    """Substitute {{KEY}} tokens via literal replace (safe with JSON/YAML braces). `{{RULE:id}}` is replaced by the
    canonical text of that rule (`rule_text`), with `<home>` read as the HOME token when one is given."""
    def _rule(m: "re.Match") -> str:
        body = rule_text(m.group(1))
        return body.replace("<home>", tokens["HOME"]) if "HOME" in tokens else body
    text = _RULE_PLACEHOLDER_RE.sub(_rule, text)
    for key, val in tokens.items():
        text = text.replace("{{" + key + "}}", val)
    return text


CLAUDE_ANCHOR_START = "<!-- gitos:agent-system START -->"
CLAUDE_ANCHOR_END = "<!-- gitos:agent-system END -->"


def carried_lines(old_block: str, new_block: str) -> "list[str]":
    """Lines inside the OLD managed block that the refreshed block does not account for.

    The block is engine-managed, so a refresh SHOULD replace drifted engine text — that is
    its entire purpose. But content the engine never wrote (a profile `_meta` pointer, an
    operator note) must survive that refresh: destroying it is silent data loss (WO-029
    class 6). difflib separates the two deterministically:

      * `delete` opcodes — old lines with no counterpart at all in the incoming block. This
        is foreign content: carried.
      * `replace` opcodes — an old line swapped for a similar new one, i.e. ordinary drift.
        Carried ONLY when the line has no close counterpart among the incoming lines
        (difflib's own documented 0.6 cutoff), which catches a wholly-rewritten block
        without treating normal drift as content.

    Blank lines are never content. Relative order is preserved. `autojunk=False` keeps the
    result deterministic regardless of block size.

    Known trade-off: the engine cannot know what an OLDER template said, so a line a future
    template legitimately RETIRES is carried forward rather than dropped. That errs toward
    preserving, and the carry is always REPORTED — never silent. Deleting it is then a
    visible one-line operator edit; the reverse (a silent delete) is unrecoverable.
    """
    old_lines = old_block.splitlines()
    new_lines = new_block.splitlines()
    out: list[str] = []
    sm = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag not in ("delete", "replace"):
            continue
        cand = new_lines[j1:j2] if tag == "replace" else []
        for line in old_lines[i1:i2]:
            if not line.strip():
                continue                      # blank lines are never content
            if cand and difflib.get_close_matches(line, cand, n=1, cutoff=0.6):
                continue                      # ordinary drift: a successor is in the new block
            out.append(line)
    return _drop_reflowed(old_lines, new_lines, out)


def _drop_reflowed(old_lines: "list[str]", new_lines: "list[str]", carried: "list[str]") -> "list[str]":
    """A line-level diff reads the same engine paragraph, re-wrapped, as foreign content. A carried line whose old PARAGRAPH
    (a run of lines between blank lines) is mostly found (in runs of 8 characters or more, in order) inside one paragraph of the incoming block is that
    paragraph reworded or reflowed, so it is not carried; a paragraph with no such counterpart still is."""
    def paragraphs(lines: "list[str]") -> "list[tuple[int, int]]":
        spans, start = [], None
        for k, ln in enumerate(lines + [""]):
            if ln.strip() and start is None:
                start = k
            elif not ln.strip() and start is not None:
                spans.append((start, k))
                start = None
        return spans

    flat_new = [" ".join(" ".join(new_lines[a:b]).split()) for a, b in paragraphs(new_lines)]
    kept = list(carried)
    for a, b in paragraphs(old_lines):
        text = " ".join(" ".join(old_lines[a:b]).split())
        for cand in flat_new:
            sm = difflib.SequenceMatcher(None, text, cand, autojunk=False)
            if sum(m.size for m in sm.get_matching_blocks() if m.size >= 8) >= 0.6 * len(text):
                kept = [ln for ln in kept if ln not in old_lines[a:b]]
                break
    return kept


def ensure_claude_section(claude_path: Path, section: str) -> "tuple[str, list[str]]":
    """Upsert the gitos managed block (the canary's durable recovery seed, WO-028) into a
    repo-root CLAUDE.md — the harness re-injects CLAUDE.md into every context window, so the
    marker requirement + recovery trigger survive here even when the skill directive washes
    out. MANAGED BLOCK ONLY: content outside the START/END markers is never touched.

    NEVER SILENTLY DELETES (WO-029 class 6). Content found inside the block that the refresh
    does not account for is CARRIED THROUGH — re-emitted just inside the END marker — and
    reported to the caller. It is preserved in place rather than relocated outside the
    markers, because moving it would violate the one invariant this function guarantees:
    content outside the markers is never touched.

    -> (status, carried) where status is 'created' (no file), 'updated' (block replaced),
       'preserved' (block replaced AND unrecognized in-block lines carried through),
       'unchanged' (idempotent no-op), or 'appended' (file existed without the block), and
       `carried` lists the lines carried through. Never raises on ordinary content.
    """
    block = section.rstrip("\n")
    if not claude_path.exists():
        claude_path.parent.mkdir(parents=True, exist_ok=True)
        claude_path.write_text(block + "\n", encoding="utf-8")
        return "created", []
    existing = claude_path.read_text(encoding="utf-8")
    if CLAUDE_ANCHOR_START in existing and CLAUDE_ANCHOR_END in existing:
        i = existing.index(CLAUDE_ANCHOR_START)
        j = existing.index(CLAUDE_ANCHOR_END, i) + len(CLAUDE_ANCHOR_END)
        carried = carried_lines(existing[i:j], block)
        new_block = block
        if carried:
            # re-emit the unrecognized lines just inside the END marker: stable (a re-run
            # finds them there and carries them to the same place -> idempotent).
            if CLAUDE_ANCHOR_END in block:
                head = block[:block.rindex(CLAUDE_ANCHOR_END)].rstrip("\n")
                new_block = (head + "\n\n" + "\n".join(carried) + "\n"
                             + CLAUDE_ANCHOR_END)
            else:                              # markerless section: never drop the content
                new_block = block + "\n" + "\n".join(carried)
        new = existing[:i] + new_block + existing[j:]      # preserve everything outside
        if new == existing:
            return "unchanged", carried
        claude_path.write_text(new, encoding="utf-8")
        return ("preserved" if carried else "updated"), carried
    sep = "" if existing.endswith("\n\n") else ("\n" if existing.endswith("\n") else "\n\n")
    claude_path.write_text(existing + sep + block + "\n", encoding="utf-8")
    return "appended", []


def model_optimization_module():
    """The engine's optimization helper, loaded from this `scripts/` dir BY PATH.

    By path rather than by `import` so it resolves the same however scaffold itself was
    invoked. Returns None when the file is absent, because a missing optional helper must
    degrade to "one seam not laid, and said so" rather than take scaffolding down.
    """
    path = Path(__file__).resolve().parent / "model_optimization.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location("_gitos_scaffold_model_optimization", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception:
        return None


# --------------------------------------------------------------------------- dispatch gate
# The tier policy's mechanism at the boundary where it has to hold. Loaded the same way and for
# the same reasons as the helper above: by path, and a missing optional file degrades to "one
# seam not laid, and said so" rather than taking scaffolding down.
#
# THE DEFINITIONS, and why they are the better half. A subagent definition carries `model` and
# `effort` of its own, so the tier attaches to the agent TYPE and needs no cooperation from
# whatever spawns it. A read-only sweep is what the tier mapping sends to `light`; a definition
# carrying that pair routes it correctly by construction, with nothing to remember at call time.
# Written with `write_if_missing`, so an operator's own definition of the same type is never
# clobbered. `general-purpose` deliberately gets NO definition: its tier depends on the task it
# is handed, so any pair here would be invented rather than derived.
# `gitos-implementer` carries only `maxTurns`, the worker turn cap (a harness setting, so a runaway worker is
# stopped where a request in a brief is not); model and effort come from the dispatch.
CLAUDE_AGENT_DEFINITIONS = ("Explore.md", "Plan.md", "gitos-implementer.md")


def dispatch_guard_module():
    """The engine's dispatch-boundary gate, loaded from this `scripts/` dir BY PATH, or None."""
    path = Path(__file__).resolve().parent / "dispatch_guard.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location("_gitos_scaffold_dispatch_guard", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception:
        return None


def compact_restore_module():
    """The engine's post-compaction restore hook, loaded from this `scripts/` dir BY PATH, or None."""
    path = Path(__file__).resolve().parent / "compact_restore.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location("_gitos_scaffold_compact_restore", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception:
        return None


def slice_guard_module():
    """The slice-edit hook (keeps a slice implementer to its own slice file), loaded from this `scripts/` dir BY PATH, or None."""
    path = Path(__file__).resolve().parent / "slice_guard.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location("_gitos_scaffold_slice_guard", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception:
        return None


def worktree_module():
    """The engine's worktree lifecycle tool, loaded from this `scripts/` dir BY PATH, or None."""
    path = Path(__file__).resolve().parent / "worktree.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location("_gitos_scaffold_worktree", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception:
        return None


# ---------------------------------------------------------------- the owner board (WO-122)
BOARD_SRC = ASSETS / "board" / "board.py"
BOARD_UI_SRC = ASSETS / "board" / "ui"
BOARD_VERSION_RE = re.compile(rb"(?m)^BOARD_VERSION = (\d+)\s*$")
BOARD_IGNORE_COMMENT = "# The owner board's data (answers, notes, cards) stays on this machine. board.py and board.json are tracked."
ARCHIVE_IGNORE_COMMENT = "# A worktree's kept files (worktree-archive/) stay on this machine: copies of work that never reached the repo."
CONTEXT_IGNORE_COMMENT = "# The /context measurement (context-measure.json) is this machine's: the client, model and window it recorded."
FLOW_IGNORE_COMMENT = "# The orchestrator's read verdicts (flow-state/) are this machine's: each holds for one branch head."


def board_module():
    """The engine's board source (`assets/board/board.py`), loaded BY PATH; it computes the port and board.json."""
    spec = importlib.util.spec_from_file_location("_gitos_scaffold_board", BOARD_SRC)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _board_version(data: bytes) -> "int | None":
    m = BOARD_VERSION_RE.search(data)
    return int(m.group(1)) if m else None


def _ui_files(base: Path) -> dict:
    """Every file under `base` as {posix path relative to base: bytes}; {} when there is no such folder."""
    if not base.is_dir():
        return {}
    return {f.relative_to(base).as_posix(): f.read_bytes() for f in sorted(base.rglob("*")) if f.is_file()}


def ensure_board_ui(root: Path, board: Path, refreshed: bool) -> None:
    """`<board>/ui/` is the board's page (WO-153), the engine's files alone: a repo's own pages, data and look live elsewhere
    in the board folder and are never touched here. Written whole when the folder is absent or board.py was just refreshed
    (files the engine no longer ships are removed); else only a missing file is added, and a file that differs from the
    engine's is reported and left, as board.py is at the same version."""
    src, dest = _ui_files(BOARD_UI_SRC), board / "ui"
    have = _ui_files(dest)
    norm = lambda b: b.replace(b"\r\n", b"\n")
    rel = lambda f: str(f.relative_to(root)).replace("\\", "/")
    if not src:
        print(f"NOTE the engine ships no board page files at {BOARD_UI_SRC}. Left as it is: {rel(dest)}")
        return
    whole = refreshed or not have
    differs = []
    for name, data in src.items():
        f = dest / name
        if name in have and norm(have[name]) == norm(data):
            continue
        if name in have and not whole:
            differs.append(name)
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        WRITTEN.append(rel(f))
        print(f"OK   {'refreshed' if name in have else 'wrote'} {rel(f)}")
    if whole:
        for name in sorted(set(have) - set(src)):
            (dest / name).unlink()
            WRITTEN.append(rel(dest / name))
            print(f"OK   removed {rel(dest / name)} (the engine no longer ships it)")
    if differs:
        print(f"NOTE {rel(dest)} differs from the engine copy in {', '.join(differs)}. Left as it is")
    elif all(norm(have.get(n, b"")) == norm(d) for n, d in src.items()):
        print(f"SKIP current {rel(dest)}")


def ensure_board(root: Path, home: Path) -> dict:
    """Build or refresh `<home>/board/`. board.py: copied when absent, refreshed when its BOARD_VERSION is older than
    the engine's, reported and left when it differs at the same version. ui/ (the page) follows it, see ensure_board_ui.
    board.json: written once (the derived, bind-tested port and a random board_id) and never touched again; data/ is
    never touched. -> board.json."""
    board = home / "board"
    dest = board / "board.py"
    src = BOARD_SRC.read_bytes()
    refreshed = False
    if not dest.exists():
        board.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(src)
        report(True, dest, root)
        refreshed = True
    else:
        have = dest.read_bytes()
        mine, theirs = _board_version(src), _board_version(have)
        rel = str(dest.relative_to(root)).replace("\\", "/")
        if have.replace(b"\r\n", b"\n") == src.replace(b"\r\n", b"\n"):
            print(f"SKIP current {rel}")
        elif theirs is None or (mine is not None and theirs < mine):
            dest.write_bytes(src)
            WRITTEN.append(rel)
            refreshed = True
            print(f"OK   refreshed {rel} (BOARD_VERSION {theirs} -> {mine}, and the prior bytes are in git)")
        else:
            print(f"NOTE {rel} differs from the engine copy at BOARD_VERSION {theirs}. Left as it is")
    ensure_board_ui(root, board, refreshed)
    cfg_path = board / "board.json"
    existed = cfg_path.is_file()
    cfg = board_module().make_config(board)
    report(not existed, cfg_path, root)
    return cfg


def board_tokens(root: Path, home: Path, label: str) -> "tuple[dict, bool]":
    """The tokens the CLAUDE.md block and RESUME carry for the owner board, and whether this home routes to a hub.
    Its own board: built or refreshed here. A hub (`<home>/board-route.json`): nothing is built here and none of the hub's
    files is written except through the hub's own `board.py register-tab`. Raises ValueError, said as an error."""
    board = board_module()
    try:
        route = board.route(home)
    except board.BoardError as e:
        raise ValueError(str(e))
    if route is None:
        cfg = ensure_board(root, home)
        return {"BOARD_CMD": f"python {label}/board/board.py ensure", "BOARD_WHERE": f"`{label}/board/` · port {cfg['port']}",
                "BOARD_URL": f"http://{board.host_of(cfg)}:{cfg['port']}/"}, False
    hub, tab = Path(route["board"]), route["tab"]
    if not (hub / "board.py").is_file() or not (hub / "board.json").is_file():
        raise ValueError(f"board-route.json names a hub with no board.py and board.json at {hub}")
    cp = subprocess.run([sys.executable, str(hub / "board.py"), "register-tab", tab, "--repo", str(root)],
                        capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(hub))
    if cp.returncode != 0:
        raise ValueError(f"the hub did not register tab {tab}: {(cp.stderr or cp.stdout).strip()[-300:]}")
    print(f"OK   {cp.stdout.strip()}")
    cfg = json.loads((hub / "board.json").read_text(encoding="utf-8"))
    where = hub.as_posix()
    return {"BOARD_CMD": f"python {where}/board.py ensure --tab {tab}", "BOARD_WHERE": f"the hub `{where}` · tab `{tab}`",
            "BOARD_URL": f"http://{board.host_of(cfg)}:{cfg['port']}/#{tab}"}, True


# The two lines of the Owner board section that name the board. Each matches the engine's own wording and nothing after it.
# A `Start or find it` line is the board line only when its command runs a `board.py` with `ensure`.
RESUME_BOARD_WHERE = re.compile(r"(?m)^Location (?:the hub )?`[^`\r\n]*` · (?:port \d+|tab `[^`\r\n]*`) · https?://\S*[^\s.,;)]")
RESUME_BOARD_CMD = r"[^`\r\n]*(?<![\w.-])board\.py\b[^`\r\n]* ensure\b[^`\r\n]*"
RESUME_BOARD_START = re.compile(r"(?m)^Start or find it: `(" + RESUME_BOARD_CMD + r")`")
# A one-word Python launcher (`python3.12`, `py`, with or without a folder and `.exe`) and no option after it.
PY_LAUNCHER = re.compile(r"""(?i)(?:[^\s"']*[\\/])?(?:python[^\s\\/"']*|py(?:\.exe)?)(?= +[^- ])""")


def _board_lines(section_now: str, block: str, eol: str) -> str:
    """`section_now` with its two board lines as `block` has them. A missing line is added, and every other byte stays.
    Python launchers count as one command: the word the section has is kept."""
    where = RESUME_BOARD_WHERE.search(block).group(0)
    start = RESUME_BOARD_START.search(block)
    line, cmd = start.group(0), start.group(1)
    have = RESUME_BOARD_START.search(section_now)
    if have:
        word = PY_LAUNCHER.match(have.group(1))
        if word:
            line = line.replace(f"`{cmd.split(' ', 1)[0]} ", f"`{word.group(0)} ", 1)
        section_now = section_now[:have.start()] + line + section_now[have.end():]
    loc = RESUME_BOARD_WHERE.search(section_now)
    if loc:
        section_now = section_now[:loc.start()] + where + section_now[loc.end():]
    start_at = RESUME_BOARD_START.search(section_now)
    if loc and start_at:
        return section_now
    if start_at:
        return section_now[:start_at.start()] + where + eol + section_now[start_at.start():]
    if loc:
        cut = section_now.find("\n", RESUME_BOARD_WHERE.search(section_now).end())
        if cut < 0:
            return section_now + eol + line
        return section_now[:cut + 1] + line + eol + section_now[cut + 1:]
    cut = len(section_now.rstrip("\r\n"))
    return section_now[:cut] + eol + eol + where + eol + line + section_now[cut:]


def ensure_resume_board(resume: Path, section: str, replace: bool = False) -> str:
    """Insert the `## Owner board` section into an existing RESUME that lacks it (before `## Waiting on whom`, else
    before `## Next three steps` of an older RESUME, else at the end). With `replace` (a hub route), a section that is there
    gets its two board lines brought up to date. It ends at the next `## ` heading or `---` line. Nothing else is rewritten.
    -> "added", "updated", or "" when nothing was written."""
    raw = resume.read_bytes().decode("utf-8")
    eol = "\r\n" if "\r\n" in raw else "\n"
    block = section.replace("\r\n", "\n").replace("\n", eol)
    have = re.search(r"(?m)^##\s+Owner board\b", raw)
    if have:
        stop = re.compile(r"(?m)^(?:##[ \t]|---[ \t]*\r?$)").search(raw, have.end())
        end = stop.start() if stop else len(raw)
        if not replace:
            return ""
        section_now = raw[have.start():end]
        fixed = _board_lines(section_now, block, eol)
        if fixed == section_now:
            return ""
        resume.write_bytes((raw[:have.start()] + fixed + raw[end:]).encode("utf-8"))
        return "updated"
    m = re.search(r"(?m)^## Waiting on whom", raw) or re.search(r"(?m)^## Next three steps", raw)
    if m:
        new = raw[:m.start()] + block + raw[m.start():]
    else:
        new = raw.rstrip("\r\n") + eol + eol + block
    resume.write_bytes(new.encode("utf-8"))
    return "added"


def resume_board_section(rendered_resume: str) -> str:
    """The `## Owner board` section of the rendered RESUME template, through its closing `---` line."""
    text = rendered_resume.replace("\r\n", "\n")
    i = text.index("## Owner board")
    j = text.index("\n---\n", i) + len("\n---\n")
    return text[i:j] + "\n"


def ensure_home_ignored(root: Path, home_label: str, subs: list[tuple[str, str]]) -> list[tuple[str, bool]]:
    """Make each `<home>/<sub>` ignored in a git repo; `subs` is (sub, comment) pairs, one comment-and-line block each.
    -> [(line, appended)] in order. A path git already ignores, or a line already in .gitignore, is not written again."""
    path = root / ".gitignore"
    out = []
    for sub, comment in subs:
        line = f"{home_label}/{sub}"
        try:
            cp = subprocess.run(["git", "-C", str(root), "check-ignore", "-q", f"{line}x" if line.endswith("/") else line],
                                capture_output=True, text=True)
            if cp.returncode == 0:
                out.append((line, False))
                continue
        except OSError:
            pass
        data = path.read_bytes() if path.exists() else b""
        if line.encode("utf-8") in data.replace(b"\r\n", b"\n").split(b"\n"):
            out.append((line, False))
            continue
        eol = b"\r\n" if b"\r\n" in data else b"\n"
        if data and not data.endswith(b"\n"):
            data += eol
        data += ("\n" + comment + "\n" + line + "\n").encode("utf-8").replace(b"\n", eol)
        path.write_bytes(data)
        out.append((line, True))
    return out


def detect_home(root: Path, requested: str) -> tuple[Path, str]:
    """Return (home_dir, label). label in {'.gitos','.pipeline','outputs/debug','docs/agents'}."""
    if requested != "auto":
        return root / requested, requested
    if (root / ".gitos").is_dir():
        return root / ".gitos", ".gitos"
    if (root / "outputs" / "debug").is_dir():
        return root / "outputs" / "debug", "outputs/debug"
    if (root / ".pipeline").is_dir():
        return root / ".pipeline", ".pipeline"
    if (root / "docs" / "agents").is_dir():
        return root / "docs" / "agents", "docs/agents"
    return root / ".gitos", ".gitos"


WRITTEN: list[str] = []   # files laid this run via report(); feeds the refresh summary


def report(written: bool, path: Path, base: Path) -> None:
    try:
        rel = path.relative_to(base)
    except ValueError:
        rel = path
    if written:
        WRITTEN.append(str(rel).replace("\\", "/"))
    print(f"{'OK   wrote' if written else 'SKIP exists'} {rel}")


# --------------------------------------------------------------------------- git (WO-011)
# gitos guarantees version control: the .gitos/ ledger + brain are only a durable audit
# trail under git, so `--git ensure` (default) inits a repo when none is found. See the
# ADR brain/wiki/decisions/ensure-git-at-init.md and references/roles/inception.md.

STARTER_GITATTRIBUTES = (
    "# Normalize line endings: store LF in the repo, check out native per platform.\n"
    "* text=auto\n"
)


def has_git(root: Path) -> bool:
    """Robust 'is this path under version control?' check.

    Stricter than the naive `(root/'.git').is_dir()`: `.exists()` catches `.git` as a
    DIR *or* a FILE (git worktrees / submodules use a `gitdir:` pointer file), and
    `git rev-parse --is-inside-work-tree` catches parent-repo nesting (a project root
    that sits inside an outer repo with no local `.git`). Missing git binary -> False.
    """
    if (root / ".git").exists():
        return True
    try:
        cp = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
            text=True, capture_output=True,
        )
    except OSError:
        return False
    return cp.returncode == 0 and cp.stdout.strip() == "true"


def git_init(root: Path) -> bool:
    """Run `git init` on `root`. Returns True on success. Never raises: a missing git
    binary or a non-zero return prints a clear warning and returns False (scaffold still
    succeeds — it laid its files; ensuring git is best-effort if the environment lacks it)."""
    try:
        cp = subprocess.run(["git", "init", str(root)], text=True, capture_output=True)
    except OSError:
        print("GIT  WARNING: git executable not found — could not initialize a repo. "
              "Install git, then run `git init` here so the audit trail is durable.")
        return False
    if cp.returncode != 0:
        print(f"GIT  WARNING: `git init` failed (rc={cp.returncode}): "
              f"{(cp.stderr or cp.stdout).strip()[:200]}")
        return False
    return True


def starter_gitignore(home_label: str, brain_on: bool) -> str:
    """A generic starter .gitignore: ignore caches/editor cruft, but NEVER the pipeline
    home (the audit trail). Profiles/projects extend it. Home-aware so it tracks the
    configured home (.gitos/.pipeline/...) rather than hard-coding `.gitos/`."""
    lines = [
        "# gitos starter .gitignore — generic. Extend per project/profile.",
        f"# The home '{home_label}/' is the audit trail and is intentionally NOT ignored.",
        "",
        "# Python",
        "__pycache__/",
        "*.py[cod]",
        "*.egg-info/",
        ".pytest_cache/",
        ".mypy_cache/",
        ".ruff_cache/",
        "",
        "# Editors / OS",
        ".idea/",
        ".vscode/",
        "*.swp",
        ".DS_Store",
        "Thumbs.db",
    ]
    if brain_on:
        lines += [
            "",
            "# Brain extracted-text cache (regenerable from raw/) — keep the dir, drop the cache.",
            f"{home_label}/brain/raw/_extracted/*",
            f"!{home_label}/brain/raw/_extracted/.gitkeep",
        ]
    # Federation opt-in is PER CHECKOUT (scripts/federation.py): the opt-in file carries a
    # stable id and an exposure posture, so a clone/worktree must arrive UNFEDERATED rather
    # than inherit them. Exactly ONE path inside the home is ignored — everything else there
    # is the audit trail and stays tracked. Laid unconditionally: federation is orthogonal to
    # the brain, and a repo that opts in later should not need this line back-filled.
    lines += [
        "",
        "# Federation opt-in is per checkout — this ONE file in the tracked home stays untracked.",
        f"{home_label}/federation.json",
    ]
    # The model-optimization session baseline is PER SESSION (references/model-optimization.md):
    # the transient record holds this session's observed model/effort pair and its provenance,
    # so a clone/worktree must arrive with NO baseline rather than inherit one it could dispatch
    # against. One more path inside the tracked home; laid on the same reasoning as the line
    # above, and a repo that enables optimization later should not need it back-filled.
    lines += [
        "",
        "# The optimization baseline is per session — this ONE transient file stays untracked.",
        f"{home_label}/model-optimization-session.json",
    ]
    # The owner board's data is this machine's (answers, notes, the bound plan and draft bytes); board.py and
    # board.json are tracked, so a clone carries the board and its port but none of the answers.
    lines += [
        "",
        BOARD_IGNORE_COMMENT,
        f"{home_label}/board/data/",
    ]
    lines += [
        "",
        ARCHIVE_IGNORE_COMMENT,
        f"{home_label}/worktree-archive/",
    ]
    lines += [
        "",
        CONTEXT_IGNORE_COMMENT,
        f"{home_label}/context-measure.json",
    ]
    lines += [
        "",
        FLOW_IGNORE_COMMENT,
        f"{home_label}/flow-state/",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Scaffold a GitOS pipeline + brain.")
    ap.add_argument("root")
    ap.add_argument("--home", default="auto", help="the home directory name under ROOT (default: auto-detect)",
                    choices=["auto", ".gitos", ".pipeline", "outputs/debug", "docs/agents"])
    ap.add_argument("--brain", default="on", choices=["on", "off"])
    ap.add_argument("--roles", default="all", choices=["all", "diagnostic"])
    ap.add_argument("--domain", default="")
    ap.add_argument("--bridge", default="",
                    help="repo-relative path to a domain-profile BRIDGE.md. When set "
                         "(or auto-detected) the brain meta is stamped Custom (WO-005)")
    ap.add_argument("--git", default="ensure", choices=["ensure", "offer", "skip"],
                    help="ensure (default): report then `git init` if no repo is detected. "
                         "skip: no git action. offer: legacy recommend-only (never runs git)")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"ERROR: not a directory: {root}", file=sys.stderr)
        return 1

    home, home_label = detect_home(root, args.home)
    legacy = home_label == "outputs/debug"
    project_name = root.name
    today = date.today().isoformat()
    posix_root = str(root).replace("\\", "/")
    tokens = dict(PROJECT_NAME=project_name, ROOT=posix_root, DATE=today, HOME=home_label,
                  DOMAIN=args.domain or "(generic)")

    home_existed = home.is_dir()
    home.mkdir(parents=True, exist_ok=True)
    print(f"OK   home = {home_label}{'  (LEGACY adopt-in-place)' if legacy else ''}")

    # WO-005 item D: a domain-profile BRIDGE marks this repo Custom. Explicit --bridge
    # wins; else auto-scan the upgrade Step-0 precedence. None => Standard (unchanged meta).
    bridge_rel = args.bridge.strip() or find_bridge(root, home)
    if bridge_rel:
        print(f"OK   profile bridge detected -> {bridge_rel} (repo classified Custom)")

    diagnostic_only = args.roles == "diagnostic"

    # ---- work side --------------------------------------------------------
    report(write_if_missing(home / "INDEX.md",
                            render(read_template("INDEX.md.tmpl"), **tokens)), home / "INDEX.md", root)
    gitkeep(home / "work-orders" / "resolved")
    print("OK   work-orders/resolved/")

    if not diagnostic_only:
        report(write_if_missing(home / "README.md",
                                render(read_template("pipeline-readme.md.tmpl"), **tokens)),
               home / "README.md", root)
        report(write_if_missing(home / "HANDOFF.md",
                                render(read_template("HANDOFF.md.tmpl"), **tokens)),
               home / "HANDOFF.md", root)

    # role pointers (all roles, or just diagnostic for legacy/back-compat)
    role_tpl = read_template("role-pointer.md.tmpl")
    target_roles = ROLES if not diagnostic_only else ("diagnostic",)
    for role in target_roles:
        rendered = render(
            role_tpl,
            ROLE=role.capitalize(),
            SKILL_BRIEF_PATH=f"~/.claude/skills/gitos/references/roles/{role}.md",
            ROLE_SUMMARY=ROLE_SUMMARIES[role],
            **tokens,
        )
        p = home / "roles" / f"{role}.md"
        report(write_if_missing(p, rendered), p, root)

    # ---- brain ------------------------------------------------------------
    if args.brain == "on" and not diagnostic_only:
        brain = home / "brain"
        report(write_if_missing(brain / "BRAIN.md",
                                render(read_template("brain/BRAIN.md.tmpl"), **tokens)),
               brain / "BRAIN.md", root)
        gitkeep(brain / "raw" / "_extracted")
        for sub in ("sources", "entities", "concepts", "decisions"):
            gitkeep(brain / "wiki" / sub)
        # The index is generated from page front matter (brain_lint --write-index); an empty brain
        # gets the empty generated index, so the first lint run finds no drift. There is no log.
        index_path = brain / "wiki" / "index.md"
        if not index_path.exists():
            spec = importlib.util.spec_from_file_location("_gitos_scaffold_brain_lint",
                                                          SKILL_DIR / "scripts" / "brain_lint.py")
            lint_mod = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = lint_mod   # a @dataclass resolves its module through sys.modules
            spec.loader.exec_module(lint_mod)
            index_path.parent.mkdir(parents=True, exist_ok=True)
            with open(index_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(lint_mod.build_index([]))
            report(True, index_path, root)
        else:
            report(False, index_path, root)
        meta = {"created": today, "engine_version": engine_version(),
                "last_ingest": None, "last_lint": None,
                "counts": {"sources": 0, "entities": 0, "concepts": 0, "decisions": 0}}
        if bridge_rel:
            ev = engine_version()
            meta["bridge"] = bridge_rel
            meta["last_reconciled_engine"] = ev
            meta["min_compatible_engine"] = ev
        report(write_if_missing(brain / ".brainmeta.json",
                                json.dumps(meta, indent=2) + "\n"),
               brain / ".brainmeta.json", root)
        # Copy the lint tool into the repo so `<home>/tools/brain_lint.py` — referenced by
        # BRAIN.md and the role briefs — actually exists, and the repo can lint its own
        # brain self-contained within its home. Byte copy (preserve LF); never clobber a copy.
        repo_lint = home / "tools" / "brain_lint.py"
        if repo_lint.exists():
            print(f"SKIP exists {repo_lint.relative_to(root)}")
        else:
            repo_lint.parent.mkdir(parents=True, exist_ok=True)
            repo_lint.write_bytes((SKILL_DIR / "scripts" / "brain_lint.py").read_bytes())
            print(f"OK   wrote {repo_lint.relative_to(root)}")
        print("OK   brain laid (page templates live in the skill: assets/brain/pages/)")

    # ---- state canary tool --------------------------------------------------
    # Copy the state-canary tool so `<home>/tools/canary.py` — referenced by SKILL.md
    # (## Canary) and the orchestrator brief's first-action — exists self-contained in the
    # home (the brain_lint pattern). NOT brain-gated: the canary checks the ledger, stamps,
    # lens registries, and links, which exist without a brain (it only *delegates* to
    # brain_lint when a brain is present). Byte copy (preserve LF); never clobber a copy.
    if not diagnostic_only:
        repo_canary = home / "tools" / "canary.py"
        if repo_canary.exists():
            print(f"SKIP exists {repo_canary.relative_to(root)}")
        else:
            repo_canary.parent.mkdir(parents=True, exist_ok=True)
            repo_canary.write_bytes((SKILL_DIR / "scripts" / "canary.py").read_bytes())
            print(f"OK   wrote {repo_canary.relative_to(root)}")

    # ---- harness declaration seed (WO-052) -----------------------------------
    # A minimal, NOT-yet-adopted `<home>/harness.json` plus the tool that reads it
    # (references/harness.md). `adopted: false` means nothing is checked and nothing is written
    # until the operator reviews `harness.py audit` and flips it; the canary shows a visible skip.
    # write_if_missing / never-clobber: an existing declaration is the operator's.
    if not diagnostic_only:
        repo_harness = home / "tools" / "harness.py"
        if repo_harness.exists():
            print(f"SKIP exists {repo_harness.relative_to(root)}")
        else:
            repo_harness.parent.mkdir(parents=True, exist_ok=True)
            repo_harness.write_bytes((SKILL_DIR / "scripts" / "harness.py").read_bytes())
            print(f"OK   wrote {repo_harness.relative_to(root)}")
        repo_decl = home / "harness.json"
        if repo_decl.exists():
            print(f"SKIP exists {repo_decl.relative_to(root)}")
        else:
            _hspec = importlib.util.spec_from_file_location(
                "_gitos_scaffold_harness", SKILL_DIR / "scripts" / "harness.py")
            _hmod = importlib.util.module_from_spec(_hspec)
            _hspec.loader.exec_module(_hmod)
            # bytes, not write_text: a text-mode write converts newlines to CRLF on Windows
            repo_decl.write_bytes((json.dumps(_hmod.starter_declaration(), indent=2) + "\n").encode("utf-8"))
            print(f"OK   wrote {repo_decl.relative_to(root)} (starter, adopted: false)")

    # ---- the owner board (WO-122) ------------------------------------------
    # `<home>/board/`: a plan, a send, a `claim()` approval and anything asked while the operator is away is a card on
    # this local page; a single in-window question is asked in chat. Built before the CLAUDE.md block and the RESUME,
    # which both carry its port. Full-role scaffolds only; the same pass is upgrade's step for a repo without one
    # (references/upgrade.md).
    hub_mode = False
    if not diagnostic_only:
        try:
            board_tok, hub_mode = board_tokens(root, home, home_label)
        except ValueError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            return 1
        tokens.update(board_tok)

    # ---- agents (operator-imported steering lenses) -----------------------
    # The roles apply on-demand "lens" context (read-on-demand approach context, NOT
    # the brain's facts). <home>/agents/index.md is the registry, empty until the first
    # `/gitos agent import`. Lands for full-role scaffolds (independent of --brain, since
    # lenses are not brain pages). write_if_missing keeps it idempotent and never clobbers
    # an operator's populated registry — the dir is created via the index.md parent.
    if not diagnostic_only:
        agents = home / "agents"
        report(write_if_missing(agents / "index.md",
                                render(read_template("agents/index.md.tmpl"), **tokens)),
               agents / "index.md", root)

    # ---- memory pointer ---------------------------------------------------
    memory_dir = Path.home() / ".claude" / "projects" / project_memory_dirname(root) / "memory"
    memory_dir.mkdir(parents=True, exist_ok=True)
    pointer = memory_dir / "gitos_role_brief.md"
    pointer_body = (
        f"---\nname: {project_name} gitos role brief\n"
        f"description: Reloadable pointer to the GitOS agent system for "
        f"{project_name}. Load when resuming work or restoring context after compaction\n"
        f"metadata:\n  type: reference\n---\n\n"
        f"This repo runs the **GitOS** agent system. Home: "
        f"`{posix_root}/{home_label}/`.\n\n"
        f"Default re-entry role: **orchestrator**. On a fresh/compacted session, invoke the "
        f"`gitos` skill and read, in order:\n"
        f"- `{home_label}/INDEX.md` (work state)\n"
        f"- `{home_label}/RESUME.md` (where the last window left off)\n"
        f"- `{home_label}/brain/wiki/index.md` (knowledge state)\n"
        f"- `{home_label}/HANDOFF.md` (birth record: only while `{home_label}/work-orders/resolved/` holds no order, "
        f"and before writing acceptance criteria or touching hold-out data)\n\n"
        f"The skill (`~/.claude/skills/gitos/`) defines the roles. The files above "
        f"hold this project's state.\n\nEstablished {today}.\n"
    )
    report(write_if_missing(pointer, pointer_body), pointer, memory_dir)

    legacy_pointer = memory_dir / "diagnostic_role_brief.md"
    if legacy_pointer.exists():
        txt = legacy_pointer.read_text(encoding="utf-8")
        if "superseded by gitos_role_brief.md" not in txt:
            legacy_pointer.write_text(
                txt + "\n\n> NOTE: superseded by gitos_role_brief.md "
                      "(diagnostic-flow was folded into gitos).\n",
                encoding="utf-8")
            print("OK   annotated legacy diagnostic_role_brief.md (superseded)")

    # legacy from before the project-flow -> gitos rename: annotate the old pointer
    legacy_pf_pointer = memory_dir / "project_flow_role_brief.md"
    if legacy_pf_pointer.exists():
        txt = legacy_pf_pointer.read_text(encoding="utf-8")
        if "superseded by gitos_role_brief.md" not in txt:
            legacy_pf_pointer.write_text(
                txt + "\n\n> NOTE: superseded by gitos_role_brief.md "
                      "(the project-flow skill was renamed to gitos).\n",
                encoding="utf-8")
            print("OK   annotated legacy project_flow_role_brief.md (superseded)")

    memory_index = memory_dir / "MEMORY.md"
    pointer_line = (
        f"- [{project_name} gitos role brief](gitos_role_brief.md) "
        f"— reloadable agent-system pointer. Load on fresh session or post-compaction"
    )
    if not memory_index.exists():
        memory_index.write_text(f"# Memory index — {project_name}\n\n{pointer_line}\n",
                                encoding="utf-8")
        print(f"OK   wrote {memory_index.name}")
    elif "gitos_role_brief.md" not in memory_index.read_text(encoding="utf-8"):
        with memory_index.open("a", encoding="utf-8") as f:
            f.write("\n" + pointer_line + "\n")
        print("OK   appended pointer to MEMORY.md")
    else:
        print("SKIP pointer already in MEMORY.md")

    # ---- CLAUDE.md context anchor (sentinel-guarded, upserted) ------------
    # The durable recovery seed for the canary system (WO-028): the harness re-injects
    # CLAUDE.md into every context window, so the marker requirement + recovery trigger
    # survive here even when the skill directive washes out under compaction. Managed
    # block only — ensure_claude_section never touches content outside the markers, and
    # CREATES the file when absent so the backstop always exists.
    if not diagnostic_only:
        claude = root / "CLAUDE.md"
        section = render(read_template("CLAUDE-section.md.tmpl"), **tokens)
        status, carried = ensure_claude_section(claude, section)
        print({
            "created": "OK   wrote CLAUDE.md (gitos context anchor)",
            "updated": "OK   refreshed the gitos anchor block in CLAUDE.md",
            "preserved": "OK   refreshed the gitos anchor block in CLAUDE.md",
            "appended": "OK   appended the gitos anchor block to CLAUDE.md",
            "unchanged": "SKIP CLAUDE.md gitos anchor current",
        }[status])
        # Never silently delete: say what was found inside the managed block and kept.
        if carried:
            print(f"     PRESERVED {len(carried)} line(s) found inside the managed block that "
                  "the refresh did not account for:")
            for line in carried:
                print(f"       | {line}")
            print("     They were carried through, just inside the END marker. The block is "
                  "engine-managed —")
            print("     content you want to own permanently belongs OUTSIDE the markers "
                  "(see references/bridge.md).")

    # ---- model/effort currency hook (.claude/settings.json) ---------------
    # The per-session optimization baseline records an OBSERVED model/effort pair, and an
    # operator who changes either mid-session has no reason to think the engine cares - so
    # without an announcement the baseline keeps serving a pair that no longer exists. This
    # registers the hook that invalidates the affected component when the client announces a
    # change; the gate then refuses a route derived from a value it can no longer vouch for.
    #
    # Laid UNCONDITIONALLY, on the same reasoning as the per-session `.gitignore` line above:
    # scaffolding creates no optimization setting, and the hook is inert while optimization is
    # off (it reads the setting and returns without touching anything). A repo that enables
    # optimization later should not need this back-filled - though `enable` back-fills it for
    # a repo scaffolded before the seam existed.
    #
    # EXTEND, NEVER REPLACE: the writer appends its own entry per event and preserves every
    # other key, event, matcher group and command it finds, so another hook can be added
    # beside this one without rewriting it.
    if not diagnostic_only:
        optimization = model_optimization_module()
        if optimization is None:
            print("SKIP .claude/settings.json currency hook — model_optimization.py not found "
                  "beside scaffold.py")
        else:
            status, detail = optimization.ensure_settings_hook(root)
            print({
                "created": "OK   wrote .claude/settings.json (model/effort currency hook)",
                "appended": "OK   registered the model/effort currency hook in "
                            ".claude/settings.json",
                "present": "SKIP .claude/settings.json currency hook already registered",
                "skipped": "SKIP .claude/settings.json left untouched",
            }[status] + (f" — {detail}" if status == "skipped" else ""))
            if status in ("created", "appended"):
                print("     An announced model/effort change now INVALIDATES the optimization")
                print("     baseline instead of leaving it stale (references/model-optimization.md).")

    # ---- dispatch tier gate (.claude/settings.json + .claude/agents/) -----
    # The tier policy chose a model/effort pair per task and had nothing at the boundary where
    # that choice must hold, so dispatches went out at the ceiling by default. This lays both
    # halves of the mechanism into the repo's COMMITTED `.claude/` directory, which is what
    # makes it travel: a fresh clone arrives with the gate already on and there is no
    # per-system step.
    #
    # BOTH HALVES, because each covers what the other cannot. The hook refuses a dispatch that
    # names no tier, whatever spawns it - it binds the TOOL, so it reaches a sub-dispatch three
    # levels down that no directive would. The definitions carry the tier declaratively on the
    # agent type, so the common routes are correct with nothing to enforce at all.
    #
    # REGISTERED BESIDE, NEVER INSTEAD OF. The gate passes its own entry and event to the
    # optimization helper's writer, which appends and preserves every other key, event, matcher
    # group and command it finds - so the currency hook above and this gate both end up on the
    # same event without either being lost.
    #
    # THREE LIMITS, laid out in references/model-optimization.md rather than implied here: this
    # is a CLAUDE-ONLY mechanism (a Codex session never runs a hook, so there the requirement
    # is prose); a repo-scoped gate is blind to every session outside this repo, which is what
    # the machine-wide install covers; and hooks are switchable off by configuration.
    if not diagnostic_only:
        guard = dispatch_guard_module()
        if guard is None:
            print("SKIP .claude/settings.json dispatch gate — dispatch_guard.py not found "
                  "beside scaffold.py")
        else:
            status, detail = guard.ensure_hook(root)
            print({
                "created": "OK   wrote .claude/settings.json (dispatch tier gate)",
                "appended": "OK   registered the dispatch tier gate in .claude/settings.json",
                "present": "SKIP .claude/settings.json dispatch gate already registered",
                "skipped": "SKIP .claude/settings.json left untouched",
            }[status] + (f" — {detail}" if status == "skipped" else ""))
            if status in ("created", "appended"):
                print("     A dispatch that names no task tier is now REFUSED, with a reason.")
                print("     Claude Code only, see references/model-optimization.md for the")
                print("     machine-wide install and the three limits this does not cover.")
        # The post-compaction restore hook, registered beside the gate on a different event
        # (`SessionStart`, matcher `compact`): compaction loses the live resume, the standing
        # rules and the role marker, and this puts them back. Claude Code only.
        restore = compact_restore_module()
        if restore is None:
            print("SKIP .claude/settings.json compaction restore hook — compact_restore.py not "
                  "found beside scaffold.py")
        else:
            status, detail = restore.ensure_hook(root)
            print({
                "created": "OK   wrote .claude/settings.json (compaction restore hook)",
                "appended": "OK   registered the compaction restore hook in .claude/settings.json",
                "present": "SKIP .claude/settings.json compaction restore hook already registered",
                "skipped": "SKIP .claude/settings.json left untouched",
            }[status] + (f" — {detail}" if status == "skipped" else ""))
        # The slice-edit hook: on PreToolUse for the edit tools, it binds a worktree made for a slice
        # (`worktree.py new NNN --slice SN`) to that slice's file. Inert everywhere else. Claude Code only;
        # Bash edits are not covered (the orchestrator's merge review is the backstop).
        guard_slice = slice_guard_module()
        if guard_slice is None:
            print("SKIP .claude/settings.json slice-edit hook — slice_guard.py not found beside scaffold.py")
        else:
            status, detail = guard_slice.ensure_hook(root)
            print({
                "created": "OK   wrote .claude/settings.json (slice-edit hook)",
                "appended": "OK   registered the slice-edit hook in .claude/settings.json",
                "present": "SKIP .claude/settings.json slice-edit hook already registered",
                "skipped": "SKIP .claude/settings.json left untouched",
            }[status] + (f" — {detail}" if status == "skipped" else ""))
        # A PATH near the length Windows drops would take the hooks above with it: say so once, never refuse (WO-166).
        engine = model_optimization_module()
        advisory = engine.path_advisory() if engine is not None and hasattr(engine, "path_advisory") else ""
        if advisory:
            print(f"NOTE {advisory}")
        for name in CLAUDE_AGENT_DEFINITIONS:
            dest = root / ".claude" / "agents" / name
            shipped = read_template(f"claude-agents/{name}.tmpl")
            written = write_if_missing(dest, shipped)
            report(written, dest, root)
            if not written and dest.read_text(encoding="utf-8").replace("\r\n", "\n") != shipped.replace("\r\n", "\n"):
                # A repo's own edit (the turn cap is meant to be tuned here) is kept, and said once per run.
                print(f"     {dest.relative_to(root)} differs from the engine's copy: a local edit, kept as it is")

    # ---- ensure version control (WO-011) ----------------------------------
    # Reverses the old "offer, never run". `ensure` (default) auto-inits git when absent,
    # AFTER reporting intent (the false-negative backstop). `skip` opts out entirely;
    # `offer` keeps the legacy recommend-only behavior. Detection is robust (has_git).
    if args.git == "skip":
        pass  # opt-out: no git action
    elif args.git == "offer":
        if not has_git(root):
            print("\nGIT  no git repository detected. The pipeline + brain are an audit trail")
            print("     and are only durable under version control. Recommended (ask the operator first):")
            print(f"       cd {posix_root} && git init")
            print(f"     Track the home. A .gitignore should NOT ignore '{home_label}/'.")
    else:  # ensure (default)
        if has_git(root):
            print("\nGIT  already under version control (.git present, or inside a parent "
                  "work-tree) — no init needed.")
        else:
            # Report BEFORE any git runs, so a false-negative ("a repo I missed") is visible.
            print(f"\nGIT  no git repository detected at {posix_root}.")
            print("     ENSURE: initializing one now so the home + brain (the audit")
            print("     trail) are durable under version control. If a repo already exists here")
            print("     or in a parent dir I missed, stop and re-run with --git skip.")
            if git_init(root):
                print("OK   ran: git init")
                gi, ga = root / ".gitignore", root / ".gitattributes"
                report(write_if_missing(gi, starter_gitignore(home_label, args.brain == "on")),
                       gi, root)
                report(write_if_missing(ga, STARTER_GITATTRIBUTES), ga, root)
                print("     Starter .gitignore/.gitattributes laid. The baseline COMMIT is the")
                print("     inception agent's next step (scaffold lays files and never commits).")

    # ---- worktrees are never tracked (WO-077) -----------------------------
    # Each implementer works in `<parent>/<repo name>.worktrees/wo-NNN` (scripts/worktree.py); older
    # worktrees and the harness's own isolation use `.claude/worktrees/`. A path that is
    # not ignored is one `git add -A` away from being recorded as a gitlink, so an EXISTING repo
    # gets the one line, commented, appended when it is missing (idempotent: ignored already ->
    # no write). A repo with no git has nothing to ignore into; a fresh `git init` above has
    # already run, so it is covered here too. The line is left for the next commit - scaffold
    # lays files and never commits.
    if not diagnostic_only and has_git(root):
        wt = worktree_module()
        if wt is None:
            print("SKIP .gitignore worktree line - worktree.py not found beside scaffold.py")
        elif wt.toplevel(root) is not None:
            if wt.ensure_ignored(root):
                print(f"OK   appended `{wt.IGNORE_LINE}` to .gitignore (agent worktrees are never tracked)")
            else:
                print(f"SKIP .gitignore already ignores {wt.IGNORE_LINE}")
        # The board's answers (no board in a hub) and a worktree's kept files, one helper for both.
        subs = [] if hub_mode else [("board/data/", BOARD_IGNORE_COMMENT)]
        subs.append(("worktree-archive/", ARCHIVE_IGNORE_COMMENT))
        subs.append(("context-measure.json", CONTEXT_IGNORE_COMMENT))
        subs.append(("flow-state/", FLOW_IGNORE_COMMENT))
        for line, appended in ensure_home_ignored(root, home_label, subs):
            print(f"OK   appended `{line}` to .gitignore" if appended else f"SKIP .gitignore already ignores {line}")

    # ---- live session resume (WO-053) -------------------------------------
    # `<home>/RESUME.md` is the store for what is true RIGHT NOW: edited in place at every
    # checkpoint (the owed work one record at a time), volatile state plus POINTERS into the durable stores, and deletable without
    # loss (references/glossary.md -> Resume; references/roles/orchestrator.md -> Checkpoint +
    # rotation). Laid here so a fresh window always has somewhere to find its place.
    #
    # SEEDED, NEVER REFRESHED — write_if_missing: this file is the live one, and a re-run of the
    # scaffold must not blow away a session's in-flight record. Migrating a repo's per-harness
    # resume files onto this one is `upgrade`'s job (references/upgrade.md step 4), the same
    # split the home tool copies already follow.
    #
    # Full-role scaffolds only: a diagnostic-only home runs no checkpoint loop, so a resume
    # there would be a file nothing maintains. Not brain-gated — the resume points AT the brain
    # and does not need one to exist.
    if not diagnostic_only:
        resume_text = render(read_template("RESUME.md.tmpl"), **tokens)
        report(write_if_missing(home / "RESUME.md", resume_text), home / "RESUME.md", root)
        # An existing RESUME gets the `## Owner board` section when it lacks one (WO-122). A hub route also brings the two
        # board lines of a section that is there up to date (WO-314).
        did = ensure_resume_board(home / "RESUME.md", resume_board_section(resume_text), replace=hub_mode)
        if did:
            print(f"OK   {did} the Owner board section {'to' if did == 'added' else 'in'} {home_label}/RESUME.md")
            WRITTEN.append(f"{home_label}/RESUME.md (Owner board section)")

    # The seeded board is generated whole once the brain stamp exists; an INDEX without the board line is left alone.
    _lispec = importlib.util.spec_from_file_location("_gitos_scaffold_ledger_index", SKILL_DIR / "scripts" / "ledger_index.py")
    _limod = importlib.util.module_from_spec(_lispec)
    _lispec.loader.exec_module(_limod)
    if (home / "INDEX.md").is_file() and _limod.BOARD_MARK in (home / "INDEX.md").read_text(encoding="utf-8"):
        _text, _diff, _found = _limod.render(home)
        if _diff:
            (home / "INDEX.md").write_bytes(_text.encode("utf-8"))
            print(f"OK   generated the board {home_label}/INDEX.md")

    if home_existed:
        # Upgrade re-run on an already set-up repo: the inception steps below are wrong here.
        laid = ", ".join(WRITTEN) if WRITTEN else "no managed files were missing"
        print(f"\nrefreshed: {laid}")
        return 0

    print("\nScaffolding complete. Next steps (see references/roles/inception.md):")
    print(f"  1. Fill {home_label}/HANDOFF.md from the interview.")
    if args.brain == "on" and not diagnostic_only:
        print(f"  2. Seed {home_label}/brain/ at the chosen ingest depth (minimal/moderate/aggressive).")
    print("  3. Hand control to the orchestrator (references/roles/orchestrator.md).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
