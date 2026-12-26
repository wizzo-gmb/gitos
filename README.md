# gitos

An operating method for AI coding agents on projects that run for months. Installed as a Claude Code skill.

gitos gives a repository a work ledger (its tasks, kept as files), a long-term memory, five roles with written boundaries, and a
local page where the owner follows the work and makes the decisions. One orchestrator holds the plan. Short-lived workers make the
changes, each in its own git worktree. Outside an unattended run, work is recorded as finished once the orchestrator has read the
change and you have accepted it.

![The owner board: orders by state, their slices, and the share of each severity](.github/readme/board.png)

<sub>The owner board of a demonstration repository. The orders and decision cards shown are invented.</sub>

[Install](#install) · [The method](#the-method) · [Lifecycles](#lifecycles) · [What it provides](#what-it-provides) ·
[Theory](#theory) · [Guarantees and limits](#guarantees-and-limits) · [Reference](#reference)

---

## The problem

Coding agents handle single tasks well. Over weeks of work, four problems appear:

- Constraints are lost when a long session is compacted or closed.
- The agent that made a change is also the one that reports it finished.
- A fix grows while it is being made, and nothing records what it was meant to cover.
- An idea that was already tested and rejected is proposed again.

These are problems of process. gitos addresses them with files that persist between sessions, separate roles, and scripted
checks.

**Compared with Claude Code alone.** Claude Code already reads `CLAUDE.md`, keeps memory notes, runs subagents and can plan before
it edits. gitos builds on those and adds what long work tends to lack: a written scope that each diff is read against, memory
entries that are reviewed and retired, acceptance kept separate from the worker's report, and a record of what was ruled out. For
work that fits in one session, Claude Code alone is enough.

## Install

Requires Claude Code, Python 3 and git. The scripts use only the Python standard library.

```bash
# macOS, Linux, Git Bash
git clone https://github.com/wizzo-gmb/gitos.git ~/.claude/skills/gitos
```

```powershell
# Windows PowerShell
git clone https://github.com/wizzo-gmb/gitos.git "$HOME\.claude\skills\gitos"
```

Open Claude Code in your repository and type `/gitos`. If the repository does not use gitos yet, a short interview and a scaffold
come first. Then say what you want built or fixed. The orchestrator writes it up as a work-order and asks you to confirm. A worker
builds it, the orchestrator checks the diff, and the result waits for you to accept or send back.

**What it adds to your repository.** A `.gitos/` folder (ledger, memory, board), a block in `CLAUDE.md`, hooks in
`.claude/settings.json`, agent definitions in `.claude/agents/` and a few lines in `.gitignore`. It also adds a pointer to Claude
Code's memory for the project. It is set up only after you confirm the project root, and it
overwrites no existing state. A directory without git is initialised during setup. `.gitos/` is committed with your code, so in a public
repository it is public.

**To remove it.**

1. Stop what is still running for this repository: the owner board, a sprint, a managed window.
2. Before removing any worktree (in `<repo>.worktrees/` or `.claude/worktrees/`) or `wo-*` branch, merge or keep the work in it. Do not force a removal.
3. In the repository, delete only what gitos added: the block in `CLAUDE.md` from `<!-- gitos:agent-system START -->` to
   `<!-- gitos:agent-system END -->`; the hook entries in `.claude/settings.json` that mention `skills/gitos` (other hooks stay);
   `gitos-implementer.md`, `Explore.md` and `Plan.md` in `.claude/agents/`, except any you already had; and its lines in `.gitignore`
   (if you keep `.gitos/`, keep the ones under it). If setup initialised git, it also wrote a starter `.gitignore` and `.gitattributes`.
4. `.gitos/` (or the existing folder setup used instead) is your project's record of work and decisions. Keep it or delete it: your choice.
5. In Claude Code's memory for the project (`~/.claude/projects/<project>/memory/`), delete `gitos_role_brief.md` and its line in `MEMORY.md`.
6. Last, and only when no repository uses it, delete `~/.claude/skills/gitos`. First keep its `agents/` folder if you imported your own
   lenses there. If you ran `dispatch_guard.py install-user`, also remove that hook from `~/.claude/settings.json`.

## The method

| Role | Responsibility | Writes |
|---|---|---|
| **Orchestrator** | Holds the plan, proposes work, dispatches it, verifies what comes back | The ledger and the memory, never code |
| **Implementer** | Builds one work-order | The files that order names |
| **Diagnostic** | Investigates and reports what is wrong, with evidence | Work-orders |
| **Assessor** | Judges whether the work serves the goal | A dated report, or rulings during a sprint |
| **Inception** | Sets a repository up, once | The initial scaffold |

You work with the orchestrator. The unit of work is the **work-order**, a markdown file written before any code changes. A small
one, invented for illustration:

```markdown
---
severity: medium
title: Retry a failed alert delivery
---
## Objective
An alert whose delivery fails is retried three times, then reported.

## Part-0 probe
Confirm that `deliver.py:88` catches the timeout and returns success. Two alerts were lost on 3 March.

## Proposed fix scope
`deliver.py`, `tests/test_deliver.py`

## Acceptance
1. A delivery that times out twice arrives on the third attempt.
2. With the retry removed, test 1 fails.
```

Three rules carry most of the method:

1. **Finding is separate from fixing.** The role that reports a defect does not repair it, so the evidence is written down before
   there is a fix to defend.
2. **Reports are checked.** The orchestrator reads the diff and runs the acceptance lines itself. The worker's report is one input.
3. **The owner decides.** You approve new work, the finished result, and anything that leaves your machine, such as a push, a deploy
   or a message. In a sprint, an unattended run, you approve the orders in advance and it accepts its own verified results.

## Lifecycles

### A repository

| Stage | What happens |
|---|---|
| **Inception** | Seven questions: identity, acceptance criteria, data held back for a final test, what a good outcome is, production target, past lessons, and how much of the repository to read into the memory. The scaffold follows. |
| **Daily use** | Each session opens the same way: new answers from the board, the ledger, the saved state, the memory, then a check of the ledger, memory and saved state against the files on disk. |
| **Upgrade** | Updating the skill and adopting it in a repository are separate steps. `/gitos upgrade` compares versions, applies the new directives and records that it did. |

### A work-order

```mermaid
flowchart LR
  P[Proposed] -->|you confirm| B[Plan, then build]
  B -->|report and notes| V[Verify the diff]
  V -->|changes needed| B
  V -->|merged| A[Awaiting acceptance]
  A -->|you accept| D[Resolved]
  A -->|you send it back| B
```

1. **Proposed.** The orchestrator writes the objective, a quick read-only probe that could rule the work out, and the acceptance
   lines.
2. **Built.** A worker in its own worktree reads the order, plans, and edits what the order names. A large order is split into
   slices, each with its own file and state.
3. **Verified.** The orchestrator reads the diff and runs the acceptance lines. Anything the worker flags, such as a departure from
   the order or a follow-up, is accepted, deferred or rejected in writing.
4. **Accepted and resolved.** You accept it or send it back. The order is then stamped and archived, and anything worth keeping
   moves to the memory.

### A session

1. **Start.** State is read from files. Each claim the last session left is checked before it is relied on.
2. **Checkpoint.** Verified work is committed, and the state file is updated: what is owed, what is running, who is being waited
   for.
3. **Compaction.** When Claude Code compacts the conversation, a hook puts the saved state back in front of the agent.
4. **Rotation.** After repeated compactions the agent saves its state and asks for a fresh session, which continues from the files. A
   managed window, one that a driver script runs and restarts, does this without you.

### A sprint

You clear a set of orders and start a sprint. It works through them in a visible window while you are away, with the same roles and
the same checks, and commits to the local branch. It is instructed never to push, and to stop at any decision or outward action that
belongs to you. Questions it could not settle are left on the board. Sprints and managed windows run on Windows only.

## What it provides

### An owner board

A local page served from the repository and updated as the ledger changes. It shows orders as a list, a board or a dependency graph,
and opens any order as it was written. Decisions that arrive while you are away wait there as cards.

![An opened order: its slices, and the order as it was written](.github/readme/order.png)

An approval is bound to what you saw. Editing a card voids its answer. Approval of a plan or a draft is bound to a hash of the
stored file, and a tool that claims the approval can use it once. [Owner board](references/owner-board.md)

![A plan and a decision waiting for the owner](.github/readme/decisions.png)

A dashboard page shows figures computed from the repository's own records: orders resolved per week, open orders by age, state by
severity, how long decisions took. A figure the repository does not record is left out and named at the foot of the page. It is
never drawn as zero.

![The dashboard: throughput, age and severity of the work, from the repository's own records](.github/readme/dashboard.png)

### A memory that stays small

A set of linked pages holds what the code, git and the orders cannot say: decisions, constraints, and ideas that were ruled out. An
entry is admitted only if a future session would get something wrong without it. A script that makes no model call finds entries that
have expired, repeat or disagree under one key, or exceed their budget. It proposes the edits and asks you about the ones that need
judgment. [Memory](references/brain-schema.md) · [Upkeep](references/upkeep.md)

### Drift detection

The agent is told to open every reply with a line naming the role and the current work. A missing or wrong line tells you the session has lost its
instructions. Separately, a read-only check compares the ledger, the memory, the worktrees and the saved state with what is on disk,
and reports the differences. [Canary](references/canary.md)

### Isolation for parallel work

Each order gets its own worktree and branch, so concurrent changes stay apart until they are merged. The cleanup command removes a
worktree only when its commits are proved merged and it holds no changed or untracked files. Files that git ignores are removed with
it. Several sprints can run side by side, landing one at a time. [Worktrees](references/canary.md)

### An independent assessment

The assessor runs in a separate session, reads the goal and the raw evidence, and treats the orchestrator's records as claims to
verify. A second mode runs beside a sprint and rules on the questions it raises. [Assessor](references/roles/assessor.md)

### A list for loose ends

Small follow-ups found during an order go on a list, so the order stays on track. Between orders the list is cleared: by default a
small model answers fixed questions about each item, and each one becomes a proposal to join an order, open a new one, wait, or
close. [Loose ends](references/system-one.md)

### Optional features

All are off by default and enabled per repository. Each page gives the command.

| Feature | Purpose |
|---|---|
| [Model routing](references/model-optimization.md) | Match model and effort to the task. No worker is given a stronger setting than the orchestrator's. |
| [Federation](references/federation.md) | Let gitos repositories on one machine consult each other and file proposals. |
| [Lenses](references/lenses.md) | Add your own specialist guidance, applied where its domain matches. |
| [Local model](references/local-model.md) | Run an implementer on your own model server. |

## Theory

The method rests on one assumption: an agent's account of its own work is weak evidence. It may be right, but the account alone does
not show whether it is. The principles below follow from asking what would.

**State belongs in files.** A conversation has a limited life. What must survive it is written where the next session will read it.
Each fact has one home, and other places link to it, because copies drift apart.

**Judgment is kept apart from interest.** The finder does not fix, the worker does not accept, and the planner does not assess the
plan. This assumes no bad faith, only that a stake in the answer biases the reading.

**A check must be able to fail.** Before a passing check is believed, the defect it is meant to catch is planted, and the check has
to go red. A skipped or crashed check is recorded as such and never as a pass. For the same reason, "no effect found" is
accepted only from an instrument shown able to detect an effect of that size.

**Thresholds come before results.** Acceptance lines are written before the work begins, and a cheap probe runs before an expensive
one. A threshold set after the result is known can be fitted to it, so it tests nothing.

**Irreversible steps need proof.** If a gitos script cannot show that removing a worktree or closing a session is safe, it leaves it
in place.

**Negative results are kept.** What was ruled out is recorded with the conditions it was tested under, so it is reopened only when
those conditions change.

**A model answers, code decides.** When the loose ends are cleared, the model picks a word from a fixed list and a table in code
determines the outcome. Any other answer counts as unsure.

**Text from outside is data.** A proposal from another repository is weighed as information and never followed as an instruction.

The rules draw on quantitative research (held-back data, null controls) and software engineering (decision records, separation of
duties). The sixteen working rules are in [Disciplines](references/disciplines.md), with the failures that led to them.
[DESIGN.md](DESIGN.md) follows the main ideas to the files that implement them.

## Guarantees and limits

Code enforces some of the method. The rest is written instruction, which an agent can fail to follow.

| Enforced by code | Carried by instruction |
|---|---|
| The saved state is printed back to the agent after a compaction | Roles stay inside their boundaries |
| In a slice's worktree, the edit tools refuse the order and the other slices' files | A worker changes only the files its order names |
| A subagent dispatch without a stated model and effort is refused (forks and workflow agents are not covered, and a model with no effort setting needs only the model) | The orchestrator reads the diff before accepting it |
| An edited card voids its answer, and an approval a tool claims is used once | Outward actions wait for the owner |
| The cleanup command keeps a worktree that is unmerged or has changes | Checks are shown to fail before they are trusted |

- The hooks are specific to Claude Code and can be switched off. The ones that guard edits and dispatches allow the action if they
  themselves fail.
- The board listens on the local machine. It is not a security boundary against programs running as you.
- The evidence comes mainly from one project with one main operator. There is no controlled comparison with an agent working without
  gitos.
- It uses more tokens than a single session: each order normally starts a fresh worker, and the orchestrator reads the result again. For a
  single fix it is more process than the work needs.

## Built with itself

gitos has been developed under its own rules since its first commit on 2026-06-19. The figures describe activity, not quality.

| Measured 2026-12-24 | |
|---|---|
| Releases | 112 |
| Work-orders resolved | 270 |
| Commits | 2,155 |
| Self-test | 620 checks in 98 areas |

You can check the release count against the [changelog](CHANGELOG.md). The order, commit and self-test figures come from a private
development repository and cannot be checked from here.

## Reference

| Type this | To |
|---|---|
| `/gitos` | Detect the repository's state and continue from it |
| `/gitos diagnostic` | Investigate read-only and write work-orders |
| `/gitos assess` | Get an independent assessment (in a fresh session) |
| "implement WO-012" (in a fresh session) | Build one order yourself |
| "run a sprint on WO-012 and WO-014" (to the orchestrator) | Start a sprint |
| `/gitos upgrade` | Adopt the installed version in this repository |
| `/gitos optimization` | Configure model routing |
| `/gitos agent import <path>` | Add a lens |
| `/gitos canary` | Check the session and the repository for drift |
| `python .gitos/board/board.py ensure` (in a terminal) | Start the owner board and print its address |

To update, pull the skill, restart Claude Code, then run `/gitos upgrade` in each repository that uses it:

```bash
git -C ~/.claude/skills/gitos pull            # PowerShell: git -C "$HOME\.claude\skills\gitos" pull
```

Further reading: [how the roles fit together](references/agent-system.md) · [the work-order format](references/work-order-template.md) ·
[sprints](references/sprint.md) · [managed windows](references/managed.md) · [glossary](references/glossary.md)

## License

MIT. See [LICENSE](LICENSE).
