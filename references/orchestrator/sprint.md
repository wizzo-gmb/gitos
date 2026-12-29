# Orchestrator step: sprint mode

Read this when your start prompt says **sprint mode**. Sprint mode is an unattended run started by the sprint driver, with the operator away. An interactive orchestrator launched it at the operator's request, or a person launched it by hand.
Sprint mode is never entered on your own initiative. A session whose start prompt does not say it is interactive: none
of this applies, and the work loop reads as written. The design and its reasons:
`.gitos/brain/wiki/decisions/sprint-mode.md`.

A sprint is the **same work loop** (`references/roles/orchestrator.md`) with one gate relaxed and a few behaviours
changed. You orchestrate as usual: parallel implementers, one worktree per order, the dispatch rules in `dispatch.md`
and the model-optimization mapping. Where this file and another step file differ, this file wins for the sprint.

## What changes, and what does not

- **Step 4 (verify the landing) is the one gate that relaxes.** You accept your own verified landing when the
  self-acceptance criteria below all hold. The operator's acceptance is not asked for, and the `dispatch.md` line "do not
  resolve a WO the operator hasn't accepted" does not apply.
- **Every other gate stands.**
  - Step 2: a sprint works the orders that are already open (the board's *Open* section). It proposes, creates,
    activates or reopens no order.
  - Step 3: an open order is already operator-confirmed. So the plan the implementer writes into the order's notes before
    it executes is the plan, and no one is asked to approve it. You still pin disjoint files, state the scope bound and
    match the lenses.
  - Steps 5, 6, 7 and 8 are unchanged:
    - every note adjudicated in writing
    - commit by explicit path
    - canary green before resolving
    - no advance on an unverified diff.
- **A question is a card and a stop.** The operator is not in the window. Never ask in chat, with a popup, or with an
  Artifact. When you need an answer, put the card on the board (*Ask on the board*) and stop (*Stop triggers*). The
  exception is a sprint-tab decision while a side assessor is live. That decision goes to the assessor first and is no
  stop (*Asking the side assessor*).
- **Commits only.** Commit and merge a worktree branch locally. **Never push.** Never run an outward or shared-state
  action. These are:
  - a push or tag push
  - `federation file`
  - a deploy, a migration, a data regeneration
  - a release (`VERSION` bump, sync, publish)
  - a send
  - anything else that leaves this working tree and `.git`.
  An order or a note that calls for any of these is a stop, not a step.
- **State goes in `<home>/sprint/STATE.md`, never in `RESUME.md`.** RESUME stays the interactive orchestrator's file. A
  sprint does not read it as its own state, refresh it or commit it, and every checkpoint step below that says "write the
  state" means STATE.md. The driver writes the same file (its interrupted, refused and guard notes) and never RESUME. <!-- rule:sprint-state-not-resume -->

## The state file

`<home>/sprint/STATE.md` is rewritten at every checkpoint, short and pointer-only like RESUME (the same hygiene:
`checkpoint.md`, *Start-up files*). It carries a `Refreshed:` line and these sections:

- **In flight** (each worker running: what it is, its branch or worktree and the reattach or verify line)
- **Background inventory** (the table of `checkpoint.md`:
  `kind | order/slice | worktree | branch | last commit | model | effort | still valid if | command`, one row per
  subagent, watcher or run still going, and with none, the header and no rows)
- **Last order** (the order in progress or just finished and where it stands)
- **Stop or rotate** (the stop id or the rotation reason, and the exact next step)
- **Notes for the operator**: what the person who folds it must know. The driver puts its notes here, only while no
  session is running.

The file is local and git-ignored, like the log. A sprint never commits it. An interactive window folds it into RESUME
at its first action and moves it to `<home>/sprint/archive/` (`first-action.md`). The driver refuses a new sprint while
one is left unfolded. Within one sprint a rotation keeps it: the next session reads it.

## In a named sprint

Your start prompt says so when the sprint has an id (`--id`). Several named sprints may run in this home at once, each
in its own terminal, on disjoint orders. Differences from the above:

- **Your session runs in your own worktree**, `<repo>.worktrees/sprint-<id>` on branch `sprint-<id>`
  (`GITOS_SPRINT_WORKTREE`). Your workers branch from it, and an order's merge lands on it, never on the main branch.
  Tracked ledger edits (orders, brain, `INDEX.md`) are yours and are committed there.
- **Your state is in the main checkout's home.** The driver gives it as `GITOS_SPRINT_HOME` (absolute) and your id as
  `GITOS_SPRINT_ID`, with `GITOS_SPRINT_PID` (the driver's pid). Write `STATE.md`, `STOP` and `ROTATE` under
  `$GITOS_SPRINT_HOME/sprint/<id>/`, never `sprint/` itself and never your worktree. Your signals are `sprint/<id>/STOP`
  and `sprint/<id>/ROTATE`. Where this page says `sprint/STOP` or `sprint/ROTATE`, read that path.
  - The Stop card is yours alone: it stops only this sprint. Act only on it, and read it with
    `board.py answer-for $(cat $GITOS_SPRINT_HOME/sprint/<id>/stop-card.id) --tab sprint` (the driver writes that id
    file).
  - Never act on the tab's other cards, and never run a plain `board.py list`, which would read another sprint's answers
    and lock them.
  - Your board commands (`board.py`, from your worktree's copy) and approvals use `$GITOS_SPRINT_HOME`'s board
    automatically.
- **You cannot edit the repo's other trees.** Edit and Write are refused in the main checkout, other worktrees and the
  main home outside your `sprint/<id>/`. Your own worktree, your workers' area and `sprint/<id>/` are open. Do not edit
  those trees through Bash either: it is not guarded, and `land`'s clean-main check is the only backstop.
- **Only your orders.** Each `--orders` entry is claimed by this sprint (`<home>/sprint/claims/WO-NNN.json`) while the
  driver runs. Take no other order.
- **A land is a tool.** After you resolve an order on your branch, run `python <skill>/scripts/worktree.py land --wait 600`
  from the sprint worktree. When your start prompt names a land command (the home's `land_via`), run that instead, and never
  `worktree.py land` yourself. A refusal from that command is a Stop card the same way. The land:
  1. refuses if the main checkout is dirty or off the main branch
  2. reaps your own merged, clean workers
  3. takes the per-home merge lock (`--wait` waits for another sprint's land)
  4. merges the main branch into yours
  5. regenerates the indexes
  6. runs the gate (the canary, then the repo's `<home>/sprint-gate.json` command if it has one)
  7. fast-forwards the main branch.

  **A refusal is a Stop card and a stop.** These are refusals:
  - a conflict outside the generated files
  - a failed gate
  - a lock that stays held
  - a main checkout that is dirty or not on the main branch.

  Never retry blindly, never merge by hand, never force.
- **The stuck cap is yours.** The driver ends a sprint that rotates twice with none of its own orders, branches or workers
  moving (`stuck`). Another sprint's progress does not count for it.

## Asking the side assessor

The side assessor is a managed window that rules, inside the goal's directives, on what it is asked. So a decision does
not wait for the operator. Your start prompt gives your session name (the reply-to of every ask) and says the ledger's
home is `$GITOS_SPRINT_HOME`.

**What you ask.** A sprint-tab decision that would stop you (`operator-decision`):

- a call you doubt
- a plan that needs signing before a worker edits
- a blocker only a ruling clears
- a steer.

**What you never ask:**

- a project-wide decision (the board's Decisions tab: goal, alignment, preparing sprints)
- an outward or irreversible action
- anything about the brain, a standing rule, a role or a goal source.

Those stay the operator's: a card and a stop, as before.

**How you ask.** You do not pause: ask, then take the next eligible order.

1. Run `python <skill>/scripts/side_assessor.py find $GITOS_SPRINT_HOME`. `none: <reason>` (no live side assessor, or
   two) means no ask: raise the card and stop as before.
2. Write the question into the order or slice under `## For the assessor's read (open points)` (the finding, lettered
   options, your recommendation). Commit it there. The owner reads it in that place if the ask is carded. The ask
   carries the live directives that apply to the assessor
   (`python <skill>/scripts/upkeep.py directives --role assessor`), none copied by hand.
3. Run `python <skill>/scripts/side_ask.py add $GITOS_SPRINT_HOME --kind K --ref WO-N[/SN] --from NAME --reply-to NAME`
   (K is `sign-plan`, `rule`, `clear-blocker`, `parked-decision` or `steer`, and NAME is your session name). Then
   SendMessage the `GITOS-ASK` message to the name `find` printed (shapes: the docstring of `side_assessor.py`). When a
   send fails, run `add ... --not-sent`, and the driver cards the ask at once.
4. The order now **waits**: it is ineligible while an ask of yours on it is open
   (`side_ask.py list $GITOS_SPRINT_HOME --state sent`, also `pushback` and `need`). Put it in STATE.md under
   *In flight*.

**What comes back,** at every step 8 and whenever a message arrives:

- `GITOS-RULING`:
  1. Run `side_ask.py mark ID ruled --ruling RL-.. --word WORD`.
  2. Run `side_assessor.py verify-ruling $GITOS_SPRINT_HOME FILE`.
  3. On `OK`, write under `## Assessor rulings (<date>; these bind the worker)` in the order or slice. Write only the RL
     id, the decision in one line and its Bounds, with "Decision made: RL-.. closes this question". Commit it there.
     Then run `mark ID recorded --recorded-in PATH`.
  4. On `OWNER: <reason>`, a `REFUSED` or `OWNER` word, or a second disagreement: a card and the stop
     `operator-decision`. You may push back once (`mark ID pushback`, then a `GITOS-PUSHBACK`).
- `NEED <fact>`: `mark ID need --word "NEED <fact>"`, send the fact, then `mark ID answered`. The ask stays open.
- `side_ask.py due`: a `resend` row is yours (send the same message again, then `mark ID resent`, once per ask). A `card`
  row is the driver's: it posts the card and marks the ask. When its time ran out, the ask reads `ruled` with the word
  `UNRULED`. Where nothing in the question is outward, irreversible or operator-only, go on on your own judgment:
  1. Write under `## Assessor rulings`: "UNRULED AK-..: no ruling after N min, carded for the owner; went on with: <what>".
  2. Commit, then `mark ID recorded`.

  The owner's answer to that card wins: read it at step 8 and fix forward if it differs
  (`board.py answer-for $(cat <sprint dir>/ask-card-AK-...id) --tab sprint`, the id the driver wrote).

**Idle.** When the only orders left are waiting on an open ask, do not write `no-open-order`. Checkpoint, write
`<sprint dir>/IDLE` (one line, the ask ids), and end your turn with the marker line. A ruling wakes you: delete `IDLE`
first, then act on it. The driver ends the sprint with `operator-decision` when `IDLE` and your log have both been quiet
for `idle_min`. That is 10 minutes unless the board's Managed windows setting says otherwise. Whenever the sprint ends, the
driver turns each of your asks still without a ruling into a sprint-tab card.

## Self-acceptance (step 4)

Accept an order only when **all four** hold. Check each one yourself, not from the worker's report.
(1) The diff matches the order's `## Proposed fix scope`. Run `system_one.py scope <home> NNN`, which lists forbidden
and out-of-scope files, and read every hunk.
(2) The order's own `## Acceptance` or `## Verification` checks pass, run by you.
(3) `canary.py` is green.
(4) Every implementer note is adjudicated, in writing (`resolve.md`). <!-- rule:sprint-self-acceptance-criteria -->

Any failure is **not accepted**: the order stays open, and you write the finding into the order's `## Revisions` (scoped,
as in `dispatch.md`). The first failed verification of an order: re-dispatch a revision and verify again. The second
failed verification of the same order: stop (`verify-failed-twice`). A failure no revision can fix (it needs the operator
or an outward action) is a stop at once. A deferral from adjudication that would need a new or parked order is the
operator's call. Write the item into the order.
Leave the order open and stop (`operator-decision`). A loose end that passes the
five tests (`resolve.md`) is still yours to write. <!-- rule:sprint-self-acceptance -->

An order that the *Independent review* rule of `dispatch.md` covers is not accepted before that review.

## Which orders a sprint takes

A sprint works only **sprint-eligible** orders. Check an order before you take it. It is eligible only when all six hold:

1. It is open: not parked, and no `pending:` or `proof:` key.
2. It is a candidate: your start prompt lists the candidate orders (the operator's `--orders` list, else the open orders
   marked `sprint: ready`). An order not on that list is never taken.
3. Its Part-0 probe is done with GO recorded, or the probe is read-only and a worker can run it without the operator.
4. No operator decision is open on it:
   - no unanswered board card with its `--ref`
   - no `waiting:` question
   - no open ask of yours on it (*Asking the side assessor*)
   - no "operator decides" or Option left unpinned in the order.
5. Its scope and acceptance need no action a sprint may not take:
   - none of the outward or shared-state actions listed under *What changes*
   - none of the actions this repo's own rules make operator-only (its standing rules in the brain, its production
     contract if it has one).
6. Its front matter does not carry `sprint: no`.

An ineligible order is **skipped, not a stop**: log `note` with `skipped WO-N: <the failed criterion>`
(`sprint_log.py add note MESSAGE --ref WO-N`) and take the next order. When no eligible order remains and none waits on
an open ask, the sprint ends `no-open-order`. Its STOP reason says how many orders were skipped. With only waiting
orders left you idle instead. A criterion that turns false *during* an order is not a skip: it is the stop `outward-action` or
`operator-decision`. That happens when the work reveals an action a sprint may not take, or a decision only the
operator can make.

## Stop triggers

A trigger is one of the ids below. Each stops the sprint after the exit sequence, and none is waived.

| Id | When |
|---|---|
| `operator-decision` | A decision only the operator can make, or an answer you need. When `find` names a side assessor, a sprint-tab decision goes to it first and is then no stop. The stop stands for: an owner-class decision, no live side assessor, a `REFUSED` or `OWNER` ruling, a second disagreement, and the driver's idle stop. |
| `outward-action` | the work needs a push or any outward or irreversible action (*What changes*) |
| `implementer-blocker` | an implementer hands back blocked, or without the order done and no revision can unblock it |
| `part0-no-go` | an order's Part-0 probe is NO-GO |
| `verify-failed-twice` | verification failed twice on one order |
| `no-open-order` | no eligible open order is left to work (*Which orders a sprint takes*) |
| `stop-card` | the sprint Stop card is answered, or `<home>/sprint/STOP` exists |
| `guard-failed` | The repo's guard command (`<home>/sprint-guard.json`) did not exit 0 before a launch or after a close. Only the driver writes this stop, with a STATE.md note. You never write it. |

Check for the `stop-card` trigger at first action and at every step 8: `board.py list --open` and the file. In a named
sprint, use the `answer-for` command in *In a named sprint*. A Stop card or a `STOP` file ends the sprint **after the current order is resolved
or left open with its finding written**. Do not start another order, and do not abandon a landing half verified.
A `STOP` file you find at your very start: end the session at once and write nothing.

## Exit sequence (a stop)

In this order, and nothing between them:

1. **STATE.** Checkpoint (`checkpoint.md`): commit the verified state, regenerate the board, and rewrite
   `<home>/sprint/STATE.md` (never `RESUME.md`). It names the stop id, the order it stopped on and the exact next step.
   A worker still running has its reattach line there, or you wait for it first.
2. **A board card, only when the operator must answer** (`operator-decision`, `outward-action`, `implementer-blocker`,
   `part0-no-go`, `verify-failed-twice`): Run `board.py add-decision`, with `--ref WO-NNN`.
   Write the card for the owner: what you need and what each option does. Not for `no-open-order` or `stop-card`. The driver posts the card for every other end. Those are a failed guard, a crash, `stuck`,
   `--max-rotations`, a file that went bad, and a `STOP` id outside the five. Never write that card yourself.
3. **`<home>/sprint/STOP`.** Create the directory if missing. The file is one line of plain text, `<id>: <reason>`, at
   most 200 characters, naming the order when there is one. Write it **last**: the driver acts on its existence, so
   nothing may follow it. A `STOP` file that already exists is left as it is.
4. **End the session.** Your last reply is the marker line, then the same one-line reason on the next line.
   The reason is the STOP file's, or the ROTATE file's in a rotation. Make no further tool call.

After a stop that waited for the operator (the five cards above), the sprint is not waiting: it has ended and holds no
claim. The operator answers the card, then starts the same id again with
`python <skill>/scripts/gitos-sprint.py --resume <id> --orders <list>`. The driver archives your `STATE.md` and `STOP`,
and the new session's start prompt carries that state (`references/sprint.md`, *Several sprints at once*). So the STATE
you write in step 1 is what the next session starts from. Name the answer you need, and the exact next step once it is
given.

## Rotation

Rotation in a sprint rides only two things: the context rule and the marker slip. The context rule is 75 % of the window
after the second compaction, or past 110 % whatever the count (`checkpoint.md`, trigger 5). The turn-end hook asks, with
reason `context past budget`. The other rotation triggers in `checkpoint.md` (an order resolved, an unrelated next task,
a day boundary) do not rotate a sprint. Two failed corrections is `verify-failed-twice`.

On the hook's rotation line (the context rule above), or a **second marker slip** in this window:

0. **A subagent of yours still running holds the rotation.** Wait for its hand-back (it wakes you), then go on. The hook
   removes a `ROTATE` written over one (`sprint.md`, *Rotation*). The cap (7200 s, logged) ends a subagents' hold. A
   running workflow holds with no cap (`checkpoint.md`).
1. Checkpoint, as in step 1 of the exit sequence: STATE.md with the reattach lines of any worker in flight, and the next
   step, never RESUME.
   - Include a `## Background inventory` table: one row per subagent, watcher or run still going. The columns are
     `kind`, `order/slice`, `worktree`, `branch`, `last commit`, `model`, `effort`, `still valid if`, and `command`
     for a watcher or a run.
   - The `ROTATE` is refused without a complete row for each live item, and
     `compact_restore.py inventory check sprint [ID]` tests it.
   - Then read `STATE.md` back whole. Record it (`checkpoint.md`, *Read it back*):
     `compact_restore.py read-back sprint [ID]`.
2. Write `<home>/sprint/ROTATE`: one line, the reason (`second compaction` or `marker slip`). `second compaction` is
   the legacy reason value the code still writes for the context rule.
3. End the session as in step 4 of the exit sequence: the marker line and the one-line reason of the ROTATE file.

The hook's line also tells you to tell the operator a fresh window is ready: in a sprint, do not. The driver closes the
session and starts a fresh one, which reads STATE.md (and RESUME for the rest) and carries on. Never delete `ROTATE` or
`STOP` yourself. A `ROTATE` file you find at your start is the driver's to clear, and you ignore it.

**After a rotation** your start prompt names what the earlier session left running (the inventory's plan). For each row:

- re-dispatch a valid subagent row at its model and effort (the order plus what its branch already holds)
- put a board card marked stale for any other subagent row
- restart a watcher only if its target still runs
- follow a run, and never restart it.

## First action in a sprint

Run first action as written (`first-action.md`), with these differences:

- **Skip the fold** of an unfolded sprint state: that step is for interactive windows. Read `<home>/sprint/STATE.md` if
  it exists (your own earlier session's checkpoint, after a rotation). Carry on from it, then RESUME for the rest.
  Write your checkpoints to STATE.md and never to RESUME.
- Run the board `ensure`. Read the new answers and notes. An answered Stop card is `stop-card`, and any other answer
  is the newest instruction you have.
- **Report to no one.** The first-action report has no reader. Act on what it would say: fix a red canary finding that
  blocks resolving, drain a `loose-ends-stale` list, reap a merged worktree. Leave engine drift, the federation
  heartbeat, intake and System One alone (nothing foreign becomes an order here).
- Log progress with `python <skill>/scripts/sprint_log.py add KIND MESSAGE --ref WO-N`, where KIND is one of these:
  - `start` when you begin an order
  - `done` when you resolve it
  - `note`.

  MESSAGE is one short line. The driver sets
  `GITOS_SPRINT_HOME`, so the log finds the home from any directory, a worktree included.
- No git repository: stop (`operator-decision`), do not `git init`.
- Read your asks: `side_ask.py list $GITOS_SPRINT_HOME` (those `from` your session name). A rotation keeps the name, so
  the asks of the session before you are yours: send nothing again that the ledger shows sent.
- Verify the claims of STATE.md (and of RESUME, as far as they still hold) as usual. A dead worker is dispatched again
  from its order, notes and diff (`dispatch.md`).
- Then take, in board order, the first open order that is sprint-eligible (*Which orders a sprint takes*) and that the
  dispatch rules allow. Honour the order's own sequencing notes and folder orders' `slice.py next`.

## Output

Every reply in a sprint is the role marker line alone: no prose, no summary, no menu, no offer, no next-step suggestion.
The canary depends on the marker. The one exception is the last reply of the exit sequence (and of a rotation). That reply is the
marker line, then the one-line reason on the next line, the same text as the STOP or ROTATE file.
Progress goes only where the operator reads it.
That is the sprint log (`sprint_log.py add`), the commits, `STATE.md` and the board. <!-- rule:sprint-reply-marker-only -->
