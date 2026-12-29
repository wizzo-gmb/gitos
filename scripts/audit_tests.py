#!/usr/bin/env python3
"""audit_tests.py: a read-only look at a repo's tests, by area (the v62 tests audit, WO-130).

    python audit_tests.py <repo-root> [--limit N] [--fixture-bytes N]

Finds test files by common conventions and reports, per area: the file count, the total lines, the files over the
line limit (default 1,500) and the fixtures over 1 MB. It runs no test and times none: the wall time of the suite is
the operator's to give. Stdlib only; it writes nothing.

A test file is one named `test_*.py`, `*_test.py`, `*_test.rs`, `*_test.go`, `*.test.[jt]s[x]`, `*.spec.[jt]s[x]`,
or a source file (py rs go js jsx ts tsx java kt rb cs) under a directory named `tests`, `test`, `__tests__` or
`spec`. A repo with other conventions adds them in `<home>/test-audit.json`:

    {"patterns": ["*_check.py", "qa/**/*.py"], "runners": ["qa/run.py"], "line_limit": 1500, "fixture_bytes": 1048576, "ignore": ["vendor"]}

(`patterns` are fnmatch globs on the repo-relative path with `/`, or on the file name when they hold no `/`;
`ignore` names directories to skip beside the built-in ones.)

An area is the test directory plus its next level (`tests/pipeline`, `pkg/tests`), or, for a test file outside a test
directory, its top-level directory. A fixture is a non-source file over the byte limit under a test directory or one
named `fixtures`, `testdata` or `__snapshots__`.

It also finds the repo's test runners and reads each one statically (discipline (p), the output rule; v79's
`audit: test output`). A runner is a Python file named `selftest*.py`, `run_tests*.py`, `run_all*.py`, `test_runner*.py`
or `*_runner.py` outside a test directory (a `*_runner.py` counts only with an entry point and test use, and none under
vendored, environment or hidden directories), or one the config lists under `"runners"` (globs, as `patterns`). It is a
finding when the file prints a pass line per test (a print that holds PASS/OK inside a loop and is not guarded by a
verbose, quiet or failure test) or has no non-zero exit. A runner it cannot read as Python (a shell script, a
`package.json` test script) is reported as not decidable, with the advice to run it once, save the output to a file and
read it. No runner found is reported as that, never as clean. The script runs no runner.

Exit 0 when it ran (findings or none), 2 on bad usage or a config it cannot read. "No test file found" and a file it
could not read are printed as themselves, never as a clean result.
"""

from __future__ import annotations

import ast
import fnmatch
import json
import os
import re
import sys
from pathlib import Path

LINE_LIMIT = 1500
FIXTURE_BYTES = 1024 * 1024
HOMES = (".gitos", ".pipeline", "outputs/debug")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "target", "dist", "build", ".tox",
             ".mypy_cache", ".pytest_cache", ".ruff_cache", ".next", ".claude", ".idea", ".vscode", "site-packages"}
VENDOR_DIRS = {"vendor", "vendored", "third_party", "third-party", "site-packages"}
TEST_DIRS = {"tests", "test", "__tests__", "spec"}
FIXTURE_DIRS = TEST_DIRS | {"fixtures", "testdata", "__snapshots__"}
SOURCE_EXT = {".py", ".rs", ".go", ".js", ".jsx", ".ts", ".tsx", ".java", ".kt", ".rb", ".cs"}
RUNNER_RE = re.compile(r"^(selftest[\w.-]*|run_?tests?[\w-]*|run_all[\w-]*|test_?runner[\w-]*|[\w-]*_runner)\.py$")
NAMED_RUNNER_RE = re.compile(r"^(selftest[\w.-]*|run_?tests?[\w-]*|run_all[\w-]*|test_?runner[\w-]*)\.py$")
TEST_USE_RE = re.compile(r"test_|_test|test\*|tests?/|pytest|unittest")
SHELL_RUNNER_RE = re.compile(r"^run[_-]?tests?\.(sh|ps1|bat|cmd)$")
PASS_WORD_RE = re.compile(r"\b(PASS|PASSED|OK|ok|pass)\b|\u2713")
GUARD_RE = re.compile(r"verbose|debug|quiet|fail|err|bad|\bnot\b", re.I)
NAME_RE = re.compile(r"^(test_.*\.py|.*_test\.(py|rs|go)|.*\.(test|spec)\.[jt]sx?)$")


