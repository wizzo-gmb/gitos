# Engineering Disciplines

These are the transferable rules that emerged from real failures. They are not abstract best practices, but lessons extracted from things that actually went wrong. Each has a letter and a name, so work-orders, code review and orchestrator decisions can cite it precisely.

A discipline holds in any domain. A lens is a domain technique pack that implements disciplines and says which ones. A profile packages a domain. The engine came out of quantitative research, so many of the war-stories are from there. They are labelled "(quant instance)", and the entries from (h) on carry one software instance and one quant instance each.

For each: what the rule is, the failure it prevents, where it tends to bite hardest, and how to apply it.

| | Discipline | In one line |
|---|---|---|
| (a) | Gate-math-is-code | A check's arithmetic is code: known-answer tests that pass a good input and block a bad one. |
| (b) | Precondition-guards | A step that changed nothing has no verdict. Assert that the change bit. |
| (c) | Cheap-probe-before-expensive-sweep | Before the costly run, a cheap read-only GO/NO-GO, including whether the data can decide at all. |
| (d) | Check-the-path-not-the-schedule | Trace what actually runs, and re-derive second-hand premises, before calling it a bug. |
| (e) | Copy-without-rename leak | Copy and rename are one step. A copy that still names its source is a leak. |
| (f) | Disproofs-are-deliverables | Record what was ruled out, and under what conditions, so nobody runs it again. |
| (g) | Trust-but-verify-the-landing | "Done" is a claim. Check the disk, the running system, and what the evidence was made with. |
| (h) | A-check-must-be-able-to-fail | Show a check go red on a planted defect before its green counts. |
| (i) | No-answer-is-not-a-pass | Skipped, empty, missing or crashed is a state of its own that blocks, never a neutral value. |
| (j) | A-null-needs-a-positive-control | "No effect" counts only if the instrument could have seen one. |
| (k) | Attack-your-own-win | A positive result gets the adversary a negative one would get. |
| (l) | Name-the-clock | Every time value says which clock it is on. |
| (m) | Evidence-or-name-the-gap | Ship one field short with the gap named. Never fill it with something plausible. |
| (n) | A-rule-needs-a-mechanism | A rule with no enforcement where it must hold is a wish. |
| (o) | Finish-what-you-find | Fix what you find within the order's scope. Defer only what is out of it. Drop nothing. |
| (p) | Tests-are-written-to-be-run | Tests live by area, stay small and isolated, and check behaviour, not wording. Iterate narrow. Run the whole suite once (a long one scoped, `references/checks.md`). A run prints failures and one closing line. The run's exit code is the verdict. |
| (q) | Every-fact-has-an-end | What is written down says which event takes it out. |
| (r) | One-home-per-fact | A fact is stated once. Everywhere else points to it. |
| (s) | An-alarm-must-ask-for-something-you-can-do | A finding nobody can act on is noise that hides the ones that matter. |

---

## (a) Gate-math-is-code — regression-test your checks

**The rule:** Every check, gate, filter, or audit that produces a pass/fail verdict is code. Its arithmetic must be unit-tested with known-answer inputs that assert the exact verdict. Test both a case that should PASS and a case that should BLOCK. "The system ran without crashing" is not a test of the gate's correctness.

**The failure it prevents (quant instance):** A metric gate consumed the wrong statistic. The formula expected full kurtosis and got excess kurtosis, so Normal≈0 instead of Normal=3. The gate silently inverted promote/kill verdicts on high-scoring configurations. The test suite was green the entire time, because no test had ever pinned the gate's arithmetic to a hand-computed expected answer. The inversion shipped and was caught only when a human checked a result that looked wrong.

**Where it bites:** Anywhere a formula is translated from math notation to code:

- statistical gates (FDR, calibration error, AUC)
- latency percentile checks
- reconciliation tolerance checks
- threshold comparisons.

Also common: a gate that works correctly at implementation but drifts when a dependency updates its output format. The regression test is what catches the drift.

**How to apply it:** For every gate, write at least two tests before the gate is considered wired. Give one a hand-computed input that should pass, and the other one that should fail. If the gate depends on a statistical function (e.g. a percentile computation, a BH-FDR p-value), write a known-answer test for that function too. Don't assume the function is correct because it came from a library. Known-answer tests prove the arithmetic on inputs you chose. Whether the gate, as wired, can go red at all is (h).

---

## (b) Precondition-guards — prove the change bit

