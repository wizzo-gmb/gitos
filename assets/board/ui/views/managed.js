/* Managed windows (WO-180): the windows that run this repo on their own, one table row each (side assessor, orchestrator, sprint) under a
   strip of counts, what the side assessor works from and has done, the ask timings, Start into a new console or a terminal PID, and Run
   assessment. The board only asks:
   every read and every change is the owning script's (see board.py "managed windows"). A click is sent with the version the page read; a
   page that is out of date is refused and shown as it is now. */
import { h, setText, toast, confirmDialog } from "../ui.js";
import { store } from "../store.js";
import { pageHead, go, settingsUrl, scopeLabel, statStrip, percent } from "../shared.js";

async function call(method, section, body, scope) {
  const init = method === "GET" ? { cache: "no-store" } : { method, headers: { "Content-Type": "application/json", "X-Board-Token": store.token }, body: JSON.stringify(body) };
  let r;
  try { r = await fetch(settingsUrl(section, scope), init); } catch { return { ok: false, status: 0, json: { error: "The board did not answer." } }; }
  let json = {};
  try { json = await r.json(); } catch { /* keep the empty body */ }
  return { ok: r.ok, status: r.status, json };
}

const EFFORTS = [["", "default"], ["low", "low"], ["medium", "medium"], ["high", "high"], ["xhigh", "xhigh"], ["max", "max"]];
const MODELS = [["", "default"], ["fable", "fable"], ["opus", "opus"], ["sonnet", "sonnet"]];
const clock = (s) => { const d = new Date(s); return isNaN(d) ? String(s || "") : d.toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }); };
const WINDOWS = 3;                      // side assessor (or the assessment in its place), orchestrator, live sprint
const liveSprint = () => store.state.sprints.find((s) => s.state === "running" || s.state === "closing") || null;
const note = (cls, ...kids) => h("p", { class: cls }, ...kids);

const hhmm = (s) => { const d = new Date(s * 1000); return [d.getHours(), d.getMinutes()].map((n) => String(n).padStart(2, "0")).join(":"); };
const sprintKey = (sp) => (sp ? JSON.stringify([sp.id, sp.name]) : "");      // what the page draws of the running sprint

/* The one state line of a window's row: what it says, from what the windows read reported. */
function stateText(running, w, assessing) {
  const why = w && w.why ? " (" + w.why + ")" : "";
  const when = w && w.held_until > Date.now() / 1000 ? "held until " + hhmm(w.held_until) : "at the next turn end" + why;     // the operator's typed hold, while it stands
  return !running ? "stopped" : w && w.rotating ? "rotating now" : w && w.deferred ? "running · rotation deferred" : w && w.pending ? "rotation pending: " + when : assessing ? "running an assessment" : "running";
}

class ViewManaged extends HTMLElement {
  connectedCallback() {
    this.className = "page";
    this.head = pageHead({ title: "Managed windows" });
    this.body = h("div", { class: "st-stack" });
    this.stats = statStrip(); this.runNote = h("span", { class: "bp-n" });
    this.msg = h("div", { class: "st-msg", role: "status" });
    this.append(this.head.el, h("div", { class: "page-body narrow" }, this.msg, this.body));
    this.scope = store.scope; this.draft = null; this.start = {}; this.busy = false;     // the repo this page was opened on: every call below stays on it
    this.unsubscribe = store.subscribe(() => this.followSprint());
    this.load();
  }
  disconnectedCallback() { this.unsubscribe?.(); }

  /* The store decides the sprint's row, its Start row and the running counts: those alone are drawn again, and only when the
     running sprint changed, so a focused field and typed text elsewhere stay. */
  followSprint() {
    const sprint = liveSprint();
    if (!this.data || store.scope !== this.scope || sprintKey(sprint) === this.sprintDrawn) return;
    this.sprintDrawn = sprintKey(sprint);
    this.querySelector('[data-window="sprint"]').replaceWith(this.sprintRow(sprint));
    this.querySelector('[data-start="sprint"]').replaceWith(this.sprintStart(sprint));
    this.counts(sprint);
  }

  async load() {
    this.busy = true; this.draw();                  // a page that is reloading shows its buttons off: a click on one would be dropped by `act`
    const r = await call("GET", "managed", undefined, this.scope);
    this.busy = false;
    if (r.ok) this.take(r.json); else { this.data = null; this.fail(r.json.error || "The read failed."); this.body.replaceChildren(); }
  }
  take(j) {
    this.data = j.data; this.version = j.version; this.draft = { ...j.data.settings };
    this.fail(""); this.draw();
  }
  fail(text) { this.msg.className = "st-msg" + (text ? " bad" : ""); setText(this.msg, text); }

