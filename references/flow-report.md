# The flow report: a repo's own gate and land facts

A repo that has its own gate or land records may name one **read-only** command that prints them. `scripts/flow_report.py`
runs it and hands the facts on to `scripts/flow.py` (`references/flow.md`). The engine stores no gate record, keeps no
gate map and runs no gate. A repo that names no command changes nothing. Its gate states then read "not reported", never
zero and never green.

## 1. Declaring the command

`<home>/flow-report.json`, committed on the main branch:

```json
{"command": ["python", "scripts/report.py", "flow"], "timeout_s": 30, "cache_s": 60}
```

| Field | Meaning |
|---|---|
| `command` | argv list of non-empty strings, required |
| `timeout_s` | seconds before the command and its live process tree are ended. Default 30, kept within 1 to 120 |
| `cache_s` | seconds one result is reused. Default 60, kept within 10 to 3600 |

- The file is read from the main branch with `git show`. An edit in a working tree or on another branch does nothing
  until it lands. The main branch is `main`, else `master`. A repo with neither is read at the branch the main checkout
  has checked out, so there that checkout decides. The program that the command names is whatever the main checkout holds
  when it runs.
- No shell: each string reaches the program as written. A `.bat` or `.cmd` file is refused, since the system would run it
  through a shell. A relative path in the first string is taken from the main checkout. A bare name is searched in the
  absolute entries of `PATH` only, never in a current directory.
- The command runs in the main checkout with no input, and its output is read up to 1 MiB.
- The command and its live process tree are ended in any of these cases:
  - a timeout
  - too much output
  - an interrupted caller
  - a child that still holds the error stream after the command has exited.

  A process that cut itself loose from that tree (its starter already exited) may outlive it.
- One run per cache period, a failed run included. Overlapping callers share one run (a second caller gets the previous
  result). A leftover lock from an ended run is taken over. The cache is under git's own directory, so nothing tracked or
  untracked appears in the repo.
- The declaration is a file of its own, apart from `sprint-gate.json`. That file must declare a gate or a lander, and a
  report is neither.

The command runs with the rights of whoever opens the page or asks for the status. Review a change to the declaration as
you review a change to the gate. What the command prints is a report, not proof.

## 2. What the command prints

One JSON object on standard output (UTF-8), exit 0. Unknown fields are ignored. All text is reduced to one printable
line and cut to a length.

```json
{
  "schema": "gitos.flow-report.v1",
  "at": "2027-01-05T14:00:00+00:00",
  "parts": [
    {"branch": "wo-012", "head": "0f3c9a1", "orders": ["012", "015"], "key": "9a41c0d2", "state": "gated",
     "since": "2027-01-05T13:40:00+00:00", "detail": "", "with": []}
  ],
  "lands": [
    {"at": "2027-01-05T11:02:00+00:00", "branch": "wo-011", "commit": "77be1c4", "key": "51d0aa9e",
     "no_code": false, "orders": ["011"]}
  ],
  "main_check": {"at": "2027-01-04", "status": "red", "reds": ["unit:test_dates"]}
}
```

| Field | Meaning |
|---|---|
| `schema` | `gitos.flow-report.v1`, required |
| `at` | when the facts were read. The run time when absent, `null` when unreadable |
| `parts` | required list: the branches with work the main branch lacks |
| `lands` | required list: the recent lands |
| `main_check` | the last check of the main branch, or `null` / absent when none is on record |

**A part** is a (branch, head) pair, not a branch name: a name that lands many times is a new part each time.

| Field | Meaning |
|---|---|
| `branch`, `head` | required, and a part without both is ignored |
| `orders` | the numbers of the orders it carries (`"012"`). A part that carries two shows in both |
| `key` | the repo's own content key, shown as it is. The engine neither computes nor reads it |
| `state` | required, one of the list below. A part with any other value is ignored |
| `since` | date or date-time the state began, or absent |
| `detail` | a short qualifier, for example the paths in conflict or the failing stage |
| `with` | the other branches this part lands together with, at most 20. Absent or an empty list when it lands on its own. A part with any other value (`null` included) or a longer list is ignored |

| `state` | Meaning |
|---|---|
| `queued` | waits its turn at the gate |
| `gating` | the gate is running |
| `red` | the gate failed |
| `gated` | the gate passed for this content |
| `gate-again` | it passed, and the pass no longer holds (the main branch moved). Shown under "ready" |
| `conflict` | it does not merge with the main branch. Shown under "ready" |
| `no-code` | nothing in it needs the gate. A normal way to land |
| `not-gated` | no gate run on record |

A part with a non-empty `with` lands only as a set (section 4). Each part of a set names all the others.

**A land** needs `at` and `commit`. `no_code: true` marks a land that took no gate pass. It is not a fault. `orders` and
`key` are as for a part.

**A date** is `YYYY-MM-DD`, alone or followed by `T` or a space and `HH:MM`. It may add seconds and a fraction, and a
`Z` or offset (`+01:00` or `+0100`). The date is handed on in the extended ISO form. Anything else is ignored.

**The main check** needs a `status` (for example `green` or `red`) or it is treated as not reported. Report `green` only
for a check that finished. `reds` lists the names of the failing stages. `at` is its date or date-time.

## 3. What a reader gets

`load(home)` returns:

```json
{"state": "none|ok|failed", "why": "", "at": null, "parts": [], "lands": [], "main_check": null}
```

| `state` | Meaning |
|---|---|
| `none` | no command declared |
| `ok` | the facts below. `why`, when not empty, lists what was ignored or cut |
| `failed` | `why` says why (timed out, exit code, output not the contract, declaration unreadable). The lists are empty |

An order number is up to three digits (`"012"`). A number in another form is removed from the row and named in
`why`. So is a number with no order file in the home (open or resolved, a file or a folder). When the notes do not fit in `why`, it ends
with how many more there are. `load` does not raise. `python <engine>/scripts/flow_report.py <home>` prints the same value.

## 4. What `flow.py` does with the facts

- **A part is matched to its branch by head.** For an order branch (`wo-NNN`), a row counts only when its `head` is the
  branch's present commit. The `head` may give that commit's whole id, or at least its first
  four characters. Any other row says nothing
  about that branch.
- **The read comes first.** `gated` counts only for a part whose hand-back was read clean at that head (`flow.py read`).
  `queued`, `gating` and `red` also move a part that is still being built. A hand-back nobody has read, or one sent back,
  stays where it is. `gate-again` and `conflict` show under "ready" on a part read clean.
- **A branch the report alone knows** (no `wo-` name) is placed under the orders its row names. It takes the report's
  word, for as long as its `head` is not on the main branch.
- **A land act** needs every order the branch carries to be free: none awaiting a decision, held or parked.
- **A `with` set gets one land act**. The set gets the act only when every
  member is a branch known here, read clean, and reported `gated` or `no-code` for its present head. One already on the
  main branch counts as done. Until then the order's `next` says
  what it waits on.
- **A note in `why` beside `ok` is not a failure.** `status` and `next` print it after `report ok:` and use the facts.
- **The main check** is printed as its time, status and failing names. `flow.py` shows the first 20 names.

## 5. Matching an existing command

A repo with a report of its own matches these names, or wraps it in a small translator. Keep the command read-only. The
command is run whenever someone looks. So it must not do any of these:
- take a lock
- start a gate
- write a record.

If the command takes more than a few
seconds, raise `cache_s` rather than `timeout_s`.
