#!/usr/bin/env python3
"""gitos-assessor.py - run the repo's assessor in a visible Claude window that rotates itself. Standard library only.

    python gitos-assessor.py [REPO] [--assessment] [--autocompact TOKENS] [--effort LEVEL] [--model MODEL] [--add-dir DIR ...]
                             [--max-rotations N] [--window]

Two modes of the one role, never both in one window. SIDE (the default): a read-only ruling window that lives beside sprints, answers only
the asks other sessions send it, records each ruling and keeps `<home>/assessments/RESUME.md`; its session is named `<family id>\u00b7side-assessor`
(`sup.session_name`) so the orchestrator and a sprint can find it. `--assessment`: the operator's whole-direction report, which never runs beside
a sprint (below); named `<family id>\u00b7assessor`. The mode is passed to the session as GITOS_MANAGED_MODE and recorded in the lock with the
session name. Both windows accept messages from other local sessions (`--settings` `crossSessionInbound: accept`).

Run it in a Windows terminal, or add --window to get it in a new visible PowerShell window. It launches an interactive Claude session
in the repo root, the same read-only assessor the operator would open by hand (`references/roles/assessor.md`), and the operator works
in it. The driver only keeps its context healthy: at 75 % of the window after the session's second compaction a rotation is marked pending; at the next turn end
(the `Stop` hook, the session idle) the session writes a one-line notice, checkpoints `<home>/assessments/RESUME.md` (its own resume file:
the assessment folder, the phase, the open questions for the operator, the findings so far; it is never `<home>/RESUME.md`) and writes
`<home>/managed/ROTATE-assessor`; the driver waits until the session's log is still (a reply is never cut), closes it with `/exit` and
starts a fresh session whose prompt says to resume from that file. A due window whose session writes no ROTATE is closed all the same once its turn is proven over and nothing holds it, with a record
of what was running (references/managed.md, Forced close). The operator ends the window by exiting the session. The log is
`<home>/managed/log-assessor.jsonl`; its first line records each effective value and where it came from. Operator guide:
references/managed.md.

In `--assessment` mode the assessor never runs beside a sprint: the launch is refused (exit 2, one sentence) while a sprint runs or
`<home>/sprint/STATE.md` is unfolded, and so is every rotation (the window then ends with exit 1; the checkpoint is already written). The
detection is `sup.sprint_problems`, the rule of the assessor's brief. Side mode skips that check at launch and at every rotation; the guard
against being started from inside a sprint session (the sprint marker in the environment) stays for both (`sup.sprint_env_problems`).

One managed assessor runs per home, of either mode: a second launch is refused (`<home>/managed/LOCK-assessor`, which records `mode` and
`name`; a lock whose process is gone is taken over). The lock is the assessor's own: a managed orchestrator of the same home runs beside it. The session is told it is managed by
GITOS_MANAGED_ROLE=assessor and the driver's pid. The shared parts (claude discovery, the preflight, the launch, the close, the lock) are
in `gitos_supervisor.py`, the sprint driver's own core.

Defaults: --autocompact 500k, --effort medium, --model fable, --max-rotations 20; a row `assessor` of `<home>/managed-defaults.json`
(when that file exists) replaces the first three; the board's Managed windows card (`managed/side-settings.json`: `model`, `effort`) beats
the row in both modes, and a flag beats both. The row and the card are read again at each rotation (values that no longer pass the preflight
keep the ones in use and the log says so). The row's `ultracode: true` (or an effort of `ultracode`) turns the client's ultracode setting on.
The assessor dispatches no worker of its own, so the repo's model-optimization ceiling is not checked against --model. Permission mode
is never passed (the operator's own setting applies) and no permission-bypass flag is ever passed.
Exit status: 0 the operator ended the session, 1 an error, an interruption, a refused rotation or the rotation cap, 2 nothing was launched.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sprint_log as slog  # noqa: E402
import gitos_supervisor as sup  # noqa: E402
import compact_restore  # noqa: E402
import side_ask  # noqa: E402

ROLE = "assessor"
MODE_SIDE, MODE_ASSESSMENT = "side", "assessment"
SIDE_LABEL, ASSESSMENT_LABEL = "side-assessor", "assessor"     # the role part of the session name (`<family id>\u00b7<label>`)
PROG = "gitos-assessor"
DEFAULT_MODEL = "fable"   # the assessor reads at the strongest tier; the orchestrator's default is opus
SKILL_DIR = HERE.parent
LONG_OPTIONS = sup.LONG_OPTIONS


def parse_args(argv=None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="gitos-assessor.py", description=__doc__.split("\n")[0])
    ap.add_argument("repo", nargs="?", default=None, help="the repo root (default: the current directory)")
    ap.add_argument("--assessment", action="store_true",
                    help="the operator's whole-direction assessment window (refused beside a sprint) instead of the default side assessor")
    sup.add_session_options(ap, who="assessor", unit="window", model=DEFAULT_MODEL)
    sup.add_window_option(ap, unit="window")
    a = ap.parse_args(argv)
    a.argv = list(sys.argv[1:] if argv is None else argv)
    sup.check_session_args(ap, a)
    return a


def start_prompt(skill_dir: Path = SKILL_DIR) -> str:
    """One line, no quote marks: the router, what this window is, the first action and the rotation rule (assessment mode)."""
    s = Path(skill_dir).as_posix()
    return (f"/gitos resume, managed assessor window: started by gitos-assessor.py, the operator is here and types in this window. "
            f"The gitos skill is at {s}. Read {s}/SKILL.md and open as the assessor ({s}/references/roles/assessor.md). The operator names "
            f"the focus, or it is the whole project against its goal. If assessments/RESUME.md exists and says an assessment is in "
            f"progress, ask the operator in one line whether to continue it. That file is your own resume file, not an earlier report. "
            f"This window rotates itself at 75 % of its compaction window after its second compaction. At the end of a turn the harness asks you for a one-line notice, an "
            f"assessments/RESUME.md checkpoint and a rotate signal. Do exactly that when asked, and never stop in the middle of a turn for "
            f"it. Stay read-only. Keep the role marker line as the first line of every reply.")


def resume_prompt(rotation: int, skill_dir: Path = SKILL_DIR) -> str:
    """The prompt of a session that follows a rotation: resume from the checkpoint the session before it wrote (assessment mode)."""
    s = Path(skill_dir).as_posix()
    return (f"/gitos resume, managed assessor window, a fresh session after rotation {rotation}. The earlier session rotated at its "
            f"context limit (75 % of the window) and checkpointed assessments/RESUME.md. The gitos skill is at {s}. Read {s}/SKILL.md and the assessor "
            f"brief. Then read assessments/RESUME.md first. It holds the assessment folder, the phase, the open questions for the operator and the "
            f"findings so far. Say in one line that this is a fresh window resumed from it, and carry on from its phase. Do not open "
            f"earlier reports. The same rotation rule holds. When the harness asks at a turn end for a notice, a checkpoint and a rotate "
            f"signal, do exactly that. Stay read-only. Keep the role marker line as the first line of every reply.")


SIDE_MARKER = "[gitos \u00b7 assessor \u00b7 <phase>]. The phase is read while framing or maintaining, ask while answering, write while recording"
SIDE_RULES = ("This is the side assessor: you are read-only, you rule only on what you are asked and you never volunteer a direction report. "
              "Asks reach you as messages that start GITOS-ASK from other sessions. Answer each by SendMessage to its reply-to session as a "
              "GITOS-RULING (SIGNED, RULED x, REFUSED, OWNER or NEED fact) with Serves, Checked by me and Bounds. Record the ruling first "
              "with python {s}/scripts/side_assessor.py record-ruling {h} FILE. A question outside the goal directives, and every project-wide "
              "decision, belongs to the owner: answer OWNER. The message shapes are the docstring of {s}/scripts/side_assessor.py. "
              "The ruling header line ends at read=<sha>: put any remark in a section, and run verify-ruling on the exact text you send. ")
SIDE_ROTATION = ("This window rotates itself at 75 % of its compaction window after its second compaction. At the end of a turn the harness asks you for a one-line notice, an "
                 "assessments/RESUME.md checkpoint and a rotate signal. Do exactly that when asked, and never stop in the middle of a turn for "
                 "it. Keep assessments/RESUME.md to live state and pointers (about 100 lines, edited in place at a checkpoint, each short-term "
                 "note ending in an until). Write only that file and the ruling record. ")


def keeper_hand_on(home: "Path | None") -> str:
    """The memory keeper's check for the assessor role and the live directives that apply to it, one line (WO-203); "" with no home."""
    try:
        import upkeep
        return " " + upkeep.hand_on(Path(home), "assessor") if home is not None else ""
    except Exception:
        return ""


