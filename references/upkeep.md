# The memory keeper (`scripts/upkeep.py`)

Every store a role reads at start (RESUME, a sprint's `STATE.md`, the assessor's resume file, the brain's rules pages, the handoff, the repo
`CLAUDE.md`, and, read only, a harness's project memory and the global `CLAUDE.md`) only grows unless something retires what lands in it. The
structural checks (links, index, restated orders) never ask whether an entry is still true, still needed, held twice or contradicted. The keeper
does, **deterministically** (no model call, no network): the tool *suggests*, the orchestrator reviews, the owner sees only what is not mechanical, on cards.
The words (*memory kinds*, the five *operations*, *entrenchment tier*, *protected class*) are the glossary's; this page is the procedure, once.

## The entry

One line, in any working or semantic store:

`- [<key>] <text> · tier: directive|standing|cardinal · scope: global|role|sprint:<id>|order:<WO>|resource:<name> · applies: <roles|all> ·
end: <date|WO-N resolved|sprint <id> ends|L<n> closed> · set: <date>, <who> · why: <short> · origin: <pointer>`

Optional: `review: <date>` (standing), `by: owner "<quote>"` or `class: <protected id>` (a cardinal entry needs one), `reaffirmed: <date>`,
`enforced-by: <pointer>` (compiled), `superseded-by: <key|date>`. A directive needs an end; the four end kinds are the only ones (anything else
is replaced by the maximum age). **One home per key**: a rule is held once, anywhere else it is a pointer. Two live entries on one key resolve by
entrenchment (cardinal, then the narrower scope resource > order > sprint > role > global, then standing over directive, then the newer `set`);
the loser is marked `superseded-by`, never deleted, and its line leaves at the next apply. A narrower directive is an *overlay*: the broader
standing entry is not superseded and applies again when the directive ends. A protected entry is never retired or superseded without the
owner's answer.

## Commands

| Command | What it does |
|---|---|
| `check [--role R] [--json]` | Read only. Reports **expired**, **duplicate**, **conflict**, **misplaced** (a rule in a working store, a log carried past its window, a standing entry that reads temporary), **unkeyed**, **over-budget**, **growth**, **external** (a harness memory file or the global `CLAUDE.md`: report only) and **malformed**. Exit 1 when anything is found. |
| `add` | Writes one entry: refuses a missing end on a directive, a cardinal with no `by:`/`class:`, a key that exists, and a near key unless `--new-key`; advises when the text reads temporary. |
| `plan [--card]` | The exact edit set as a table (remove, point, supersede, move, compile) and the owner rows, each with its row id and its line. `--card` posts one decision card per owner row. |
| `reject ROW-ID --reason WHY` | Gate 1 (below): turns one suggestion down; refused without a reason. |
| `apply` | Does the edit rows not rejected and nothing else, as one commit (one revert undoes it); refuses on a dirty store; never edits a card row or an external store. |
| `decide [--confirm ID...\|all] [--veto ID --reason WHY]` | Gate 2 (below). Alone it lists the answered cards and applies nothing. |
| `verify BEFORE AFTER [--removals F]` | For a free-text consolidation (a light-tier worker may draft it): every key before is after, or has a removal row with its reason (`duplicate-of`, `expired`, `moved`, `history`, `compiled`); a protected key is never dropped. |
| `pass` | The full pass for what was not rejected: `apply`, one card per owner row, the one rejection summary card, the key register. Takes no owner's answer (it counts those waiting). Defers whole on a dirty store (exit 3). At most ten overdue-rule review cards are open at a time, oldest first (`plan --card` too); the rest stay in force, are counted as waiting and get a card on a pass after a place frees (`plan` lists them all). |
| `migrate [--apply] [--card] [--class KEY=ID]` | Keys the rule lines a home holds without a key (below). |
| `directives --role R` | The live directives that apply to R, the one home each. |
| `merge-check --base B [--record]`, `review KEY --by WHO` | The land and merge step (below). |

Budgets and ages are `<home>/upkeep.json` (every value overridable; the file is optional): RESUME `resume_chars` 8000 (none for an orchestrator RESUME on `## Notes (live)`, which is also left out of the role total and the growth figures), a line `line_chars` 400 (a RESUME or `STATE.md` line, and a new entry from `add`), a
semantic page `page_chars` 10000, a role's start-up total `role_chars` 40000, a role's on-demand total `ondemand_chars` 120000, growth `growth_pct` 25 over `growth_rotations` 3, `directive_days` 14,
`review_days` 60, `history_rotations` 20, `pass_rotations` 5; `veto_days` 7 (how recent a line must be to be flagged *fresh* by `decide`); `protected` (the home's own protected class, items `{id, text}`); `lessons` (area to
page, below); `rotation.window_tokens` (the compaction window the rotation rule measures, `400000`, `400k` or `1m`; the driver's `--autocompact` and
`CLAUDE_CODE_AUTO_COMPACT_WINDOW` outrank it; else 400000 in a managed or sprint window, while a plain window reads the client's saved setting and never guesses: `references/orchestrator/checkpoint.md`, trigger 5). The tool never opens a settings file and never writes an external store.

**Two totals per role.** The start-up total counts the stores a session reads at start (the canary's start-up manifest: the core standing-rules page, RESUME and the like); it is checked against `role_chars` and is the baseline of `growth`. The harness memory index (`MEMORY.md`) is a start-up store; the other files of that memory folder are on-demand (the harness opens them only when relevant). The topic pages the core page links are **on-demand**: opened when the work needs them, so they are summed apart, checked against `ondemand_chars` as their own advisory (`role:<role>:on-demand`, which never triggers the rotation pass), and left out of the history. They keep every per-page check (keys, review dates and page budgets). `check --json` carries `roles` (start-up) and `ondemand`.

## The two gates

The tool never writes a store or posts a card on its own judgment: a matcher cannot tell live work or a fresh owner decision from stale text, so the
orchestrator is the gate at both ends (the System One precedent: the tool proposes, the orchestrator confirms by reading the item).

1. **Before anything is applied or carded.** Read `plan`; `reject <row-id> --reason "<why>"` what is wrong (live work, a fresh decision). A rejection is
   kept in `<home>/upkeep/rejected.json` against the line's fingerprint: the row is not raised again while the line is unchanged, and a pass drops a
   rejection whose line changed or left. The owner is not kept in the dark: `pass` posts ONE summary card of the rejections not yet seen (each with its
   id, line and your reason). *Raise it again* on it removes that rejection (the next `plan` offers the row afresh); *accept the rejections* closes the
   card and marks them seen. Then run `pass` (after the checkpoint commit): it acts on the rest. A rejection file that cannot be read suggests nothing.
2. **Before an owner's answer is applied.** `decide` prints each answered card with its line and two checks: **owed** (an owed record, or a line
   under `## Owed` or `## In flight`) and **fresh** (its `set:`, else the last commit that changed the line, is within `veto_days`, default 7; an
   age git cannot tell is flagged too). `decide --confirm <card-id>...` applies the named answers (the board's `claim()`, one commit); `all` skips every
   flagged answer, which is confirmed only by naming it after reading its line. `decide --veto <card-id> --reason "<why>"` applies nothing: it closes the
   card with the reason and posts the row again (same options, the reason in its body); the owner's next answer comes back here.

An unkeyed line (a rule with no key, or one in a working store) offers **key** beside retire: *key* turns the one line into a keyed entry exactly as
`migrate` does for it (standing, a review date, nothing reworded; a rule in a working store is then moved to the rules page by the next `apply`); a line
`migrate` would skip offers `keep` instead (a confirmed `keep` is recorded in `rejected.json` as kept by the owner: not raised again until the line changes, and never on the summary card). An owed record (`## Owed`) is state and is never a rule line, for the canary or the keeper.

## Migrating a home

`migrate` keys every rule line a rules page holds with no key, in one pass and nothing dropped. The key is a slug of the line's bold lead (else the
page heading's first words and the line's), numbered on a clash; the line, its wrapped lines joined and its wording untouched, becomes a standing
entry (scope `global`, applies `all`, `set` the line's own date, `review` today plus the review days, `why: in the text`, `origin: migrate <page>
<date>`). `--class KEY=ID` makes a proposed key a member of the protected class instead (cardinal, `class: ID`, no review date): the owner's
slot, so it is an explicit word of the run, never a guess. Without `--apply` it prints the proposal; `--apply` writes ONE commit; `--card` posts
the whole set as ONE review card (answer `seen`; each rule then comes back on its own card at its review date). A keyed line is longer than a
wrapped one: the proposal names those over `line_chars`, for information only (no check reports a long rules-page line). A
line whose text holds ` · ` is left for a hand edit. A rule in a working store is not migrated (it is not a standing rule yet): it stays an owner row.
Prove a migration with `verify` on the page before and after.

## Compile: a rule a mechanism enforces

An order that makes a gate, hook or test enforce a stored rule adds `## Enforces` (`references/work-order-template.md`), one line per rule:
`- <key> · area: <area> · tests: <path>, <path> · files: <path> · by: <pointer>`. When the order resolves, `plan` moves each listed key that names
`tests:` or `by:` (the mechanism) out of the working and semantic stores into one line on the page `upkeep.json` `lessons` maps the area to
(`{"lessons": {"<area>": "<page relative to the home>"}}`); the line keeps the key and text, points at the order, its tests and files in
`enforced-by: WO-N; tests: a, b; files: c` (`;` between parts, `,` between paths, never ` · `), and is protected with no review date. An area with
no page is an owner row (`lesson-page`); a key with no mechanism stays standing. A lessons page is a start-up store of every role but the implementer.
At land, `merge-check` flags a landing whose diff touches a path a lesson names (a trailing `/` names a directory); `--record` writes the flag
(`upkeep/lesson-flags.json`) and the canary is red until someone other than the author runs `review KEY --by WHO`.
It also prints a reading list, with or without `--record`: `re-read <page> (rests on <files>)` for each brain page whose `rests_on`
names a changed file (commit ids and superseded pages skipped). Printing only: the exit code and the last line do not change.

## When it runs

- **Stop hook**: the read-only `check` for the session's role, once per distinct finding set; the clause points at `check` (read only), the review
  (`plan`, `reject`) and `pass` (after the checkpoint commit). The hook never commits and never posts.
- **Each managed rotation** (orchestrator, assessor, sprint): `check --rotation` appends the role start-up totals (never the on-demand ones) to `upkeep/history.jsonl` (the baseline of
  `growth`) and counts rotations in `managed/upkeep-<role>.json`, then reads `plan`. **No driver applies or posts anything** (the keeper only suggests, and the sprint
  driver must not commit inside the sprint's stores while its stuck count watches commits): when suggestions wait, the next window's start line says how many and gives the
  review (`plan`, `reject`, then `pass` after the checkpoint commit); it names the trigger on every `pass_rotations`-th rotation and on any over-budget or growth line.
- **Sprint launch and side-assessor framing** carry `check --role` and `directives --role R` in the brief; dispatch briefs (implementer, local
  worker) carry `directives --role implementer`. No directive is copied by hand.
- **Land and merge**: `merge-check --base <branch>` refuses a **key clash**: a key the base does not hold at all that both sides minted with
  different text. A rival of a key the base already holds is not a clash; precedence resolves it (a refusal there would block the overlay the order
  defines). With no git it refuses nothing and says so.

A pass defers whole on a dirty store, so the tool never edits on a dirty tree. The keeper's own runtime files (`upkeep/`, `managed/upkeep-*.json`)
are self-ignored; only `lesson-flags.json` is repo content.
