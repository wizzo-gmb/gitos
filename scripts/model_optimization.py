"""Repo-local model routing support; no inference, agent runner, or settings discovery.

See references/model-optimization.md. Configured ranks express operator policy,
not provider capability claims. Runtime evidence is supplied by the active harness.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

TIERS = ("light", "standard", "deep")
HARNESSES = ("codex", "claude")
HOMES = (".gitos", "outputs/debug", ".pipeline", "docs/agents")
FILENAME = "model-optimization.json"
SESSION_FILENAME = "model-optimization-session.json"
# The Claude aliases the Agent tool accepts, weakest first. Each supports every documented effort level
# (code.claude.com/docs/en/model-config, read 2026-12-22). Built into every Claude catalog, so a file
# that lists fewer still offers all four; what a file lists beyond them stays.
CLAUDE_ORDER = ("haiku", "sonnet", "opus", "fable")
CLAUDE_CAPABILITIES = ("text", "image", "tools")


class Invalid(ValueError):
    """Invalid input; no write or routing is permitted."""


def require(condition, message):
    if not condition:
        raise Invalid(message)


def checked(source, fix, read):
    """Run `read()`; an Invalid it raises is re-raised naming the file it came from and the fix."""
    try:
        return read()
    except Invalid as exc:
        raise Invalid(f"{source}: {exc} -> {fix}") from exc


def strings(value):
    return isinstance(value, list) and all(isinstance(x, str) and x for x in value)


def read_json(path):
    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"Duplicate JSON key: {key}")
            result[key] = value
        return result
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    except (OSError, ValueError) as exc:
        raise Invalid(f"cannot read JSON {path}: {exc} -> check that the file exists and is valid JSON") from exc


def home_path(root, requested="auto"):
    root = Path(root).resolve()
    require(root.is_dir(), f"repo root {root} is not a directory -> pass the repo root as ROOT")
    if requested != "auto":
        return root / requested
    return next((root / p for p in HOMES if (root / p).is_dir()), root / ".gitos")


def empty_config():
    return {"schema_version": 1, "enabled": False, "preference": "unasked", "harnesses": {}}


def validate_catalog(catalog):
    require(isinstance(catalog, dict), "catalog must be an object")
    require(isinstance(catalog.get("source"), str) and catalog["source"], "catalog.source required")
    models = catalog.get("models")
    require(isinstance(models, dict) and models, "catalog.models must be nonempty")
    for model, spec in models.items():
        require(isinstance(model, str) and model and isinstance(spec, dict), "Invalid catalog model")
        require(strings(spec.get("efforts")) and spec["efforts"], f"{model}: efforts required")
        require(strings(spec.get("capabilities")), f"{model}: capabilities must be a list")
    return catalog


def codex_catalog(payload):
    """Normalize complete model/list response page(s); never interpret as entitlement."""
    pages = payload if isinstance(payload, list) else [payload]
    require(bool(pages), "No catalog pages")
    models = {}
    for i, page in enumerate(pages):
        require(isinstance(page, dict), "Invalid catalog page")
        result = page.get("result", page)
        require(isinstance(result, dict) and isinstance(result.get("data"), list), "Expected model/list data")
        require(not result.get("nextCursor") or i < len(pages) - 1,
                "Incomplete catalog: fetch nextCursor before importing")
        for item in result["data"]:
            require(isinstance(item, dict), "Invalid model/list entry")
            if item.get("hidden") is True:
                continue
            model = item.get("model") or item.get("id")
            require(isinstance(model, str) and model, "Invalid catalog model ID")
            efforts = item.get("supportedReasoningEfforts", [])
            require(isinstance(efforts, list), "Invalid supportedReasoningEfforts")
            require(all(isinstance(e, dict) and isinstance(e.get("reasoningEffort"), str)
                        for e in efforts), "Invalid reasoning effort entry")
            # 'default' means omit the effort override, not an inferred effort level.
            spec = {"efforts": [e["reasoningEffort"] for e in efforts] or ["default"],
                    "capabilities": item.get("inputModalities", [])}
            require(model not in models or models[model] == spec, "Conflicting catalog model entries")
            models[model] = spec
    return validate_catalog({"source": "codex model/list; advertised, entitlement unverified", "models": models})


def tier_choices(mapping, tier):
    """The choice names a tier lists, the opener first. A tier is one name or a non-empty list of distinct names."""
    value = mapping["tiers"][tier]
    names = [value] if isinstance(value, str) else value
    require(isinstance(names, list) and names and all(isinstance(n, str) and n for n in names)
            and len(set(names)) == len(names),
            f"{tier}: a tier names a choice or a non-empty list of distinct choices")
    return list(names)


def model_family(name):
    """`opus`, `opus[1m]`, `claude-opus-5-5` -> `opus`; a name that is none of the Claude families -> None."""
    if not isinstance(name, str):
        return None
    parts = re.sub(r"\[[^\]]*\]$", "", name.strip().lower()).strip().split("-")
    if parts[0] == "claude" and len(parts) > 1:
        return parts[1] if parts[1] in CLAUDE_ORDER else None
    return parts[0] if len(parts) == 1 and parts[0] in CLAUDE_ORDER else None


def correct_ranks(mapping):
    """For Claude the rank follows the model: haiku < sonnet < opus < fable, then effort on one model. Stored
    ranks that agree are kept; if any disagrees, every rank is rewritten from that order. A mapping that
    names a model outside the four families keeps its ranks: there is no order to correct them by."""
    choices = list(mapping["choices"].values())
    if not all(isinstance(c, dict) and model_family(c.get("model")) and isinstance(c.get("effort"), str)
               and type(c.get("rank")) is int and c["rank"] >= 0 for c in choices):
        return

    def place(choice):
        effort = choice["effort"]
        return (CLAUDE_ORDER.index(model_family(choice["model"])),
                EFFORT_LEVELS.index(effort) if effort in EFFORT_LEVELS else -1)

    def disagrees(a, b):
        (fa, ea), (fb, eb) = place(a), place(b)
        if fa != fb:
            return fa < fb and a["rank"] >= b["rank"]
        if not same_model(a["model"], b["model"]):
            return False
        if a["effort"] == b["effort"]:
            return a["rank"] != b["rank"]
        return 0 <= ea < eb and a["rank"] > b["rank"]

    if any(disagrees(a, b) for a in choices for b in choices):
        for choice in choices:
            family, effort = place(choice)
            choice["rank"] = (family + 1) * 10 + effort + 1


def normalize_claude(mapping):
    """A Claude mapping as the engine reads it, changed in place: the built-in models and levels added to its
    catalog, and ranks that follow the model. Anything malformed is left for `validate_mapping` to name."""
    if not isinstance(mapping, dict):
        return mapping
    catalog, choices = mapping.get("catalog"), mapping.get("choices")
    models = catalog.get("models") if isinstance(catalog, dict) else None
    if not isinstance(models, dict) or not models or not isinstance(choices, dict):
        return mapping
    for alias in CLAUDE_ORDER:
        spec = models.get(alias)
        if spec is None:
            models[alias] = {"efforts": list(EFFORT_LEVELS), "capabilities": list(CLAUDE_CAPABILITIES)}
            continue
        efforts = spec.get("efforts") if isinstance(spec, dict) else None
        if not (efforts and strings(efforts)):
            continue
        used = [str(c.get("effort")) for c in choices.values() if isinstance(c, dict) and c.get("model") == alias]
        # A file that routes a model with no effort (`default` alone) keeps doing so until it names a level for it.
        if efforts == ["default"] and "default" in used and not set(used) & set(EFFORT_LEVELS):
            continue
        spec["efforts"] = [*EFFORT_LEVELS, *(e for e in efforts if e not in EFFORT_LEVELS)]
    correct_ranks(mapping)
    return mapping


def validate_mapping(mapping, lead="ceiling", harness=None):
    """`lead` is the pair the worker rule is judged against: "ceiling" (the recorded choice), an explicit
    (model, effort), or None. None is how a Claude file is READ: who the lead is can change from session to
    session, so what depends on it is judged at the save, at `select` and at dispatch, and a file is not
    made unreadable by it (an unreadable file is one the dispatch gate cannot judge at all)."""
    require(isinstance(mapping, dict), "Harness mapping must be an object")
    validate_catalog(mapping.get("catalog"))
    choices = mapping.get("choices")
    require(isinstance(choices, dict) and choices, "choices must be nonempty")
    pairs = {}
    for name, choice in choices.items():
        require(isinstance(name, str) and name and isinstance(choice, dict), "Invalid choice")
        model, effort, rank = choice.get("model"), choice.get("effort"), choice.get("rank")
        require(isinstance(model, str) and isinstance(effort, str), f"{name}: model and effort required")
        require(type(rank) is int and rank >= 0, f"{name}: rank must be a nonnegative integer")
        spec = mapping["catalog"]["models"].get(model)
        require(spec is not None, f"{name}: model absent from catalog. Refresh discovery")
        require(effort in spec["efforts"], f"{name}: unsupported effort {effort}")
        pair = (model, effort)
        require(pair not in pairs or pairs[pair] == rank, "Same model/effort has contradictory ranks")
        pairs[pair] = rank
    ceiling = mapping.get("ceiling")
    require(isinstance(ceiling, str) and ceiling in choices, "ceiling must name a choice")
    tiers = mapping.get("tiers")
    require(isinstance(tiers, dict) and set(tiers) == set(TIERS), "tiers must contain light, standard, deep")
    seen = {}
    top = choices[ceiling]
    models_in_order = harness == "claude"
    for tier in TIERS:
        names = tier_choices(mapping, tier)
        for name in names:
            require(name in choices, f"{tier}: unknown choice")
            # Tiers that each name one choice may share it (as before); a listed choice sits in one tier.
            prior = seen.setdefault(name, tier)
            require(prior == tier or not (isinstance(tiers[tier], list) or isinstance(tiers[prior], list)),
                    f"{name}: a choice in a tier's list may sit in only one tier")
            # The rule, judged against the ceiling as the recorded lead pair. `select` and the dispatch
            # gate judge the same rule again against the pair the lead is really running.
            choice = choices[name]
            effortless = has_no_effort_levels(mapping["catalog"]["models"][choice["model"]])
            follows = harness == "claude" and bool(model_family(choice["model"]) and model_family(top["model"]))
            models_in_order = models_in_order and follows
            if follows and lead is None:
                refusal = effort_refusal(choice, effortless, f"worker {choice['model']}/{choice['effort']} against "
                                                             f"lead {top['model']}/{top['effort']}")
            else:
                pair = (top["model"], top["effort"]) if lead in (None, "ceiling") else lead
                refusal = worker_refusal(choice, *pair, top, effortless)
            require(refusal is None, f"{tier}: {refusal}")
            require(follows or choice["rank"] <= top["rank"], f"{tier}: choice exceeds ceiling")
    # Where the model order is known it, not a tier's place, says what may be dispatched: any model below
    # the lead may serve any tier.
    if not models_in_order:
        ranks = [choices[tier_choices(mapping, t)[0]]["rank"] for t in TIERS]
        require(ranks == sorted(ranks), "Tier ranks must be nondecreasing (judged on each tier's first choice). Equal ranks are allowed")
    return mapping


def validate_config(config, lead="ceiling"):
    require(isinstance(config, dict), "Configuration must be an object")
    require(type(config.get("schema_version")) is int and config["schema_version"] == 1,
            "Unsupported schema_version")
    require(type(config.get("enabled")) is bool, "enabled must be a JSON boolean")
    require(config.get("preference") in ("unasked", "enabled", "disabled", "skipped"), "Invalid preference")
    require(config["enabled"] == (config["preference"] == "enabled"), "enabled and preference disagree")
    require(isinstance(config.get("harnesses"), dict), "harnesses must be an object")
    for name, mapping in config["harnesses"].items():
        require(name in HARNESSES, f"Unsupported harness: {name}")
        if name == "claude":
            validate_mapping(normalize_claude(mapping), lead, name)
        else:
            validate_mapping(mapping, "ceiling", name)
    return config


def load_config(home):
    path = home / FILENAME
    if not path.exists():
        return empty_config()
    return checked(FILENAME, "repair the file, or delete it to start from `unasked`",
                   lambda: validate_config(read_json(path), None))


def save_config(home, config):
    validate_config(config, None)          # `configure` judges the lead; switching the feature on or off never does
    save_json(home, FILENAME, config)


def save_json(home, filename, value):
    # Explicit configuration requires an existing pipeline; never scaffold by accident.
    require(home.is_dir(), f"no home at {home} -> run scaffold.py to initialize GitOS first")
    write_json_atomic(home / filename, value)


def write_json_atomic(path, value):
    """Replace `path` with `value` as JSON, atomically, and only when the bytes would change.

    Separated from `save_json` because the hook registration below writes a file OUTSIDE the
    home, and an operator's settings file deserves the same no-partial-write
    guarantee as the engine's own state. -> True when bytes changed.
    """
    path = Path(path)
    data = json.dumps(value, indent=2, ensure_ascii=False) + "\n"
    if path.exists() and path.read_text(encoding="utf-8-sig") == data:
        return False
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=path.parent, prefix=f".{path.name}-",
                                         delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
    return True


# --------------------------------------------------------------------------- .gitignore
# The enable-time half of the per-session guarantee. `scaffold.py` lays the line for a repo
# scaffolded from this version on; a repo scaffolded earlier has none, so enabling optimization
# ensures it. This mirrors the per-checkout seam in `scripts/federation.py` (`ignore_pattern` /
# `ensure_gitignore`) deliberately and line for line: same status vocabulary, same append-only
# idempotence, same one-path precision, same named skip. It is a local sibling rather than a
# shared helper because that helper hard-codes its own filename and header, so reuse would mean
# reshaping federation — out of scope here. The pair is held in step by the selftest gate
# `optimization session baseline untracked`, which drives BOTH writers over the same fixtures
# and refuses any divergence in status, idempotence or precision.
def ignore_pattern(root, home):
    """The one `.gitignore` line that ignores this repo's session record, or None when the home
    is not inside the repo root (nothing to write in that case)."""
    try:
        parts = Path(home).resolve().relative_to(Path(root).resolve()).parts
    except ValueError:
        return None
    if not parts:
        return None
    return "/".join((*parts, SESSION_FILENAME))


def ensure_gitignore(root, home):
    """Make sure `<root>/.gitignore` ignores exactly `<home>/model-optimization-session.json`.

    The baseline is per session, so the transient record must not travel in git - and a repo
    with optimization on must not show a permanently untracked file either. Exactly ONE path is
    ignored: the home itself stays tracked, because the ledger and the brain are the
    repo's audit trail. Append-only and idempotent; it never removes or rewrites an existing
    line.

    -> (status, pattern) with status in {'present', 'appended', 'created', 'skipped'}.
    """
    pattern = ignore_pattern(root, home)
    if pattern is None:
        return "skipped", None
    gitignore = Path(root) / ".gitignore"
    header = ("# The optimization baseline is PER SESSION: this one transient file is ignored "
              "so a clone\n"
              "# arrives with no baseline to dispatch against. Everything else in the pipeline "
              "home stays TRACKED.\n")
    if not gitignore.exists():
        gitignore.write_text(header + pattern + "\n", encoding="utf-8")
        return "created", pattern
    text = gitignore.read_text(encoding="utf-8")
    existing = {ln.strip().lstrip("/") for ln in text.splitlines()}
    if pattern in existing:
        return "present", pattern
    sep = "" if text.endswith("\n\n") else ("\n" if text.endswith("\n") else "\n\n")
    with gitignore.open("a", encoding="utf-8") as fh:
        fh.write(sep + header + pattern + "\n")
    return "appended", pattern


def report_gitignore(root, status, pattern):
    """Name the enable-time ignore outcome on stderr; stdout stays the machine-readable record.

    A skip is reported with the pattern to lay by hand, so an unignorable home is visible
    rather than silent.
    """
    if status == "skipped":
        print(f"model_optimization: .gitignore skipped - the home is not inside the repo root. "
              f"Ignore '{SESSION_FILENAME}' by hand so the baseline stays per session",
              file=sys.stderr)
        return
    print(f"model_optimization: .gitignore {status} '{pattern}' in {Path(root) / '.gitignore'} "
          f"(the baseline is per session, so the record stays out of commits)", file=sys.stderr)


# The levels the client documents for `effort.level` and `$CLAUDE_EFFORT`. Anything else is absent.
EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")
# `harness-env` is evidence the ENGINE read from `$CLAUDE_EFFORT` itself: distinct from the
# operator's report and from a hook payload, and valid for effort only (there is no CLAUDE_MODEL).
ENV_SOURCE = "harness-env"


def harness_env_effort(environ=None):
    """The session effort the client exports as `$CLAUDE_EFFORT`, or None.

    Documented levels only. An unset, empty, unknown or garbled value is ABSENT, never a guess,
    and the variable is re-read on every call, so an `/effort` change shows at the next check
    rather than instantly.
    """
    value = (os.environ if environ is None else environ).get("CLAUDE_EFFORT")
    if not isinstance(value, str):
        return None
    value = value.strip().lower()
    return value if value in EFFORT_LEVELS else None


def observation(model=None, effort=None, model_source=None, effort_source=None):
    result = {}
    for key, value, source in (("model", model, model_source), ("effort", effort, effort_source)):
        require(value is None or isinstance(value, str) and bool(value.strip()), f"Invalid observed {key}")
        require(value is None or value.strip().lower() != "unknown", f"Omit unknown {key}. Do not supply a sentinel")
        allowed = ("harness", "operator") + ((ENV_SOURCE,) if key == "effort" else ())
        require((value is None and source is None) or
                (value is not None and source in allowed),
                f"Known {key} requires harness/operator source, and unknown requires no source")
        result[key] = {"value": value, "source": source}
    return result


def validate_observation(value):
    require(isinstance(value, dict) and set(value) == {"model", "effort"}, "Invalid observation")
    for component in value.values():
        require(isinstance(component, dict) and set(component) == {"value", "source"},
                "Invalid observation component")
    observation(value["model"]["value"], value["effort"]["value"],
                value["model"]["source"], value["effort"]["source"])


SESSION_REQUIRED = frozenset({"schema_version", "session_id", "harness", "initial", "current"})
# Written only by the currency mechanism below, and absent from a record that never needed it:
# `stale` names the components an announced operator change invalidated and why; the digests
# say whether a later announcement about the same file actually moved anything.
# `seen` is the pair the client itself last reported for a lead session (see `note_seen`). A record that
# holds only it is not a baseline.
SESSION_OPTIONAL = frozenset({"stale", "config_fingerprints", "seen"})


def validate_session(state):
    require(isinstance(state, dict) and SESSION_REQUIRED <= set(state) <=
            SESSION_REQUIRED | SESSION_OPTIONAL, "Invalid session state")
    require(type(state["schema_version"]) is int and state["schema_version"] == 1,
            "Unsupported session schema_version")
    require(isinstance(state["session_id"], str) and bool(state["session_id"].strip()),
            "Session identity required")
    require(state["harness"] in HARNESSES, "Invalid session harness")
    validate_observation(state["initial"])
    validate_observation(state["current"])
    stale = state.get("stale")
    if stale is not None:
        require(isinstance(stale, dict) and bool(stale) and set(stale) <= {"model", "effort"},
                "stale must name model and/or effort")
        for component, reason in stale.items():
            require(isinstance(reason, str) and bool(reason.strip()),
                    f"{component}: an invalidation must say why")
            # THE INVARIANT THAT MAKES THIS SAFE BY CONSTRUCTION: a component the engine can no
            # longer vouch for must not still be holding the value it can no longer vouch for.
            require(state["current"][component]["value"] is None,
                    f"{component}: an invalidated component must be explicit unknown, "
                    f"never a held value")
    fingerprints = state.get("config_fingerprints")
    if fingerprints is not None:
        require(isinstance(fingerprints, dict), "config_fingerprints must be an object")
        for path, digests in fingerprints.items():
            require(isinstance(path, str) and bool(path.strip()), "Invalid fingerprint path")
            require(isinstance(digests, dict) and set(digests) <= {"model", "effort"} and
                    all(isinstance(v, str) and bool(v.strip()) for v in digests.values()),
                    "Invalid routing fingerprint")
    return state


def validate_record(value):
    """The session file: a baseline, or only the pair the client reported (no baseline yet)."""
    if isinstance(value, dict) and set(value) == {"schema_version", "seen"} and value["schema_version"] == 1:
        return value
    return validate_session(value)


def read_record(home):
    path = home / SESSION_FILENAME
    if not path.exists():
        return None
    return checked(SESSION_FILENAME, "delete the file and run `session-init` to start a new baseline",
                   lambda: validate_record(read_json(path)))


def load_session(home):
    record = read_record(home)
    return record if record and "session_id" in record else None


def load_seen(home):
    """{model, effort, at, session} as the client last reported it for a lead session here, or None. Never
    raises: a record that cannot be read, or holds no usable pair, is simply not evidence."""
    try:
        seen = (read_record(Path(home)) or {}).get("seen")
    except (Invalid, OSError):
        return None
    if not isinstance(seen, dict) or not isinstance(seen.get("model"), str) or not seen["model"].strip() \
            or not isinstance(seen.get("at"), str):
        return None
    effort, session = seen.get("effort"), seen.get("session")
    return {"model": seen["model"].strip(), "effort": effort if effort in EFFORT_LEVELS else None,
            "at": seen["at"], "session": session if isinstance(session, str) else None}


def record_may_be_created(root, home):
    """Whether creating the session file here leaves nothing untracked for git to show."""
    if not any((p / ".git").exists() for p in (Path(root).resolve(), *Path(root).resolve().parents)):
        return True
    pattern = ignore_pattern(root, home)
    try:
        lines = (Path(root) / ".gitignore").read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError):
        return False
    return pattern in {ln.strip().lstrip("/") for ln in lines}


def note_seen(home, payload):
    """Record the pair the client says the LEAD is running, and when, in the untracked session record.
    A subagent's own call (`agent_id`) says nothing about the lead, and an input without a model records
    nothing. -> the pair recorded, or None."""
    if payload.get("agent_id"):
        return None
    switched = payload.get("hook_event_name") == "PostModelSwitch"
    model = payload.get("to_model" if switched else "model")
    if not isinstance(model, str) or not model.strip():
        return None
    effort = announced_session_effort(payload)
    if effort is None and "effort" not in payload and not switched:
        effort = harness_env_effort()
    record = read_record(home)
    if record is None:
        cwd = payload.get("cwd")
        if not record_may_be_created(cwd if isinstance(cwd, str) and cwd else home.parent, home):
            return None
        record = {"schema_version": 1}
    session = payload.get("session_id")
    seen = {"model": model.strip(), "effort": effort if effort in EFFORT_LEVELS else None,
            "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "session": session if isinstance(session, str) else None}
    save_json(home, SESSION_FILENAME, {**record, "seen": seen})
    return seen


# --------------------------------------------------------------------------- currency
# WHY THIS SECTION EXISTS. The baseline is a record of an OBSERVED model/effort pair. It was
# true when it was written and nothing made it expire. An operator who changes model or effort
# mid-session has no reason to think the engine cares, so the record keeps serving a pair that
# no longer exists and `select` signs off a route derived from it - a GREEN answer rather than
# no answer, on the approving path.
#
# WHAT THIS SECTION DELIBERATELY DOES NOT DO: it never produces the new pair by inferring from
# behaviour, by scanning session histories, or by promoting a saved setting to evidence of the
# active pair. Those prohibitions (references/model-optimization.md, *Observation limits*) are
# load-bearing, and a refresh that writes a WRONG pair is worse than the staleness it replaces.
#
# SO THE MECHANISM IS INVALIDATION. On an observed change the affected component drops to
# explicit unknown and `select` refuses until it is re-established from evidence. That reuses
# the refusal this module already has instead of adding a second gate: keeping up means knowing
# when you no longer know, not producing a value you cannot vouch for.
#
# ONE VALUE IS AN EXCEPTION, and it is not an exception to that rule: a value the CLIENT HANDS
# a hook is harness evidence, the same class as any other active-session metadata the policy
# already admits. An announced change is evidence that something moved; an unannounced one
# leaves the baseline unknown.
#
# PRECISION IS AS LOAD-BEARING AS DETECTION. Invalidating on every settings change would ask
# the operator to re-report after an unrelated edit, and an alarm that cries wolf gets
# silenced. The announcement names WHICH FILE moved, so the decision narrows to files that
# could carry the routing pair, and then to the part of such a file that could move each
# component. Reading that file to decide WHETHER to invalidate is not the banned shortcut: the
# ban is on treating a saved setting as evidence of the active pair, and an invalidation makes
# no claim about any value.
# Only these filenames can carry a routing pin, whatever scope announced them.
ROUTING_SETTINGS_FILENAMES = ("settings.json", "settings.local.json")
# Settings keys that could move a component's value, split by the component each one reaches.
# A per-model effort map reaches BOTH: it is keyed by model id and holds that model's own pin.
ROUTING_KEYS = {
    "model": ("model",),
    "effort": ("effort", "effortLevel", "reasoningEffort", "thinking", "alwaysThinkingEnabled"),
}
ROUTING_KEYS_SHARED = ("modelSettings",)


def routing_subset(settings, component):
    """The part of a settings document that could move `component`, or None if not an object.

    Environment entries are included by NAME pattern rather than from an exhaustive list: an
    unlisted variable that pins a model or an effort should still count as something that
    moved. Over-inclusion here costs one extra invalidation; under-inclusion costs a missed
    change, which is the failure this whole section exists to end.
    """
    if not isinstance(settings, dict):
        return None
    subset = {key: settings[key]
              for key in (*ROUTING_KEYS[component], *ROUTING_KEYS_SHARED) if key in settings}
    env = settings.get("env")
    if isinstance(env, dict):
        picked = {k: v for k, v in env.items()
                  if isinstance(k, str) and ("MODEL" in k.upper() or "EFFORT" in k.upper())}
        if picked:
            subset["env"] = picked
    return subset


def routing_fingerprints(path):
    """Per-component digests of the routing-relevant part of a settings file.

    A DIGEST, NOT A VALUE - and that is the line this draws against the policy's ban. A hash
    can answer "did this move?" and is incapable of answering "to what?", so nothing here can
    promote a saved setting to evidence of the active pair even by accident. Nothing in this
    module reads a fingerprint for anything but equality.

    -> {'model': <hex>, 'effort': <hex>}, or None when the file cannot be read as an object,
    which means "cannot rule a change out" rather than "unchanged".
    """
    try:
        settings = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, TypeError):
        return None
    return routing_digests(settings)


def routing_digests(settings):
    """Per-component digests of a settings document already parsed; None if not an object."""
    if not isinstance(settings, dict):
        return None
    digests = {}
    for component in ("model", "effort"):
        blob = json.dumps(routing_subset(settings, component), sort_keys=True, ensure_ascii=False)
        digests[component] = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    return digests


def settings_may_carry_routing(file_path):
    """Whether an announced file could hold a routing pin at all. The precision lever: an edit
    to anything else is not a reason to ask the operator to re-report."""
    if not isinstance(file_path, str) or not file_path.strip():
        return False
    return Path(file_path).name.lower() in ROUTING_SETTINGS_FILENAMES


def fingerprint_key(path):
    """One spelling per settings file, so an announced path and a seeded path meet. Absolute
    and case-normalized, never symlink-resolved: the client names the file it watched."""
    return os.path.normcase(os.path.abspath(str(path)))


def user_settings_dir():
    """The operator's own settings directory: the client's config-dir override, else home."""
    configured = os.environ.get("CLAUDE_CONFIG_DIR")
    if configured and configured.strip():
        return Path(configured)
    return Path.home() / ".claude"


def baseline_settings_paths(root):
    """Every settings file that can carry a route for a session in `root`: user, project, local."""
    root = Path(root)
    return (user_settings_dir() / "settings.json",
            root / ".claude" / "settings.json",
            root / ".claude" / "settings.local.json")


def seed_fingerprints(session, root):
    """Record the routing digests of every route-carrying settings file at baseline time.

    WHY. Without a digest taken when the baseline was established, the first announced edit to
    each file has nothing to be compared against and has to invalidate whatever moved - so an
    edit that only touched permissions, hooks or skill toggles cost the operator a re-report.
    With one, the first edit is judged like every later one: on what actually moved.

    Three cases, each chosen so a miss is impossible rather than merely unlikely:
      * ABSENT now - recorded as a document with no routing keys. A file created later with
        none is then not a change; one created WITH routing keys is.
      * UNREADABLE now - recorded as nothing, so the first announcement about it still
        invalidates. A baseline cannot vouch for a file it could not read.
      * READABLE - its digests, overwriting any earlier ones: the baseline is being
        (re-)established now, so now is the reference.
    Digests only, as everywhere in this section: nothing here can say what a value is.
    """
    updated = copy.deepcopy(session)
    prints = dict(updated.get("config_fingerprints") or {})
    for path in baseline_settings_paths(root):
        key = fingerprint_key(path)
        digests = routing_digests({}) if not path.exists() else routing_fingerprints(path)
        if digests is None:
            prints.pop(key, None)
        else:
            prints[key] = digests
    updated["config_fingerprints"] = prints
    return validate_session(updated)


def has_no_effort_levels(spec):
    """Whether a catalog entry records a model with no effort levels at all.

    `default` alone is how a catalog says it: discovery fills `["default"]` for a model that
    lists no efforts. Per the client's model configuration page, models outside its effort
    table "do not support effort", so for such a model there is no effort to choose, control
    or evidence - and a route that names none is complete, not half-routed. A catalog that
    lists `default` BESIDE named levels is a different case: there an effort exists and
    leaving it at default still needs native evidence.
    """
    return isinstance(spec, dict) and spec.get("efforts") == ["default"]


# OPERATOR POLICY, not a capability claim: no worker is dispatched above this level, whatever
# the orchestrator runs at. The order is policy for the five documented levels only; any other
# word has no place in it and is refused as unknown, never guessed.
WORKER_EFFORT_CAP = "high"


def outside_order(word):
    """Why `word` has no place in the documented effort order. `ultra` is named: it is a level some
    clients advertise, but it runs parallel subagents and is not a depth level."""
    why = f"{word!r} is outside the documented order ({', '.join(EFFORT_LEVELS)})"
    return why + (". `ultra` is not a depth level" if word == "ultra" else "")


_GUARD = []


def same_model(a, b):
    """Whether two model names are one model: dispatch_guard.same_model (an alias and a full id of its
    family are one model), loaded once from beside this file by path. Exact equality when it cannot be loaded."""
    try:
        if not _GUARD:
            spec = importlib.util.spec_from_file_location("_gitos_mo_dispatch_guard",
                                                          Path(__file__).resolve().parent / "dispatch_guard.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            _GUARD.append(module)
        return _GUARD[0].same_model(a, b)
    except Exception:
        return a == b


def effort_refusal(choice, effortless, both):
    """The part of the worker rule that does not depend on who the lead is: a named level, at most the cap."""
    if effortless:
        return None
    effort = choice["effort"]
    if effort not in EFFORT_LEVELS:
        return (f"Unknown worker effort ({both}): {outside_order(effort)}, so it is never "
                f"routable for a worker and is refused, not guessed. A routed dispatch names a level")
    if EFFORT_LEVELS.index(effort) > EFFORT_LEVELS.index(WORKER_EFFORT_CAP):
        return f"Clause 4 (workers cap at {WORKER_EFFORT_CAP}) refuses {both}"
    return None


def worker_refusal(choice, lead_model, lead_effort, ceiling, effortless):
    """The orchestrator outranks every worker. -> None when `choice` may be dispatched, else the
    refusal, which names both pairs and the clause that failed.

    1. No worker's model ranks at or above the orchestrator's. Between two Claude families the order is
       haiku < sonnet < opus < fable; for any other pair of models it is the repo's ranks, against the
       ceiling's. 2. A worker on the lead's own model runs at strictly lower
       effort than the lead's. 3. A worker on any other model may use any effort up to the cap,
       whatever the lead's effort. 4. Workers cap at `high`. Effort is compared only on the
       same model, because the scale is calibrated per model. A model with no effort levels has
       no effort to compare and is judged on rank alone.
    """
    worker = f"{choice['model']}/{choice['effort']}"
    both = f"worker {worker} against lead {lead_model}/{lead_effort or 'effort not reported'}"
    refusal = effort_refusal(choice, effortless, both)
    if refusal is not None:
        return refusal
    family, leading = model_family(choice["model"]), model_family(lead_model)
    own = same_model(choice["model"], lead_model) or bool(family and family == leading)   # two versions of a family too
    if not effortless:
        effort = choice["effort"]
        if own:
            if lead_effort not in EFFORT_LEVELS:
                return (f"Unknown lead effort ({both}): {outside_order(lead_effort)}, so a "
                        f"same-model worker cannot be compared with it. A worker on a lower model "
                        f"is judged on rank and the cap")
            at = EFFORT_LEVELS.index(effort)
            if at >= EFFORT_LEVELS.index(lead_effort):
                return (f"Clause 2 (a worker on the lead's model runs at strictly lower effort) "
                        f"refuses {both}. This worker needs the lead at {EFFORT_LEVELS[at + 1]} or "
                        f"above, or a worker below {lead_effort}")
            return None
    if family and leading:
        if family != leading:
            if CLAUDE_ORDER.index(family) < CLAUDE_ORDER.index(leading):
                return None
            return (f"Clause 1 (no worker's model ranks at or above the orchestrator's) refuses {both}: "
                    f"{family} is above {leading}")
        if effortless and own:
            return (f"Clause 1 (no worker's model ranks at or above the orchestrator's) refuses {both}. "
                    f"That is the lead's own model, with no effort to run below it")
    if choice["rank"] >= ceiling["rank"]:
        return (f"Clause 1 (no worker's model ranks at or above the orchestrator's) refuses {both}: "
                f"rank {choice['rank']} is not below the ceiling's {ceiling['rank']}")
    return None


def short_reason(model, effort, lead_model, lead_effort):
    """Why a pair the rule refused is refused, in the few plain words a menu shows."""
    if effort not in EFFORT_LEVELS and effort != "default":
        return "is not an effort level"
    if effort in EFFORT_LEVELS and EFFORT_LEVELS.index(effort) > EFFORT_LEVELS.index(WORKER_EFFORT_CAP):
        return f"is above what a worker may use ({WORKER_EFFORT_CAP})"
    family, leading = model_family(model), model_family(lead_model)
    if family and leading and family != leading:
        return f"needs {'an' if family == 'opus' else 'a'} {family.title()} lead"
    if effort == "default":
        return "needs an effort level"
    return "needs higher lead effort" if lead_effort in EFFORT_LEVELS else "needs a known lead effort"


def judged_lead(seen, ceiling):
    """The pair the rule is judged against -> (model, effort, reported). The client's report when there is one
    whose model can be ordered; else the recorded ceiling. An effort the client did not report is the
    recorded one for the recorded model, and otherwise none, which refuses only a worker on the lead's own model."""
    model = (seen or {}).get("model")
    if model and model_family(model) and model_family(ceiling["model"]):
        effort = seen.get("effort") or (ceiling["effort"] if same_model(model, ceiling["model"]) else None)
        return model, effort, True
    return ceiling["model"], ceiling["effort"], False


