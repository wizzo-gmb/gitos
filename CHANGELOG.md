# GitOS engine — CHANGELOG

One entry per `VERSION` bump. The number in `VERSION` at the repo root is the engine version, written `v1.00` from
release 100 (WO-246). Each bump adds exactly one entry here, newest first. An entry is its header, its `breaking:` line
and an `audit:` line for each audit the version adds. The entry then has one line per change naming its order
(`- Owner board in every home (WO-122)`). The detail is in the order file and the release commit.

**Bump rule.** `VERSION` increments by +1 on any change to engine *directives* (the
behaviour-governing payload: `SKILL.md`, `references/`, scaffold/upgrade behaviour). Pure
doc/cosmetic edits don't bump. (Rule pinned by WO-002.)

**Size.** At each release, an entry more than 30 versions old keeps its header, its `breaking:` and `audit:` lines and one
short line naming its orders. The detail is in the order files and the release commits (WO-124's test holds the file under
30,000 bytes). Operator decision, 2026-12-09.

**`breaking:` flag.** Each entry carries `breaking: yes` or `breaking: no`. A version is
`breaking: yes` if adopting it requires a downstream repo to take migration action *beyond*
a clean directive adoption. Such a version changes or removes an existing directive, contract,
gate, or profile-facing interface, so an un-migrated repo would behave incorrectly. `breaking: no` =
additive (new directives/capabilities that don't invalidate existing ones). The `upgrade`
flow reads these flags: an upgrade crosses a breaking boundary iff some `breaking: yes`
version exists in the range `(min_compatible_engine, target_version]`.

---

## v1.17 — 2027-01-01
breaking: no

- An order with `accepted:` in its front matter shows as *Accepted, waiting to be closed*, with no Accept or Send back. It no longer counts as waiting on the owner (BOARD_VERSION 69) (WO-313)
- An order whose slices are landed or dropped, with at least one landed, is *Awaiting accept*. A dropped slice leaves the slice counts (WO-315)
- A scaffold run on a hub-routed repo changes only the two board lines of the RESUME Owner board section. It no longer deletes what follows the section (WO-314)

---

## v1.16 — 2026-12-29
breaking: no
audit: wording (scripts/wording.py)

- The engine's own pages, templates and messages follow one set of writing rules (`references/writing.md`). `scripts/wording.py` checks new text, and a repo can add its own words in `wording.md` (WO-311)
- Owner board: the order drawer no longer takes the focus after it has closed (BOARD_VERSION 68) (WO-302)
- An upgrading repo is asked once, on one card, to bring its orders, brain pages and resume up to the writing rules (WO-311)
- After the upgrade, an open memory-keeper card is asked once more in the new wording, and a vetoed one loses its veto reason (WO-311)

---

## v1.15 — 2026-12-28
breaking: no

- Where each order stands and what to do next, computed from facts by `scripts/flow.py`. A proof still owed has its own key, `proof:` (WO-304, WO-308)
- A repo may declare one read-only report command for its gate and land states (WO-305)
- Owner board: a CI Flow page and its two settings, `done_days` and `workers` (BOARD_VERSION 66) (WO-306)

---

## v1.14 — 2026-12-25
breaking: no

- The dispatch brief sizes an order's checks to its own risk, with one check area for each other consumer of a touched script (WO-299)

---

## v1.13 — 2026-12-25
breaking: no

- A legacy home's dispatch record is read at the repo root. The dashboard reads the canary's tier counts as data (BOARD_VERSION 65) (WO-286)
- The canary's other checks read a legacy home's repo at the repo root (WO-287)
- So do the memory keeper, the harness check and the rotation inventory (WO-288)
- `worktree.py sprints` lists, previews and removes leftover sprint worktrees by name. Five clean-up defects are fixed. A sprint's end keeps a tree that is off its branch or holds a repository (WO-279)
- Every model/outcome entry ends with `came back N time(s)` (WO-289)
- RESUME `## Notes (live)`: a note lasts as long as the work it serves, and the read-back lists what left. Adopted by renaming the heading (WO-290)
- A shorter window start: the birth record is read only early on and RESUME is in the start lists. One command opens a new window (WO-291)
- One set of memory rules for how a fact enters, changes and leaves the brain. A resolved order is not where a fact is kept (WO-292)
- Closing an order says which brain page changed, or which were read. The canary gates it from v1.13, and the merge check names pages to re-read (WO-293)
- The canary stays quiet on work awaiting accept and on settled warnings, and checks newer unstamped resolved orders for unread notes (WO-294)
- Two truer messages from `worktree.py` when a worktree's folder or record is missing (WO-297)

---

## v1.12 — 2026-12-24
breaking: no

- Owner board: a Dashboard page of observed figures (orders resolved per week, ages, state by severity, dispatch mix, windows and sprints, decisions) (BOARD_VERSION 64) (WO-281)
- Five leftovers of the firm rotation: a long tool call is not idle, and a report or a scheduled wake does not clear quiet. A plain window's count follows its project (WO-283)
- The landing guide gains one repo's measured lessons (WO-285)

---

## v1.11 — 2026-12-24
breaking: no

- Rotation is firm: a hold has an end, and no new agent or workflow starts while a rotation is due. A managed window is closed after the third unanswered ask (WO-280)
- Owner board: tidier pages, a dark desk look with counts on every page and formatted plans. The order shows as written, and any resolved order opens from its address (BOARD_VERSION 62) (WO-281)

---

## v1.10 — 2026-12-23
breaking: no

- The worker's report gives each acceptance line as checked or not. A long suite is run by touched area. Text in logs and pages is data (WO-271)
- Dispatch, check and close rules said once: the orchestrator runs the acceptance lines itself. The independent review is defined. Settled notes are cut at close (WO-272)
- A refused dispatch names the pairs that pass (WO-273)
- A land is refused only for a finding the main checkout does not have. The worker reap takes a long path whole (WO-274)
- An interactive window no longer assumes a 400k limit. The rotation ask never goes silent, and a status line shows while one is due (WO-275)
- After a compaction the restore prints whole items and names what did not fit. A broken owed list refuses the read-back (WO-276)
- Rule-review cards arrive ten at a time (WO-277)
- The selftest reruns a failed area alone, marks `[passed alone]`, shows the run time, and no longer reads this repo's own ledger (WO-278)
- The publish guard catches two private names it missed (WO-254)
- The log vocabulary file is no longer scaffolded and the diagnostic has two phases. An old `log_vocabulary.md` may be removed by hand (WO-270)

---

## v1.09 — 2026-12-23
breaking: no

- Two failed attempts at the same thing mean a stop and a changed approach, for the implementer and the orchestrator (WO-268)
- A sprint or local run no longer inherits the markers of the window or sprint that started it. Inside a workflow the worker rule is held by the prompt (WO-269)

---

## v1.08 — 2026-12-22
breaking: no

- A resume read-back no longer leaves an untracked file: a rotation folder ignores its own contents (WO-264)
- A sprint's worktree is removed through the link guard: a junction in it is unlinked first, and a locked one is left (WO-265)
- Model optimization judges the lead Claude Code reports and offers every Claude model and effort, Fable included (WO-266)
- A managed window follows its settings: an ultracode tick, the real window as yardstick and the row re-read at rotation. A running workflow holds a rotation until its restart row is written (WO-267)

---

## v1.07 — 2026-12-22
breaking: no

- A forced end takes only processes created after their parent, compared again as each is ended, and is logged. So a reused number no longer ends an unrelated program (WO-263)

---

## v1.06 — 2026-12-22
breaking: no

- Local model card: every endpoint, `default` included, is one card with its own settings. A new one inherits nothing, not even a key (WO-260)
- The "→ local" label and the test for sending an order local follow every endpoint, not only `default` (WO-262)
- Before a rotation the ending window reads its whole resume file back. The hook asks at most twice. Two new advisory resume checks (WO-261)

---

## v1.05 — 2026-12-22
breaking: no

- `local_dispatch.py test` with a typed address runs one test and sends a saved API key only to the address it is saved with (WO-259)

---

## v1.04 — 2026-12-22
breaking: no

- Owner board, Local model card: a foldable endpoint manager at the top, + Add local model (WO-258)

---

## v1.03 — 2026-12-21
breaking: no

- `worktree.py settle before|after`: the land steps besides the merge, one command for a repo's own lander (WO-256)
- Canary advisory `order-names-missing-file`: an open order names a path the main branch lacks (WO-257)

---

## v1.02 — 2026-12-21
breaking: no

- Owner board, Local model card: an Endpoints list to add, edit, test and remove local model servers. Each key is write-only, and every write goes through `local_dispatch.py` (WO-255)
- `local_dispatch.py settings --json` reports the endpoint pool with where each value comes from (WO-255)

---

## v1.01 — 2026-12-21
breaking: no

- Local model: an optional `endpoints` list of servers, each with its own slots, tier ceiling and window. A config without it is unchanged (WO-248)
- Local dispatch takes the first endpoint that allows the tier, has a free slot, answers and fits its window. `--endpoint NAME` pins one instead (WO-248)
- `local_dispatch.py set --endpoint` / `--remove-endpoint`, and `test` and `status` per endpoint (WO-248)
- Lands: `references/landing.md`, a guide for slow or often-refused lands. It covers how to measure, standard remedies, the repo-side pattern, traps and handover via `land_via` (WO-249)
- Glossary: Record files, Land gate, Code key, Pass record. The "land" wording is aligned on four pages (WO-249)
- Selftest: three gates re-aimed (federation stamp spelling, a sprint control needle, a calendar-bound keeper fixture) (WO-251)
- Landing guide: the worked example carries one repo's measured figures and names no repo (WO-253)

---

## v1.00 — 2026-12-18
breaking: no

- Version format: release 100 is written `v1.00` (major*100 + two-digit minor). Every reader parses both forms to the same integer, and stamps stay integers (WO-246)
- Managed orchestrator starts each session with Remote Control on. `--no-remote-control` or the board's Orchestrator-row checkbox (`remote_control: false`) turns it off. Board 42 (WO-245, from a federated repo's proposal)
- The release sync's version banner and the CHANGELOG-shape gate read `v1.00` (WO-247)

