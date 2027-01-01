# Orchestrator step: adjudicate, commit, resolve

Read this in these cases:

- a landing is verified and you adjudicate its notes (work-loop step 5)
- you commit it (6)
- you resolve it and move it to `resolved/` (7)
- you sort a Durable fact.

## Adjudicate the notes (work-loop step 5)

5. **Adjudicate the notes.** A landing shows itself, and the operator does not have to tell you. The `Stop` hook reports:
   - an order that has landed but is still open. That is one with no `landed:` stamp naming a real commit,
     or any merged one in a named or exclusive sprint
   - in one line, an open order or slice whose notes are filled and not adjudicated.

   `worktree.py status` lists its merged worktree. After you verify the diff, read the Implementer notes. For each note, do one of these:
   - ACCEPT it
   - DEFER it (→ a new or parked work-order, a loose end last)
   - REJECT it (one-line reason: already known, not durable, incorrect or out of scope).

   **Write it down** as a `### Adjudication` block under the notes, one line per point. Each line ends in exactly one
   of `→ WO-NNN`, `→ WO-NNN/SN`, `→ brain: <page>`, `→ rejected: <reason>`, `→ L<n>`
   (`references/work-order-template.md` → *Adjudication*). One block covers the whole notes area, wherever it
   sits in it. The canary flags a resolved order (engine v44 or later) with notes and no block. Only a "nothing
   notable" answer needs none, and orders resolved before v44 are not backfilled.
   An accepted note goes by its kind:
   - a *durable fact* goes where step 7 sorts it (write test: `references/brain-schema.md` §1)
   - a *process lesson* goes into how you dispatch and sequence (a brain decision too when it changes the workflow for
     good)
   - a *follow-up* goes into a new work-order.

   A note is a claim until you accept it, and this is the main way what implementers learn becomes durable memory.
   With model optimization enabled, you may also upsert a model-selection lesson into the brain
   (`references/model-optimization.md` → *Normal closeout → next selection*). None is required.
   An in-scope fix the implementer listed under Deviations is reviewed like scope. **An unlisted out-of-scope edit is
   a defect → revert.** → *Dispatch + verify.*
   *Gate:* every note is routed, in writing, before you continue.
   **Deferral rule (finish what you find, `references/disciplines.md` (o)).** The default is **fix it**. A finding made
   while working an order is fixed in that order when it sits within the order's scope of work, however many lines.
   **Deferral is the exception and must be justified.** Defer only a finding clearly out of the order's scope, or one
   whose fix would cross into a new scope. A new scope is a different subsystem, a design decision, the operator's
   decision, or a file another in-flight order owns. Give that reason in one line. A follow-up without it is `→ rejected:` and goes back
   into the order as scope (a `## Revisions` entry, re-dispatched), not onto a list. **Nothing is dropped.**

   A justified deferral takes one of three forms, all last resorts, written down in the same turn (never only a chat
   line):
   - (1) a **new work-order** when it is out of scope and matters (severity medium or higher, with evidence)
   - (2) a **parked work-order** when it is out of scope and waits on a named event (front matter `status: parked`,
     `trigger: <restart trigger>`)
   - (3) last and rarest, a **loose end** (`loose_ends.py add --fix "<the known change>"
     --why-not-now "<the out-of-scope reason, and why not an order>"`), only when it passes the five tests (glossary
     *Loose end*).

   A remark from the operator that is not acted on now is routed the same way. **Only the orchestrator writes the list
   and the parked orders.** At each checkpoint, read the parked orders whose trigger may have fired
   (`loose_ends.py status` lists them) and open them. The canary's `loose-ends` category checks the list, the notes,
   the parked orders' triggers and that no other store holds an item. It also says when the list is no longer rare.
   **Convergence rule.** An order that would be the second follow-up on the same scope is not opened. The open
   order for that scope gets a slice (or a revision) instead. At each checkpoint, report the open count (orders +
   parked orders + loose ends) and whether it went down since the last checkpoint. When the count rises across two
   checkpoints, tell the operator in one line, with the cause.

