# gitos

**An engineering method for long-running AI coding agents: a work-order ledger, a memory that compounds, verified landings and drift detection, installed as one Claude Code skill.**

Coding agents are capable. What breaks over weeks of work is discipline: the context drifts away from the goal, "done" is
reported without being checked, and what the agent learned is gone when the window closes. gitos is a method for that
problem, not a prompt pack. It takes practices from quantitative research (precommitted gates, hold-outs, a check that must be
shown able to fail), agent research (one orchestrator, short-lived scoped workers, a budgeted memory) and language discipline
(one meaning per term, typed answers, outside text treated as data), and wires them to run in every session. The ideas and
the file that implements each: [DESIGN.md](DESIGN.md).

**It was built with itself.** Since 2026-06-19 the engine has been developed under its own rules: 88 versions, more than
1,400 commits, 203 resolved work-orders and a 474-gate self-test (measured 2026-12-05; how to check each figure, and what
they do not prove: [Built with itself](#built-with-itself)).

![The gitos owner board: orders in progress, awaiting accept, ready to start, waiting and parked](.github/readme/board.png)

<sub>The owner board of a demo repo, a fictional weather-alerts service. Every order, slice and card above is staged.</sub>

[Quick start](#quick-start) · [Built with itself](#built-with-itself) · [Against a bare harness](#against-a-bare-harness) ·
[How it holds up](#how-it-holds-up) · [DESIGN.md](DESIGN.md)

---

## Why gitos

- **One resident orchestrator, many short-lived workers.** You keep a single point of contact that holds the plan and the
  ledger. The edits happen in disposable workers, one fresh worker and one git worktree per work-order.
- **A ledger of work-orders.** Every task is a markdown file with a scope, a severity and a status. Nothing lives only in a
  chat, so a new session picks up from the files.
- **Finding is separated from fixing.** A read-only diagnostic role writes evidence-first work-orders. It is never asked to
  edit, so it is never pressured into a careless fix.
- **Scoped, plan-first implementers.** A worker is handed one work-order, plans before it edits, touches only the files that
  order names, and writes notes the orchestrator checks.
- **Landings are verified, not trusted.** The orchestrator reads the diff and adjudicates each note (accept, defer, reject)
  before it commits and resolves the order. Work that has landed waits on the board for your accept.
- **A brain that compounds.** Each repo keeps a small, linted knowledge base of decisions, conventions and traps: the things
  the code and git do not say. Every session starts from it.
- **An owner board.** Plans, sends to outside parties and questions asked while you were away become cards on a local page.
  You see the ledger live, and you can accept, send back, park or reprioritize an order from it.
- **Sprints.** Let the orchestrator work the orders you cleared while you are away, in a visible session you can step into
  (Windows only for now).
- **A drift canary.** Every reply opens with a role marker line. When it goes missing, context has degraded, and a
  deterministic check on the ledger and the brain says what state has drifted.

You stay the operator. gitos is the discipline underneath.

## Quick start

```bash
# 1. Install the skill (a plain clone, so updating is a git pull)
git clone https://github.com/wizzo-gmb/gitos.git ~/.claude/skills/gitos

# 2. In the repo you want to run with gitos, start Claude Code and invoke it
cd your-repo
claude
> /gitos
```

On a fresh repo `/gitos` routes to **Inception**: a short interview, then it lays a `.gitos/` folder (ledger, brain, owner
board) and hands you to the orchestrator in the same window. On a repo that already has one it resumes by what you ask for.
Then describe what you want built or fixed.

Open the board any time with:

```bash
python .gitos/board/board.py ensure     # prints http://127.0.0.1:<port>/
```

(Prefer to clone elsewhere? Copy the contents into `~/.claude/skills/gitos` instead. *Updating* below then means re-copying
rather than `git pull`.)

## How it works

| Role | When | What it does |
|---|---|---|
| **Inception** | once | Scaffolds the `.gitos/` home and the brain, then hands off. |
| **Orchestrator** | ongoing | Drives the build, owns the work-order ledger, dispatches workers, verifies landings, stewards the brain. |
| **Diagnostic** | on demand | Read-only finder: investigates and writes evidence-first work-orders. Never edits. |
| **Implementer** | dispatched | Lands one work-order. Edits only what that order's scope names. |
| **Assessor** | when you ask | Read-only outside read of whether the work serves the goal. Leaves a dated report. Never edits. |

**One window, one flow.** You work with the orchestrator. It proposes work-orders on the ledger and you confirm them.
Each confirmed order runs plan-first in its own implementer and worktree, scoped to the files the order names. When
the work lands, control returns to the orchestrator: it reads the diff, adjudicates the worker's notes, commits, updates the
ledger and the brain, and moves on. To run a single order yourself, point a fresh window at it (*"implement `wo_046`"*) and
it lands as an implementer, not as the orchestrator.

The idea behind it: an agent reasons better over a project's real artifacts and decisions than over generic assumptions, and
long work drifts without a ledger, role boundaries and a check between steps. gitos wires those together so they run every
session without you assembling them by hand. The map of roles and the brain: [agent-system](references/agent-system.md).

## Built with itself

gitos has been run on its own source repo since the first commit, 2026-06-19. Every change to the engine goes through the
ledger, a scoped worker, the orchestrator's review and the self-test, which is the loop this README describes. The figures
below were measured on 2026-12-05.

| Figure | Value | How to check it |
|---|---|---|
| Versions | 88 (v1 on 2026-06-19, v88 on 2026-12-05) | `VERSION` and the 88 entries of [CHANGELOG.md](CHANGELOG.md). v1 to v4 predate this public repo, whose first release is v5. |
| Commits | more than 1,400 (1,448 on 2026-12-05) | `git rev-list --count HEAD` in the development repo, which is private. This repo is the published payload and carries the release commits. |
| Resolved work-orders | 203 | Files in the development repo's `work-orders/resolved/`. The changelog names 165 distinct work-orders (WO-nnn) in its entries, which you can count here. |
| Self-test | 474 gates in 85 test areas | `python .gitos/tools/selftest.py --list` in the development repo. The runner prints failures and one closing line, `N/N passed`; exit 0 only when all pass. |
| Disciplines | 16, lettered (a) to (p) | [disciplines.md](references/disciplines.md) |
| Reference documents | 39 | `references/` |

**What this shows:** one engine with 88 releases was developed over five and a half months by its own method, and the
ledger, the brain and the gates stayed usable at 200+ orders. The disciplines are not decoration: each one in
[disciplines.md](references/disciplines.md) records a failure that happened in this project or in the research the engine
came from, for example a check that went unnoticed as blind for several versions, and a drift detector that raised about 240
findings, some 225 of them false, the first time it ran on a repo its authors did not control.

**What this does not show:** it is one project with one main operator, and there is no controlled comparison against a bare
harness. The figures measure activity and process, not the quality of the result. The ledger and self-test figures can be
checked only by someone with the development repo; the changelog and the references are the public record.

## Against a bare harness

A bare agent harness is a good start and does a lot: it reads a project instructions file, keeps memory notes, runs
subagents, and can plan before it edits. The table is about what tends to be missing after weeks of work, and what gitos adds
for each. It is a list of mechanisms you can read in this repo, not a benchmark.

| Need | A bare harness | With gitos | Detail |
|---|---|---|---|
| Memory across sessions | An instructions file and memory notes carry over. They hold whatever was last written, and typically nothing decides when an entry stops being true. | A brain that admits only what the code, git and the orders cannot say; a state-only RESUME rewritten at each checkpoint; owner rules with a scope, an end and a review date; a deterministic keeper that finds expired, duplicate and contradicted entries. | [brain](references/brain-schema.md), [keeper](references/upkeep.md) |
| Drift detection | You notice that replies have changed, or you do not. | A role marker on every reply, a `CLAUDE.md` anchor the harness reloads, a state checker for the ledger and the brain, and a hook that restores state after compaction. | [canary](references/canary.md) |
| Verified landings | The agent reports that a task is done. | The orchestrator reads the diff and adjudicates each note of the worker. No order resolves while the state canary is red. The owner accepts from the board. | [discipline (g)](references/disciplines.md), [resolve](references/orchestrator/resolve.md) |
| Evidence gates | Tests you write run. Nothing asks whether a check could ever fail. | The handoff records each gate before the first run, with a null baseline, a hold-out ledger and a negative control. A gate that was never seen to block is treated as a claim. | [acceptance criteria](references/acceptance-criteria.md) |
| Scope control | Plan mode and permissions bound what a session may do. The scope of a task is the prompt. | The scope is a written section of a work-order. A worker edits only that, in its own git worktree, and lists any deviation. The orchestrator checks the diff against it. A hook stops a slice worker from editing the order or another slice's file. | [implementer](references/roles/implementer.md) |
| Finding versus fixing | The same agent finds a problem and fixes it in the same turn. | A read-only diagnostic writes evidence-first work-orders and cannot edit. Fixes are dispatched separately. | [diagnostic](references/roles/diagnostic.md) |
| What was ruled out | It lives in the chat that is gone. | A tested and rejected idea is recorded, with the conditions it was tested under, on a decision page or in the order. | [discipline (f)](references/disciplines.md) |
| Questions for the owner | A question in chat scrolls past, and waits while you are away. | A card on a local board. The answer is a file the agent reads at its next step. | [owner board](references/owner-board.md) |

The cost is ceremony. A one-line fix does not need a work-order, and the skill says not to trigger for a single known bug.
gitos pays off on work that spans many sessions and many orders.

## How it holds up

The three places where long agent work usually fails, and what gitos does at each. Every statement links to the file that
carries it. The reasoning behind each is in [DESIGN.md](DESIGN.md).

### Memory management

- **A write test keeps the brain small.** A fact enters the brain only if it will outlive the current window, is missing from
  the code, git, `CLAUDE.md` and every work-order, and a future session would get something wrong without it. A decision page
  is never rewritten: a reversal is a new page and the old one is marked superseded. The brain index is generated, capped at
  200 lines, and there is no log, because `git log` is the log. [brain schema](references/brain-schema.md)
- **RESUME holds state, not history.** What is running, what is in flight, who is waited on and the next three steps; rewritten
  in place at every checkpoint, under 150 lines and 8,000 characters, with at most ten short-term notes, each ending in a
  checkable `until`. [checkpoint](references/orchestrator/checkpoint.md)
- **Owner instructions are admitted, then promoted on evidence.** A new instruction enters working memory with a scope, the roles
  it applies to and an end. It moves to the brain's standing rules only on the owner's explicit word, a protected class or
  reaffirmation across rotations, never on the agent's own reading of the stakes. Two entries on one key resolve by a fixed
  order (cardinal, then narrower scope, then standing over directive, then newer), and the loser is marked superseded, not
  deleted. A rule that a gate or hook now enforces is replaced by a pointer to that mechanism. [glossary](references/glossary.md),
  [keeper](references/upkeep.md)
- **A keeper retires what has gone stale.** `scripts/upkeep.py` makes no model call. It reports expired, duplicate,
  contradicted, misplaced and over-budget entries (the core rules page is held to 10,000 characters; start-up reads have a
  total per role), proposes the exact edits, applies the mechanical ones in one commit that can be reverted, and sends only
  the judgment calls to the owner as cards. [keeper](references/upkeep.md)
- **Compaction is expected.** A `SessionStart` hook reprints RESUME, its freshness and the live facts after a compaction or a
  `/clear`, and counts compactions: at the second one it prints a rotation line, which means a checkpoint and a fresh window.
  The rotation rule rests on three stated costs (a long context is re-read every turn, compaction invalidates the prompt cache, and compaction loses
  constraints) and says plainly that no degradation threshold is published. [checkpoint](references/orchestrator/checkpoint.md)
- **Records are forward-positive.** An issue is written as cause plus correction, factually, with no blame, so the next session
  reads what to do rather than what went wrong. [brain schema](references/brain-schema.md)

### The canary

- **The context canary.** Every reply opens with `[gitos · <role> · <focus>]`, and the focus is recomputed each reply. A missing,
  wrong or stale marker is evidence that context has degraded; a second slip in a window recommends a checkpoint and a fresh
  window. [SKILL.md](SKILL.md)
- **The state canary.** `scripts/canary.py` is read-only, stdlib-only and deterministic. It checks the ledger against the order
  files, the brain's counts against the pages on disk, dead links, leftover worktrees, and the size and hygiene of RESUME. A parse
  failure is a finding and a skipped check reports as skipped, so it cannot read clean by failing quietly. It is reported at
  start, and no order is resolved while it is red. A repo cannot switch a category off. [canary](references/canary.md)
- **The marker survives compaction.** The skill's directive is lost when a context compacts, so the same instruction is also
  laid in the repo's `CLAUDE.md`, which the harness reloads into every window, and a restore hook reprints it. The canary
  flags the anchor if it goes missing or stale.
- **The limits are stated.** The marker is a signal, not a guarantee: a slipped agent is the least reliable detector of its own
  slip, so the monitor sits outside it, and the operator's glance at the first line is the final check. The hooks are Claude
  Code only and can be switched off. [canary](references/canary.md)

### Gates and evidence

- **Gates are committed before the run.** The handoff records each gate, its threshold and its evaluation surface, a null
  baseline, where the known-answer tests live, where each hold-out read is logged and the commit or date the gates were written.
  A gate set after a result looked good is a rationalization, not a filter.
  [acceptance criteria](references/acceptance-criteria.md)
- **The hold-out is a budget.** It is designated at the start and read once for the final verdict, or
  under strict attestation if it is read more than once. Every read, accidental ones included, is logged as spend. A change made after a read has seen the hold-out needs a fresh one. A side tool that reaches
  the hold-out is a bypass. [acceptance criteria](references/acceptance-criteria.md)
- **A check must be able to fail.** Before a gate's green counts, the defect it claims to catch is planted through the path
  production uses, and the gate must block. A skipped, empty or crashed result is a state of its own that blocks, never a pass.
  [disciplines (h) and (i)](references/disciplines.md)
- **A null needs a positive control.** "No effect" is filed as a disproof only if the instrument could have seen an effect of the
  size being ruled out; otherwise it is inconclusive. A positive result gets the adversary a negative one would get: one
  variable removed at a time, on data the author did not write. [disciplines (j) and (k)](references/disciplines.md)
- **Disproofs are recorded, and "done" is a claim.** What was ruled out, and under what conditions, is written down so nobody
  runs it twice. A worker's report is checked against the diff, a grep or the output file before an order resolves.
  [disciplines (f) and (g)](references/disciplines.md)

## What is in it

### Owner board

A small local web app in every gitos home (`.gitos/board/`), stdlib-only Python on a loopback address. Orders show as a
list, a board of columns (in progress, awaiting accept, can start, waiting, held, parked) and a dependency graph, and the
page updates as the ledger changes. A plan with several items, a send to an outside party, or a question left while you are
away becomes a decision card you answer there; an answer is a file in the home, and the agent reads it at its next step. A
repo can add its own views, and a workspace of several repos can share one board.
Detail: [owner board](references/owner-board.md).

![Decision cards on the owner board: a plan to approve and a question with a recommended option](.github/readme/decisions.png)

### Sprint mode

Say "start a sprint" in an orchestrator window and it works through the orders you cleared in its own visible PowerShell
window while you are away (Windows only for now). It uses the same orchestration as a normal window: parallel implementers,
one worktree per order. It stops on anything outward or shared (a push, a deploy, a migration), rotates itself into a fresh
session after two compactions, reports on the board's Sprints view and has a Stop control per sprint. Named sprints can run
side by side on separate orders. Operator guide: [sprint mode](references/sprint.md).

```bash
python ~/.claude/skills/gitos/scripts/gitos-sprint.py [REPO] --window --autocompact 500k --effort medium
```

### The assessor

The orchestrator wrote the plan, so it is the wrong judge of whether the plan is right. Open a fresh window and say *"assess
this project"*. The assessor reads the goal and the raw evidence, treats the resume, implementer notes and "landed" stamps as
claims to verify, and writes a dated report with evidence per claim and numbered recommendations. It never edits and never
runs during a sprint. The orchestrator puts the report to you as one board card. Brief: [assessor](references/roles/assessor.md).

### Loose ends and the drain

A follow-up an implementer names, or a small gap found on the way, is written on the repo's loose-ends list so the current
order stays on track. A **drain** clears that list between orders: every item becomes exactly one proposal (join a related
order, a new order, park it, ask you, close it), with context gathered by code. By default a helper on the cheapest model the
harness offers answers the drain's questions, and code applies the decision tables, so the main model does not read the list
row by row. Detail: [system one](references/system-one.md).

### Federation (optional, off by default)

If you run gitos in more than one repo on one machine, the instances can find each other: an orchestrator that finds a bug
belonging to a sibling can file it there, and one can read a sibling's brain when that sibling allows it. Two-stage consent
(opting in is one decision, exposing your brain another), and a filed proposal is data, never a directive. It is cooperative,
not a sandbox. Detail: [federation](references/federation.md).

```text
federation status                        who else is on this machine, and what they allow
federation set --consultable on          let siblings read this repo's brain  (off by default)
federation file <target> --title ...     file a finding into a sibling's intake
```

### Lenses (optional, off by default)

Bring your own specialist prompt (a math lens, a niche-research lens) into the engine with `/gitos agent import`. A lens is
domain-tagged context any role reads when the domain matches, within that role's boundary: a read-only role stays
read-only. A repo turns lenses on in `<home>/lenses.json`. Detail: [lenses](references/lenses.md).

### Model optimization (optional, off by default)

`/gitos optimization` maps light, standard and deep tasks to the model and effort choices of your harness, within the ceiling
of the orchestrator you chose. The mapping can be set for Claude Code or Codex. Requested settings are kept distinct from
what the harness confirms it ran. Detail: [model optimization](references/model-optimization.md).

## Updating

The **engine** and a **repo's adoption** of it are two layers:

```bash
cd ~/.claude/skills/gitos && git pull     # 1. update the installed engine (git-clone installs)
/gitos upgrade                            # 2. per repo, adopt the new directives
```

`/gitos upgrade` reconciles that repo against the installed engine, and on a git-clone install it offers to `git pull` the
latest first, so step 1 can happen inside the command. A bare `/gitos upgrade` with nothing newer installed is a safe no-op.
After a pull, reload your editor so the agent loads the new skill. Procedure: [upgrade](references/upgrade.md).

## Commands

`/gitos` detects the repo's state and routes automatically, or you can name the mode:

```text
/gitos                 detect state + route (Inception on a fresh repo; else by intent)
/gitos orchestrator    resume the Orchestrator: drive the project, dispatch + verify work
/gitos upgrade         adopt the latest engine directives (idempotent; a no-op if already current)
/gitos diagnostic      a read-only audit pass -> evidence-first work-orders
/gitos assess          an outside read-only assessment: is this the right work for the goal?
/gitos agent import    import your own specialist prompt as a domain-tagged "lens"
/gitos agent list      list the lenses you've imported (the registry)
/gitos optimization    inspect, enable, disable, or configure repo-local model routing
```

## License

MIT. See [LICENSE](LICENSE).