def lead_report(home, mapping):
    """What `status` tells the board about the Claude lead: the recorded pair, the pair the client reported,
    the one the rule judges, and for every lead the card can show, the worker pairs it refuses and why."""
    ceiling = mapping["choices"][mapping["ceiling"]]
    models = mapping["catalog"]["models"]
    seen = load_seen(home)
    model, effort, reported = judged_lead(seen, ceiling)

    def key(name, level):
        return f"{model_family(name) or name}/{level}"

    leads = {key(f, e): (f, e) for f in CLAUDE_ORDER for e in EFFORT_LEVELS}
    for pair in ((ceiling["model"], ceiling["effort"]), (model, effort)):
        leads[key(*pair)] = pair
    refused = {}
    for name, (lead_model, lead_effort) in leads.items():
        if not model_family(lead_model):
            continue
        table = {}
        for worker, spec in models.items():
            # An alias is offered at every level, also where its file lists `default` alone.
            listed = [*spec["efforts"], *(e for e in EFFORT_LEVELS if worker in CLAUDE_ORDER and e not in spec["efforts"])]
            for level in listed:
                if not model_family(worker) or level not in (*EFFORT_LEVELS, "default"):
                    continue
                effortless = level == "default" and has_no_effort_levels(spec)
                if worker_refusal({"model": worker, "effort": level, "rank": 0}, lead_model, lead_effort,
                                  ceiling, effortless):
                    table[f"{worker}/{level}"] = short_reason(worker, level, lead_model, lead_effort)
        refused[name] = table
    return {"recorded": {"model": ceiling["model"], "effort": ceiling["effort"]},
            "seen": seen and {"model": seen["model"], "effort": seen["effort"], "at": seen["at"]},
            "judged": {"key": key(model, effort), "model": model, "effort": effort, "reported": reported},
            "families": {name: model_family(name) for name in models if model_family(name)},
            "refused": refused}