def load_config(root: Path) -> dict:
    """The repo's `<home>/test-audit.json`, or {}. A file that is there and unreadable raises ValueError."""
    for h in HOMES:
        p = root / h / "test-audit.json"
        if p.is_file():
            try:
                cfg = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                raise ValueError(f"{p}: {e}")
            if not isinstance(cfg, dict):
                raise ValueError(f"{p}: expected a JSON object")
            return cfg
    return {}


def is_test_file(rel: str, parts: list, patterns: list) -> bool:
    name = parts[-1]
    if NAME_RE.match(name):
        return True
    if any(d in TEST_DIRS for d in parts[:-1]) and Path(name).suffix in SOURCE_EXT and name != "__init__.py":
        return True
    for pat in patterns:
        if fnmatch.fnmatchcase(rel if "/" in pat else name, pat):
            return True
    return False


def area_of(parts: list) -> str:
    dirs = parts[:-1]
    for i, d in enumerate(dirs):
        if d in TEST_DIRS:
            return "/".join(dirs[: i + 2])
    return dirs[0] if dirs else "."


def _calls(node, stack=()):
    """Every ast.Call under node, with the chain of its ancestors."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.Call):
            yield child, stack
        yield from _calls(child, stack + (child,))


def _nonzero(arg) -> bool:
    return not (isinstance(arg, ast.Constant) and arg.value in (0, None))


def read_runner(text: str) -> dict:
    """What a Python runner's source shows: the lines that print a pass line per test, and whether it can exit non-zero.
    {"noisy": [line numbers], "exits": bool, "entry": bool, "tests": bool}, or {"error": why} when it does not parse."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError) as e:
        return {"error": f"not parseable as Python ({e.__class__.__name__})"}
    noisy: list = []
    exits = False
    entry = tests = False
    loops = (ast.For, ast.AsyncFor, ast.While, ast.ListComp, ast.GeneratorExp, ast.SetComp, ast.DictComp)
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and "__main__" in (ast.get_source_segment(text, node.test) or "")                 and "__name__" in (ast.get_source_segment(text, node.test) or ""):
            entry = True
        elif isinstance(node, ast.FunctionDef) and node.name == "main" and node in tree.body:
            entry = True
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            mods = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            if any(m.split(".")[0] in ("unittest", "pytest") for m in mods):
                tests = True
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and TEST_USE_RE.search(node.value):
            tests = True
    for call, stack in _calls(tree):
        name = call.func.id if isinstance(call.func, ast.Name) else getattr(call.func, "attr", "")
        if name in ("exit", "_exit", "SystemExit") and call.args and _nonzero(call.args[0]):
            exits = True
        if name == "print" or (name == "write" and "stdout" in (ast.get_source_segment(text, call.func) or "")):
            seg = ast.get_source_segment(text, call) or ""
            if not PASS_WORD_RE.search(seg) or not any(isinstance(a, loops) for a in stack):
                continue
            guards = [ast.get_source_segment(text, a.test) or "" for a in stack if isinstance(a, ast.If)]
            if not any(GUARD_RE.search(g) for g in guards):
                noisy.append(call.lineno)
    return {"noisy": sorted(set(noisy)), "exits": exits, "entry": entry, "tests": tests}