  /* One click: post it, show the script's sentence on a refusal, the new page on success. */
  async act(body, done) {
    if (this.busy) return;
    this.busy = true; this.draw();
    const r = await call("POST", "managed", Object.assign({ expect: this.version }, body), this.scope);
    this.busy = false;
    if (r.ok) { this.take(r.json); toast({ title: done, body: body.action === "reframe" ? undefined : r.json.note || undefined, kind: "action", icon: "checkc", life: 4000 }); }
    else if (r.status === 409 && r.json.current) { this.take(r.json.current); this.fail(r.json.error + " The page now shows the current state."); }
    else { this.fail(r.json.error || "Nothing was done."); this.draw(); }
  }
  async windowAct(role, action, done) {            // Rotate now and Wake are the windows section's own buttons
    if (this.busy) return;
    this.busy = true; this.draw();
    const r = await call("POST", "windows", { expect: this.data.windows_version, role, action }, this.scope);
    this.busy = false;
    if (r.ok) toast({ title: done, kind: "action", icon: "checkc", life: 3500 });
    await this.load();                              // the reload clears the message line, so a refusal is shown after it
    if (!r.ok) this.fail(r.json.error || "Nothing was done.");
  }
  async ask(opts, body, done) {
    const got = await confirmDialog(opts);
    if (got) this.act(Object.assign(body, got.pid ? { pid: Number(got.pid) } : {}), done);
  }

  draw() {
    const d = this.data;
    if (!d) return;
    const fam = d.family.id;
    setText(this.head.el.querySelector(".sub"), [scopeLabel(), fam ? "family " + fam : ""].filter(Boolean).join(" · "));
    const sprint = liveSprint();
    this.sprintDrawn = sprintKey(sprint);
    this.body.replaceChildren(
      this.stats.el,
      h("p", { class: "muted" }, "The windows that run this repo on their own. Each rotates itself through its resume file. The side assessor keeps running beside sprints."),
      h("div", { class: "card st-card", "data-family": fam }, h("div", { class: "st-actions" },
        h("b", null, "Family"), h("code", null, fam || "none yet"), h("span", { class: "muted" }, fam ? `Session names start with ${fam}. Messages go only to those sessions.` : "No family name yet. The canary makes one at its next run."),
        this.btn("Refresh", () => this.load()))),
      this.sessions(sprint),
      h("div", { class: "mw-two" }, this.workingFrom(), this.activity()),
      this.settingsCard(), this.startCard(sprint));
    this.counts(sprint);
  }

  /* The counts of the strip and of the table's heading. */
  counts(sprint) {
    const d = this.data, side = d.side, orch = d.windows.orchestrator;
    const sideOn = side.running || d.assessment_running;
    const running = [sideOn, orch.running, !!sprint].filter(Boolean).length;
    const pending = [stateText(sideOn, side, d.assessment_running), stateText(orch.running, orch)].filter((t) => t.startsWith("rotation pending")).length;
    const of = (key, label, n) => [key, label, `${n} / ${WINDOWS}`, percent(n, WINDOWS)], a = d.activity;
    this.stats.set([of("running", "Running", running), of("stopped", "Stopped", WINDOWS - running), of("pending", "Rotation pending", pending),
      ["asks", "Open asks", a.open.length, "now"], ["rulings", "Rulings", a.rulings_today, "today"], ["carded", "Sent to you", a.carded_today, "today"]]);
    setText(this.runNote, `running ${running} / ${WINDOWS}`);
  }