def check_save(home, before, after):
    """A save is judged against the lead that is really running: what it changes must be a pair that lead can
    dispatch. What it leaves alone is judged at dispatch, so an unrelated row never blocks a save."""
    choices = after["choices"]
    ceiling = choices[after["ceiling"]]
    model, effort, reported = judged_lead(load_seen(home), ceiling)

    def pair(mapping, name):
        choice = mapping["choices"].get(name) if mapping else None
        return (choice["model"], choice["effort"]) if choice else None

    def tiered(mapping):
        return {name: tier for tier in TIERS for name in tier_choices(mapping, tier)} if mapping else {}

    lead_moved = not reported and (not before or pair(before, before["ceiling"]) != pair(after, after["ceiling"]))
    was, now = tiered(before), tiered(after)
    for name, choice in choices.items():
        changed = lead_moved or pair(before, name) != pair(after, name) or (name in now and name not in was)
        if (name == after["ceiling"] and name not in now) or not changed or (name not in now and not before) \
                or not (model_family(choice["model"]) and model_family(ceiling["model"])):
            continue
        spec = after["catalog"]["models"][choice["model"]]
        if worker_refusal(choice, model, effort, ceiling, has_no_effort_levels(spec)):
            raise Invalid(f"Not saved: {now.get(name, name)} = {choice['model']}/{choice['effort']} "
                          f"{short_reason(choice['model'], choice['effort'], model, effort)}. The lead is "
                          f"{model}/{effort or 'effort not reported'} ({'reported by Claude Code' if reported else 'set by hand'}).")