**The rule:** When a filter, transform, or selection step runs, assert that it actually changed something before counting its verdict. A pass/fail from a step that silently changed nothing is not a result. It is a no-op masquerading as a result.

**The failure it prevents (quant instance):** A filter "passed" cleanly in the evaluation pipeline, but the filtered item count was identical to the unfiltered baseline. The filter was mis-wired and did nothing. The pipeline didn't assert a count change, so the "pass" propagated as if the filter had genuinely validated the hypothesis. The silent no-op was indistinguishable from a working filter.

**Where it bites:**

- filter hypotheses (a new filter that should reduce the item count)
- data preprocessing steps (a deduplication step that should reduce row count)
- transformation pipelines (a normalization step that should change value ranges)
- any step that claims to select or exclude items.

It also bites in configuration changes. "The feature flag was set" is not evidence the flag was read: check the behavior changed.

**How to apply it:** Before a filtered result counts, assert: `assert filtered_count != baseline_count`. If the count is equal, the precondition guard fails loudly and the downstream verdict is discarded. Write the guard as part of the gate, not as a debug print. The guard should block, not warn.

---

## (c) Cheap-probe-before-expensive-sweep

**The rule:** Before launching a costly parameter sweep, grid search, or multi-dimensional scan, run a cheap read-only probe over the candidate space. Only a GO verdict from the probe authorizes the expensive sweep. A probe can surface a contradiction (e.g. the idea that won on input A loses on input B). That probe is itself a NO-GO and saves the sweep cost.

**The failure it prevents, in two failure modes (quant instances):**
1. A read-only probe over ~9,500 candidate arms returned NO-GO before a 13-cell parameter sweep was ever launched. That verdict saved the entire sweep cost. The probe found the signal absent at every tested point. The sweep would have confirmed the same thing at 100× the cost.
2. A feature re-encoding that looked promising on one instrument turned out strictly worse on a second instrument. A two-instrument probe surfaced the contradiction cheaply. Without it, the sweep would have run on one instrument, declared a win, and deployed a context-specific edge as a general one.

**Where it bites:**

- ML hyperparameter sweeps
- A/B test variant selection
- multi-segment or multi-population analysis
- any task where the expensive job is justified only if a preliminary signal exists.

It also bites in infrastructure work: verify the new dependency is available on the target machine before triggering the full deployment pipeline.

**How to apply it:** The probe should be read-only and fast. It checks GO/NO-GO and does not optimize. Before authorizing the sweep, document the probe result as a work-order or a brain decision page. A contradiction discovered in the probe (the idea works here but not there) is a finding, not a failure. Record it.

**Decidability is part of the probe.** Before the spend, work out what the data can settle:

- units per cell
- the smallest effect the run could detect, against the effect you care about.

If the run cannot decide, change the design or stop. Running it anyway produces noise that gets over-read. Software: an A/B test whose traffic over the planned duration cannot show the lift it is meant to detect. (Quant instance: A 768-cell parameter grid against roughly 435 usable trades left half the cells unable to reach 30 trades before any gate ran.)

---

## (d) Check-the-path-not-the-schedule

**The rule:** When investigating whether a bug or leak is possible, trace the actual execution path. Check what code actually runs, in what order, with what data. Do not reason from structure alone. A structurally plausible bug may be a no-op because the code path that would trigger it is never reached.

**The failure it prevents:** A structurally plausible data leak was flagged as a likely bug based on how the code was organized. Then the actual execution path was traced (following the call chain, checking which branches were taken for the input in question). The leak was unreachable: the concerning code path was never executed in the scenario under investigation. Reporting it as a bug without tracing the path would have triggered unnecessary rework.

**Where it bites:**

- security and correctness audits ("this could leak data if...")
- refactoring ("this change might break...")
- performance investigations ("this code might be slow because...").

It also bites in distributed systems. "The retry loop could cause a duplicate write" may be false if the upstream component is idempotent: trace the path before filing the bug.

**How to apply it:** Before writing a bug work-order for a suspected path, do these:

1. Read the code.
2. Follow the call chain.
3. Identify at least one concrete input that reaches the concerning code.

If you can't construct the input, mark the finding as "unconfirmed — path may be unreachable". List what would need to be true for it to be reachable.