  /* A panel of this page: its heading strip, a note beside it, and what it holds. */
  panel(attrs, title, side, ...body) {
    return h("section", Object.assign({ class: "card st-card", "aria-label": title }, attrs), h("h2", { class: "st-h" }, title, side), ...body);
  }
  sessions(sprint) {
    return this.panel({ "data-card": "sessions" }, "Sessions", this.runNote,
      h("table", { class: "st-table mw-windows" },
        h("thead", null, h("tr", null, ["Window", "State", "Rotations", "Last ran in:", "Actions"].map((t) => h("th", null, t)))),
        h("tbody", null, this.sideRow(), this.orchRow(), this.sprintRow(sprint))));
  }
  /* The state line, and under it the pid and start of a running window. A stopped window says so here only; the pill is a
     running window's quiet or talking. */
  stateLine(running, w, extra, assessing) {
    const state = stateText(running, w, assessing);
    const cls = "st-state" + (state.startsWith("rotation pending") ? " due" : "") + (running ? " on" : " off");
    return h("div", { class: "mw-state" }, h("div", { class: "st-lbl" }, h("b", { class: cls }, state), h("small", null, extra)),
      running && w ? h("span", { class: "st-pill" }, w.quiet ? "quiet" : "talking") : h("span"));
  }
  where(role) {
    const t = this.data.targets[role];
    return t ? (t.target === "pid" ? "terminal PID " + t.pid : "a new console") : "never started from here";
  }
  written(w) { return w.resume_at ? "Resume file written " + clock(w.resume_at * 1000) : ""; }
  windowRow(attrs, title, src, running, w, notes, rotations, role, buttons, assessing) {
    const cell = (cls, key, ...kids) => h("td", { class: cls }, h("span", { class: "mw-k" }, key + " "), ...kids);      // the key is read where a row is stacked
    return h("tr", attrs,
      h("td", { class: "mw-name" }, h("b", null, title), h("span", { class: "st-src" }, src)),
      h("td", { class: "mw-what" }, this.stateLine(running, w, running ? (w ? `pid ${w.pid} · since ${clock(w.since)}` : "see Sprints for its orders and Stop") : (w ? "nothing is running it" : "no sprint is running"), assessing), ...notes),
      cell("mw-num mono", "Rotations", rotations),
      cell("mw-where", "Last ran in:", this.where(role)),
      h("td", null, h("div", { class: "mw-acts" }, ...buttons)));
  }
  btn(label, onclick, off, cls = "btn") { return h("button", { class: cls, type: "button", disabled: this.busy || !!off, onclick }, label); }

  sideRow() {
    const d = this.data, s = d.side, name = d.family.id ? d.family.id + "·side-assessor" : "side-assessor", assessing = d.assessment_running;
    const run = s.running || assessing;                 // an assessment window holds the assessor's lock: its pid and state show here, and Quiet and Rotate now act on it
    const stop = assessing ? ["assessor", "assessment window"] : ["side-assessor", "side assessor"];
    const beside = run && d.sprints_live.length;
    const words = assessing       // in assessment mode the line under the state is sentences; else short parts
      ? ["An assessment window is running (assessment mode), not a side assessor.", beside ? "A sprint is running beside it." : "", this.written(s) && this.written(s) + "."].filter(Boolean).join(" ")
      : [this.written(s), beside ? "beside a running sprint" : ""].filter(Boolean).join(" · ");
    return this.windowRow({ "data-window": "side-assessor" }, "Side assessor", name, run, s,
      [words ? note("muted small", words) : null].filter(Boolean),
      String(s.rotations || 0), "side-assessor",
      [this.btn("Check", () => this.ask({ title: "Check", body: `Checks that ${name} is alive: its pid, session, mode and when its log last changed. No message is sent.`, confirm: "Check" }, { action: "ping", role: "side-assessor" }, "Checked"), !s.running),
        this.btn(s.quiet ? "Wake" : "Quiet", () => this.windowAct("assessor", s.quiet ? "wake" : "quiet", s.quiet ? "Window woken" : "Window set quiet"), !run),
        this.btn("Rotate now", () => this.windowAct("assessor", "rotate", "Rotation requested"), !run || s.pending || s.rotating),
        this.btn("Stop", () => this.ask({ title: `Stop the ${stop[1]}?`, body: "It gets /exit at its next turn end and its driver ends. Its resume file stays.", confirm: "Stop", danger: true }, { action: "stop", role: stop[0] }, "Stopped"), !run)],
      assessing);
  }
  orchRow() {
    const d = this.data, w = d.windows.orchestrator, name = d.family.id ? d.family.id + "·orchestrator" : "orchestrator";
    return this.windowRow({ "data-window": "orchestrator" }, "Orchestrator", name, w.running, w,
      [w.resume_at ? note("muted small", this.written(w)) : null].filter(Boolean), String(w.rotations || 0), "orchestrator",
      [this.btn("Check", () => this.ask({ title: "Check", body: `Checks that ${name} is alive: its pid, session, mode and when its log last changed. No message is sent.`, confirm: "Check" }, { action: "ping", role: "orchestrator" }, "Checked"), !w.running),
        this.btn(w.quiet ? "Wake" : "Quiet", () => this.windowAct("orchestrator", w.quiet ? "wake" : "quiet", w.quiet ? "Window woken" : "Window set quiet"), !w.running),
        this.btn("Rotate now", () => this.windowAct("orchestrator", "rotate", "Rotation requested"), !w.running || w.pending || w.rotating),
        this.btn("Stop", () => this.ask({ title: "Stop the orchestrator?", body: "It gets /exit at its next turn end and its driver ends. Its resume file stays.", confirm: "Stop", danger: true }, { action: "stop", role: "orchestrator" }, "Stopped"), !w.running)]);
  }
  sprintRow(sp) {
    return this.windowRow({ "data-window": "sprint" }, "Sprint", sp ? sp.name || sp.id : "no sprint", !!sp, null, [], "n/a", "sprint",
      [this.btn("Open Sprints", () => go("sprints"))]);
  }