def announced_session_effort(payload):
    """The SESSION's own effort as the client hands it to a hook, or None.

    Measured, not assumed: on a dispatch announcement the session's effort sits at the TOP
    LEVEL as an object with a `level` field, while the effort the caller REQUESTED for that
    dispatch sits inside the tool input as a bare string. The two were separated by driving a
    dispatch whose requested effort differed from the session's - the top-level field did not
    follow the request, so it is not the request.

    Read defensively on purpose. ONE shape was observed, from one client version. An absent
    key, a null, a bare string, a different inner key or an empty level are all AMBIGUOUS, and
    the rule applies to the good path too: ambiguous means invalidate, never guess. So anything
    but the one accepted shape returns None and the component stays unknown.
    """
    if not isinstance(payload, dict):
        return None
    value = payload.get("effort")
    if not isinstance(value, dict):
        return None
    level = value.get("level")
    if not isinstance(level, str) or not level.strip() or level.strip().lower() == "unknown":
        return None
    return level.strip()


def invalidate(session, components, reason):
    """Drop the named components to explicit unknown and record why. Never writes a value."""
    require(bool(components), "Invalidation must name at least one component")
    updated = copy.deepcopy(session)
    stale = dict(updated.get("stale") or {})
    for component in components:
        require(component in ("model", "effort"), f"Unknown component: {component}")
        updated["current"][component] = {"value": None, "source": None}
        stale[component] = reason
    updated["stale"] = stale
    return validate_session(updated)


