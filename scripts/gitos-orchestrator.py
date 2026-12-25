#!/usr/bin/env python3
"""gitos-orchestrator.py - run the repo's orchestrator in a visible Claude window that rotates itself. Standard library only.

    python gitos-orchestrator.py [REPO] [--autocompact TOKENS] [--effort LEVEL] [--model MODEL] [--add-dir DIR ...]
                                 [--max-rotations N] [--no-remote-control] [--window]

Run it in a Windows terminal, or add --window to get it in a new visible PowerShell window. It launches an interactive Claude session
in the repo root, the same orchestrator the operator would open by hand, and the operator works in it. The driver only keeps its
context healthy: at 75 % of the window after the session's second compaction a rotation is marked pending; at the next turn end (the `Stop` hook, the session
idle) the session writes a one-line notice, checkpoints `<home>/RESUME.md` and writes `<home>/managed/ROTATE-orchestrator`; the driver
waits until the session's log is still (a reply is never cut), closes it with `/exit` and starts a fresh session whose prompt says to
resume from RESUME.md. A due window whose session writes no ROTATE is closed all the same once its turn is proven over and nothing holds it, with a record
of what was running (references/managed.md, Forced close). The operator ends the window by exiting the session. The log is `<home>/managed/log-orchestrator.jsonl`; its
first line records each effective value and where it came from. Operator guide: references/managed.md.

One managed orchestrator runs per home: a second launch is refused (`<home>/managed/LOCK-orchestrator`, a lock whose process is gone is
taken over; the lock records the session `name`). The session is told it is managed by GITOS_MANAGED_ROLE=orchestrator and the driver's
pid, is named `<family id>\u00b7orchestrator` and accepts messages from other local sessions (`--settings` `crossSessionInbound: accept`,
`sup.session_flags`). The shared parts (claude
discovery, the preflight, the launch, the close, the lock) are in `gitos_supervisor.py`, the sprint driver's own core.

Defaults: --autocompact 500k, --effort medium, --model opus, --max-rotations 20; a row `orchestrator` of `<home>/managed-defaults.json`
(when that file exists) replaces the first three, and a flag beats both; the row's `delegate: sprint` is given to the session as GITOS_DELEGATE. The row is read again at each
rotation (a row that no longer passes the preflight keeps the values in use and the log says so). The row's `ultracode: true` (or an effort of
`ultracode`, on the command line or in the row) turns the client's ultracode setting on, and overrides `delegate`: builds then run in this window through workflows.
Every session starts with Remote Control on (bare `--remote-control`, last on the command line); `--no-remote-control` or the row's `remote_control: false` turns it off.
Permission mode is never passed (the operator's own setting applies) and no permission-bypass flag is ever passed.
Exit status: 0 the operator ended the session, 1 an error, an interruption or the rotation cap, 2 nothing was launched.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sprint_log as slog  # noqa: E402
import compact_restore  # noqa: E402
import gitos_supervisor as sup  # noqa: E402

ROLE = "orchestrator"
PROG = "gitos-orchestrator"
SKILL_DIR = HERE.parent
LONG_OPTIONS = sup.LONG_OPTIONS


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="gitos-orchestrator.py", description=__doc__.split("\n")[0])
    ap.add_argument("repo", nargs="?", default=None, help="the repo root (default: the current directory)")
    sup.add_session_options(ap, unit="window")
    ap.add_argument("--no-remote-control", action="store_true",
                    help="do not start the session with Remote Control (default: on, so other machines and orchestrators can reach the window)")
    sup.add_window_option(ap, unit="window")
    a = ap.parse_args(argv)
    a.argv = list(sys.argv[1:] if argv is None else argv)
    sup.check_session_args(ap, a)
    return a


def start_prompt(skill_dir: Path = SKILL_DIR) -> str:
    """One line, no quote marks: the router, what this window is, the first action and the rotation rule."""
    s = Path(skill_dir).as_posix()
    return (f"/gitos resume, managed orchestrator window: started by gitos-orchestrator.py, the operator is here and types in this window. "
            f"The gitos skill is at {s}; read {s}/SKILL.md and open as the orchestrator: read RESUME.md first and fold an unfolded "
            f"sprint/STATE.md into it. This window rotates itself at 75 % of its compaction window after its second compaction: at the end of a turn the harness asks you for a "
            f"one-line notice, a RESUME.md checkpoint and a rotate signal; do exactly that when asked, and never stop in the middle of a turn "
            f"for it. Keep the role marker line as the first line of every reply.")


def resume_prompt(rotation: int, skill_dir: Path = SKILL_DIR) -> str:
    """The prompt of a session that follows a rotation: resume from the checkpoint the session before it wrote."""
    s = Path(skill_dir).as_posix()
    return (f"/gitos resume, managed orchestrator window, a fresh session after rotation {rotation}: the earlier session rotated at its "
            f"context limit (75 % of the window) and checkpointed RESUME.md. The gitos skill is at {s}; read {s}/SKILL.md, then read RESUME.md first, fold an "
            f"unfolded sprint/STATE.md into it, say in one line that this is a fresh window resumed from RESUME.md, and carry on from its "
            f"next action. The same rotation rule holds: when the harness asks at a turn end for a notice, a checkpoint and a rotate "
            f"signal, do exactly that. Keep the role marker line as the first line of every reply.")


def prompt_for(rotation: int) -> str:
    return start_prompt() if rotation == 0 else resume_prompt(rotation)


def preflight(args, env, root: "Path | None", home: "Path | None", platform: str = sys.platform,
              claude_json: "Path | None" = None, claude: "str | None" = None) -> list:
    """Every reason nothing may be launched, one sentence each; [] when the window may start."""
    out = sup.session_preflight(args, env, root, home, platform, claude_json, claude, mode="managed mode")
    if home is None:
        return out
    if not slog.is_gitos_home(home):
        out.append(f"{home} is not a gitos home (no work-orders/ folder, no INDEX.md beside a sprint/ folder): the window's log and lock "
                   "would be written there")
    why = sup.lock_problem(home, ROLE)
    if why:
        out.append(why)
    return out


def resolve_target(repo_arg: "str | None") -> "tuple[Path, Path | None, Path | None]":
    start = Path(repo_arg or Path.cwd()).resolve()
    found = slog.locate(start) if start.is_dir() else None
    if found is None:
        return start, None, None
    home, root = found
    return root, home, root


def launch_window(args, root: Path, env) -> int:
    """--window, after the preflight passed: the driver in a new PowerShell window, with the repaired PATH (and no session markers)."""
    return sup.launch_window(args, root, env, script=Path(__file__), title="gitos orchestrator", label="the managed orchestrator",
                             options=LONG_OPTIONS, drop_env=(*sup.SPRINT_MARKERS, *sup.MANAGED_MARKERS), prog=PROG)


def remote_control_choice(args, row: dict) -> "tuple[bool, str]":
    """Whether the session starts with Remote Control, and where that came from: the flag, then the row's `remote_control: false`, then the built-in (on)."""
    if args.no_remote_control:
        return False, "flag"
    if sup.REMOTE_CONTROL_KEY in row:
        return False, sup.SETTING_SOURCE
    return True, "built-in"


