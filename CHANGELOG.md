# GitOS engine — CHANGELOG

One entry per `VERSION` bump (the integer in `VERSION` at the repo root is the engine
version; each bump adds exactly one entry here, newest first). An entry is its header, its `breaking:` line, an `audit:` line for each audit the version adds and one
line per change naming its order (`- Owner board in every home (WO-122)`); the detail is in the order file and the release commit.

**Bump rule.** `VERSION` increments by +1 on any change to engine *directives* (the
behaviour-governing payload: `SKILL.md`, `references/`, scaffold/upgrade behaviour). Pure
doc/cosmetic edits don't bump. (Rule pinned by WO-002.)

**Size.** At each release, an entry more than 30 versions old keeps its header, its `breaking:` and `audit:` lines and one
short line naming its orders; the detail is in the order files and the release commits (WO-124's test holds the file under
30,000 bytes). Operator decision, 2026-12-09.

**`breaking:` flag.** Each entry carries `breaking: yes` or `breaking: no`. A version is
`breaking: yes` if adopting it requires a downstream repo to take migration action *beyond*
a clean directive adoption — it changes or removes an existing directive, contract, gate, or
profile-facing interface, so an un-migrated repo would behave incorrectly. `breaking: no` =
additive (new directives/capabilities that don't invalidate existing ones). The `upgrade`
flow reads these flags: an upgrade crosses a breaking boundary iff some `breaking: yes`
version exists in the range `(min_compatible_engine, target_version]`.

---

## v97 — 2026-12-15
breaking: no

- Board: Settings -> Managed sessions has a "Delegate builds to sprints" checkbox on the Orchestrator row (`delegate: sprint` in `managed-defaults.json`); a sprint the orchestrator launches passes no model or effort flag, so it runs on the `sprint` row's pair (else the built-in) unless the operator names one for that launch; BOARD_VERSION 41 (WO-240)
- Stop hook: a board card with an answer that is not closed, or an open owner action, blocks the end of a turn and is named at every prompt until it is acted on and closed; read through the board's read-only `summary`, never locking an answer; hub homes by their tab (WO-241, from a federated repo's proposal)

---

## v96 — 2026-12-14
breaking: no

