# The `upgrade` procedure — adopt the latest engine directives

This is the **canonical, single home of the upgrade logic**. It runs inside a live orchestrator chat session against the
**current** repo and brings that repo onto the latest GitOS engine. The procedure is home-agnostic and idempotent.

> **It changes the *directive*, never the folder layout.** A deployed repo's orchestrator already knows where its own
> state lives. Upgrading delivers the latest *behavioral* directives. The orchestrator applies them to whatever home it
> already has (`.gitos/`, `.pipeline/`, or the legacy split `outputs/debug/` + `outputs/brain/`). **No file is moved.**
> For general repos this procedure *is* the upgrade. A downstream product with a domain profile wraps this procedure
> with its own engine-sync bridge (a `BRIDGE.md`, for example) to add its own sync/preserve/merge. The bridge never
> re-implements these steps.

## When to run it

- The operator asks to "upgrade this repo's engine" / "update the gitos directive" (the `SKILL.md` router sends that
  intent here), or
- the orchestrator's first-action drift check reports the skill's `ENGINE_VERSION` is ahead of the repo's stamped
  `engine_version`.

## Procedure

**0. Classify the repo — Standard or Custom — before doing anything else.**
The generic steps below are safe on a *Standard* repo (engine only). A *Custom* repo carries a domain profile and
deployed project state that the generic path must never touch. Its **BRIDGE** owns what to SYNC / PRESERVE / MERGE. So
first decide which you are in.

*Detection (pointer-first, scan-fallback — stop at the first rule that resolves):*

- **a. Pointer.** Read the `_meta.bridge` pointer — from the repo-root `CLAUDE.md` `_meta` block or
  `<home>/brain/.brainmeta.json` (the agent fast-path mirror), or both. If it is present and resolves to a **readable** file →
  **Custom** (the bridge is that file). Done.
- **b. Scan.** Else look for the bridge **in this order**: `<root>/BRIDGE.md`, then `<root>/prompts/BRIDGE.md`, then
  `<home>/BRIDGE.md`. First file that exists → **Custom** (record which path matched, for the report). Done.
- **c. Profile markers.** Else check for other signs of a domain profile: a filled `_meta.inception_template_version`
  (non-placeholder), a `prompts/` profile tree, or a declared domain profile. If **any** marker is present but (a) and
  (b) found **no** bridge → **Custom-but-unbridged** → **HALT** (see the HALT message below). Do not run steps 1–7.
- **d. Standard.** Else → **Standard**.

*On **Standard**:* fall through to steps 1–7 unchanged. This procedure *is* the upgrade.

*On **Custom**:* the engine does **not** itself SYNC, PRESERVE, or MERGE. The BRIDGE owns those, because only it knows
the profile's preserve list and merge seams. Hand control to the repo's resolved `BRIDGE.md`. The bridge wraps this
procedure, performs its SYNC/PRESERVE/MERGE, and then finishes via steps 1–7 (stamp, ADR + log, report). Do not run the
generic steps yourself first. The bridge calls them. The BRIDGE contract is `references/bridge.md`.

  *Version-gap check.* Do this once the bridge has resolved, before handing off. Read these values:
  - the target: the skill's `ENGINE_VERSION` (the integer in `~/.claude/skills/gitos/VERSION`)
  - the bridge's `last_reconciled_engine` and `min_compatible_engine`.

  If the target equals `last_reconciled_engine`, the bridge is a no-op (nothing upstream changed). Otherwise consult the
  skill's `CHANGELOG.md`: **an upgrade crosses a breaking boundary iff some `breaking: yes` version exists in the range
  `(min_compatible_engine, target]`.** If it does, **WARN** before proceeding. Name the offending `breaking: yes`
  version(s). Tell the operator to re-read those CHANGELOG entries and confirm the bridge's PRESERVE/MERGE rules still
  hold for them. The warning does not halt. It makes the operator look before the bridge runs. (A full per-version
  migration matrix is out of scope.)

*HALT message (print verbatim on a Custom-but-unbridged repo):*

```
HALT — this repo looks like a Custom (profiled) deployment but has no BRIDGE.

Why I stopped: a domain profile, project state or both are present here. I could not
resolve a BRIDGE.md. Upgrading a Custom repo requires a BRIDGE. Only the BRIDGE records
these:
  - what to SYNC (engine files to refresh)
  - what to PRESERVE (your profile + project state — gates, contract, brain pages,
    work-order ledger)
  - what to MERGE (files that are part profile, part engine).
Without it I cannot tell your deployed state apart from engine scaffolding. The generic
upgrade could overwrite profile content and project state. I refuse the generic path.

What I checked:
  - _meta.bridge pointer in <root>/CLAUDE.md and <home>/brain/.brainmeta.json — not set
    (or did not resolve to a readable file).
  - <root>/BRIDGE.md            — not found
  - <root>/prompts/BRIDGE.md    — not found
  - <home>/BRIDGE.md            — not found

To proceed, author and stamp a BRIDGE:
  1. Write a BRIDGE.md following the engine's bridge contract. The BRIDGE.md requires the
     sections SYNC / PRESERVE / MERGE and the metadata block with bridge_schema, profile,
     last_reconciled_engine and min_compatible_engine. The contract is at:
     ~/.claude/skills/gitos/references/bridge.md
  2. Put it at one of the scanned paths above, OR set the pointer so I can find it.
     For the pointer, add `_meta.bridge: <repo-relative path to BRIDGE.md>` to <root>/CLAUDE.md's
     _meta block (human-visible). Mirror the same value into
     <home>/brain/.brainmeta.json (the agent fast-path).
  3. Re-run the upgrade. I will classify the repo as Custom and route through the BRIDGE.

If this repo is genuinely Standard (engine-only, no profile/state to protect), the
profile marker I tripped on is a false positive. Remove or clear it (e.g. an unfilled
_meta.inception_template_version placeholder) and re-run.
```

**1. Detect the repo's home and read its stamped version.**
Resolve `<home>` by the standard detection order (`.gitos/` → `.pipeline/` → `outputs/debug/`). Read the repo's stamped
`engine_version` from `<home>/brain/.brainmeta.json` (`engine_version` field). For a general repo without a brain, read
it from `<home>/HANDOFF.md`. A repo with no stamp is treated as version `0`.