def find_runners(root: Path, rels: list, loose: set = frozenset()) -> dict:
    """Read each candidate runner; a `loose` one (matched by a generic `*_runner.py` name alone) counts only with an entry point
    and test use. {"read": [(rel, reading)], "undecided": [(rel, why)], "unreadable": [rel]}."""
    out: dict = {"read": [], "undecided": [], "unreadable": []}
    for rel in rels:
        name = rel.rsplit("/", 1)[-1]
        full = root / rel
        if name == "package.json":
            try:
                scripts = json.loads(full.read_text(encoding="utf-8")).get("scripts", {})
            except (OSError, ValueError, AttributeError):
                out["unreadable"].append(rel)
                continue
            if isinstance(scripts, dict) and "test" in scripts:
                out["undecided"].append((rel, f"npm test script `{scripts['test']}`"))
            continue
        if not name.endswith(".py"):
            out["undecided"].append((rel, "a script, not Python"))
            continue
        try:
            text = full.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            out["unreadable"].append(rel)
            continue
        r = read_runner(text)
        if "error" in r:
            out["undecided"].append((rel, r["error"]))
        elif rel in loose and not (r["entry"] and r["tests"]):
            continue
        else:
            out["read"].append((rel, r))
    return out


def audit(root: Path, line_limit: int, fixture_bytes: int, patterns: list, ignore: set, runners: list = None) -> dict:
    areas: dict = {}
    unreadable: list = []
    runner_rels: list = []
    loose: set = set()
    runner_pats = [str(p) for p in runners or []]

    def slot(a: str) -> dict:
        return areas.setdefault(a, {"files": 0, "lines": 0, "over": [], "fixtures": []})

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and d not in ignore)
        for fn in sorted(filenames):
            full = Path(dirpath) / fn
            rel = full.relative_to(root).as_posix()
            parts = rel.split("/")
            try:
                size = full.stat().st_size
            except OSError:
                unreadable.append(rel)
                continue
            in_test_dir = any(d in TEST_DIRS for d in parts[:-1])
            configured = any(fnmatch.fnmatchcase(rel if "/" in p else fn, p) for p in runner_pats)
            hidden = any(d.startswith(".") and d not in (".gitos", ".pipeline") for d in parts[:-1])
            vendored = hidden or any(d in VENDOR_DIRS for d in parts[:-1])
            if configured or (not in_test_dir and not vendored
                              and (RUNNER_RE.match(fn) or SHELL_RUNNER_RE.match(fn) or fn == "package.json")):
                runner_rels.append(rel)
                if not configured and RUNNER_RE.match(fn) and not NAMED_RUNNER_RE.match(fn):
                    loose.add(rel)
            if is_test_file(rel, parts, patterns):
                try:
                    with open(full, "rb") as f:
                        lines = sum(chunk.count(b"\n") for chunk in iter(lambda: f.read(1 << 20), b""))
                        if size and not lines:
                            lines = 1
                except OSError:
                    unreadable.append(rel)
                    continue
                s = slot(area_of(parts))
                s["files"] += 1
                s["lines"] += lines
                if lines > line_limit:
                    s["over"].append((rel, lines))
            elif size > fixture_bytes and any(d in FIXTURE_DIRS for d in parts[:-1]):
                slot(area_of(parts))["fixtures"].append((rel, size))
    return {"areas": areas, "unreadable": unreadable, "runners": find_runners(root, runner_rels, loose)}