- Canary: the landed-order check no longer counts a merge of an order into another order's branch (`Merge wo-N into wo-M`) as a landing; a merge `into` any other branch still counts. An open order that is parked or says `pending:` is not reported as landed-not-resolved (the `order-pending` advisory still lists it), and the finding names `pending:` for an order landed in part. The skip works in a repo's home copy of the canary, which reads the ledger tool from the installed skill (WO-239, from a federated repo's proposal)

---

## v95 — 2026-12-14
breaking: no

- Stop hook: advisory findings (stale RESUME, stamp skew, reapable worktree, memory keeper, seam, delegate, capacity) no longer re-open a finished turn; they reach the model at the operator's next message; a blocking ask re-opens at most once per message; a stale RESUME alone asks only for a refresh (WO-236)
- RESUME: a counted `## Owed` list of single-item records opens the file, edited one record at a time instead of replaced wholesale, read back by a fresh window before new work; expired lines deleted; canary `resume-owed-shape` gates a buried or malformed record, `resume-owed-missing` advises a RESUME without the section; evidence in the order (WO-237)
- Canary: the landed-order check reads every merge message form orchestrators write (`Merge WO-NNN`, `Merge wo-NNN: ...`, `WO-NNN: merge wo-NNN`), slices and merges into a branch excluded (WO-238)

---

## v94 — 2026-12-09
breaking: no

- Side assessor: verify-ruling sends a ruling to the owner only for an owner card still open (WO-227)
- Owner board: a long nav label is cut with an ellipsis and a long table cell wraps inside its card (WO-228)
- Owner board: a note-only answer, once read, still lets the owner pick an option; BOARD_VERSION 40 (WO-229)
- Owner cards open with one plain sentence of what changes for the owner; `new_card` warns on one that opens with ids (WO-230)
- `sprint_log.py wait-stop` reads only the current run, takes `--since now`, refuses a future time and follows every live sprint with `--all-live` (WO-231)
- `gitos-sprint.py --resume ID` relaunches a stopped sprint under its own id; an unexpected stop posts a card (WO-232)
- `worktree.py land` refuses only on what the branch touches: main's RESUME prose and unrelated dirty files no longer block it (WO-233)
- An outside party's message is kept verbatim as a source page on receipt; a paraphrase is marked as one (WO-234)
- Repo views build on the kit by rule; an order that adds one cites it; canary advisory `board-view-off-kit` (WO-235)

---

## v93 — 2026-12-09
breaking: no

- Owner board: a sprint reads stopped when a stop or error follows its latest start, so notes after the stop line no longer make a finished sprint stale; BOARD_VERSION 39 (WO-226)

## v92 — 2026-12-08
breaking: no

- Rotation: a worktree of an open order this window owns with uncommitted or untracked files holds a managed or sprint rotation; read from git, not lifted by the defer cap (one board card past it), ended by `rotate now` (WO-224)
- Rotation: with no live `background_tasks` list, a checkpoint `subagent` row with no hand-back holds like a live subagent, under the same cap and `rotate now` (WO-225)

## v91 — 2026-12-08
breaking: no

- Canary and loose ends read every `## Implementer notes` section, so an adjudication under a later one counts; one notes section per order, a later worker appends `### Worker N` (WO-218)
- Rotation inventory: the worktree column takes a name or a path; a short name resolves through `git worktree list` (WO-219)
- Side ruling header: it ends at its last key=value (`read=<sha>`); the refusal names the rule (WO-220)
- `compact_restore.py now` prints the local time with its offset; RESUME `Refreshed:` takes a time and zone, and an advisory `resume-stamp-skew` fires past 15 min of skew (WO-221)
- Optional `parallelism` (2..8, orchestrator row of `managed-defaults.json`): a turn-end advisory names ready slices while fewer builders run (WO-222)
- Optional `delegate: sprint` (orchestrator row): a managed orchestrator sends builds to sprints; `sprint_log.py status` summarizes them; a builder running in its own window gets a turn-end nudge (WO-223)

## v90 — 2026-12-07
breaking: no

- Brain index: over its cap (200 lines / 8 KB) it splits into `wiki/index/<type>[-N].md` sections listed by a short `wiki/index.md`; under the cap it is unchanged (WO-217)
  - Each generated file is checked for its cap and for drift; a part over the cap within one letter is still an error
- Worktree land: a conflict in a section file is a generated file, regenerated and committed (WO-217)

## v89 — 2026-12-06
breaking: no

- Rotation: the first and second compactions are survived; after the second, at 75 % of the compaction window, a window rotates (plain: an offer; managed and sprint: the driver) (WO-215)
  - The window: the driver's `--autocompact`, `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, `rotation.window_tokens` in `upkeep.json`, else 400000
- Stop hook: a plain orchestrator window is told when an order resolves with nothing in flight, a seam to rotate at (WO-215)
- Rotation wording aligned across the sprint, assessor and driver docs; board hint updated; BOARD_VERSION 38 (WO-216)

## v88 — 2026-12-05
breaking: no

- Owner board: a Proposals view (federated repos only) lists incoming and outgoing federation proposals as metadata (WO-212)
  - Accept and Decline on an incoming one are owner actions (`intake-accept`, `intake-decline`) the orchestrator carries out; BOARD_VERSION 37
- Canary: an open intake action is worded as a proposal in `owner-action-open` (WO-212)

## v87 — 2026-12-04
breaking: no

- `upkeep.py`: of the harness memory folder only `MEMORY.md` counts in a role's start-up total; its other files count in the on-demand total (WO-210)
- `waiting.py`: the board source reads a home given as a relative path (WO-211)

## v86 — 2026-12-04
breaking: no

- Board Run assessment starts the assessor through the supervisor; the Managed windows card's model and a new effort setting apply in both modes (BOARD_VERSION 36) (WO-208)
- `upkeep.py`: a role's start-up total excludes linked topic pages; they count in an on-demand total with its own budget `ondemand_chars` (WO-209)

## v85 — 2026-12-04
breaking: no

- `canary.py`: RESUME holds state once (size, long line, foreign section, carried log, duplicate line), start-up budgets, rule review dates; the memory-model lexicon (WO-202)
- Managed and sprint windows rotate past 110 % of their window when no compaction came; context logged; a manual `/compact` counts (WO-204)
- `upkeep.py`, the memory keeper: entry keys, `check`, `plan`/`apply`/`verify`, one decision card per row taken with `claim()`, compile to lessons, triggers, `migrate`; `references/upkeep.md` (WO-203)
- `worktree.py land` renumbers a loose-end id that collides across branches and its references (WO-205)
- `sprint.md`: what `sprint-guard.json` holds and what an edit during a sprint does (WO-206)

## v84 — 2026-12-04
breaking: no

- Owner board: Local model runs show their mode (visible / headless); a managed window shows `rotation deferred`; an empty Context window reads from the server (BOARD_VERSION 35) (WO-201/S1, L41, L43, L45)
- RESUME template and the sprint state file carry an empty `## Background inventory` table; `local-model.md`: a run started from a session needs `--detach` or a window (WO-201/S2, L42, L44)
- Selftest: the WO-199/R7 close gate waits for the "closed by" log note; steady under load (L46)

## v83 — 2026-12-03
breaking: no

- `local_dispatch.py`: context size from the machine settings, windows below the 66000 floor refused, `context-full` and `server-lost` end states (BOARD_VERSION 33) (WO-198)
- `local_dispatch.py`: local runs open in a visible window like a sprint (`--headless` keeps `claude -p`); quiet replies, explicit acceptEdits, operator settings cannot change the request (WO-199 R1-R3)
- `local_dispatch.py`: the effort shown matches the effort sent; the window size is read from the server on any engine (WO-199 R4-R5)
- `local_dispatch.py`: edits to the main checkout denied; a done window closes after `close_when_done` s (default 10, board Settings, BOARD_VERSION 34) (WO-199 R6-R7)
- Managed and sprint orchestrators never rotate over a live subagent: deferred rotation, background inventory, re-dispatch in the next window (WO-200)

## v82 — 2026-12-02
breaking: no

- `canary.py`: an advisory `board-stale` when the owner board answering on its configured port serves a lower `board_version` than the home's `board.py` BOARD_VERSION, so a stale board gets restarted (L38)
- `local_dispatch.py`: an opt-in local-model implementer, run as a headless process on a server of the operator's own (settings, Test, dispatch, status, stop) with its own selftest areas; off and invisible without a config file (WO-192/S1)
- Owner board: a Local model card under Settings -> Models (off by default): server, model, thinking, tier, slots, write-only key, Test, runs list with log tail and Stop; all through `local_dispatch.py` (BOARD_VERSION 31) (WO-192/S2)
- `local_dispatch.py set --unset KEY` removes a machine setting (max_turns, timeout_s, any key) so its built-in default applies again; unknown keys are refused; `settings --json` lists defaulted keys (WO-192/S4)
- Owner board: the Local model card's Max turns and Timeout fields clear to the built-in default (blank field saves as `set --unset`, shown as `default (N)`, audit `default`) (BOARD_VERSION 32) (L40)
- Owner board: Settled with the assessor lists every ruling in the rulings record (sign-offs and decisions), on every card tab and a hub's repo tab; Override where it applies (BOARD_VERSION 30) (WO-197)

## v81 — 2026-12-02
breaking: no

- Owner board: the server's listen backlog is 128, not 5, so a page's module requests are no longer refused when the board is busy (a blank page with no state request) (BOARD_VERSION 29) (WO-196)
- Owner board hub: Managed windows and Settings follow the selected repo (`?tab=` on `/api/settings/<section>`; a repo's own windows, defaults and consent cards; machine-wide fields named) (WO-191)
- Owner board: when the sprint reader fails the Managed page says the sprint state is unknown and refuses Run assessment with the reason, never reading it as no sprint (BOARD_VERSION 26) (WO-193)
- Canary: `awaiting-stale` and `slice-stale` count age in local calendar days (a commit date was UTC against a local today, one day short in the evening west of UTC) (WO-194)
- Owner board: hub all-view row counts each repo's orders awaiting accept; Managed settled link carries the repo's tab; lenses settings pass the resolved home (legacy `outputs/debug`/`.pipeline`/`docs/agents` home missed) (BOARD_VERSION 27) (WO-195)
- Owner board: `ensure` names both versions and says to restart when the running board serves an older BOARD_VERSION than its board.py on disk; `/api/identity` now carries `board_version` (BOARD_VERSION 28) (WO-190)

## v80 — 2026-11-30
breaking: no

- Side assessor starts quiet at every side launch, an incoming ask or ruling message does not wake it, and its Managed windows card has the Quiet / Wake button (WO-188)
- `audit_tests.py` no longer reports a generic `*_runner.py` without an entry point and test use, and skips vendored and site-packages trees (WO-189)

## v79 — 2026-11-30
breaking: no
audit: test output (scripts/audit_tests.py)

- Discipline (p): a test run prints failures and one closing line, its exit code is the verdict, and nobody truncates it; `audit_tests.py` reads a repo's test runners for a pass line per test or an exit that cannot fail (WO-185)
- Side assessor: the managed assessor runs in side mode beside sprints, rules on asked questions over cross-session messages, records rulings, and gets a session-family prefix from the canary; upgrade step 4x moves a hand-run practice onto it (WO-180)
- Lenses read the global library in the dev repo; Settings page polish (WO-177)
- Sprint state ignores a trailing note after the last log line (WO-179)
- Follow-ups of WO-177: docs for the new Settings features, `context-measure.json` ignored, unused harness keys dropped (WO-181)
- Board sidebar: card tabs nest under Decisions (WO-182)
- Board: an order awaiting acceptance gets owner Accept and Send back actions, an acceptance section in its drawer and a sidebar count; canary advisory `awaiting-stale` (WO-183)
- Selftest prints failures only (WO-184)
- Selftest gates: a fixture date that no longer ages into drain-stale, and browser waits that poll instead of sleeping (WO-186)
- A sprint whose driver died without an end record reads as dead, not running (WO-187)

---

## v78 — 2026-11-29
breaking: no

- Managed orchestrator and assessor windows: rotation, "rotate now", quiet mode, saved defaults; the restore hook adds `startup` and `UserPromptSubmit` (WO-173)
- The owner board's Settings tab: lenses, models, managed sessions and windows, context cleanup, federation, harness (WO-174)
- Current model aliases and native-1M ids count as a 1M window; the default model is `opus` (WO-175)
- Settings layout, model select, federation group picker; the board's scripts start with no console window (WO-176)
- Canary advisory `unrouted-dispatch`: dispatches without model and effort, including sessions rooted outside the repo (WO-178)

## v77 — 2026-11-28
breaking: no

- The canary's landed check skips any slice branch, revisions included (`wo-NNN-s3r1`): its merge no longer reads as the order landing (WO-172)

## v76 — 2026-11-28
breaking: no

- A sprint's `--window` console closes when the sprint exits 0 and stays open on any other exit (WO-171)

## v75 — 2026-11-28
breaking: yes

- Board UI polish: long decision options and completion strips wrap; the graph fits a large ledger; UI-lens fixes (WO-158)
- The orchestrator launches a requested sprint in its own PowerShell window with Claude's install folder on PATH (`gitos-sprint.py --window`) (WO-159)
- Sprints view: two-line order rows, a Not running section; a sprint's Stop is a board control, no longer a decision card (WO-160)
- Sprint launch preflight refuses a bad slice set; `sprint_log.py wait-stop` watches for a stop (WO-161)
- Windows path case: the project key and tests compare paths case-insensitively (WO-162)
- Sprints view is one list with expandable rows (WO-163)
- The local System One model is retired: the drain runs on a dispatched helper; `system-one.json` is retired by the migration and the removed commands refuse (WO-164)
- Lettered slice ids (`S9b`, between S9 and S10) are read, sorted and referenced everywhere (WO-165)
- Hooks run `py -3` (or the absolute interpreter), not a bare `python`; sprint preflight checks hook python and claude; a PATH-length advisory (WO-166)
- The migration renames only a legacy `landed: vN`, never `landed: <sha>` (WO-167)
- The canary finds a hook by its bootstrap text, whatever interpreter runs it (WO-168)
- Board follow-ups: Live pill centred with a border, readable large graph, legible disabled buttons, aligned Sprints rows, the Pending chip (WO-169)
- Open owner actions are named on compact, clear and resume, and by a canary advisory past 15 minutes (WO-170)

## v74 — 2026-11-27
breaking: yes

- Owner board as a realtime web app (live views, owner actions, Awaiting accept, repo views, hub overview); `local/*.html` pages retired, see `references/owner-board.md` -> *Migrating a page* (WO-153)
- Parallel sprints follow-ups: review findings and live-run notes from WO-150 (WO-152)
- Sprint transcript path follows the CLI's real project-log encoding (WO-149)
- Brain or RESUME: one short test, and RESUME notes that expire (WO-154)
- A tier names a range of model/effort pairs, picked by the work (WO-155)
- System One docs: the helper is the default, the local model an option (WO-156)
- System One script texts: the helper is the default (WO-157)

---

## v73 — 2026-11-24
breaking: no

- Parallel sprints in one home: named sprints (`--id`) in their own worktrees, order claims, `worktree.py land` under one merge lock, one exclusive sprint at a time, per-sprint Stop card, stuck cap and board routing, an edit guard on other trees (WO-150)

---

## v72 — 2026-11-22
breaking: no

- Sprint guard gains `settle_s` (wait before the after-close guard) and `busy_max_s` (a repo's `sprint/BUSY` lease defers a rotate or file-stop close); a lease left behind is spent, archived and reported (WO-148)

---

## v71 — 2026-11-22
breaking: no

- New role, the assessor: operator-started, read-only, judges whether the work serves the goal; asks the orchestrator by direct message; durable reports in `<home>/assessments/`, one board card (WO-147)

---

## v70 — 2026-11-22
breaking: no

- Sprint state in `sprint/STATE.md`, never RESUME (folded by the next normal window); sprint-aware Stop hook; optional repo guard command, `guard-failed` (WO-146)

---

## v69 — 2026-11-21
breaking: no

- Sprint session is silent: every reply is the role marker line alone, the last before a stop or rotation adds the one-line reason; the start prompt asks for it and a rule tag pins it (WO-145)

---

## v68 — 2026-11-21
breaking: no

- Board: `BOARD_VERSION` 5 so every home's `board.py` refreshes on upgrade; a gate pins the board's content to its version (WO-142)
- Sprint order eligibility: `--orders` allowlist; without it only orders marked `sprint: ready`; six repo-agnostic criteria, an ineligible order is skipped; a repo's declared `worktrees.json` branches count as progress (WO-143)
- `references/orchestrator/sprint-prep.md`: "prepare for sprint" in a normal window settles in-flight work, records the repo's operator-only rules, marks orders ready and hands over the command (WO-143)
- Sprint driver refuses a malformed input it reads and reports it back (RESUME "Sprint refused" note; canary `sprint-mark-unknown`, `worktree-layout-unparseable`); the order template's role line no longer carries heading text (WO-144)

---

## v67 — 2026-11-21
breaking: no

- Sprint mode: `scripts/gitos-sprint.py` runs open orders unattended in a visible session that rotates after two compactions; `--autocompact` (500k), `--effort`, `--model`; a sprint log and Stop card on the board's `sprint` tab (WO-137, WO-139)
- `references/orchestrator/sprint.md`: in a sprint the orchestrator accepts its own verified landing (two pinned safety rules), commits only, never pushes, stops on any outward action (WO-138)
- Board rule: a single question while the operator is in the window is asked in chat; plans, sends, `claim()` approvals and anything asked while away stay cards (WO-140)
- `dispatch_guard.same_model` treats a context suffix (`opus[1m]`) as the same model (WO-139); CHANGELOG line length, sprint log command named in `sprint.md` (WO-141)

---

## v66 — 2026-11-20
breaking: no

- `scripts/cost_report.py`: on request, a repo's session spend split into orchestrator and workers by model, the costliest workers and the dispatch pairs; dollars approximate, shares exact (WO-134)
- ccusage offered once per machine in the offer round (install, no: gitos's own report, later); never installed unasked (WO-134)
- Worker turn cap: one cap-only `gitos-implementer` agent definition (`maxTurns` 150, hand back by about 120), laid by scaffold / upgrade step 4w and usable from the next window;
  model and effort come from the dispatch; canary advisory `agent-no-turn-cap` (WO-135)
- Per-slice worktrees `wo-NNN-sN`; `select` matches a full model id to its alias (it refused every routed dispatch); system_one scope finds slice branches; unpriced workers listed first in cost_report (WO-136)

---

## v65 — 2026-11-20
breaking: no

- Dispatch guard mapping floor: with model optimization on, a pair no tier uses, or a worker at or above the lead's pair, is refused with no receipt and no new setting; a repo whose dispatches use unlisted pairs must list them in its mapping (WO-133)
- Canary: RESUME lines copying a model, effort or cap beside workers/agents/dispatch, and `Per <rules page>:` lines, are `resume-standing-rule`; `rules-page-oversized` past about 10 KB core / 12 KB topic; advisory `resume-topic-pages` (WO-133)
- Stop reminder: a stale RESUME while an order has an open slice asks only for a RESUME refresh, never the resolution (WO-133)
- `federation file --supersedes ID` / `--withdraw ID`: a sender marks its own earlier proposal in the target's intake; listed apart as not live (WO-133)
- Directives: resume and handoff carry state, never rules; core rules page plus topic pages (brain-schema.md); a worker runs in the foreground and hands back once (WO-133)

---

## v64 — 2026-11-18
breaking: no
audit: owner board route (references/upgrade.md step 4s)

- Owner board hub: a repo routes to one central board (`board-route.json`) and works in its own tab (WO-132)

---

## v63 — 2026-11-18
breaking: no

- The owner board loads a repo's own boards (WO-131)

---

## v62 — 2026-11-18
breaking: no
audit: brain (references/upgrade.md step 4u)
audit: tests (scripts/audit_tests.py)

- Upgrade step 4v audits the repo against what the crossed versions introduced (WO-130, WO-129, WO-125)

---

## v61 — 2026-11-17
breaking: yes (the INDEX becomes a generated board; `ledger_migrate.py` lays it, moves hand-written sections to RESUME.md and deletes `footprints.md` and the per-order `log.md` files)

- The INDEX is the board and nothing else; footprints and per-order logs retired (WO-124, WO-126, WO-127, WO-128)

---

## v60 — 2026-11-17
breaking: no

- Note boxes grow with their text (board) (WO-123)

---

## v59 — 2026-11-17
breaking: yes (the Artifact owner board is removed; every owner approval moves to the local board, which `/gitos upgrade` step 4s builds)

- A local, durable owner board in every home (WO-122, WO-121)

---

## v58 — 2026-11-16
breaking: yes

- An order finishes what it finds (WO-116, WO-117, WO-120, WO-119, WO-118)

---

## v57 — 2026-11-16
breaking: yes

- One "not now" list (WO-115)

---

## v56 — 2026-11-16
breaking: yes

- The discipline layer is first-class again (WO-114, WO-112, WO-113)

---

## v55 — 2026-11-16
breaking: no

- Small engine fixes (WO-111)

---

## v54 — 2026-11-16
breaking: yes

- Work orders with two or more slices are folders (WO-110)

---

## v53 — 2026-11-16
breaking: no

- Fix: a fresh declared worktree is in flight

---

## v52 — 2026-11-15
breaking: no

- Fix: an integration checkout is never reapable

---

## v51 — 2026-11-15
breaking: yes

- A suggested loose end lives in the drain pile only

---

## v50 — 2026-11-15
breaking: yes

- System One drains the loose-ends list and does nothing else

---

## v49 — 2026-11-15
breaking: yes

- System One works the loose-ends drain, and only out-of-pass work

---

## v48 — 2026-11-14
breaking: no

- A loose-ends list, drained at the seams (WO-093)

---

## v47 — 2026-11-14
breaking: yes

- System One is opt-in per repo (WO-092)

---

## v46 — 2026-11-14
breaking: yes

- Migration: Lenses are now off unless a repo has `<home>/lenses.json` with `enabled: true` (WO-084, WO-090, WO-091)

---

## v45 — 2026-11-12
breaking: no

- The owner board copies only what is new (WO-083)

---

## v44 — 2026-11-11
breaking: no

- Nothing saved for later gets lost (WO-079, WO-080, WO-081, WO-082)

---

## v43 — 2026-11-02
breaking: no

- After a compaction or a clear, the agent re-reads its directives in full (WO-078)

---

## v42 — 2026-11-02
breaking: no

- One worktree per work order, and nothing lingers after it lands (WO-077)

---

## v41 — 2026-11-02
breaking: no

- The engine keeps its own state through compaction, and the orchestrator outranks every worker (WO-074, WO-076, WO-075, WO-073)

---

## v40 — 2026-10-30
breaking: no

- What the federated engines found, fixed (WO-071, WO-066, WO-067, WO-072, WO-068, WO-070, WO-069)

---

## v39 — 2026-10-29
breaking: no

- The removal popup works on a real repo (WO-065)

---

## v38 — 2026-10-29
breaking: no

- The first real v37 upgrade found the gaps, and this release closes them (WO-061, WO-064, WO-062, WO-060, WO-063)

---

## v37 — 2026-10-29
breaking: no

- The routing invariants gained mechanisms, and one store gained a boundary (WO-057, WO-055, WO-052, WO-053, WO-058, WO-059)

---

## v36 — 2026-10-29
breaking: no

- The session baseline is untracked by mechanism

---

## v35 — 2026-10-25
breaking: no

- Work-order documentation matches practice

---

## v34 — 2026-10-11
breaking: yes

- Session model and effort comparison

---

## v33 — 2026-10-11
breaking: no

- Optional repo-local model optimization

---

## v32 — 2026-09-01
breaking: no

- `brain_lint`'s stale check stops flagging record-dated pages

---

## v31 — 2026-07-31
breaking: no

- The adoption offer is asked with a PROMPT, not a paragraph

---

## v30 — 2026-07-31
breaking: no

- Federation — adoption becomes a mechanism instead of a directive (WO-043)

---

## v29 — 2026-07-31
breaking: no

- Federation — adoption: the four built stages become reachable

---

## v28 — 2026-07-29
breaking: no

- Federation — cross-file and intake

---

## v27 — 2026-07-29
breaking: no

- Federation — consult, the first federation capability

---

## v26 — 2026-07-29
breaking: no

- Federation — the canary category and the fleet view (WO-041)

---

## v25 — 2026-07-29
breaking: no

- Federation — the primitive, the opt-in, and groups (WO-040)

---

## v24 — 2026-07-17
breaking: no

- Record each commit's footprint in the ledger — visibility without judgement (WO-039)

---

## v23 — 2026-07-17
breaking: no

- A ledger section is a table UNION its prose, not a table XOR its prose (WO-038)

---

## v22 — 2026-07-17
breaking: no

- A commit is scoped to one work-order, the same way an edit is (WO-035, WO-031)

---

## v21 — 2026-07-16
breaking: no

- The canary reports a home tool copy that differs from the skill's (WO-034)

---

## v20 — 2026-07-16
breaking: no

- The canary identifies a work-order by a RULE, not by a list of forms (WO-033, WO-007)

---

## v19 — 2026-07-16
breaking: no

- `upgrade` never refreshed a home tool, so no tool fix reached any repo that had the tool (WO-032, WO-031)

---

## v18 — 2026-07-16
breaking: no

- The canary's work-order filename list was short by one form (WO-031)

---

## v17 — 2026-07-16
breaking: no

- Payload hygiene, made structural (WO-030)

---

## v16 — 2026-07-16
breaking: no

- Canary **external validity** (WO-029)

---

## v15 — 2026-07-14
breaking: no

- Durable context anchor (WO-028)

---

## v14 — 2026-07-13
breaking: no

- The canary system (WO-027)

---

## v13 — 2026-07-02
breaking: no

- Lens distribution model (WO-026)

---

## v12 — 2026-07-02
breaking: no

- Global lens library (WO-025)

---

## v11 — 2026-06-27
breaking: no

- Steering lenses (WO-023)

---

## v10 — 2026-06-27
breaking: no

- `upgrade` offers to pull the latest engine first (WO-022)

---

## v9 — 2026-06-25
breaking: no

- Post-landing revision loop (WO-021)

---

## v8 — 2026-06-23
breaking: no

- Implementer is operator-enterable (WO-020)

---

## v7 — 2026-06-22
breaking: no

- No-fork directive for the diagnostic role (WO-017)

---

## v6 — 2026-06-22
breaking: no

- Hardened orchestrator work loop (WO-016)

---

## v5 — 2026-06-20
breaking: no

- Two engine-directive changes (WO-011, WO-012)

---

## v4 — 2026-06-20
breaking: no

- Define the implementer as a fourth, dispatched role (WO-009)

---

## v3 — 2026-06-20
breaking: no

- Role-boundary hardening (WO-006, WO-007)

---

## v2 — 2026-06-19
breaking: no

- BRIDGE-aware upgrade (WO-005)

---

## v1 — 2026-06-19
breaking: no

- Baseline — the engine state at this repo's inception

---

