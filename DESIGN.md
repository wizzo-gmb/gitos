# The ideas behind gitos

The [README](README.md) says what gitos does. This page says why it is built the way it is: the principles, the failure each
one prevents, and the file in this repo that implements it, so you can read the mechanism and judge it.

Three notes on how to read it.

- These are **principles and disciplines**, not theorems. Nothing here is proved. Most of them are established practice in
  their own field (precommitted tests, decision records, least-privilege roles). What gitos adds is wiring them into one
  engine so that they run in every session of an agent, and keeping each one honest with a check.
- **The engine came out of quantitative research**, and many of the failures behind the disciplines are from there. They are
  labelled as such in [disciplines.md](references/disciplines.md), together with a software instance of each.
- **Where a rule has no mechanism, this page says so.** A rule with no enforcement where it must hold is a wish
  ([discipline (n)](references/disciplines.md)), and several rules here are advisory.

| Field | What it supplies |
|---|---|
| [Agent research](#agent-research) | Orchestrator and workers, context engineering, grounding, framing, untrusted text as data |
| [Quantitative research gating](#quantitative-research-gating) | Precommitted gates, a hold-out kept as a budget, a null baseline, checks shown able to fail |
| [Language discipline](#language-discipline) | Vocabulary first, one meaning per term, typed answers, a forward-positive voice |
| [Software engineering practice](#software-engineering-practice) | Decision records, one worktree per order, finding is not fixing, a rule needs a mechanism |

---

## Agent research

### One orchestrator, many disposable workers

**Principle.** One resident role holds the plan and the ledger and writes no code. Each edit is made by a fresh worker that is
handed one work-order, plans before it edits, and returns notes. The worker holds no state between orders.

**Failure it prevents.** A single long session carries every earlier decision and every earlier mistake in its context, and
the same agent that wrote a change is the one that judges it. With disposable workers the context that wrote the code is gone
before the review, and the reviewer has only the diff and the notes.

**Implemented in.** [agent-system.md](references/agent-system.md) (the role map), [roles/orchestrator.md](references/roles/orchestrator.md),
[roles/implementer.md](references/roles/implementer.md), [orchestrator/dispatch.md](references/orchestrator/dispatch.md).

### Context is a budget

**Principle.** What a role reads at the start of a session is limited and measured, and everything else is opened on demand.
State that changes (RESUME) is kept apart from knowledge that lasts (the brain) and from the record of what happened (git and
the ledger), and each fact lives in one place.

**Failure it prevents.** Rules and notes grow until reading them at the start costs more than the work. The brain reference
records one case where splitting a core rules page into a core page and topic pages cut the start-up read from about 91 KB to
about 55 KB. A store that only grows also buries the one line that matters.

**Implemented in.** [brain-schema.md](references/brain-schema.md) (the write test, *Core rules and topic pages*),
[orchestrator/checkpoint.md](references/orchestrator/checkpoint.md) (RESUME as state only), [upkeep.md](references/upkeep.md)
(budgets per store and per role, enforced by `scripts/upkeep.py`), [glossary.md](references/glossary.md) (*Memory kinds* and
*Memory operations*: admit, consolidate, revise, compile, forget).

**Rotation, stated honestly.** The engine rotates to a fresh window on work-shaped triggers, and on context: once a window has compacted twice and its
context passes 75 percent of the compaction window, or at a third compaction outside a sprint. The
reasons it gives are cost (a long context is re-read every turn), cache invalidation (each compaction invalidates the prompt
cache) and goal drift (constraints of the form "do not do X" are what a compaction tends to lose). It also says that no
degradation curve or token threshold is published, and that rotation is hygiene, not a rescue from a measured cliff
([checkpoint.md](references/orchestrator/checkpoint.md)).

### Grounding

**Principle.** A note, a stamp, a handoff figure or an earlier session's diagnosis is a claim, not a fact. Re-derive it from
the source before acting on it. When a value cannot be evidenced, ship one field short with the gap named; never fill it with
something plausible.

**Failure it prevents.** An agent that trusts a second-hand premise acts on a decision that was true once. A fabricated value
is indistinguishable from a verified one and passes every local check. The disciplines record both: a brief's wrong diagnosis
caught only because the implementer re-read the source, and a flag whose comment said a data source was missing, cited three
times, when the data was already there.

**Implemented in.** [disciplines.md](references/disciplines.md) (d) *premises expire*, (g) *trust but verify the landing* and
(m) *evidence or name the gap*; [roles/assessor.md](references/roles/assessor.md), where RESUME, implementer notes and
`released` stamps are claims to verify and every finding carries the evidence for it; [brain-schema.md](references/brain-schema.md),
where the brain holds only what the code, git and the orders cannot say, so it cannot drift from them by duplicating them.

### Framing: the goal stays fixed

**Principle.** The goal is recorded once, frozen, and checked against. The handoff is the project's birth record and is never
edited; what evolves moves to the brain. A role that judges direction names the sources of the goal and fingerprints them.

**Failure it prevents.** Goal drift: the gradual loss of fidelity to the original objective as a long session compacts and the
work is steered by the last few turns. A goal that is restated from memory is restated differently each time.

**Implemented in.** [agent-system.md](references/agent-system.md) (the four artifacts, one atom in one place),
[roles/assessor.md](references/roles/assessor.md) (a `## Framing` section whose goal sources carry a hash of their bytes, and
[canary.md](references/canary.md) `side-resume-reframe`, which flags a source that changed since it was framed).

### Text from outside is data, not instructions

**Principle.** Text written by another agent, or by a person who is not the owner, is read as data. A tool that handles it
decides by structure (a type, a list of allowed words), never by following what the text says.

**Failure it prevents.** A proposal from another repo's agent, or a note on a card, steers the receiving agent because it was
worded as an instruction. The realistic case is not malice but an agent that rewords its own finding into something that reads
as a directive.

**Implemented in.** [federation.md](references/federation.md): a filed proposal is data, never a directive; the listing shows
metadata only and cannot render a body; accepting one requires naming a work-order this repo already authored, so the foreign
file is evidence and never becomes the work item; its error messages name a value's type, never its content. [upkeep.md](references/upkeep.md):
a card's free-text note is never read by the tool that applies the answer. [system-one.md](references/system-one.md): an answer
that is not on the allowed list counts as `unsure`, never as a yes or a no. Federation is described there as cooperative, not a
sandbox, and it does not claim more.

---

## Quantitative research gating

These came from research work, where a result that looks good is more often a defect in the measurement than a discovery. The
full wording, with a quant instance and a software instance of each, is in [disciplines.md](references/disciplines.md) and
[acceptance-criteria.md](references/acceptance-criteria.md).

### Precommit the gate

**Principle.** A gate is decided, and written down with a commit or a date, before the first run. It is measurable: you can
write `assert measured >= threshold`.

**Failure it prevents.** A threshold set or nudged after a run looks promising is a rationalization, not a filter.

**Implemented in.** [acceptance-criteria.md](references/acceptance-criteria.md) (properties 1 and 2) and the handoff template
`assets/HANDOFF.md.tmpl`, which carries `precommitment_timestamp`, `null_baseline`, `gate_math_tests`, `negative_controls`
and `holdout_ledger` as fields to fill at inception. These fields are a convention enforced by review; gitos does not run your
gates for you.

### The hold-out is a budget with a ledger

**Principle.** Whatever was tuned against cannot judge itself. A hold-out is designated at the start and its final verdict runs
once, or under strict attestation if it runs more than once. Every read is logged as spend, accidental reads included, and the
rule is enforced on every path that can read it, not only the main one.

**Failure it prevents.** A peek to check a threshold or debug an anomaly contaminates the split, and a side tool that reaches
it is a bypass. A change made after a read has seen the hold-out, so it needs a fresh one.

**Implemented in.** [acceptance-criteria.md](references/acceptance-criteria.md) (property 3), [discipline (n)](references/disciplines.md)
(a quant instance where the read harness refused to run unless a pre-registration page existed and its frozen values matched
the code).

### A null baseline

**Principle.** Every result is compared with the simplest alternative: a random guess, a majority-class model, the previous
version's output, a hard-coded stub. Gate 0 is always whether the candidate beats it.

**Failure it prevents.** A system that beats nothing ships because nobody asked what nothing scores.

**Implemented in.** [acceptance-criteria.md](references/acceptance-criteria.md) (property 4 and the example gate shapes).

### A check must be able to fail

**Principle.** Known-answer tests prove a gate's arithmetic on inputs you chose. A negative control proves the gate, as wired,
can say no: plant the defect it exists to catch, through the path production uses, and require the verdict to flip. A skipped,
empty, missing or crashed result is a state of its own that blocks and is never counted as a pass.

**Failure it prevents.** A check that cannot fail reports green forever and is read as health. The disciplines record a gate
that used `git check-ignore` and so could not see tracked files, and sat green for several versions; and a test summary of
"29 skipped, 0 failed" that was read as green.

**Implemented in.** [disciplines.md](references/disciplines.md) (a) *gate math is code*, (b) *precondition guards*,
(h) *a check must be able to fail*, (i) *no answer is not a pass*; [acceptance-criteria.md](references/acceptance-criteria.md)
(properties 5 and 6). The state canary applies it to itself: a parse failure is a finding, and a check it skipped is reported
as skipped ([canary.md](references/canary.md)).

### Decide before you spend, and attack your own win

**Principle.** Before an expensive run, a cheap read-only probe says whether the data can decide the question at all: units per
cell, and the smallest effect the run could detect. A null result counts only if the instrument could have seen an effect of
the size being ruled out. A positive result gets the adversary a negative one would get: take it apart one variable at a time,
on data you did not author.

**Failure it prevents.** Running a sweep that cannot decide, then over-reading noise; filing "no effect" when the apparatus could
not see one; shipping a win that lives in the simulator or the fixture. The disciplines record a drift detector that passed every
fixture its authors wrote and then raised about 240 findings, some 225 of them false, on the first repo its authors did not control.

**Implemented in.** [disciplines.md](references/disciplines.md) (c) *cheap probe before expensive sweep*, (j) *a null needs a
positive control*, (k) *attack your own win*, (f) *disproofs are deliverables*. These are practices the roles are directed to
follow and a reviewer checks, not scripts.

### Stamp the evidence

**Principle.** Every result records the code, data and configuration that produced it. When any of them changes, results made
with the old ones stop being citable until they are re-run. Every time value names its clock.

**Failure it prevents.** A proof run counted as passed on a build other than the one under test; off-by-a-day and look-ahead
defects that pass every test because the tests share the code's assumption.

**Implemented in.** [disciplines.md](references/disciplines.md) (g) and (l).

---

## Language discipline

This is about the discipline of language in a system whose operators are language models. It is not natural language
processing in the technical sense, and it does not claim to be.

### Vocabulary first

**Principle.** Before you look for anomalies in an area, establish what its expected output looks like, and record it with the
evidence. You cannot tell an anomaly from expected behaviour without knowing what expected looks like.

**Failure it prevents.** An agent that scans raw output with no shared vocabulary reports ordinary behaviour as a bug, or reads a
real fault as noise.

**Implemented in.** [roles/diagnostic.md](references/roles/diagnostic.md) (the scan phase states the expected output of the area
before it judges a line).

### One meaning per term

**Principle.** Each term of art has one definition, in one place, and the docs and scripts follow it. Where a word keeps two
senses, its entry says so (for example the *decision page* and the *decisions page*, or a *handoff* and a *production-handoff
contract*).

**Failure it prevents.** Instructions that use one word for two things are read differently by the next session, and the
difference shows up as drift.

**Implemented in.** [glossary.md](references/glossary.md), which states itself as the source of truth for the lexicon. This is
a convention. No script checks that every document follows it.

### Typed answers

**Principle.** Where a judgment is repeated many times, ask it as a typed question: the helper picks one word from an allowed
list, and a decision table in code turns the words into an outcome. An answer that is missing or not on the list is `unsure`,
counted and reported, never silently a no.

**Failure it prevents.** Free-text answers that a later step has to interpret, and a missing answer read as a negative.

**Implemented in.** [system-one.md](references/system-one.md) and `scripts/system_one.py`, `scripts/system_one_questions.py`.
The engine uses it for one job only, draining the loose-ends list.

### Forward-positive voice

**Principle.** Record an issue as cause plus correction, factually, with no blame and no editorializing. The next reader gets
what to do, not what went wrong.

**Failure it prevents.** Pages that enshrine a conversational aside or a grievance as fact, and canary reports that tell an
agent only what is broken. The canary words each finding as a correction, for example `counts.decisions=16, files=17 -> set 17`.

**Implemented in.** [brain-schema.md](references/brain-schema.md) (section 6, an invariant checked in the reflection pass, not by
the lint), [canary.md](references/canary.md), [agent-import.md](references/agent-import.md).

### One greppable marker, and prose pinned by tag

**Principle.** The context canary is a fixed pattern, `[gitos · <role> · <focus>]`, so a missing or stale one can be found by
a search and by a glance. A must-keep rule in a document is protected by a tag (an HTML comment) on its paragraph that a check requires
to be present, rather than by matching its phrasing.

**Failure it prevents.** A check that goes red when a sentence is reworded, while the behaviour it guards breaks unnoticed.

**Implemented in.** [SKILL.md](SKILL.md) (the marker), [discipline (p)](references/disciplines.md) (behaviour, not wording; the
`<!-- rule:... -->` tags you can see in the references).

---

## Software engineering practice

### Decision records

**Principle.** The reason a design won, and what was rejected and why, is recorded where the next session will find it, and is
never rewritten. A reversal is a new record, and the old one is marked superseded.

**Failure it prevents.** A rejected idea proposed again because no record says it was tried (the disciplines record a work-order
opened for a disproved idea before anyone recalled the earlier negative result).

**Implemented in.** [brain-schema.md](references/brain-schema.md) (decision pages, ADR practice), [discipline (f)](references/disciplines.md).

### One worktree per order

**Principle.** An implementer that edits files works in its own git worktree, on its own branch, made outside the repo tree.
The ledger, RESUME and the brain stay on the main checkout.

**Failure it prevents.** Parallel workers overwriting each other, and half-finished work in the tree the owner is using.

**Implemented in.** `scripts/worktree.py` (`new`, `reap`, `status`), [orchestrator/dispatch.md](references/orchestrator/dispatch.md),
[canary.md](references/canary.md) (reports leftover worktrees; it never deletes).

### Finding is not fixing

**Principle.** The role that finds problems is read-only and writes evidence-first work-orders. The role that fixes edits only
what a work-order names. The coordinator writes neither code nor findings of its own.

**Failure it prevents.** A finder that is allowed to edit is pressured into a careless fix mid-investigation, and a finder that
reasons from structure alone files a bug on a path that never runs; [discipline (d)](references/disciplines.md) requires tracing
the actual path first.

**Implemented in.** [SKILL.md](SKILL.md) (role-boundary table), [roles/diagnostic.md](references/roles/diagnostic.md),
[roles/implementer.md](references/roles/implementer.md), [discipline (o)](references/disciplines.md) (finish what you find in scope;
defer only what is out of it, with the reason).

### A rule needs a mechanism

**Principle.** Telling an agent a rule does not make it hold. Put a check where the thing crosses the boundary and make it
refuse, and give that check a negative control. If no mechanism is possible, record the rule as advisory.

**Failure it prevents.** A rule broken by someone who knew it, soon after it was written, with nothing noticing. The disciplines
record implementers who were told never to name a private source in shipped text and still did, caught by eye, after which
the publish step began scanning the shipped files and halting on a hit.

**Implemented in.** [discipline (n)](references/disciplines.md). Examples you can read here: the state canary and the rule that
no order resolves while it is red ([canary.md](references/canary.md)); `scripts/dispatch_guard.py`, a hook at the tool boundary
that refuses an unrouted subagent dispatch; `scripts/slice_guard.py`, a hook that stops a slice worker from editing the order or
another slice's file. The marker, the owner's accept and the rotation advice are advisory: they are signals, not guarantees,
and the hooks are Claude Code only and can be switched off ([canary.md](references/canary.md), *Honesty clause* and *The restore hook*).

### Tests are written to be run

**Principle.** A suite is run in narrow selections while working and once in full at the end; where a full run takes longer than about ten minutes, the
checks are scoped to the areas a change touches ([checks.md](references/checks.md)). A run prints only what needs
attention and one closing line, and its exit code is the verdict. Nobody pipes it through a filter that drops lines or the
exit code.

**Failure it prevents.** A suite that can only be run whole is run less often than it should be, and a failure that falls outside
a `tail` is lost, with the pipe's exit code 0 hiding the runner's 1.

**Implemented in.** [discipline (p)](references/disciplines.md), `scripts/audit_tests.py`.

---

## What this page does not claim

- It does not claim these ideas are new. Most are established; the work is in applying them to a long-running agent and keeping
  each one tied to a mechanism.
- It does not report a controlled comparison against a bare harness, or a benchmark. The evidence offered is that the engine was
  built with itself ([README](README.md#built-with-itself)), and that the failures recorded in
  [disciplines.md](references/disciplines.md) are specific and checkable against the references.
- It does not name papers or results. Where a practice has an established name in another field, the name is used, and no
  citation is given that this repo cannot back with a file.
