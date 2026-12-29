"""Dispatch-boundary tier gate: refuse an unrouted subagent dispatch, in Claude.

See references/model-optimization.md, *The dispatch requirement*. The tier policy chooses a
model/effort pair per task; this is the mechanism at the boundary where that choice must hold.

WHY A HOOK AND NOT A DIRECTIVE. The obligation has to bind the TOOL, not the role. A mechanism
keyed to "the orchestrator dispatches" misses every sub-dispatch by construction: a dispatched
worker is a full agent with the dispatch tool available, and a measured sub-dispatch went out
with neither component set while the worker was executing an order about unfailable assertions.
The client's tool-call event binds the tool, so it reaches the orchestrator, the worker, and an
agent three levels down, identically.

THE DECISION CHANNEL, AND WHY THIS NEVER BLOCKS BY ACCIDENT. On the tool-call event a refusal
is a JSON object on stdout; a nonzero exit ALSO refuses. So this gate speaks only through
stdout and ALWAYS exits 0: a crash, an absent engine, an unreadable configuration or an
unparseable announcement print nothing and the dispatch proceeds. The entry is registered
WITHOUT `onFailure: "block"` and WITHOUT `async` - the first would turn a broken gate into a
refusal, and an async hook's decision fields are documented as having no effect at all, so an
async "gate" is not a gate. A gate that blocks deliberately must be exact about when, which
means every unknown resolves to allow.

IT NEVER SAYS "allow" EITHER. A pass prints nothing. An explicit allow would bypass the rest of
the permission system, which this has no standing to do - it has one question to answer, and
"no opinion" is the honest answer to every other one.

TWO STRENGTHS, AND THE DIFFERENCE MATTERS. Presence of a model/effort pair proves a route was
TYPED, not that it matches the tier the work-order derives. So:

  * THE FLOOR, always on, no configuration required: both components must be set. This is the
    measured defect - a dispatch with a model and no effort key at all, and one with neither.
    One exception, read from the repo's mapping: a model its catalog records as having no
    effort levels, routed with effort `default`, is complete with the model alone.
  * THE MAPPING FLOOR, on whenever optimization is enabled and the repo has a claude mapping,
    with no receipt and no opt-in: the pair must be one the mapping uses, and must be a legitimate
    worker under the lead's pair by `worker_refusal`: the pair the client reports, else the
    mapping's recorded lead (ceiling). Optimization off, or no claude mapping, is exactly the
    presence floor above.
  * THE TIER BINDING, on only where an operator DELIBERATELY ASKED for it (see BINDING_KEY) AND
    the repo has a tier to bind to (optimization enabled): the pair must match a routing
    RECEIPT that `select` authorized. A receipt is single-use and short-lived, because a stale
    receipt that authorizes every later dispatch is an assertion that cannot go red - see
    .gitos/brain/wiki/concepts/assertions-that-cannot-go-red.md.

`enabled` IS NOT CONSENT TO THE BINDING. `enabled: true` means "route dispatches by tier"; it
never meant "refuse a dispatch that lacks a receipt". Reading it as the second turned a routing
preference into a hard gate that nothing in the workflow supplies receipts for, and every
correctly routed dispatch in an enabled repo was refused. The binding is therefore its own
opt-in, and an ABSENT opt-in is OFF - every repo that installed the gate before the opt-in
existed has no such key, so reading absence as on would refuse all of their dispatches again.

A DUE ROTATION is the one other refusal: while a rotation of the window is due, the lead starts no new agent and no new
workflow (`compact_restore.rotation_refusal`). It reads no model or effort, and it fails open like the rest.

WHAT THIS DOES NOT COVER, stated rather than implied:
  * CLAUDE ONLY. The tool-call event is a Claude Code surface. A Codex session never runs this,
    so there the requirement is prose and nothing refuses a violation.
  * DEFEATABLE BY CONFIGURATION. `disableAllHooks` in any settings file, and
    `allowManagedHooksOnly` in a managed organization, switch hooks off; an operator report
    names `--bare` as a third, which the published hooks page does not confirm. A strong
    guardrail, not a proof.
  * REPO SCOPE DOES NOT REACH OTHER REPOS. A gate written into a repo's committed settings is
    blind to every session outside it. The machine-wide install is the layer that covers those.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

TOOL = "Agent"
WORKFLOW_TOOL = "Workflow"          # judged for a due rotation only; it never reaches the model and effort floor
EVENT = "PreToolUse"
# A full-context fork inherits the lead's pair and `select` refuses to route one, so demanding a
# route for a fork would redden on correct behaviour.
INHERITING_TYPES = ("fork",)
RECEIPT_SCHEMA = 1
# Short enough that a receipt cannot outlive the turn that earned it, long enough that composing
# a real dispatch after `select` does not race the clock.
RECEIPT_TTL_SECONDS = 900
# A receipt issued "in the future" means the clock moved, not that the route is fresher than it
# is. Small tolerance for an unsynchronized clock; beyond it the receipt is not evidence.
RECEIPT_SKEW_SECONDS = 60
RECEIPT_PREFIX = "gitos-dispatch-receipt-"
# The allowed-dispatch record: one JSON line per Agent call the gate let through, newest last.
LOG_PREFIX = "gitos-dispatch-log-"
LOG_KEEP = 200
# THE BINDING OPT-IN: a top-level key of the repo's optimization setting, honoured only when it
# is exactly JSON `true`. Absent, `false`, a string, a number - all OFF. Nothing writes it; an
# operator who wants the receipt round trip enforced sets it by hand.
BINDING_KEY = "dispatch_binding"


def binding_requested(config):
    """Whether the tier binding applies under this (validated) optimization setting.

    BOTH conditions, and neither implies the other: optimization enabled (there is a tier to
    bind to) AND the separate opt-in set to exactly `true` (an operator asked for receipts).
    `enabled` alone is a routing preference, not consent to refuse unreceipted dispatches.
    """
    return config.get("enabled") is True and config.get(BINDING_KEY) is True


def _engine():
    """This engine's optimization helper, loaded from beside this file BY PATH, or None.

    By path rather than by `import` so it resolves the same however this script was reached.
    None means the tier binding cannot run at all - the floor below needs no configuration and
    stays on regardless, which is the point of having a floor.
    """
    path = Path(__file__).resolve().parent / "model_optimization.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location("_gitos_guard_model_optimization", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception:
        return None


def _restore():
    """`compact_restore.py`, loaded from beside this file by path. Raises when it cannot be."""
    path = Path(__file__).resolve().parent / "compact_restore.py"
    spec = importlib.util.spec_from_file_location("_gitos_guard_compact_restore", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rotation_refusal(payload):
    """What `compact_restore.rotation_refusal` says of this call, or None, also when it cannot be asked."""
    try:
        return _restore().rotation_refusal(payload)
    except Exception:
        return None


def receipt_path(root):
    """Where this repo's routing receipt lives: OUTSIDE the repo, in the per-user temp dir.

    Outside on purpose. A receipt is a single-use token for one dispatch in one session - it is
    not repo content, must never travel in a commit, and keeping it out of the tree means no
    `.gitignore` line to lay and nothing for a clone to arrive holding. Keyed by a digest of
    the resolved root so two checkouts never read each other's token.
    """
    digest = hashlib.sha256(str(Path(root).resolve()).encode("utf-8")).hexdigest()
    return Path(tempfile.gettempdir()) / f"{RECEIPT_PREFIX}{digest[:16]}.json"


def log_path(root):
    """Where this repo's allowed-dispatch record lives: beside `receipt_path`, for its reason.

    Outside the repo and keyed by the same root digest, so it never travels in a commit and two
    checkouts never share a record. A temp file can vanish; the record is a sample, not history.
    """
    digest = hashlib.sha256(str(Path(root).resolve()).encode("utf-8")).hexdigest()
    return Path(tempfile.gettempdir()) / f"{LOG_PREFIX}{digest[:16]}.jsonl"


def log_dispatch(payload):
    """Append one record for an ALLOWED Agent call, keeping the last LOG_KEEP. -> True if written.

    Never raises: this is bookkeeping beside a gate, and any failure here must leave the dispatch
    alone. `inherit` stands for a component no pair named. The reason a tier was chosen is not
    known at this boundary and is not recorded.
    """
    try:
        if not isinstance(payload, dict) or payload.get("tool_name") != TOOL:
            return False
        root = payload.get("cwd")
        if not isinstance(root, str) or not root:
            return False
        tool_input = payload.get("tool_input")
        tool_input = tool_input if isinstance(tool_input, dict) else {}

        def named(value):
            return value.strip() if isinstance(value, str) and value.strip() else "inherit"

        record = {"ts": time.time(), "session": named(payload.get("session_id")),
                  "model": named(tool_input.get("model")),
                  "effort": named(tool_input.get("effort")),
                  "subagent_type": named(tool_input.get("subagent_type"))}
        path = log_path(root)
        lines = []
        if path.is_file():
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        lines.append(json.dumps(record, ensure_ascii=False))
        with open(path, "w", encoding="utf-8", newline="\n") as stream:
            stream.write("\n".join(lines[-LOG_KEEP:]) + "\n")
        return True
    except Exception:
        return False


def write_receipt(root, value):
    path = receipt_path(root)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return path


def read_receipt(root):
    """-> (receipt, None) or (None, reason). A reason is a refusal, never an exception."""
    path = receipt_path(root)
    if not path.exists():
        return None, "no routing receipt exists for this repo"
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        return None, f"the routing receipt could not be read ({type(exc).__name__})"
    if not isinstance(value, dict) or value.get("schema_version") != RECEIPT_SCHEMA:
        return None, "the routing receipt is not a receipt this engine wrote"
    for key in ("tier", "model", "effort"):
        if not isinstance(value.get(key), str) or not value[key].strip():
            return None, f"the routing receipt carries no {key}"
    if not isinstance(value.get("uses_remaining"), int):
        return None, "the routing receipt carries no use count"
    if not isinstance(value.get("issued_at"), (int, float)):
        return None, "the routing receipt carries no issue time"
    return value, None


def receipt_status(value, now=None):
    """Whether a well-formed receipt may still authorize a dispatch. -> None, or a reason.

    THE TWO WAYS A RECEIPT GOES STALE, and both are the whole reason a receipt is safe to bind
    to. SINGLE USE: `select` authorizes one dispatch, so the second dispatch behind one receipt
    is unauthorized even though the token on disk looks valid. EXPIRY: a route derived from a
    session baseline that an announced change may since have invalidated is not evidence after
    its window. Without these a receipt is exactly the assertion that cannot go red - it would
    sit on disk approving every later dispatch, including the mis-tiered one.
    """
    now = time.time() if now is None else now
    if value["uses_remaining"] <= 0:
        return "its routing receipt was already spent on an earlier dispatch (receipts are single-use)"
    age = now - float(value["issued_at"])
    if age > RECEIPT_TTL_SECONDS:
        return (f"its routing receipt expired {int(age - RECEIPT_TTL_SECONDS)}s ago "
                f"(receipts last {RECEIPT_TTL_SECONDS}s)")
    if age < -RECEIPT_SKEW_SECONDS:
        return "its routing receipt is dated in the future. The clock moved, so the receipt is not evidence"
    return None


def deny(reason):
    reason = f"gitos dispatch_guard: {reason}"
    return {"hookSpecificOutput": {"hookEventName": EVENT, "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


ADVICE = ("Derive the tier from the work-order's countable properties "
          "(references/model-optimization.md, *Mapping + ceiling*), then pass BOTH `model` and "
          "`effort` on the dispatch. This binds the tool, so it applies to a sub-dispatch too. "
          "A full-context fork inherits the lead and is exempt.")


# The Agent tool's `model` accepts only these aliases, while a mapping may record the full id
# (`claude-opus-5-5`). Spelling is not routing: the alias and an id of its family are one model.
CLAUDE_ALIASES = ("opus", "sonnet", "haiku", "fable")


def model_family(name):
    """`claude-opus-5-5` -> `opus`; an alias -> itself; anything else -> None."""
    n = name.strip().lower()
    if n in CLAUDE_ALIASES:
        return n
    parts = n.split("-")
    if len(parts) >= 2 and parts[0] == "claude" and parts[1] in CLAUDE_ALIASES:
        return parts[1]
    return None


def same_model(requested, recorded):
    """Whether a dispatch's model is the one a receipt authorized.

    Exact match, or an alias against a full id OF THAT FAMILY (the only form the Agent tool can
    send). Two full ids must still match exactly: `claude-opus-4` is not `claude-opus-5-5`.
    What an alias resolves to is the client's, and this gate cannot observe it.
    """
    a, b = requested.strip(), recorded.strip()
    if a == b:
        return True
    # A trailing context-window suffix (`opus[1m]`) names the same model with a larger window, not another model.
    a, b = re.sub(r"\[[^\]]*\]$", "", a).strip(), re.sub(r"\[[^\]]*\]$", "", b).strip()
    if a == b:
        return True
    if a.lower() in CLAUDE_ALIASES or b.lower() in CLAUDE_ALIASES:
        fa, fb = model_family(a), model_family(b)
        return fa is not None and fa == fb
    return False


def effort_not_applicable(model, root, engine):
    """Whether a dispatch of `model` with no effort is a complete route in this repo.

    True only when the repo's Claude mapping routes a choice to this model with effort
    `default` AND its catalog records the model as having no effort levels at all. The
    client's model configuration page lists the models that support effort and says models
    not listed "do not support effort"; for such a model there is no effort to pass, so the
    floor's "both components" cannot be met by a correct route. Everything else - no engine,
    no home, no mapping, another model, a model that has levels - keeps the floor's refusal.
    """
    if engine is None or not isinstance(root, str) or not Path(root).is_dir():
        return False
    try:
        home = engine.home_path(root)
        if not home.is_dir():
            return False
        mapping = engine.load_config(home)["harnesses"].get("claude")
        if not isinstance(mapping, dict):
            return False
        models = mapping["catalog"]["models"]
        return any(choice["effort"] == "default" and
                   engine.has_no_effort_levels(models.get(choice["model"])) and
                   same_model(model, choice["model"])
                   for choice in mapping["choices"].values())
    except Exception:
        return False


def reported_lead(payload, engine, home):
    """The pair the client reports for the lead of the session making this call, or None.

    A call the main session makes carries the session's own `model` and `effort`. A call from inside a
    subagent carries the subagent's, so the lead is then what the currency hook last recorded for this
    same session; a main-session call with no `model` lays its own effort over that pair. Anything else
    is no report, and the recorded ceiling stands in. Only the five effort levels count.
    """
    if not isinstance(payload, dict):
        return None
    model = payload.get("model")
    main_session = not payload.get("agent_id")
    effort = None
    if main_session:
        effort = engine.announced_session_effort(payload)
        if effort is None and "effort" not in payload:
            effort = engine.harness_env_effort()
        effort = effort if effort in engine.EFFORT_LEVELS else None
        if isinstance(model, str) and model.strip():
            return {"model": model.strip(), "effort": effort}
    seen = engine.load_seen(home)
    session = payload.get("session_id")
    if not (seen and session and seen.get("session") == session):
        return None
    return {**seen, "effort": effort} if effort else seen


def mapping_refusal(config, engine, model, effort, payload=None, home=None):
    """The mapping floor. -> None, or the reason a pair is refused, once optimization is enabled.

    Needs no receipt and no opt-in: the repo's own mapping already says which pairs are routable.
    (a) A pair no choice of the claude mapping uses was not derived from any tier. (b) A pair
    that the mapping does use is still refused when it is not a legitimate worker under the
    lead's pair, by the same `worker_refusal` rule `select` applies. The lead's pair is the one the
    client reports (`reported_lead`); the recorded ceiling stands in only where there is none, or
    where its model is not one the order knows. No claude mapping means no opinion: there is
    nothing to judge against.
    """
    mapping = (config.get("harnesses") or {}).get("claude")
    if not isinstance(mapping, dict):
        return None
    choices = mapping["choices"]
    choice = next((c for c in choices.values()
                   if c["effort"] == effort and same_model(model, c["model"])), None)
    if choice is None:
        return (f"this dispatch requests {model}/{effort}, which no choice of this repo's claude "
                f"mapping uses, so it was not derived from any tier. {ADVICE}")
    ceiling = choices[mapping["ceiling"]]
    seen = None
    if home is not None:
        try:
            seen = reported_lead(payload, engine, home)
        except Exception:
            seen = None                     # no report is today's judgement, never a crash
    lead_model, lead_effort, reported = engine.judged_lead(seen, ceiling)
    refusal = engine.worker_refusal(
        choice, lead_model, lead_effort, ceiling,
        engine.has_no_effort_levels(mapping["catalog"]["models"].get(choice["model"])))
    if refusal is not None:
        how = "the pair Claude Code reports" if reported else "the mapping's recorded lead"
        return (f"this dispatch requests {model}/{effort}, which is not a legitimate worker under "
                f"the lead {lead_model}/{lead_effort or 'effort not reported'} ({how}): {refusal}. Dispatch a tier below the lead.")
    return None


def passing_pairs(payload, engine=None) -> str:
    """The pairs a refused caller can send instead, by tier. -> a sentence to append, or "". Never raises.

    Each mapped choice is put to `mapping_refusal` as the caller would send it, so the list and the
    refusal cannot disagree. "" wherever a list could not promise a pass: optimization off, no claude
    mapping, the binding on (a receipt then decides), no passing choice, or anything unreadable.
    """
    try:
        engine = _engine() if engine is None else engine
        home = engine.home_path(payload["cwd"])
        config = engine.load_config(home)
        if config.get("enabled") is not True or binding_requested(config):
            return ""
        mapping = config["harnesses"]["claude"]
        entries = []
        for tier in engine.TIERS:
            shown = []
            for name in engine.tier_choices(mapping, tier):
                choice = mapping["choices"][name]
                # The engine's family name also drops a context suffix (`sonnet[1m]`), which the Agent tool does not take.
                model, effort = engine.model_family(choice["model"]) or choice["model"], choice["effort"]
                if mapping_refusal(config, engine, model, effort, payload, home) is None:
                    effortless = effort == "default" and engine.has_no_effort_levels(
                        mapping["catalog"]["models"].get(choice["model"]))
                    shown.append(f"{model} (no effort)" if effortless else f"{model}/{effort}")
            if shown:
                entries.append(f"{tier} {' or '.join(shown)}")
        return f" Pairs that pass here, by tier: {'; '.join(entries)}." if entries else ""
    except Exception:
        return ""


def decide(payload, engine=None, now=None):
    """The one decision. -> a deny document, or None meaning "no opinion, proceed".

    Every branch that cannot establish a violation returns None. That asymmetry is deliberate:
    this gate's cost of a false refusal is a blocked dispatch an operator did nothing wrong to
    earn, and its cost of a missed one is the staleness that preceded it.
    """
    if not isinstance(payload, dict):
        return None
    # A DUE ROTATION, before anything that could let the call through: the lead's own calls only (a worker's carry `agent_id`;
    # `agent_type` is never judged, since a lead started with an agent type carries one too). No passing pairs: none would pass.
    if payload.get("tool_name") in (TOOL, WORKFLOW_TOOL) and not payload.get("agent_id"):
        reason = rotation_refusal(payload)
        if reason:
            return deny(reason)
    # BLAST RADIUS. A gate that reaches past its own tool is a defect in itself, so anything
    # that is not this tool's call is none of this gate's business.
    if payload.get("tool_name") != TOOL:
        return None
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    if tool_input.get("subagent_type") in INHERITING_TYPES:
        return None

    def routed(key):
        value = tool_input.get(key)
        return isinstance(value, str) and bool(value.strip())

    # THE FLOOR. Detected by KEY PRESENCE, which is what the announcement makes possible: the
    # requested effort appears in the tool input only when one was set, so a half-routed
    # dispatch is distinguishable from a routed one rather than being guessed at from a value.
    missing = [key for key in ("model", "effort") if not routed(key)]
    # The one exception: a model with no effort levels, routed so by this repo's mapping. The
    # engine is loaded only for this case, so the floor stays configuration-free otherwise.
    effortless = False
    if missing == ["effort"]:
        engine = _engine() if engine is None else engine
        effortless = effort_not_applicable(tool_input["model"].strip(), payload.get("cwd"), engine)
        if effortless:
            missing = []
    if missing:
        named = " and ".join(f"`{key}`" for key in missing)
        return deny(f"this dispatch sets no {named}, so no task tier was chosen for it - it "
                    f"inherits the lead's pair, which is the ceiling. {ADVICE}"
                    f"{passing_pairs(payload, engine)}")

    # THE MAPPING FLOOR, and then THE TIER BINDING. Both need the engine and the repo's setting;
    # the first applies whenever optimization is enabled, the second only where an operator opted
    # in AND there is a tier to bind to. A repo with optimization off has no mapping to judge
    # against and no `select` decision to compare with; a repo with it on but no opt-in asked to
    # be ROUTED, not to have unreceipted dispatches refused. Either way the presence floor above
    # already refuses the measured defect. Off has never meant "spend the ceiling by default",
    # and the floor is what makes that true.
    engine = _engine() if engine is None else engine
    if engine is None:
        return None
    root = payload.get("cwd")
    if not isinstance(root, str) or not Path(root).is_dir():
        return None
    try:
        home = engine.home_path(root)
        if not home.is_dir():
            return None
        config = engine.load_config(home)
        if config.get("enabled") is True:
            reason = mapping_refusal(config, engine, tool_input["model"].strip(),
                                     "default" if effortless else tool_input["effort"].strip(),
                                     payload, home)
            if reason is not None:
                return deny(reason + passing_pairs(payload, engine))
        if not binding_requested(config):
            return None
    except Exception:
        return None

    value, reason = read_receipt(root)
    if value is None:
        return deny(f"the tier binding is switched on here (`{BINDING_KEY}: true`) and {reason}. "
                    f"So nothing establishes that "
                    f"this pair is the tier this work needs. A typed pair proves a route was "
                    f"written down, not that it was derived. Run `select`. Record its "
                    f"dispatch-ready decision with `dispatch_guard.py record`. Then dispatch.")
    stale = receipt_status(value, now)
    if stale is not None:
        return deny(f"this dispatch is not authorized: {stale}. Re-run `select` for THIS "
                    f"dispatch and record the decision again. A receipt that outlived its "
                    f"dispatch would authorize every later one, including a mis-tiered one.")
    pair = (tool_input.get("model").strip(),
            "default" if effortless else tool_input.get("effort").strip())
    if not same_model(pair[0], value["model"]) or pair[1] != value["effort"]:
        return deny(f"this dispatch requests {pair[0]}/{pair[1]}, but the recorded route for "
                    f"tier `{value['tier']}` is {value['model']}/{value['effort']}. Dispatch "
                    f"the pair `select` authorized, or re-derive the tier and re-run `select`.")
    # Authorized - and therefore SPENT. Consumed on the pass path, so the next dispatch needs
    # its own decision. A failed write is swallowed: a token that cannot be spent must not
    # become a refusal.
    try:
        write_receipt(root, {**value, "uses_remaining": value["uses_remaining"] - 1})
    except OSError:
        pass
    return None


def hook_command(stream):
    """The client-event entry point. ALWAYS returns 0; stdout carries a refusal or nothing.

    The broad guard is the gate's fail-open half and is not laxity: this string is committed
    into repos and the engine beside it can be older, newer or absent, so anything it cannot
    decide must leave the dispatch alone.
    """
    try:
        payload = json.loads(stream.read() or "null")
        decision = decide(payload)
        if decision is not None:
            print(json.dumps(decision, ensure_ascii=False))
        else:
            log_dispatch(payload)
    except Exception as exc:
        print(f"gitos dispatch_guard: inert - {type(exc).__name__}: {exc}", file=sys.stderr)
    return 0


# --------------------------------------------------------------------------- registration
# SELF-LOCATING, for the same reason the currency hook's bootstrap is: the file it lands in is
# COMMITTED, so an absolute path would be one machine's truth travelling to every clone. It
# calls the entry point DIRECTLY rather than through the argument parser, so an engine with no
# such entry point raises and is swallowed instead of a parser exiting nonzero - and on this
# event a nonzero exit is a refused dispatch.
HOOK_BOOTSTRAP = (
    "import importlib.util, pathlib, sys\n"
    "try:\n"
    "    p = pathlib.Path.home() / '.claude/skills/gitos/scripts/dispatch_guard.py'\n"
    "    spec = importlib.util.spec_from_file_location('gitos_dispatch_guard', p)\n"
    "    guard = importlib.util.module_from_spec(spec)\n"
    "    spec.loader.exec_module(guard)\n"
    "    guard.hook_command(sys.stdin)\n"
    "except BaseException:\n"
    "    pass\n"
)
HOOK_MATCHERS = {EVENT: f"{TOOL}|{WORKFLOW_TOOL}"}


def hook_entry():
    """The one entry this gate registers.

    NEITHER `async` NOR `onFailure` IS SET, and both omissions are load-bearing. An async
    hook's `permissionDecision` is documented as having no effect, so an async gate silently
    stops being a gate. `onFailure: "block"` would make the gate's own breakage a refusal,
    which is precisely the accidental block this design exists to rule out.
    """
    engine = _engine()                     # the one interpreter choice all four hook writers share (WO-166)
    command, args = engine.hook_python(["-c", HOOK_BOOTSTRAP]) if engine else (sys.executable or "python",
                                                                               ["-I", "-c", HOOK_BOOTSTRAP])
    return {"type": "command", "command": command, "args": args,
            "statusMessage": "gitos dispatch_guard: every dispatch names a task tier"}


def ensure_hook(root, engine=None):
    """Register this gate in `<root>/.claude/settings.json`. -> (status, detail).

    REUSES the optimization helper's writer rather than carrying a second one: that writer is
    parameterized by entry and events exactly so a sibling gate passes two arguments instead of
    copying it, and it registers BESIDE whatever it finds without losing either hook. An entry of
    this gate still matched on the dispatch tool alone has its matcher widened in place.
    """
    engine = _engine() if engine is None else engine
    if engine is None:
        return "skipped", "model_optimization.py not found beside dispatch_guard.py"
    status, detail = engine.ensure_settings_hook(root, entry=hook_entry(), matchers=HOOK_MATCHERS)
    if status == "skipped":
        return status, detail
    try:
        widened = _restore()._widen_matcher(root, engine, EVENT, hook_entry(), (TOOL,), HOOK_MATCHERS[EVENT])
    except Exception as exc:
        return status, f"{detail}. An older matcher was not widened ({type(exc).__name__})"
    return ("appended", f"matcher widened to {HOOK_MATCHERS[EVENT]}") if widened else (status, detail)


def receipt_from_select(decision, uses=1):
    """Turn a `select` decision into a receipt. Raises ValueError on anything else.

    The receipt is derived from the HELPER'S decision, never from flags a caller types, which
    is what makes it evidence of a route rather than a second place to assert one. Only
    `dispatch-ready` qualifies: blocked and recommendation-only are refusals, and
    recommendation-only in particular means no certified optimized dispatch.
    """
    if not isinstance(decision, dict):
        raise ValueError("a select decision must be a JSON object")
    status = decision.get("status")
    if status != "dispatch-ready":
        raise ValueError(f"select returned {status!r}. Only a dispatch-ready decision "
                         f"authorizes a dispatch")
    requested = decision.get("requested")
    if not isinstance(requested, dict) or not isinstance(requested.get("model"), str) \
            or not isinstance(requested.get("effort"), str):
        raise ValueError("the select decision names no requested model/effort pair")
    tier = decision.get("tier")
    if not isinstance(tier, str) or not tier.strip():
        raise ValueError("the select decision names no tier")
    if not isinstance(uses, int) or uses < 1:
        raise ValueError("a receipt must authorize at least one dispatch")
    session = decision.get("session")
    return {"schema_version": RECEIPT_SCHEMA, "tier": tier,
            "model": requested["model"], "effort": requested["effort"],
            "session_id": session.get("session_id") if isinstance(session, dict) else None,
            "issued_at": time.time(), "uses_remaining": uses}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Dispatch-boundary tier gate (Claude only).")
    parser.add_argument("command", choices=("hook", "record", "show", "install", "install-user"))
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--select", help="a `select` decision JSON file, or - for stdin. "
                                        "Only a dispatch-ready decision authorizes a dispatch")
    parser.add_argument("--uses", type=int, default=1,
                        help="dispatches this receipt authorizes (default 1, because receipts are "
                             "single-use by design)")
    # Intermixed, so the repo may come before or after `--select`: plain parsing binds the
    # optional positional at the first gap and rejects a root that follows an option.
    args = parser.parse_intermixed_args(argv)

    if args.command == "hook":
        # The repo comes from the announcement, not from argv, so one committed command string
        # serves every repo and every checkout.
        return hook_command(sys.stdin)
    if args.command == "install-user":
        # MACHINE-WIDE, and only ever on this explicit name. It edits the operator's own
        # settings, which is their decision to make and not a side effect of any other command.
        status, detail = ensure_hook(Path.home())
        print(f"gitos dispatch_guard: {status} in {Path.home() / '.claude' / 'settings.json'}"
              f"{f' - {detail}' if detail else ''}")
        print("Every session on this machine now names a task tier at dispatch, including "
              "sessions in repos that have no gitos home. Claude Code only.")
        return 0 if status != "skipped" else 3
    root = Path(args.root).resolve()
    if args.command == "install":
        status, detail = ensure_hook(root)
        print(f"gitos dispatch_guard: {status} in {root / '.claude' / 'settings.json'}"
              f"{f' - {detail}' if detail else ''}")
        return 0 if status != "skipped" else 3
    if args.command == "show":
        value, reason = read_receipt(root)
        if value is None:
            print(json.dumps({"status": "none", "reason": reason,
                              "path": str(receipt_path(root))}, indent=2))
            return 3
        stale = receipt_status(value)
        print(json.dumps({"status": "spent-or-expired" if stale else "usable",
                          "reason": stale, "path": str(receipt_path(root)),
                          "receipt": value}, indent=2, ensure_ascii=False))
        return 3 if stale else 0
    # record
    if not args.select:
        print("record requires --select with a `select` decision (or - for stdin)",
              file=sys.stderr)
        return 2
    try:
        raw = sys.stdin.read() if args.select == "-" else \
            Path(args.select).read_text(encoding="utf-8-sig")
        value = receipt_from_select(json.loads(raw), args.uses)
    except (OSError, ValueError) as exc:
        print(f"gitos dispatch_guard: no receipt written - {exc}", file=sys.stderr)
        return 2
    path = write_receipt(root, value)
    print(json.dumps({"status": "recorded", "path": str(path), "receipt": value},
                     indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