def reestablish(session, model=None, effort=None, model_source=None, effort_source=None):
    """Record a freshly evidenced value for the components supplied and clear their staleness.

    Components not supplied are left exactly as they are: re-establishing effort from harness
    evidence must not quietly bless a model that nothing has re-observed. `initial` is never
    touched - the baseline keeps meaning first observation, and this is a current one.
    """
    require(model is not None or effort is not None, "Name at least one component to re-establish")
    observed = observation(model, effort, model_source, effort_source)
    updated = copy.deepcopy(session)
    stale = dict(updated.get("stale") or {})
    for component, supplied in (("model", model), ("effort", effort)):
        if supplied is None:
            continue
        updated["current"][component] = observed[component]
        stale.pop(component, None)
    if stale:
        updated["stale"] = stale
    else:
        updated.pop("stale", None)
    return validate_session(updated)


def apply_event(home, payload):
    """Decide what one announced client event means for this home's baseline.

    -> (action, detail) with action in {'invalidated', 're-verified', 'ignored', 'no-baseline'}.
    """
    if not isinstance(payload, dict):
        return "ignored", "the announcement is not an object"
    event = payload.get("hook_event_name")
    noted = note_seen(home, payload) if event in ("PreToolUse", "PostModelSwitch") else None
    session = load_session(home)
    if session is None:
        if noted:
            return "recorded", f"lead seen as {noted['model']}/{noted['effort'] or 'unknown'}"
        return "no-baseline", "no session baseline in this home. Nothing to keep current"

    if event == "PreToolUse":
        # The CLOSING half: a client that hands over the session's own pair re-verifies the stale
        # components with no operator question at all. It only ever CLEARS staleness, so it is
        # not a second source of truth competing with the operator's report. Inside a subagent the
        # payload describes the subagent, so it says nothing about the session.
        if payload.get("agent_id"):
            return "ignored", "a subagent's own call. Its model and effort are not the lead's"
        stale = session.get("stale") or {}
        level, source = announced_session_effort(payload), "harness"
        if level is None and "effort" not in payload:
            # No effort key at all: the hook process's own `$CLAUDE_EFFORT` is the same level.
            # A key that IS present but malformed stays ambiguous, so it is never overruled here.
            level, source = harness_env_effort(), ENV_SOURCE
        back = {}
        if level is not None and "effort" in stale:
            back.update(effort=level, effort_source=source)
        model = payload.get("model")
        if isinstance(model, str) and model.strip() and "model" in stale:
            back.update(model=model.strip(), model_source="harness")
        if not back:
            if level is None:
                return "ignored", "no session effort in the one accepted shape. The component stands"
            return "ignored", f"nothing stale that the client reports. Effort {level}"
        save_json(home, SESSION_FILENAME, reestablish(session, **back))
        return "re-verified", ", ".join(f"{k}={back[k]}" for k in ("model", "effort") if k in back)

    if event == "PostModelSwitch":
        # Switching model can also change the effort the lead runs at, because an effort pin is
        # held PER MODEL ID - so both components go unknown, not only the one that was named.
        save_json(home, SESSION_FILENAME,
                  invalidate(session, ("model", "effort"),
                             "the operator switched model. The active id and its own effort pin "
                             "are both unobserved"))
        return "invalidated", "model, effort"

    if event == "ConfigChange":
        file_path = payload.get("file_path")
        if not settings_may_carry_routing(file_path):
            return "ignored", f"{file_path!r} cannot carry a routing pin"
        digests = routing_fingerprints(file_path)
        key = fingerprint_key(file_path)
        known = session.get("config_fingerprints") or {}
        # A record written before keys were normalized holds the announced spelling.
        previous = known.get(key, known.get(str(file_path)))
        if digests is None:
            # Unreadable: a change was announced and cannot be ruled out. Refuse to guess.
            moved = ("model", "effort")
        elif not isinstance(previous, dict):
            # No digest for this file: it was not one the baseline seeds (user, project and
            # local settings are seeded when the baseline is established - see
            # `seed_fingerprints`), or it was unreadable then. Nothing rules the change out,
            # so this costs one invalidation; every later edit is judged on what moved.
            moved = ("model", "effort")
        else:
            moved = tuple(c for c in ("model", "effort") if previous.get(c) != digests.get(c))
        updated = copy.deepcopy(session)
        if digests is not None:
            prints = dict(updated.get("config_fingerprints") or {})
            prints.pop(str(file_path), None)
            prints[key] = digests
            updated["config_fingerprints"] = prints
        name = Path(str(file_path)).name
        if not moved:
            save_json(home, SESSION_FILENAME, validate_session(updated))
            return "ignored", f"the routing-relevant part of {name} did not move"
        scope = payload.get("source")
        reason = (f"{scope if isinstance(scope, str) and scope else 'an unnamed'}-scope {name} "
                  f"changed. The engine cannot read the active pair out of a saved file")
        save_json(home, SESSION_FILENAME, invalidate(updated, moved, reason))
        return "invalidated", ", ".join(moved)

    return "ignored", f"unhandled event {event!r}"


