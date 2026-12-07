# The memory keeper (`scripts/upkeep.py`)

Every store a role reads at start (RESUME, a sprint's `STATE.md`, the assessor's resume file, the brain's rules pages, the handoff, the repo
`CLAUDE.md`, and, read only, a harness's project memory and the global `CLAUDE.md`) only grows unless something retires what lands in it. The
structural checks (links, index, restated orders) never ask whether an entry is still true, still needed, held twice or contradicted. The keeper
does, **deterministically** (no model call, no network): the tool decides, the role applies, the owner sees only what is not mechanical, on cards.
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
| `plan [--card]` | The exact edit set as a table (remove, point, supersede, move, compile) and the owner rows. `--card` posts one decision card per owner row. |
| `apply` | Does the edit rows and nothing else, as one commit (one revert undoes it); refuses on a dirty store; never edits a card row or an external store. |
| `decide` | Takes each answered card with the board's `claim()` (keep, retire, make cardinal, supersede, seen); a note is never read; one commit. |
| `verify BEFORE AFTER [--removals F]` | For a free-text consolidation (a light-tier worker may draft it): every key before is after, or has a removal row with its reason (`duplicate-of`, `expired`, `moved`, `history`, `compiled`); a protected key is never dropped. |
| `pass` | The full pass: `decide`, `apply`, one card per owner row, the key register. Defers whole on a dirty store (exit 3). |
| `migrate [--apply] [--card] [--class KEY=ID]` | Keys the rule lines a home holds without a key (below). |
| `directives --role R` | The live directives that apply to R, the one home each. |
| `merge-check --base B [--record]`, `review KEY --by WHO` | The land and merge step (below). |

Budgets and ages are `<home>/upkeep.json` (every value overridable; the file is optional): RESUME `resume_chars` 8000, a line `line_chars` 400, a
semantic page `page_chars` 10000, a role's start-up total `role_chars` 40000, a role's on-demand total `ondemand_chars` 120000, growth `growth_pct` 25 over `growth_rotations` 3, `directive_days` 14,
`review_days` 60, `history_rotations` 20, `pass_rotations` 5; `protected` (the home's own protected class, items `{id, text}`); `lessons` (area to
page, below); `rotation.window_tokens` (the compaction window the rotation rule measures, `400000`, `400k` or `1m`; the driver's `--autocompact` and
`CLAUDE_CODE_AUTO_COMPACT_WINDOW` outrank it, else 400000: `references/orchestrator/checkpoint.md`, trigger 5). The tool never opens a settings file and never writes an external store.

**Two totals per role.** The start-up total counts the stores a session reads at start (the canary's start-up manifest: the core standing-rules page, RESUME and the like); it is checked against `role_chars` and is the baseline of `growth`. The harness memory index (`MEMORY.md`) is a start-up store; the other files of that memory folder are on-demand (the harness opens them only when relevant). The topic pages the core page links are **on-demand**: opened when the work needs them, so they are summed apart, checked against `ondemand_chars` as their own advisory (`role:<role>:on-demand`, which never triggers the rotation pass), and left out of the history. They keep every per-page check (keys, review dates, line and page budgets). `check --json` carries `roles` (start-up) and `ondemand`.

## Migrating a home

`migrate` keys every rule line a rules page holds with no key, in one pass and nothing dropped. The key is a slug of the line's bold lead (else the
page heading's first words and the line's), numbered on a clash; the line, its wrapped lines joined and its wording untouched, becomes a standing
entry (scope `global`, applies `all`, `set` the line's own date, `review` today plus the review days, `why: in the text`, `origin: migrate <page>
<date>`). `--class KEY=ID` makes a proposed key a member of the protected class instead (cardinal, `class: ID`, no review date): the owner's
slot, so it is an explicit word of the run, never a guess. Without `--apply` it prints the proposal; `--apply` writes ONE commit; `--card` posts
the whole set as ONE review card (answer `seen`; each rule then comes back on its own card at its review date). A keyed line is longer than a
wrapped one: where it passes `line_chars`, the proposal says so, and the home raises `line_chars` or shortens the rule with the owner's word. A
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

## When it runs

- **Stop hook**: the read-only `check` for the session's role, once per distinct finding set; the clause points at `check` (read only) and `pass`
  (after the checkpoint commit). The hook never commits and never posts.
- **Each managed rotation** (orchestrator, assessor, sprint): `check --rotation` appends the role start-up totals (never the on-demand ones) to `upkeep/history.jsonl` (the baseline of
  `growth`) and counts rotations in `managed/upkeep-<role>.json`; the **full pass** runs on every `pass_rotations`-th rotation and on any
  over-budget or growth line. The orchestrator's and the assessor's drivers run it themselves. **The sprint driver never does** (it would commit
  inside the sprint's stores while its stuck count watches commits): its next window is told to run `upkeep.py pass` after its checkpoint commit.
- **Sprint launch and side-assessor framing** carry `check --role` and `directives --role R` in the brief; dispatch briefs (implementer, local
  worker) carry `directives --role implementer`. No directive is copied by hand.
- **Land and merge**: `merge-check --base <branch>` refuses a **key clash**: a key the base does not hold at all that both sides minted with
  different text. A rival of a key the base already holds is not a clash; precedence resolves it (a refusal there would block the overlay the order
  defines). With no git it refuses nothing and says so.

A pass defers whole on a dirty store, so the tool never edits on a dirty tree. The keeper's own runtime files (`upkeep/`, `managed/upkeep-*.json`)
are self-ignored; only `lesson-flags.json` is repo content.