**Premises expire.** The same applies to second-hand claims. A flag, a comment, a doc, a backlog row, a handoff figure or an earlier session's diagnosis is not current fact. Each records someone's decision or an old measurement. Before acting on it, re-derive it from the source, or cite it as "not re-checked". Software: an orchestrator's diagnosis in a brief was wrong. The error was caught only because the implementer re-read the source instead of trusting the brief. (Quant instance: a data flag was disabled, with a comment saying the module sourced no calendar. The flag was cited three times as proof that a hypothesis could not be tested. The calendar was already in the database.) A paraphrase of an outside party's message is a second-hand claim too. Quote the stored original (`references/brain-schema.md`, Source) or label the line as your reading.

---

## (e) Copy-without-rename leak

**The rule:** When copying a file, module, or document from one project/context to another, rename every identifier that names the source. Do this before the copy counts as done. A copied file that still carries the source's name is not ported: it is a leak. Copy and rename are one atomic operation, not two separate steps.

**The failure it prevents:** A project copied files from a reference scaffold "as a baseline" and never renamed them. These stayed wired in, approximately 500 references across 50 files:

- the original project's config class
- entire feature modules
- environment variable prefixes
- test fixtures
- docstrings.

The test suite was green throughout because renaming was never a test condition. The leak was caught only by `grep`, weeks later, when something behaved unexpectedly and the investigation revealed the stale references. The fix was a major cleanup that could have been avoided by a per-file rename rule applied at copy time.

**The same failure in prose/brain pages:** A concept page can be copied from one project's brain and pasted into another. The copy retains the first project's framing, constraints, and examples. The reader assumes the page describes the current project. A rename/reframe is as mandatory for prose as for code.

**Where it bites:** Any port from a reference implementation, any "use this as a starting point" copy, any template instantiation. It also bites in documentation: "let's use the old project's runbook as a base". The old project's service names, ports, and commands stay in, and the operator follows the wrong runbook under pressure.

**How to apply it:** Per-file, immediately after copying, run `grep -i '<source_name>' <copied_file>`. The grep must return nothing except a single explicit attribution comment (`# ported from <source>:<path>`). Run the grep as you go, not just at the end. The handoff gate re-runs the same grep across the whole tree as a final check.

---

## (f) Disproofs-are-deliverables

**The rule:** A hypothesis that was tested and ruled out is a deliverable. Record what was tested, what the result was, and why it was ruled out. Then a future session, a different team member, or a different agent does not re-investigate it.

**The failure it prevents:** An idea that failed evaluation was not recorded. Six months later, a new team member (or a compacted AI session with no memory) independently re-investigated the same idea. They ran the same tests and reached the same negative conclusion, wasting the same time twice. In a more acute form, a disproved idea was re-proposed during a planning session because there was no record it had been tried. The "new" proposal was approved, and a work-order was opened before anyone recalled the prior negative result.

**Where it bites:**

- research-heavy projects (ML, product experiments, architectural spikes)
- long-running codebases with high turnover
- any project using an AI agent whose context compacts between sessions.

It especially bites in hypothesis-driven work where the space of ideas is large and each test is expensive.

**How to apply it:** When a hypothesis, approach, or design option is ruled out, write a one-paragraph finding. Say what was tried, what was observed, and why it doesn't work (or doesn't work well enough). If the brain exists, file the finding on a brain decision page (ADR-style). Else file it in the work-order that tested it. Link it from anywhere the idea might re-surface (the work-order that tested it, the concept page on that subject). "We tried this" is as valuable as "we found this works."

A disproof records the conditions it was tested under (data, versions, environment). Then a negative about the environment can be re-tested when those change, rather than inherited forever. A disproof also counts only if the instrument could have seen the effect (see (j)). The project's own retracted claims are deliverables too: mark the claim retracted where it stands, keep the old text, and say why it was wrong.

---

## (g) Trust-but-verify-the-landing

**The rule:** When an agent (AI or human) reports that a task is done, verify with direct evidence before marking it complete. An agent's "done" is a claim about intent, not a record of what was actually written to disk, committed, or deployed. Read the diff. Run the grep. Check the output file. The verification is not distrust. It is how the loop closes.

**The failure it prevents:** An implementing agent reported that a rename was complete. The orchestrator marked the work-order resolved. A subsequent investigation, triggered by an unrelated anomaly, found that several files had not been updated. The agent had renamed the ones it drafted but missed files it hadn't opened. The "done" was accurate for the files the agent had explicitly touched and incomplete for the ones it hadn't considered. The gap was only surfaced when a grep ran across the full tree.