# --------------------------------------------------------------------------- hook registration
# The delivery seam, laid by `scripts/scaffold.py` for a repo scaffolded from this version on
# and back-filled by `enable` for one that predates it - the same two-writer shape as the
# `.gitignore` seam above, and the same status vocabulary.
#
# The command is a SELF-LOCATING bootstrap rather than a path resolved at write time, because
# the file it lands in is COMMITTED: an absolute path would be one machine's truth travelling
# to every clone. It resolves the installed engine from the operator's own home, needs no
# shell, and so one committed string behaves the same on every platform and in every checkout.
#
# IT IS FAIL-OPEN BY CONSTRUCTION, and that is the whole reason for its shape. This string
# outlives the engine version that wrote it: it is committed into repos, and the installed
# engine beside it can be older, newer, or absent. On the tool-call event a nonzero exit is a
# REFUSAL of the operator's tool call, so a bootstrap that let an unrecognized argument, an
# absent install or any other failure escape would start blocking tool calls in every
# scaffolded repo the moment the two versions differed. So it calls the entry point DIRECTLY
# rather than through the argument parser - an engine that has no such entry point raises and
# is swallowed, instead of a parser exiting nonzero - and it swallows BaseException, which
# includes the SystemExit an older parser would raise. A hook that cannot invalidate must
# degrade to the staleness that preceded it, never to a refused tool call.
HOOK_BOOTSTRAP = (
    "import importlib.util, pathlib, sys\n"
    "try:\n"
    "    p = pathlib.Path.home() / '.claude/skills/gitos/scripts/model_optimization.py'\n"
    "    spec = importlib.util.spec_from_file_location('gitos_model_optimization', p)\n"
    "    engine = importlib.util.module_from_spec(spec)\n"
    "    spec.loader.exec_module(engine)\n"
    "    engine.hook_command(sys.stdin)\n"
    "except BaseException:\n"
    "    pass\n"
)
# A dispatch boundary is where a stale baseline does its damage, so the dispatch tool is the
# only matcher the tool-call event needs. Leaving the other tools alone also keeps the hook
# off every file read.
HOOK_MATCHERS = {"ConfigChange": None, "PostModelSwitch": None, "PreToolUse": "Agent"}


def hook_python(tail, find=None, executable=None, platform=None):
    """The `command` and `args` every gitos hook writer registers, so the four agree. -> (command, args).

    A bare `python` is only as good as the PATH the session starts with, and a PATH can lose its Python entries (a long user
    PATH is dropped whole, see `path_advisory`), after which the hook fails or goes silent. So: on Windows the `py` launcher
    (`py -3`; the Windows folder is always on PATH) when `find("py")` finds it at write time; otherwise the absolute path of
    the interpreter running the writer. `find`, `executable` and `platform` are parameters so a test injects the lookup.
    `tail` is the invariant end of the args (`["-c", BOOTSTRAP]`); the hook's identity is its last element, never the
    interpreter part, so a rewrite of the interpreter is not a second hook.
    """
    platform = sys.platform if platform is None else platform
    find = shutil.which if find is None else find
    if platform == "win32" and find("py"):
        return "py", ["-3", "-I", *tail]
    exe = sys.executable if executable is None else executable
    return (str(exe) if exe else "python"), ["-I", *tail]


# The length at which Windows tools stop reading an inherited PATH. Microsoft's command-prompt article (learn.microsoft.com,
# troubleshoot/windows-client/shell-experience/command-line-string-limitation) says an environment variable inherited from a
# parent process is ignored by Cmd.exe past 8191 characters, "even though the Win32 limitation for environment variables is 32,767
# characters"; the registry's own parse of the Environment key had a 2048 limit on older Windows (Raymond Chen, "What is the
# maximum length of an environment variable?"). 8191 is the one that applies to a modern session. The advisory starts a little
# before it, so a PATH that is about to be dropped is named while it still works.
PATH_LIMIT = 8191
PATH_NEAR = 7500


def registry_paths():
    """(Machine Path, User Path) from the Windows registry, `%VAR%` expanded, each "" when absent or off Windows."""
    if sys.platform != "win32":
        return "", ""
    try:
        import winreg
    except ImportError:
        return "", ""
    got = []
    for hive, sub in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(hive, sub) as key:
                value, _kind = winreg.QueryValueEx(key, "Path")
        except OSError:
            value = ""
        got.append(os.path.expandvars(value) if isinstance(value, str) else "")
    return got[0], got[1]


def path_advisory(paths=None, near=PATH_NEAR):
    """One advisory line when the PATH a new process inherits (Machine then User Path, joined by `;`) is near the length
    Windows drops, else "". `paths` is `(machine, user)`; the default reads the registry. Never a refusal."""
    machine, user = registry_paths() if paths is None else paths
    machine, user = machine or "", user or ""
    total = len(machine) + len(user) + (1 if machine and user else 0)
    if total < near:
        return ""
    return (f"advisory: the registry PATH is {total} characters (user {len(user)}, machine {len(machine)}). A PATH over "
            f"{PATH_LIMIT} is dropped from new processes by Windows tools, which leaves hooks and tools unfound. Shorten the "
            "user Path (System Properties, Environment Variables)")


def hook_key(args):
    """What names a hook entry, whatever interpreter it runs under: the last element of its `args` (the bootstrap text)."""
    return args[-1] if isinstance(args, list) and args else None


def same_hook(found, entry):
    return isinstance(found, dict) and hook_key(found.get("args")) is not None         and hook_key(found.get("args")) == hook_key(entry.get("args"))


def hook_entry():
    """The one hook entry the engine owns, identical on every event it registers."""
    command, args = hook_python(["-c", HOOK_BOOTSTRAP])
    return {"type": "command", "command": command, "args": args,
            "async": True,
            "statusMessage": "gitos: keep the model/effort baseline current"}


def ensure_settings_hook(root, entry=None, matchers=None):
    """Make sure `<root>/.claude/settings.json` registers a hook entry on each event named.

    Defaults to THIS module's currency hook. `entry` and `matchers` are parameters rather than
    constants so a sibling change that needs its own hook on its own events passes two
    arguments instead of copying fifty lines - the extend-never-replace rule applied to this
    writer itself, not only to the file it writes.

    EXTEND, NEVER REPLACE. The engine owns one entry per event and nothing else in the file.
    Other top-level keys, other events, other matcher groups, and other commands inside an
    event this one also uses are all preserved - a sibling change that wants another event or
    another hook beside this one APPENDS its own group and rewrites none of this. Append-only
    and idempotent; it never removes an entry it finds. The one rewrite: an entry it recognises (`hook_key`) whose
    command is a bare `python` takes this entry's command and args, in place and once (WO-166).

    A file that is unreadable, not an object, or shaped unexpectedly is LEFT UNTOUCHED and
    reported, because clobbering an operator's hook configuration in order to install a safety
    check is not a safety improvement.

    -> (status, detail) with status in {'present', 'appended', 'created', 'skipped'}.
    """
    path = Path(root) / ".claude" / "settings.json"
    entry = hook_entry() if entry is None else entry
    matchers = HOOK_MATCHERS if matchers is None else matchers
    require(bool(matchers), "Name at least one event to register the hook on")
    require(isinstance(entry.get("args"), list) and bool(entry["args"]),
            "A registered entry needs `args`. That list is how a repeat recognizes it")
    created = not path.exists()
    if created:
        settings = {}
    else:
        try:
            settings = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            return "skipped", f"{path} could not be read as JSON ({exc}). Left untouched"
        if not isinstance(settings, dict):
            return "skipped", f"{path} is not a JSON object. Left untouched"
    hooks = settings.get("hooks", {})
    if not isinstance(hooks, dict):
        return "skipped", f"{path} has a non-object `hooks`. Left untouched"
    added, rewritten = [], []
    for event, matcher in matchers.items():
        groups = hooks.get(event, [])
        if not isinstance(groups, list):
            return "skipped", f"{path} has a non-list `hooks.{event}`. Left untouched"
        # Identity is the ARGS, not the whole entry: an operator who retitled the status
        # message or made the hook synchronous still has it registered, and a second run must
        # not install a duplicate beside their edit.
        mine = [h for group in groups if isinstance(group, dict) and isinstance(group.get("hooks"), list)
                for h in group["hooks"] if same_hook(h, entry)]
        if mine:
            # Registered. An entry still on a bare `python` (an older writer's) takes this writer's interpreter in place: the
            # same entry, one fewer way to fail, nothing else in it touched. Any other command is the operator's or another
            # machine's and stays.
            for h in mine:
                if h.get("command") == "python" and entry.get("command") != "python":
                    h["command"], h["args"] = entry["command"], list(entry["args"])
                    rewritten.append(event)
            continue
        group = {"hooks": [copy.deepcopy(entry)]}
        if matcher is not None:
            group = {"matcher": matcher, **group}
        hooks[event] = [*groups, group]
        added.append(event)
    if not added and not rewritten:
        return "present", f"the hook is registered on {', '.join(matchers)}"
    settings["hooks"] = hooks
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(path, settings)
    notes = [*added, *(f"{e}: bare `python` -> `{entry['command']}`" for e in rewritten)]
    return ("created" if created else "appended"), ", ".join(notes)


