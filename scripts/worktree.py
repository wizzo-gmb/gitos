"""worktree - one worktree per work-order, and nothing left behind once it lands.

stdlib-only, harness-neutral (plain git; no client feature is assumed).

  new NNN      Create `<parent>/<repo name>.worktrees/wo-NNN` (outside the repo tree, so editors and
               language servers do not index it; under the layout's `root` when `worktrees.json`
               sets one) on a new branch `wo-NNN` from the CURRENT `HEAD` (never a remote's default
               branch), for an open work-order. Prints the absolute path to dispatch the implementer
               into. A re-run prints the existing path and changes nothing. Worktrees already under
               `.claude/worktrees/` are still found, classified and reaped.
  new NNN --slice SN
               The same for slice SN of a folder order, in its own worktree `wo-NNN-sN` on branch `wo-NNN-sN`
               (one per slice, so parallel slices never share a checkout), with the slice marker the edit hook
               reads. `status`, `reap` and the canary treat it like `wo-NNN`.
  reap NNN     Remove that worktree (and every `wo-NNN-sN` slice worktree of the order), only if the branch is merged (into the
               current branch, the default branch or a declared integration branch) and the
               worktree has no changed or untracked files. The branch is deleted only when the main branch holds it, or
               the sprint branch of the sprint worktree the reap runs in (see DELETING A BRANCH), else it is kept and
               said. A removal git refuses over a long path
               ("Filename too long", or on Windows a path past 260 characters) is retried (see LONG PATHS).
               A slice worktree is taken by `reap NNN` only when it is reapable (see `status`): a slice with no commits
               yet is a worker about to start, and an order a live sprint claims is never reaped (see SPRINTS).
  reap NNN-sN  That one slice (`wo-NNN-sN`) only, named by the operator: it may have no commits yet, but a claimed order still refuses.
  reap --merged
               The same for every reapable one (see `status`), `wo-NNN`, `worktree-*` and declared
               worktrees alike.
  status       READ-ONLY. Every linked worktree and every `wo-NNN` / `worktree-*` local branch,
               classed in flight / reapable / abandoned / dirty. `--json` for scripts.
  sprints      READ-ONLY. Every leftover sprint worktree: "looks finished", or each reason it is kept (see SPRINT TREES).
  sprints ID...
               READ-ONLY preview of each: folder, branch, every file git does not track, the files behind a clean filter, the
               folders copied first, and a code.
  sprints remove ID@CODE...
               Remove those sprint worktrees, only the ones named, only from the main checkout (see SPRINT TREES).
  lock acquire [--wait S] | release | status
               The merge lock of the home: one merge, gate and landing at a time across the home's sprints and the
               interactive orchestrator (see THE MERGE LOCK).
  land         Run in a named sprint's worktree: land the sprint branch on the main branch under the lock (see LAND).
  settle before | after
               What `land` does besides the merge and the gate, for a repo-side lander that lands by itself (see SETTLE).

Usage:
    python worktree.py new NNN [--slice SN] [ROOT] [--home DIR]
    python worktree.py reap NNN | NNN-sN | wo-NNN-sN | --merged [ROOT] [--home DIR]
    python worktree.py status [ROOT] [--home DIR] [--json]
    python worktree.py sprints [ID... | remove ID@CODE...] [--home DIR]
    python worktree.py lock acquire [--wait S] [--pid N] | release [--pid N] | status [ROOT] [--home DIR]
    python worktree.py land [--wait S] [--pid N] [ROOT] [--home DIR]
    python worktree.py settle before --base SHA [--home MAINHOME] [ROOT]
    python worktree.py settle after --base SHA [--head SHA] [--no-commit] [--home MAINHOME] [ROOT]
Exit codes: 0 = done / nothing to do, 1 = refused (reason printed), 2 = usage or not a git repo.

SPRINTS (WO-150). A named sprint runs in its own worktree `<repo name>.worktrees/sprint-<id>` on branch `sprint-<id>` (the
driver makes it); its claims, state, signals and the merge lock live in the MAIN checkout's home (`GITOS_SPRINT_HOME`).
  * `reap` and the inventory never take a `sprint-<id>` worktree or branch, however a `worktrees.json` glob classes it: the
    driver removes it, and only when its branch is in the main branch and it is clean; one it left is removed by name only
    (SPRINT TREES). A sprint's worktree is one whatever
    is checked out in it: its branch, its folder name or its git admin folder name (the `gitdir:` line in `<path>/.git`) is
    `sprint-<id>`; a folder that is there with a `.git` nobody can read counts as one too.
  * A work-order a live sprint claims (`<home>/sprint/claims/WO-NNN.json`, live = pid alive and the same start time) is in
    flight for everybody else: `status` shows it so, `reap` of any form refuses it. The sprint's own session is not "another".
  * `new` also runs inside a sprint worktree. Its worker worktrees go to `<sprint worktree path>.worktrees/` (a sibling of
    the sprint worktree, whatever `worktrees.json` says): no two sprints share a path, none lands inside another sprint's
    tree, and a path inside any other worktree of the repository is refused. The workers branch from the sprint branch.
  * `reap` also runs inside a sprint worktree, and then takes only the worktrees under that sprint's `.worktrees/` (HEAD,
    the sprint branch, is what they are merged into). Their branches go when the main branch or that sprint branch holds
    them (DELETING A BRANCH).

SPRINT TREES. What a sprint's driver left behind is removed only by `sprints remove <id>@<code>`, after the preview that printed the
code; nothing else reaches that removal, and there is no force option and no "all". Every condition is read at removal, and a
reading that fails or cannot be taken keeps the tree and says which:
  * run from the main checkout, with `GITOS_SPRINT_ID` and `GITOS_SPRINT` unset and no git location variable (`GIT_DIR`,
    `GIT_INDEX_FILE`, ...); a preview reads this too and prints no code where a removal would refuse for it;
  * the code equals a fresh one over the branch tip, the folders to be copied, a walk of the whole tree (path, type, size,
    time, link target; no link followed) and the files that pass through a clean filter, so anything that changed since the
    preview refuses;
  * exactly one worktree has `sprint-<id>` checked out, at the driver's folder, not a link, not locked, and not the caller's;
  * no live sprint of that id: no claim of it alive and no claim unreadable;
  * the main branch holds the branch's tip, and no commit is held only by the tree's reflogs (each is printed with the
    `git branch` line that saves it);
  * clean, with the settings that hide files overridden, and no assume-unchanged or skip-worktree file;
  * the tree's git admin folder holds only what a finished, idle worktree has (`ADMIN_FILES` and what follows it): anything else
    keeps the tree and is named, since a stopped operation and its autostash live there alone while status can be clean;
  * every tracked file holds what the index holds, by content (`hash-object`, so attributes and filters apply), not by the stat
    cache;
  * nothing of another repository or worktree inside it (a `.git`, a bare repository, a submodule store, a gitlink);
  * the declared folders, and the tree's own `worktree-archive/`, are copied first.
A clean filter can leave a tracked file holding more than git stores; that does not keep the tree, the preview lists such files.
Then the folder is renamed to `<folder>.removing` (on Windows a process working in it, or a file open in it, refuses that), every
reading is taken again, and any difference, error or Ctrl-C renames it back. Only then is it deleted, its record dropped and the
branch deleted if the main branch holds it. A `.removing` folder a hard kill left is reported by `sprints` and never finished.

THE MERGE LOCK. `<main home>/sprint/merge.lock` is `{"holder", "pid", "start", "since"}`, and during a `land` also `"step"` (merge, index, canary, gate or fast-forward; `lock status` shows it). The main home is `GITOS_SPRINT_HOME`
(when it names a home of this repository), else the main checkout's own home. `holder` is `GITOS_SPRINT_ID`, else
`interactive`. `pid` is what keeps the lock alive: `GITOS_SPRINT_PID` (the sprint's driver), else `--pid N`, else the nearest ancestor
process of this command that is the Claude Code session (the shell that ran the command is gone before the merge is, so it is
never used: no session among the ancestors refuses, and the message says to pass `--pid` of a process that lives through the
merge). The session is matched by executable name (`claude`, `claude.exe`), or a `node` whose command line names `claude-code`
(where a command line can be read: not on Windows, where a `node` is not matched). The lock is created whole and exclusively (a hard link of a finished file), so a reader never sees half of it. Live =
the pid is running and has the recorded start time; a dead one (or a reused pid) is taken over under a short takeover guard
that re-reads it, and the takeover is said. `release` by anyone but the holder is refused (a dead lock excepted: it is
garbage). A holder that acquires again is refused: its own lock means an earlier `land` or acquire never released it.

LAND. Run in the sprint worktree, under the lock, in this order; the lock is released on every way out:
  1. merge the main branch into the sprint branch (the worktree must be clean). A conflict in a generated file (the board
     `INDEX.md`, the brain `wiki/index.md` and its `wiki/index/*.md` sections) is kept as the sprint's and regenerated in step 2; a conflict anywhere else
     aborts the merge and exits 1 naming the files. One exception, first (WO-205): a loose-ends row the sprint added whose id the main
     branch holds as a different row is renumbered on the sprint branch (one commit, one line printed per row), the `L<n>` mentions in
     the files the sprint changed under the home follow, and the two lists are merged row by row; a list the merge cannot reconcile
     (a row changed differently on both sides) refuses before anything moves. No colliding row: nothing of this runs.
  2. regenerate `INDEX.md` (`ledger_index.py`) and, when the sprint changed the brain (a section
     file alone counts), `wiki/index.md` and `wiki/index/*.md` (`brain_lint.py --write-index`), and commit.
  3. the gate: the canary (`canary.py <home>`), then `<home>/sprint-gate.json` `{"command": [...], "timeout_s": N}` when
     there is one (as the main branch has it), run in the sprint worktree. A non-zero exit, a timeout or a
     command that cannot start refuses: nothing lands. Two kinds of gating canary finding are printed and not refused: a prose
     finding about a checkpoint file the branch did not change (WO-233), and one the main checkout's home reports too (WO-274:
     the whole finding is equal, so a fault the branch made worse still refuses; line endings are left out of the size of an
     over-long page only when the branch did not change that page). The main checkout's canary runs only when something would
     refuse, and one that cannot be read excuses nothing.
  4. fast-forward the main branch to the sprint branch in the main checkout, refused when that checkout is not on the
     main branch or has changed tracked files (the operator's own window is never merged over; an untracked file does not
     refuse, git itself refuses one that would be overwritten) or when the main branch moved since step 1. No branch is
     deleted here: a reap in the sprint worktree (step 0, or the session's own) deletes a worker branch with its worktree.
  5. release the lock.
The main branch is `main`, else `master`, else the branch the main checkout is on (the sprint driver's rule).

SETTLE (WO-256). For a home whose `sprint-gate.json` hands its lands to its own lander (`land_via`), the engine's land steps that are
not the merge, the gate or the fast-forward, as two commands that call the same functions `land` calls. They take no lock, never write
`merge.lock` and never move the main branch. `--home` names the MAIN checkout's home (the candidate's is the same path under ROOT).
  settle before --base SHA [ROOT]   in the candidate checkout, after it has merged SHA (or with that merge in progress): keep the candidate's
      side of a conflict in a generated file; renumber the loose-end ids both sides minted (the `L<n>` mentions on the candidate's own lines
      follow, the two lists are merged row by row); regenerate `INDEX.md` and, when the wiki changed against SHA, the brain index; commit
      (the merge commit when one is in progress); run `upkeep.py merge-check`. Prints what it wrote.
      Exit 0 settled; 1 refused, one line naming why (a conflict outside the generated files and the list, a list that cannot be merged
      row by row, a key clash); anything else (2) an error (a tool that failed, SHA not merged, not a commit).
  settle after --base SHA [--head SHA] [--no-commit] [ROOT]   after main has moved: `merge-check --record` for SHA..HEAD (or --head), the
      lesson flags committed on ROOT's branch where `land` commits them (`--no-commit` leaves the file written for a lander that commits it
      itself), and, when ROOT is a sprint worktree, its finished worker worktrees reaped as `land` step 0 does. Exit 0 or 2.

WHAT IT RELIES ON. Only refusals git itself makes, checked against git 2.51 (`git help worktree`):
`git worktree remove` (no force) refuses a worktree with modified or untracked files and a locked
one, and says so; it does NOT check that the branch is merged, so `reap` checks that BEFORE it
removes anything, nor that no other worktree lies under it, so `reap` refuses one that has a registered worktree
inside. A worktree whose directory was deleted by hand stays registered: `reap` drops the record of the one item it
reaps (`git worktree remove` on the missing folder) and never runs `git worktree prune`, which drops every such
record. Ignored files (for example `__pycache__`) do not block a removal. `git worktree
remove` gets 120 s (REMOVE_TIMEOUT): a large tree cut off part-way is left half deleted.

WHAT IT NEVER DOES. No `--force` except the long-path retry below, no `git worktree unlock`, and no deletion from a hook or the canary:
the canary and the `Stop` hook only READ the classification below. A refusal is printed with the reason
and what the operator can do, and the run exits 1. No `git branch -d` or `-D` in a reap (see DELETING A BRANCH).

DELETING A BRANCH (`delete_branch_in_main`, the sprint driver's too). Only when a branch that stays, the holder, holds its
tip at that instant. The holder is the main branch (`main`, else `master`); for a reap that runs in a sprint's worktree with
`sprint-<id>` checked out (git's symbolic HEAD, never a detached one and never the folder's name) it is that sprint branch
too, tried after the main branch. A branch is never its own holder, and the driver's call takes the main branch alone. The
holder's commit is read, the branch's tip must be an ancestor of it, no worktree may have the branch checked out, rebasing or
bisecting, and one `git update-ref --stdin` transaction then verifies the holder at that commit and deletes the branch at
that tip (never through a symbolic ref). `git branch -d` is not that test (with an upstream set it asks about the upstream,
else about HEAD) and `-D` is none. In every other case the branch is kept and one line says why: no holder has the tip (HEAD,
another current branch or an `integration` branch is none; the worktree still goes), or a reading that could not be taken
(the run then exits 1).

LONG PATHS (WO-125). When `git worktree remove` fails and the failure names a long path (git says "Filename too long") or,
on Windows, a path inside a clean, unlocked worktree is longer than 260 characters (then the plain removal is not tried at all: over
an ignored long path git deletes part of the tree and its own record before it fails, WO-274), `reap` goes on in this order and prints
each fallback it takes: (1) a status check with `core.longpaths=true`, and a worktree that shows a changed or untracked file there is
refused, never forced; (2) `git -c core.longpaths=true worktree remove --force` on that one worktree; (3) whatever
directory is left is removed through the Windows extended-length prefix by a walk that unlinks a link and never follows one;
(4) its record is dropped if it is still there. A locked worktree is never retried. Only the named worktree's own directory is touched.

THE DECLARED LAYOUT. An optional `<home>/worktrees.json`, every key optional:
  {"root": "<dir>", "roots": ["<glob>"], "branches": ["<glob>"], "integration": ["<glob>"],
   "archive": ["<relative dir>"]}
`root` is where `new` puts worktrees (relative = under the repo root). A linked worktree whose path
matches a `roots` glob, or whose branch matches a `branches` glob, is managed (kind `declared`), a
detached checkout included (it has no branch; reap removes the worktree only). MERGED means the tip is
an ancestor of the current HEAD, of the default branch (`main`, else `master`), or of a local branch
matching an `integration` glob; the status line names which. `archive` lists ignored directories copied
to `<home>/worktree-archive/<name>/<dir>` before a removal. A declared path that is there and is not copied whole keeps the
worktree and is named: a file, a link, a link under it that leads back inside the worktree, a folder or status that cannot
be read, a copy error. A link under it that leads outside is left out. A copy never merges into what is there: it goes to
`<name>-2`, `<name>-3`, ... A malformed file is a one-line refusal.

THE LINK GUARD. Before any removal, every symlink or Windows junction inside the worktree whose target
is outside it is unlinked (the link, never its target; links are never traversed); one that cannot be
unlinked refuses the removal. A symlink git tracks (index mode 120000) is left alone: git removes it as a link
without following it, and unlinking it would read as a deleted file and refuse the removal. A junction is
never left, tracked path or not. `git worktree remove` deletes through a Windows junction (git 2.51: an ignored
one with or without `--force`, an untracked one with it), so without this a removal reaches into another
checkout. `guard_links` is the guard as a call, for every other remover of a worktree (the sprint driver).
A locked worktree, or one that read as changed or unreadable, is never handed to git at all: nothing in it
was checked, and git might find it clean a moment later.

THE CLASSES, one per branch or worktree (`classify`):
  dirty      uncommitted or untracked files in the worktree.
  reapable   merged (see DECLARED LAYOUT) and clean, and not brand new (see FRESH). A branch with no worktree only when
             the main branch holds it, in a sprint's worktree too: a reap there takes worktrees only, so nothing deletes such
             a branch on the sprint branch's word (see DELETING A BRANCH).
  abandoned  unmerged work that nothing is going to finish: a `wo-NNN` whose work-order is resolved
             or missing, or a `worktree-*` branch with no worktree left.
  in flight  everything else: an open work-order, a locked worktree, a `worktree-*` worktree that is
             still on disk, any other linked worktree, a declared worktree that is not merged, and a
             merge target: a worktree or branch that IS the default branch or an `integration` branch
             (a target is where work lands, not work; never reapable, never abandoned, whatever its
             tip is merged into). Merged always means merged into a branch other than its own; a
             detached checkout holds no branch, so one at a target's tip is still reapable.
FRESH (`wo`, `builtin` and `declared` kinds). A branch that has never had a commit of its own is an ancestor of HEAD
from the moment it is created, so "merged" alone would call every new worktree reapable. Its reflog tells them apart: one
distinct hash is a branch nobody has committed to. A fresh branch is in flight while its work-order is
open (or, for `worktree-*`, while its worktree is on disk). A declared worktree on disk is fresh when its
own HEAD reflog holds one distinct hash (nothing committed there), a detached checkout included; for a
branch checkout whose worktree reflog cannot be read the branch reflog decides. An explicit `reap NNN` is the operator
naming it and is not held back by this; the passive surfaces (status, canary, Stop) are.
HONEST LIMIT: a reflog that was expired or never written makes a branch look not-fresh, so a brand-new
worktree could read as reapable; `reap` still refuses anything dirty.
"""
from __future__ import annotations

import argparse
import contextlib
from datetime import datetime, timezone
import fnmatch
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time
import uuid

# The engine's detection order (model_optimization.HOMES).
HOMES = (".gitos", "outputs/debug", ".pipeline", "docs/agents")
WORKTREES_REL = ".claude/worktrees"
IGNORE_LINE = ".claude/worktrees/"
IGNORE_COMMENT = "# Agent worktrees (gitos worktree.py): one per work-order, never tracked."
# `wo-NNN`, or `wo-NNN-sN` for slice N of a folder order (group 1 is the order either way)
WO_BRANCH_RE = re.compile(r"^wo-(\d{3})(?:-s\d+[a-z]?)?$")
BUILTIN_PREFIX = "worktree-"
# canary.WO_FILE_RE, restated (this file must not import the canary, which imports it); the selftest
# gate asserts the two agree on a list of names.
WO_FILE_RE = re.compile(r"^(?:[A-Za-z]+[-_.]?)?(\d{3})(?!\d)[-_.][A-Za-z0-9][\w.-]*\.md$")
# the folder form of an order (two or more slices): `<prefix>NNN[-slug]/order.md`
WO_DIR_RE = re.compile(r"^(?:[A-Za-z]+[-_.]?)?(\d{3})(?!\d)(?:[-_.][A-Za-z0-9][\w.-]*)?$")
SLICE_MARKER = "gitos-slice"
GIT_TIMEOUT = 30
REMOVE_TIMEOUT = 120                               # `git worktree remove` (the sprint driver's GIT_LONG): 30 s cut off a large tree
TRUNKS = ("main", "master")                        # the main branch: the holder of a branch delete (see DELETING A BRANCH)
LAYOUT_FILE = "worktrees.json"
ARCHIVE_DIR = "worktree-archive"
ARCHIVE_WARN_BYTES = 1024 ** 3                     # an archive copy over this says that it stays until somebody deletes it
LAYOUT_LISTS = ("roots", "branches", "integration", "archive")
CLASSES = ("in flight", "reapable", "abandoned", "dirty")
SCRIPTS = Path(__file__).resolve().parent          # where ledger_index.py, brain_lint.py, canary.py and compact_restore.py are
SPRINT_BRANCH_RE = re.compile(r"^sprint-([a-z0-9-]{1,32})$")     # a named sprint's branch and worktree name (the driver's)
SPRINT_ID_RE = re.compile(r"^[a-z0-9-]{1,32}$")
SPRINT_TREE = "a sprint's worktree (its driver removes it)"
SPRINT_UNREAD = "its `.git` cannot be read, so it counts as a sprint's worktree"
LOCK_FILE = "merge.lock"
GUARD_STALE_S = 30            # a takeover guard older than this belongs to a process that died inside it
INTERACTIVE = "interactive"
SESSION_EXE_NAMES = ("claude", "claude.exe")                      # the Claude Code session, by executable name
SESSION_NODE_NAMES = ("node", "node.exe")                         # ... or one of these running Claude Code (command line)
SESSION_CMDLINE_MARKS = ("claude-code", "@anthropic-ai/claude-code")
SESSION_WALK_STEPS = 64       # the ancestor walk is bounded
NO_SESSION_MSG = ("no Claude Code session found among the parent processes of this command. So no process is known to live "
                  "through the merge -> pass `--pid N` of one that does (never the shell this command runs in)")
