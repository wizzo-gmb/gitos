/* Managed windows (WO-180): the windows that run this repo on their own, one card each (side assessor, orchestrator, sprint), what the side
   assessor works from and has done, the ask timings, Start into a new console or a terminal PID, and Run assessment. The board only asks:
   every read and every change is the owning script's (see board.py "managed windows"). A click is sent with the version the page read; a
   page that is out of date is refused and shown as it is now. */
import { h, setText, toast, confirmDialog } from "../ui.js";
import { store } from "../store.js";
import { pageHead, go, settingsUrl, scopeLabel } from "../shared.js";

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

class ViewManaged extends HTMLElement {
  connectedCallback() {
    this.className = "page";
    this.head = pageHead({ title: "Managed windows" });
    this.body = h("div", { class: "st-stack" });
    this.msg = h("div", { class: "st-msg", role: "status" });
    this.append(this.head.el, h("div", { class: "page-body narrow" }, this.msg, this.body));
    this.scope = store.scope; this.draft = null; this.start = {}; this.busy = false;     // the repo this page was opened on: every call below stays on it
    this.load();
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
    if (r.ok) { this.take(r.json); toast({ title: done, body: r.json.note || undefined, kind: "action", icon: "checkc", life: 4000 }); }
    else if (r.status === 409 && r.json.current) { this.take(r.json.current); this.fail(r.json.error + " The page now shows the current state."); }
    else { this.fail(r.json.error || "Nothing was done."); this.draw(); }
  }
  async windowAct(role, action, done) {            // Rotate now and Wake are the windows section's own buttons
    if (this.busy) return;
    this.busy = true; this.draw();
    const r = await call("POST", "windows", { expect: this.data.windows_version, role, action }, this.scope);
    this.busy = false;
    if (r.ok) toast({ title: done, kind: "action", icon: "checkc", life: 3500 });
    else this.fail(r.json.error || "Nothing was done.");
    await this.load();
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
    const sprint = store.state.sprints.find((s) => s.state === "running" || s.state === "closing");
    this.body.replaceChildren(
      h("p", { class: "muted" }, "The windows that run this repo on their own. Each rotates itself through its resume file; the side assessor keeps running beside sprints."),
      h("div", { class: "card st-card", "data-family": fam }, h("div", { class: "st-actions" },
        h("b", null, "Family"), h("code", null, fam || "none yet"), h("span", { class: "muted" }, fam ? `session names ${fam}·<role> · messages go only to ${fam}·*` : "the canary mints one at its next run"),
        h("span", { class: "muted" }, d.family.source ? "from " + d.family.source + " · managed by the canary" : ""), this.btn("Refresh", () => this.load()))),
      h("div", { class: "st-grid" }, this.sideCard(), this.orchCard(), this.sprintCard(sprint)),
      h("div", { class: "st-grid" }, this.workingFrom(), this.activity()),
      this.settingsCard(), this.startCard(sprint));
  }

  stateLine(running, w, extra) {
    return h("div", { class: "st-row" }, h("div", { class: "st-lbl" }, h("b", null, running && w && w.deferred ? "running · rotation deferred" : running ? "running" : "stopped"), h("small", null, extra)),
      h("span", { class: "st-pill" + (running ? "" : " off") }, running ? (w && w.quiet ? "quiet" : "talking") : "stopped"));
  }
  where(role) {
    const t = this.data.targets[role];
    return h("p", { class: "muted small" }, "Last ran in: ", h("b", null, t ? (t.target === "pid" ? "terminal PID " + t.pid : "a new console") : "never started from here"));
  }
  windowCard(attrs, title, src, running, w, body, buttons) {
    return h("div", Object.assign({ class: "card st-card" }, attrs), h("h2", { class: "st-h" }, title, h("span", { class: "st-src" }, src)),
      this.stateLine(running, w, w && w.running ? `pid ${w.pid} · since ${clock(w.since)} · ${w.rotations} rotation${w.rotations === 1 ? "" : "s"}` : "no driver holds this window's lock"),
      ...body, h("div", { class: "st-actions" }, ...buttons));
  }
  btn(label, onclick, off, cls = "btn") { return h("button", { class: cls, type: "button", disabled: this.busy || !!off, onclick }, label); }