**2. Refresh + live-read the installed engine.**
First, **offer to pull the latest engine from its remote.** The installed skill is a git clone if
`~/.claude/skills/gitos/.git` exists (a dir or a file). A newer engine that this install has not fetched may then be
available upstream. **Report intent, then ask the operator** before running anything (never auto-pull):

> "Your installed gitos engine is a git clone. Pull the latest from its remote before I upgrade this
> repo? — `git -C ~/.claude/skills/gitos pull`. (Recommended — otherwise I upgrade against the engine
> exactly as installed.)"

On **yes**: run `git -C ~/.claude/skills/gitos pull` and report the result (the `VERSION` delta, or "already up to
date"). If the pull brought a newer engine, note that a **session reload** is what makes the *agent* load the new skill.
The steps below still adopt the latest by reading the refreshed files from disk, so the per-repo upgrade applies either
way. On **no**, skip the pull and proceed. Do the same if `~/.claude/skills/gitos/` is **not** a git clone. A copied
install has nothing to pull: updating it means re-cloning / re-copying (see the README's *Updating*).

Then read `~/.claude/skills/gitos/VERSION` (the current `ENGINE_VERSION`) and the canonical brief
(`~/.claude/skills/gitos/SKILL.md` + the role briefs under `~/.claude/skills/gitos/references/`).

**3. If already current → run the one offer round, then stop (idempotent).**
When the repo is current (its stamp equals the skill's `ENGINE_VERSION`), do these in order:

- report **"engine up to date (vN)"**
- run **4q** on its own (`python <SKILL_DIR>/scripts/offer.py <repo-root>`)
- ask what it prints. Apply the answers as 4q says.
- then stop.

An opt-in that became available after the last upgrade (a new federation group) is offered this way. With nothing on
offer 4q is silent. Running again with no upstream change is then the same no-op as before: nothing else in step 4 runs
and nothing is re-stamped.

**4. Adopt the latest directives.**
Direct the running orchestrator to:
- **ask every opt-in in ONE round, not one subsystem at a time.** Model optimization, lenses, federation, legacy
  registers and the harness popup are never asked separately. **4q** computes which are still unanswered and asks them
  once, after the other steps have run. A step below that used to ask its own question says so and points there.
- **re-read the canonical brief** (`SKILL.md` + `references/roles/orchestrator.md` + `references/agent-system.md`) and
  adopt any new behaviors. Two examples:
  - the **implementer-notes accept/reject loop**: have each implementer fill the work-order's `## Implementer notes` on
    completion, and on landing adjudicate them as `references/orchestrator/resolve.md` step 5 says
  - the **per-reply canary marker**: open every reply with `[gitos · <role> · <focus>]` (SKILL.md → *Canary*).
- **re-point any stale role pointers.** If a role pointer or the memory pointer still names an old path or file,
  repoint it. The old ones are an old skill path and the legacy `project_flow_role_brief.md`. The new ones are
  `~/.claude/skills/gitos/...` and `gitos_role_brief.md`.
- **deliver the engine's home tools — refresh them, don't just seed them.** `<home>/tools/` holds byte-copies of the
  engine's own scripts (`brain_lint.py`, `canary.py`, and any future tool the engine lays there). They are **engine
  artifacts, not repo content**: a cache of the installed skill that the briefs invoke by home path. For **each** tool
  the engine ships into `<home>/tools/`, compare the home copy against the skill's
  (`~/.claude/skills/gitos/scripts/<tool>.py`). **Normalize line endings first.**
  - **missing** → byte-copy it in (preserve LF) and report it
  - **identical** → no-op, silently — no churn, no false "updated"
  - **different** → **report it, then refresh it.** The compare proves *different*, not *why*: the copy is stale, or
    hand-modified, and you cannot tell which, so say exactly that. Name the tool. State that the home copy differed and
    was replaced from the skill. Note that the prior bytes are recoverable from git (the engine requires version
    control). Don't ask: a stale copy has one right answer. A prompt per tool per upgrade teaches the operator
    to skip the very fix the upgrade exists to deliver.

  *Why line endings are normalized before comparing, and not treated as a difference.* A line ending is how git wrote the
  file out, not part of the tool. `core.autocrlf=true` is the Git-for-Windows installer default and `<home>/` is
  deliberately git-tracked. So a raw byte-compare calls **every fresh Windows clone of a compliant repo** stale. "Refreshing"
  such a copy only rewrites bytes that the next clone converts straight back. `canary.py`'s `tool` category applies
  the identical predicate (`same_tool`). So the rule and the check that observes it cannot disagree about what a changed
  tool is. Byte-identity is `sync_to_live`'s contract, because a mirror's job is exact bytes. It was never this one's.

  *Stale or edited.* In a home stamped at the install's version, a copy that still differs is a local edit, not an older
  copy. The canary reports it as the advisory `tool-locally-edited` (naming the file and the version it forked from). The
  gating `tool-stale` stays for an older, unstamped or ahead-stamped home. `board/board.py` is judged the same way by its
  `BOARD_VERSION`. The replacement above still applies. The notice is there so that an edit is re-applied after an
  upgrade, not lost.

  **Never silently skip. Never silently overwrite.** The two are the same failure wearing different clothes. The rule
  this replaced copied a tool only when it was *absent*. An upgrade whose entire value was a `canary.py` fix was then a
  **no-op for exactly the repos that had `canary.py`**. To make a tool behave differently, file a work-order upstream
  (the canary has no per-repo descoping: `references/canary.md`). A forked home copy is not a supported surface and will
  be refreshed.

  *Delivery is not seeding:* `scaffold.py` deliberately **skips** an existing tool copy, so re-running it never refreshes
  one. This step is the only thing that does. *And the line is the category, not the folder:* `<home>/agents/` (the lens
  bullet below) is **operator content**, and is report-and-**ask** by design.
- **refresh the CLAUDE.md context anchor.** The repo-root `CLAUDE.md` carries the gitos `<!-- gitos:agent-system -->`
  managed block (the canary's durable recovery seed, SKILL.md → *Canary*). If `canary.py` reports `anchor-missing` or
  `anchor-stale`, refresh the block in one of two ways:
  - re-run `python ~/.claude/skills/gitos/scripts/scaffold.py <root> --git skip`. The run is idempotent: it upserts
    *only* the managed block, creating `CLAUDE.md` if absent, and never touches content outside the markers. The block's
    canary, board and dispatch-tier text is generated from the canonical paragraphs the briefs carry. So the refresh
    picks up a changed rule without a new step.
  - or edit the block by hand between its markers.

  **Anything the repo owns belongs outside the markers**: project instructions, and the `_meta` block including
  `_meta.bridge`. The refresh replaces the block's engine text. It now carries unrecognized in-block lines through and
  reports them, but only content outside the markers is untouched by construction. On a Custom repo this is a **MERGE**
  (refresh the block, preserve the profile) — see `references/bridge.md`.
- **lay the live resume, and migrate per-harness resume files onto it as POINTERS.** The session's volatile state has
  **one** home: `<home>/RESUME.md` (`references/glossary.md` → **Resume**). The loop that maintains it is
  `references/roles/orchestrator.md` → *Checkpoint + rotation*. If it is absent, do both of these:
  - lay it with `python ~/.claude/skills/gitos/scripts/scaffold.py <root> --git skip`, which seeds it from the engine
    template and never touches an existing one
  - then refresh it from the repo's actual current state at this upgrade's own checkpoint.

  **Adopt the owed list (WO-237).** A RESUME with no `## Owed` section gets the advisory `resume-owed-missing`, never a
  red. At this upgrade's checkpoint, adopt the list in this order:
  1. Add the section as the first one, from the template (`assets/RESUME.md.tmpl`).
  2. Move each owed item out of the old next steps, notes and in-flight prose. Give it its own record, one item per
     line: `- [<id>] <next action> · waiting on: <who|nobody> · if: <trigger> · status: <doing|waiting|ready>`.
  3. Write the count line `Owed: N (id, id)` to match.

  Split a paragraph that carries several items into several records. Delete what is expired or history (the ledger and
  git keep it). After this the canary gates on two faults (`resume-owed-shape`). One is a record over 400
  characters or holding two items. The other is a count line that disagrees with the records.

  Then look for **per-harness resume files**: a `CLAUDE-RESUME.md`, `CODEX-RESUME.md`, `RESUME-<harness>.md` or similar
  at the repo root or under `<home>/`. Each becomes a **one-line pointer** to `<home>/RESUME.md`. N resume files are N
  things to go stale independently. The observed failure is exactly that: per-harness files weeks behind the repo
  while the ledger moved on. Per file, **report it and ask**. Then, on the operator's word, first fold anything it still
  asserts into the right store, by the one-question test:
  - volatile state goes into `RESUME.md`
  - anything that would still be true in a fresh clone goes into the **brain** (knowledge) or the **ledger** (work).

  Only then replace the body with the pointer. **Never silently clobber one.** These are hand-written operator files, so
  this is report-and-ask by design. It is the same category line as `<home>/agents/` above, and the opposite of the home
  tool copies. With no such files, this half is a no-op: say nothing.

  *What never moves here:* a **standing rule** found in one of those files goes to the brain, not into `RESUME.md`.
  `RESUME.md` holds state that ends, and every checkpoint retires what is done. So a rule parked there is lost with that
  state. `canary.py`'s `resume/standing-rule` reports it.
- **refresh lens copies from the global library.** Lenses are off by default, and a repo selects global lenses by name in
  `<home>/lenses.json` (SKILL.md → *Lenses*). Whether to turn them on is a question of the offer round (**4q**), not
  asked here. For each repo copy that is byte-identical to a global lens, suggest selecting the global lens instead of
  keeping the copy. Remove the copy only if the operator agrees. Write the answer with `scripts/lenses.py`. Upgrade never
  turns lenses off silently. The copy refresh stays for deliberate local variants. Byte-compare each lens in
  `<home>/agents/` whose name also exists globally. Where they differ, **report-and-ask** to refresh the repo copy from
  the global (never silently clobber — a deliberately-forked local variant survives by declining). Update the repo
  registry to match what was accepted. No global lenses / no `<home>/agents/` → skip, no-op.
- **migrate System One data.** `ledger_migrate.py` (step 4m below) retires the repo's `<home>/system-one.json` and does
  nothing else. The local model was retired in v75, and the drain runs on a helper. There is no `system_one.py migrate`
  any more, and no question to ask. The machine config `~/.claude/gitos-system-one/` is the operator's, never touched by
  upgrade, and may be deleted.
- **federation is offered in the one round (4q).** The tool computes the ask (`federation.py offer`, which `offer.py`
  calls), and you ask it. Federation lets independent gitos instances **on one machine** reach each other. Work that
  belongs to a sibling repo can then go there instead of crossing the gap by copy-paste. Its rules stand unchanged:
  - `federation.py offer` prints nothing when there is nothing to offer, and never writes
  - the operator's answer is the only thing that can write a `federation.json`
  - **declining stores nothing**, so the offer is computed fresh each round and the capability stays discoverable
  - the two exposure flags are asked only after a group is chosen, and are **never re-asked** on upgrade. Changing them
    is a deliberate act via `/gitos federation`.

  The group pick and the flags are federation's own follow-up (`references/federation.md` → *Asking is a PROMPT, not a
  paragraph*). The follow-up is reached only when the operator chooses to pick a group.

**4h. Harness.**
**Measure on every upgrade, adopted or not.** Run `harness.py offer --measure --home <home>` (the home's copy, else the
skill's own `scripts/harness.py`). Put its few lines in the report. The measurement is read-only, never gates the
upgrade and cannot fail it. An unreadable Claude home, absent session logs or a parse failure prints
`not measured (reason)` and the upgrade continues. This is not the drift check. The canary asks whether actual matches
declared. This asks whether the load is too much, and a zero-drift repo can still sit multiples over the skill-listing
budget. Carry its qualification into what you tell the operator: the figure assumes a 200,000-token window and the
tool-definition count is a lower bound. So an "OVER BUDGET" line is an estimate to look into, not a verdict to act on.
The measurement runs here, after step 2, because that is the first point at which the skill's own `scripts/harness.py`
is guaranteed to exist. A repo with no `harness.json` then sees the offer line after the summary.

**Only when `<home>/harness.json` exists and is not `adopted: false`**, also run the maintenance pass:

1. Run the one update command, `harness.py update --home <home>` (the `auto` / `review` pass).
2. Show the operator each `review` diff and let them approve (`update --approve NAME`).
3. Run `harness.py sync --home <home>` as a dry run. Show the plan.
4. Apply with `--apply` only on their word.

Never move a user skill without approval. User-scope baseline changes are proposals only. Policy:
`references/harness.md`.

**The popup is part of the one round (4q).** `offer.py` includes the popup's questions (`harness.py popup`) when
`audit` holds removal candidates. Rules: `references/orchestrator/harness-removals.md`, policy: `references/harness.md`.
The two claude.ai sync questions come with the popup's questions. Nothing is pre-selected and silence applies nothing. Only the ticked
candidates go to `sync --confirm NAME`. Only a sync answer of Turn off or Turn back on goes to `sync`, as the flag that
`sync_flags` maps it to. Show the dry run first, then `--apply` on the operator's word. On demand,
`harness.py popup --home <home>` still prints the whole popup, sync questions alone included. The popup is Claude-only:
on another harness present the same options as a numbered text list (`offer.py --text`).

**Plugin update channels.** Report the `update` and `sync` lines about channels as they are. An `auto` plugin's
`autoUpdate: true` for its marketplace is a user-scope **proposal**, never applied by the engine. A
`plugin-pinned-auto-updates` finding is the operator's call, and turning the marketplace's `autoUpdate` off freezes every
plugin from it. Also carry `audit`'s machine-wide auto-update line when an env var turns updates off. Never edit
`known_marketplaces.json`.

**4i. Post-compaction restore hook.**
Run `python <SKILL_DIR>/scripts/compact_restore.py install <repo-root>` (scaffold lays the same entry). In the repo's
`.claude/settings.json`, beside whatever is already there, it registers these hooks:

- a `SessionStart` hook matched on `compact|clear|resume|startup`
- a `Stop` hook and a `UserPromptSubmit` hook (the managed windows' "rotate now" and "quiet").

The install is idempotent. A repo may hold the older `compact`, `compact|clear` or `compact|clear|resume` entry. The
install widens that entry's matcher in place (one entry, firing once per event) and adds the `Stop` and
`UserPromptSubmit` entries. The canary's `restore` category reports it missing in a scaffolded repo, and this step is the
fix. Claude Code only, and `disableAllHooks` switches it off.

Always run `python <SKILL_DIR>/scripts/dispatch_guard.py install <repo-root>` as well. It widens the dispatch gate's
matcher to `Agent|Workflow` in place (a machine-wide entry is widened by `install-user`, the operator's command). Then
restart running managed windows.

**4j. Worktree leftovers.**
Run `python <SKILL_DIR>/scripts/worktree.py status <repo-root>` (read-only). Reap the reapable leftovers it lists with
`reap --merged` (git's own refusals stay the safety: nothing unmerged or dirty is removed). Raise any abandoned one to
the operator, who merges it or removes it by hand.

No reap takes a sprint's worktree. `worktree.py sprints` (read-only) lists the ones left over: report how many to the
operator. `sprints <id>` previews one. Run `sprints remove <id>@<code>` only for an id the operator named after seeing
that preview (`references/sprint.md`, *Leftover sprint worktrees*).

Scaffold has already made sure `.claude/worktrees/` is in `.gitignore` (new worktrees live outside the repo tree). Older ones
under that path are still found and reaped.

**4l. Legacy loose-ends registers.**
The loose-ends list is **lazy**: upgrade does not lay `<home>/loose-ends.md`, and a repo with no file has an empty list.
The legacy register question concerns a work-order or file under the home whose name or `# ` title says loose ends or
register, not yet answered. It is asked **at most once per file**, in the one round (**4q**), two files at a time.
`loose_ends.py legacy pending --root <repo-root>` still lists them. Apply the answer with one of these:

- `loose_ends.py import --root <repo-root> <FILE>`. It adds each table row as a `new` item with Source `import:<its id>`.
  It never edits the file and never imports a row twice. It lists rows that say done, fixed, closed, merged or superseded
  as "probably done" and still imports them. It records `<!-- legacy: <path> imported -->` in the list header.
- `loose_ends.py legacy decline <FILE> --root <repo-root>`. It records `declined`. This is the one case the file is
  created without an item, and only after the operator answered.

After an import, run the drain (`references/orchestrator/drain.md`). Sections of implementer notes inside a legacy
register are not rows: say so, and adjudicate them by hand in the same pass. Facts go to the brain, and follow-ups go by
the deferral rule: a work-order, a parked work-order or, last, `loose_ends.py add`.

**4m. Migrate the ledger: one not-now list, folder orders; retire `history/`.**
Run `python <SKILL_DIR>/scripts/ledger_migrate.py <home>` (a dry run: it writes nothing). Its `not-now:` lines come first
(below). Then it lists these:

- each open single-file order with two or more `### S<n>` slice sections that it would convert to the folder form.
  The conversion does a `git mv` to `WO-NNN/order.md`, with one `slices/SN-<name>.md` per slice. A slice with an adjudication or `## History`
  pointer naming a commit is `landed` with it. The rest are `ready`, with `depends_on` in order.
  `history/WO-NNN.md` content becomes the landed slices' notes.
- each order it will skip because the text cannot be split with confidence, with the reason (nothing is guessed)
- any `history/` file it cannot fold in.

Show the operator that report, and only after the operator confirms run it again with `--write`. It stages its changes
and commits nothing. Review the diff, then commit. Single-slice orders and resolved orders are left alone.

`work-orders/history/` is retired. `--write` removes an empty one (a `.gitkeep` only). Read by hand any history file
left behind. Then delete it. Scaffold no longer lays the folder, the canary no longer checks it, and the whole-order size limit
(`work-order-oversized`) is gone. The per-file limits of a folder order stay.

**4n. The board: lay the generated INDEX, delete `footprints.md` and the per-order logs (v61).**
`ledger_migrate.py` (4m) does this in the same dry run, as `board:` lines. An INDEX without the `<!-- gitos:index board -->`
line is replaced by the generated board (`ledger_index.py` writes the whole file from the order files: header, Open,
Parked). Nothing is dropped silently:

- A Resolved row goes when its order file is in `work-orders/resolved/`. An order from engine v44 on whose file carries
  no `released:` is stamped from the row's version first.
- These move to `RESUME.md` under one dated heading, verbatim in a fenced block, for the operator to sort:
  - a row with no file
  - an Open or Parked row no file regenerates
  - every hand-written section (release notes, Findings DISPROVED, next steps).

  Live state stays in RESUME, a durable decision goes to a brain decision page, and the rest is deleted (git
  keeps the old INDEX).

It also removes `footprints.md` (a landing's footprint is `git show --name-only <sha>`) and every
`work-orders/**/WO-NNN/log.md`. Commit this in the repo's own commit. Then run
`python <SKILL_DIR>/scripts/ledger_index.py --check <home>`. The header carries the engine version stamp, so step 5
regenerates the board after it writes the stamp. The canary advises `index-oversized` when INDEX.md passes 16 KB.

**4o. Slice-edit hook and folder orders.**
Run `python <SKILL_DIR>/scripts/slice_guard.py install <repo-root>` (scaffold lays the same entry). It registers a
`PreToolUse` hook on `Edit|Write|MultiEdit|NotebookEdit` in the repo's `.claude/settings.json`, beside whatever is
already there, and is idempotent. The hook acts only in a worktree made by `worktree.py new NNN --slice SN` (an
untracked marker in that worktree's git dir). Everywhere else it allows. Bash edits are not covered and the
orchestrator's merge review is the backstop. Then run the canary: a single-file order with more than one slice section is
a `order-needs-folder` finding. `slice.py add WO-NNN NAME <home>` converts it with `git mv`. Claude Code only, and
`disableAllHooks` switches it off.

**4w. Worker agent definitions.**
Run `python <SKILL_DIR>/scripts/scaffold.py <root> --git skip`. It lays `gitos-implementer.md` into
`<repo>/.claude/agents/` (with `Explore.md` and `Plan.md`) when it is absent. The file carries only `maxTurns`, so a
worker dispatched through it stops at a turn cap. Model and effort come from the dispatch. A second run writes nothing.
An existing file is never replaced, as with the other `.claude/agents/` files, so a repo that tuned the cap keeps it.
Scaffold names a file that differs from the engine's as a local edit and leaves it. The canary's advisory
`agent-no-turn-cap` reports a `gitos-*` definition with no positive `maxTurns` (an older copy, or a hand edit that
dropped it). Add the key by hand.

**4x. Side assessor: move a hand-run practice onto the engine's (v79).**
The managed assessor now runs in side mode beside sprints (`gitos-assessor.py`, and `--assessment` keeps the old
behaviour). A repo that already runs the role by hand must not run both. Detect it by the canary's advisory
`side-assessor-hand-run`. It scans `RESUME.md`, `HANDOFF.md`, the root `CLAUDE.md` and `brain/wiki/**/*.md` with the
patterns in `scripts/canary.py` (`SIDE_HAND_RUN_RES`). The patterns match:

- the rule "assessor first"
- `--name` / `/rename` / "session named|called" followed by a name containing `assessor`.

Lines naming the engine's own scripts are skipped. Read those patterns. Do not copy them into this step. Post ONE board
card listing the proposed edits: each file and line, and the replacement. The replacement points the rule at the side
assessor and drops the hand-made session name. Apply only the edits the owner approves. The advisory stays until those names and rules are
gone, or a live side assessor lock exists. Nothing here edits a repo's files without the card.

Family prefix: sessions of one repo are named `<id6>·<role>`. The id is `federation.json`'s, else the canary mints
`<home>/family.json` once (git-tracked, never in a linked worktree). The canary's report opens with the family line.
Managed windows now launch with `--name <id6>·<role>` and `crossSessionInbound: accept`, so cross-session messages are
delivered. A hand-started window should match the name, or be replaced by the managed one.

**4y. The diagnostic's log catalog is retired.**
The log vocabulary file at the home's root is no longer laid or read. The diagnostic records what expected output looks
like in the evidence of the order it writes. Nothing here deletes an existing one. It may be removed by hand (`git rm`
when tracked). Move anything a repo wrote into it to a brain page first.

**4z. Notes that live with their work: `## Notes (live)`.**
An orchestrator RESUME keeps its old note rule until its notes heading is renamed: the rename is the adoption
(`references/canary.md`, the rule in `assets/RESUME.md.tmpl`). In one window, in this order:
1. Commit RESUME and run `compact_restore.py read-back orchestrator` once. It saves the notes as they are.
2. Give every note an ending. Delete and move nothing yet. The ending is one of these:
   - `until: [<id>] done` for a note that serves a record under `## Owed` (add the record when there is none)
   - else `until: YYYY-MM-DD`. A note you are unsure of gets a date.
3. Rename the heading to `## Notes (live)`, run the canary and read back again. The read-back lists every saved note that
   is no longer there. Only now sort what the canary names (too long, too many on one id), so that each removal is
   listed.

A read-back before the rename replaces what the one before it saved, so a note removed between two of them is not listed.
A repo may stay on its old heading. Nothing here edits a RESUME without the orchestrator reading it.

**4t. Follow-ups on orders.**
An order takes no `## Carried loose ends` boxes any more (v57). `drain accept ID --work-order NNN --slice NAME` writes a
`proposed` slice with `origin:` set to the items (a single-file order becomes a folder). Without `--slice` the order must
already name the items (`origin: L3, L5`). No order has a whole-order size limit. A folder order has per-file limits (200
lines for `order.md`, 150 for a slice). An `order.md` over its limit refuses new slices.

The canary gates `slice-landed-no-commit` and a dangling or cyclic `depends_on`. It reports `order-ready-to-close`,
`slice-stale`, `order-oversized`, `slice-oversized` and split advice at eight slices. It withholds `order-ready-to-close`
from an order whose front matter says `pending: <what it waits on>` or `proof: <what>`, and lists that order once as
`order-pending`. The canary reads `ledger_index.py` from beside itself, the home `tools/` or `<SKILL_DIR>/scripts/`.

**4m, the not-now lines (v57; parked orders v58).**
Every item that is not yet an order becomes a row of `<home>/loose-ends.md` with a State: `new`, `proposed: <kind>`,
`waiting: <question>` or `declined: <reason>`. Deferred work with a restart trigger becomes a parked work-order. The dry
run of step 4m prints one `not-now:` line per move:

- each item a pending drain proposal holds gets its row back as `proposed: <kind>` (the file stays as its attachment)
- each `parked: <trigger>` row and each open hand-kept INDEX Parked row (`P<n>`) becomes a parked work-order (a new order
  file, `status: parked`, `trigger:`, `origin: L<n>` or `P<n>`). The row leaves the list, and a closed `P<n>` goes. The
  INDEX becomes the generated board (4n), whose Parked table has the columns `NNN | Title | Restart trigger | Evidence`.
- each open carried box of an open order goes back on the list as `new` and the box is ticked `-> L<n>`
- `drain/declined/`, `drain/accepted/` and `drain/routed.txt` are removed (a declined item is already a `declined:` row,
  and an accepted or routed one is off the list)
- the front-matter key `landed:` of an order becomes `released:`
- the repo's `<home>/system-one.json` is retired (removed, `git rm` when tracked). The local model was retired in v75.

What it cannot move with confidence is printed as `LEFT` and stays. Examples are a Parked row with no trigger and a
pile item whose row is in another state. Settle those by hand, then run it again. A second run prints `not-now: nothing to move`. Until it
has run, the canary prints the advisory `loose-ends-migration`. A fact left in two stores afterwards is the gating
`loose-ends-two-stores`. These are retired: `drop --to P<n>`, `drain accept --parked P<n>`, the `parked:` State and
`drain accept --trigger`. Park by authoring a parked work-order, then `drop L<n> --to WO-NNN` or
`drain accept ID --work-order NNN`.

**4s. Owner board (before 4q).**
Every home uses an owner board (`references/owner-board.md`): its own at `<home>/board/`, or a hub's. **Only when the
home has neither `<home>/board/` nor `board-route.json`, first ask once.** The one-time audit in 4v is the exception.
Ask with the interactive question UI. The choice is own board, or a hub (the path of the hub's board dir and a short tab).

A hub:
1. Write `<home>/board-route.json`
   (`{"mode": "hub", "board": "<absolute path of the hub's board dir>", "tab": "<tab>"}`).
2. Run `python <SKILL_DIR>/scripts/scaffold.py <root> --git skip`. It builds no board here, runs `register-tab` on the
   hub and writes the two pointers.
3. Run `python <hub>/board.py ensure --tab <tab>`. Report its line.

A repo that already has a board and moves to a hub:
1. Run `python <home>/board/board.py list --open` first.
2. Re-ask each open or answered-not-acted card on the hub (`add-decision ... --tab <tab>`).
3. Then `git rm` the moving repo's own `board/board.py` and `board/board.json`, and delete its `board/data/`.
4. Ask the operator to stop that board's server (never stop it yourself).

The canary's `board-unrouted` stays until `<home>/board/` is gone.

For an own board:
1. First run `git log --oneline -- <home>/board/board.py`. A commit that is not an engine upgrade is a local edit. Read
   its diff and carry its view into `<home>/board/views/<name>.js` (a native view, `references/owner-board.md` ->
   *Repo views*). No upgrade touches `views/`, `providers/` or `local/`.
2. Run `python <SKILL_DIR>/scripts/scaffold.py <root> --git skip`. It never touches an existing `board.json` or anything
   under `data/`, so the port and the answers survive every upgrade. It does these:
   - builds `<home>/board/` when absent (`board.py` from the engine's `assets/board/board.py`, and `board.json` with the
     port derived from the home's path, bind-tested once)
   - refreshes `board.py` when its `BOARD_VERSION` is older than the engine's (a copy that differs at the same version is
     reported and left)
   - adds `<home>/board/data/` to `.gitignore`
   - writes the CLAUDE.md block line
   - inserts the `## Owner board` section into `RESUME.md` when it lacks one.
3. Run `python <home>/board/board.py ensure`. Report its line. When you carried a view, check that it shows in the
   sidebar.

The engine's page code is `<home>/board/ui/`, copied with `board.py` (a missing one is the canary's `board-ui-missing`).
**A leftover `<home>/board/local/*.html` no longer shows anywhere**, because the sandboxed pages are retired. The canary
reports each as `board-legacy-page` (advisory). List them in the upgrade report. Have the repo carry out
`references/owner-board.md` -> *Migrating a page* for them, as a work-order of its own. The engine converts nothing.

The canary's `board` category reports a pointer with no board (`board-missing`) and a board nothing points at
(`board-pointer-missing`). The Artifact owner board is retired: if RESUME still names one under `## Waiting on whom`,
remove that line.

**4v. Active adoption: audit the repo against what the new versions introduced (v62; before 4q).**
An upgrade does not end at new files. A version that adds a rule names how the repo is held to it. The repo is
audited in this upgrade, never left for "the operator's separate audit". Run it before step 5 stamps the version, after
the data migrations and the home tools. Skip it when step 3 found the repo current.
1. **Find the audits.** Read the `CHANGELOG.md` entries of every version above the repo's stamped version, up to
   the target. A `## Unreleased` block counts as the next version. A version that adds an audit carries one line in its
   entry under the `breaking:` line, `audit: <name> (<where its procedure is>)`. Collect them all and run each. A repo
   upgrading across several versions runs every audit of every version it crosses, once.
2. **v62's audits are two** (the version after v63 adds a third, the owner board route): `audit: brain
   (references/upgrade.md step 4u)` and `audit: tests (scripts/audit_tests.py)`.
   - *Brain.* Run 4p and then 4u on the repo's brain, for **every** repo whose range holds the line. That includes a repo
     already stamped v61. A repo whose v61 upgrade ran 4p, or ran nothing of the audit, gets 4u now, not by hand later. 4u
     acts inside the upgrade. What it leaves over (the pages it listed as unsure, a brain too large to finish in one
     session) is a finding.
   - *Tests.* Run `python <SKILL_DIR>/scripts/audit_tests.py <repo-root>` (read-only: it runs and times no test).
     Put its output in the report. A repo with other test conventions lists them in `<home>/test-audit.json` (the script's
     header says how). Output saying that no test file was found is not a clean result: ask which conventions the repo
     uses. The suite's wall time is not measured: ask the operator for it if it is not known. Each area with files over
     the limit is one finding (split them by area or concern). Fixtures over 1 MB are one finding (slim them, or keep a
     named one that needs its size).
   - *Test output* (`audit: test output (scripts/audit_tests.py)`, v79). The same `audit_tests.py` run reads the repo's
     test runners (its "runners" lines). Each `RUNNER NOISY` (a pass line per test) and `RUNNER EXIT` (no non-zero exit)
     is one finding: a proposed order to bring that runner under (p). Decide a `RUNNER NOT DECIDABLE` (a script, an npm
     test script) by one run of the suite. Save its output to a file. Then read the file and the exit code.
     `runners: none found` is reported as that and asks which runner the repo uses, never as clean.
   - *Owner board route* (`audit: owner board route (references/upgrade.md step 4s)`). A repo that already has
     `<home>/board/` and no `board-route.json` is asked 4s's question now: own board (nothing changes) or a hub. A repo
     with no board gets 4s's whole step anyway.
   - *Writing* (`audit: wording (scripts/wording.py)`). Run `python <SKILL_DIR>/scripts/wording.py --sweep <home>`
     (read-only). It lists the files a sweep may reword, each with its count of flags: the open and parked orders, the
     brain pages and `RESUME.md`. It also reports where `<home>/wording.md` collides with the glossary.
     - The result is not a finding for item 3. It is asked only on its own card.
     - If there is nothing to reword, ask nothing, and still report a collision in the upgrade report.
     - Otherwise ask once, on an owner-board card of its own. The card holds the counts, the output as `--details`,
       and these options: `sweep="Bring it up to speed*" report="Report only" skip="Skip"`.
     - On `sweep`, open one order with these terms:
       - reword only the listed files that have flags, one at a time, by `references/writing.md`
       - show each diff, and before the next file read the new text back against the old
       - before a file is accepted, a second agent, which did not write the text, compares old and new
       - keep each meaning (a sentence in doubt stays as it is)
       - offer a starter `<home>/wording.md` (a `term | meaning | do not write` table) only when there is none, and
         never overwrite one
       - the never-list is a term of the order, so that it reaches the worker. A sweep never touches these:
         - resolved orders, landed or dropped slices, standing rules and quoted words
         - product code and docs
         - any `CLAUDE.md` text outside the gitos block
         - board data and intake files.
     - On `report`, put the output in the upgrade report. On `skip`, do nothing.
3. **One card, never silence.** Turn the findings into proposed work-orders: a title, the evidence with its counts, and what
   the order would do. Put them on ONE owner-board card, group `decision`:

   `python <home>/board/board.py add-decision "<N> orders proposed by the v<target> audits" "<one numbered line per
   proposed order>" open_all="Open all as orders" park_all="Park them all" pick="Open some (say which in the note)"
   decline_all="Decline all" --group decision`.

   A decision card has one set of options, so the choice per order goes in
   the note. Nothing is created before the answer. Record the answer in the ledger before acting.
   `orchestrator/authoring.md` writes the opened ones as orders, and the parked ones are written as parked orders with
   their trigger. Then close the card with the outcome. No finding: no card, and the report says what each audit looked at and found. An
   audit that could not run is reported as that (discipline (i)), never as "nothing found".

**4r. Consolidate the backlog (once, on the upgrade to v58).**
List every open order, parked order and loose end. Group them by scope of work (the same subsystem, the same files).
Propose a smaller set to the operator:

- follow-up and "part 2" orders folded as slices into the order that owns that scope (or one order per scope)
- items already fixed closed with the commit named
- everything left given an explicit finish order.

Report `N open before -> M after`. Nothing changes without the operator's word.

**4p. The brain: front matter, written descriptions, the generated index, no log (v61).**
Skip when the repo has no `<home>/brain/`. The brain's front matter is the source of truth and `wiki/index.md` is
generated from it (`references/brain-schema.md` §3-4). Run the home copy of `brain_lint.py` on `<home>/brain`. A page
without `type`, `description`, `status` and a dated `updated` is reported under `schema`. For each such page add the
front matter:

- `type` from its directory
- `status: active`
- `updated` kept from the page's own date (a decision page is a record: keep its `decided` date as `updated`, and a
  hand-written `maps_to` becomes `rests_on`)
- a `description` that **you write by reading the page**.

The description is one line of at most 140 characters naming the situation in which to read the page ("Read this when
changing X: it keeps why Y was rejected"). A description is never derived by a script, and never the page's title, its
first line or a shortened first sentence. An index of those lines does not say when to read anything. The lint reports
`placeholder-description` for a description that:

- is empty
- ends in `:`
- has an unbalanced bracket or quote (a cut line)
- opens `Read this when you need <title>:`
- equals the page's title or first line.

Rewrite each one it names from the page. A repo that already took this step with placeholder lines gets the same rewrite
from 4v. 4v runs 4p and 4u for a repo stamped v61 whose canary reports `brain-schema` items or `brain-upgrade-diary`.
Then run `brain_lint.py <home>/brain --write-index` to generate the index (it replaces the hand-kept one). An index over
200 lines / 8 KB is an error that names the longest descriptions. Delete `wiki/log.md` (git keeps it:
`git log -- <home>/brain`). Do not commit yet: step 4u audits the pages, then commits once.

**4u. The brain audit against the write test (v62's `audit: brain`, run by 4v).**
The audit is part of the upgrade, not the operator's chore. Skip when there is no brain. An old brain is mostly pages
that restate an order, the code or the git log. So apply the write test (`brain-schema.md` §1) to every page now, while
the upgrade is open. List the pages and `wiki/` size first. Read a brain of about fifteen pages yourself. Split a larger
one by directory (about ten to fifteen pages a helper). Give the helpers one written brief that carries the rules below. Run each
helper on a mid-tier model for this judgement, never the cheapest. Each helper returns one line per page: its verdict and the reason. Per page
the verdict is one of these:

- **keep**: passes as written
- **cut**: rewrite to only the content that passes (`updated` follows `brain-schema.md` §3, decisions included)
- **delete**: nothing passes
- **unsure**: kept as is and listed for the operator, never deleted on a guess.

What passes:

- the reason a design won over what was rejected and why each option lost
- a trap a later change would walk into
- a convention no single file shows
- a standing rule of the operator.

What fails:

- what was built (the code says)
- the history of events (git says)
- an order's own adjudication
- a catalog of files or tools
- a restatement of a reference doc.

A page named `engine-upgrade-v<N>` narrates one upgrade, which git and the CHANGELOG hold. Delete it unless it holds a
why, a rejected option or a trap. That content counts only when git and an open order do not hold it. In that case, cut it to that content and rename it
for that content.

Two rules before a deletion:
1. **Grep the order or orders a page cites for its why, its rejected options and its traps before deleting it.** A
   resolved order that holds them is no reason to delete them (`brain-schema.md` §1). Where no **open** order holds them,
   or one lacks them, the page is **cut** to that content, not deleted.
2. **A decision the operator made in conversation and recorded nowhere else** passes the test by definition. Examples
   are a standing rule, a product direction and a strategy model. Git and the open orders do not hold such a decision.
   Cut its narration. Keep the decision and its reasons.

Then run `brain_lint.py <home>/brain --write-index` again (the index is generated from what is left) and
`brain_lint.py <home>/brain --check`. The lint must report no `placeholder-description` and no `upgrade-diary` page,
except one the audit kept as unsure. Name that page in the report. Commit the brain in the repo's own commit, together
with 4p. Report the pages kept, cut, deleted and unsure (the unsure ones by name, with the reason).
Report the size of `wiki/` before and after in bytes. Nothing is asked of the operator beyond the unsure list.

**4q. The one offer round.**
Run `python <SKILL_DIR>/scripts/offer.py <repo-root>` **last in step 4**, after the data migrations, the home tools and
the audits of 4v. Every question is then computed against the repo as upgraded. It asks each subsystem's own check which
opt-in is still unanswered:

- model optimization has no recorded preference
- lenses have no `lenses.json` and a lens exists
- federation has something to offer
- a legacy register is unanswered
- the harness audit holds removal candidates
- ccusage is not installed, npm is, and this machine has no answer yet.

It prints **one question batch**, or **nothing** when nothing is unanswered. **If it prints nothing, this step is over:
say nothing.** It writes nothing itself. A line `offer: X not read (reason)` on stderr means that check could not run and
its question was not asked. Report that line, and never treat it as an empty offer.

When it prints, pass `questions` to `AskUserQuestion` as-is, in the groups `calls` names. A call takes at most four
questions. The groups are still one round, so nothing runs between them. **Never render the choices as a prose list
and wait for a typed reply** (`--text` is for a harness with no question UI). Then, per answered question, run exactly
the commands its entry's `apply` names for the chosen label. A question left unanswered runs the entry's `if_unanswered`
(model optimization: `skip`, recorded as off) and nothing else. Read `follow_up` for what a chosen option leads to. It can
be the lens pick, federation's group pick and exposure flags, or the drain after a register import.

**An answered question is never asked again**, because a question exists only while its store lacks the answer. The
stores are `model-optimization.json`, `lenses.json` and the `<!-- legacy: ... -->` line in the list header. Declining federation stores
nothing, by its own rule, so it is computed fresh each round. The harness popup is computed from the audit. The answers
are the operator's alone. A repo that came back federated because somebody asked for a directive refresh would have
spent a consent nobody gave.

**5. Stamp the new version.**
Write the skill's `ENGINE_VERSION` back as the repo's `engine_version`: `<home>/brain/.brainmeta.json` (`engine_version`
field) for a repo with a brain, else `<home>/HANDOFF.md`. Then run `python <SKILL_DIR>/scripts/ledger_index.py <home>`
(the board header names the stamp). A repo with a brain also runs `brain_lint.py <home>/brain --write-index`. The `VERSION` file may read `99` or, from release 100, `1.00` (`1.07` is 107, `2.00`
is 200). The stamp is always the integer (`100`), so stamps from before and after the change compare directly.

**6. Record a decision only if there is a why.**
The from→to versions, the adopted directives and the re-pointed pointers are in the stamp and in git, so they are not a
brain page. Add a decision page, with front matter, only for a choice that passes the write test
(`brain-schema.md` §1). Such a choice is a rejected option, a trap or an operator decision. No log line: the brain has no log.

**7. Report.**
Show the `git diff` of what changed. That is the re-pointed pointers, the stamp, any decision page and any
`<home>/tools/` copy that was newly copied **or refreshed**. Name each refreshed tool. Say that the prior bytes are in
git. Also report each part of the `ledger_migrate.py` result explicitly:

- the `not-now:` moves and anything `LEFT`
- converted orders, and skipped orders with their reason
- `work-orders/history/` removed.

## What it never does

- It never relocates or renames the home (`.pipeline/` and `outputs/debug/` stay where they are).
- It never edits a downstream product's domain profile or project state. A wrapper (the product's own engine-sync bridge,
  e.g. a `BRIDGE.md`) owns that and calls this procedure for the engine part.
- It is the only copy of the upgrade logic. Wrappers reference it. They do not duplicate these steps.
