# When lands are slow or refused often

How a repo fixes slow or often-refused lands with its own code. The engine ships no lander and adds no
setting: `worktree.py land` stays as it is. A repo that hits the wall builds the fix as its own project
order, in its own language, using this page as the design brief. Terms: `references/glossary.md`.

## 1. When to read this

The engine's `worktree.py land` holds the merge lock through the merge, the index regeneration, the canary
and the `sprint-gate.json` gate — the **land gate** — and fast-forwards main only at the end. That is right
for the common case: 11 of 12 surveyed repos have no gate, or one in seconds.

The problem when it bites is the serialized merge queue: every land tests against the latest main, and the
merge lock lets one test run fit at a time, so lands are capped at one per gate run — and a red run takes
the slot and lands nothing.

Why the standard cure fails in a GitOS repo: the home's record files share the branch with code — 59-88% of
commits in active homes were record-only (probe 2026-12-21) — so a result tied to an exact commit or the
whole tree is stale within minutes. Hence the code key (section 4): the candidate tree minus a named list of
the home's record files — and the generated-index conflicts (section 4 (e)).

Read on when lands queue behind each other or are refused more than they land.

## 2. Measure first

The figures that decide whether sections 3 and 4 pay for themselves, each readable from git and the sprint log:

- **The land gate's wall time** — run the declared gate command once on a clean tree and time it, or read it
  from the records you keep of each land.
- **The wait between asking to land and the land gate starting** — the sprint log's records around each land;
  the gap is the merge-lock queue ahead of yours.
- **Refused versus landed, and the land gate's hours spent on refusals** — count the sprint log's land records
  by outcome; the refusals times the land gate's wall time is the hours spent on attempts that did not land.
- **The share of commits on main that touch only the home** — `git log --name-only main`: a commit whose
  every path sits under `<home>/` changes no code; count those commits against the whole.
- **How often a merge conflicts only in generated files** — the past land conflicts and the paths they named.
- **How many refusals were the canary alone** — each refusal's reason in the sprint log.

A land gate of minutes with few refusals: stop here. Sections 3 and 4 are work you do not need.

Measure what you would buy, too. Before a gate moves to more parallel jobs, a RAM disk or a second machine, time
one of its stages both ways and compare the reds as well as the seconds.

## 3. The standard remedies

A checklist a repo ticks, cheapest first:

- Test the merged candidate, not the branch alone.
- Test outside the lock, and merge in seconds under it.
- Fail fast, cheapest checks first.
- Keep results by content, so the same code is never tested twice.
- Run tests in parallel on separate machines.
- Batch several changes into one run — optional, and later; a failed batch is split.

When the tests can run on hosted runners, use a hosted tool and build nothing: GitHub's merge queue,
GitLab's merge trains, Bors, Zuul. A merge queue is the same shape as the engine's land under the merge
lock: lands wait their turn, and each is tested as merged.

The repo-side pattern (section 4) is for a repo that cannot use one — a pinned toolchain, a private wheel on
its own machines.

## 4. The pattern (repo-side)

The fix lives in the repo's own tooling and imports nothing from the engine. Six pieces:

- **(a) Build the candidate without touching a checkout:** `git merge-tree --write-tree main branch` gives the
  candidate tree — no worktree, no lock.
- **(b) Key the gate result on the candidate tree minus the home's record files** — a **code key** — so a
  record-only commit on main does not invalidate a stored **pass record**. Section 5 (i) says which files may
  leave the key; every unlisted name stays in it.
- **(c) Run the land gate with no lock held.** The land gate no longer serialises behind the merge lock; it
  serialises against itself only if it must (section 5 (ii)).
- **(d) Land under a short OS lock:** recompute the code key, `git merge --ff-only` when a pass record is
  stored for it, else the land is refused "needs gate". The lock is held for the merge — seconds, not the
  land gate's minutes.
- **(e) A conflict confined to generated indexes takes main's copy and regenerates after.** Generated files
  are never hand-merged.
- **(f) A branch whose code key equals main's carries no code and lands without a land gate** — record-only
  commits go straight through.

