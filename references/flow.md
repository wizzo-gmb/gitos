# Flow: where each order stands, and what to do next

`scripts/flow.py` computes, for every order that has entered the pipeline, which **state** it is in, what it waits on and
since when. It works from facts already on disk plus one record, the orchestrator's **read verdict**. It runs no gate and
no land, edits no order and needs no board server. It gives the same output for the same facts.

```
python <SKILL_DIR>/scripts/flow.py status <home> [--json]      # every order, by state
python <SKILL_DIR>/scripts/flow.py next   <home> [--json]      # the act now, and how many orders to start
python <SKILL_DIR>/scripts/flow.py read   <home> WO-NNN[/SN] clean|sent-back --head SHA [--branch NAME]
```

It reads the **main checkout's home**, wherever it is run from, and only `read` writes. A folder with no `work-orders/`
is refused. An order file that cannot be read is listed **unknown** with why, and so are two open files with one number.
The other orders are placed as usual.

## States

The same ten in every repo, in this order. A state is a position worked out from the latest facts, not a rule about moves.

| State | The facts |
|---|---|
| `building` | a live `wo-NNN` / `wo-NNN-sN` branch or worktree |
| `read` (awaiting read) | the worker's notes are filled in the order or slice file, **committed** on that branch, and differ from where it left the main branch |
| `decision` (awaiting decision) | an open board card (`ref`) or an open owner action names the order or slice |
| `ready` | a `clean` read verdict for the branch's head |
| `queued`, `gating`, `red`, `gated` | only from a repo's report (`flow-report.md`). Without one they are **not reported**, never zero |
| `merged` (merged, still open) | on the main branch and not in `resolved/`. On main means `landed:`, a slice `landed` or `implemented`, a merge of its branch, a reported land, or a worker's notes in the order there |
| `done` | in `resolved/`, dated by the commit that put it there. Shown for `done_days` |

- **The unit is the order.** Its slices and branches are parts, and the order sits at its least advanced part. A part's
  position is the first thing that has not happened to it: hand-back, read, decision, gate, merge. So a part still being
  built stays `building` with a card open (the card is listed under what waits on the owner).
- A part that cannot be placed is **unknown**, with why (a slice `in-progress` with no branch).
- A branch with no commit of its own is `building`, however often it was brought up to date. The branch of a `dropped`
  slice is no part.
- A card is **answered** only when an option was chosen: a note alone leaves it with the owner.
- An owner action that is still open (a hold, say) is applied, not carried on.
- With no `main` or `master` branch, HEAD stands in. When the checkout is on an order branch there is no main branch to
  tell, and `flow.py` says so.
- An order that has not started, a parked one and a held one are not in the pipeline. They are counted.
- Some branches land without git seeing a merge (a squash, a pick, a repo's own lander). Such a branch stops being live
  when its slice, the order's `landed:` or a reported land is no older than the branch's last commit.
- **A repo's report** moves a part that is read clean to its gate state. `queued`, `gating` and `red` also move one that
  is still building. `gated` never does: an order's branch with no clean read is not called to land.
  - A hand-back nobody has read, or one sent back, stays where it is.
  - `gate-again` and `conflict` show under `ready`, and so does `no-code` on a branch only the report knows. Such a
    branch (no `wo-` name) has no read to wait for and takes the report's word.
  - A reported branch is matched by the orders the report names, also when the order in its own name is closed.

**Merged, still open** has one kind per order, the first that fits:

- `adjudicate` (notes filled, no `### Adjudication`)
- `proof` (front matter `proof: <what>`)
- `resolve` (the `accept` case, with `accepted:` in the front matter): the orchestrator resolves it
- `accept` (landed, nothing pending, no slice left, not accepted)
- `other` (`pending:`, slices not landed, or no merge on record).

**A hand-back is a commit.** Notes not yet committed on the branch read as a worker still writing. Notes committed before
the hand-back read as handed back.

**Old** marks an order that has been more than a day in a state, or more than 14 days in `merged`. The mark is `old` on
the order and a count per state.

## The read verdict

When you have read a hand-back, record what you found, with the head you read:
`flow.py read <home> WO-NNN clean --head <sha>` (or `sent-back`).

- The verdict holds for that branch at that head: a new commit voids a `clean` one.
- After `sent-back` the part reads `building` until the worker commits notes that differ from those at the head read.
- A verdict recorded through any order the branch carries counts for all of them.
- A verdict whose head is already on the main branch, or no longer in the branch's history, is ignored.
- The record lives in `<home>/flow-state/`, which ignores itself. A later `read` drops it once its order is resolved or
  its branch gone.

## Next

Two answers, side by side.

1. **The acts of the orchestrator**, nearest done first:
   - `resolve` what the owner has accepted and owes nothing
   - `land` what is gated
   - `gate` what is ready
   - `fix` what is red
   - `carry-on` where a decision was answered or an owner action waits (never for a held or parked order)
   - `read` what was handed back
   - `adjudicate` notes.

   Within each, severity then number. The first one is the act now.
   - `land` needs every order the branch carries to be free: none awaiting a decision, held or parked.
   - Branches the report says land together get one `land` act. They get the act only when each is known here, read clean and
     passed at its present head. One already on the main branch counts as done. Otherwise the order's `next` says what
     it waits on.
2. **Start K orders.** K = `workers` minus the parts `building`, `read` or `red`, at least 0.
   - Which orders: open orders not yet started and merged ones with a slice `ready`, together, by severity then number.
   - Never offered:
     - a parked or held order
     - one with `pending:` or `proof:` (its `ready` slices wait too)
     - one whose `depends_on` names an open order
     - a folder order whose every `ready` slice waits on a `depends_on` that has not landed.

Proofs and `other` are counted, not ordered. What waits on the owner (a card to answer, an accept) is listed apart.
`next` orders work and refuses nothing.

## Settings

`<home>/flow.json`, optional: `{"done_days": 5, "workers": 1}`. `workers` is how many workers run at once. `done_days` is
kept within 1 to 3650 and `workers` within 1 to 50. When a value is outside its bounds or cannot be read, `flow.py` says
so and uses the bound or the default.

## Without git, a board or a report

A state with no fact source in the home reads **not reported**:

- the gate states, without a report
- `decision`, without a board
- `building`, `read`, `ready` and `done`, without git.

`--json` carries `reported: false` and null counts.