def side_start_prompt(name: str = "", home: "Path | None" = None, skill_dir: Path = SKILL_DIR) -> str:
    """One line, no quote marks: what the side window is, its two-tier load (a first framing, or the maintenance load) and its rules."""
    s, h = Path(skill_dir).as_posix(), (Path(home).as_posix() if home else "<home>")
    return (f"/gitos resume, managed assessor window (side mode): started by gitos-assessor.py{f', this session is named {name}' if name else ''}. "
            f"The gitos skill is at {s}. Read {s}/SKILL.md and the assessor brief ({s}/references/roles/assessor.md). " + SIDE_RULES.format(s=s, h=h) +
            f"LOAD: do a first framing in any of these cases. assessments/RESUME.md is missing or does not parse. Its framed date is over 14 days old. A goal "
            f"source changed (its fp: fingerprint differs). Or assessments/RESUME.md holds a reframe requested line. For a first framing, read the brain, HANDOFF and the goal sources. "
            f"Goal sources: {h}/goal-sources.json when it exists, the brain decisions and concepts, and the plan, roadmap, map or acceptance documents they link "
            f"to. Also read the open orders and the rulings record ({h}/assessments/rulings/). Search its ## RL- lines and read only the blocks you need, never a month file whole. Then write assessments/RESUME.md with these sections. First comes Framing "
            f"(one line per goal source: id, path, fp:<12 hex> and the framed date). Then come Goal now (at most 8 lines), Open asks, Live rulings (an "
            f"index), Notes and Pointers. If none of those cases holds, do the maintenance load. Read assessments/RESUME.md. Check it against the goal sources, the "
            f"directives and what has landed since. Read only what changed, update the file and carry on. " + SIDE_ROTATION + keeper_hand_on(home).lstrip() +
            (" " if home is not None else "") +
            f"Keep the role marker line as the first line of every reply: {SIDE_MARKER}.")