**Where it bites:**

- any multi-file change where the agent touched some files but may have missed others
- any change where the success condition is "no occurrences of X remain", not "this specific line was changed"
- any deployment that is live only if the expected artifact (a binary, a config file, a database row) actually exists.

It also bites in code review: "the comment says it does X" is not the same as "the code does X."

**How to apply it:** After a work-order is reported done, run at least one of these:

- `git diff` (inspect what actually changed)
- a targeted grep (check that the old pattern is gone and the new one is present)
- a read of the specific output file (check that the artifact exists and has the expected content).

Move the work-order to `resolved/` only after the verification step, not on the agent's report alone. Record what you verified in the work-order's adjudication.

**Verify what is running, and stamp the evidence.** A change on disk is not a change in the running system. Check the version the running process reports, not the one you built. Every result records the code, data and config that produced it. When any of them changes, results made with the old ones stop being citable until they are re-run. Software: a proof run was counted as passed on a build other than the one under test. (Quant instance: there were nine fixes to a validation gate battery. After them, all 28 earlier result files had been produced by the unfixed gates, and none could be cited. Their run id hashed the parameters but not the code, so nothing had marked them stale.)

---

## (h) A-check-must-be-able-to-fail — the negative control

**The rule:** Before a check's green counts, show it go red. Plant the defect it claims to catch, in the direction it claims, through the path production uses, and check that the check blocks. First check that the plant actually bites. Otherwise a green check and an ineffective plant look the same.

**The failure it prevents:** A check that cannot fail reports green forever, and the green is read as health. It is worse than no check, because it is the reason nobody looks.

**Where it bites:** Three shapes recur.

- *Not wired:* the guard exists and is unit-tested, but no production path calls it, or a literal or an empty default feeds it.
- *The name is a claim:* the check measures less than its name says. Test it on the input it would look silliest on.
- *Self-referent:* the expected value or the threshold is read from the thing under test, so the check agrees with whatever the code does.

**How to apply it:** A work-order that adds or changes a gate carries a negative control in its Verification. The control is distinct from (a), which proves the arithmetic on chosen inputs, and from (b), which proves a step changed something in this run. (h) asks whether the check, as deployed, can say no. Reason from the assertion, not from the comment above it.

**Software instance:** A gate used `git check-ignore` to ask whether a pattern covered a file. For a tracked file that command answers "not ignored" whatever the pattern. So the gate was blind to the case it existed for. It sat green for several versions. A deliberate mutation found it, never a passing run.

**Quant instance:** A multiple-testing gate was fed a hard-coded p-value instead of the run's own, so its verdict was fixed by construction. A "slippage stress" gate in the same battery applied a flat haircut that could never flip the sign of a result.

---

## (i) No-answer-is-not-a-pass

**The rule:** Sometimes a check or computation cannot produce an answer. Examples are empty input, too few observations, NaN, a missing record, a skipped test, a swallowed exception and a timeout. The check or computation then returns a state that names the condition and blocks the verdict. It never returns a plausible neutral value, and an absence is never read as zero. Count skips the way you count failures. Give each kind of outcome its own name so the denominator is complete.

**The failure it prevents:** The no-answer lands on the pass side. 0.0 and 1.0 are not neutral. They are usually the passing side of some threshold. A crash, an empty set and a real verdict become indistinguishable downstream.

**Where it bites:**