---

## v99 — 2026-12-17
breaking: no

- Sprints: a home may declare `"land_via": [argv]` in `sprint-gate.json`, read from the main branch only. A named sprint's start prompt names it (WO-244, from a federated repo's proposal)
- A sprint with `land_via` never runs `worktree.py land` itself. A malformed one refuses the sprint (WO-244)

---

## v98 — 2026-12-16
breaking: no

- Checks: record the full run's wall time in every order's Verification. Past about 10 minutes, or with flaky or scattered checks, read the new `references/checks.md`. Build only the tooling the repo needs (WO-242)
- Memory keeper, gate 1: `upkeep.py plan` gives each suggestion a row id, and `reject <id> --reason` turns one down. One summary card lets the owner overrule. A managed rotation runs check and plan only (WO-243, from a federated repo's proposal)
- Memory keeper, gate 2: `decide` only reports, and `--confirm` applies (owed or fresh lines named one by one, `veto_days` 7). `--veto` re-asks the owner with the reason (WO-243)
- Memory keeper: owed records are not rule lines. An unkeyed card offers "Keep it as a named rule" beside retire. A kept line is not asked again until it changes (WO-243)

---

## v97 — 2026-12-15
breaking: no

- Board: Settings -> Managed sessions has a "Delegate builds to sprints" checkbox on the Orchestrator row (`delegate: sprint` in `managed-defaults.json`). BOARD_VERSION 41 (WO-240)
- A sprint the orchestrator launches passes no model or effort flag. So it runs on the `sprint` row's pair (else the built-in) unless the operator names one for that launch (WO-240)
- Stop hook: a board card with an answer that is not closed, or an open owner action, blocks the end of a turn. That card or action is named at every prompt until it is acted on and closed (WO-241, from a federated repo's proposal)
- The hook reads the board's read-only `summary`, never locking an answer. It reads hub homes by their tab (WO-241)

---

## v96 — 2026-12-14
breaking: no

- Canary: the landed-order check no longer counts a merge of an order into another order's branch (`Merge wo-N into wo-M`) as a landing. A merge `into` any other branch still counts (WO-239, from a federated repo's proposal)
- An open order that is parked or says `pending:` is not reported as landed-not-resolved (the `order-pending` advisory still lists it). The finding names `pending:` for an order landed in part (WO-239)
- The skip works in a repo's home copy of the canary, which reads the ledger tool from the installed skill (WO-239)

---

## v95 — 2026-12-14
breaking: no

- Stop hook: advisory findings (stale RESUME, stamp skew, reapable worktree, memory keeper, seam, delegate, capacity) no longer re-open a finished turn. They reach the model at the operator's next message (WO-236)
- A blocking ask re-opens at most once per message. A stale RESUME alone asks only for a refresh (WO-236)
- RESUME: a counted `## Owed` list of single-item records opens the file. The list is edited one record at a time instead of replaced wholesale, and read back by a fresh window before new work. Expired lines are deleted (WO-237)
- Canary `resume-owed-shape` gates a buried or malformed record. `resume-owed-missing` advises a RESUME without the section (WO-237)
- Canary: the landed-order check reads every merge message form orchestrators write (`Merge WO-NNN`, `Merge wo-NNN: ...`, `WO-NNN: merge wo-NNN`). Slices and merges into a branch are excluded (WO-238)

---

## v94 — 2026-12-09
breaking: no

- Side assessor: verify-ruling sends a ruling to the owner only for an owner card still open (WO-227)
- Owner board: a long nav label is cut with an ellipsis and a long table cell wraps inside its card (WO-228)
- Owner board: a note-only answer, once read, still lets the owner pick an option. BOARD_VERSION 40 (WO-229)
- Owner cards open with one plain sentence of what changes for the owner. `new_card` warns on one that opens with ids (WO-230)
- `sprint_log.py wait-stop` reads only the current run, takes `--since now`, refuses a future time and follows every live sprint with `--all-live` (WO-231)
- `gitos-sprint.py --resume ID` relaunches a stopped sprint under its own id. An unexpected stop posts a card (WO-232)
- `worktree.py land` refuses only on what the branch touches: main's RESUME prose and unrelated dirty files no longer block it (WO-233)
- An outside party's message is kept verbatim as a source page on receipt. A paraphrase is marked as one (WO-234)
- Repo views build on the kit by rule, and an order that adds one cites it. Canary advisory `board-view-off-kit` (WO-235)

---

## v93 — 2026-12-09
breaking: no

- Owner board: a sprint reads stopped when a stop or error follows its latest start. So notes after the stop line no longer make a finished sprint stale. BOARD_VERSION 39 (WO-226)

## v92 — 2026-12-08
breaking: no

- Rotation: a worktree of an open order this window owns with uncommitted or untracked files holds a managed or sprint rotation. The hold is read from git, and the defer cap does not lift it (one board card past the cap). `rotate now` ends the hold (WO-224)
- Rotation: with no live `background_tasks` list, a checkpoint `subagent` row with no hand-back holds like a live subagent. The same cap and `rotate now` apply to it (WO-225)

## v91 — 2026-12-08
breaking: no

- Canary and loose ends read every `## Implementer notes` section, so an adjudication under a later one counts. There is one notes section per order, and a later worker appends `### Worker N` (WO-218)
- Rotation inventory: the worktree column takes a name or a path. A short name resolves through `git worktree list` (WO-219)
- Side ruling header: it ends at its last key=value (`read=<sha>`). The refusal names the rule (WO-220)
- `compact_restore.py now` prints the local time with its offset. RESUME `Refreshed:` takes a time and zone, and an advisory `resume-stamp-skew` fires past 15 min of skew (WO-221)
- Optional `parallelism` (2..8, orchestrator row of `managed-defaults.json`): a turn-end advisory names ready slices while fewer builders run (WO-222)
- Optional `delegate: sprint` (orchestrator row): a managed orchestrator sends builds to sprints, and `sprint_log.py status` summarizes them. A builder running in its own window gets a turn-end nudge (WO-223)

## v90 — 2026-12-07
breaking: no

- Brain index: over its cap (200 lines / 8 KB) it splits into `wiki/index/<type>[-N].md` sections listed by a short `wiki/index.md`. Under the cap it is unchanged (WO-217)
  - Each generated file is checked for its cap and for drift. A part over the cap within one letter is still an error
- Worktree land: a conflict in a section file is a generated file, regenerated and committed (WO-217)

## v89 — 2026-12-06
breaking: no

- Rotation: the first and second compactions are survived. After the second, at 75 % of the compaction window, a window rotates (plain: an offer, managed and sprint: the driver) (WO-215)
  - The window: the driver's `--autocompact`, `CLAUDE_CODE_AUTO_COMPACT_WINDOW`, `rotation.window_tokens` in `upkeep.json`, else 400000
- Stop hook: a plain orchestrator window is told when an order resolves with nothing in flight, a seam to rotate at (WO-215)
- Rotation wording aligned across the sprint, assessor and driver docs. Board hint updated. BOARD_VERSION 38 (WO-216)

## v88 — 2026-12-05
breaking: no

- Owner board: a Proposals view (federated repos only) lists incoming and outgoing federation proposals as metadata (WO-212)
  - Accept and Decline on an incoming one are owner actions (`intake-accept`, `intake-decline`) the orchestrator carries out. BOARD_VERSION 37
- Canary: an open intake action is worded as a proposal in `owner-action-open` (WO-212)

## v87 — 2026-12-04
breaking: no

- `upkeep.py`: of the harness memory folder only `MEMORY.md` counts in a role's start-up total. Its other files count in the on-demand total (WO-210)
- `waiting.py`: the board source reads a home given as a relative path (WO-211)

## v86 — 2026-12-04
breaking: no

- The assessor run from the board and the on-demand count in `upkeep.py` (WO-208, WO-209)

## v85 — 2026-12-04
breaking: no

- RESUME checks, window rotation, the memory keeper and two smaller ledger and sprint items (WO-202 to WO-206)

## v84 — 2026-12-04
breaking: no

- Local-model run mode and rotation notices on the board, a Background inventory table, a steadier close gate (WO-199, WO-201)

## v83 — 2026-12-03
breaking: no

- Local-model runs in a visible window with server-read limits. No rotation happens over a live subagent (WO-198 to WO-200)

---

## v82 — 2026-12-02
breaking: no

- Stale-board advisory, the opt-in local-model implementer and its board card, the Settled rulings list (WO-192, WO-197)

---

## v81 — 2026-12-02
breaking: no

- Owner board: hub pages follow the selected repo, `ensure` names a stale board, local calendar days in the canary (WO-190, WO-191, WO-193 to WO-196)

## v80 — 2026-11-30
breaking: no

- The side assessor starts quiet, and `audit_tests.py` skips vendored trees (WO-188, WO-189)

## v79 — 2026-11-30
breaking: no
audit: test output (scripts/audit_tests.py)

- Discipline (p) and `audit_tests.py`, the side assessor, board Accept and Send back, selftest prints failures only (WO-177 to WO-187)

---

## v78 — 2026-11-29
breaking: no

- Managed orchestrator and assessor windows, the board's Settings tab, 1M model aliases, the `unrouted-dispatch` advisory (WO-173 to WO-178)

## v77 — 2026-11-28
breaking: no

- The canary's landed check skips any slice branch, revisions included (`wo-NNN-s3r1`): its merge no longer reads as the order landing (WO-172)

## v76 — 2026-11-28
breaking: no

- A sprint's `--window` console closes when the sprint exits 0 and stays open on any other exit (WO-171)

## v75 — 2026-11-28
breaking: yes

- The local System One model is retired for a dispatched helper. Board, sprint launch and hook fixes (WO-158 to WO-170)

---

## v74 — 2026-11-27
breaking: yes

- Owner board as a realtime web app. The `local/*.html` pages are retired (WO-153, WO-149, WO-152, WO-154, WO-155, WO-156, WO-157)

---

## v73 — 2026-11-24
breaking: no

- Parallel named sprints in one home. `worktree.py land` runs under one merge lock (WO-150)

---

## v72 — 2026-11-22
breaking: no

- Sprint guard: `settle_s` and the `sprint/BUSY` lease (WO-148)

---

## v71 — 2026-11-22
breaking: no

- New role, the assessor: read-only, reports in `<home>/assessments/` (WO-147)

---

## v70 — 2026-11-22
breaking: no

- Sprint state in `sprint/STATE.md`, a sprint-aware Stop hook and a repo guard command (WO-146)

---

## v69 — 2026-11-21
breaking: no

- Sprint session is silent: replies are the marker line alone (WO-145)

---

## v68 — 2026-11-21
breaking: no

- Board version pin, sprint eligibility, sprint-prep, driver refusals (WO-142, WO-143, WO-144)

---

## v67 — 2026-11-21
breaking: no

- Sprint mode, the sprint's own acceptance rules, single questions in chat (WO-137, WO-138, WO-139, WO-140, WO-141)

---

## v66 — 2026-11-20
breaking: no

- Cost report, worker turn cap, per-slice worktrees (WO-134, WO-135, WO-136)

---

## v65 — 2026-11-20
breaking: no

- Dispatch guard floor, rules out of RESUME, rules pages split, federation withdraw (WO-133)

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
breaking: yes (the INDEX becomes a generated board, and `ledger_migrate.py` lays it, moves hand-written sections to RESUME.md and deletes `footprints.md` and the per-order `log.md` files)

- The INDEX is the board and nothing else. Footprints and per-order logs are retired (WO-124, WO-126, WO-127, WO-128)

---

## v60 — 2026-11-17
breaking: no

- Note boxes grow with their text (board) (WO-123)

---

## v59 — 2026-11-17
breaking: yes (the Artifact owner board is removed, and every owner approval moves to the local board, which `/gitos upgrade` step 4s builds)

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

- State kept through compaction. The orchestrator outranks every worker (WO-074, WO-076, WO-075, WO-073)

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