def side_resume_prompt(rotation: int, name: str = "", home: "Path | None" = None, skill_dir: Path = SKILL_DIR) -> str:
    """The prompt of a side window that follows a rotation: the maintenance load, from the checkpoint the session before it wrote."""
    s, h = Path(skill_dir).as_posix(), (Path(home).as_posix() if home else "<home>")
    return (f"/gitos resume, managed assessor window (side mode), a fresh session after rotation {rotation}{f', named {name}' if name else ''}. "
            f"The earlier session rotated at its context limit (75 % of the window) and checkpointed assessments/RESUME.md. The gitos skill is at {s}. Read "
            f"{s}/SKILL.md and the assessor brief. Then do the maintenance load: read assessments/RESUME.md first, and check it against the goal "
            f"sources and what has landed since. Do no first framing unless a goal source changed or the file asks for one. Read only what changed. "
            f"Say in one line that this is a fresh window resumed from it and carry on with its open asks. " + SIDE_RULES.format(s=s, h=h) +
            SIDE_ROTATION + keeper_hand_on(home).lstrip() + (" " if home is not None else "") +
            f"Keep the role marker line as the first line of every reply: {SIDE_MARKER}.")


def prompt_for(rotation: int, assessment: bool = False, name: str = "", home: "Path | None" = None) -> str:
    if assessment:
        return start_prompt() if rotation == 0 else resume_prompt(rotation)
    return side_start_prompt(name, home) if rotation == 0 else side_resume_prompt(rotation, name, home)