def report_settings_hook(root, status, detail):
    """Name the registration outcome on stderr; stdout stays the machine-readable record."""
    path = Path(root) / ".claude" / "settings.json"
    if status == "skipped":
        print(f"model_optimization: currency hook NOT registered - {detail}. Register it by hand, "
              f"or an operator model/effort change leaves the baseline stale instead of unknown",
              file=sys.stderr)
        return
    print(f"model_optimization: currency hook {status} in {path} ({detail}). An announced "
          f"operator change now invalidates the baseline rather than leaving it stale",
          file=sys.stderr)


def hook_command(stream):
    """The client-event entry point. ALWAYS returns 0 and NEVER writes to stdout.

    This runs on a tool-call boundary where stdout is a decision channel and a nonzero exit is
    a refusal, so a hook that can block a tool call or take a session down is a hook the
    operator switches off - and a switched-off hook is exactly the staleness this exists to
    end. The broad guard is therefore deliberate and is NOT a gate: refusing a dispatch is
    `select`'s job, and `select` refuses on what this hook wrote, never on whether it ran.
    """
    try:
        payload = json.loads(stream.read() or "null")
        root = payload.get("cwd") if isinstance(payload, dict) else None
        if not isinstance(root, str) or not Path(root).is_dir():
            print("gitos model_optimization: inert - the announcement names no usable cwd",
                  file=sys.stderr)
            return 0
        home = home_path(root)
        if not home.is_dir():
            return 0
        if not load_config(home)["enabled"]:
            return 0
        action, detail = apply_event(home, payload)
        print(f"gitos model_optimization: {action} - {detail}", file=sys.stderr)
    except Exception as exc:  # a hook must never be the thing that breaks a session
        print(f"gitos model_optimization: inert - {type(exc).__name__}: {exc}", file=sys.stderr)
    return 0


def initialize_session(home, config, harness, session_id, initial, new_session=False, root=None):
    validate_config(config, None)
    if not config["enabled"]:
        return {"status": "disabled", "reason": "Optimization is off. No session state accessed"}
    proposed = validate_session({"schema_version": 1, "session_id": session_id, "harness": harness,
                                 "initial": initial, "current": copy.deepcopy(initial)})
    if root is not None:
        proposed = seed_fingerprints(proposed, root)
    previous = load_session(home)  # Even explicit replacement must not hide corrupt state.
    if previous is not None:
        same = (previous["session_id"], previous["harness"]) == (session_id, harness)
        if same:
            require(not new_session, "Use a distinct identity for a new session. Baseline preserved")
            return {"status": "session-ready", "session": previous}
        require(new_session and previous["session_id"] != session_id,
                "Session identity/harness mismatch. Deliberately initialize a distinct --new-session")
    seen = load_seen(home)
    if seen:
        proposed["seen"] = seen
    save_json(home, SESSION_FILENAME, proposed)
    return {"status": "session-ready", "session": proposed}


def compare_observations(initial, current):
    changes = {}
    for key in ("model", "effort"):
        before, after = initial[key]["value"], current[key]["value"]
        changes[key] = ("unknown" if before is None or after is None else
                        "unchanged" if before == after else "changed")
    overall = ("changed" if "changed" in changes.values() else
               "unchanged" if all(v == "unchanged" for v in changes.values()) else "unknown")
    return {"change": overall, "changes": changes}