GATE_FILE = "sprint-gate.json"
GATE_DEFAULT_S = 600
CANARY_TIMEOUT_S = 300
MERGE_TIMEOUT = 600
KILL_WAIT_S = 5               # after a timeout kills a process tree: how long its output is waited for


# ------------------------------------------------------------------------------------- git
def _kill_tree(proc):
    """Kill `proc` and everything below it (a grandchild that holds the output pipes would otherwise keep a wait for the output going):
    on Windows `compact_restore.end_tree`, which never goes by parent number alone, and each one ended is named on stderr; the process
    group elsewhere (`proc` was started as its own group)."""
    try:
        if sys.platform == "win32":
            cr = _cr()
            ended = cr.end_tree(proc.pid)
            if ended:
                print(f"worktree.py: {time.strftime('%H:%M:%S')} ended a command and what it started: {cr.ended_text(ended)}", file=sys.stderr)
        else:
            os.killpg(proc.pid, 9)
    except (OSError, ImportError):
        pass
    try:
        proc.kill()
    except OSError:
        pass


def _spawn(argv, cwd, timeout, stdin=None):
    """Run `argv` in `cwd` with a timeout that holds on every platform, grandchildren included. -> (returncode, stdout, stderr, why);
    `why` is "" or "timed out after Ns" / "cannot run ..." (returncode None). On a timeout the whole process tree is killed and the
    output is waited for a bounded time (the output of an orphan that holds the pipes is abandoned). `stdin`: text to feed it."""
    kw = {} if sys.platform == "win32" else {"start_new_session": True}
    if stdin is not None:
        kw["stdin"] = subprocess.PIPE
    try:
        proc = subprocess.Popen(argv, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                errors="replace", **kw)
    except (OSError, subprocess.SubprocessError) as e:
        return None, "", "", f"cannot run {argv[0]!r}: {e}"
    try:
        out, err = proc.communicate(input=stdin, timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        try:
            out, err = proc.communicate(timeout=KILL_WAIT_S)
        except subprocess.TimeoutExpired:
            out, err = "", ""
        return None, out or "", err or "", f"timed out after {timeout:g}s"
    except (OSError, subprocess.SubprocessError) as e:
        _kill_tree(proc)
        return None, "", "", f"cannot run {argv[0]!r}: {e}"
    return proc.returncode, out or "", err or "", ""


def git(root, *args, timeout=GIT_TIMEOUT, stdin=None):
    """-> (returncode, stdout, stderr); returncode None when git is absent or times out (its whole process tree is then killed)."""
    rc, out, err, _ = _spawn(["git", "-C", str(root), *args], os.getcwd(), timeout, stdin)
    return (rc, out, err) if rc is not None else (None, "", "")


def git_ok(root, *args):
    """-> stdout text, or None when git is absent or the command fails."""
    rc, out, _ = git(root, *args)
    return out if rc == 0 else None


def toplevel(path):
    """The working-tree root containing `path`, or None when it is not inside a git work tree."""
    out = git_ok(path, "rev-parse", "--show-toplevel")
    return Path(out.strip()) if out and out.strip() else None


def is_linked(root):
    """True when `root` is a linked worktree (its git dir differs from the common one)."""
    out = git_ok(root, "rev-parse", "--absolute-git-dir", "--git-common-dir")
    lines = out.splitlines() if out else []
    if len(lines) < 2:
        return False
    try:
        common = Path(lines[1])
        common = (common if common.is_absolute() else Path(root) / common).resolve()
        return Path(lines[0]).resolve() != common
    except OSError:
        return False


def find_home(root, home_arg=None):
    if home_arg:
        return Path(home_arg).resolve()
    for rel in HOMES:
        if (Path(root) / rel).is_dir():
            return Path(root) / rel
    return Path(root) / HOMES[0]


def root_for_home(home):
    """The repo root a gitos home sits in (the home may be `outputs/debug` or `docs/agents`)."""
    home = Path(home)
    if home.name == "debug" and home.parent.name == "outputs":
        return home.parent.parent
    if home.name == "agents" and home.parent.name == "docs":
        return home.parent.parent
    return home.parent


def posix(path):
    return Path(path).as_posix()


# ----------------------------------------------------------------------------- work-orders
def wo_states(home):
    """-> (open NNNs, resolved NNNs, known). `known` is False when there is no work-orders/ dir."""
    wo_dir = Path(home) / "work-orders"
    if not wo_dir.is_dir():
        return set(), set(), False
    found = []
    for d in (wo_dir, wo_dir / "resolved"):
        nnns = set()
        try:
            for f in d.glob("*.md"):
                m = WO_FILE_RE.match(f.name)
                if m:
                    nnns.add(m.group(1))
            for sub in d.iterdir():
                m = WO_DIR_RE.match(sub.name)
                if m and sub.is_dir() and (sub / "order.md").is_file():
                    nnns.add(m.group(1))
        except OSError:
            pass
        found.append(nnns)
    return found[0], found[1], True


# ---------------------------------------------------------------------------------- layout
class LayoutError(Exception):
    """`worktrees.json` is malformed. The message is the one line to print."""


def load_layout(home):
    """The declared layout under `home` (every key optional). Raises LayoutError when malformed."""
    lay = {"root": None, "roots": [], "branches": [], "integration": [], "archive": []}
    path = Path(home) / LAYOUT_FILE
    if not path.is_file():
        return lay
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise LayoutError(f"{LAYOUT_FILE}: whole file is not valid JSON ({str(e).splitlines()[0]})")
    if not isinstance(data, dict):
        raise LayoutError(f"{LAYOUT_FILE}: whole file must be a JSON object")
    for key, val in data.items():
        if key == "root":
            if not isinstance(val, str) or not val.strip():
                raise LayoutError(f"{LAYOUT_FILE}: key 'root' must be a non-empty string")
            lay["root"] = val
        elif key in LAYOUT_LISTS:
            if not isinstance(val, list) or not all(isinstance(v, str) and v.strip() for v in val):
                raise LayoutError(f"{LAYOUT_FILE}: key '{key}' must be a list of non-empty strings")
            if key == "archive" and any(os.path.isabs(v) or ".." in Path(v).parts for v in val):
                raise LayoutError(f"{LAYOUT_FILE}: key 'archive' holds paths relative to a worktree "
                                  f"(no absolute path, no '..')")
            lay[key] = list(val)
        else:
            raise LayoutError(f"{LAYOUT_FILE}: unknown key '{key}' (known: root, "
                              f"{', '.join(LAYOUT_LISTS)})")
    return lay


def layout_root(root, layout):
    """Where `new` puts worktrees: the layout's `root`, else a sibling `<repo name>.worktrees`."""
    root = Path(root)
    if layout["root"]:
        base = Path(layout["root"])
        return (base if base.is_absolute() else root / base)
    return root.parent / f"{root.name}.worktrees"


def _norm(text):
    text = text.replace("\\", "/")
    return text.lower() if os.name == "nt" else text


def _under(path, base):
    """`path` relative to `base` (posix), or None when it is not inside it."""
    try:
        return Path(os.path.realpath(path)).relative_to(os.path.realpath(base)).as_posix()
    except ValueError:
        return None


def _path_matches(path, root, layout):
    """True when a worktree path matches a `roots` glob: absolute, repo-relative or `root`-relative."""
    if not layout["roots"]:
        return False
    cands = [posix(path)]
    for base in (root, layout_root(root, layout)):
        rel = _under(path, base)
        if rel:
            cands.append(rel)
    pats = [_norm(g) for g in layout["roots"]]
    return any(fnmatch.fnmatchcase(_norm(c), g) for c in cands for g in pats)


def _declared(entry, root, layout):
    if entry["branch"] and any(fnmatch.fnmatchcase(entry["branch"], g) for g in layout["branches"]):
        return True
    return _path_matches(entry["path"], root, layout)


# ------------------------------------------------------------------------------- inventory
def _entries(root):
    """The `git worktree list --porcelain` entries, main worktree first. -> list of dicts or None."""
    out = git_ok(root, "worktree", "list", "--porcelain")
    if out is None:
        return None
    entries, cur = [], None
    for line in out.splitlines():
        if line.startswith("worktree "):
            cur = {"path": line[9:], "branch": None, "locked": False, "lock_reason": "",
                   "prunable": False, "detached": False, "head": None}
            entries.append(cur)
        elif cur is None:
            continue
        elif line.startswith("HEAD "):
            cur["head"] = line[5:].strip()
        elif line.startswith("branch "):
            cur["branch"] = line[7:].replace("refs/heads/", "", 1)
        elif line == "detached":
            cur["detached"] = True
        elif line.startswith("locked"):
            cur["locked"] = True
            cur["lock_reason"] = line[6:].strip()
        elif line.startswith("prunable"):
            cur["prunable"] = True
    return entries


def _managed(branch):
    if WO_BRANCH_RE.match(branch):
        return "wo"
    if branch.startswith(BUILTIN_PREFIX):
        return "builtin"
    return None


def _merge_targets(root, current, layout):
    """-> [(label, ref)]: where work counts as merged. Order is the order the status line prefers:
    the current HEAD, the default branch (`main`, else `master`), then local branches matching an
    `integration` glob."""
    targets = [(current or "HEAD", "HEAD")]
    for default in ("main", "master"):
        if git_ok(root, "rev-parse", "--verify", "-q", f"refs/heads/{default}") is not None:
            targets.append((default, f"refs/heads/{default}"))
            break
    if layout["integration"]:
        refs = git_ok(root, "for-each-ref", "--format=%(refname:short)", "refs/heads/") or ""
        for b in refs.splitlines():
            if b and all(b != t[0] for t in targets) and any(
                    fnmatch.fnmatchcase(b, g) for g in layout["integration"]):
                targets.append((b, f"refs/heads/{b}"))
    return targets


def _is_target(branch, targets, layout):
    """True when `branch` is itself a merge target: the default branch or an `integration` branch."""
    return bool(branch) and (branch in [t[0] for t in targets[1:]] or any(
        fnmatch.fnmatchcase(branch, g) for g in layout["integration"]))


def _merged_into(root, tip, targets, own=None):
    """The label of the first target that has `tip` as an ancestor, or None. `own` is the item's own
    branch: it is skipped, because a branch is always an ancestor of itself."""
    for label, ref in targets:
        if own and label == own:
            continue
        rc, _, _ = git(root, "merge-base", "--is-ancestor", tip, ref)
        if rc == 0:
            return label
    return None


def _ahead(root, tip):
    """Commits on `tip` that HEAD does not have, or None when git cannot say."""
    out = git_ok(root, "rev-list", "--count", f"HEAD..{tip}")
    try:
        return int(out.strip())
    except (AttributeError, ValueError):
        return None


# ------------------------------------------------------------------------------- deleting a branch
def main_commit(root, run=None):
    """The main branch of the repository at `root` (`main`, else `master`; never the branch a checkout happens to be on) and the
    commit it is at. -> (name, sha, "", False), or ("", "", why, failed): `failed` when git could not say, not when there is none."""
    run = run or git
    for name in TRUNKS:
        rc, out, _ = run(root, "rev-parse", "--verify", "-q", f"refs/heads/{name}^{{commit}}")
        if rc == 0 and out.strip():
            return name, out.strip(), "", False
        if rc != 1:
            return "", "", f"git could not read whether there is a `{name}` branch", True
    return "", "", "there is no `main` or `master` branch, so nothing says it has landed", False


def _branch_in_use(root, branch, run):
    """Why a worktree still has `branch`: checked out there, or being rebased or bisected there (`git worktree list` shows such a
    one as detached, so the state files of every git dir are read). "" when none does."""
    rc, out, _ = run(root, "worktree", "list", "--porcelain")
    if rc != 0:
        return "git could not list the worktrees"
    path = ""
    for line in out.splitlines():
        if line.startswith("worktree "):
            path = line[9:]
        elif line == f"branch refs/heads/{branch}":
            return f"it is checked out in {path}"
    rc, out, _ = run(root, "rev-parse", "--git-common-dir")
    if rc != 0 or not out.strip():
        return "git could not say where its worktree records are"
    common = Path(out.strip())
    common = common if common.is_absolute() else Path(root) / common
    ref = f"refs/heads/{branch}"
    states = (("rebase-merge/head-name", ref), ("rebase-apply/head-name", ref), ("rebase-merge/update-refs", ref),
              ("BISECT_START", branch))
    try:
        dirs = [common] + (list((common / "worktrees").iterdir()) if (common / "worktrees").is_dir() else [])
        for d in dirs:
            for name, want in states:
                if (d / name).is_file() and want in (d / name).read_text(encoding="utf-8", errors="replace").splitlines():
                    return f"a rebase or bisect of it is under way ({posix(d / name)})"
    except OSError as e:
        return f"the worktree records could not be read ({e.strerror or e})"
    return ""


def delete_branch_in_main(root, branch, run=None, sprint=""):
    """THE ONE BRANCH DELETE of a reap and of the sprint driver (see DELETING A BRANCH): `branch` goes only when a holder has its
    tip at that instant: the main branch, else `sprint`, the sprint branch of the worktree a reap runs in (`sprint_holder`); ""
    (the driver) is the main branch alone. -> ("", False) deleted; (why it is kept, False) no holder has it; (why, True)
    something could not be read, or git refused. `run(root, *argv, stdin=None)` -> (rc, out, err), by default `git`; the driver
    gives its own, which tries again while git is busy."""
    run = run or git
    main, at, why, failed = main_commit(root, run)
    if sprint == branch:
        sprint = ""
    if failed or (why and not sprint):
        return why, failed
    if branch == main:
        return "it is the main branch", False
    ref = f"refs/heads/{branch}"
    rc, out, _ = run(root, "rev-parse", "--verify", "-q", ref)
    tip = out.strip()
    if rc != 0 or not tip:
        return "git could not read its tip", True
    for holder, held_at in ((main, at), (sprint, "")):
        if holder and not held_at:
            rc, out, _ = run(root, "rev-parse", "--verify", "-q", f"refs/heads/{holder}^{{commit}}")
            held_at = out.strip()
            if rc != 1 and (rc != 0 or not held_at):
                return f"git could not read `{holder}`", True
        if not held_at:
            continue
        rc, _, _ = run(root, "merge-base", "--is-ancestor", tip, held_at)
        if rc == 0:
            break
        if rc != 1:
            return f"git could not compare it with `{holder}`", True
    else:
        said = f"`{main}` does not hold it" if main else why
        return said + (f". `{sprint}` does not either" if sprint else ""), False
    why = _branch_in_use(root, branch, run)
    if why:
        return why, True
    # one transaction, whole or not at all: it fails when the holder or the branch has moved since it was read. `-z`: no
    # line ends to translate. `no-deref`: a branch that is a symbolic ref goes itself, never the ref it points at
    rc, _, err = run(root, "update-ref", "--stdin", "-z",
                     stdin=f"verify refs/heads/{holder}\0{held_at}\0option no-deref\0delete {ref}\0{tip}\0")
    if rc != 0:
        return f"git did not delete it: {' '.join((err or '').split())[:240] or 'no output'}", True
    run(root, "config", "--remove-section", f"branch.{branch}")     # as `git branch -D` does; none there is no error
    return "", False


def _fresh(root, branch):
    """True when the branch has never had a commit of its own (one distinct reflog hash)."""
    out = git_ok(root, "reflog", "show", "--format=%H", f"refs/heads/{branch}")
    hashes = {h for h in (out or "").split() if h}
    return len(hashes) == 1


def _fresh_worktree(path, root, branch):
    """True when a worktree on disk has had no commit since it was created: one distinct hash in its
    own HEAD reflog. Falls back to the branch reflog (a branch checkout) when that cannot be read;
    unreadable both ways is not fresh."""
    out = git_ok(path, "reflog", "show", "--format=%H", "HEAD")
    hashes = {h for h in (out or "").split() if h}
    if hashes:
        return len(hashes) == 1
    return _fresh(root, branch) if branch else False


def _dirty_count(path):
    """Changed or untracked files in a worktree. Unreadable counts as dirty (the safe answer). Read with
    `core.longpaths=true`: without it git cannot open a directory past the path limit and reports it as untracked."""
    out = git_ok(path, "-c", "core.longpaths=true", "status", "--porcelain")
    if out is None:
        return 1
    return len([ln for ln in out.splitlines() if ln.strip()])


# ------------------------------------------------------------------------------------- sprints
def _cr():
    """compact_restore (the liveness helpers the sprint driver also uses), imported on first use."""
    try:
        import compact_restore
    except ImportError:
        sys.path.insert(0, str(SCRIPTS))
        import compact_restore
    return compact_restore


def _live(rec):
    """True when the process a claim or lock record names is still that process: its pid is running and has the recorded start time."""
    return _cr().record_alive(rec)


def env_sprint_id():
    """The named sprint this process belongs to (GITOS_SPRINT_ID), "" for none or a value that is not a sprint id."""
    sid = os.environ.get("GITOS_SPRINT_ID", "")
    return sid if SPRINT_ID_RE.fullmatch(sid) and sid not in _cr().SPRINT_RESERVED_IDS else ""


def _same(a, b):
    return os.path.normcase(os.path.realpath(str(a))) == os.path.normcase(os.path.realpath(str(b)))


def _common_dir(path):
    out = git_ok(path, "rev-parse", "--git-common-dir")
    if not out or not out.strip():
        return None
    p = Path(out.strip())
    return os.path.normcase(os.path.realpath(p if p.is_absolute() else Path(path) / p))


def main_checkout(root, entries=None):
    """The main working tree of the repository `root` belongs to (the first `git worktree list` entry), or None."""
    entries = entries if entries is not None else _entries(root)
    return Path(entries[0]["path"]) if entries else None


def main_home(root, home, entries=None):
    """The home that holds the sprints' meeting point (`sprint/`: claims, state, the merge lock): GITOS_SPRINT_HOME when it is a home
    of this repository, else the main checkout's copy of `home`, else `home` itself."""
    env = os.environ.get("GITOS_SPRINT_HOME", "")
    if env and Path(env).is_dir():
        eh = Path(env).resolve()
        mine = _common_dir(root)
        if mine is not None and _common_dir(root_for_home(eh)) == mine:
            return eh
    main = main_checkout(root, entries)
    if main is not None and not _same(main, root):
        rel = _under(home, root)
        if rel is not None:
            return main / rel
    return Path(home)


def sprint_of(root):
    """The sprint id when `root` is a named sprint's own worktree (a linked worktree on branch `sprint-<id>`), else ""."""
    if not is_linked(root):
        return ""
    m = SPRINT_BRANCH_RE.fullmatch((git_ok(root, "branch", "--show-current") or "").strip())
    return m.group(1) if m else ""


def sprint_holder(root):
    """The branch beside the main one that holds a tip for a reap run at `root`: `sprint-<id>` when `root` is that sprint's worktree
    with that branch checked out (git's symbolic HEAD: a detached one, or the folder's name, makes no holder), else ""."""
    sid = sprint_of(root)
    return f"sprint-{sid}" if sid else ""


def worker_root(sprint_root):
    """Where the worker worktrees of the sprint worktree `sprint_root` go: `<sprint worktree path>.worktrees`, a sibling of the
    sprint worktree itself (never inside it, never inside another sprint's)."""
    sprint_root = Path(sprint_root)
    return sprint_root.parent / f"{sprint_root.name}.worktrees"


def _admin_name(path):
    """The name of a linked worktree's git admin folder (the basename of the `gitdir:` line in `<path>/.git`), which a
    `git worktree move` and a checkout leave as `new` made it; None when it cannot be read."""
    try:
        with open(_ext(os.path.join(str(path), ".git")), encoding="utf-8", errors="replace") as fh:
            line = fh.readline().strip()
    except OSError:
        return None
    return Path(line[7:].strip()).name or None if line.startswith("gitdir:") else None


def _is_sprint_entry(e):
    """Why a worktree entry is a named sprint's, "" when it is not: its branch, its folder name or its git admin folder name is
    `sprint-<id>`, whatever is checked out in it. A folder that is there with a `.git` nobody can read counts (the safe answer)."""
    if any(SPRINT_BRANCH_RE.fullmatch(n) for n in (e["branch"] or "", Path(e["path"]).name)):
        return SPRINT_TREE
    if not os.path.isdir(_ext(e["path"])):
        return ""
    admin = _admin_name(e["path"])
    if admin is None:
        return SPRINT_UNREAD
    return SPRINT_TREE if SPRINT_BRANCH_RE.fullmatch(admin) else ""


def sprint_entry_id(e):
    """The id of the sprint a worktree entry belongs to: from its branch, else its folder name, else its git admin folder name;
    "" when none of them says one."""
    admin = _admin_name(e["path"]) if os.path.isdir(_ext(e["path"])) else None
    for name in (e["branch"] or "", Path(e["path"]).name, admin or ""):
        m = SPRINT_BRANCH_RE.fullmatch(name)
        if m:
            return m.group(1)
    return ""


def live_claims(mhome, own=""):
    """{NNN: text} of the orders a live sprint other than `own` claims (`<home>/sprint/claims/WO-NNN.json`). A claim file that
    cannot be read counts as a claim: reaping around a file nobody can judge is the unsafe answer."""
    out = {}
    try:
        files = sorted((Path(mhome) / "sprint" / "claims").glob("WO-*.json"))
    except OSError:
        return out
    for f in files:
        m = re.fullmatch(r"WO-(\d{3})", f.stem)
        if not m:
            continue
        try:
            rec = _cr().load_json(f)               # the hooks reach this through the inventory: a claim being rewritten is read again
        except (OSError, ValueError):
            out[m.group(1)] = "a claim file that cannot be read"
            continue
        if not isinstance(rec, dict) or not isinstance(rec.get("sprint"), str) or isinstance(rec.get("pid"), bool) \
                or not isinstance(rec.get("pid"), int):
            out[m.group(1)] = "a claim file that is not a claim"
        elif (not own or rec["sprint"] != own) and _live(rec):
            out[m.group(1)] = f'sprint "{rec["sprint"]}" (pid {rec["pid"]})'
    return out


def classify(item):
    """-> (class, why) for an inventory item. The one definition the tool, canary and hooks share."""
    kind, merged = item["kind"], item["merged"]
    has_dir = item["path"] is not None
    if item.get("sprint"):
        return "in flight", item.get("sprint_why") or SPRINT_TREE
    if item["dirty"]:
        return "dirty", f"{item['dirty']} changed or untracked file(s)"
    if item.get("target"):
        return "in flight", "a merge target"
    if kind == "other":
        return "in flight", "linked worktree on a branch this tool does not manage"
    if item["locked"]:
        return "in flight", "locked (git will not remove it)"
    if merged:
        if item.get("claimed"):
            return "in flight", f"WO-{item['nnn']} is claimed by {item['claimed']}"
        if item["fresh"] and (item["wo"] == "open" if kind == "wo" else has_dir):
            return "in flight", "no commits of its own yet"
        into = item.get("merged_into")
        if not item.get("held_by_main", True):
            return "in flight", f"merged into {into}. The branch stays until `main` or `master` holds it"
        why = "merged and clean" if item.get("merged_head", True) else f"merged into {into} and clean"
        return "reapable", why
    if kind == "declared":
        n = "unmerged" if item["ahead"] is None else f"{item['ahead']} commit(s) not merged"
        return "in flight", n
    if kind == "wo":
        if item["wo"] == "open" or item["wo"] == "unknown":
            return "in flight", f"{item['ahead']} commit(s) not merged"
        return "abandoned", f"unmerged work and WO-{item['nnn']} is {item['wo']}"
    if has_dir:
        return "in flight", f"{item['ahead']} commit(s) not merged"
    return "abandoned", f"{item['ahead']} unmerged commit(s) and no worktree"


def inventory(root, home):
    """Every linked worktree and every `wo-NNN` / `worktree-*` local branch. READ-ONLY.

    -> dict with `head`, `branch`, `linked` and `items`, or None when git cannot be read (not a
    repo, no git, a failing command). Never raises.
    """
    try:
        root = Path(root)
        entries = _entries(root)
        refs = git_ok(root, "for-each-ref", "--format=%(refname:short)", "refs/heads/")
        head = git_ok(root, "rev-parse", "--short", "HEAD")
        if entries is None or refs is None or head is None:
            return None
        current = (git_ok(root, "branch", "--show-current") or "").strip()
        open_nnns, resolved_nnns, known = wo_states(home)
        layout = load_layout(home)
        targets = _merge_targets(root, current, layout)
        claims = live_claims(main_home(root, home, entries), env_sprint_id())
        main_branch = entries[0]["branch"] if entries else None
        trunk = main_commit(root)[1]
        by_branch = {e["branch"]: e for e in entries[1:] if e["branch"]}
        names = [b for b in refs.splitlines() if b and b != main_branch and _managed(b)]
        items = []

        def _merge_state(tip, own=None):
            """-> (ahead, merged_into). `ahead` is 0 when the tip is merged into ANY target (the
            reap check reads it), else the count of commits HEAD lacks."""
            into = _merged_into(root, tip, targets, own)
            return (0 if into else _ahead(root, tip)), into

        def build(name, kind, entry):
            nnn = WO_BRANCH_RE.match(name).group(1) if kind == "wo" else None
            path = None
            if entry is not None and not entry["prunable"] and Path(entry["path"]).is_dir():
                path = entry["path"]
            if kind == "wo":
                wo = ("open" if nnn in open_nnns else "resolved" if nnn in resolved_nnns
                      else "missing" if known else "unknown")
            else:
                wo = "none"
            ahead, into = _merge_state(f"refs/heads/{name}", name)
            sprint = _is_sprint_entry(entry) if entry is not None else ""     # whatever is checked out in it
            held = True
            if entry is None and ahead == 0:       # a branch alone: all a reap could do is delete it
                held = bool(trunk) and git(root, "merge-base", "--is-ancestor", f"refs/heads/{name}", trunk)[0] == 0
            it = {"name": name, "kind": kind, "nnn": nnn, "branch": name, "path": path,
                  "registered": entry is not None, "record": entry["path"] if entry else "",
                  "locked": bool(entry and entry["locked"]),
                  "lock_reason": entry["lock_reason"] if entry else "",
                  "prunable": bool(entry and entry["prunable"]),
                  "wo": wo, "ahead": ahead, "merged": ahead == 0, "merged_into": into,
                  "claimed": claims.get(nnn, "") if nnn else "", "sprint": bool(sprint), "sprint_why": sprint,
                  "held_by_main": held,
                  "target": _is_target(name, targets, layout),
                  "detached": False, "merged_head": into == targets[0][0],
                  "fresh": _fresh(root, name) if name and ahead == 0 else False,
                  "dirty": _dirty_count(path) if path and not (entry and entry["locked"]) else 0}
            it["class"], it["why"] = classify(it)
            return it

        for name in names:
            items.append(build(name, _managed(name), by_branch.get(name)))
        for e in entries[1:]:
            if e["branch"] and _managed(e["branch"]):
                continue
            label = e["branch"] or "(detached)"
            sprint = _is_sprint_entry(e)
            decl = _declared(e, root, layout) and not sprint     # a sprint's worktree is never declared, whatever a glob says
            p = Path(e["path"])
            name = (e["branch"] or f"{p.parent.name}/{p.name}") if decl else p.name
            ahead, into = None, None
            if decl and (e["branch"] or e["head"]):
                ahead, into = _merge_state(f"refs/heads/{e['branch']}" if e["branch"] else e["head"],
                                           e["branch"])
            it = {"name": name, "kind": "declared" if decl else "other", "nnn": None, "branch": label,
                  "path": e["path"] if not e["prunable"] and Path(e["path"]).is_dir() else None,
                  "registered": True, "record": e["path"], "locked": e["locked"], "lock_reason": e["lock_reason"],
                  "claimed": "", "sprint": bool(sprint), "sprint_why": sprint,
                  "prunable": e["prunable"], "wo": "none", "ahead": ahead, "merged": ahead == 0,
                  "merged_into": into, "merged_head": into == targets[0][0],
                  "target": _is_target(e["branch"], targets, layout),
                  "detached": e["branch"] is None, "fresh": False, "dirty": 0}
            if decl and it["path"] and it["merged"]:
                it["fresh"] = _fresh_worktree(it["path"], root, e["branch"])
            if it["path"] and not e["locked"]:
                it["dirty"] = _dirty_count(it["path"])
            it["class"], it["why"] = classify(it)
            items.append(it)
        return {"root": posix(root), "head": head.strip(), "branch": current,
                "linked": is_linked(root), "items": items}
    except Exception:
        return None


def findings(inv):
    """The canary's view of an inventory: `worktree-reapable` and `worktree-abandoned` items.

    A dirty worktree is a finding only when its work-order is resolved or missing (it is somebody's
    leftover); dirty with an open order is live work and is not.
    """
    out = []
    for it in (inv or {}).get("items", []):
        what = it["name"] if it["path"] is None else f"{it['name']} ({posix(it['path'])})"
        target = f"WO-{it['nnn']}" if it["nnn"] else "a worktree-* branch"
        if it["class"] == "reapable":
            slice_branch = it["nnn"] and it["name"] != f"wo-{it['nnn']}"   # `reap NNN` would take the order's other slices too
            cmd = (f"worktree.py reap {it['name'] if slice_branch else it['nnn']}"
                   if it["nnn"] else "worktree.py reap --merged")
            out.append({"kind": "worktree-reapable", "name": it["name"], "wo": target if it["nnn"] else "",
                        "has_worktree": it["path"] is not None,
                        "finding": f"{what} is merged into "
                                   f"{it.get('merged_into') or inv['branch'] or 'HEAD'} and clean but "
                                   f"still present -> run `{cmd}`"})
        elif it["class"] == "abandoned" or (it["class"] == "dirty" and it["kind"] == "wo"
                                            and it["wo"] in ("resolved", "missing")):
            detail = it["why"] if it["class"] == "abandoned" else \
                f"{it['why']} and WO-{it['nnn']} is {it['wo']}"
            out.append({"kind": "worktree-abandoned", "name": it["name"], "wo": target if it["nnn"] else "",
                        "has_worktree": it["path"] is not None,
                        "finding": f"{what} holds work that is not merged ({detail}) -> the operator "
                                   f"decides: merge it, or remove it by hand ({target} has no one "
                                   f"to finish it)"})
    return out


# ----------------------------------------------------------------------------------- status
def render_status(inv):
    lines = [f"worktrees - root {inv['root']}, on {inv['branch'] or '(detached)'} @ {inv['head']}"]
    if not inv["items"]:
        lines.append("  none: no linked worktree and no wo-NNN / worktree-* branch")
    order = {c: i for i, c in enumerate(("reapable", "abandoned", "dirty", "in flight"))}
    for it in sorted(inv["items"], key=lambda i: (order[i["class"]], i["name"])):
        where = it["path"] if it["path"] else "(branch only)"
        wo = f", WO {it['wo']}" if it["kind"] == "wo" else ""
        lines.append(f"  {it['class']:<9}  {it['name']}  {where}  [{it['why']}{wo}]")
    return lines


def cmd_status(root, home, as_json):
    try:
        load_layout(home)
    except LayoutError as e:
        print(f"worktree: {e}", file=sys.stderr)
        return 1
    inv = inventory(root, home)
    if inv is None:
        print(f"worktree: git could not be read at {posix(root)} (not a repository, or git failed)",
              file=sys.stderr)
        return 2
    if as_json:
        print(json.dumps(inv, indent=2, ensure_ascii=False))
    else:
        print("\n".join(render_status(inv)))
    return 0


# --------------------------------------------------------------------------------------- new
def ensure_ignored(root, rel=WORKTREES_REL):
    """Make the repo-relative directory `rel` (default `.claude/worktrees/`) ignored.
    -> True when a line was appended."""
    rc, _, _ = git(root, "check-ignore", "-q", f"{rel}/x/")
    if rc == 0:
        return False
    path = Path(root) / ".gitignore"
    data = path.read_bytes() if path.exists() else b""
    eol = b"\r\n" if b"\r\n" in data else b"\n"
    if data and not data.endswith(b"\n"):
        data += eol
    data += (IGNORE_COMMENT + "\n" + f"{rel}/" + "\n").encode("utf-8").replace(b"\n", eol)
    path.write_bytes(data)
    return True


def _slice_file(home, nnn, sid):
    """The slice file `S<n>-*.md` of folder order `nnn` under `home`, or None."""
    wo_dir = Path(home) / "work-orders"
    try:
        for sub in wo_dir.iterdir():
            m = WO_DIR_RE.match(sub.name)
            if m and m.group(1) == nnn and sub.is_dir():
                for f in sorted((sub / "slices").glob(f"{sid}-*.md")) + sorted((sub / "slices").glob(f"{sid}.md")):
                    return f
    except OSError:
        pass
    return None


def write_slice_marker(wt_path, nnn, sid):
    """Record which slice this worktree is for, in the worktree's own git dir (untracked, removed with the
    worktree). The edit hook (slice_guard.py) reads it. -> the marker path, or None when git gave no dir."""
    out = git_ok(wt_path, "rev-parse", "--absolute-git-dir")
    if not out or not out.strip():
        return None
    marker = Path(out.strip()) / SLICE_MARKER
    marker.write_text(f"WO-{nnn}/{sid}\n", encoding="utf-8")
    return marker


def _own_claim(mhome, nnn, sid):
    """True when `<home>/sprint/claims/WO-<nnn>.json` is a claim of sprint `sid`."""
    try:
        rec = _cr().load_json(Path(mhome) / "sprint" / "claims" / f"WO-{nnn}.json")
    except (OSError, ValueError):
        return False
    return isinstance(rec, dict) and rec.get("sprint") == sid


def _claim_refusal(mhome, nnn):
    """Why a worktree for order `nnn` may not be made by this caller (the claims are read from the main home), or "". A named sprint's
    session (GITOS_SPRINT_ID) makes worktrees only for the orders it claims; any other caller, the interactive window included, only
    for orders no other live sprint claims."""
    own = env_sprint_id()
    held = live_claims(mhome, own).get(nnn)
    if held:
        return f"WO-{nnn} is claimed by {held}: not made a worktree for here"
    if own and not _own_claim(mhome, nnn, own):
        return f'WO-{nnn} is not one of the orders sprint "{own}" claims: a sprint works only its own orders'
    return ""


def _folder_missing(path):
    """True when nothing is at `path` by that name; a folder whose status cannot be read is not called missing."""
    try:
        return _status(_ext(path)) is None
    except OSError:
        return False


def cmd_new(root, home, nnn, slice_id=None):
    if toplevel(root) is None:
        print(f"worktree: {posix(root)} is not a git repository -> run `git init` first",
              file=sys.stderr)
        return 2
    sprint = sprint_of(root)
    if is_linked(root) and not sprint:
        print(f"worktree: {posix(root)} is itself a linked worktree -> run this from the main "
              f"checkout. Worktrees do not nest", file=sys.stderr)
        return 1
    try:
        layout = load_layout(home)
    except LayoutError as e:
        print(f"worktree: {e}", file=sys.stderr)
        return 1
    open_nnns, resolved_nnns, known = wo_states(home)
    if nnn not in open_nnns:
        why = ("is resolved" if nnn in resolved_nnns else
               "has no file" if known else "cannot be found (no work-orders/ under the home)")
        print(f"worktree: WO-{nnn} {why} -> a worktree is made only for an open work-order "
              f"(under {posix(home)}/work-orders/)", file=sys.stderr)
        return 1
    entries = _entries(root) or []
    why = _claim_refusal(main_home(root, home, entries), nnn)
    if why:
        print(f"worktree: {why}", file=sys.stderr)
        return 1
    if slice_id and _slice_file(home, nnn, slice_id) is None:
        print(f"worktree: WO-{nnn} has no slice {slice_id} (--slice names a slice of a folder order: "
              f"work-orders/WO-{nnn}/slices/{slice_id}-<name>.md)", file=sys.stderr)
        return 1
    if git_ok(root, "rev-parse", "--verify", "-q", "HEAD") is None:
        print("worktree: this repository has no commit yet -> commit once, then retry",
              file=sys.stderr)
        return 1
    branch = f"wo-{nnn}-{slice_id.lower()}" if slice_id else f"wo-{nnn}"
    path = (worker_root(root) if sprint else layout_root(root, layout)) / branch
    for e in entries[1:]:
        if e["branch"] == branch:
            if _under(e["path"], path.parent) is None:
                print(f"worktree: {branch} already has a worktree at {posix(Path(e['path']))}, outside {posix(path.parent)} (where this "
                      f"caller's worktrees go). That worktree belongs to another sprint or window, so it is not reused -> leave it to its owner",
                      file=sys.stderr)
                return 1
            lost = _folder_missing(e["path"])
            if lost:
                print(f"worktree: {branch} has a worktree record whose folder is missing ({posix(Path(e['path']))}). Nothing changed -> "
                      f"if that folder is gone for good, drop its record with `git worktree remove \"{posix(Path(e['path']))}\"` (or "
                      f"`git worktree prune`). Prune drops every record whose folder is missing. After either command, retry", file=sys.stderr)
                return 1
            print(f"worktree: {branch} already exists, nothing changed"
                  + (" but the slice marker" if slice_id else ""))
            if slice_id:
                write_slice_marker(Path(e["path"]), nnn, slice_id)
            print(posix(Path(e["path"])))
            return 0
    if git_ok(root, "rev-parse", "--verify", "-q", f"refs/heads/{branch}") is not None:
        print(f"worktree: branch {branch} exists but has no worktree -> not recreating it over "
              f"existing work. Check it with `git log {branch}` and decide", file=sys.stderr)
        return 1
    for e in entries:
        if not _same(e["path"], root) and _under(path, e["path"]) is not None:
            if _folder_missing(e["path"]):
                print(f"worktree: {posix(path)} cannot be made. A worktree record whose folder is missing is in the way "
                      f"({posix(e['path'])}) -> if that folder is gone for good, drop its record with "
                      f"`git worktree remove \"{posix(e['path'])}\"`. Then retry", file=sys.stderr)
            else:
                print(f"worktree: {posix(path)} would be inside the worktree {posix(e['path'])} -> a worktree is never made "
                      f"inside another one. Change `root` in worktrees.json", file=sys.stderr)
            return 1
    if path.exists():
        print(f"worktree: {posix(path)} exists but is not a worktree of this repository -> "
              f"move or remove it, then retry", file=sys.stderr)
        return 1
    inside = _under(path.parent, root)
    if inside and inside != "." and ensure_ignored(root, inside):
        print(f"worktree: added `{inside}/` to .gitignore (it was not ignored). Commit that "
              f"line with your next state edit")
    rc, _, err = git(root, "worktree", "add", "-b", branch, str(path), "HEAD")
    if rc != 0:
        print(f"worktree: git refused: {err.strip() or 'worktree add failed'}", file=sys.stderr)
        return 1
    print(f"worktree: created {branch} from HEAD @ {(git_ok(root, 'rev-parse', '--short', 'HEAD') or '').strip()}")
    if slice_id:
        marker = write_slice_marker(path, nnn, slice_id)
        print(f"worktree: slice marker WO-{nnn}/{slice_id} " + (f"written to {posix(marker)}" if marker else
              "NOT written (git gave no git dir). The edit hook will not bind this worktree"))
    print(posix(path.resolve()))
    print("worktree: dispatch the implementer with this path as its working root. Keep the "
          "orchestrator's own cwd on the main checkout")
    return 0


# -------------------------------------------------------------------------------------- reap
def _inside(cwd, path):
    try:
        a, b = os.path.normcase(os.path.realpath(cwd)), os.path.normcase(os.path.realpath(path))
        return os.path.commonpath([a, b]) == b
    except ValueError:
        return False


_REPARSE, _DIRECTORY = 0x400, 0x10
BS = chr(92)
EXT_PREFIX = BS * 2 + "?" + BS      # the Windows extended-length prefix: two backslashes, a question mark, a backslash
UNC_PREFIX = EXT_PREFIX + "UNC" + BS
LONG_PATH = 260


def _ext(path, always=False):
    """On Windows the extended-length form of `path` (no 260-character limit) when it is long (or `always`); a short path,
    and any path elsewhere, as given."""
    p = str(path)
    if os.name != "nt" or p.startswith(EXT_PREFIX):
        return p
    p = os.path.abspath(p)
    if not always and len(p) < LONG_PATH - 20:
        return str(path)
    return UNC_PREFIX + p[2:] if p.startswith(BS * 2) else EXT_PREFIX + p


def _plain(path):
    """The inverse of `_ext`."""
    p = str(path)
    if p.startswith(UNC_PREFIX):
        return BS * 2 + p[len(UNC_PREFIX):]
    return p[len(EXT_PREFIX):] if p.startswith(EXT_PREFIX) else p


def _link_kind(path):
    """'dir' / 'file' when `path` is a symlink or a Windows reparse point (junction), else None.
    Never follows the link."""
    try:
        st = os.lstat(path)
    except OSError:
        return None
    attrs = getattr(st, "st_file_attributes", 0)
    if os.path.islink(path) or attrs & _REPARSE:
        if attrs & _DIRECTORY:
            return "dir"
        return "dir" if (not attrs and os.path.isdir(path)) else "file"
    return None


class UnreadableDir(OSError):
    """A directory under a worktree could not be listed, so a link under it could not be checked."""

    def __init__(self, path, why):
        super().__init__(f"{path}: {why}")
        self.path = path


def _walk_links(top):
    """Every link under `top`, found without following any: -> [path]. A link is reported and not
    entered; only real directories are. A directory that cannot be listed raises UnreadableDir naming it:
    skipping it would leave a link under it unchecked."""
    top = str(top)
    found, stack = [], [top]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(_ext(cur)) as it:
                children = [(os.path.join(cur, e.name), e.name) for e in it]
        except OSError as e:
            raise UnreadableDir(cur, e.strerror or e) from e
        for full, name in children:
            if cur == top and name == ".git":
                continue
            if _link_kind(_ext(full)):
                found.append(full)
            elif os.path.isdir(_ext(full)):
                stack.append(full)
    return found


def _unlink(path):
    """Remove the link itself (never its target). True when it is gone."""
    path = _ext(path)
    kind = _link_kind(path)
    for fn in ((os.rmdir, os.unlink) if kind == "dir" else (os.unlink, os.rmdir)):
        try:
            fn(path)
            return not os.path.lexists(path)
        except OSError:
            continue
    return False


def _tracked_links(worktree):
    """The symlinks git tracks in `worktree` (index mode 120000), as normalised paths relative to it; none when git cannot say,
    so that every link is then unlinked."""
    out = git_ok(worktree, "ls-files", "-s", "-z") or ""
    return {os.path.normcase(rec.split("\t", 1)[1]) for rec in out.split("\0") if rec.startswith("120000 ") and "\t" in rec}


def link_guard(worktree):
    """Unlink every link inside `worktree` whose target resolves outside it, except a symlink git tracks.
    -> (unlinked paths, paths that could not be unlinked). Raises UnreadableDir, before anything is
    unlinked, when a directory in it cannot be listed."""
    base = os.path.normcase(os.path.realpath(worktree))
    done, failed, tracked = [], [], None
    for link in _walk_links(worktree):
        target = os.path.normcase(_plain(os.path.realpath(_ext(link))))
        try:
            outside = os.path.commonpath([base, target]) != base
        except ValueError:
            outside = True
        if not outside:
            continue
        if os.path.islink(_ext(link)):         # false for a junction, which git deletes through whatever the index says
            tracked = _tracked_links(worktree) if tracked is None else tracked
            if os.path.normcase(os.path.relpath(link, str(worktree))) in tracked:
                continue
        (done if _unlink(link) else failed).append(link)
    return done, failed


def guard_links(worktree):
    """THE LINK GUARD for a caller about to remove `worktree`: -> (how many links were unlinked, "") or (0, why it must not be
    removed)."""
    try:
        gone, stuck = link_guard(worktree)
    except UnreadableDir as e:
        return 0, (f"cannot read the directory {posix(e.path)} under it. A link in that directory could not be checked -> make it readable "
                   f"(or remove it by hand), then retry")
    if stuck:
        return 0, (f"cannot unlink {posix(stuck[0])}, a link that points outside the worktree -> remove that link by hand, "
                   f"then retry")
    return len(gone), ""


def _size_text(n):
    for unit in ("bytes", "KB", "MB"):
        if n < 1024:
            return f"{n:.0f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def _leads_inside(link, tree):
    """True when `link` resolves to somewhere inside `tree`, or cannot be resolved (the safe answer)."""
    try:
        base = os.path.normcase(os.path.realpath(tree))
        return os.path.commonpath([base, os.path.normcase(_plain(os.path.realpath(_ext(link))))]) == base
    except ValueError:          # another drive
        return False
    except OSError:
        return True


def _folder_problem(src, tree):
    """Why the declared folder `src` (extended form) of the worktree `tree` cannot be copied whole, "" when it can. No link is
    followed; one that leads outside the worktree is left to the link guard (what it points at stays where it is)."""
    stack = [src]
    while stack:
        try:
            with os.scandir(stack.pop()) as entries:
                for e in entries:
                    if _link_kind(e.path):
                        if _leads_inside(e.path, tree):
                            return f"it holds a link that leads back inside the worktree ({posix(_plain(e.path))})"
                    elif e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
        except OSError as e:
            return f"a folder in it cannot be read ({e})"
    return ""


def _status(path):
    """`os.lstat` of `path`, None when nothing is there by that name; any other failure raises."""
    try:
        return os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None


def _archive(root, home, it, archive_home=None, folders=None, check=False):
    """Copy each `archive` directory that exists in the worktree to
    `<archive_home or home>/worktree-archive/<name>/<dir>` (`<name>-2`, ... when that is there already: nothing is merged into).
    -> (the line that says what was copied, where and how big it is, "" for nothing; error text or None). Every declared path that
    exists is copied or it is an error naming it: a file, a link, a link under it that leads back inside, a status or folder that
    cannot be read, a copy error. Links that lead outside are skipped, never followed; no file is skipped for its size.
    `folders`: the declared list to copy instead of the layout's. `check`: nothing is copied -> (the paths that would be, error)."""
    folders = load_layout(home)["archive"] if folders is None else folders
    if not folders:
        return [] if check else "", None
    tree = _ext(it["path"], True)
    found = []                                    # (declared text, its parts, its path in the worktree)
    for rel in folders:
        parts = Path(rel).parts
        src = os.path.join(tree, *parts) if parts else tree
        try:
            # two readings: as written, and as Windows reads a plain path (it trims a trailing dot or space)
            st, plain = _status(src), _status(os.path.join(it["path"], *parts))
        except OSError as e:
            return "", f"archive of {rel} failed: its status cannot be read ({e})"
        if plain is not None and not (st is not None and os.path.samestat(st, plain)):
            return "", (f"archive of {rel} failed: what is there is not named as written (Windows drops a trailing dot or "
                        f"space) -> correct the entry in {LAYOUT_FILE}")
        if st is None:
            continue
        why = ("it is a link, not a folder" if _link_kind(src) else "it is not a folder" if not stat.S_ISDIR(st.st_mode)
               else _folder_problem(src, it["path"]))
        if why:
            return "", f"archive of {rel} failed: {why}"
        found.append((rel, parts, src))
    if check:
        return [rel for rel, _, _ in found], None
    if not found:
        return "", None
    area = Path(archive_home or home) / ARCHIVE_DIR
    safe = re.sub(r"[^\w.-]+", "-", it["name"])
    dest_base, n = area / safe, 1
    while any(os.path.lexists(_ext(dest_base.joinpath(*parts), True)) for _, parts, _ in found):
        n += 1
        dest_base = area / f"{safe}-{n}"
    # an archive kept outside this worktree (land step 0) must not edit this worktree's .gitignore: land refuses a dirty tree
    ignore_rel = None if archive_home else _under(Path(home) / ARCHIVE_DIR, root)
    done, total = [], 0

    def skip_links(d, names):
        return [n for n in names if _link_kind(os.path.join(d, n))]

    def copy(src, dst):
        nonlocal total
        shutil.copy2(src, dst)
        total += os.path.getsize(dst)
        return dst

    for rel, parts, src in sorted(found, key=lambda f: len(f[1])):       # an outer folder first: it holds the inner one
        key = tuple(map(os.path.normcase, parts))
        if any(key[:len(p)] == p for p in done):
            continue
        try:
            if ignore_rel and ignore_rel != ".":
                ensure_ignored(root, ignore_rel)
            dst = os.path.join(_ext(dest_base, True), *parts) if parts else _ext(dest_base, True)
            shutil.copytree(src, dst, ignore=skip_links, copy_function=copy)
        except (OSError, shutil.Error) as e:
            return "", f"archive of {rel} failed: {e}"
        done.append(key)
    big = f", kept until you delete it. Narrow `archive` in {LAYOUT_FILE}" if total > ARCHIVE_WARN_BYTES else ""
    where = f"{posix(area)}" + (f" as {dest_base.name}" if n > 1 else "")
    return f"archived {', '.join(rel for rel, _, _ in found)} to {where} ({_size_text(total)}{big})", None


def _longest_path(top):
    """The length of the longest path under `top` (the walk never follows a link), stopping once one is past
    LONG_PATH; 0 when nothing could be read."""
    best, stack = len(_plain(top)), [_ext(top, True)]
    while stack and best <= LONG_PATH:
        try:
            with os.scandir(stack.pop()) as entries:
                for e in entries:
                    best = max(best, len(_plain(e.path)))
                    if not _link_kind(e.path) and e.is_dir(follow_symlinks=False):
                        stack.append(e.path)
        except OSError:
            continue
    return best


def _remove_tree(top):
    """Delete the directory `top` and everything in it through the extended-length form of every path. A link inside
    is unlinked and never followed. -> None when it is gone, else a one-line reason."""
    def walk(d):
        with os.scandir(d) as entries:
            for e in list(entries):
                if _link_kind(e.path):
                    if not _unlink(e.path):
                        raise OSError(f"cannot unlink {_plain(e.path)}")
                elif e.is_dir(follow_symlinks=False):
                    walk(e.path)
                else:
                    try:
                        os.unlink(e.path)
                    except PermissionError:
                        os.chmod(e.path, 0o666)
                        os.unlink(e.path)
        try:
            os.rmdir(d)
        except PermissionError:
            os.chmod(d, 0o777)
            os.rmdir(d)
    top = _ext(top, True)
    try:
        if _link_kind(top):
            return "it is a link, not a directory" if not _unlink(top) else None
        if os.path.lexists(top):
            walk(top)
    except OSError as e:
        return str(e)
    return None if not os.path.lexists(top) else "it is still there"


def _remove_worktree(root, it):
    """`git worktree remove` for one worktree, with the long-path fallbacks (see LONG PATHS in the module docstring).
    -> (ok, messages when it was removed (each fallback taken named), git's error text when it was not)."""
    path = it["path"]
    long_path, err = os.name == "nt" and _longest_path(path) > LONG_PATH, ""
    unfinished = f"`git worktree remove` did not finish within {REMOVE_TIMEOUT} s (or could not run)"
    if it["locked"] or it["dirty"] or not long_path:       # a plain removal of a long path stops half-way: files and record gone, folder left
        rc, _, err = git(root, "worktree", "remove", path, timeout=REMOVE_TIMEOUT)
        if rc == 0:
            return True, [f"removed worktree {path}"], ""
        if rc is None:
            return False, [], unfinished
    long_named = "filename too long" in err.lower()
    if it["locked"] or it["dirty"] or not (long_named or long_path):
        return False, [], err
    why = "git said the filename is too long" if long_named else f"a path in it is over {LONG_PATH} characters"
    msgs = [f"{why}: retried with core.longpaths"]
    out = git_ok(path, "-c", "core.longpaths=true", "status", "--porcelain")
    if out is None or out.strip():
        return False, [], ("the worktree could not be read with core.longpaths=true" if out is None else
                           "with core.longpaths=true it shows changed or untracked files, so it is not forced")
    rc, _, ferr = git(root, "-c", "core.longpaths=true", "worktree", "remove", "--force", path, timeout=REMOVE_TIMEOUT)
    if rc == 0:
        msgs.append(f"removed worktree {path} with --force (clean, checked with core.longpaths=true)")
    if os.path.lexists(_ext(path)):
        if os.name != "nt" or _inside(root, path):
            return False, [], (ferr or err).strip()
        left = _remove_tree(path)
        if left:
            return False, [], f"the leftover directory could not be removed: {left}"
        msgs.append("removed the leftover directory through the extended-length prefix")
    if rc != 0 and _drop_record(root, path):
        msgs.append("dropped its worktree record")
    return True, msgs, ""


def _drop_record(root, path):
    """Drop the record of the one worktree at `path`, whose folder is gone: `git worktree remove` then touches no other record, as
    `git worktree prune` would. Nothing is run when the folder is there or cannot be read; git keeps a locked one.
    -> True when it went."""
    try:
        if _status(_ext(path)) is not None:
            return False
    except OSError:
        return False
    return git(root, "worktree", "remove", path)[0] == 0


def _is_slice(it):
    return it["kind"] == "wo" and it["name"] != f"wo-{it['nnn']}"


def _reap_one(root, it, current, home=None, by_order=False, archive_home=None):
    """Reap one inventory item. -> (ok, [message lines]). Refuses on anything git or we object to. `by_order`: the operator named
    the order (`reap NNN`), not this worktree: a slice that has had no commit yet is then a worker about to start, not a leftover."""
    name = it["name"]
    if it.get("target"):
        return False, [f"worktree: {name} NOT reaped: it is a merge target (the default or an "
                       f"integration branch), where work lands"]
    sid = sprint_entry_id({"branch": it["branch"], "path": it["path"] or ""}) if it.get("sprint") else ""
    if it.get("sprint"):
        return False, [f"worktree: {name} NOT reaped: {SPRINT_UNREAD}. Look at what its folder holds and remove it by hand"
                       if it.get("sprint_why") == SPRINT_UNREAD else
                       f"worktree: {name} NOT reaped: it is a sprint's worktree. The sprint driver removes it, and only when its "
                       f"branch is in the main branch and it is clean. For one the driver left: `worktree.py sprints"
                       f"{' ' + sid if sid else ''}`"]
    if it.get("claimed"):
        return False, [f"worktree: {name} NOT reaped: WO-{it['nnn']} is claimed by {it['claimed']}. Reap it once that "
                       f"sprint has finished (its claim goes with it)"]
    if it["ahead"] != 0:
        n = "an unknown number of" if it["ahead"] is None else str(it["ahead"])
        return False, [f"worktree: {name} NOT reaped: {n} commit(s) are not merged into "
                       f"{current or 'HEAD'}. Merge it, or if it is abandoned remove it by hand "
                       f"(`git worktree remove`, `git branch -D` are yours to run, not this tool's. Remove any junction in "
                       f"it first: git deletes through one)"]
    if by_order and _is_slice(it) and it["fresh"] and it["wo"] == "open":
        return False, [f"worktree: {name} NOT reaped: it has no commits of its own yet, and WO-{it['nnn']} is open. A worker "
                       f"may be about to start in it -> `worktree.py reap {name}` names it and removes it anyway"]
    if it["path"] and _inside(Path.cwd(), it["path"]):
        return False, [f"worktree: {name} NOT reaped: this process's working directory is inside "
                       f"it. `cd` to {posix(root)} and run it again"]
    msgs = []
    if it["registered"] and it["path"]:
        # git is never handed a tree the guard did not check (see THE LINK GUARD); the guard leaves these two untouched
        if it["locked"]:
            why = f" ({it['lock_reason']})" if it.get("lock_reason") else ""
            return False, [f"worktree: {name} NOT reaped: it is locked{why}",
                           "          -> whoever locked it decides (`git worktree unlock`, then retry)"]
        if it["dirty"]:
            return False, [f"worktree: {name} NOT reaped: it has modified or untracked files, or its state could not be read",
                           "          -> commit or discard what is in it, then retry"]
        entries = _entries(root)
        if entries is None:
            return False, [f"worktree: {name} NOT reaped: git could not list the worktrees, so one nested in it is not ruled out"]
        nested = [e["path"] for e in entries if _under(e["path"], it["path"]) not in (None, ".")]
        if nested:
            return False, [f"worktree: {name} NOT reaped: another worktree lies under it and would be deleted with it: "
                           f"{', '.join(nested)}",
                           "          -> finish with that one first (`git worktree remove` or `git worktree move`), then retry"]
        if home is not None:
            line, bad = _archive(root, home, it, archive_home)
            if bad:
                return False, [f"worktree: {name} NOT reaped: {bad}"]
            if line:
                msgs.append(line)
        gone, why = guard_links(it["path"])
        if why:
            return False, [f"worktree: {name} NOT reaped: {why}"]
        if gone:
            msgs.append(f"unlinked {gone} link(s) pointing outside it")
        ok, done, err = _remove_worktree(root, it)
        if not ok:
            hint = ("remove what is left of it by hand, then reap it again"
                    if "leftover directory" in err else
                    "see what is left of it (`git status` there) before anything else" if "did not finish" in err else
                    "commit or discard what is in it, then retry")
            return False, [f"worktree: {name} NOT reaped: git refused: {err.strip()}",
                           f"          -> {hint}"]
        msgs.extend(done)
    if it.get("record") and not it["path"]:
        if _drop_record(root, it["record"]):
            msgs.append("dropped the record of its missing folder")
        elif it.get("detached"):
            return False, [f"worktree: {name} NOT reaped: git did not drop its record ({it['record']})"]
    if it.get("detached") or not it["branch"] or it["branch"] == "(detached)":
        return True, [f"worktree: reaped {name} ({'; '.join(msgs) or 'nothing to remove'})"]
    # the merged check above (HEAD, the default or an integration branch) lets the worktree go; the branch needs a holder
    why, failed = delete_branch_in_main(root, it["branch"], sprint=sprint_holder(root))
    if not why:
        msgs.append(f"deleted branch {it['branch']}")
        return True, [f"worktree: reaped {name} ({'; '.join(msgs)})"]
    if failed or not msgs:          # something could not be done, or nothing was: a refusal
        done = [f"worktree: {name}: {'; '.join(msgs)}"] if msgs else []
        return False, done + [f"worktree: {name} branch NOT deleted: {why}"]
    msgs.append(f"kept branch {it['branch']}: {why}")
    return True, [f"worktree: reaped {name} ({'; '.join(msgs)})"]


def cmd_reap(root, home, target, merged_all):
    if toplevel(root) is None:
        print(f"worktree: {posix(root)} is not a git repository", file=sys.stderr)
        return 2
    sprint = sprint_of(root)
    if is_linked(root) and not sprint:
        print(f"worktree: {posix(root)} is a linked worktree -> reap from the main checkout, "
              f"whose HEAD is what the branch is merged into", file=sys.stderr)
        return 1
    if target and SPRINT_BRANCH_RE.fullmatch(target):
        print(f"worktree: {target} NOT reaped: it is a sprint's worktree and branch. The sprint driver removes them, and only "
              f"when the branch is in the main branch and the worktree is clean. For one the driver left: `worktree.py sprints "
              f"{SPRINT_BRANCH_RE.fullmatch(target).group(1)}`", file=sys.stderr)
        return 1
    try:
        load_layout(home)
    except LayoutError as e:
        print(f"worktree: {e}", file=sys.stderr)
        return 1
    inv = inventory(root, home)
    if inv is None:
        print("worktree: git could not be read", file=sys.stderr)
        return 2
    current = inv["branch"]
    scope = worker_root(root) if sprint else None      # a sprint's session reaps only its own workers
    if scope is not None:
        inv["items"] = [i for i in inv["items"] if i["path"] and _under(i["path"], scope) is not None]
    by_order = bool(target) and re.fullmatch(r"\d{3}", target) is not None
    if merged_all:
        todo = [i for i in inv["items"] if i["class"] == "reapable"]
        if not todo:
            print("worktree: nothing to reap")
            return 0
    else:
        wanted = f"wo-{target}" if by_order else target
        if by_order:      # an order number reaps the order's own worktree and every slice's
            todo = [i for i in inv["items"] if i["kind"] == "wo" and i["nnn"] == target]
        else:
            todo = [i for i in inv["items"] if wanted in (i["branch"], i["name"]) and i["kind"] != "other"]
        if not todo:
            print(f"worktree: no worktree or branch named {wanted} to reap" +
                  (f" under {posix(scope)}" if scope is not None else ""), file=sys.stderr)
            return 1
    status = 0
    for it in todo:
        ok, msgs = _reap_one(root, it, current, home, by_order)
        for m in msgs:
            print(m, file=None if ok else sys.stderr)
        status = status or (0 if ok else 1)
    return status


# ----------------------------------------------------------------- sprint trees: list, preview, remove by name
REMOVING = ".removing"
SPRINT_NAMED_RE = re.compile(r"^([a-z0-9-]{1,32})@([0-9a-f]{16})$")        # `<id>@<code>`, as a preview prints it
HASH_RE = re.compile(rb"[0-9a-f]{40}(?:[0-9a-f]{24})?")
TREE_SETTINGS = ("-c", "core.longpaths=true", "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false",
                 "-c", "core.checkStat=default", "-c", "core.trustctime=true")
GIT_LOCATION_ENV = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_NAMESPACE")
# What the git admin folder of a finished, idle linked worktree holds. Any other entry keeps the tree: state that status does not
# show (a stopped operation, its autostash) lives there, and a list of what is dangerous is never complete.
ADMIN_FILES = ("HEAD", "commondir", "gitdir", "index", "ORIG_HEAD", "FETCH_HEAD", "REBASE_HEAD", "AUTO_MERGE", "COMMIT_EDITMSG")
ADMIN_EMPTY_FILES = ("MERGE_RR",)                  # rerere's record of unresolved conflicts: harmless only when empty
ADMIN_BARE_FOLDERS = ("refs", "NOTES_MERGE_WORKTREE", "fsmonitor--daemon")     # harmless while they hold folders and no file
ADMIN_FOLDERS = ("logs",) + ADMIN_BARE_FOLDERS                                  # and reftable/, in a reftable repository
ROOT_REFS = ("HEAD", "ORIG_HEAD", "REBASE_HEAD", "AUTO_MERGE")                  # the same list, where a state is a ref and no file
OWN_REFS = ("refs/worktree/", "refs/bisect/", "refs/rewritten/")               # a tree's own refs go with its record
REFTABLE_STUB = b"this repository uses the reftable format\n"                   # refs/heads of a reftable repository
IDENT_NAME = "ident (git's own $Id$ keyword)"      # a clean conversion with no driver; a filter's name has no space


def _read_git(root, *argv, ok=(0,), stdin=None):
    """stdout of a git reading; any other exit, or none, raises (the reading could not be taken, so the tree stays)."""
    rc, out, err = git(root, *argv, timeout=REMOVE_TIMEOUT, stdin=stdin)
    if rc not in ok:
        raise OSError("git did not answer" if rc is None else f"git failed: {' '.join((err or '').split())[:200]}")
    return out


def _tree_git(snap, *argv, ok=(0,), stdin=None):
    """A reading of the sprint tree through its admin folder and wherever its folder is now, with the settings that hide files off."""
    return _read_git(snap["place"], "--no-optional-locks", "--git-dir", snap["admin"], "--work-tree", snap["place"], *TREE_SETTINGS,
                     *argv, ok=ok, stdin=stdin)


def _walk_tree(top):
    """Everything in the folder `top` but its root `.git`, no link followed -> (records, repos). A record is [relative path,
    "d" | "f" | "l" | "o", size, mtime_ns, link target]; `repos` names each `.git` below the root and each folder shaped like a
    bare repository (HEAD, objects/, refs/). Raises OSError on anything that cannot be listed or read."""
    base = _ext(top, True)
    records, repos, stack = [], [], [()]
    while stack:
        parts = stack.pop()
        cur = os.path.join(base, *parts) if parts else base
        with os.scandir(cur) as entries:
            names = [e.name for e in entries]
        shape = {}
        for name in names:
            if not parts and name == ".git":
                continue
            full = os.path.join(cur, name)
            st = os.lstat(full)          # not the listing's own record of it, which NTFS brings up to date late
            kind, target = "o", ""
            if _link_kind(full):
                kind, target = "l", os.readlink(full)
            elif stat.S_ISDIR(st.st_mode):
                kind = "d"
                stack.append(parts + (name,))
            elif stat.S_ISREG(st.st_mode):
                kind = "f"
            rel = "/".join(parts + (name,))
            if name.lower() == ".git":
                repos.append(rel)
            shape[name.lower()] = kind
            records.append([rel, kind, st.st_size, st.st_mtime_ns, target])
        if (shape.get("head"), shape.get("objects"), shape.get("refs")) == ("f", "d", "d"):
            repos.append("/".join(parts) or ".")
    return sorted(records), sorted(repos)


def _sprint_identity(root, home, sid, at, snap):
    """The one worktree of sprint `sid`: its branch, the driver's folder, not a link, not locked, not this process's folder, and a
    `.git` file, record and HEAD that agree. -> the reasons; `snap` gets "path" (the record's), "place" (where the folder is now:
    `at`, else the path), "entries" and, when the tree can be read, "admin"."""
    branch = f"sprint-{sid}"
    entries = _entries(root)
    if not entries:
        return ["git could not list the worktrees"]
    mine = [e for e in entries if e["branch"] == branch]
    if len(mine) != 1 or mine[0] is entries[0]:
        said = (f"{len(mine)} worktrees have branch {branch} checked out" if len(mine) > 1 else
                f"branch {branch} is checked out in the main checkout" if mine else f"no worktree has branch {branch} checked out")
        return [said + "".join(f". {e['path']} is on {e['branch'] or 'a detached HEAD'}" for e in entries[1:]
                               if e["branch"] != branch and _is_sprint_entry(e) and sprint_entry_id(e) == sid)]
    entry = mine[0]
    path = os.path.normpath(entry["path"])
    place = at or path
    snap.update(path=path, place=place, entries=entries)
    want = layout_root(root, load_layout(home)) / branch
    if not _same(path, want):
        return [f"it is at {posix(path)}, not at the driver's folder {posix(want)}"]
    if _link_kind(_ext(want)) or _link_kind(_ext(path)):
        return [f"{posix(path)} is a link or junction, not a folder"]
    if not os.path.isdir(_ext(place)):
        if os.path.lexists(_ext(path + REMOVING)):
            return [f"its folder is gone: a removal stopped part-way and what is left is at {posix(path + REMOVING)}. Nothing "
                    f"finishes it (rename it back, or delete it by hand)"]
        return [f"its folder is gone: `git worktree remove {posix(path)}` drops the record"]
    reasons = []
    if at and _status(_ext(path)) is not None:
        reasons.append(f"something new is at {posix(path)}")
    if entry["locked"]:
        reasons.append("it is locked" + (f" ({entry['lock_reason']})" if entry["lock_reason"] else ""))
    if _inside(os.getcwd(), place) or _inside(os.getcwd(), path):
        reasons.append("this process's working folder is inside it")
    dot = _ext(os.path.join(place, ".git"))
    line = ""
    if stat.S_ISREG(os.lstat(dot).st_mode) and not _link_kind(dot):
        with open(dot, encoding="utf-8") as fh:
            line = fh.readline().strip()
    if line.startswith("gitdir:"):
        admin = os.path.normpath(os.path.join(path, line[7:].strip()))
        back = Path(admin, "gitdir").read_text(encoding="utf-8").strip()
        common = _common_dir(root)
        if common and _same(Path(admin).parent, Path(common) / "worktrees") \
                and _same(os.path.join(admin, back), os.path.join(path, ".git")):
            snap["admin"] = admin
            if _tree_git(snap, "symbolic-ref", "-q", "HEAD").strip() != f"refs/heads/{branch}":
                reasons.append(f"its HEAD is not {branch}")
            return reasons
    return reasons + [f"{posix(place)}/.git and git's record of the worktree do not agree"]


def _sprint_tip(root, home, sid, snap):
    snap["tip"] = _read_git(root, "rev-parse", "--verify", f"refs/heads/sprint-{sid}^{{commit}}").strip()
    return []


def _sprint_walk(root, home, sid, snap):
    snap["walk"], snap["repos"] = _walk_tree(snap["place"])
    return []


def _sprint_claims(root, home, sid, snap):
    """No live sprint of this id. The claims folders of this home, of every standard home of the main checkout and of
    GITOS_SPRINT_HOME; only a folder that does not exist counts as no claims."""
    homes = [Path(home)] + [Path(root) / rel for rel in HOMES]
    if os.environ.get("GITOS_SPRINT_HOME"):
        homes.append(Path(os.environ["GITOS_SPRINT_HOME"]))
    reasons, seen = [], set()
    for folder in (h / "sprint" / "claims" for h in homes):
        key = os.path.normcase(os.path.realpath(folder))
        if key in seen:
            continue
        seen.add(key)
        try:
            with os.scandir(_ext(folder)) as entries:
                names = sorted(e.name for e in entries)
        except FileNotFoundError:
            continue
        except OSError as e:
            reasons.append(f"the claims folder {posix(folder)} cannot be listed ({e.strerror or e}), so a live sprint is not ruled out")
            continue
        for name in (n for n in names if fnmatch.fnmatch(n, "WO-*.json")):
            try:
                rec = _cr().load_json(folder / name)
                if not isinstance(rec, dict) or not isinstance(rec.get("sprint"), str) or isinstance(rec.get("pid"), bool) \
                        or not isinstance(rec.get("pid"), int):
                    raise ValueError("not a claim")
            except (OSError, ValueError):
                reasons.append(f"the claim {posix(folder / name)} cannot be read, so it may be this sprint's")
                continue
            if rec["sprint"] == sid and _live(rec):
                reasons.append(f"sprint {sid} is running (pid {rec['pid']}, claim {name})")
    return reasons


def _sprint_landed(root, home, sid, snap):
    main, at, why, _ = main_commit(root)
    if why:
        return [why]
    rc, _, _ = git(root, "--no-replace-objects", "merge-base", "--is-ancestor", snap["tip"], at)
    if rc == 0:
        return []
    if rc == 1:
        return [f"`{main}` does not hold branch sprint-{sid} (at {snap['tip'][:12]}): its commits have not landed"]
    return [f"git could not compare sprint-{sid} with `{main}`"]


def _sprint_logs(root, home, sid, snap):
    """No commit is held only by the tree's HEAD log or the branch's reflog (nor by a ref of the tree's own, which goes with its
    record). Read through git and from the log files, old and new value of each entry. An absent or empty log holds nothing."""
    found = set()
    for ref in ("HEAD", f"refs/heads/sprint-{sid}"):
        found.update(_tree_git(snap, "reflog", "show", "--format=%H", ref).split())
    found.update(_tree_git(snap, "for-each-ref", "--format=%(objectname)", "refs/worktree", "refs/bisect", "refs/rewritten").split())
    common = _common_dir(root)
    if not common:
        return ["git could not say where the reflogs are"]
    for log in (Path(snap["admin"], "logs", "HEAD"), Path(common, "logs", "refs", "heads", f"sprint-{sid}")):
        if _status(_ext(log)) is None:
            continue
        with open(_ext(log), "rb") as fh:
            for line in fh:
                found.update(w.decode("ascii") for w in line.split()[:2] if HASH_RE.fullmatch(w) and w.strip(b"0"))
    todo, lost = sorted(found), []
    for i in range(0, len(todo), 400):
        out = _read_git(root, "--no-replace-objects", "rev-list", "--ignore-missing", *todo[i:i + 400], "--not", "--branches", "--tags")
        lost += [h for h in out.split() if h not in lost]
    if not lost:
        return []
    return [f"{len(lost)} commit(s) are held only by its reflogs and would be lost -> save them with the lines below, then "
            f"preview again"] + [f"git branch rescue/{sid}-{h[:10]} {h}" for h in lost]


def _some(names):
    return ", ".join(names[:8]) + (f" and {len(names) - 8} more" if len(names) > 8 else "")


def _sprint_clean(root, home, sid, snap):
    reasons = []
    changed = [x for x in _tree_git(snap, "status", "--porcelain", "-z", "--untracked-files=all",
                                    "--ignore-submodules=none").split("\0") if x]
    if changed:
        reasons.append(f"it has {len(changed)} changed or untracked file(s): {_some(changed)}")
    hidden = [x[2:] for x in _tree_git(snap, "ls-files", "-v", "-z").split("\0") if x and (x[0].islower() or x[0] == "S")]
    if hidden:
        reasons.append(f"git is told not to look at {len(hidden)} file(s) (assume-unchanged or skip-worktree): {_some(hidden)}")
    return reasons


def _harmless(admin, rel, kind, size, reftable):
    """Whether the entry `rel` of a tree's git admin folder (`kind` and `size` as `_walk_tree` records them) is one a finished,
    idle worktree has."""
    if rel.endswith(".lock") or kind not in ("d", "f"):            # a git process may be running, or a link
        return False
    top, _, rest = rel.partition("/")
    if not rest:
        if kind == "d":
            return top in ADMIN_FOLDERS or (reftable and top == "reftable")
        return top in ADMIN_FILES or (top in ADMIN_EMPTY_FILES and not size)
    if top == "logs":
        return True
    if reftable and top == "reftable":
        return kind == "f" and (rest == "tables.list" or rest.endswith(".ref"))
    if reftable and rel == "refs/heads" and kind == "f":
        with open(_ext(os.path.join(admin, "refs", "heads")), "rb") as fh:
            return fh.read(len(REFTABLE_STUB) + 1) == REFTABLE_STUB
    return kind == "d" and top in ADMIN_BARE_FOLDERS


def _sprint_admin(root, home, sid, snap):
    """The tree's git admin folder, which goes with its record, holds only what a finished, idle worktree has; status can be clean
    while a stopped operation or its autostash is there. Where refs are not files, git is asked for the tree's root refs and own
    refs. A folder that cannot be read, or refs git cannot list, raise."""
    admin = snap["admin"]
    reftable = _read_git(root, "config", "--get", "extensions.refstorage", ok=(0, 1)).strip() not in ("", "files")
    found = [".git"] if _status(_ext(os.path.join(admin, ".git"))) is not None else []      # the walk leaves a root .git out
    for rel, kind, size, _, _ in _walk_tree(admin)[0]:
        if not _harmless(admin, rel, kind, size, reftable):
            top = rel.partition("/")[0]
            name = rel if top in ADMIN_FOLDERS or top == "reftable" else top
            if name not in found:
                found.append(name)
    if reftable:
        for name in _tree_git(snap, "for-each-ref", "--include-root-refs", "--format=%(refname)").split():
            if name.startswith(OWN_REFS) or not (name.startswith("refs/") or name in ROOT_REFS):
                found.append(name)
    if not found:
        return []
    return [f"its git admin folder is deleted with the tree. That folder holds what a finished tree does not leave there: {_some(found)} "
            f"-> finish or abort what left it, or look at it in {posix(admin)}"]


def _index(snap):
    """The tree's index, read once per reading: [(mode, object, stage, path), ...]."""
    if "index" not in snap:
        rows = []
        for entry in _tree_git(snap, "ls-files", "-s", "-z").split("\0"):
            if entry:
                meta, rel = entry.split("\t", 1)
                mode, sha, stage = meta.split()
                rows.append((mode, sha, stage, rel))
        snap["index"] = rows
    return snap["index"]


def _blob_hash(sha, size):
    """A hash begun as git names a blob of `size` bytes, of the kind that made `sha`."""
    h = hashlib.sha1() if len(sha) == 40 else hashlib.sha256()
    h.update(b"blob %d\0" % size)
    return h


def _holds_bytes(path, sha):
    """Whether the blob `sha` is the file at `path` byte for byte."""
    with open(_ext(path), "rb") as fh:
        h = _blob_hash(sha, os.fstat(fh.fileno()).st_size)
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest() == sha


def _holds_link(path, sha):
    """Whether the blob `sha` is the target of the link at `path`, in the form read here or with git's slashes."""
    target = _plain(os.readlink(path))
    for text in (target, target.replace(BS, "/")):
        data = os.fsencode(text)
        h = _blob_hash(sha, len(data))
        h.update(data)
        if h.hexdigest() == sha:
            return True
    return False


def _stdin_path(rel):
    """One line of `hash-object --stdin-paths`: a name git would misread as it stands is C-quoted, which git unquotes."""
    if not (rel.startswith('"') or "\n" in rel or "\r" in rel):
        return rel
    return '"' + rel.replace(BS, BS * 2).replace('"', BS + '"').replace("\n", BS + "n").replace("\r", BS + "r") + '"'


def _sprint_content(root, home, sid, snap):
    """Every tracked file holds what git holds, by content and never by the stat cache: the index's object against the file hashed the
    way git would store it (`hash-object --stdin-paths`, so its attributes and filters apply). A file the index holds byte for byte as
    it is counts too (committed before an end-of-line setting or a filter that would now convert it)."""
    differ, files = [], []
    for mode, sha, stage, rel in _index(snap):
        full = os.path.join(snap["place"], *rel.split("/"))
        st = _status(_ext(full))
        if mode == "160000":
            differ.append(f"{_shown(rel)} (a submodule)")
        elif st is None:
            differ.append(f"{_shown(rel)} (missing)")
        elif stage != "0":
            differ.append(f"{_shown(rel)} (unmerged)")
        elif _link_kind(_ext(full)):
            if mode != "120000" or not _holds_link(_ext(full), sha):
                differ.append(f"{_shown(rel)} (a link)")
        elif not stat.S_ISREG(st.st_mode):
            differ.append(f"{_shown(rel)} (not a file)")
        elif mode == "120000":                    # git checked the link out as a plain file that holds its target
            if not _holds_bytes(full, sha):
                differ.append(_shown(rel))
        else:
            files.append((rel, sha, full))
    if files:
        got = _tree_git(snap, "hash-object", "--stdin-paths", stdin="".join(_stdin_path(rel) + "\n" for rel, _, _ in files)).split()
        if len(got) != len(files):
            raise OSError(f"git hashed {len(got)} of {len(files)} tracked files")
        differ += [_shown(rel) for (rel, sha, full), now in zip(files, got) if now != sha and not _holds_bytes(full, sha)]
    if not differ:
        return []
    return [f"{len(differ)} tracked file(s) do not hold what git holds (read by content, whatever status says): {_some(differ)}"]


def _sprint_filters(root, home, sid, snap):
    """The tracked files that pass through a clean filter, by filter, git's own `ident` among them: the tree can hold more of them
    than git stores. Not a reason to keep; the preview shows them and the code covers them."""
    rels = [rel for _, _, _, rel in _index(snap)]
    out = _tree_git(snap, "check-attr", "--stdin", "-z", "filter", "ident", stdin="".join(r + "\0" for r in rels)) if rels else ""
    parts = out.split("\0")[:-1]
    if len(parts) != 6 * len(rels):
        raise OSError(f"git gave attributes for {len(parts) // 6} of {len(rels)} tracked files")
    found: dict = {}
    for rel, attr, value in zip(parts[0::3], parts[1::3], parts[2::3]):
        if attr == "ident" and value == "set":
            found.setdefault(IDENT_NAME, []).append(rel)
        elif attr == "filter" and value not in ("unspecified", "unset", "set"):
            found.setdefault(value, []).append(rel)
    snap["filters"] = sorted((name, sorted(set(files))) for name, files in found.items())
    return []


def _sprint_alone(root, home, sid, snap):
    """Nothing in it is another repository's or worktree's."""
    reasons = [f"another worktree lies under it: {e['path']}" for e in snap["entries"]
               if _under(e["path"], snap["path"]) not in (None, ".")]
    if snap.get("repos"):
        reasons.append(f"another git repository is inside it: {_some(snap['repos'])}")
    if _status(_ext(os.path.join(snap["admin"], "modules"))) is not None:
        reasons.append("its git admin folder holds submodule stores (modules/)")
    links = [rel for mode, _, _, rel in _index(snap) if mode == "160000"]
    if links:
        reasons.append(f"it tracks a submodule or nested repository (gitlink): {_some(links)}")
    return reasons


def _sprint_folders(root, home, sid, snap):
    """The declared folders that will be copied: the main home's `archive`, the tree's own home's, and the tree's own
    `worktree-archive/` (what reaps run inside the sprint set aside)."""
    declared = load_layout(home)["archive"]
    rel = _under(home, root)
    if rel not in (None, "."):
        declared = declared + load_layout(Path(snap["place"], rel))["archive"] + [f"{rel}/{ARCHIVE_DIR}"]
    folders, why = _archive(root, home, {"path": snap["place"], "name": f"sprint-{sid}"}, folders=list(dict.fromkeys(declared)),
                            check=True)
    if why:
        return [why]
    snap["folders"] = folders
    return []


# in this order: the walk is taken before the status reading, so a change between them shows in the next walk
SPRINT_READINGS = (("the branch's tip", _sprint_tip), ("a file or folder in it", _sprint_walk), ("the claims", _sprint_claims),
                   ("the main branch", _sprint_landed), ("its reflogs", _sprint_logs), ("its status", _sprint_clean),
                   ("its git admin folder", _sprint_admin), ("the content of a tracked file", _sprint_content),
                   ("what lies inside it", _sprint_alone), ("the declared folders", _sprint_folders),
                   ("its clean filters", _sprint_filters))


def _sprint_readings(root, home, sid, at=None):
    """EVERY CONDITION of removing sprint `sid`'s tree, read now, for the list, the preview and both checks of a removal. `root`: the
    main checkout; `at`: where the folder is now when it is not where its record says. -> (the reasons to keep it, what was read).
    A reading that fails is a reason."""
    snap = {"sid": sid}
    try:
        reasons = _sprint_identity(root, home, sid, at, snap)
    except Exception as e:
        return [f"the worktree could not be read ({e})"], snap
    if "admin" not in snap:
        return reasons or ["the worktree could not be read"], snap
    for what, read in SPRINT_READINGS:
        try:
            reasons += read(root, home, sid, snap)
        except Exception as e:
            reasons.append(f"{what} could not be read ({e})")
    return reasons, snap


def _sprint_code(snap):
    """The code of a preview: the tree's id and place, the branch's tip, the folders that will be copied, the whole walk and the files
    that pass through a clean filter."""
    what = [snap["sid"], posix(snap["path"]), snap["tip"], snap["folders"], snap["walk"], snap["filters"]]
    return hashlib.sha256(json.dumps(what).encode("ascii")).hexdigest()[:16]


def _shown(name):
    return name if name.isprintable() else ascii(name)


def _sprint_files(snap):
    """The preview's lines for what git does not track: every such file and link by name; a folder git ignores whole is one line."""
    tracked = {rel for _, _, _, rel in _index(snap)}
    held = {t.rsplit("/", i)[0] for t in tracked for i in range(1, t.count("/") + 1)}
    dirs = [r[0] for r in snap["walk"] if r[1] == "d"]
    ignored = set()
    if dirs:        # asked without a trailing slash, git names the folder that is ignored, not one that only holds ignored files
        ignored = set(_tree_git(snap, "check-ignore", "--stdin", "-z", ok=(0, 1), stdin="".join(d + "\0" for d in dirs)).split("\0"))
    whole: dict = {}

    def above(rel):      # the collapsed folder `rel` lies in, or None
        parts = rel.split("/")
        return next((w for w in ("/".join(parts[:i]) for i in range(1, len(parts))) if w in whole), None)

    for d in sorted(dirs, key=len):
        if d in ignored and d not in held and above(d) is None:
            whole[d] = []
    lines = []
    for rel, kind, size, mtime, target in snap["walk"]:
        top = above(rel)
        if kind == "d":
            continue
        if top is not None:
            whole[top].append((size, mtime))
        elif rel not in tracked:
            what = f"link to {_shown(target)}" if kind == "l" else _size_text(size)
            lines.append(f"    {_shown(rel)}  ({what})")
    for d, files in sorted(whole.items()):
        newest = f", newest change {datetime.fromtimestamp(max(m for _, m in files) / 1e9):%Y-%m-%d %H:%M}" if files else ""
        lines.append(f"    ignored folder {_shown(d)}/  ({len(files)} file(s), {_size_text(sum(s for s, _ in files))}{newest})")
    return lines


def _filter_lines(filters):
    """The preview's block for clean filters: each filter's name, its file count and the first twenty names."""
    lines = []
    for name, files in filters:
        more = f" and {len(files) - 20} more" if len(files) > 20 else ""
        lines.append(f"    {_shown(name)}  ({len(files)} file(s)): {', '.join(map(_shown, files[:20]))}{more}")
    return ["  tracked files that pass through a clean filter (the tree can hold more of them than git stores, deleted with it):"] \
        + (lines or ["    none"])


def _sprint_preview(root, home, sid, refused=""):
    """-> (it may be removed, the lines). READ-ONLY. `refused`: why this process may remove no sprint tree (`_remove_refused`)."""
    reasons, snap = _sprint_readings(root, home, sid)
    if refused:
        reasons.append(f"a removal from here would be refused: {refused}")
    lines = [f"sprint {sid}"]
    if "path" in snap:
        lines += [f"  folder  {posix(snap['path'])}", f"  branch  sprint-{sid} at {snap.get('tip', 'an unread tip')}"]
    if "walk" in snap:
        try:
            files = _sprint_files(snap)
            lines += ["  files and links git does not track (all are deleted with the tree):"] + (files or ["    none"])
        except Exception as e:
            reasons.append(f"the files git does not track could not be listed ({e})")
    if "filters" in snap:
        lines += _filter_lines(snap["filters"])
    if "folders" in snap:
        lines.append(f"  copied first to {posix(Path(home) / ARCHIVE_DIR)}/sprint-{sid} (-2, -3, ... if that is taken): "
                     f"{', '.join(snap['folders']) or 'nothing'}")
    if reasons:
        return False, lines + ["  KEPT, so there is no code:"] + [f"    - {r}" for r in reasons]
    code = _sprint_code(snap)
    return True, lines + [f"  code    {code}",
                          f"  to remove it, once its owner has seen the lines above: worktree.py sprints remove {sid}@{code}"]


def _sprint_list(root, home):
    """Every sprint tree with "looks finished" or each reason it is kept, and what a stopped removal left. READ-ONLY."""
    entries = _entries(root)
    if entries is None:
        print("worktree: git could not list the worktrees", file=sys.stderr)
        return 2
    named, blind = {}, []
    for e in entries[1:]:
        if _is_sprint_entry(e):
            sid = sprint_entry_id(e)
            if sid:
                named.setdefault(sid, e["path"])
            else:
                blind.append(e["path"])
    lines, finished = [f"sprint trees of {posix(root)}:"], 0
    for sid in sorted(named):
        reasons, snap = _sprint_readings(root, home, sid)
        where = posix(snap.get("path", named[sid]))
        if reasons:
            lines += [f"  {sid}  {where}  kept:"] + [f"    - {r}" for r in reasons]
        else:
            finished += 1
            lines.append(f"  {sid}  {where}  looks finished -> `worktree.py sprints {sid}` shows what it holds")
    lines += [f"  (no id)  {posix(p)}  kept: {SPRINT_UNREAD}" for p in blind]
    base = layout_root(root, load_layout(home))
    try:
        left = sorted(n for n in os.listdir(base) if re.fullmatch(rf"sprint-[a-z0-9-]{{1,32}}{re.escape(REMOVING)}", n))
    except FileNotFoundError:
        left = []
    except OSError as e:
        left = []
        lines.append(f"  {posix(base)} cannot be listed ({e.strerror or e}), so what a stopped removal left there is not shown")
    lines += [f"  left by a removal that stopped: {posix(base / n)} (nothing finishes it: look at it, then rename it back or delete "
              f"it by hand)" for n in left]
    lines.append(f"{len(named) + len(blind)} sprint tree(s), {finished} look finished")
    print("\n".join(lines))
    return 0


def _rename_back(moved, path):
    """-> what to say after a removal gave up: "" when the folder was never renamed."""
    try:
        if not os.path.lexists(_ext(moved)):
            return ""
        if os.path.lexists(_ext(path)):
            raise OSError(f"something is at {posix(path)}")
        os.rename(_ext(moved), _ext(path))
    except OSError as e:
        return (f"the folder could NOT be renamed back ({e}): it is at {posix(moved)}, git's record says {posix(path)}. Nothing more "
                f"is done")
    return "renamed back, nothing deleted"


def _remove_sprint(root, home, sid, code):
    """THE CHECK-AND-REMOVE of one sprint tree its owner named -> (done, lines). Every reading; the code equal to the preview's; the
    declared folders copied; the folder renamed (Windows refuses while a process is in it); every reading and the code again on
    the renamed folder, else it goes back under its name; then the delete, the record, and the branch when `main` holds it."""
    def kept(*why):
        return False, [f"worktree: sprint {sid} KEPT: {w}" for w in why if w]

    reasons, snap = _sprint_readings(root, home, sid)
    if reasons:
        return kept(*reasons)
    if _sprint_code(snap) != code:
        return kept("the code is not that of what is there now (something changed since the preview) -> preview it again")
    path, moved = snap["path"], snap["path"] + REMOVING
    copied, bad = _archive(root, home, {"path": path, "name": f"sprint-{sid}"}, folders=snap["folders"])
    if bad:
        return kept(bad)
    if os.path.lexists(_ext(moved)):
        return kept(f"{posix(moved)} is already there")
    go, back = False, ""
    try:
        try:
            os.rename(_ext(path), _ext(moved))
        except OSError as e:
            return kept(f"its folder could not be renamed, so something is using it ({e})")
        again, now = _sprint_readings(root, home, sid, at=moved)
        if not again and _sprint_code(now) != code:
            again = ["something in it changed while it was being removed"]
        go = not again
    finally:                                # an error or Ctrl-C too
        if not go:
            back = _rename_back(moved, path)
            if sys.exc_info()[0] is not None:
                print(f"worktree: sprint {sid} KEPT: the removal was stopped ({back or 'nothing was changed'})", file=sys.stderr)
    if not go:
        return kept(*again, back)
    try:
        left = _remove_tree(moved)
    except BaseException:
        print(f"worktree: sprint {sid}: stopped while deleting: what is left is at {posix(moved)}. Nothing finishes it",
              file=sys.stderr)
        raise
    if left:
        return False, [f"worktree: sprint {sid}: NOT fully removed ({left}): what is left is at {posix(moved)}. Nothing finishes it -> "
                       f"delete it by hand, then `git worktree remove {posix(path)}`"]
    msgs = ([copied] if copied else []) + [f"removed {posix(path)}"]
    if not _drop_record(root, path):
        listed = _entries(root)
        if listed is not None and not any(_same(e["path"], path) for e in listed):     # half dropped: `remove` no longer knows it
            msgs.append("git no longer lists the tree but kept part of its record. That is harmless -> `git worktree prune` clears it "
                        "(it also drops the record of any other worktree whose folder is missing)")
        else:
            msgs.append(f"git did not drop its record -> `git worktree remove {posix(path)}`")
    why, failed = delete_branch_in_main(root, f"sprint-{sid}")
    msgs.append(f"kept branch sprint-{sid}: {why}" if why else f"deleted branch sprint-{sid}")
    said, stuck = _drop_empty_workers(path)
    msgs += [said] if said else []
    return not failed, [f"worktree: sprint {sid}: {'; '.join(msgs)}"] + ([f"worktree: sprint {sid}: {stuck}"] if stuck else [])


def _drop_empty_workers(path):
    """Remove the sprint's `<path>.worktrees` folder when, and only when, it is empty (`rmdir`, never a tree delete).
    -> (what was removed, why an attempt failed); both "" when there is no such folder or it holds something."""
    folder = path + ".worktrees"
    try:
        if _link_kind(_ext(folder)):
            return "", ""
        with os.scandir(_ext(folder)) as entries:
            if any(True for _ in entries):
                return "", ""
        os.rmdir(_ext(folder))
    except (FileNotFoundError, NotADirectoryError):
        return "", ""
    except OSError as e:
        return "", f"the empty folder {posix(folder)} was left ({e.strerror or e})"
    return f"removed the empty folder {posix(folder)}", ""


def _remove_refused(root, main, home):
    """Why this process may remove no sprint tree, "" when it may: the main checkout, its own home, no sprint's session."""
    marks = [k for k in ("GITOS_SPRINT_ID", "GITOS_SPRINT") if os.environ.get(k)]     # the exclusive sprint sets no id
    if marks:
        return f"{marks[0]} is set: a sprint's session removes no sprint tree"
    moved = [k for k in GIT_LOCATION_ENV if os.environ.get(k)]
    if moved:
        return f"{', '.join(moved)} is set, so git would not read the repository this folder is in"
    rc, out, _ = git(root, "rev-parse", "--absolute-git-dir", "--git-common-dir")
    lines = out.splitlines()
    if rc != 0 or len(lines) != 2:
        return "git could not say whether this is the main checkout"
    if not _same(lines[0], os.path.join(str(root), lines[1])) or not _same(root, main):
        return f"run it from the main checkout ({posix(main)})"
    if not Path(home).is_dir() or _under(home, main) is None:
        return f"{posix(home)} is not a home inside the main checkout, so its claims and worktrees.json would not be read"
    return ""


def cmd_sprints(root, home, args):
    main = main_checkout(root) if toplevel(root) is not None else None
    if main is None:
        print(f"worktree: {posix(root)} is not a git repository", file=sys.stderr)
        return 2
    main = main.resolve()
    remove = args[:1] == ["remove"]
    named = [SPRINT_NAMED_RE.fullmatch(a) for a in args[1:]] if remove else []
    if (remove and not (named and all(named))) or (not remove and not all(SPRINT_ID_RE.fullmatch(a) for a in args)):
        print("worktree: `sprints` lists. `sprints <id>...` previews. `sprints remove <id>@<code>...` removes what a preview "
              "printed the code of (every id named: there is no `all` and no force)", file=sys.stderr)
        return 2
    refused = _remove_refused(root, main, home) if args else ""      # read for a preview too: no code where removal always refuses
    if remove:
        if refused:
            print(f"worktree: sprints remove refused: {refused}", file=sys.stderr)
            return 1
    elif not _same(main, root):                  # asked from a linked worktree: the main checkout's home answers
        rel = _under(home, root)
        home = main / rel if rel is not None else home
    try:
        load_layout(home)
        if not args:
            return _sprint_list(main, home)
    except LayoutError as e:
        print(f"worktree: {e}", file=sys.stderr)
        return 1
    status = 0
    for i, arg in enumerate(args[1:] if remove else args):
        ok, lines = _remove_sprint(main, home, *named[i].groups()) if remove else _sprint_preview(main, home, arg, refused)
        print("\n".join(lines), file=sys.stderr if remove and not ok else None)
        status = status or (0 if ok else 1)
    return status


# ------------------------------------------------------------------------------- the merge lock
def lock_path(mhome):
    return Path(mhome) / "sprint" / LOCK_FILE


def _utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _exe_base(name):
    return os.path.basename(str(name or "").replace("\\", "/")).lower()


def is_session(name, cmdline=""):
    """Whether a process with this executable name (and command line, when it could be read) is the Claude Code session."""
    base = _exe_base(name)
    if base in SESSION_EXE_NAMES:
        return True
    cl = str(cmdline or "").replace("\\", "/").lower()
    return base in SESSION_NODE_NAMES and any(m in cl for m in SESSION_CMDLINE_MARKS)


def _win_process_table():
    """{pid: (parent pid, executable name)} of every process now (a Toolhelp32 snapshot)."""
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD), ("szExeFile", wintypes.WCHAR * 260)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    k32.Process32FirstW.restype = wintypes.BOOL
    k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    k32.Process32NextW.restype = wintypes.BOOL
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.restype = wintypes.BOOL
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)               # TH32CS_SNAPPROCESS
    if snap in (None, 0, ctypes.c_void_p(-1).value):
        return {}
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