def preflight(args, env, root: "Path | None", home: "Path | None", platform: str = sys.platform,
              claude_json: "Path | None" = None, claude: "str | None" = None) -> list:
    """Every reason nothing may be launched, one sentence each; [] when the window may start."""
    out = sup.session_preflight(args, env, root, home, platform, claude_json, claude, mode="managed mode", ceiling_check=False)
    if home is None:
        return out
    if not slog.is_gitos_home(home):
        out.append(f"{home} is not a gitos home (no work-orders/ folder, no INDEX.md beside a sprint/ folder): the window's log and lock "
                   "would be written there")
    out.extend(sup.sprint_problems(home, env) if args.assessment else sup.sprint_env_problems(env))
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
    return sup.launch_window(args, root, env, script=Path(__file__), title="gitos assessor", label="the managed assessor",
                             options=LONG_OPTIONS, drop_env=(*sup.SPRINT_MARKERS, *sup.MANAGED_MARKERS), prog=PROG)


def saved_settings(base, home: "Path | None") -> tuple:
    """The run's values from the flags (`base`, left untouched) over the board's card and the `assessor` row as they stand now
    -> (args, sources, problem). Read at launch and again at each rotation."""
    args = argparse.Namespace(**vars(base))
    row, defaults_problem = sup.managed_defaults(home, ROLE) if home is not None else ({}, "")
    sources = sup.apply_defaults(args, row, LONG_OPTIONS)
    if home is not None:
        card = side_ask.settings_full(home)[0]
        for key in ("model", "effort"):
            if card.get(key) and sources.get(key) != "flag":
                setattr(args, key, card[key])
                sources[key] = "board setting"
        if card.get(sup.ULTRACODE_KEY) and sources.get("effort") != "flag":
            args.ultracode, sources[sup.ULTRACODE_KEY] = True, "board setting"
    return args, sources, defaults_problem


def main(argv=None, env=None, ops_factory=None) -> int:
    base = parse_args(argv)
    env = dict(os.environ if env is None else env)
    _start, home, root = resolve_target(base.repo)
    claude = sup.find_claude(env) if home is not None else None
    env = sup.claude_on_path(env, claude)
    args, sources, defaults_problem = saved_settings(base, home)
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
    mode = MODE_ASSESSMENT if args.assessment else MODE_SIDE
    name = sup.session_name(home, ASSESSMENT_LABEL if args.assessment else SIDE_LABEL)
    if mode == MODE_SIDE:
        compact_restore.set_quiet(home, ROLE, True, "side assessor starts quiet")
    ops = (ops_factory or sup.Ops)(root, home, env, claude)

    def reload() -> tuple:
        fresh, fresh_sources, problem = saved_settings(base, home)
        return fresh, fresh_sources, None, {compact_restore.MANAGED_MODE_ENV: mode}, problem

    return sup.ManagedWindow(args, root, home, env, ops, claude, role=ROLE, prompt=lambda n: prompt_for(n, args.assessment, name, home),
                             sources=sources, prog=PROG, name=name, lock_info={"mode": mode, "name": name},
                             extra_env={compact_restore.MANAGED_MODE_ENV: mode}, reload=reload,
                             rotation_problems=(lambda: sup.sprint_problems(home, env)) if args.assessment else (lambda: sup.sprint_env_problems(env))).run()


if __name__ == "__main__":
    sys.exit(main())
