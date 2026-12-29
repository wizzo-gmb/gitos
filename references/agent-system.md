# Agent System — One-Page Map

A concise reference for how the five roles (four repo-entry + an implementer entered on one work-order) and the brain relate. Read this if the
picture isn't clear after skimming `SKILL.md`. For operating instructions, open the
role briefs listed at the bottom.

---

## The Three-Step Flow

### 1. Inception (once per repo)

Run once on an uninitialized repo. Inception does these in order:

1. interviews the operator to understand the project
2. scaffolds the `.gitos/` tree (work-order ledger, brain, work-order template)
3. **seeds the brain** at the agreed depth (minimal / moderate / aggressive)
4. fills `HANDOFF.md` — the immutable birth record
5. hands control to the Orchestrator in the same session

Inception does NOT write application source code. Its only product is the pipeline
itself: a live brain and a frozen handoff that give every future session a standing
start.

### 2. Orchestrator (every working session after Inception)

The persistent coordinator. Each session it:

1. Reads `HANDOFF.md`, the frozen birth record, only while `work-orders/resolved/` holds no order, and again before
   writing acceptance criteria or touching hold-out data.
2. Reads `INDEX.md` — the board: the open and parked orders (generated) — and `RESUME.md`, where the last window left off.
3. Reads the brain (`BRAIN.md` + `wiki/index.md`, then the pages for today's work).
4. Works with the operator: authors forward work-orders, sequences work, makes decisions.
5. Invokes the **Diagnostic** finder (read-only) when evidence needs careful cataloging
   before action is taken.
6. Dispatches and verifies **Implementer** agents for authorized code changes.
7. **Stewards the brain** via the maintenance loop (inline upsert → checkpoint
   reconcile → `brain_lint.py`) — recording a decision page for a non-trivial choice that passes the write test.
8. Closes each session with the `## Owed` records in `RESUME.md`.

### 3. Diagnostic (read-only finder — called by the Orchestrator or directly)

Investigates without editing. Two phases:

1. **Scan** across the anomaly families (`references/anomaly-families.md`).
2. Write evidence-first **work-orders** in the bug form, one per distinct finding, and append each to `INDEX.md`.
   `references/work-order-template.md` holds both forms and the file convention.

The Diagnostic never edits source code or configuration. All fixes flow through
work-orders dispatched by the Orchestrator.

### 4. Assessor (read-only judge of direction — started by the operator, never dispatched)

Asks whether, given the goal, the project is doing the right work and what it is fooling itself about. The diagnostic
asks what is broken. The operator opens a fresh window ("assess this project", or a question such as "is the beta scope
right?"). It runs on the model the operator chose. It refuses while a sprint runs or `<home>/sprint/STATE.md` is
unfolded.

It reads the goal, the work and the claims (checked against code and tests). It messages the live orchestrator session
directly for what it cannot read. An answer is a claim. No live session means the question is recorded as unanswered.
It writes one durable report, `<home>/assessments/<YYYY-MM-DD>-<slug>/report.md`. It edits nothing else and writes no
work-order. The orchestrator puts the report to the operator as one board card and records its response below the
assessor's text. Full brief: `references/roles/assessor.md`.

### The implementer (entered on a work-order, not on the repo)

The four roles above are **repo-entry** — reached by state detection + operator intent on the *repo*.
The **implementer** is the fourth role, entered on a single **work-order**. The orchestrator
dispatches it, **or** the operator points a fresh window at one work-order ("implement this", "do
`wo_046`"). Either way it reads that work-order in full, **plans first**, and edits only what its
Proposed fix scope names. Then it fills its Implementer notes and returns. It lands one order and never drives
the ledger. It holds no long-term state between orders. Full brief: `references/roles/implementer.md`.

**Lenses are not a role.** Lenses are operator-imported specialist prompts (under `<home>/agents/`, per
`references/agent-import.md`). They are **cross-role injected context**, never dispatched or entered. Whatever role
is active reads them on demand and folds them in within that role's boundary. They steer *how* a role
approaches a domain. They are not an agent themselves.

---

## Role-flow diagram

```
Inception ──seeds──▶ brain + writes──▶ HANDOFF.md ──read at start──▶ Orchestrator
                                                                      │  ⇅ brain (read/query/update)
                                              calls (read-only)       ├──▶ Diagnostic ──▶ work-orders ──▶ INDEX
                                              dispatches + verifies   └──▶ Implementers ──▶ code
operator ──starts──▶ Assessor ──report in assessments/──▶ Orchestrator ──one board card──▶ operator
```

The handoff is read-only after Inception. The brain is read-write by the Orchestrator
only. The INDEX and code are the Orchestrator's responsibility to keep current and
honest.

---

## When to Use Which Role

| Operator phrasing | Role |
|---|---|
| "init this repo", "scaffold the pipeline", "give this project a brain", "set up the work-order system", "bootstrap the agent system" | **Inception** |
| "start working on this", "what should I do next", "drive the project", "plan the next steps", "prioritize the backlog", "build X" | **Orchestrator** |
| "audit this artifact", "find bugs in X", "diagnose the pipeline", "inspect the logs", "what's wrong with Y", "investigate this anomaly" | **Diagnostic** |
| "assess this project", "is this the right work", "judge the direction", "is the beta scope right", "what are we fooling ourselves about" | **Assessor** |

If the repo is already initialized and the intent is build/drive, it's the
Orchestrator — even if the operator says "start over" or "what's left". Detection always
runs first. See `SKILL.md §First action`.

The **implementer** is entered differently — on a single **work-order**, not on the repo. The
orchestrator dispatches it, **or** the operator points a fresh window at one work-order ("implement
`wo_046`"). It lands that order and returns. See `references/roles/implementer.md`.

---

## The Four Artifacts — One Atom, One Place

Each fact or artifact lives in exactly one layer. They **link** across layers. They
never copy content into a second home. This is the single most important structural
rule — it's what keeps the system from drifting out of sync as it grows.

| Artifact | What it holds | Location | Editable after inception? |
|---|---|---|---|
| **Brain** | *Why / what-is-true* — decisions, domain concepts, entities, ingested sources | `.gitos/brain/wiki/` | Yes — Orchestrator only, via the maintenance loop |
| **INDEX** | *What work is open* — the generated board of open and parked work-orders. History is `work-orders/resolved/` and `git log` | `.gitos/INDEX.md` + `work-orders/` | Generated by `ledger_index.py` from the order files |
| **Handoff** | *The birth record* — project identity, acceptance criteria, hold-out discipline, outcome definition, predecessor lessons | `.gitos/HANDOFF.md` | No — frozen after Inception. Evolution goes into brain pages |
| **Code** | *What the system does* — the actual implementation | `src/`, `tests/`, etc. | Yes — Implementers only (never the orchestrator directly). The orchestrator authorizes + dispatches + verifies |

**The one-atom-one-place rule:** if a fact is *why something is true*, it belongs in
the brain. If it is *what work is open*, it belongs in the INDEX. If it was true at
birth and should never drift, it belongs in the handoff. If it is *what the system
does*, it belongs in the code. A brain page may link to a work-order. It never
restates it. The handoff is never edited. Anything that evolves migrates to a brain
page. Full invariant statements: `references/brain-schema.md §6`.

---

## Role Reference

| Role | Full brief |
|---|---|
| Inception | `references/roles/inception.md` |
| Orchestrator | `references/roles/orchestrator.md` |
| Diagnostic | `references/roles/diagnostic.md` |
| Assessor | `references/roles/assessor.md` |
| Implementer (work-order entry) | `references/roles/implementer.md` |
| Brain schema + maintenance loop | `references/brain-schema.md` |