  workingFrom() {
    const f = this.data.framing, ids = Object.keys(f.sources || {});
    return this.panel({ "data-card": "framing" }, "What the side assessor is working from", null,
      h("p", { class: "muted small" }, "The goals it found when it first read this repo. A ruling names the one it serves."),
      ids.length ? h("ul", null, ids.map((id) => h("li", null, h("code", null, id), " ", f.sources[id].path || "", f.sources[id].stale ? h("span", { class: "muted" }, " · stale") : null)))
        : h("p", { class: "muted" }, "None recorded yet. It reads them at its first start."),
      h("div", { class: "st-actions" }, h("span", { class: "muted small" }, f.framed ? "Goals read " + f.framed : "Goals not read yet", f.reframe ? " · read-again requested" : ""),
        this.btn("Read the goals again", () => this.ask({ title: "Read the goals again?", body: "At its next start the side assessor re-reads the brain and the goal sources and rebuilds its picture (one full read).", confirm: "Ask for it" }, { action: "reframe" }, "Requested"), f.reframe)));
  }
  activity() {
    const a = this.data.activity, l = a.last;
    const count = (label, n) => h("tr", null, h("td", null, label), h("td", { class: "num mono" }, String(n)));
    return this.panel({ "data-card": "activity" }, "Activity", null,
      h("table", { class: "st-table mw-counts" }, h("tbody", null, count("open asks", a.open.length), count("rulings today", a.rulings_today), count("sent to you today", a.carded_today))),
      h("p", { class: "muted small" }, l ? `Last ruling ${l.ruling} ${l.word} on ${l.ref}, asked by ${l.from}` : "No ruling yet."),
      a.open.length ? h("ul", null, a.open.map((x) => h("li", null, h("code", null, x.id), ` ${x.kind} ${x.ref} · ${x.state}` + (Number(x.resends) ? " · re-sent" : "")))) : null,
      h("div", { class: "st-actions" }, this.btn("See settled decisions", () => go("decisions?tab=" + encodeURIComponent(this.scope || "sprint") + "&s=settled"))));   // L34 (WO-195): in a hub's repo scope that repo's own card tab; a plain board and the hub's own home keep `sprint`
  }