def render(result: dict, line_limit: int, fixture_bytes: int) -> str:
    areas = result["areas"]
    out: list = []
    if not areas:
        out.append("tests: no test file found by the built-in conventions (test_*.py, *_test.py|rs|go, "
                   "*.test|spec.[jt]s[x], source under tests/ test/ __tests__/ spec/). This is not a clean result. "
                   "A repo with other conventions lists them in <home>/test-audit.json.")
    else:
        rows = [("area", "files", "lines", f"over {line_limit}", f"fixtures >{fixture_bytes // (1024 * 1024) or 1} MB")]
        for a in sorted(areas, key=lambda k: (-areas[k]["lines"], k)):
            s = areas[a]
            rows.append((a, str(s["files"]), str(s["lines"]), str(len(s["over"])), str(len(s["fixtures"]))))
        w = [max(len(r[i]) for r in rows) for i in range(5)]
        for i, r in enumerate(rows):
            out.append("  ".join(c.ljust(w[j]) if j == 0 else c.rjust(w[j]) for j, c in enumerate(r)))
            if i == 0:
                out.append("  ".join("-" * x for x in w))
        files = sum(s["files"] for s in areas.values())
        lines = sum(s["lines"] for s in areas.values())
        over = sorted((o for s in areas.values() for o in s["over"]), key=lambda t: -t[1])
        fix = sorted((o for s in areas.values() for o in s["fixtures"]), key=lambda t: -t[1])
        out.append(f"total: {files} test file(s), {lines} line(s) in {len(areas)} area(s). "
                   f"{len(over)} over the limit. {len(fix)} large fixture(s)")
        for rel, n in over:
            out.append(f"OVER {n} lines (limit {line_limit}): {rel}")
        for rel, n in fix:
            out.append(f"FIXTURE {n / (1024 * 1024):.1f} MB: {rel}")
    for rel in result["unreadable"]:
        out.append(f"UNREAD (not counted): {rel}")
    out.extend(render_runners(result["runners"]))
    return "\n".join(out)


def render_runners(rn: dict) -> list:
    if not (rn["read"] or rn["undecided"] or rn["unreadable"]):
        return ["runners: none found by the built-in names (selftest*.py, run_tests*.py, run_all*.py, test_runner*.py, "
                "*_runner.py, run_tests.sh|ps1, a package.json test script). This is not a clean result. A repo with "
                'other names lists them under "runners" in <home>/test-audit.json.']
    out: list = []
    findings = 0
    for rel, r in rn["read"]:
        if r["noisy"]:
            findings += 1
            out.append(f"RUNNER NOISY: {rel} prints a pass line per test (line {', '.join(map(str, r['noisy'][:5]))}). "
                       "A passing run should print only its closing line")
        if not r["exits"]:
            findings += 1
            out.append(f"RUNNER EXIT: {rel} has no non-zero exit, so it can exit 0 on a failure")
        if not r["noisy"] and r["exits"]:
            out.append(f"runner ok (read statically, not run): {rel}")
    for rel, why in rn["undecided"]:
        out.append(f"RUNNER NOT DECIDABLE: {rel} ({why}). Run it once with its output saved to a file. Then search that file for "
                   "failures, and read its exit code")
    for rel in rn["unreadable"]:
        out.append(f"UNREAD runner (not decided): {rel}")
    out.append(f"runners: {len(rn['read'])} read, {len(rn['undecided'])} not decidable, {findings} finding(s)")
    return out


def main(argv: list) -> int:
    args = list(argv)
    opts = {}
    for flag in ("--limit", "--fixture-bytes"):
        if flag in args:
            i = args.index(flag)
            try:
                opts[flag] = int(args[i + 1])
            except (IndexError, ValueError):
                print(f"audit_tests: {flag} takes an integer", file=sys.stderr)
                return 2
            del args[i : i + 2]
    if len(args) != 1:
        print("usage: audit_tests.py <repo-root> [--limit N] [--fixture-bytes N]", file=sys.stderr)
        return 2
    root = Path(args[0])
    if not root.is_dir():
        print(f"audit_tests: {root} is not a directory", file=sys.stderr)
        return 2
    try:
        cfg = load_config(root)
        limit = opts.get("--limit", cfg.get("line_limit", LINE_LIMIT))
        fbytes = opts.get("--fixture-bytes", cfg.get("fixture_bytes", FIXTURE_BYTES))
        patterns = [str(p) for p in cfg.get("patterns", [])]
        runners = [str(p) for p in cfg.get("runners", [])]
        ignore = {str(x) for x in cfg.get("ignore", [])}
        if not isinstance(limit, int) or not isinstance(fbytes, int):
            raise ValueError("line_limit and fixture_bytes must be integers")
    except (ValueError, TypeError) as e:
        print(f"audit_tests: bad config: {e}", file=sys.stderr)
        return 2
    print(render(audit(root.resolve(), limit, fbytes, patterns, ignore, runners), limit, fbytes))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