  sideCard() {
    const d = this.data, s = d.side, name = d.family.id ? d.family.id + "·side-assessor" : "side-assessor", run = s.running;
    const stop = d.assessment_running ? ["assessor", "assessment window"] : ["side-assessor", "side assessor"];
    return this.windowCard({ "data-window": "side-assessor" }, "Side assessor", name, run, s,
      [h("p", { class: "muted small" }, d.assessment_running ? "An assessment window is running (assessment mode), not a side assessor. " : "", "Resume: ", h("code", null, "assessments/RESUME.md"),
        run && d.sprints_live.length ? " · beside a running sprint" : "", h("br"), `Rotations ${s.rotations || 0}`), this.where("side-assessor")],
      [this.btn("Check", () => this.ask({ title: "Check", body: `Checks that ${name} is alive: its pid, session, mode and when its log last changed. No message is sent.`, confirm: "Check" }, { action: "ping", role: "side-assessor" }, "Checked"), !run),
        this.btn(s.quiet ? "Wake" : "Quiet", () => this.windowAct("assessor", s.quiet ? "wake" : "quiet", s.quiet ? "Window woken" : "Window set quiet"), !run),
        this.btn("Rotate now", () => this.windowAct("assessor", "rotate", "Rotation requested"), !run || s.pending || s.rotating),
        this.btn("Stop", () => this.ask({ title: `Stop the ${stop[1]}?`, body: "It gets /exit at its next turn end and its driver ends. Its resume file stays.", confirm: "Stop", danger: true }, { action: "stop", role: stop[0] }, "Stopped"), !run && !d.assessment_running)]);
  }
  orchCard() {
    const d = this.data, w = d.windows.orchestrator, name = d.family.id ? d.family.id + "·orchestrator" : "orchestrator";
    return this.windowCard({ "data-window": "orchestrator" }, "Orchestrator", name, w.running, w,
      [h("p", { class: "muted small" }, "Resume: ", h("code", null, w.resume), w.resume_at ? " · written " + clock(w.resume_at * 1000) : ""), this.where("orchestrator")],
      [this.btn("Check", () => this.ask({ title: "Check", body: `Checks that ${name} is alive: its pid, session, mode and when its log last changed. No message is sent.`, confirm: "Check" }, { action: "ping", role: "orchestrator" }, "Checked"), !w.running),
        this.btn(w.quiet ? "Wake" : "Quiet", () => this.windowAct("orchestrator", w.quiet ? "wake" : "quiet", w.quiet ? "Window woken" : "Window set quiet"), !w.running),
        this.btn("Rotate now", () => this.windowAct("orchestrator", "rotate", "Rotation requested"), !w.running || w.pending || w.rotating),
        this.btn("Stop", () => this.ask({ title: "Stop the orchestrator?", body: "It gets /exit at its next turn end and its driver ends. Its resume file stays.", confirm: "Stop", danger: true }, { action: "stop", role: "orchestrator" }, "Stopped"), !w.running)]);
  }
  sprintCard(sp) {
    const run = !!sp;
    return h("div", { class: "card st-card", "data-window": "sprint" }, h("h2", { class: "st-h" }, "Sprint", h("span", { class: "st-src" }, sp ? sp.name || sp.id : "no sprint")),
      this.stateLine(run, null, run ? "see Sprints for its orders and Stop" : "no sprint driver is running"), this.where("sprint"),
      h("div", { class: "st-actions" }, this.btn("Open Sprints", () => go("sprints"))));
  }