def _posix_parent_of(pid):
    """-> (parent pid, executable name) from `/proc/<pid>/stat` (the parent is field 4), else `ps`; (None, "") when unknown."""
    try:
        raw = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
        head, _, tail = raw.rpartition(")")
        return int(tail.split()[1]), head.partition("(")[2]
    except (OSError, ValueError, IndexError):
        pass
    try:
        out = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True, timeout=10).stdout
        ppid, _, comm = out.strip().partition(" ")
        return int(ppid), comm.strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        return None, ""


def _posix_cmdline_of(pid):
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
    except OSError:
        pass
    try:
        return subprocess.run(["ps", "-o", "args=", "-p", str(pid)], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def default_parent_of():
    """-> `parent_of(pid) -> (parent pid or None, executable name)` for the processes of this machine now."""
    if sys.platform == "win32":
        table = _win_process_table()
        return lambda pid: table.get(pid, (None, ""))
    return _posix_parent_of


def find_session(parent_of=None, cmdline_of=None, start=None):
    """The pid of the nearest ancestor of process `start` (default: this one) that is the Claude Code session, else None. The walk is
    bounded and stops at pid 0 or 1, an unknown parent, or a cycle. `parent_of` and `cmdline_of` are the seams of a test; the
    command line is only read for a `node`, and not at all on Windows."""
    if parent_of is None:
        parent_of = default_parent_of()
        if cmdline_of is None and sys.platform != "win32":
            cmdline_of = _posix_cmdline_of
    cmdline_of = cmdline_of or (lambda pid: "")
    cur = os.getpid() if start is None else start
    seen = {cur}
    ppid = parent_of(cur)[0]
    for _ in range(SESSION_WALK_STEPS):
        if not isinstance(ppid, int) or isinstance(ppid, bool) or ppid <= 1 or ppid in seen:
            return None
        seen.add(ppid)
        nxt, name = parent_of(ppid)
        if is_session(name, cmdline_of(ppid) if _exe_base(name) in SESSION_NODE_NAMES else ""):
            return ppid
        ppid = nxt
    return None


def holder_identity(pid_arg=None, parent_of=None, cmdline_of=None):
    """-> (holder, pid, pid_known). `holder` is the sprint this process belongs to, else `interactive`. `pid` is the process whose
    life keeps the lock: the sprint's driver (GITOS_SPRINT_PID), else `--pid`, else the nearest ancestor that is the Claude Code
    session; None when there is none (the shell that ran this command is never used: it is gone before the merge is)."""
    sid = env_sprint_id()
    env_pid = os.environ.get("GITOS_SPRINT_PID", "")
    if sid and env_pid.isdigit() and int(env_pid) > 0 and pid_arg is None:
        return sid, int(env_pid), True
    if pid_arg is not None:
        return sid or INTERACTIVE, pid_arg, True
    return sid or INTERACTIVE, find_session(parent_of, cmdline_of), True


def _read_lock(path):
    """-> (record, state): state "free" (no file), "held" (a readable record) or "unreadable" (a file that stays unreadable)."""
    for _ in range(6):
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            return None, "free"
        except OSError:                      # being removed or replaced right now
            time.sleep(0.05)
            continue
        try:
            rec = json.loads(text)
        except ValueError:
            time.sleep(0.05)
            continue
        if isinstance(rec, dict) and isinstance(rec.get("holder"), str) and isinstance(rec.get("pid"), int) \
                and not isinstance(rec.get("pid"), bool):
            return rec, "held"
        time.sleep(0.05)
    return None, "unreadable"


def _create_lock(path, rec):
    """Create the lock file whole, or not at all. -> True when this call created it, False when it is there already.
    A hard link of a finished file is atomic and exclusive; where links are not available the file is created exclusively
    and then written (a reader that meets it empty waits and reads again)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(rec) + "\n").encode("utf-8")
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.write_bytes(data)
    try:
        try:
            os.link(tmp, path)
            return True
        except FileExistsError:
            return False
        except OSError:
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                return False
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            return True
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass


def _remove_lock(path):
    """Remove the lock file; a reader that has it open delays that on Windows, so a refusal is retried for a moment."""
    for i in range(40):
        try:
            Path(path).unlink()
            return True
        except FileNotFoundError:
            return True
        except OSError:
            time.sleep(0.05)
    return False


@contextlib.contextmanager
def _takeover_guard(path, wait=10.0):
    """Hold `<lock>.takeover` (created exclusively) while a dead lock is judged again and replaced, so two processes that both found it
    dead cannot both replace it. A guard older than GUARD_STALE_S belongs to a process that died inside it and is removed. Yields
    False when the guard could not be had within `wait` seconds."""
    g = Path(path).with_name(Path(path).name + ".takeover")
    deadline = time.monotonic() + wait
    got = False
    while not got:
        try:
            os.close(os.open(g, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            got = True
        except FileExistsError:
            try:
                if time.time() - g.stat().st_mtime > GUARD_STALE_S:
                    g.unlink()
                    continue
            except OSError:
                continue
            if time.monotonic() >= deadline:
                break
            time.sleep(0.02)
        except OSError:
            if time.monotonic() >= deadline:
                break
            time.sleep(0.02)
    try:
        yield got
    finally:
        if got:
            try:
                g.unlink()
            except OSError:
                pass


def _who(rec):
    step = f", at {rec['step']}" if rec.get("step") else ""
    return f'"{rec.get("holder")}" (pid {rec.get("pid")}, since {rec.get("since", "?")}{step})'


def _lock_step(mhome, holder, pid, step):
    """Name the `land` step that is running in the lock record this process holds (`status` and the refusals to others show it).
    The record is replaced whole; one that is not this holder's, or cannot be read, is left alone. A failure here never stops a land."""
    path = lock_path(mhome)
    cur, state = _read_lock(path)
    if state != "held" or cur.get("holder") != holder or cur.get("pid") != pid:
        return
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.step")
    try:
        tmp.write_text(json.dumps({**cur, "step": step}) + "\n", encoding="utf-8")
        for _ in range(20):
            try:
                os.replace(tmp, path)
                return
            except OSError:                  # a reader has the file open (Windows)
                time.sleep(0.05)
    except OSError:
        pass
    try:
        tmp.unlink()
    except OSError:
        pass


def lock_acquire(mhome, holder, pid, wait=0.0, say=None):
    """Take the merge lock of the home `mhome`. -> (ok, message, the record written or None). A lock held by a live process is waited on for `wait` seconds;
    a dead one (the process is gone, or its pid now belongs to another process) is taken over and the message says so."""
    path = lock_path(mhome)
    rec = {"holder": holder, "pid": pid, "start": _cr().process_start(pid), "since": _utc_now()}
    deadline = time.monotonic() + max(0.0, wait)
    announced = False
    while True:
        if _create_lock(path, rec):
            return True, f"acquired the merge lock as {holder} (pid {pid})", rec
        cur, state = _read_lock(path)
        if state == "free":
            continue
        if state == "unreadable":
            return False, (f"the merge lock {posix(path)} exists but cannot be read -> if no merge is running, remove it by "
                           f"hand, then retry"), None
        if cur.get("holder") == holder and cur.get("pid") == pid:
            return False, (f"you already hold the merge lock (since {cur.get('since', '?')}): an earlier land or acquire "
                           f"did not release it -> `worktree.py lock release`, then retry"), None
        if _live(cur):
            if time.monotonic() >= deadline:
                return False, f"the merge lock is held by {_who(cur)}: wait for it, or retry with `--wait S`", None
            if not announced and say:
                say(f"worktree: the merge lock is held by {_who(cur)}. Waiting up to {wait:g}s")
                announced = True
            time.sleep(0.2)
            continue
        with _takeover_guard(path) as got:
            if not got:
                if time.monotonic() >= deadline:
                    return False, f"the merge lock is stale ({_who(cur)}) but its takeover guard stayed busy. Retry", None
                continue
            again, state = _read_lock(path)
            if state != "held" or again != cur or _live(again):
                continue                      # it changed while the guard was being had: judge it again
            if not _remove_lock(path):
                return False, f"the stale merge lock {posix(path)} could not be removed -> remove it by hand", None
            if _create_lock(path, rec):
                return True, (f"took over a stale merge lock held by {_who(cur)}: that process is gone. "
                              f"Acquired it as {holder} (pid {pid})"), rec


def lock_release(mhome, holder, pid, pid_known):
    """Release the merge lock. -> (ok, message). Only its holder releases it; a lock whose process is gone is garbage and anyone may
    remove it, under the takeover guard and judged again once the guard is had (a taker may have replaced it meanwhile, and a fresh lock
    must not be removed as the stale one). `pid_known`: compare the pid as well as the holder name."""
    path = lock_path(mhome)
    for _ in range(5):
        cur, state = _read_lock(path)
        if state == "free":
            return True, "no merge lock is held"
        if state == "unreadable":
            return False, f"the merge lock {posix(path)} cannot be read -> remove it by hand if no merge is running"
        mine = cur.get("holder") == holder and (not pid_known or cur.get("pid") == pid)
        if not mine and _live(cur):
            return False, f"the merge lock is held by {_who(cur)}, not by {holder}: only its holder releases it"
        if mine:
            if not _remove_lock(path):
                return False, f"the merge lock {posix(path)} could not be removed"
            return True, "released the merge lock"
        with _takeover_guard(path) as got:
            if not got:
                return False, f"the merge lock is stale ({_who(cur)}) but its takeover guard stayed busy. Retry"
            again, state = _read_lock(path)
            if state == "free":
                return True, "no merge lock is held"
            if state != "held" or again != cur:
                continue                      # it changed while the guard was being had: judge it again
            if not _remove_lock(path):
                return False, f"the merge lock {posix(path)} could not be removed"
            return True, f"removed a stale merge lock held by {_who(cur)} (that process is gone)"
    return False, "the merge lock kept changing while it was being released. Retry"


def cmd_lock(root, home, action, wait, pid_arg):
    set_home = os.environ.get("GITOS_SPRINT_HOME", "")
    if set_home and not _is_gitos_home(set_home):
        print(f"worktree: lock {action}: GITOS_SPRINT_HOME is {set_home}, which is not a gitos home. A gitos home is a directory with INDEX.md beside "
              f"work-orders/ or sprint/. Nothing was done -> point it at the main checkout's home, or unset it", file=sys.stderr)
        return 1
    mhome = main_home(root, home)
    path = lock_path(mhome)
    if action == "status":
        cur, state = _read_lock(path)
        if state == "free":
            print(f"worktree: merge lock: free ({posix(path)})")
        elif state == "unreadable":
            print(f"worktree: merge lock: {posix(path)} exists but cannot be read", file=sys.stderr)
            return 1
        else:
            print(f"worktree: merge lock: held by {_who(cur)}" + ("" if _live(cur) else " [stale: that process is gone]"))
        return 0
    holder, pid, known = holder_identity(pid_arg)
    if pid is None:
        print(f"worktree: lock {action}: {NO_SESSION_MSG}", file=sys.stderr)
        return 1
    if action == "acquire":
        ok, msg, _ = lock_acquire(mhome, holder, pid, wait, say=print)
    else:
        ok, msg = lock_release(mhome, holder, pid, known)
    print(f"worktree: {msg}", file=None if ok else sys.stderr)
    return 0 if ok else 1


# ---------------------------------------------------------------------------------------- land
def default_branch(root):
    """The main branch of the repository at `root`: `main`, else `master`, else the branch the checkout is on ("" when detached)."""
    for name in ("main", "master"):
        if git_ok(root, "rev-parse", "--verify", "-q", f"refs/heads/{name}") is not None:
            return name
    return (git_ok(root, "branch", "--show-current") or "").strip()


def _tracked_changes(path):
    """The changed tracked files of a working tree (`git status`, untracked files left out); None when git cannot say."""
    out = git_ok(path, "-c", "core.longpaths=true", "status", "--porcelain", "--untracked-files=no")
    return None if out is None else [ln for ln in out.splitlines() if ln.strip()]


def _run(argv, cwd, timeout):
    """Run a command, merging stderr into stdout. -> (returncode, output); returncode None when it cannot start or times out (the
    whole process tree is then killed, on Windows too)."""
    rc, out, err, why = _spawn(argv, cwd, timeout)
    return (rc, out + err) if rc is not None else (None, why)


def _tail(text, n=25):
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return "\n".join("    " + ln for ln in lines[-n:])


def _read_gate_file(main_root, mbranch, home_rel):
    """`<home>/sprint-gate.json` as the main branch has it (`git show`: never the sprint's own copy, which the sprint could have rewritten).
    -> (parsed JSON or None, label, problem). No file on the main branch is (None, label, ""); one git cannot read, or that is not JSON, is a
    problem."""
    rel = GATE_FILE if home_rel in ("", ".") else f"{home_rel}/{GATE_FILE}"
    label = f"{mbranch}:{rel}"
    rc, listed, err = git(main_root, "ls-tree", "--name-only", mbranch, "--", rel)
    if rc != 0:
        return None, label, f"{label} could not be looked up ({(err or 'git gave no reason').strip().splitlines()[0]})"
    if not listed.strip():
        return None, label, ""
    rc, text, err = git(main_root, "show", label)
    if rc != 0:
        return None, label, f"{label} could not be read ({(err or 'git gave no reason').strip().splitlines()[0]})"
    try:
        return json.loads(text.lstrip(chr(0xFEFF))), label, ""
    except ValueError as e:
        return None, label, f"{label} is not valid JSON ({str(e).splitlines()[0] if str(e) else 'unreadable'})"


def read_gate(main_root, mbranch, home_rel):
    """The declared gate command `<home>/sprint-gate.json` `{"command": [...], "timeout_s": N}` as the main branch has it (`git show`:
    never the sprint's own copy, which the sprint could have rewritten to pass). -> (command or None, timeout, problem). No file on the
    main branch is no gate; a file that is not that shape, or one git cannot read, is a problem, never a skipped gate. A file that declares
    `land_via` and no `command` is no gate either (WO-244: a home may have a queue and no extra gate)."""
    data, label, problem = _read_gate_file(main_root, mbranch, home_rel)
    if problem:
        return None, 0, problem
    if data is None:
        return None, 0, ""
    if isinstance(data, dict) and "land_via" in data and "command" not in data:
        return None, 0, ""
    cmd, t = (data.get("command"), data.get("timeout_s", GATE_DEFAULT_S)) if isinstance(data, dict) else (None, None)
    if not (isinstance(cmd, list) and cmd and all(isinstance(c, str) and c for c in cmd)):
        return None, 0, f'{label} needs "command": a non-empty list of strings'
    if isinstance(t, bool) or not isinstance(t, (int, float)) or t <= 0:
        return None, 0, f'{label}: "timeout_s" must be a positive number'
    return cmd, float(t), ""


def read_land_via(main_root, mbranch, home_rel):
    """The command a home declares its sprints land with, `<home>/sprint-gate.json` `{"land_via": ["argv", ...]}`, as the main branch has it
    (WO-244; main branch only, like the gate). -> (argv or None, problem). No file, or no `land_via` in it, is (None, ""): the sprint lands
    with `worktree.py land`. A `land_via` that is not a non-empty list of non-empty strings, or a file that cannot be read, is a problem,
    never a fallback to `land`. The engine does not inspect the command."""
    data, label, problem = _read_gate_file(main_root, mbranch, home_rel)
    if problem:
        return None, problem
    if not isinstance(data, dict) or "land_via" not in data:
        return None, ""
    via = data["land_via"]
    if not (isinstance(via, list) and via and all(isinstance(c, str) and c.strip() for c in via)):
        return None, f'{label} "land_via" must be a non-empty list of non-empty strings'
    return via, ""


def _paths_between(root, *revs):
    """The paths `git diff <revs>` lists (a rename as both of its names; one rev is the working tree against it) -> a set, or None when
    git cannot say (WO-233)."""
    rc, out, _ = git(root, "-c", "core.longpaths=true", "diff", "--name-only", "--no-renames", "-z", *revs, "--")
    return {p for p in out.split(chr(0)) if p} if rc == 0 else None


def _gating_findings(text):
    """The gating (not advisory) findings of a `canary.py --json` report, or None when the text is not a report that accounts for its
    own total: a refusal that cannot be attributed stays a refusal (WO-233)."""
    try:
        report = json.loads(text.lstrip(chr(0xFEFF)))
    except ValueError:
        return None
    total = report.get("total") if isinstance(report, dict) else None
    if isinstance(total, bool) or not isinstance(total, int) or total <= 0:
        return None
    found = []
    for key, items in report.items():
        if key in ("skipped", "checked") or not isinstance(items, list):
            continue
        for it in items:
            if not isinstance(it, dict):
                return None
            if not it.get("advisory"):
                found.append(it)
    return found if len(found) == total else None


def _prose_path(item, home_rel):
    """The repo-relative path of the checkpoint file a finding is a prose finding about (the canary's home-relative `prose_file`), or None."""
    pf = item.get("prose_file")
    if not isinstance(pf, str) or not pf or pf.startswith(("/", "\\")) or ":" in pf or ".." in pf.replace("\\", "/").split("/"):
        return None
    return pf if home_rel in ("", ".") else f"{home_rel}/{pf}"


def _comparable(value, home):
    """A finding with `home`'s own path taken off every value that is a path inside it, so the same fault in two checkouts is equal
    (the brain findings name their pages by absolute path)."""
    if isinstance(value, dict):
        return {k: _comparable(v, home) for k, v in value.items()}
    if isinstance(value, list):
        return [_comparable(v, home) for v in value]
    if isinstance(value, str) and value.startswith(home + os.sep):
        return value[len(home):]
    return value


def _page_sizes(home, name):
    """The sizes of the brain pages called `name`, CRLF read as LF (two checkouts of one commit can differ in it) -> [] when none can be read."""
    try:
        return sorted(len(p.read_bytes().replace(b"\r\n", b"\n")) for p in (Path(home) / "brain" / "wiki").rglob("*.md") if p.name == name)
    except OSError:
        return []


def _not_mains(refusing, home, main_root, home_rel, changed):
    """The findings of `refusing` that the main checkout's home does not report itself (WO-274), each excused one printed. The same: the
    whole finding is equal, and one of main's excuses one of the branch's; a leftover worktree's text names the branch that looks, so
    `kind` and `name` decide there; an over-long page's finding holds its size on disk, so the size without line endings stands in for it.
    A page over its limit only because this checkout writes CRLF, and as long in main without line endings, is main's too, though main's
    canary, reading LF, says nothing. Line endings excuse nothing for a page the branch commits (`changed`, the paths it changes): the
    CRLF would land with it. Exit 0 is a main with none, and a canary that crashes, times out or cannot be read excuses nothing."""
    main_home_dir = Path(main_root) / home_rel
    wiki = ("" if home_rel in ("", ".") else f"{home_rel}/") + "brain/wiki/"
    committed = {p.rsplit("/", 1)[-1].lower() for p in changed if p.lower().startswith(wiki.lower())}
    rc, out, _, _ = _spawn([sys.executable, str(SCRIPTS / "canary.py"), str(main_home_dir), "--json"], main_root, CANARY_TIMEOUT_S)

    def unchanged_page(item):
        return item.get("kind") == "rules-page-oversized" and str(item.get("page")).lower() not in committed

    def key(item, where):
        if item.get("kind") in ("worktree-reapable", "worktree-abandoned"):
            return {"kind": item["kind"], "name": item.get("name")}
        sizes = _page_sizes(where, item.get("page")) if unchanged_page(item) else []
        if sizes:
            return {**item, "bytes": sizes, "finding": str(item.get("finding", "")).replace(str(item.get("bytes")), "")}
        return _comparable(item, str(Path(where).resolve()))      # resolved, as the canary resolves the home it is given

    def only_line_endings(item):
        cap = re.search(r"over about (\d+)", str(item.get("finding", ""))) if unchanged_page(item) else None
        sizes = _page_sizes(home, item.get("page")) if cap else []
        return bool(sizes) and max(sizes) <= int(cap.group(1)) and sizes == _page_sizes(main_home_dir, item.get("page"))

    found = [] if rc == 0 else _gating_findings(out) if rc == 1 else None
    mains = [key(it, main_home_dir) for it in found or []]
    left = []
    for it in refusing:
        if key(it, home) in mains:
            mains.remove(key(it, home))
            print(f"worktree: land: not refused: main already has it -> [{it.get('kind', '?')}] {it.get('finding', '')}")
        elif found is not None and only_line_endings(it):
            print(f"worktree: land: not refused: main has the same page, over its limit here only by its line endings -> "
                  f"[{it['kind']}] {it.get('finding', '')}")
        else:
            left.append(it)
    return left


def _gate(root, home, main_root, mbranch, step=lambda name: None):
    """Step 3: the canary, then the declared gate command (from the main branch), in the sprint worktree. -> "" or why nothing may land.
    Every gating finding refuses, except a prose finding about a checkpoint file (main's RESUME) that the landing branch did not change:
    that one is main's own, and is printed (WO-233); and one the main checkout's home reports too (`_not_mains`). What the report or
    git cannot answer refuses."""
    step("canary")
    rc, out, err, why = _spawn([sys.executable, str(SCRIPTS / "canary.py"), str(home), "--json"], root, CANARY_TIMEOUT_S)
    if rc is None:
        return f"the canary is not clean ({why}):\n{_tail(out + err)}"
    if rc != 0:
        found = _gating_findings(out) if rc == 1 else None
        changed = _paths_between(root, mbranch, "HEAD") if found else None
        if changed is None:
            return (f"the canary is not clean (exit {rc}, "
                    f"{'its JSON report could not be read' if found is None else 'git could not say what the branch changes'}):\n"
                    f"{_tail(out + err)}")
        home_rel, refusing = _under(home, root) or ".", []
        for it in found:
            path = _prose_path(it, home_rel)
            if path is not None and path not in changed:
                print(f"worktree: land: not refused: {mbranch}'s {path} is not changed by this branch -> {it.get('finding') or it.get('kind')}")
            else:
                refusing.append(it)
        if refusing:
            refusing = _not_mains(refusing, home, main_root, home_rel, changed)
        if refusing:
            return (f"the canary is not clean (exit {rc}):\n" +
                    _tail("\n".join(f"[{it.get('kind', '?')}] {it.get('finding', '')}" for it in refusing)))
    cmd, timeout, problem = read_gate(main_root, mbranch, _under(home, root) or ".")
    if problem:
        return problem
    if cmd:
        step("gate")
        rc, out = _run(cmd, root, timeout)
        if rc != 0:
            return f"the gate command {cmd} failed ({'exit ' + str(rc) if rc is not None else out}):\n{_tail(out)}"
    return ""


def _abort_merge(root):
    if git(root, "rev-parse", "-q", "--verify", "MERGE_HEAD")[0] == 0:
        git(root, "merge", "--abort")


def _main_blocker(main_root, mbranch, br):
    """Why the main checkout cannot take a fast-forward of `br` right now, or "": it is not on the main branch, or a changed tracked
    file in it is one the fast-forward would change (git's own rule, WO-233: a changed file the landing leaves alone does not refuse).
    Git that cannot say which files differ refuses."""
    cur = (git_ok(main_root, "branch", "--show-current") or "").strip()
    if cur != mbranch:
        return (f"the main checkout {posix(main_root)} is on {cur or '(detached)'}, not on {mbranch}. Nothing landed -> "
                f"put it back on {mbranch}, then run land again")
    changes = _tracked_changes(main_root)
    if changes is not None and not changes:
        return ""
    dirty, incoming = _paths_between(main_root, "HEAD"), _paths_between(main_root, "HEAD", br)
    if changes is not None and dirty and incoming is not None and not (dirty & incoming):
        return ""
    clash = sorted(dirty & incoming) if dirty and incoming is not None else []
    return (f"the main checkout {posix(main_root)} has uncommitted changes to tracked files "
            f"{'the landing would change' if clash else 'git could not tell apart from the landing'}. Nothing landed (that window is "
            f"never merged over) -> commit or stash them, then run land again:\n{_tail(chr(10).join(clash or changes or ['(git gave no list)']))}")


def _is_gitos_home(path):
    """A gitos home: a directory with `INDEX.md` beside `work-orders/` or `sprint/`."""
    p = Path(path)
    return p.is_dir() and (p / "INDEX.md").is_file() and ((p / "work-orders").is_dir() or (p / "sprint").is_dir())


def _reap_own_workers(root, home, archive_home=None):
    """Land step 0: reap the sprint's own merged, clean worker worktrees under `<sprint worktree>.worktrees/` (the reapable test and
    `_reap_one`'s refusals are `reap --merged`'s; nothing outside that folder is looked at). A worker's `archive` folders are copied
    to `archive_home` (the main home: the sprint worktree's own folder goes with that worktree). -> (lines reaped, lines skipped)."""
    try:
        load_layout(home)
    except LayoutError as e:
        return [], [f"worktrees were not looked at: {e}"]
    inv = inventory(root, home)
    if inv is None:
        return [], ["worktrees were not looked at: git could not be read"]
    scope = worker_root(root)
    done, skipped = [], []
    for it in inv["items"]:
        if not it["path"] or _under(it["path"], scope) is None or it["class"] != "reapable":
            continue
        ok, msgs = _reap_one(root, it, inv["branch"], home, archive_home=archive_home)
        (done if ok else skipped).extend(msgs)
    return done, skipped


def _show_text(root, ref, path):
    """`path` as `ref` has it (bytes decoded as they are, line endings kept), or None when it is not there."""
    cp = subprocess.run(["git", "-C", str(root), "show", f"{ref}:{path}"], capture_output=True, timeout=GIT_TIMEOUT)
    try:
        return cp.stdout.decode("utf-8") if cp.returncode == 0 else None
    except UnicodeDecodeError:
        return None


class _LooseEndsLoad(Exception):
    """`loose_ends.py` could not be loaded."""


def _collision_plan(root, rel, ours_ref, theirs_ref):
    """The loose-ends plan of merging `theirs_ref` into `ours_ref` (WO-205; `land` and `settle` share it): None when either side has no list
    or no row collides (nothing is to be touched), else {"lp", "le", "base_sha", "mapping", "mine", "merged", "problem"}: `mapping` is
    {old id: new id} for the rows `ours_ref` added whose id `theirs_ref` holds, `mine` the list renumbered, `merged` the two lists merged
    row by row, `problem` the reason when they cannot be ("" otherwise). Raises _LooseEndsLoad."""
    lp = f"{rel}/loose-ends.md".removeprefix("./")
    ours, theirs = _show_text(root, ours_ref, lp), _show_text(root, theirs_ref, lp)
    if ours is None or theirs is None:
        return None
    try:
        spec = importlib.util.spec_from_file_location("_gitos_loose_ends_land", SCRIPTS / "loose_ends.py")
        le = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(le)
    except (OSError, ImportError, SyntaxError) as e:
        raise _LooseEndsLoad(str(e)) from e
    base_sha = (git_ok(root, "merge-base", ours_ref, theirs_ref) or "").strip()
    base = _show_text(root, base_sha, lp) if base_sha else None
    mapping = le.collisions(base, ours, theirs)
    if not mapping:
        return None
    plan = {"lp": lp, "le": le, "base_sha": base_sha, "mapping": mapping, "mine": None, "merged": None, "problem": ""}
    try:
        plan["mine"] = le.renumber_list(ours, mapping)
        plan["merged"] = le.merge_lists(base, plan["mine"], theirs)
    except le.LooseEndsError as e:
        plan["problem"] = str(e)
    return plan


def _renumbered_texts(root, rel, plan, ours_ref, main_ref=None):
    """The files the renumbering rewrites: ({path: new text}, {path: [old ids it mentions]}), the list itself included (as `mine`), for each file
    `ours_ref` changed under the home since the two sides parted. Alone (`land`, before the merge) every mention in such a file follows; with
    `main_ref` (`settle`, the merge already made) only the lines the main side does not hold follow, so main's own mentions stay."""
    le, lp, mapping = plan["le"], plan["lp"], plan["mapping"]
    changed = [f for f in (git_ok(root, "diff", "--name-only", "-z", plan["base_sha"], ours_ref, "--", rel if rel != "." else ".") or "").split(chr(0)) if f]
    todo, found = {lp: plan["mine"]}, {}
    for f in changed:
        try:
            text = (Path(root) / f).read_bytes().decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if f == lp:
            continue
        if main_ref is None:
            new = le.renumber_text(text, mapping)
        else:
            theirs = _show_text(root, main_ref, f)
            held = set(theirs.splitlines()) if theirs is not None else set()
            new = "".join(ln if ln.rstrip("\r\n") in held else le.renumber_text(ln, mapping) for ln in text.splitlines(keepends=True))
        if new != text:
            todo[f], found[f] = new, sorted({m.group(0) for m in le.REF_RE.finditer(text)} & set(mapping))
    return todo, found


def _say_renumbered(plan, found, label, holder):
    for old, new in plan["mapping"].items():
        where = sorted(f for f, ids in found.items() if old in ids)
        print(f"worktree: {label}: renumbered loose end {old} -> {new} ({holder} holds {old}). References rewritten in "
              + (", ".join(where) if where else "no other file"))


def _renumber_loose_ends(root, home, rel, mbranch, br):
    """Land step 1, before the merge (WO-205): a loose-ends row this branch added whose id the main branch already holds as a
    different row is renumbered here, on the branch, and each reference to the old id in the files the branch changed under the home
    follows (one commit). The two lists are then merged row by row, not by git's text merge (`loose_ends.py`). -> (plan, problem):
    plan is None when no row collides (nothing is touched) or {"path", "text"} for the list the merge must end with."""
    lp = f"{rel}/loose-ends.md".removeprefix("./")
    try:
        plan = _collision_plan(root, rel, "HEAD", mbranch)
    except _LooseEndsLoad as e:
        return None, f"loose_ends.py could not be loaded ({e})"
    if plan is None:
        return None, ""
    if plan["problem"]:
        return None, f"{lp} cannot be merged ({plan['problem']}) -> resolve it by hand, then run land again"
    todo, found = _renumbered_texts(root, rel, plan, "HEAD")
    for f, text in todo.items():
        (Path(root) / f).write_bytes(text.encode("utf-8"))
    if git(root, "add", "--", *todo)[0] != 0 or git(root, "commit", "-m", f"land: renumber loose end(s) {', '.join(plan['mapping'])} before {br} lands",
                                                    timeout=MERGE_TIMEOUT)[0] != 0:
        git(root, "reset", "--hard", "HEAD")
        return None, "could not commit the renumbered loose ends. Nothing was landed"
    _say_renumbered(plan, found, "land 1/4", "the main branch")
    return {"path": lp, "text": plan["merged"]}, ""


def _generated_rules(rel):
    """-> (is_generated(path), sections): a path the engine regenerates (the board `INDEX.md`, the brain `wiki/index.md`, and, WO-217, the
    section files of a large brain's index); `sections` is the section folder's prefix."""
    generated = {f"{rel}/INDEX.md".removeprefix("./"), f"{rel}/brain/wiki/index.md".removeprefix("./")}
    sections = f"{rel}/brain/wiki/index/".removeprefix("./")
    return (lambda f: f in generated or (f.startswith(sections) and f.endswith(".md"))), sections


def _unmerged(root):
    return [ln.strip() for ln in (git_ok(root, "diff", "--name-only", "--diff-filter=U") or "").splitlines() if ln.strip()]


def _merging(root):
    return git(root, "rev-parse", "-q", "--verify", "MERGE_HEAD")[0] == 0


def _set_aside_generated(root, unmerged, listed):
    """Keep the candidate's side of each conflicted file in `unmerged` but `listed` (the generated files: the next step regenerates
    them). -> the first file git could not set aside, or ""."""
    for f in [u for u in unmerged if u != listed]:
        if git(root, "checkout", "--ours", "--", f)[0] != 0 or git(root, "add", "--", f)[0] != 0:
            return f
    return ""


def _regenerate_indexes(root, home, rel, base):
    """Land step 2 (and `settle before`): regenerate `INDEX.md` (`ledger_index.py`) and, when the wiki changed against `base`, the brain's
    index (`brain_lint.py --write-index`), and stage what they wrote. -> (paths staged, (headline, detail) or None)."""
    paths = []
    if (home / "INDEX.md").is_file():
        rc, out = _run([sys.executable, str(SCRIPTS / "ledger_index.py"), str(home)], root, 120)
        if rc != 0:
            return paths, (f"ledger_index.py failed ({'exit ' + str(rc) if rc is not None else out})", _tail(out))
        paths.append(f"{rel}/INDEX.md".removeprefix("./"))
    brain = Path(home) / "brain"
    brel = f"{rel}/brain/wiki".removeprefix("./")
    sections = f"{rel}/brain/wiki/index/".removeprefix("./")
    changed = git_ok(root, "diff", "--name-only", base, "--", brel) or ""
    if (brain / "wiki").is_dir() and [c for c in changed.splitlines() if c.strip() and c.strip() != f"{brel}/index.md"]:   # a section file counts
        rc, out = _run([sys.executable, str(SCRIPTS / "brain_lint.py"), str(brain), "--write-index"], root, 120)
        if rc != 0:
            return paths, (f"brain_lint.py --write-index failed ({'exit ' + str(rc) if rc is not None else out})", _tail(out))
        paths.append(f"{brel}/index.md")
        if (brain / "wiki" / "index").is_dir() or (git_ok(root, "ls-files", "--", sections) or "").strip():
            paths.append(sections)             # the section files written, and the stale ones removed
    if paths and git(root, "add", "--", *paths)[0] != 0:
        return paths, ("could not stage the regenerated indexes", "")
    return paths, None


def _commit_staged(root, merging, message):
    """Commit what is staged: the merge in progress (its own message), else one commit with `message` when something is staged."""
    if merging:
        return git(root, "commit", "--no-edit", timeout=MERGE_TIMEOUT)
    if git(root, "diff", "--cached", "--quiet")[0] == 1:
        return git(root, "commit", "-m", message, timeout=MERGE_TIMEOUT)
    return 0, "", ""


def _keeper_check(root, home, base, head=None):
    """Land step 2b (WO-203): `upkeep.py merge-check` on `home`'s stores against `base`. -> (exit code or None, output); exit 1 is a key clash."""
    argv = [sys.executable, str(SCRIPTS / "upkeep.py"), "merge-check", "--home", str(home), "--base", base]
    return _run(argv + (["--head", head] if head else []), root, 120)


def _keeper_line(rc, out):
    return (out.strip().splitlines() or ["no output"])[-1] if rc == 0 else f"could not run ({'exit ' + str(rc) if rc is not None else out})"


def _record_flags(root, home, rel, base, say, head=None, commit=True):
    """Land step 3b (and `settle after`): `merge-check --record` writes the flags of the lessons a landing touches (each printed through
    `say`, as are the brain pages to re-read) and the flags file is committed on `root`'s branch. -> "" or why the commit failed."""
    flags = f"{rel}/upkeep/lesson-flags.json".removeprefix("./")
    argv = [sys.executable, str(SCRIPTS / "upkeep.py"), "merge-check", "--home", str(home), "--base", base, "--record"]
    rc, out = _run(argv + (["--head", head] if head else []), root, 120)
    for ln in out.splitlines():
        if "lesson [" in ln or ln.startswith("upkeep merge-check: re-read "):
            say(ln.strip())
    if commit and rc == 0 and (git_ok(root, "status", "--porcelain", "--", flags) or "").strip():
        if git(root, "add", "--", flags)[0] != 0 or git(root, "commit", "-m", "land: record the lesson-review flags", "--", flags)[0] != 0:
            return "could not commit the lesson-review flags"
    return ""


def _reap_report(root, home, mhome, br, label):
    """Land step 0: reap the sprint's own finished worker worktrees and say what happened (`label` heads each line)."""
    done, skipped = _reap_own_workers(root, home, mhome)
    for m in skipped:
        print(f"worktree: {label}: {m}", file=sys.stderr)
    if done:
        print(f"worktree: {label}: reaped {len(done)} worker worktree(s) of {br}:")
        for m in done:
            print(f"    {m}")
    else:
        print(f"worktree: {label}: reaped nothing (no merged, clean worker worktree of this sprint)")


def _land_locked(root, home, sid, main_root, mbranch, mhome):
    """Steps 1-4 of `land`, with the lock held; the lock record names the step that runs (merge, index, canary, gate, fast-forward).
    Steps 0, 1 (the renumbering and the generated-file conflicts), 2 and 2b and 3b are the functions `settle` calls too.
    -> exit code."""
    step = lambda name: _lock_step(mhome, sid, os.getpid(), name)        # noqa: E731
    br = f"sprint-{sid}"
    err = lambda m: print(f"worktree: land: {m}", file=sys.stderr)       # noqa: E731
    # 0. the sprint's own finished worker worktrees go first, so the canary does not meet them
    _reap_report(root, home, mhome, br, "land 0/4")
    dirty = git_ok(root, "status", "--porcelain")
    if dirty is None:
        err("git could not read the sprint worktree")
        return 1
    if dirty.strip():
        err(f"the sprint worktree has uncommitted or untracked files -> commit or remove them, then run land again:\n"
            f"{_tail(dirty)}")
        return 1
    # 1. the main branch into the sprint branch
    step("merge")
    rel = _under(home, root) or "."
    is_generated, sections = _generated_rules(rel)
    plan, why = _renumber_loose_ends(root, home, rel, mbranch, br)       # WO-205: ids both sides minted; None when nothing collides
    if why:
        err(why)
        return 1
    listed = plan["path"] if plan else None
    rc, out, e = git(root, "merge", "--no-edit", mbranch, timeout=MERGE_TIMEOUT)
    if rc != 0:
        unmerged = _unmerged(root)
        merging = _merging(root)
        other = [f for f in unmerged if not is_generated(f) and f != listed]
        if not merging or other or not unmerged:
            _abort_merge(root)
            err("merging " + mbranch + " into " + br + " failed and was aborted: " +
                (f"conflicts in {', '.join(other)} (not generated files: resolve them by hand)" if other else
                 (e or out).strip().splitlines()[0] if (e or out).strip() else "git gave no reason"))
            return 1
        bad = _set_aside_generated(root, unmerged, listed)     # a generated file: keep the sprint's, step 2 regenerates it
        if bad:
            _abort_merge(root)
            err(f"could not set aside the generated conflict in {bad}. The merge was aborted")
            return 1
    merging = _merging(root)
    if plan:                                  # the merged list, row by row (the text merge of it conflicts, or doubles an id)
        (Path(root) / listed).write_bytes(plan["text"].encode("utf-8"))
        if git(root, "add", "--", listed)[0] != 0 or (not merging and git(root, "diff", "--cached", "--quiet")[0] == 1 and
                                                      git(root, "commit", "-m", f"land: the merged loose-ends list before {br} lands")[0] != 0):
            _abort_merge(root)
            err("could not stage the merged loose-ends list. Nothing was landed")
            return 1
    print(f"worktree: land 1/4: merged {mbranch} into {br}" + (" (a conflict in a generated file is regenerated next)" if merging else ""))
    # 2. regenerate the indexes
    step("index")
    paths, bad = _regenerate_indexes(root, home, rel, mbranch)
    if bad:
        _abort_merge(root)
        err(f"{bad[0]}. Nothing was landed" + (f":\n{bad[1]}" if bad[1] else ""))
        return 1
    rc, out, e = _commit_staged(root, merging, f"land: regenerate the indexes before {br} lands")
    if rc != 0:
        _abort_merge(root)
        err(f"the commit failed: {(e or out).strip()[:300]}")
        return 1
    print("worktree: land 2/4: indexes regenerated" + (" and committed" if paths else ""))
    if git(root, "merge-base", "--is-ancestor", br, mbranch)[0] == 0:
        print(f"worktree: land: nothing to land: {mbranch} already has everything on {br}")
        return 0
    # 2b. the memory keeper (WO-203): a key both sides minted with different text refuses the land, as a duplicate loose-ends id does
    step("upkeep")
    rc, out = _keeper_check(root, home, mbranch)
    if rc == 1:
        err(f"the memory keeper refused. Nothing landed on {mbranch}: " + _tail(out))
        return 1
    print("worktree: land: memory keeper: " + _keeper_line(rc, out))
    # 3. the gate
    why = _gate(root, home, main_root, mbranch, step)
    if why:
        err(f"the gate refused. Nothing landed on {mbranch}: {why}")
        return 1
    print("worktree: land 3/4: the canary and the gate command passed")
    # 3b. a lesson whose tests or files this landing touches is flagged for an independent review: advisory here, red in the canary after
    why = _record_flags(root, home, rel, mbranch, lambda ln: print(f"worktree: land: {ln}"))
    if why:
        err(f"{why}. Nothing was landed")
        return 1
    # 4. the fast-forward, in the main checkout (checked again: it can change while the gate runs)
    step("fast-forward")
    why = _main_blocker(main_root, mbranch, br)
    if why:
        err(why)
        return 1
    before = (git_ok(main_root, "rev-parse", "--short", "HEAD") or "").strip()
    rc, out, e = git(main_root, "merge", "--ff-only", br, timeout=MERGE_TIMEOUT)
    if rc != 0:
        err(f"the fast-forward of {mbranch} to {br} was refused ({(e or out).strip().splitlines()[0] if (e or out).strip() else 'no reason'}). "
            f"The branch {mbranch} may have moved since step 1 -> run land again")
        return 1
    after = (git_ok(main_root, "rev-parse", "--short", "HEAD") or "").strip()
    print(f"worktree: land 4/4: {mbranch} fast-forwarded {before} -> {after} ({br})")
    return 0


# ------------------------------------------------------------------------------------- settle
def _commit_sha(root, ref):
    """The full sha of `ref` in `root`, or ""."""
    rc, out, _ = git(root, "rev-parse", "--verify", "-q", f"{ref}^{{commit}}")
    return out.strip() if rc == 0 else ""


def _settle_homes(root, home_arg):
    """-> (the candidate's home under `root`, the main home, problem). `--home` names the MAIN checkout's home; the candidate's is the same
    path under `root`. Without it: `root`'s own home, and the main checkout's copy of it."""
    if not home_arg:
        chome = find_home(root)
        return chome, main_home(root, chome), ""
    mh = Path(home_arg).resolve()
    top = toplevel(mh) if mh.is_dir() else None
    rel = _under(mh, top) if top else None
    if rel is None:
        return None, mh, f"--home {home_arg} is not a directory inside a git work tree"
    chome = Path(root) / rel if rel != "." else Path(root)
    if not chome.is_dir():
        return None, mh, f"{posix(chome)} (the candidate's copy of the home) is not a directory"
    return chome, mh, ""


def settle_before(root, home, base):
    """`settle before` (WO-256): what `land` does on the candidate between the merge and the gate, without the lock, the gate or the
    fast-forward. The candidate has merged `base` or has that merge in progress. -> 0 settled, 1 refused (one line), 2 an error."""
    err = lambda m: print(f"worktree: settle before: {m}", file=sys.stderr)       # noqa: E731
    sha = _commit_sha(root, base)
    if not sha:
        err(f"--base {base} is not a commit of this repository")
        return 2
    merging = _merging(root)
    if not merging and git(root, "merge-base", "--is-ancestor", sha, "HEAD")[0] != 0:
        err(f"the candidate has not merged {base[:12]} -> merge it (a merge in progress counts), then run settle before")
        return 2
    ours = "HEAD"
    if not merging and git(root, "rev-parse", "-q", "--verify", "HEAD^2")[0] == 0 and git(root, "merge-base", "--is-ancestor", sha, "HEAD^1")[0] != 0:
        ours = "HEAD^1"                      # the merge commit is already made: the candidate's own side is its first parent
    rel = _under(home, root) or "."
    is_generated, _ = _generated_rules(rel)
    try:
        plan = _collision_plan(root, rel, ours, sha)
    except _LooseEndsLoad as e:
        err(f"loose_ends.py could not be loaded ({e})")
        return 2
    if plan and plan["problem"]:
        err(f"refused: {plan['lp']} cannot be merged ({plan['problem']}) -> resolve it by hand")
        return 1
    listed = plan["lp"] if plan else None
    if merging:
        unmerged = _unmerged(root)
        other = [f for f in unmerged if not is_generated(f) and f != listed]
        if other:
            err(f"refused: conflicts in {', '.join(other)} (not generated files: resolve them by hand)")
            return 1
        bad = _set_aside_generated(root, unmerged, listed)       # a generated file: keep the candidate's, the regeneration below replaces it
        if bad:
            err(f"could not set aside the generated conflict in {bad}")
            return 2
    wrote = []
    if plan:
        todo, found = _renumbered_texts(root, rel, plan, ours, main_ref=sha)
        todo[plan["lp"]] = plan["merged"]                      # the two lists merged row by row
        for f, text in todo.items():
            (Path(root) / f).write_bytes(text.encode("utf-8"))
        if git(root, "add", "--", *todo)[0] != 0:
            err("could not stage the renumbered loose ends")
            return 2
        _say_renumbered(plan, found, "settle before", "the base")
        wrote += sorted(todo)
    paths, bad = _regenerate_indexes(root, home, rel, sha)
    if bad:
        err(f"{bad[0]}" + (f": {(bad[1].strip().splitlines() or [''])[-1].strip()}" if bad[1] else ""))
        return 2
    wrote += paths
    before = _commit_sha(root, "HEAD")
    rc, out, e = _commit_staged(root, merging, f"settle: renumber loose ends and regenerate the indexes before {sha[:12]} lands")
    if rc != 0:
        err(f"the commit failed: {(e or out).strip()[:300]}")
        return 2
    print(f"worktree: settle before: wrote {', '.join(wrote) if wrote else 'nothing'}"
          + (f". Committed {_commit_sha(root, 'HEAD')[:12]}" if _commit_sha(root, "HEAD") != before else ". Nothing to commit"))
    rc, out = _keeper_check(root, home, sha, _commit_sha(root, "HEAD"))
    if rc == 1:
        clash = [ln.strip() for ln in out.splitlines() if "KEY CLASH" in ln] or [(out.strip().splitlines() or ["no detail"])[-1].strip()]
        err("refused: the memory keeper found a key clash: " + "; ".join(clash))
        return 1
    if rc != 0:
        err(f"the memory keeper {_keeper_line(rc, out)}")
        return 2
    print(f"worktree: settle before: memory keeper: {_keeper_line(rc, out)}")
    return 0


def settle_after(root, home, mhome, base, head, commit=True):
    """`settle after` (WO-256): after main has moved, `land`'s recording step: `merge-check --record` for `base`...`head`, the flags file
    committed on `root`'s branch (unless `commit` is off), and, in a sprint worktree, the sprint's finished worker worktrees reaped as
    `land` step 0 does. -> 0 done, 2 an error."""
    err = lambda m: print(f"worktree: settle after: {m}", file=sys.stderr)        # noqa: E731
    sha, hsha = _commit_sha(root, base), _commit_sha(root, head)
    if not sha or not hsha:
        err(f"{'--base ' + base if not sha else '--head ' + head} is not a commit of this repository")
        return 2
    rel = _under(home, root) or "."
    why = _record_flags(root, home, rel, sha, lambda ln: print(f"worktree: settle after: {ln}"), head=hsha, commit=commit)
    if why:
        err(why)
        return 2
    print("worktree: settle after: lesson flags recorded" + ("" if commit else " (not committed: --no-commit)"))
    sid = sprint_of(root)
    if sid:
        _reap_report(root, home, mhome, f"sprint-{sid}", "settle after")
    else:
        print("worktree: settle after: reaped nothing (not a sprint worktree)")
    return 0


def cmd_land(root, home, wait, pid_arg):
    sid = sprint_of(root)
    if not sid:
        print("worktree: land runs in a named sprint's worktree (a linked worktree on branch sprint-<id>). In the main "
              "checkout, take the merge lock with `worktree.py lock acquire`. Merge and run the gate yourself, then "
              "`lock release`", file=sys.stderr)
        return 1
    if env_sprint_id() and env_sprint_id() != sid:
        print(f'worktree: land: this session is sprint "{env_sprint_id()}" but this worktree is sprint "{sid}". It is not '
              f"landed from here", file=sys.stderr)
        return 1
    entries = _entries(root)
    main_root = main_checkout(root, entries)
    mbranch = default_branch(main_root) if main_root else ""
    if not mbranch:
        print("worktree: land: the main branch cannot be told (the main checkout is detached and has no main or master)",
              file=sys.stderr)
        return 1
    env_home = os.environ.get("GITOS_SPRINT_HOME", "")
    if env_home and not _is_gitos_home(env_home):
        print(f"worktree: land: GITOS_SPRINT_HOME is {env_home}, which is not a gitos home. A gitos home is a directory with INDEX.md beside "
              f"work-orders/ or sprint/. Nothing was run -> point it at the main checkout's home, or unset it", file=sys.stderr)
        return 1
    why = _main_blocker(main_root, mbranch, f"sprint-{sid}")
    if why:
        print(f"worktree: land: {why}", file=sys.stderr)
        return 1
    mhome = main_home(root, home, entries)
    holder, pid = sid, os.getpid()      # land holds the lock for its whole life: the lock lives and dies with this process, not the driver's
    ok, msg, rec = lock_acquire(mhome, holder, pid, wait, say=print)
    print(f"worktree: land: {msg}", file=None if ok else sys.stderr)
    if not ok:
        return 1
    try:
        return _land_locked(root, home, sid, main_root, mbranch, mhome)
    finally:
        lock_release(mhome, holder, pid, True)


# --------------------------------------------------------------------------------------- cli
def main(argv=None):
    ap = argparse.ArgumentParser(description="One worktree per work-order. Nothing left behind.")
    ap.add_argument("cmd", choices=("new", "reap", "status", "sprints", "lock", "land", "settle"))
    ap.add_argument("args", nargs="*", help="new: NNN [ROOT], reap: NNN [ROOT], status: [ROOT], "
                                            "lock: acquire|release|status [ROOT], land: [ROOT], settle: before|after [ROOT], "
                                            "sprints: [ID...] | remove ID@CODE...")
    ap.add_argument("--home", default=None, help="the home directory (default: auto-detected under ROOT)")
    ap.add_argument("--slice", default=None, metavar="SN",
                    help="new: bind the worktree to slice SN of a folder order (the edit hook reads the marker)")
    ap.add_argument("--merged", action="store_true", help="reap: every reapable worktree/branch")
    ap.add_argument("--json", action="store_true", help="status: machine-readable")
    ap.add_argument("--wait", type=float, default=0.0, metavar="S",
                    help="lock acquire, land: wait up to S seconds for a lock another process holds")
    ap.add_argument("--pid", type=int, default=None, metavar="N",
                    help="lock: the process whose life keeps the lock (default: the sprint driver, else the Claude Code session "
                         "this command runs under). If none is found, it refuses. `land` holds the lock under its own pid and ignores this option")
    ap.add_argument("--base", default=None, metavar="SHA", help="settle: the main branch's commit the candidate merged (or is merging)")
    ap.add_argument("--head", default=None, metavar="SHA", help="settle after: the candidate's commit that landed (default: HEAD)")
    ap.add_argument("--no-commit", action="store_true", help="settle after: write the lesson flags and leave them uncommitted")
    a = ap.parse_intermixed_args(argv)  # so `reap --merged ROOT` reads ROOT as the argument, as `reap ROOT --merged`
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

    pos = list(a.args)
    target = None
    action = None
    if a.cmd == "lock":
        if not pos or pos[0] not in ("acquire", "release", "status"):
            ap.error("lock needs acquire, release or status")
        action = pos.pop(0)
    if a.cmd == "settle":
        if not pos or pos[0] not in ("before", "after"):
            ap.error("settle needs before or after")
        action = pos.pop(0)
        if not a.base:
            ap.error("settle needs --base SHA")
        if action == "before" and (a.head or a.no_commit):
            ap.error("--head and --no-commit belong to settle after")
    elif a.base or a.head or a.no_commit:
        ap.error("--base, --head and --no-commit belong to settle")
    if a.wait < 0 or (a.pid is not None and a.pid <= 0):
        ap.error("--wait must be 0 or more and --pid a process id")
    if a.cmd in ("new", "reap") and not (a.cmd == "reap" and a.merged):
        if not pos:
            ap.error(f"{a.cmd} needs a work-order number (NNN)")
        target = pos.pop(0)
        if a.cmd == "new" and not re.fullmatch(r"\d{3}", target):
            ap.error("new needs a three-digit work-order number")
        if a.slice and (a.cmd != "new" or not re.fullmatch(r"S\d+[a-zA-Z]?", a.slice)):
            ap.error("--slice SN (e.g. S2, or S9b between S9 and S10) belongs to `new`")
        if a.slice:
            a.slice = "S" + a.slice[1:].lower()
        if a.cmd == "reap" and target.startswith("-"):
            ap.error("reap needs NNN, a branch or worktree name, or --merged")
        if a.cmd == "reap" and re.fullmatch(r"wo-\d{3}", target):
            target = target[3:]
        if a.cmd == "reap" and re.fullmatch(r"\d{3}-[sS]\d+[a-zA-Z]?", target):      # a slice named by order and number
            target = f"wo-{target.lower()}"
    sprint_args = []
    if a.cmd == "sprints":             # its positionals are ids, so the repository is the working folder's
        if a.merged or a.json or a.slice:
            ap.error("sprints takes no --merged, --json or --slice")
        sprint_args, pos = pos, []
    if len(pos) > 1:
        ap.error("too many arguments")
    start = Path(pos[0] if pos else ".").resolve()
    if not start.is_dir():
        print(f"worktree: not a directory: {start}", file=sys.stderr)
        return 2
    root = toplevel(start) or start
    root = root.resolve()
    if a.cmd == "settle":
        chome, mhome, why = _settle_homes(root, a.home)
        if why:
            print(f"worktree: settle {action}: {why}", file=sys.stderr)
            return 2
        return settle_before(root, chome, a.base) if action == "before" else settle_after(root, chome, mhome, a.base, a.head or "HEAD",
                                                                                            not a.no_commit)
    home = find_home(root, a.home)
    if a.cmd == "status":
        return cmd_status(root, home, a.json)
    if a.cmd == "new":
        return cmd_new(root, home, target, a.slice)
    if a.cmd == "sprints":
        return cmd_sprints(root, home, sprint_args)
    if a.cmd == "lock":
        return cmd_lock(root, home, action, a.wait, a.pid)
    if a.cmd == "land":
        return cmd_land(root, home, a.wait, a.pid)
    return cmd_reap(root, home, target, a.merged)


if __name__ == "__main__":
    raise SystemExit(main())
