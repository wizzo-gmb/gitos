# gitos

**A work-order ledger, a memory and a set of roles for AI coding agents, installed as one Claude Code skill.**

gitos turns a repo into a project an agent can run for weeks without drifting. You talk to one orchestrator window.
It keeps a ledger of the work, hands each task to a scoped worker, checks what comes back, and writes down what it
learned so the next session starts informed instead of cold. Questions that need you land on a local web page, the
owner board, instead of scrolling past in chat.

![The gitos owner board: orders in progress, awaiting accept, ready to start, waiting and parked](.github/readme/board.png)

<sub>The owner board of a demo repo, a fictional weather-alerts service. Every order, slice and card above is staged.</sub>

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