  workingFrom() {
    const f = this.data.framing, ids = Object.keys(f.sources || {});
    return h("div", { class: "card st-card", "data-card": "framing" }, h("h2", { class: "st-h" }, "What the side assessor is working from"),
      h("p", { class: "muted small" }, "Its goal sources, found at its last first framing. A ruling names the one it serves."),
      ids.length ? h("ul", null, ids.map((id) => h("li", null, h("code", null, id), " ", f.sources[id].path || "", f.sources[id].stale ? h("span", { class: "muted" }, " · stale") : null)))
        : h("p", { class: "muted" }, "None recorded yet: it frames at its first load."),
      h("div", { class: "st-actions" }, h("span", { class: "muted small" }, f.framed ? "Framed " + f.framed : "Not framed yet", f.reframe ? " · re-frame requested" : ""),
        this.btn("Re-frame", () => this.ask({ title: "Re-frame the side assessor?", body: "Writes 'reframe requested <date> (owner)' into assessments/RESUME.md. At its next load it re-reads the brain and the goal sources and rebuilds its picture (one full read).", confirm: "Request re-frame" }, { action: "reframe" }, "Re-frame requested"), f.reframe)));
  }
  activity() {
    const a = this.data.activity, l = a.last;
    return h("div", { class: "card st-card", "data-card": "activity" }, h("h2", { class: "st-h" }, "Activity"),
      h("div", { class: "st-actions" }, h("span", null, h("b", null, String(a.open.length)), " open asks"), h("span", null, h("b", null, String(a.rulings_today)), " rulings today"), h("span", null, h("b", null, String(a.carded_today)), " sent to you today")),
      h("p", { class: "muted small" }, l ? `Last ruling ${l.ruling} ${l.word} on ${l.ref}, asked by ${l.from}` : "No ruling yet."),
      a.open.length ? h("ul", null, a.open.map((x) => h("li", null, h("code", null, x.id), ` ${x.kind} ${x.ref} · ${x.state}` + (Number(x.resends) ? " · re-sent" : "")))) : null,
      h("div", { class: "st-actions" }, h("span", { class: "muted small" }, "Rulings record: " + a.record),
        this.btn("See settled decisions", () => go("decisions?tab=" + encodeURIComponent(this.scope || "sprint") + "&s=settled"))));   // L34 (WO-195): in a hub's repo scope that repo's own card tab; a plain board and the hub's own home keep `sprint`
  }

  settingsCard() {
    const dr = this.draft, set = (k, v) => { dr[k] = v; this.dirty = true; };
    const num = (k) => { const i = h("input", { class: "input", type: "number", min: "1", step: "1", "aria-label": k, style: { width: "6rem" }, onchange: () => set(k, Number(i.value)) }); i.value = dr[k]; return i; };
    const row = (lbl, sub, ctl) => h("div", { class: "st-row" }, h("div", { class: "st-lbl" }, h("b", null, lbl), h("small", null, sub)), ctl);
    const box = h("input", { type: "checkbox", "aria-label": "auto start", onchange: () => set("auto_start", box.checked) }); box.checked = !!dr.auto_start;
    const model = h("select", { class: "select", "aria-label": "assessor model", onchange: () => set("model", model.value) }, MODELS.map(([v, l]) => h("option", { value: v }, l)));
    model.value = dr.model || "";
    const effort = h("select", { class: "select", "aria-label": "assessor effort", onchange: () => set("effort", effort.value) }, EFFORTS.map(([v, l]) => h("option", { value: v }, l)));
    effort.value = dr.effort || "";
    const changed = () => Object.fromEntries(Object.keys(dr).filter((k) => dr[k] !== this.data.settings[k]).map((k) => [k, dr[k]]));
    return h("div", { class: "card st-card", "data-card": "settings" }, h("h2", { class: "st-h" }, "Settings", h("span", { class: "st-src" }, "managed/side-settings.json")),
      row("Start the side assessor when a sprint launches", "Off: you start it here. On: the sprint launcher starts it if none is running.", h("label", { class: "st-sw" }, box, h("span"))),
      row("Re-send an unanswered ask after (minutes)", "The sprint keeps working meanwhile.", num("resend_min")),
      row("Turn an unanswered ask into a card for you after (minutes)", "It lands on Sprint decisions.", num("card_min")),
      row("When only orders waiting on asks remain, the sprint idles for (minutes)", "Then it stops and the open asks become cards.", num("idle_min")),
      row("Assessor model", "Applies to the side assessor and to Run assessment. Default: the repo's managed-defaults.json row, else fable.", model),
      row("Assessor effort", "Applies to the side assessor and to Run assessment. Default: the repo's managed-defaults.json row, else medium.", effort),
      h("div", { class: "st-actions" }, h("span", { class: "muted small" }, "Takes effect at each window's next start or rotation."),
        this.btn("Save", () => { const v = changed(); if (!Object.keys(v).length) { toast({ title: "Nothing changed", kind: "info", icon: "bell", life: 2500 }); return; } this.act({ action: "settings", values: v }, "Settings saved"); }, false, "btn primary")));
  }

