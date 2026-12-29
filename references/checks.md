# Checks: time, health and selection

How a repo keeps its own checks fast and trustworthy as it grows. It is the playbook a senior team would hand a team
whose checks got slow or unreliable. It is language-agnostic: every method says what it does and why, and a tool named
in parentheses is an example (e.g.), never the answer. The engine ships no machinery for this (section 9). A repo that
needs tooling builds it as its own project order, using this page as the design brief. Terms: `references/glossary.md`.

## 1. When to read this

Read it in any of these cases:

- you write an order's Verification
- the recorded full-run time passes about 10 minutes
- the signs of section 6 show.

Under 10 minutes with healthy checks, sections 3 and 4 are all you need.

Slow or often-refused lands are a land problem, not a checks problem: `references/landing.md`.

## 2. Terms

- **Full run**: every check the repo owns (tests, lint, type checks, build), run once, start to finish.
- **Scoped checks**: only the checks a change can affect, chosen by a rule and recorded with what was left out.
- **Check map**: a path-to-checks map (other teams call it a gate map). A path maps to the checks that exercise it.
- **Check baseline**: a committed list of known failures, each owned by an order. A run is judged against it.
- **Cadence run**: a full run on a schedule, outside any order. It is the safety net under scoped checks.
- **Flaky check**: a check that gives different results on an unchanged tree.
- **Quarantine**: a flaky or broken check moved out of the gate. It still runs on the cadence and has an order to fix or
  delete it.

The engine's **land** runs the **gate** (the canary, then the one optional command in `<home>/sprint-gate.json`). That
command is where a fast scoped run plugs in. A gate that blocks owes a negative control (h).

## 3. Measure, every time

Each full run puts its wall time and counts in the order's Verification record, with the clock named (l):
`full run: 6m40s wall (local clock), 412 passed, 0 failed, 3 skipped`. A skip is a count of its own, not a pass (i).
Record per-area times too when the runner can print them. They show where the time goes.

The latest number decides. It is the reminder: no timer, no finding. A one-off measurement goes stale as the repo grows,
so a number from last quarter is a premise to re-derive (d), not a fact. If a full run was not made, the record says
that and says why. It never carries an old number forward as if it were new.

## 4. Tiers

| Recorded full run | What an order runs | What else exists |
|---|---|---|
| Under about 10 minutes | The full run, every order | Nothing more |
| Past about 10 minutes | Scoped checks, judged against a check baseline | A cadence run of the full set |
| Scoped runs still past about 15 minutes, or the hand-picked set often misses a failure the cadence run then finds | Selection tooling (section 7) | The same cadence run |

The thresholds are defaults, and the operator may change them. Moving up a tier is a project order, not a habit: the
orchestrator proposes it with the recorded numbers. Moving down is allowed when the numbers fall.

## 5. Scoped checks, done safely

Scoping saves time only if it cannot hide breakage. These rules hold whether the scope is picked by hand or by a tool:

- A change to shared code, configuration, the build, the test harness or fixtures runs everything.
- When unsure, run more. A path no rule covers runs everything. It is never skipped (i).
- The record names what ran and what was left out, never only "passed" (i).
- A small always-run smoke set covers the critical path on every order, whatever else is scoped out.
- The cadence run is the safety net. A failure it finds is traced to the order that left that check out. The map or rule
  that let it through is fixed in that same follow-up order, not only the failing check (o).
- Scope is chosen from the diff, not from what the author expects to be affected.

## 6. Check health: the self-assessment

Signs that the checks themselves are the problem:

- failures that pass in isolation and fail in the full run
- flaky results on an unchanged tree
- a baseline that keeps growing
- CI allowed to fail as a standing state
- tests spread over several runners with no single entry point
- a different hand-picked set each order
- no full-run time recorded.

On any of these the orchestrator assesses its repo's checks: what runs, how, how reliably, how long, and what is never
run. It then proposes a project order to the operator. This is guidance for the orchestrator's judgment, not a canary
finding. The repair methods follow.

**Baseline.** A committed list of known failures: the test id, the owning order, the date. Judge a run as "no new
failures against the baseline". Take the baseline from a run on the main branch, not from the order's own branch. The
branch's failures are what is being judged. The comparison reports three sets:

- new failures (block)
- baseline entries now passing (remove them)
- baseline entries that did not run (a skip is not a pass, (i)).

The baseline only shrinks. An entry with no owner is a finding of the assessment.