def select(config, harness, tier="standard", lead=None, lead_effort=None, runtime=None, required=(),
           session=None, session_id=None, model_source=None, effort_source=None, choice_name=None,
           seen=None):
    """Validate a proposed dispatch. Does not observe execution or select task tier. `seen` is the pair the
    client reported for THIS session, when there is one; it comes before what the caller says the model is."""
    validate_config(config, None)
    result = {"status": "disabled", "reason": "Optimization is off. Use existing dispatch behavior"}
    if not config["enabled"]:
        return result
    result = {"status": "blocked", "tier": tier, "effective": "unknown"}

    def stop(reason, status="blocked"):
        return {**result, "status": status, "reason": reason}

    require(harness in HARNESSES and tier in TIERS, "Unknown harness or tier")
    if session is None:
        return stop("Session baseline missing. Run session-init before optimized dispatch")
    validate_session(session)
    if not session_id or (session["session_id"], session["harness"]) != (session_id, harness):
        return stop("Session identity/harness mismatch. Resume its identity or explicitly initialize a new session")
    # STALENESS, not absence. A missing baseline was already refused above; this refuses a
    # baseline that is PRESENT and was true when written, and whose value an announced operator
    # change has since expired. The caller cannot talk its way past it by re-reporting the
    # pre-change pair in good faith, which is exactly how the stale pair kept being approved.
    # Returned before `result["session"]` is set, so a refusal writes nothing: the record keeps
    # its explicit unknown instead of being handed back the value it just invalidated.
    stale = session.get("stale") or {}
    if stale:
        named = "; ".join(f"{k}: {v}" for k, v in sorted(stale.items()))
        return stop(f"Session baseline invalidated by an announced operator change - {named}. "
                    f"Re-establish the affected component(s) with `reaffirm` from harness or "
                    f"operator evidence. Do not re-report the pre-change pair")
    if harness == "claude" and seen and model_family(seen.get("model")):
        lead, model_source = seen["model"], "harness"
        if lead_effort is None and seen.get("effort"):
            lead_effort, effort_source = seen["effort"], "harness"
    current = observation(lead, lead_effort, model_source, effort_source)
    result["session"] = {**session, "current": current}
    result.update(compare_observations(session["initial"], current))
    mapping = config["harnesses"].get(harness)
    if mapping is None:
        return stop("Configure this harness after discovery. No cross-harness fallback")
    ceiling = mapping["choices"][mapping["ceiling"]]
    if harness == "claude" and lead is None and lead_effort is None:
        lead, lead_effort = ceiling["model"], ceiling["effort"]     # nothing observed: the recorded pair
    if lead is None or lead_effort is None:
        return stop("Actual lead model/effort unknown. Establish the ceiling before routing")
    # The rule below is judged against the lead's actual pair every time. Another Claude family can be
    # ordered against the workers; any other model is one the recorded ceiling cannot stand in for.
    ordered = harness == "claude" and model_family(lead) and model_family(ceiling["model"])
    if not ordered and not same_model(lead, ceiling["model"]):
        return stop("Lead changed. Revalidate the mapping and ceiling")
    listed = tier_choices(mapping, tier)
    if choice_name is not None and choice_name not in listed:
        return stop(f"Choice {choice_name} is not in tier {tier}. The tier lists: {', '.join(listed)}")
    if choice_name is not None or len(listed) > 1:
        result["choice"] = choice_name or listed[0]
    choice = mapping["choices"][choice_name or listed[0]]
    result["requested"] = {"model": choice["model"], "effort": choice["effort"]}
    # A model with no effort levels has no effort to control or evidence: the route is the
    # model alone, and demanding effort evidence for it would bump every such light route up a
    # tier. Only a catalog that lists `default` and nothing else qualifies.
    effortless = has_no_effort_levels(mapping["catalog"]["models"][choice["model"]])
    refusal = worker_refusal(choice, lead, lead_effort, ceiling, effortless)
    if refusal is not None:
        return stop(refusal)
    capabilities = mapping["catalog"]["models"][choice["model"]]["capabilities"]
    if not set(required).issubset(capabilities):
        return stop("Required capabilities are absent or unverified. Refresh discovery or choose another route")
    runtime = {} if runtime is None else runtime
    require(isinstance(runtime, dict), "runtime must be an object")
    for key in ("overrides_checked", "model_control", "effort_control"):
        require(key not in runtime or type(runtime[key]) is bool, f"runtime.{key} must be boolean")
    unavailable = runtime.get("unavailable_models", [])
    require(strings(unavailable), "unavailable_models must be a list")
    if choice["model"] in unavailable:
        return stop("Requested model unavailable. Refresh discovery, no automatic fallback")
    allowed = runtime.get("allowed_models")
    require(allowed is None or strings(allowed), "allowed_models must be a list")
    if allowed is not None and choice["model"] not in allowed:
        return stop("Requested model conflicts with native restrictions")
    override = runtime.get("override")
    if override is not None:
        require(isinstance(override, dict) and bool(override) and
                set(override).issubset({"model", "effort"}) and
                all(isinstance(v, str) and v for v in override.values()), "Invalid resolved override")
        if any(result["requested"][key] != value for key, value in override.items()):
            return stop("Native override/operator pin conflicts with route. Honor pin and revalidate")
    context = runtime.get("context")
    require(context in (None, "fresh", "fork"), "context must be fresh or fork")
    if context == "fork":
        return stop("Full-context fork inherits the lead's pair. That pair can never satisfy the rule "
                    "that a worker ranks below the lead. Use a fresh worker for this route")
    if runtime.get("overrides_checked") is not True or context is None:
        return stop("Native precedence/context not established. Recommendation only", "recommendation-only")
    if context != "fork":
        model_fixed = override and override.get("model") == choice["model"]
        effort_fixed = override and override.get("effort") == choice["effort"]
        if not (runtime.get("model_control") is True or model_fixed):
            return stop("Model control unavailable or unverified. Recommendation only", "recommendation-only")
        if not effortless:
            if choice["effort"] == "default" and not effort_fixed:
                return stop("Default effort is not established by native evidence. Recommendation only", "recommendation-only")
            if not (runtime.get("effort_control") is True or effort_fixed):
                return stop("Effort control unavailable or unverified. Recommendation only", "recommendation-only")
    if effortless:
        return stop("Use the native dispatcher with the model only. This model has no effort "
                    "levels, so pass no effort. Check actual execution separately", "dispatch-ready")
    return stop("Use the native dispatcher. Check actual execution separately", "dispatch-ready")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("status", "enable", "disable", "skip", "configure",
                                            "session-init", "reaffirm", "select", "catalog", "hook",
                                            "observe"))
    parser.add_argument("root", nargs="?", default=".")
    parser.add_argument("--home", choices=("auto",) + HOMES, default="auto")
    parser.add_argument("--harness", choices=HARNESSES)
    parser.add_argument("--file", help="Harness mapping JSON, or Codex model/list pages for catalog")
    parser.add_argument("--tier", choices=TIERS, default="standard")
    parser.add_argument("--choice", help="A choice the tier lists. Default is the tier's first")
    parser.add_argument("--lead")
    parser.add_argument("--lead-effort")
    parser.add_argument("--session", help="Explicit identity of this active GitOS session")
    parser.add_argument("--new-session", action="store_true", help="Deliberately replace a different session baseline")
    parser.add_argument("--model-source", choices=("harness", "operator"))
    parser.add_argument("--effort-source", choices=("harness", "operator"))
    parser.add_argument("--runtime", help="JSON evidence from current native harness, never settings to apply")
    parser.add_argument("--require", action="append", default=[], dest="required")
    parser.add_argument("--json", action="store_true", help="status: print the configuration as one compact JSON line")
    args = parser.parse_args(argv)
    # The hook takes its repo from the announcement rather than from argv, so one committed
    # command string serves every repo and every checkout.
    if args.command == "hook":
        return hook_command(sys.stdin)
    # Read-only and needs no repo, config or baseline: what the client itself says right now.
    if args.command == "observe":
        level = harness_env_effort()
        print(json.dumps({"effort": level or "unknown", "source": ENV_SOURCE if level else None}))
        return 0
    try:
        if args.command == "catalog":
            require(args.file, "catalog requires --file with complete Codex model/list response page(s)")
            output = codex_catalog(read_json(args.file))
        else:
            root = Path(args.root).resolve()
            home = home_path(root, args.home)
            config = load_config(home)
            if args.command in ("enable", "disable", "skip"):
                if args.command != "skip" or config["preference"] == "unasked":
                    config["enabled"] = args.command == "enable"
                    config["preference"] = {"enable": "enabled", "disable": "disabled", "skip": "skipped"}[args.command]
                    save_config(home, config)
                if config["enabled"] and args.command == "enable":
                    # A repo scaffolded before these seams existed carries neither; enable lays
                    # both. Same reasoning for both: a repo that enables optimization later
                    # should not need a line or a hook back-filled by hand.
                    report_gitignore(root, *ensure_gitignore(root, home))
                    report_settings_hook(root, *ensure_settings_hook(root))
                output = config
            elif args.command == "configure":
                require(args.harness and args.file, "configure requires --harness and --file")
                claude = args.harness == "claude"
                prepare = normalize_claude if claude else (lambda m: m)
                mapping = checked(f"--file {args.file}", "fix the mapping file, then re-run `configure`",
                                  lambda: validate_mapping(prepare(read_json(args.file)),
                                                           None if claude else "ceiling", args.harness))
                if claude:
                    check_save(home, config["harnesses"].get("claude"), mapping)
                # Replace routing fields while preserving unrelated per-harness settings.
                merged = copy.deepcopy(config["harnesses"].get(args.harness, {}))
                merged.update(mapping)
                config["harnesses"][args.harness] = merged
                save_config(home, config)
                output = config
            elif args.command == "session-init":
                lead_effort, effort_source = args.lead_effort, args.effort_source
                if lead_effort is None and harness_env_effort():
                    lead_effort, effort_source = harness_env_effort(), ENV_SOURCE
                initial = (observation(args.lead, lead_effort, args.model_source, effort_source)
                           if config["enabled"] else None)
                output = initialize_session(home, config, args.harness, args.session, initial,
                                            args.new_session, root=root)
            elif args.command == "reaffirm":
                require(args.harness, "reaffirm requires --harness")
                lead_effort, effort_source = args.lead_effort, args.effort_source
                if lead_effort is None and harness_env_effort():
                    lead_effort, effort_source = harness_env_effort(), ENV_SOURCE
                require(args.lead is not None or lead_effort is not None,
                        "reaffirm requires --lead and/or --lead-effort with its source "
                        "(or a CLAUDE_EFFORT the client exports)")
                session = load_session(home) if config["enabled"] else None
                if not config["enabled"]:
                    output = {"status": "disabled",
                              "reason": "Optimization is off. No session state accessed"}
                elif session is None:
                    output = {"status": "blocked",
                              "reason": "No session baseline to re-establish. Run session-init"}
                elif (not args.session or (session["session_id"], session["harness"]) !=
                      (args.session, args.harness)):
                    output = {"status": "blocked",
                              "reason": "Session identity/harness mismatch. Resume its identity "
                                        "or explicitly initialize a new session"}
                else:
                    session = seed_fingerprints(
                        reestablish(session, args.lead, lead_effort,
                                    args.model_source, effort_source), root)
                    save_json(home, SESSION_FILENAME, session)
                    output = {"status": "session-ready", "session": session}
            elif args.command == "select":
                require(args.harness, "select requires --harness")
                require(not args.new_session, "--new-session is only valid with session-init")
                # A disabled invocation reads no runtime/discovery input, even if supplied.
                runtime = read_json(args.runtime) if config["enabled"] and args.runtime else None
                session = load_session(home) if config["enabled"] else None
                # The client's report counts only when it is this session's: another window's says nothing here.
                seen = load_seen(home) if config["enabled"] and args.harness == "claude" else None
                if seen and seen["session"] != (os.environ.get("CLAUDE_CODE_SESSION_ID") or ""):
                    seen = None
                output = select(config, args.harness, args.tier, args.lead, args.lead_effort, runtime, args.required,
                                session, args.session, args.model_source, args.effort_source, args.choice, seen)
                if "session" in output:
                    save_json(home, SESSION_FILENAME, output["session"])
            else:
                output = config
                mapping = config["harnesses"].get("claude")
                if mapping:
                    output = {**config, "claude_lead": lead_report(home, mapping)}
        print(json.dumps(output) if args.json and args.command == "status"
              else json.dumps(output, indent=2, ensure_ascii=False))
        return 3 if output.get("status") in ("blocked", "recommendation-only") else 0
    except (Invalid, OSError) as exc:
        print(f"model_optimization: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