Keep a whole-tree land gate on a cadence run as the backstop: the code key is an optimisation, the cadence
run is the safety net — the same shape as `references/checks.md` section 5.

## 5. Traps

**(i) Never key "the tree without the home."** Tested code and config live there — `<home>/tools/`,
`sprint-gate.json`, the canary itself. Leave out only a **named list** of the home's record files (work-orders,
assessments, RESUME.md, INDEX.md, HANDOFF.md, brain, loose-ends, board/data/, intake...) and keep every unlisted
name in the key: an unlisted file is code until proven otherwise. A test that reads a record file's text is
not covered by such a key; say so in the script and rely on the cadence run.

**(ii) A land gate that assumes it runs alone on the machine cannot run side by side on one machine** — a
fixed port, a named pipe, a shared database, a GPU, fixed temp paths. That is a diagnosis, not only a trap:
capacity then comes from a second machine, or from isolating the tests, not from more parallel jobs on one
machine. Once the land gate leaves the merge lock it must stay one at a time: give it a gate queue of its
own, not the merge lock. The merge lock serialises lands; it was never a machine lease. One gate at a time is
still a queue: the pattern removes wasted and repeated gates, it does not shorten the tests.

**(iii) A canary refusal guards the home's state, not the code.** Decide in the repo, not by default, whether
the canary blocks a code land: the home's state may be stale while the code is fine, and the canary gates at
resolution either way. `worktree.py land` prints, and does not refuse on, a finding the main checkout already has.
It reads that checkout as it stands on disk, uncommitted edits included: a fault there is already the operator's own to
clear, so refusing the branch for it would hold good work back and clear nothing.

**(iv) A fresh worktree has no ignored folders** such as installed dependencies, so the gate command or the lander
installs what it needs. Never link to the main checkout's copy: a removal can delete through a link, and a gate
that writes there changes the operator's own tree.

**(v) A second machine is a second lane, not automatically a faster one.** Its stages may run slower, and some
tests fail only there (absolute paths, a fixture that lands). Write the list of machine-only reds and skips before
you trust a remote verdict, and send it work only when the desk's own part of the gate is longer than the helper's;
otherwise the gate takes longer than on the desk alone. When a `git bundle` carries the commits over, note that it
leaves out a ref whose commit the receiver already has: fetch by pattern, then name the refs by commit id.

**(vi) Speed bought on one machine can turn tests red.** More parallel jobs can break timing tests. A bare RAM
disk breaks code that asks the OS for a canonical path (Rust `canonicalize`, Python `realpath`); a virtual disk
file on the RAM disk works.

## 6. Hand the land over

The engine has the hooks for this and no more:

- `<home>/sprint-gate.json` `land_via: [argv]` names the repo's lander. The sprint's start prompt names it
  and tells the session never to run `worktree.py land` itself, and the orchestrator's resolve step routes
  there when it is declared.
- A `command` that always exits 1, printing one line naming the `land_via` command, so a direct
  `worktree.py land` refuses with a pointer instead of running the old path.

State the cost where you declare it: that refusal comes **after** the lander's merge and index commit on the
sprint branch, so the branch carries that merge even though the land refused. The repo pins its boundary
with its own test (h): a direct land refuses, and the `land_via` command is the only way through. A repo
with no `sprint-gate.json` sees no change — the engine's land is untouched.

**The day of the cut.** Cut over in one commit and delete the old path. A session that still has the old
instruction in its context is corrected by the refusing `command` and a session hook that names the new one.
Restart sprints after the cut and re-read their open orders first: an order written for the old method can edit
the gate itself.

**What the lander calls (WO-256).** A lander that merges and moves main itself still needs what `worktree.py land` does besides
the merge, the gate and the fast-forward; two commands do it with the functions `land` calls, so the lander never re-implements
them. Neither takes the merge lock, writes `merge.lock` or moves main. `--home` names the main checkout's home; the
candidate's is the same path under ROOT.