**Flaky checks.** Detect by rerunning a failure on an unchanged tree and recording both results. Never retry until
green and call that a pass. A check that fails sometimes is quarantined: out of the gate, still on the cadence, with an
order to fix or delete it. A quarantine list that grows is the same sign as a growing baseline. A check that has never
failed in a year may be unable to fail (h). Plant a defect to find out.

**Order dependence and isolation.** The usual causes are shared state, real clocks, the network, files left behind and
fixed ports. Fix them with these, per (p):

- a fresh fixture per test
- an injected clock (l)
- fakes for outside services
- a temporary directory per test.

To surface what is left, run in random order on the cadence. Print the seed so a failure can be replayed.

**One entry point.** One runner that the gate and the cadence both call, selectable by area. Its output follows (p):
failures only and one closing line, the exit code as the verdict. A timeout per test and per run, so a hang is a
failure and not a stuck window. Several runner types (e.g. a unit runner, a browser runner, a shell harness) sit behind
the one entry point. A runner that cannot run reports itself as skipped.

**CI.** A fast scoped gate runs before a land. The full run comes after it and on the cadence. A docs-only change may
skip both. "Allowed to fail" is a temporary state with an owning order and an end, never the standing one. A required
check that is red for days means the check is wrong or the repo is, and either way it is a finding.

## 7. Selection tooling, from simple to strong

For the project order, the methods are below in increasing cost and precision. Each says what it needs and how it fails.
Try the first that keeps scoped runs under the target, with a cheap read-only probe first (c).

- **Parallel and sharded runs.** Cut wall time without selecting anything: run areas in parallel processes or split
  across machines (e.g. a runner's worker option, a CI matrix). This needs isolated tests (section 6). Try this first
  when the suite is slow but healthy. It fails when tests share state: the failures are the isolation work, not a reason
  to drop it.
- **Check map.** A plain data file in the repo's own tooling (never in the gitos home). It maps paths
  or globs to checks, with the safe defaults of section 5. It ships with its own coverage check: every tracked source path is either mapped
  or marked "no checks" (docs, media, data). So a new file fails the repo's own test, not the canary. The map needs
  upkeep with the code. It fails by going stale. The coverage check catches that for new paths, but not for a path
  mapped to the wrong check.
- **Dependency-graph selection.** The language's import or module graph finds the tests that reach a changed file.
  Examples (e.g.) are a bundler's module graph, a build system's query command and a static import analyser. No hand upkeep. The method fails on what
  the graph cannot see: dynamic loading, reflection, data files, configuration, generated code. Treat those as "run
  everything".
- **Coverage-based test impact.** A recorded map of which tests execute which files, refreshed on the cadence run (e.g.
  a coverage tool's per-test contexts). The most precise, the most upkeep. It fails when the map is old. The map's age is
  recorded, and an old map falls back to the check map.

Stronger methods can be layered on the weaker ones: the map is the floor, the graph or the recorded coverage narrows it.

## 8. Building it: the project order

The orchestrator authors this order in its own repo (`references/work-order-template.md`, forward form) and dispatches it
like any other. It carries:

- **Part-0 probe** (c): measure the current full run and its per-area times. Count the failures the cadence run
  would have found that hand-scoped runs missed. NO-GO if the numbers show the checks are fast enough, or unhealthy
  rather than slow: repair health first (section 6).
- **The chosen method and why**, against the table of section 7, and the safe defaults of section 5 written as rules.
- **A negative control** (h): plant a breaking change in a mapped path and show the scoped run goes red. Plant a new
  unmapped file and show the coverage check fails.
- **A check that the selection bit** (b): the scoped run ran fewer checks than the full run did, and the record shows
  both counts.
- **Known-answer tests** (a) for any selection arithmetic, with these cases:
  - a changed path that must select a named check
  - one that must select everything
  - one that must select nothing because it is marked "no checks".
- **Where it plugs in.** The Verification record keeps the format of section 3. `sprint-gate.json` holds the fast
  scoped command, and the cadence run is scheduled outside the engine (the repo's CI schedule, or the harness's
  scheduler). A cadence failure leaves an owed record in RESUME or a board card, so it is seen (n).
- **Acceptance** per (p) if it touches the runner: failures only, one closing line, the exit code as the verdict.

A tool the order writes lives in the repo's own tooling directory and runs in that repo's own language. It is not copied
into the home, and it does not change how an install without the problem works.

## 9. What the engine does not do

The engine holds no gate map, no land timings, no timer and no finding for files a map does not cover. Most repos run
their full checks in minutes or have none. A map or an uncovered-files finding would fire in every repo for files
that need no checks. The engine has no per-land record or timer to read, and a recorded number in each order serves as
the reminder. A repo that outgrows this builds its own tooling by section 8.