  startCard(sprint) {
    const d = this.data, rows = [["side-assessor", "Side assessor", d.side.running], ["orchestrator", "Orchestrator", d.windows.orchestrator.running], ["sprint", "Sprint", !!sprint]];
    const line = ([role, label, run]) => {
      const last = d.targets[role], st = this.start[role] || (this.start[role] = { target: last && last.target === "pid" ? "pid" : "console", pid: last ? String(last.pid) : "" });
      const tgt = h("select", { class: "select", "aria-label": label + " target", disabled: run || this.busy, onchange: () => { st.target = tgt.value; this.draw(); } },
        h("option", { value: "console" }, "new console"), h("option", { value: "pid" }, "into terminal PID…"));
      tgt.value = st.target;
      const pid = h("input", { class: "input", type: "text", placeholder: "PID", "aria-label": label + " PID", hidden: st.target !== "pid", disabled: run, style: { width: "6rem" }, oninput: () => { st.pid = pid.value; } });
      pid.value = st.pid;
      const go = this.btn("Start", () => {
        if (st.target === "pid" && !/^\d+$/.test(st.pid.trim())) { this.fail("Enter the terminal's PID (a number)."); return; }
        this.act({ action: "start", role, target: st.target, pid: st.target === "pid" ? Number(st.pid) : undefined }, label + " started");
      }, run, "btn primary");
      return h("div", { class: "st-row", "data-start": role }, h("div", { class: "st-lbl" }, h("b", null, label),
        h("small", null, run ? "running · stop it on its card to start it elsewhere" : last ? `stopped · last ran in ${last.target === "pid" ? "terminal PID " + last.pid : "a new console"}` : "stopped")), h("div", { class: "st-actions" }, tgt, pid, go));
    };
    return h("div", { class: "card st-card", "data-card": "start" }, h("h2", { class: "st-h" }, "Start a window"),
      h("p", { class: "muted small" }, "Each window starts in a new console, or typed into a terminal you already have open (for example a VS Code terminal), named by its PID."),
      ...rows.map(line),
      h("div", { class: "st-actions" }, h("span", { class: "muted small" }, "Run a full project assessment (assessment mode) in a visible console at the repo root. It refuses while a sprint runs."),
        this.btn("Run assessment", () => this.ask({ title: "Run a project assessment?", body: "Starts the assessor in a new console with the model and effort set under Settings, told to assess this project and write the report.", confirm: "Open console" }, { action: "assess" }, "Console opened"), !!d.sprints_unknown)),
      d.sprints_unknown ? h("p", { class: "st-msg bad", "data-unknown": "sprints" }, `The sprint state is unknown (${d.sprints_unknown}): an assessment is refused until the sprint reader works.`) : null);
  }
}
customElements.define("gb-view-managed", ViewManaged);