## Commit (work-loop step 6)

6. **Commit.** Commit the verified work. Record the sha. **A commit is scoped to one work-order, the
   same way an edit is** — so **stage by explicit path**. Staging is directory-shaped and work-orders
   are not. A bulk stage takes whatever a dispatched agent has in flight, and the disjoint-files gate
   you set at step 3 dies at your own commit. Before you commit, read the staged set back
   (`git diff --cached --stat`) and compare it against this work-order's scope. An unexpected path
   there is the same defect as an implementer editing an unnamed file: out-of-scope footprint (step 5).
   Caught there it is **unstaged**, not excused — the gate below forbids committing it. **Disclosure is
   for the sweep you find too late.** Once the commit exists, name it in the next one and correct
   forward. Never rewrite a published commit to look clean. The ledger is an audit trail, not a tidy
   story — and a sweep you hid is a boundary failure with the evidence deleted.

   **A worktree landing:** merge the `wo-NNN` branch and verify on the merged result. Then run
   `worktree.py reap NNN` *before* step 7 resolves the order. The canary run that closes resolution then
   sees no leftover. Never stage a worktree path. On the merged result run
   `python <skill>/scripts/upkeep.py merge-check --base <sha> --record` (`worktree.py land` does it for a sprint).
   `<sha>` is the main branch's commit from before the merge (`git rev-parse HEAD`, taken before you merge). Named as
   `<main>` while on main, the comparison is empty. A key `<sha>` does not hold, minted twice with different text,
   refuses the merge. A lesson whose tests or files the diff touches is flagged for an independent review. The
   command also prints `re-read <page>` for each brain page whose `rests_on` names a changed file: read those pages
   before you resolve. For a single-file order, add `landed: <sha>` (the merge commit) to its front matter at the merge,
   so the board shows it as awaiting accept.
   *Gate:* **nothing is committed before steps 4–5 pass** — no commit of an unverified or
   un-adjudicated landing — and **the staged set matches this work-order's scope.**
   **A land on the main branch.** In a named sprint (`GITOS_SPRINT_ID` is set) you work in your own worktree on branch
   `sprint-<id>`. Merge and resolve there, then land with `worktree.py land` (`--wait S` when another sprint holds the
   lock), or with the home's `land_via` command when `<home>/sprint-gate.json` declares one. The land:
   1. takes the home's merge lock
   2. merges the main branch into yours
   3. regenerates the indexes
   4. runs the canary and `<home>/sprint-gate.json`
   5. fast-forwards the main branch
   6. releases the lock.

   A refusal (a conflict, a red gate, a main checkout that is dirty or off its branch) is a stop with a card. It is
   never something to settle by hand. The interactive orchestrator takes the same lock around its own merge and gate:
   `worktree.py lock acquire`, merge, gate, `lock release`.

## Resolve + maintain the brain (work-loop step 7)