  settingsCard() {
    const dr = this.draft, set = (k, v) => { dr[k] = v; this.dirty = true; };
    const num = (k) => { const i = h("input", { class: "input mw-n", type: "number", min: "1", step: "1", "aria-label": k, onchange: () => set(k, Number(i.value)) }); i.value = dr[k]; return i; };
    const row = (lbl, sub, ctl) => h("div", { class: "st-row" }, h("div", { class: "st-lbl" }, h("b", null, lbl), h("small", null, sub)), ctl);
    const word = h("em", { class: "sw-word" }, dr.auto_start ? "on" : "off");
    const box = h("input", { type: "checkbox", "aria-label": "auto start", onchange: () => { set("auto_start", box.checked); setText(word, box.checked ? "on" : "off"); } }); box.checked = !!dr.auto_start;
    const model = h("select", { class: "select", "aria-label": "assessor model", onchange: () => set("model", model.value) }, MODELS.map(([v, l]) => h("option", { value: v }, l)));
    model.value = dr.model || "";
    const effort = h("select", { class: "select", "aria-label": "assessor effort", onchange: () => set("effort", effort.value) }, EFFORTS.map(([v, l]) => h("option", { value: v }, l)));
    effort.value = dr.effort || "";
    const changed = () => Object.fromEntries(Object.keys(dr).filter((k) => dr[k] !== this.data.settings[k]).map((k) => [k, dr[k]]));
    return this.panel({ "data-card": "settings" }, "Settings", h("span", { class: "bp-n" }, "6 rows"),
      row("Start the side assessor when a sprint starts", "Off: you start it here. On: a new sprint starts it if none is running.", h("span", { class: "mw-sw" }, word, h("label", { class: "st-sw" }, box, h("span")))),
      row("Re-send an unanswered ask after (minutes)", "The sprint keeps working meanwhile.", num("resend_min")),
      row("Turn an unanswered ask into a card for you after (minutes)", "It lands on Sprint decisions.", num("card_min")),
      row("When only orders waiting on asks remain, the sprint idles for (minutes)", "Then it stops and the open asks become cards.", num("idle_min")),
      row("Assessor model", "Applies to the side assessor and to Run assessment. Default: the model saved for this repo, else fable.", model),
      row("Assessor effort", "Applies to the side assessor and to Run assessment. Default: the effort saved for this repo, else medium.", effort),
      h("div", { class: "st-actions" }, h("span", { class: "muted small" }, "Takes effect at each window's next start or rotation."),
        this.btn("Save", () => { const v = changed(); if (!Object.keys(v).length) { toast({ title: "Nothing changed", kind: "info", icon: "bell", life: 2500 }); return; } this.act({ action: "settings", values: v }, "Settings saved"); }, false, "btn primary")));
  }

  startRow(role, label, run, doing = "running") {
    const last = this.data.targets[role], st = this.start[role] || (this.start[role] = { target: last && last.target === "pid" ? "pid" : "console", pid: last ? String(last.pid) : "" });
    const tgt = h("select", { class: "select", "aria-label": label + " target", disabled: run || this.busy, onchange: () => { st.target = tgt.value; this.draw(); } },
      h("option", { value: "console" }, "new console"), h("option", { value: "pid" }, "into terminal PID…"));
    tgt.value = st.target;
    const pid = h("input", { class: "input mw-n", type: "text", placeholder: "PID", "aria-label": label + " PID", hidden: st.target !== "pid", disabled: run, oninput: () => { st.pid = pid.value; } });
    pid.value = st.pid;
    const go = this.btn("Start", () => {
      if (st.target === "pid" && !/^\d+$/.test(st.pid.trim())) { this.fail("Enter the terminal's PID (a number)."); return; }
      this.act({ action: "start", role, target: st.target, pid: st.target === "pid" ? Number(st.pid) : undefined }, label + " started");
    }, run, "btn primary");
    return h("div", { class: "st-row", "data-start": role }, h("div", { class: "st-lbl" }, h("b", null, label),
      h("small", null, run ? doing + " · stop it on its row to start it elsewhere" : last ? `stopped · last ran in ${last.target === "pid" ? "terminal PID " + last.pid : "a new console"}` : "stopped")), h("div", { class: "st-actions" }, tgt, pid, go));
  }

  sprintStart(sprint) { return this.startRow("sprint", "Sprint", !!sprint); }

  startCard(sprint) {
    const d = this.data;
    return this.panel({ "data-card": "start" }, "Start a window", null,
      h("p", { class: "muted small" }, "Each window starts in a new console, or typed into a terminal you already have open (for example a VS Code terminal). You name that open terminal by its PID."),
      this.startRow("side-assessor", "Side assessor", d.side.running || d.assessment_running, d.assessment_running ? "running an assessment" : "running"),     // an assessment holds the assessor's lock, as its row above shows
      this.startRow("orchestrator", "Orchestrator", d.windows.orchestrator.running),
      this.sprintStart(sprint),
      h("div", { class: "st-actions" }, h("span", { class: "muted small" }, "Run a full project assessment (assessment mode) in a visible console at the repo root. It refuses while a sprint runs."),
        this.btn("Run assessment", () => this.ask({ title: "Run a project assessment?", body: "Starts the assessor in a new console with the model and effort set under Settings, told to assess this project and write the report.", confirm: "Open console" }, { action: "assess" }, "Console opened"), !!d.sprints_unknown)),
      d.sprints_unknown ? h("p", { class: "st-msg bad", "data-unknown": "sprints" }, `The sprint state is unknown (${d.sprints_unknown}): an assessment is refused until the sprint reader works.`) : null);
  }
}
customElements.define("gb-view-managed", ViewManaged);