def saved_settings(base, home: "Path | None") -> tuple:
    """The run's values from the flags (`base`, left untouched) over the `orchestrator` row as the file holds it now
    -> (args, sources, remote_control, extra_env, problem). Read at launch and again at each rotation."""
    args = argparse.Namespace(**vars(base))
    row, problem = sup.managed_defaults(home, ROLE) if home is not None else ({}, "")
    sources = sup.apply_defaults(args, row, LONG_OPTIONS)
    remote_control, sources[sup.REMOTE_CONTROL_KEY] = remote_control_choice(args, row)
    extra_env = {compact_restore.DELEGATE_ENV: row[sup.DELEGATE_KEY]} if sup.DELEGATE_KEY in row else None
    return args, sources, remote_control, extra_env, problem


def main(argv=None, env=None, ops_factory=None) -> int:
    base = parse_args(argv)
    env = dict(os.environ if env is None else env)
    _start, home, root = resolve_target(base.repo)
    claude = sup.find_claude(env) if home is not None else None
    env = sup.claude_on_path(env, claude)
    args, sources, remote_control, extra_env, defaults_problem = saved_settings(base, home)
    advisory = sup.path_advisory_line()
    if advisory:
        print(f"{PROG}: {advisory}", file=sys.stderr)
    problems = ([defaults_problem] if defaults_problem else []) + preflight(args, env, root, home, claude=claude)
    if problems:
        for p in problems:
            print(f"{PROG}: {p}", file=sys.stderr)
        print(f"{PROG}: nothing was launched", file=sys.stderr)
        return 2
    if args.window:
        return launch_window(args, root, env)
    ops = (ops_factory or sup.Ops)(root, home, env, claude)
    name = sup.session_name(home, ROLE)
    return sup.ManagedWindow(args, root, home, env, ops, claude, role=ROLE, prompt=prompt_for, sources=sources, prog=PROG, name=name,
                             lock_info={"name": name}, remote_control=remote_control,
                             extra_env=extra_env, reload=lambda: saved_settings(base, home)).run()


if __name__ == "__main__":
    sys.exit(main())
