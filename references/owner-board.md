# Owner board

Every gitos home carries a small local web app, the owner board, `<home>/board/`. There the owner sees the work and
answers what the agent asks. The board does these things:

- shows the ledger live (orders with their slices, sprints, decisions, loose ends)
- takes the owner's answers and actions
- shows the pages that a repo adds to it.

These go through the board:

- a plan with several items
- a send to an outside party
- anything a tool takes with `claim()`
- anything asked while the operator is away (a sprint stop, a question left for the next window).

A single question asked while the operator is in the window is answered in chat and recorded in the ledger the same turn. The board is stdlib-only Python served on a loopback address (127.0.0.1 unless `board.json` says otherwise). Its
answers are files in the home. Any session finds the board again after compaction, `/clear`, a new window or another
account. A workspace of several repos can share one board, the *Hub* below. The rules are summarized in
`references/roles/orchestrator.md` (*Ask on the board*). This file holds the detail.

## Where it lives

| Path | What | Tracked |
|---|---|---|
| `<home>/board/board.py` | the board: CLI, server and the module API (a copy of the engine's `assets/board/board.py`) | yes |
| `<home>/board/board.json` | `port` and `board_id`, written once. Optional: `host`, `tabs`, and a hub's `routes` (`register-tab` adds a tab and its route) | yes |
| `<home>/board-route.json` | a repo that uses a hub's board instead of its own (see *Hub*) | yes |
| `<home>/board/ui/` | the engine's page code (`app.js`, `ui.js`, `store.js`, `ui.css` and the rest), copied from the engine's `assets/board/ui/`. An upgrade replaces it with `board.py` | yes |
| `<home>/board/views/<name>.js`, `views/theme.css` | a repo's own views and look (optional, see *Repo views*) | yes |
| `<home>/board/providers/<name>.py` | a repo's own data for its views (optional, see *Repo views*) | yes |
| `<home>/board/data/` | cards, answers, notes, closes, the stored plan and draft bytes, the read mark | no (git-ignored) |
| `<home>/board/inbox/`, `outbox/` | a hub's card requests from seats, and the answers mirrored back (see *Hub*) | no (git-ignored) |

The port is derived from the home's resolved path (SHA-256, folded into 8800-8999). When the board is built, the port
is bind-tested and walked to the first free one. Two pointers lead a fresh window to it. One is a line in the CLAUDE.md
managed block (`**Owner board:** python <home>/board/board.py ensure (http://127.0.0.1:<port>/); ...`). The other is
the `## Owner board` section of `RESUME.md`. `scaffold.py` builds the board and both pointers. On an existing repo the
same run is the upgrade step (`references/upgrade.md`). The canary's `board` category reports a pointer with no board
(`board-missing`) and a board nothing points at (`board-pointer-missing`). It reports a `board.py` with no `ui/` beside
it (`board-ui-missing`, gating: re-run `scaffold.py`, which copies `ui/`). It also reports a leftover
`board/local/*.html` page (`board-legacy-page`, advisory: see *Migrating a page*). <!-- rule:guide-canary-kinds --> <!-- rule:guide-pointers -->

## The agent's side

```
python <home>/board/board.py ensure [--tab T]   # start it if this home's board is not answering; print one line
python <home>/board/board.py add-decision TITLE BODY value=Label... [--details FILE] [--tech FILE] [--tab T] [--replaces ID] [CARD]
python <home>/board/board.py add-plan PLAN_FILE TITLE [--table ROWS.json] [--tech FILE] [--item NAME] [--tab T] [CARD]
python <home>/board/board.py add-send DRAFT_FILE TITLE --to ADDR [--cc ADDR] [--subject TEXT] [--tech FILE] [--item NAME] [--tab T] [CARD]
    # CARD: [--ref WO-NNN] [--where TEXT] [--group close|decision|action|parked]
python <home>/board/board.py list [--open] [--tab T]  # cards with their latest answer; locks each answer it shows
python <home>/board/board.py answer-for ID [--tab T]  # the latest answer as JSON, with `valid` and `locked`; locks it (a note-only answer stays open to an option)
python <home>/board/board.py close ID OUTCOME [--tab T]
python <home>/board/board.py notes [--tab T]          # the owner's notes; marks them read
python <home>/board/board.py summary [--tab T]        # counts as JSON, read-only (the waiting view runs it)
python <home>/board/board.py actions [--json]         # the owner's open actions on orders (see Owner actions); marks them read
python <home>/board/board.py action-done ID [--rejected REASON]   # close one: applied to the ledger, or rejected with the reason the page shows
python <home>/board/board.py register-tab TAB --repo PATH   # a hub: route a repo's tab here (see Hub)
python <home>/board/board.py url | serve
```

`--tab T` limits a command to one tab (a hub repo works only in its own tab):

- `list`, `summary` and `notes` show that tab alone.
- `answer-for` and `close` find no card of another tab.
- `--replaces`, and a newer plan or send for the same item, reach only the same tab.
- `add-plan` and `add-send` put the card on that tab (default `decisions`). A send goes to `email` when the board has
  that tab.

`ensure` finds this home's board by the `board_id` it serves at `/api/identity` (with the home path). So another repo's
board on the same port is never taken for this one. `ensure` starts `serve` detached only when nothing answers, and it
never stops a process. Its one line is `board: http://127.0.0.1:<port>/ · N open · A new answers · M new notes`. With
`--tab T`, the line gives that tab's counts, and the address ends `#T`. A new answer is one on an open
card that no read has locked yet (`list`, `answer-for` and a close each clear it). A new note is one since the last
`notes`. The line adds `· K waiting to be acted on` while answered cards are not closed. It adds
`· P problem(s) in its files` when some file fails validation. The line ends
` · serving board vN (files vM): restart the board` when a board already running serves an older `BOARD_VERSION` than
its board.py on disk (no version served reads as `serving an older board`). Naming it changes nothing. Restarting is
the operator's. The CLI cleans everything it prints from a card or a note to one line. It removes control, bidi and
zero-width characters, so a title cannot fake output. <!-- rule:guide-ensure-line -->

**No command records an answer.** Only the board page does, through `POST /api/answer`. <!-- rule:guide-no-cli-answer -->

- **Every card** may carry `--ref` (the work-order id, shown beside the title) and `--where` (one line pointing into
  the ledger or the code). It may also carry `--group`. The group is `close` (close or keep open), `decision` (the default) or `action`
  (only the owner can do it). It can also be `parked` (a parked order whose trigger fired). The page filters by group. <!-- rule:guide-groups -->
- **Open every card in plain words.** The title and the body open with one plain sentence. It says what happens for the
  owner if they pick the recommended option. Ids, hashes and file names go in `--where` and `--tech`, not in the
  opening. `board.py` prints a warning on stderr when the first 200 characters of the title and body hold more than
  three identifiers. Identifiers are `WO-` or `RL-` ids, hex runs of seven or more, file names and paths.
  `board.py` still writes the card. <!-- rule:guide-card-opening -->
- **A decision** has the options you give (`value=Label`, the value 1-32 of `a-z 0-9 _ -`). `value=Label*` marks the
  option you recommend. `--replaces ID` closes the card it replaces as "replaced by <id>".
- **A plan** (`add-plan`) stores a copy of the file at `data/plans/<sha256>.<ext>`. It binds the card to the full
  SHA-256 of those exact bytes and prints the stored path. Dry-run and apply that file and no other. `--table` is a JSON
  list of `{label, count, what}` (or `[label, count, what]`) rows, shown as a plain table. The raw tool output goes in
  `--tech`, folded. Options: Apply it / Change it / Skip. A plan or draft must be UTF-8 text, so the card shows exactly
  the bytes it binds. A plan or draft holding bidi or zero-width characters is flagged on the card ("this file contains
  invisible characters"). The flag covers any format character, or a control character other than tab and line breaks.
  A plan saved as a `.md` file is shown formatted: headings, lists and tables. *Show as written* shows the file's exact
  text, which is what your answer binds. Anything the page does not format appears as typed.
- **A send** (`add-send`) stores the draft at `data/drafts/<sha256>.<ext>` the same way and shows the whole draft.
  Options: Send it / Change it / Don't send.
- A newer plan or send card for the same item (`--item`, default the file's name) closes the older open ones (created
  before it) as "replaced by <id>". `--replaces ID` refuses a card that is not open, and writes nothing then.

Tabs come from `"tabs": ["..."]` in `board.json`. The default is `decisions` alone, and `decisions` is always there. A
send card goes to an `email` tab when the repo has one, else to `decisions`.

A named sprint's session has `GITOS_SPRINT=1` and `GITOS_SPRINT_ID` set. There every command and the module API use the
board of `GITOS_SPRINT_HOME`, not the worktree's copy of the data. So cards and approvals are the operator's real ones.
With no board in that home, the copy's own board is used.

### The module API, for a tool that acts on an approval

Load `board.py` by its path (`importlib.util.spec_from_file_location`), never through `sys.path`, then:

- `approved(kind, key, value, go=None, tab=None)`: reads and locks. It then returns the newest card of `kind` (in `tab`,
  on a hub) whose field `key` equals `value` (`approved("plan", "item", "q3-cleanup.json")`). The card is returned only
  when two things hold. The card is not closed. The card's latest answer chose the go option (`apply` for a plan, `send` for a
  send) against the card's current content. Otherwise the result is `None`. A newer card for the same item, answered or not, blocks an older approval.
  Cards are ordered by a microsecond `created` time that is strictly increasing within a board. <!-- rule:guide-api-approved -->
- `verify_bytes(card, data)`: `True` only when `data` hashes to exactly the card's `sha256`. Read the stored file and
  verify it immediately before using it. <!-- rule:guide-api-verify -->
- `consume(card_id, outcome)`: close the card **before acting on it**, with the outcome you are about to produce. A
  closed card never approves again, and closing it twice is refused (the check and the close are one step under the
  board's lock). A seat's card (`source: inbox`, see *Hub*) is never approved: a tool acts on what its own repo asked. <!-- rule:guide-api-consume -->
- `claim(kind, key, value, go, outcome, tab=None)`: `approved()` and `consume()` as one step under the lock. It returns
  the approved card, now closed, or `None`. **Tools use this**: of two tools claiming the same approval, exactly one gets
  it. That tool acts only after `claim()` returned the card (then `verify_bytes()` on the stored file). <!-- rule:guide-api-claim -->
- Every write (an append, a lock, a close, the page's check-then-append of an answer) holds one cross-process lock,
  `data/.lock` (`msvcrt` on Windows, `flock` on POSIX). `approved()` also refuses an answer whose time is later than the
  lock that names it. <!-- rule:guide-lock-file -->

## The read lock

The owner may change an answer until the agent reads it. Reading an answer (`list`, `answer-for`, `approved()`)
**locks** it: one line in `data/read.jsonl` with the card, the answer's `at` and its `card_hash`. After that the page
refuses a new answer to the card (`409 locked: Claude read this at <time>`). The page shows the buttons disabled with
"Locked: Claude read this at <time>. To change it, write in Anything else for Claude". `approved()` locks the answer it
sees and reads the card again. It returns the card only when the card's latest answer is that locked one. An answer that
arrived in between is pending, and **a pending answer never authorizes**. Counting (`ensure`, the waiting view) never
locks. A note-only answer (`option: null`) is read and recorded like any other, but it never closes the card to an
option. It can authorize nothing, so the page still accepts a new answer to that card. An option answer then follows the
rules above. Once an option answer is read, the card refuses any new answer, a note-only one too. An edit of the card
voids its answer, so the owner can answer the new card. <!-- rule:guide-read-lock -->

## The owner's side

Cards are answered on the **Decisions** view (*The page*), which has a tab for each card tab. Each tab has Needs you /
Answered / Closed. Each card shows what it asks in plain words, its details, a folded Technical details, the options,
and a note box. One "Anything else for Claude" note sits at the bottom. Pressing an option saves it at once, with the
note in the box. **Save note** with no option is a note-only answer (`option: null`): it counts as answered and is never
a go. Cards voided by an edit come first under Needs you. Copy my answers copies one `id -> option | note` line per open
card with a valid answer (`(note only)` for a note-only answer). It never copies a title, a closed card or a voided
answer. Problems in the board's files (a card file that fails validation, a torn line) are listed at the top, never
skipped silently. <!-- rule:guide-note-only -->

A card's hash is the full SHA-256 of its content, recomputed on every read. An answer binds the hash it was given
against, so a card edited after its answer **voids** that answer. The card goes back under Needs you with "the card
changed after your answer", `approved()` refuses it and Copy skips it.

## The page

The board page is an app under `<home>/board/ui/`. It has:

- a sidebar (the engine's views, then the repo's own)
- the order detail as a drawer over the whole window (while the drawer is open, the sidebar and the top bar are behind
  it. A click outside closes it)
- a command palette (Ctrl or Cmd-K) and shortcuts (`?` lists them).

Addresses are hashes, so a link and the back button work: `#/dashboard`, `#/work/list`, `#/work/board`, `#/work/graph`,
`#/work/flow`, `#/sprints`, `#/decisions`, `#/loose-ends`, `#/order/153` and `#/repo/<name>` (a repo's view).
`#/order/153` is the drawer. It opens any resolved order, also one older than the newest 20 the lists keep, with its
files as written and no actions. The page runs in light and dark, down to a phone width, and everything is reachable
from the keyboard. The board opens dark. The button at the top right switches to light and is remembered for that
address.

An opened order has two views. *Summary* shows acceptance, dependencies, slices and your actions. *The order* shows the
work-order file from its first section on, formatted, and each slice opens to its own file. A file with no `##` section
is shown whole. The file's path and its copy button sit under both views. A file the board would not read says why.

- **Dashboard** (`#/dashboard`, above *Work*, and in a hub it follows the selected repo): figures computed from what the
  home records, never estimated. Each panel states its n and period. **Dates come from git**. An order is opened at
  the first commit that holds its file. It is resolved at the commit that moved it under `resolved/`.
  - The strip shows open orders (parked ones not counted) and resolved all time (the files in `resolved/`). It shows
    resolved in the last 30 days, and median days from opened to resolved over the last 30 resolved. It shows slices
    landed of those in open orders (dropped ones left out) and loose ends (`loose-ends.md`). It shows cards that need
    you, and the median time from your answer to the card's close (cards closed in 30 days).
  - The panels: orders resolved per week for the last 12 weeks (weeks start on Monday, and only weeks the ledger's
    history covers count). Open orders by days open. Open and parked orders by severity. Dispatches by tier (the record
    of allowed dispatches the canary reads, with `model-optimization.json` naming the tiers). Rotations per managed
    window (`managed/log-<role>.jsonl`). Orders taken and landed per sprint log (`sprint/`, its `archive/` and named
    sprints: `start` and `done` records). Cards asked, answered and closed in 30 days with the spread of answer to close.
  - An order already in the ledger's first commit has no opened date. An order already resolved there has no resolved
    date either. An uncommitted change has none yet. The figures that need the date leave such orders out and say how
    many.
  - A home with no usable history shows the dated figures as absent with the
    reason, not a count. Such a home is one not committed to git, or a shallow clone. A panel whose source the home lacks is not drawn. A figure that cannot be given reads `n/a`
    (never 0), and a line at the foot says which panel is missing and why.
  - Test run time by area is not shown: an ordinary home keeps no record of check runs with times.
- **Work** has three forms:
  - The **list**: sort, filter by severity and status, search, and slices done of total per order.
  - The **board**: a strip counting all open and parked orders by state, and the loose ends. Its columns are in
    progress, awaiting accept, accepted and waiting to be closed, can start, waiting, held and parked. An order card shows its slices. Under the columns is
    an **Orders** table of the orders the filter lists, in the columns' order, then severity, then number. Beside it is
    **By severity** with each severity's share.
  - The **graph**: every open and parked order with its slices and their `depends_on` edges. You can pan, zoom, and
    focus an order to light what it waits on and what waits on it.

  An order with `landed:` in its front matter is *awaiting accept*, never *can start*. So is an order with a slice landed and
  every other slice landed or dropped. A dropped slice is left out of the order's slice counts. The one exception is an
  order whose slices are all dropped: it counts them, so it reads "0 of 2 slices landed".
  With `accepted:` in its front matter too, it is *accepted*. It waits on the orchestrator, not on the owner.
  Parked and held come first. On an order that has not landed, `accepted:` changes nothing.
- **CI Flow** (`#/work/flow`, under *Work*, keys `g f`): where each order stands between its first commit and its
  close. The page only shows: it runs no gate and no land and changes no order. From the top, it shows:
  - **Next up** (the orchestrator's acts in order, how many orders to start, what is listed but not ordered, what waits
    on you)
  - a tile per state in three bands (Build, Gate, After the merge) with its count of orders and of parts
  - the opened state's orders (*Merged, still open* filters by what is owed and never expires)
  - the picked order's track (its current step marked, the steps the repo has no facts for dashed), parts and history.

  An age is coloured when `flow.py` marks the order as waiting long (`orders[].old`). A state with no facts reads
  *not reported*, never 0. Done work leaves the page after `done_days`.
  **Every figure is `flow.py`'s**. The board runs `flow.py status <home> --json` and `flow.py next <home> --json` from
  the engine's scripts and sends both on as the state's `flow` key, its text cleaned. The board computes no state of its
  own. The `flow` key is beside `orders`, never inside an order, so it makes no owner action stale. The run has its own
  thread. The run happens only while a page is looking (an open stream or a state request in the last 30 s). It runs again
  when the home's watched files or the repo's git refs move, else once a minute. It never runs twice within 2 s (longer
  after a slow run), and each run is limited to 150 s. A failed run keeps the last picture and says why. An engine with
  no `flow.py` shows *not available* and the rest of the board is unaffected. A hub runs it per repo tab.
- **Sprints**: each sprint's state, orders, last activity and its Stop card.
- **Decisions**: open cards first, answerable in place. Then answered cards with their answer and outcome. Then the
  brain's decision records (title, description, date, status, superseded-by, from the page's front matter, never its
  body). An address that names no view (no `#`) opens here, on the first card tab with a card that needs the owner. With
  no such card it opens on the list (a hub: on all repos). A named address is kept.
- **Loose ends**: the count and the rows.
- **Proposals** (`#/proposals`, key `p`, only for a federated repo): *Incoming* lists the proposals other repos filed
  into this repo's intake. A pending one has Accept and Decline. One its sender superseded or withdrew is listed as not
  live, with neither. *Outgoing* lists the ones this repo filed out (read only, with whether the target has run gitos
  since). The sidebar item counts the incoming ones waiting on the owner. Metadata only, as `federation.py intake` prints
  it. Reading a body stays `intake --show`.
- **Settings** (`#/settings`, key `t`) holds the repo's settings in one place.
  - The board writes no settings file but `flow.json` (below). Every other save calls the owning script (`lenses.py`,
    `model_optimization.py configure`, `federation.py`, `harness.py update`, `gitos_supervisor.py defaults set`). A
    refusal shows that script's own sentence.
  - Each section is a tab with its own address, `#/settings/<tab>` (`lenses`, `models`, `sessions`, `cleanup`,
    `federation`, `harness`, `flow`, `readonly`), so a link opens it. An unknown name is the first tab.
  - The sections are Lenses, Model optimization, Managed sessions, Context cleanup, Federation and Harness.
  - In Lenses, a global lens saves through `select`/`deselect`, and a repo lens through `repo-on`/`repo-off`. A global
    lens's **Use in this repo** copies it into the repo's agents folder as `lenses.py import` does, never over a repo
    lens of that name.
  - In Model optimization, the lead row shows the model and effort Claude Code last reported and when. Until it reports
    one, the row shows the recorded pair, editable and marked set by hand. Each worker offers Haiku, Sonnet, Opus and
    Fable at `low` to `high`. An option the lead rules out is greyed with the reason.
  - Managed sessions has sprint, orchestrator and assessor rows of autocompact, effort and model, checked by the
    drivers' preflight. The row is `<home>/managed-defaults.json`. A flag still wins, and a run reads the file once.
  - **CI Flow** (the `flow` tab) holds the two numbers `flow.py` reads from `<home>/flow.json`:
    - `done_days`: how long a closed order stays on the page (default 5, 1 to 3650)
    - `workers`: workers at once, which bounds how many orders *Next up* says to start (default 1, 1 to 50).

    `flow.py` has no command that saves them, so the board writes `<home>/flow.json` itself.
    It refuses a value outside those bounds, keeps keys it does not know, and a saved value
    shows on the page without a restart. A hand-edited value outside the bounds is shown as `flow.py` uses it (the
    nearest bound).
  - The **Read-only** tab shows what is edited elsewhere: the model catalog, the federation `id`, the board host and
    port, the session record.
  - Harness saves only a library skill's Accept (`harness.py update --approve`) or Decline. The declared switches
    (`adopted`, claude.ai sync) are set with `harness.py set`, never from the board.
  - Saves of lenses, model optimization and session defaults apply directly. A **Federation or Harness** change (and
    every Context cleanup apply) is a consent card showing what it grants. Nothing is written until the owner approves it
    (one approval, one change).
  - Three rules hold. Each section **reads its state from the owning script when opened**, and the board keeps no copy. A
    save **re-reads first** (a value changed underneath answers 409 and is shown, never overwritten) and **re-reads
    after** (the panel shows what the script reports). A **failed read is shown** with save disabled.
  - Every saved change appends a line (setting, old, new, time, source `board`) to `data/settings-audit.jsonl`.
  - The **Local model** card (Models page, under the optimization table) manages the local endpoint pool
    (`references/local-model.md`). Its foldable **Endpoints** section sits right under its on/off switch. The header has
    **+ Add local model** and **Test all**. Then there is one card per server, `default` first. A card holds all of that
    server's own settings, with Test / Edit / Remove. Remove asks once, in the page, and `default` has no Remove. The
    settings every run shares are in their own fold under the **Endpoints** section.
    Every endpoint edit goes through `local_dispatch.py`. The board never opens the machine file. An endpoint's API key is write-only: its key field is never filled, and the key
    appears in no reply, page state or command line.
- **Context cleanup** (inside Settings, the board form of `references/orchestrator/harness-removals.md`) shows:
  - the listing size (`harness.py offer --measure --json`: characters against a budget of 1% of the window, an estimate)
  - skills and plugins ranked by budget reclaimed (`audit --json`, a plugin is one row with its skill count, and `gitos`
    is never offered)
  - the two claude.ai sync questions (Keep as is / Turn off / Turn back on)
  - the MCP servers with tool count and calls in this repo's session logs (a lower bound).

  Nothing is pre-ticked, unticked is kept, and no answer changes nothing. Apply is a dry run, then a card, then
  `harness.py sync --confirm NAME ... --apply`, then a re-measure showing the saving. For MCP the apply is
  `harness.py mcp --disable NAME --apply`: project `disabledMcpServers` only, backup first, and a used server is refused
  unless ticked as forced. Changes take effect in the next window (a managed window picks them up at its next rotation).
  Re-enabling an MCP server is CLI only (`harness.py mcp --enable NAME`) or `/mcp`.
  **Measure now** replaces the estimate with the client's own figures. The board runs `claude -p "/context"` in the repo
  (stdin closed, up to 90 s, the same as `harness.py context`). It records the skills tokens, model and window to
  `<home>/context-measure.json` (machine-specific, git-ignored). From then on it shows tokens, each candidate's saving in
  the tokens the client reports for it. The two numbers do not compare. The budget is characters at 1% of the
  window. `/context` reports tokens after the client has applied its own budget. So a measured listing is shown with its
  share of the window and no budget or headroom. An unreadable or slow client changes nothing and says why.
- **Managed windows** (`#/managed`, below the groups) shows these:
  - The family line: the first 6 characters of the federation id, else the canary's `family.json`.
  - A strip of counts: running, stopped, rotation pending, open asks, today's rulings and cards.
  - A table, not cards, with a row per window (side assessor, orchestrator, sprint). A row has these:
    - its state (rotating now, rotation deferred, rotation pending at the next turn end or *held until HH:MM* under a
      typed `hold rotation`, running, stopped)
    - where it last ran
    - when its resume file was written
    - rotations.
  - Per row: **Check** (a liveness check, no message), **Quiet** / **Wake**, **Rotate now** (at the end of the window's
    current turn) and Stop. Quiet and Rotate now run `compact_restore.py quiet|rotate` (see `references/managed.md`). In assessment
    mode the side assessor's row shows the assessment window's pid and state, with Quiet, Wake and Rotate now on and
    Check off.
  - **Start** per window, into a new console or into a terminal named by its PID. A running window's Start is disabled,
    and a stopped one pre-fills its last PID.
  - What the side assessor works from (goal sources, the date they were read), with **Read the goals again**. That button
    writes `reframe requested <date> (owner)` into `assessments/RESUME.md` through `side_assessor.py reframe`.
  - The side assessor's activity (open asks, last ruling, rulings today).
  - The ask timings and the auto-start switch.
  - The assessor's **model** and **effort** (`managed/side-settings.json`, written by `side_ask.py write-settings`, and
    empty = the repo's `managed-defaults.json` row, else fable / medium). They apply to the side assessor and to Run
    assessment.
  - **Run assessment**, which runs `gitos_supervisor.py start assessor --target console` (the assessor driver in
    assessment mode: its model, effort, window, name and lock). It runs on the owner's click only, and is refused while a
    sprint runs or an assessor window runs.

  Every click runs the owning script (`gitos_supervisor.py start|stop|ping|targets`, `side_ask.py`, `side_assessor.py`)
  behind the page token and a version check. It leaves one line in `data/settings-audit.jsonl`. A refusal shows the
  script's own sentence.
- **Sprint decisions** (the sprint tab of Decisions): **For you** (open cards) and **Settled with the assessor**. The
  settled view lists every ruling in that repo's rulings record (`assessments/rulings/*.md`: decisions and plan
  sign-offs, newest first), not only cards. It is on every card tab and on a hub's repo tab. The orchestrator still posts
  a ruled sprint decision as a closed card carrying `settled_by: side-assessor`, with
  `add-decision --tab sprint --settled-by side-assessor --asked-by NAME --ruling RL-ID ...` and then `close`. Each binding
  ruling the owner has not overridden has **Override**. Override saves the owner's note on that tab naming the ruling,
  and the orchestrator writes it into the order.

The page is current without a reload. Its connection indicator says live or reconnecting. A change in the ledger, a
slice landing, a sprint starting or a new card shows within a second or two, as a diff. The changed row or node
animates. Scroll position, an open drawer and the filters stay (a filter is kept in the address).

**Endpoints** (every GET answers only to the board's own `Host`, as in *Security*):

| Request | What |
|---|---|
| `GET /` | the page (the token and a script nonce are put into it) |
| `GET /ui/<file>` | the engine's page code and styles |
| `GET /views/<file>` | a repo's own view (`<name>.js`) or `theme.css`, nothing else |
| `GET /api/state` | the whole state as JSON |
| `GET /api/order?id=NNN[&tab=T]` | one order as written: `{"id", "files": [{"key", "title", "text", "error"?}]}`, the order first (`key` `order`), then a folder order's slices (`S1`, ...). Found in `work-orders/`, then `resolved/`. The client names a number, never a path. A file is read only when its resolved path is inside that repo's `work-orders/`. A symbolic link or junction leading elsewhere, or a file that has a second hard link, is an entry with `error` and no text. A refused `slices` folder is one entry with key `slices`. `title` is from the file name (a folder order's own entry takes the folder's name, and a refused `order` entry's is `WO-NNN`). No token, as `/api/state`. On a hub `tab` picks the repo |
| `GET /api/events` | `text/event-stream`: a `state` event (the whole state, its version as the event id) when anything changes, a comment every 15 s of quiet. `EventSource` reconnects by itself and sends `Last-Event-ID`. At most 16 streams are open, and the 17th gets 503 |
| `GET /api/stats[?tab=T]` | the dashboard's figures, computed on request and kept until the state, `HEAD`, the logs or the hour change. Read only. `tab` is the only query (never a path). Each git call is limited to 10 s, and a result with a failed part is not kept. A part the home has no source for is `{"absent": why}`, and one whose reader failed also has `failed` |
| `GET /api/identity` | the `board_id`, home path and the `BOARD_VERSION` served, for `ensure` |
| `POST /api/answer`, `/api/action`, `/api/note` | the owner's answer, action and note, with the checks in *Security* |

**The state** is derived data only, built by the engine's own readers (`ledger_index.py`, `sprint_log.py`,
`loose_ends.py` and the board's card code). It holds:

- orders (id, title, severity, status, parked trigger, `landed`, slices with state and `depends_on`, a `hash` of the
  entry)
- the links between orders, sprints, loose ends, cards and notes
- the decision records' metadata, the canary's summary line, the owner's actions
- for a federated repo its `proposals` (`incoming` and `outgoing`: id, the other repo's name, title, filed date, age and
  state, **metadata only**). `proposals` is absent when the repo has no `federation.json`
- for a repo its `views`, `theme` and `ext` (provider output).

An order's text is not in the state: `GET /api/order` reads it when the page asks. The state never holds a raw file, a
brain page body or an intake body. A proposal's body is not read, and its summary is not in the state. A reader that
fails is an entry in `errors`, and the rest of the state is still served. One watcher thread notices changes by file
times and builds the state once per change for every connection.

## Owner actions

From an order's drawer, the menu or the palette the owner can:

- reprioritize (severity)
- park with a trigger
- unpark
- hold
- release
- approve for dispatch
- add a note.

An order whose work has landed has two more actions. They are on its card in the Work board's Awaiting accept column
and in its drawer.
The two are **accept** (no value) and **send back** (a note saying what to change is required). Both are refused unless the order is
awaiting. An order owed something (`pending:` or `proof:` in its front matter) cannot be accepted (the page shows
"You cannot accept this yet. It still needs: <what>" in place of Accept). Only one accept or send-back is open on an order at a time. Each opens the board's
own confirm, which shows the action and the state the owner saw.

An accepted order (`accepted:` in its front matter) has neither button. The route refuses both, and says that the order
is already accepted. Its card and drawer say when and where it was accepted and what it still waits on. The sidebar
count, the `ensure` count and the hub's *Awaiting* count leave it out. The owner can still add a note, hold it or park it.

**An action is a request.** `POST /api/action` records one line in `data/actions.jsonl` (id, order, kind, value, the
state version and the order's `hash` the owner saw, the time). A record whose order hash no longer matches is marked
`stale` and is still recorded, for the orchestrator to judge. **The board never edits a work-order file.** The order
shows the action as pending until the orchestrator closes it. Then the page says "applied" or shows the reason it was
rejected.

The orchestrator's side is one rule, three commands:

1. `board.py ensure` and `summary` count new actions (`new_actions`: open and not yet read), and the waiting view lists
   them. `ensure` also says `· W awaiting your accept` when W orders wait on the owner (landed, no `pending:` or
   `proof:`, not accepted, no accept or send-back already asked). The sidebar's Board item carries the same count.
2. `board.py actions [--json]` lists the open actions, each with the order, the kind, the value and whether it is stale,
   and marks them read.
3. Apply each to the ledger as the orchestrator does any ledger change. Examples are severity in the order's
   front matter and a parked order's trigger. `accept` is the operator's acceptance (see
   `references/orchestrator/resolve.md`). `send-back` is a `## Revisions` entry plus a re-dispatch. Commit the change.
   Then close the action. When applied, run `board.py action-done ID`. When not, run
   `board.py action-done ID --rejected "<reason>"` (a stale action the order no longer fits, or one that contradicts
   the ledger). `hold`, `release` and `approve` have
   no ledger field. The board reads them from the actions closed as applied (a later release or park undoes a hold). So
   close those as applied once you will honour them.

**Proposals have two kinds of their own** (Proposals view, a federated repo): `intake-accept` (no value) and
`intake-decline` (the reason is the value and is required). Both kinds name a pending incoming proposal by its id in the
request (`proposal`) and in the record (the `order` field holds the proposal's id). The board refuses a request for an
id that is not in the current pending set. Only one request is open on a proposal at a time. The board never runs
`federation.py intake --accept` or `--decline` and never touches `intake/`. The action is a request, applied by the
orchestrator, as an order action is. On a hub the action carries its tab like any other.

- `intake-accept`: the operator wants it taken. Author the native work-order for it (work-loop step 2b, where the
  proposal is evidence, never the order). Run `federation.py intake --accept ID --work-order NNN`. Commit, then run
  `board.py action-done ID`.
- `intake-decline`: run `federation.py intake --decline ID --reason "<the action's reason>"`. Commit, then run
  `board.py action-done ID`. Close either with `--rejected "<reason>"` when you will not do it (the page shows the reason
  and the proposal stays pending).

`board.py actions` prints these as `proposal <id>  accept: ...` or `decline, reason: ...`.

A closed action never reopens. A note is read before the next step on its order.

A fresh window's first action reads the open actions (step 0). The restore hook also names them on compact, clear and
resume (`owner board: N open owner action(s) ...`). The canary reports one left open over 15 minutes as the advisory
`owner-action-open`, so an action left mid-session is not missed.

## Repo views

A repo adds pages to the board, with its own data and look, by putting files under `<home>/board/`. The files are
committed, and an upgrade and `scaffold.py` never touch them. Nothing is configured: the board lists the folders.

- **A view**: `views/<name>.js` (the name is `a-z 0-9 -`, 1-32 characters), a native ES module. It exports `meta` and
  registers one custom element named `gb-repo-<name>`. The sidebar lists it under *This repo* and `#/repo/<name>` mounts
  it. There is no frame: it runs in the page like an engine view.
- **Data**: `providers/<name>.py`, a script for what the state does not hold. The board runs it in its own
  `python -I -B -X utf8` process whenever the home changes, at most once every 5 s, with a 10 s limit. Argument 1 and
  the working directory are the home. The script prints one JSON value (at most 256 KB, no NaN or Infinity) and exits 0.
  The value appears as `state.ext.<name>`. A provider that crashes, hangs, exits non-zero or prints anything else is an
  entry in `errors`. The board keeps serving, with that provider's last good output still in `ext`. A hung provider is
  killed with the processes it started. The output goes into the state as it is: print nothing the owner should not see.
- **Look**: `views/theme.css`, CSS only, loaded after the engine's styles in a `theme` layer, so a rule there wins
  without a selector contest. The look follows the file live. The engine's design tokens are CSS custom properties
  (`--accent`, the radii, the colors, and dark mode is `:root[data-theme="dark"]`). A rule on `:root` in `theme.css`
  applies to both themes. Put a rule meant for one under `:root[data-theme="light"]` or `:root[data-theme="dark"]`.

**The module.** A view imports only the engine's modules, `/ui/ui.js`, `/ui/store.js` and `/ui/actions.js` (and
`/ui/graph.js` for `<gb-graph>`):

```js
import { h, setText, setAttr, reconcile } from "/ui/ui.js";
import { store } from "/ui/store.js";
import { requestAction } from "/ui/actions.js";

export const meta = { title: "This week", icon: "calendar", position: 10 };   // title 1-40 chars; icon a kit icon name (else a dot); position orders the sidebar
class RepoThisWeek extends HTMLElement { /* connectedCallback: build once, store.subscribe(() => this.render()) */ }
customElements.define("gb-repo-this-week", RepoThisWeek);
```

- **The store.** `store.state` is the live state (`state.orders`, `state.sprints`, `state.cards`, `state.records`,
  `state.looseEnds`, `state.ext.<provider>`, ...). `store.orders()` lists the open and parked orders as the views read
  them. An order has `id`, `title`, `sev`, `status`, `slices`, `done`, `total`, `waitsOn`, `blocks`, `trigger` and
  `pending`. `status` is one of `active`, `awaiting`, `accepted`, `ready`, `waiting`, `held` or `parked`. `slices` holds
  every slice, dropped ones too, and each has its `state` and `dependsOn`. `done`, `total` and `strip` leave dropped slices
  out. An order whose slices are all dropped counts them all. `strip` lists the states of the counted slices, `total` of
  them. Draw a strip from `strip`, not from `slices`. `store.order(id)` finds
  one. `store.subscribe(fn)` calls `fn(store, changes)` on every new state. `changes.has("o:153")`, `"s:153/S2"`,
  `"p:<sprint>"`, `"c:<card>"` and `"x:<provider>"` say what moved, so a view patches only that. `store.subscribe(fn)`
  returns an unsubscribe function: call it in `disconnectedCallback`. `state.ext.<name>` is undefined until the
  provider's first good run, so write the view for that case.
- **The kit** (`/ui/ui.js`) has these elements:
  - `<gb-badge state>`, `<gb-sev level>`, `<gb-strip>` (`set(states, text)`)
  - `<gb-stat label value hint>`, `<gb-empty icon title desc>`, `<gb-skeleton>`, `<gb-segmented>`
  - `<gb-order-card>` (set its `order` property to a store order, and clicking it opens the order's drawer)
  - `<gb-table>` (`setColumns`, `rows`, a `row-open` event)
  - `<gb-graph>`, which comes from `/ui/graph.js`.

  The helpers: `h(tag, props, ...kids)` builds elements. `setText` and `setAttr` change a node only when the value
  differs. `reconcile(parent, items, {key, create, update, move})` keeps keyed children in place and animates entering
  and leaving. `toast`, `openMenu`, `confirmDialog` and `viewTransition` are there too. Update in place. Do not rebuild
  the view with `innerHTML` on each state, or it flashes and loses scroll, focus and open menus. Write text with
  `textContent` or `h`, never `innerHTML`: titles come from files.
- **Build on the kit.** A view builds its content from the kit (a table is `<gb-table>`). It puts its
  look in `views/theme.css` and injects no stylesheet from the module (`adoptedStyleSheets`, `insertRule`, a `<style>`
  element).
  Where the kit has no element for a need, use plain `h` markup styled from `theme.css`, and propose the element to the
  engine. The canary warns (`board-view-off-kit`) on a view that injects a stylesheet or assigns
  `innerHTML`. <!-- rule:guide-repo-views-kit -->
- **Actions.** A view asks for an owner action only through `requestAction(kind, order)` of `/ui/actions.js`. `kind` is
  one of `severity`, `park`, `unpark`, `hold`, `release`, `approve`, `note`. The board's own confirm opens and the owner
  decides. **A view never posts an answer or an action itself.** The store's `post` is reachable from any same-origin
  code and the kit does not stop a view from using it. The contract does, and a view that breaks it is a bug in the repo.
- A view that throws or fails to load shows an error panel in its place, and the shell keeps working. A view module is
  loaded once per page load, so a changed `<name>.js` shows after a reload (the page says so). `theme.css` changes live.

**The worked example** is `assets/board/examples/this-week/` in the engine. It holds:

- `views/this-week.js`: the open orders the ledger touched this week, with an *Add a note* action on each card
- `providers/week.py`: the data it reads, the orders whose file or slices changed in the last 7 days
- `views/theme.css`: every rule commented out.

Copy `views/this-week.js` and `views/theme.css` into `<home>/board/views/`. Copy `providers/week.py` into
`<home>/board/providers/`. "This week" then appears in the sidebar, updates as orders change and sends a note through
the confirm. A useful view is a few dozen lines like it. Read the state or a provider's `ext`. Show it with the kit.
Ask for an action through `requestAction`.

## Migrating a page

The engine no longer serves `<home>/board/local/<name>.html` (the sandboxed page of earlier versions). Such a page shows
nowhere, and the canary reports each leftover as `board-legacy-page`. The engine ships no converter. The repo's
orchestrator rebuilds each page as a native view, as its own work-order, in these steps:

1. **Read what the page shows and where its data comes from.** Open the old file. List each thing it displays and its
   source. A source is one of these:
   - the ledger (work-orders, slices, sprints, cards: already in the state)
   - a file the page embeds or reads
   - something an outside job (a scheduled task that rebuilds the page) computes.
2. **Move the data source into a provider** when it is not in the state already: a `providers/<name>.py`. The provider reads the
   file or runs the computation, and prints it as JSON. A job whose only purpose was to rebuild the static page goes away.
3. **Rebuild the page as `views/<name>.js`** on the kit (*Repo views*). Use `meta`, one `gb-repo-<name>` element,
   `store` and the provider's `state.ext.<name>`. Use kit components in place of hand-written markup, and
   `requestAction` in place of any button that answered or acted. Take the layout from the old page and the data from the
   state. Move a style that mattered into `views/theme.css`.
4. **Open it on the board. Check it against the old page**:
   - Each thing the old page showed is there.
   - The new page changes when the ledger changes. Touch a work-order and watch it.
   - A provider that fails shows as an error with the page still up.
5. **Delete the old page** `board/local/<name>.html` and any job or script that existed only to rebuild it.
6. **Commit** the view, the provider, the theme and the deletions.

Write this as one work-order in the repo, with the page list from `ls <home>/board/local/` as its scope. Each page is a
slice. The sprint driver's own `local/sprint*.html` are not a repo's pages: the board shows no sprint page at all, and
the canary leaves them out.

## Hub

A workspace of several gitos repos has one **hub**: a gitos home whose board is the central owner board. Every other
repo in the workspace points at it and has no board of its own. Its questions land in their own tab on the hub page, and
the owner answers on that page and nowhere else. **A repo with no route file keeps its own board, as above.**

`<home>/board-route.json` (committed): `{"mode": "hub", "board": "<absolute path of the hub's board dir>", "tab":
"<short name>"}`. `mode` is `local` or `hub`. The tab is `a-z 0-9 -`, 1-24 characters, a letter first (a long repo name
needs a short tab). In hub mode:

- the CLAUDE.md line and RESUME section name `python <hub>/board.py ensure --tab <tab>`
- every command takes `--tab <tab>`
- `approved()` and `claim()` take `tab=`
- the waiting view reads the hub's `summary --tab <tab>`.

**Set one up.**
1. Install gitos in a folder outside the seats' reach: that home's board is the hub. Set `"host": "127.0.0.2"` in its
   `board.json`. Then restart the board. The reason for that host: Docker Desktop's host gateway forwards a
   container to 127.0.0.1 only.
   A container can send any header. So a seat can read a board on 127.0.0.1, with the page token,
   and answer it.
   `ensure` warns on stderr when Docker is present and `board.json` states no `host`, and the canary reports
   `board-exposed` (advisory).
2. In each repo write `board-route.json` and run `scaffold.py <root> --git skip`. `scaffold.py` builds no board there. It runs the
   hub's own `board.py register-tab <tab> --repo <root>`, then writes the two pointers. `register-tab` adds the tab and
   its route to the hub's `board.json`. It makes `inbox/` and `outbox/<tab>/` with a `.gitignore` for both. It refuses
   a tab already routed to another repo. Running `scaffold.py` again changes nothing. The canary's `board` category reports:
   - a route file that does not parse (`board-route-unparseable`)
   - a hub without its files (`board-hub-missing`)
   - a tab the hub does not route to this repo (`board-tab-unregistered`)
   - a `<home>/board/` left behind (`board-unrouted`)
   - pointers that do not name the hub (`board-pointer-missing`).
3. Mount `inbox/` read-write and `outbox/<tab>/` read-only into each seat.

**Seats propose. They never answer.** A seat keeps its routine calls. What needs the owner it asks as a card request. The
request is a file `inbox/<name>.json`, written under another name and renamed when complete:
`{"tab", "title", "body", "options": [{"value", "label"}], "ref"?, "group"?}`. Decision cards only: no plan or send (the
hub cannot bind files it did not receive), no details, no answer. The serving process (and `list`) turns a valid request
into a card marked `source: inbox`. The page says "proposed by a seat", and the card's text is escaped as everything
is. An
invalid request moves to `inbox/rejected/` with a `.reason` file and shows as a problem until that folder is cleared.
A request is invalid in any of these cases:
- it is not JSON
- it is over 64 KB
- it has an unknown field, an unknown tab or invisible characters
- it has a title over 200 characters or a body over 4,000 characters.

Creating a card never answers it. The seat reads answers from
`outbox/<tab>/<card id>.json` (`card`, `card_hash`, `answer`, `answered_at`). Writing that file **is the read that locks
the answer**. The server mirrors once a minute and only an answer at least a minute old, so the owner can still change a
fresh answer. A changed or voided card loses its file. `list` and `answer-for` never lock a seat's card, and
`approved()` never approves one.

**The hub page.** The hub's own page has an *All repos* view: one row per routed repo, with counts only. The counts are
open, in progress, waiting, parked, running sprints and cards that need you. A repo whose home cannot be read is an error row
with the reason. A repo whose state is not built yet shows as "reading". The other rows are unaffected. A row opens that
repo's tab, at `#/r/<tab>/<view>`. A repo tab is built from that repo's home alone (its orders, sprints, loose ends,
decision records and engine version). It carries none of the hub's own views, providers, theme or `ext`. Its state
is read with `?tab=<tab>` (a tab that is not routed is refused). Cards and notes are board-wide, so a repo tab still
lists every tab's cards: there is one owner and one board. The page keeps one stream per open tab view, and the 16-stream
cap counts every stream of every tab. One slow or unreadable repo never holds up the hub or the other tabs.

**Owner actions on a hub.** An action the owner takes in a repo's tab is recorded under that tab in the hub's `data/`.
Only that repo's orchestrator reads it: `board.py actions --tab <tab>` and `board.py action-done ID --tab <tab>` (an
id from another tab is "no action"). Run on a hub's home without `--tab`, both refuse with a usage error that names
`--tab`. The hub's own base tab is named explicitly. An action's `stale` and `hash` are of the order in that repo's
state, so the same order number in two repos is two orders.

**Managed windows and Settings follow the selected repo.** On a hub, `#/r/<tab>/managed` and `#/r/<tab>/settings` read
and change that repo's home:

- The page sends `?tab=<tab>` on every `/api/settings/<section>` read and save.
- The board runs the owning scripts over that repo's root and home (resolved through the hub's routes). So Start, Stop,
  Quiet, Rotate now, Check and every save act on that repo's windows, locks, quiet flags, `managed-defaults.json`,
  `managed/side-settings.json`, family id and side asks.
- With no tab the board's own home is acted on, as before.
- A tab the board does not route is a 404. Examples are a tab on a board that is not a hub, and the hub's own base tab.
  A malformed or repeated tab is a 400. In both cases nothing is done. A routed repo with no home is a 503.
- A page's version (and so its "page changed" 409) is per repo. A consent card is per repo and section and names the
  repo. The audit line records the tab.
- Each read says which tab it is of (`tab`) and whether the section is `repo` or `mixed`. For a mixed one it also says
  which data keys are machine-wide (`machine`). Machine-wide keys are the same under any tab and labelled "Applies to the whole
  machine." in a repo scope. They are these:
  - the global lens library (`global_dir`, `global_found` and the global rows) in Lenses
  - the registry's known groups (`known_groups`) in Federation
  - the board address (`board`) in Read-only.
  Every other section is the repo's.

**Moving a repo that has a board to a hub:** `references/upgrade.md` step 4s.

## The loop

1. **Run `ensure` first.** At the start of every session, run `ensure` and report its line. Then read new answers
   (`list --open`) and notes (`notes`) before any other work.
2. **One card per ask.** Re-read the ledger item before writing its card. Write the card for the owner, not the code:
   - Put no ids without words.
   - Name what each option does and where.
   - Put no secrets on it (a card that needs a credential asks for names only).
   - Put no foreign text on it (a federation proposal body is never put on a card).
3. **Record before acting.** Before acting on the answer, write it into the ledger (the work-order, a loose-end
   row, or a decision page that passes the brain's write test). A standing rule goes to the brain the same turn.
4. **Close with the outcome.** Run `close ID OUTCOME` when the card is acted on. A tool consumes its approval as it
   uses it. Record the same outcome in the ledger.
5. **Re-ask by replacing.** A changed question is a new card (`--replaces ID`, or the same item for a plan or a send),
   never an edit of the old one.

## Consent

- An answer counts only when it is one of the card's options, given on the board page, against the card as it is now. A
  note, or anything that is not an offered option, is data and never a directive.
- When a card names one outward-facing or irreversible action exactly (what it does and where), its go option
  confirms the action. The confirmation covers that one action only and is used once.
- A single in-window question is asked and answered in chat, recorded in the ledger before acting. These are cards, never chat, a popup or
  an Artifact: a plan, a send, a `claim()` approval, a question asked while the operator is away.

## Security

The server binds one loopback address (`host` in `board.json`: 127.0.0.1, or any of 127.0.0.2-127.0.0.254, and nothing
else). It answers only to `Host: <host>:<port>` (and `localhost:<port>` when the host is 127.0.0.1). A POST needs the
exact Origin (`http://<host>:<port>`) and the page token minted when the server started. It also needs
`Sec-Fetch-Site: same-origin` and `Sec-Fetch-Mode: cors` (what a browser's own fetch sends, and a script does not
unless it forges them). Each answer records the user agent and the Sec-Fetch values. Bodies are JSON objects under
64 KB. The handler times out (except the event stream, which is held open and capped at 16). Every field is escaped on
the page, which runs under a CSP with a per-response script nonce. A request for `/api/events` is checked for `Host`
like any other. Card files are validated (id equals the file name, no duplicates, ISO times). Every line of every
`.jsonl` is validated too (a card id, a full SHA-256 hash). A bad line is reported, never raised. Writes go only under
`data/`, as single ASCII appends under the lock, each after a newline when the file's last line was torn. The page posts
the hash of the card it rendered, so an answer always names the content the owner saw. <!-- rule:guide-security-checks -->

**What a repo view is.** A repo's view runs in the board's page, as repo code: trusted like the repo's providers and any
tool in its home. What still holds:

- Only committed files under `views/` run, so another local page or program cannot inject a view. The CSP allows scripts
  from the board's own origin and nothing inline or remote, and a request outside `views/` and `ui/` finds nothing.
- The contract forbids a view posting an answer or an action itself (*Repo views*). A view could still reach the page
  token, since nothing in the browser stops it.
- Every answer binds the hash of the card the owner saw, and every action the hash of the order.

A provider is repo code the board runs with the user's rights, with a time and size limit, and the board kills what it
started. This is the honest limit below, not a stronger promise.

**The waiting view runs the home's `board.py`** (`summary`) in its own `python -I` process with a timeout and reads its
JSON. So a crash, a hang or forged output from that file stays out of the view. The separate process is not a sandbox: that `board.py`
still runs with the user's rights, like any tool in the home. <!-- rule:guide-waiting-isolated -->

**The honest limit.** On a single-user machine the agent runs as the owner, so it could forge a browser request or write
the files itself. The board guards against accidents and against other local pages and programs, not against a
deliberately hostile agent. Signing answers with a key held in the OS keychain would close that gap. It needs a
non-stdlib keychain binding and is not done. <!-- rule:guide-honest-limit -->