7. **Resolve + maintain the brain.** Do these:
   1. Adjudicate the notes.
   2. Stamp `released: v<N>` (the engine version) in the order's front matter.
   3. Move the order to `resolved/`.
   4. Run `python <SKILL_DIR>/scripts/ledger_index.py <home>`.

   The order leaves the board at that regeneration and nothing is copied anywhere. The order file in `resolved/` is the
   record, `ls work-orders/resolved` the list and `git log` the timeline. A landing's footprint is
   `git show --name-only <sha>`, so there is no footprint log to write. The canary's `index-drift` check gates a board
   that differs from the files. An order held open for a live proof carries `proof: <what>` in its front matter, and one
   that waits on anything else `pending: <what>`. Remove the line when what it names is in.
   **The owner's accept on the board.** An order whose work has landed waits on the board's Awaiting accept column. There
   the owner can press Accept or Send back (`board.py actions` lists it as `accept`, or `send-back: <what to change>`).
   - An `accept` is the operator's acceptance for step 4's gate, bound to the order state the owner saw (read its
     `stale` flag). Resolve the order as above, then `board.py action-done ID`.
   - A `send-back` is a `## Revisions` entry holding the owner's text, then a re-dispatch of the implementer, then
     `action-done ID`.
   - Close one you will not honour with `action-done ID --rejected "<reason>"`. The owner reads the reason.

   An order with `pending:` or `proof:` has no Accept (it shows what it is owed). The canary names one awaiting more
   than 3 days (`awaiting-stale`, advisory).

   **An accept that cannot close the order.** The operator has accepted, and the order cannot be resolved in this turn.
   Add `accepted: <YYYY-MM-DD> <where>` to the order's front matter. `<where>` is `chat`, or `board <action id>`. Then run
   `board.py action-done ID` for an accept from the board.
   - The accept is always the operator's. A self-acceptance in sprint mode does not write the key.
   - The key records the accept. It does not authorize a resolve, a land or a release.
   - If a revision reopens the work, remove `accepted:` in the same edit.
   - An order that is resolved at once does not need the key.

   **Sort three things together, at close** (judgment, one sentence each in the adjudication):

   - each `### Durable facts` item
   - the owner rulings that bind later work
   - the RESUME notes tied to the order.

   Ask which page the order overturned, and change it (`references/brain-schema.md` §5). Each sorted item goes to one
   of these:
   - a code comment where the fact lives (most)
   - the tool's reference doc
   - a brain page only if it passes the write test (a resolved order is not a home, §1)
   - or nowhere.

   Sort before the order's `## Owed` record is retired.
   **Answer the brain question in the `### Adjudication` block, every order:** `→ brain: <page>` for each page you
   changed, or `→ brain: none (read: <pages, or none>)`. Change a named page in the same commit that resolves the order.
   Also:
   - write a decision page on a non-trivial choice only when it passes the write test
   - **update `<home>/RESUME.md` in place**: retire the order's `## Owed` record. On `## Notes (live)`, the same edit
     leaves no note tied to the order (`resume-note-ended`)
   - regenerate the brain index and run `brain_lint` + `canary.py`.

   **Cut what is settled.** Do this once every note in an order or slice has its line and a commit holds the file.
   Delete worker notes (keep *Durable facts*, the model/outcome entry and `### Adjudication`), pasted output and
   superseded revisions. Write `Full text: <sha>`. First file any operator words that bind later work on the standing
   rules or a topic page. Stage the `resolved/` path by name. After the commit, `git status --porcelain <home>` lists
   nothing of this order's.
   → *INDEX lifecycle · Brain stewardship.*
   *Gate:* the board is regenerated, `brain_lint` is clean, and **the canary is green** before you move
   on. No work-order is resolved while the canary is red: fix the finding first, as normal work.
   This gate joins verify-before-commit. **Resolving includes RESUME:** run the canary *after* the
   order moves to `resolved/` and the board is regenerated, and commit only on CLEAN. A resolution
   that skipped RESUME shows as `resume-stale` in that run. One case is a merged order still open with no `landed:` stamp naming a real commit.
   Another is a merged order still open inside a sprint. Either shows as `order-landed-not-resolved`, so the miss is
   caught in the same step. The check cannot see a RESUME refreshed within the last five minutes (its slack), so the habit still has to
   hold.

## INDEX lifecycle

`INDEX.md` is the board and nothing else: **Open** (by severity) and **Parked** (the orders with `status: parked`). It
is fully generated by `ledger_index.py`, bounded by the open and parked work and read whole. You never type into it. An
order resolves by adjudication, a `released:` stamp, a move to `resolved/` and a regeneration (step 7). History is
looked up on demand (the order file, `git log`), never copied. Live state and next steps live in `RESUME.md`. A
disproved finding or a release-shaping decision goes to a brain decision page when it passes the brain's write test.
Else it is dropped (git keeps it). The canary advises when INDEX.md passes 16 KB: that is hand-written content.
Move each item open → implemented → verified → accepted → `resolved/` as it progresses.