- `worktree.py settle before --base <main sha> [--home <main home>] [ROOT]`, in the candidate checkout once it has merged `<main sha>`
  or has that merge in progress: keeps the candidate's side of a conflict in a generated file (`INDEX.md`, the brain index and its
  section files), renumbers the loose-end ids both sides minted (the `L<n>` mentions on the candidate's own lines follow; the two
  lists are merged row by row), regenerates `INDEX.md` and, when the wiki changed against `<main sha>`, the brain index, commits (the
  merge commit when one is in progress), and runs `upkeep.py merge-check`. It prints what it wrote. Exit 0 settled; **1 refused**, one
  line naming why (a conflict outside the generated files and the list, a list the row-by-row merge cannot reconcile, a key clash);
  any other code (2) is an error (a tool failed, `<main sha>` is not a commit or not merged).
- `worktree.py settle after --base <sha> [--head <sha>] [--no-commit] [--home <main home>] [ROOT]`, after main has moved:
  `merge-check --record` for `<sha>`..`--head` (default HEAD), the lesson flags committed on ROOT's branch where `land` commits
  them (`--no-commit` leaves the file written for a lander that commits it in its own record commit), and, when ROOT is a sprint
  worktree, that sprint's finished worker worktrees reaped as `land` step 0 does. Exit 0, or 2 for an error.

Neither `land` nor `settle` removes the sprint's own worktree. The driver does at the sprint's end when the branch has landed and
the tree is clean; one it left is listed by `worktree.py sprints` and removed only by name (`references/sprint.md`, *Leftover
sprint worktrees*).

`upkeep.py merge-check`, `ledger_index.py <home>` and `brain_lint.py <brain> --write-index` keep their command lines and exit
codes: a lander may still call them itself, and `settle` only calls them for it.

**Showing where a land stands.** A lander with its own queue and gate records can name a read-only report command, so
that `flow.py status` and `next` show which branch is queued, gating, red or gated, and which land together:
`references/flow-report.md`.

## 7. Worked example

One repo's own lander is the example this page describes: a plain-git, repo-side lander that imports
nothing from the engine — a repo adapts it, the engine never imports or copies it. What it measured over
five days of land attempts, 16 to 20 December 2026 (104 under the lock-held land gate), is one repo's figures,
not engine guarantees:

- 53 of 104 lands refused; 48.6 of 81.2 land-gate hours went to refused attempts.
- Queue wait, ask to land-gate start: median 92 min, p90 330.
- 224 of 241 main commits were record-only (Ledger and the home's record files, median gap 1.4 min), each
  invalidating a whole-tree verdict — the case the code key and pass records exist for.
- Replay of 25 queued requests under the code key: 18 code candidates kept one key across 123 record-only
  commits, 7 carried no code and needed no gate, 0 real conflicts (15 were generated-index only).

What it measured before buying:

- Stop at first red, cheapest checks first: 13 quick stages take 2.6 min, and in the older records 17.5 of 26.3
  red-gate hours came after the first red.
- A second machine was 1.5x slower per stage, and three tests failed only there (section 5 (v)).
- A RAM disk bought 9% on unit tests (1898 s to 1736 s): the processor was the limit.
- Going from 20 to 48 parallel jobs bought 15% more and turned four timing tests red (section 5 (vi)).

What its first day after the cut (21 December 2026) showed:

- Record-only branches landed within four minutes with no gate, and a conflict was told in under a second.
- The second machine made a 39-minute gate slower than the desk alone.
- In the first 40 minutes, four record-only lands went through in seconds while one scoped gate (115 stages,
  about 100 minutes) held the desk and nine sprints waited.

Its record-file list, in the home's own terms: the names directly under the home that stay out of the code
key — work-orders, assessments, RESUME.md, INDEX.md, PARKED.md, HANDOFF.md, brain, loose-ends.md, plans,
board, intake, archive, drain, outbox — and every other name under the home (tools, sprint-gate.json) stays
in the key. That list leaves out all of `board`; where `board/` holds code a test runs, leave out only
`board/data/` (section 5 (i)). Generated index files whose merge conflict takes the base copy and is flagged
"index owed": the home's INDEX.md and the brain's wiki index and its pages.