- test summaries
- health checks
- statistics on small or empty groups
- fallbacks and defaults
- exit codes (a crash whose exit code equals a verdict's)
- any read of external state that can fail partway (a torn read is not an empty one).

**How to apply it:** For each check, write down what it returns on empty, degenerate and unreadable input, and test those inputs. A check that could not run prints `skipped (reason)` and the summary counts it. Where a value has to be assumed, label it as assumed (see (m)).

**Software instance:** A test run reported "29 skipped, 0 failed" and was read as green. The skipped tests had not run at all.

**Quant instance:** A deflated-Sharpe function given a trial count of one returned 1.0, its most confident value, for any Sharpe ratio, including -5.

---

## (j) A-null-needs-a-positive-control

**The rule:** Before a negative result is filed as a disproof, check the instrument. Show that the instrument could have detected a real effect of the size you claim to rule out. Plant a known effect, or run a known-good case, and require the harness to find it.

**The failure it prevents:** "No effect" that is really "no ability to see". The disproof is recorded under (f) and the idea is dropped, but the cause was the apparatus.

**Where it bites:**

- experiments too small for the effect in question
- thresholds calibrated on one population and applied to another
- scanners with nothing to find
- models whose structure cannot express the behaviour being tested.

(h) guards a pass. (j) guards a null. (c) asks before the spend whether the data can decide. (j) asks before the verdict whether the instrument could see.

**How to apply it:** State the sensitivity the null needs (the effect size you claim to rule out). Run the positive control at that size, not at one ten times larger. A null without a positive control is filed as inconclusive, not as disproved.

**Software instance:** A load test reports no regression from a change. But its generator never brings the service near saturation, which is the only place the change could show.

**Quant instance:** A learning agent was evaluated on a validation split, and its learned and frozen versions matched fill for fill. Its policy network was too small to move its actions whatever it learned, so the null was fixed before the split was spent. The fix came before any real data was used. It was to prove, on synthetic data with a planted pattern, that the model could learn that pattern.

---

## (k) Attack-your-own-win

**The rule:** A positive result gets the adversary a negative one would get. Before it counts:

- take it apart one variable at a time
- rerun it through the path and on the population production will use
- rerun it on data you did not author
- remove its largest contributors.

The better a result beats the baseline, the likelier it lives in a blind spot of the measuring apparatus.

**The failure it prevents:** A win that comes from the simulator, the fixture, the sample or the evaluation frame ships as a real one. Searches and optimizers are good at finding the measurement's errors, because those errors pay best.

**Where it bites:**

- benchmarks against mocks or warm caches
- lifts concentrated in one segment
- models selected on a population other than the one they act on
- detectors tested only on their authors' fixtures
- any optimizer run against a simulator.

**How to apply it:** For each positive result, write down the trivial explanations it has to survive. Test each one. Report what is left after each removal, not only the headline. A win that rests on one segment, one period or a few contributors is reported as exactly that.

**Software instance:** The engine's state-drift detector passed every fixture its authors wrote. Then the detector ran for the first time on a repository its authors did not control. There it produced about 240 findings, some 225 of them false. Fixtures written to match your own conventions prove internal consistency, not that the detector works.

**Quant instance:** An entry model's edge was taken apart in two steps. Switching to realistic fills removed essentially all of it (profit factor down 0.99). The gate everyone suspected moved the edge by 0.00.

---

## (l) Name-the-clock

**The rule:** Every time value says which clock it is on:

- time zone
- calendar day or business/session day
- the time an event happened or the time the information became available
- the start or the end of an interval
- elapsed time or step count.

One clock's label never stands in for another's.

**The failure it prevents:** Off-by-a-day and look-ahead defects that pass every test, because the tests share the code's assumption about the clock.

**Where it bites:**

- "today" for users in another zone
- scheduled jobs across daylight-saving changes
- event time versus processing time in streams
- features computed from data not yet available at decision time
- intervals stamped at their start but read as complete.

**How to apply it:** Name the clock in the field or variable and in the docs. Store one canonical clock and convert at the edges. For each input to a decision, state when it becomes knowable. Test by changing only later inputs and asserting the earlier output does not move.

**Software instance:** An agent stamped a work ledger with UTC dates while the operator's local date was a day earlier. So evening entries landed on the next day, and a release note was published with the wrong date before anyone noticed.

**Quant instance:** Bars stamped at their open were read as stamped at their close, which gave every decision one bar of look-ahead. It would have passed every test in the suite while manufacturing an edge.

---

## (m) Evidence-or-name-the-gap

**The rule:** When a value cannot be evidenced, ship the work one field short with the gap named, and ask. Never fill it with something plausible. When the value can be obtained from a first-party source, obtain it rather than infer it. The provenance travels with the value: measured, from the vendor, decided by the operator, assumed, or derived.

**The failure it prevents:** A fabricated value is indistinguishable from a verified one. It passes every local gate, because no gate can check a claim that lives outside the repo. The value fails later, downstream, after the context that produced it is gone. A visible hole costs one round-trip.

**Where it bites:**

- external citations and versions
- measurements from another system
- claims about capabilities or files the agent did not read
- fallbacks that fill a missing metric
- defaults standing in for observations.

**How to apply it:** A version number, a remembered default, or the absence of something from context is inference. The schema, the docs and the file are observation. When they disagree, the source wins. An assumed value is labelled as assumed, is used only by explicit opt-in, and is never presented as observed (see (i)).

**Software instance:** An agent wrote into a committed config note that a tool exposed no effort parameter, inferring it from a version number. The parameter was in the live tool schema the whole time.

**Quant instance:** Broker reports sometimes leave a fill's fee currency unknown. The system keeps the unknown rather than recording zero. A zero fee may be used only as a labelled assumption that the caller opts into. An average fill price is never split into individual fills presented as observed.

---

## (n) A-rule-needs-a-mechanism

**The rule:** A sound rule with no mechanism at the boundary where it must hold is a wish. Telling a person or an agent about a rule does not make it hold. Put the check where the thing crosses the boundary (the commit, the publish, the read, the order). Make the check refuse.

**The failure it prevents:** The rule is broken by someone who knew it, often soon after it was written, and nothing notices.

**Where it bites:**

- conventions held by documentation alone
- hand-maintained lists that should be derived from the code
- one-time reads protected by a promise
- safety limits trusted to the component they limit.

**How to apply it:** For each rule, name the mechanism that enforces it and where it sits, and give that mechanism a negative control (h). Prefer a value that arrives already checked to an obligation repeated at every call site. Derive a set from the code rather than listing it by hand. If no mechanism is possible, say so and record the rule as advisory.

**Software instance:** Implementers were told to describe a pattern's shape in shipped text, never its source. One still wrote seven private repository names into comments in a shipped file, and a person caught it by eye. The publish step now scans the shipped files against a private list and halts on any hit.

**Quant instance:** A rule said that the hold-out be read once, under a pre-registered protocol. The rule held only after the read harness refused to run unless three conditions held. The pre-registration page exists, it was accepted, and its frozen values match the code's constants. The harness also required a second explicit confirmation to spend the read.

---

## (o) Finish-what-you-find

**The rule:** A finding made while working an order is fixed in that order if it sits within the order's scope of work. This holds however many lines it takes. The order's checks cover it. Defer only what is clearly out of the order's scope or would cross into a new scope, and say which. A new scope is another subsystem, a design or operator decision, or a file another in-flight order owns. Nothing is dropped.

**The failure it prevents:** The self-feeding backlog. Each deferred finding later pays a full cycle (dispatch, setup, the full check run, review, merge). Each cycle finds more, and the project ends up servicing its own list instead of its work.

**Where it bites:**

- scope rules read as "touch nothing unnamed"
- deferral rules that make writing it down easier than fixing it
- lists that accept any "not now" without a reason.

**How to apply it:** Fix it, list it under the order's deviations, and let the reviewer review it like scope. A deferral carries its out-of-scope reason. A deferral without one goes back into the order. The deferral forms are all last resorts, in this order:

1. a new order (out of scope and it matters)
2. a parked order (out of scope and waits on a named event)
3. a loose end (the rarest: a known small fix that passes the five tests).

Mechanism: the list refuses a row without its fix and its reason. The canary says when the list grows past a handful of rows or holds an old one.

**Software instance:** Several one-line fixes found during an engine change were each written down as follow-ups. Each cost a full dispatch, review and release cycle of its own, longer than the fix.

**Quant instance:** A backtest run exposes a mislabelled column in the data loader it already reads. Fixing the label in the same change and adding it to the run's checks costs minutes. Filing the fix means the next study runs on the same mislabel.

---

## (p) Tests-are-written-to-be-run

**The rule:** A test is written to be run, by an agent, often, in a narrow selection.
Tests live by area. A test file past the line limit (1,500 lines by default) is split by area or concern.
Tests are isolated (their own temp directories, no fixed ports, no shared process state), so areas can run in parallel.
A test checks behaviour, not wording. A must-keep prose rule gets a presence tag, never a phrase match.
Every check can go red (h).
While working, run the one area or file the change touches. Run the whole suite once at the end.
When that run is past about 10 minutes, run the checks for the areas touched instead (`references/checks.md` → *Tiers*, *Scoped checks, done safely*).
Even then, shared code, configuration, build, test harness or fixture changes, and paths no rule covers, still run everything.
A run prints only what needs attention: each failing test (where, which, why), a skipped or crashed area, a missing tool.
A run ends with one closing line, `N/N passed` or `K/N passed, FAILED`, always printed (silence is no pass, (i)).
The run's exit code is the verdict, 0 only when all passed.
Full output stays behind a `--verbose` style switch.
Nobody truncates a run: it is never piped through `tail`, `head` or a filter that drops lines or the exit code.
The exit code is read. <!-- rule:discipline-tests -->

**The failure it prevents:** A suite that cannot be run narrowly is run whole after every edit. So each change costs the full wall time, and an agent reads thousands of lines to change ten. The suite is also run less often than it should be. Tests that share a port or a directory fail in parallel for no reason. Tests that match a phrase fail on a harmless rewording while the behaviour they guard breaks unnoticed. A runner that prints a line per passing test buries the one failure among hundreds, and a reader who trims the output loses it. A pipe replaces the runner's exit code with the trimmer's, so a failed run reads as green.

**Where it bites:**

- one test file per subsystem that keeps growing
- a fixture that is a copy of production data
- a shared output directory
- a hand-picked port
- an assertion on a log line or a sentence of prose.

**How to apply it:** New tests go in the area they belong to. A file over the limit is split when it is next touched, by area or concern, with the shared helpers moved to one module. A fixture is as small as the case allows and is built by the test where it can be. A test creates what it needs under its own temporary directory and removes it. A tag on its paragraph pins a rule that a document must keep, and the check requires the tag. So rewording stays free and removal turns the check red.

`scripts/audit_tests.py <repo-root>` reports, per area, the files over the limit and the fixtures over 1 MB. It also reads each test runner for a pass line per test or an exit that cannot fail. A runner it cannot read is reported as that, and none found is never clean. The upgrade runs the script (`references/upgrade.md`, the active adoption step). An order that creates or changes a repo's test runner carries this output rule in its Acceptance.

**Software instance:** An engine's one self-test file grew to tens of thousands of lines of gates, and every edit meant running all of them. Then it was split per area, with an area selection and one whole run at the end. An edit is now checked in seconds, and the whole suite runs once per order. A later verify of that suite was cut off by `| tail -15`. One FAIL among 344 PASS lines fell outside the cut, and the pipe's exit code 0 hid the runner's 1. A runner that prints failures and one closing line leaves nothing to cut.

**Quant instance:** A backtest harness's tests wrote to one shared results directory and one fixed local port, so they could only run one after another. A test that matched the sentence a report printed passed after the number in that sentence had gone wrong. Each test was given its own temporary directory and an ephemeral port, and the test asserted the number. That let the tests run in parallel and made the failure real.

---

## (q) Every-fact-has-an-end

**The rule:** Before a fact is written to a place that is read again, know which event takes it out:

- the fact is replaced
- code or a reference doc now says it
- a tool enforces it
- its effort closes.

**The failure it prevents:** A store that only grows, in which old statements stand beside new ones and get followed.

**Where it bites:** Notes, rules pages, configuration comments, lists of known exceptions, temporary workarounds.

**How to apply it:** Trigger: you write or change a fact. Check: name its ending event. After a change, search for the old wording and replace it in the same edit.

**Software instance:** A note saying a service needed a manual restart stayed after the cause was fixed, and a later session kept restarting it.

**Quant instance:** A page excluding one data period for a vendor fault stayed after the vendor restated the data. Later studies kept dropping good rows.

---

## (r) One-home-per-fact

**The rule:** A fact is stated in one place. Everything else links to it and never copies it.

**The failure it prevents:** Copies drift apart. One is corrected and the others still say the old thing, and a reader cannot tell which is true.

**Where it bites:**

- a rule repeated in several instruction files
- a threshold written in both code and prose
- a summary of a file kept beside the file.

**How to apply it:** Trigger: you are about to write a statement. Check: search for it first. Where it exists, edit it there or point to it.

**Software instance:** A timeout was described in two guides. One was updated with the code, and a client was built to the other.

**Quant instance:** A cost assumption copied into three reports was revised in one, and the strategies were ranked on different costs.

---

## (s) An-alarm-must-ask-for-something-you-can-do

**The rule:** A warning, finding or red mark is raised only when the reader has an action that clears it.

**The failure it prevents:** An alarm that is always on is ignored, and the real one beside it goes unread.

**Where it bites:** Age-based staleness flags, lint findings on frozen records, a monitor that fires on a condition nobody owns.

**How to apply it:** Trigger: you add or change an alarm, or find one that stays on. Check: name the action that clears it. With none, make it a report line or remove it.

**Software instance:** A check marked most pages suspect on every run because the files they cited change daily. Nobody opened the list.

**Quant instance:** A drift monitor alarmed on every market holiday, and a real feed outage sat unread among those alarms.
