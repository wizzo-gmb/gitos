/* Settings: this repo's settings, one section per owning script (WO-174). Each section reads its state from the board when it is
   opened (the board asks the owning script; this page keeps no copy beyond the draft being edited). A save sends only what
   changed, with the version it read; the board re-reads, refuses a value that changed underneath (and shows the current one),
   writes through the owning script, re-reads, and the panel shows what the script reports. A failed read is shown and disables save. */
import { h, setText, toast, icon } from "../ui.js";
import { store } from "../store.js";
import { pageHead, hashOf, route, settingsUrl, scopeLabel } from "../shared.js";

const SECTIONS = [{ value: "lenses", label: "Lenses" }, { value: "models", label: "Models" }, { value: "sessions", label: "Sessions" },
  { value: "windows", label: "Windows" }, { value: "cleanup", label: "Cleanup" }, { value: "federation", label: "Federation" }, { value: "harness", label: "Harness" }, { value: "readonly", label: "Read-only" }];

async function api(method, section, body, scope) {
  const init = method === "GET" ? { cache: "no-store" } : { method, headers: { "Content-Type": "application/json", "X-Board-Token": store.token }, body: JSON.stringify(body) };
  let r;
  try { r = await fetch(settingsUrl(section, scope), init); } catch (e) { return { ok: false, status: 0, json: { error: "The board did not answer." } }; }
  let json = {};
  try { json = await r.json(); } catch { /* keep the empty body */ }
  return { ok: r.ok, status: r.status, json };
}

const sw = (checked, onChange, label) => {
  const input = h("input", { type: "checkbox", "aria-label": label, onchange: () => onChange(input.checked) });
  input.checked = !!checked;
  return h("label", { class: "st-sw" }, input, h("span"));
};
const row = (lbl, sub, control) => h("div", { class: "st-row" }, h("div", { class: "st-lbl" }, h("b", null, lbl), sub ? h("small", null, sub) : null), control);
const sel = (options, value, onChange, label) => {
  const s = h("select", { class: "select", "aria-label": label, onchange: () => onChange(s.value) }, options.map((o) => h("option", { value: o }, o)));
  s.value = value;
  return s;
};

/* One section: `load` reads it, `view` draws the draft, `diff` is the body of a save (null when nothing changed). */
class Section {
  constructor(name, src, ui) {
    this.name = name; this.ui = ui; this.src = src; this.scope = store.scope;     // the repo this page was opened on: every call stays on it
    this.el = h("div", { class: "card st-card" });
    this.msg = h("div", { class: "st-msg", role: "status" });
    this.save = h("button", { class: "btn primary", type: "button", onclick: () => this.submit() }, "Save");
    this.revert = h("button", { class: "btn", type: "button", onclick: () => { this.draft = this.fresh(); this.draw(); } }, "Revert");
    this.body = h("div"); this.grants = h("div"); this.pending = null;
    this.el.append(h("h2", { class: "st-h" }, ui.title, h("span", { class: "st-src" }, src)), h("p", { class: "muted" }, ui.hint), this.body, this.msg, this.grants,
      h("div", { class: "st-actions" }, h("span", { class: "muted small" }, ui.note), this.revert, this.save));
    this.data = null; this.version = null; this.error = null; this.draft = null; this.busy = false;
  }
  async load() {
    this.busy = true; this.draw();
    const r = await api("GET", this.name, undefined, this.scope);
    this.busy = false;
    if (r.ok) { this.take(r.json); this.error = null; } else { this.error = r.json.error || "The read failed."; this.data = null; }
    this.draw();
  }
  take(j) { this.pending = null; this.data = j.data; this.version = j.version; this.machine = j.machine || []; this.draft = this.fresh(); }
  async submit() {
    const body = this.diff();
    if (!body || this.busy) return;
    this.busy = true; this.pending = null; this.draw();
    const r = await api("POST", this.name, Object.assign({ expect: this.version }, body), this.scope);
    this.busy = false;
    if (r.status === 202) {                                // a consent card was made (a 2xx, so it is tested before `ok`): nothing is applied until it is approved
      this.pending = r.json; this.note = { text: r.json.error };
    } else if (r.ok) {
      this.take(r.json); this.msg.className = "st-msg"; this.note = null;
      toast({ title: this.ui.title + " saved", body: "Shown as the script reports it.", kind: "action", icon: "checkc", life: 3500 });
    } else if (r.status === 409 && r.json.current) {
      this.take(r.json.current); this.note = { bad: true, text: r.json.error + " The current value is shown." };
    } else {
      this.note = { bad: true, text: (r.json.error || "Not saved.") };
    }
    this.draw();
  }
  /* One line under a machine-wide block, in a repo scope only: the read's `machine` lists the keys of this section that every repo shares. */
  machineNote(key) { return this.scope && this.machine?.includes(key) ? h("p", { class: "muted small" }, "Applies to the whole machine.") : null; }
  draw() {
    const failed = !!this.error, dirty = !failed && !!this.draft && !!this.diff();
    this.body.replaceChildren(failed ? h("div", { class: "st-err" }, icon("alert"), h("span", null, h("b", null, "Could not read this setting. "), this.error, " Saving is off until it reads.")) : this.data ? this.view() : h("p", { class: "muted st-reading", "aria-busy": "true" }, "Reading from " + this.src.split(" · ").pop() + "…"));
    this.save.disabled = failed || !dirty || this.busy; this.revert.disabled = !dirty || this.busy;
    this.msg.className = "st-msg" + (this.note?.bad ? " bad" : "");
    setText(this.msg, this.note ? this.note.text : "");
    this.grants.replaceChildren(...(this.pending ? [h("div", { class: "st-consent" }, h("b", null, "Waiting for your approval (card " + this.pending.card + ")"),
      h("ul", null, (this.pending.grants || []).map((g) => h("li", null, g))))] : []));
  }
}

class Lenses extends Section {
  constructor() {
    super("lenses", "lenses.json · lenses.py", { title: "Lenses", hint: "A lens is extra guidance a role reads before it works. Only the lenses switched on here are read.", note: "A switch changes only this repo's lens list; your global library is never edited. Use in this repo copies a global lens into this repo." });
  }
  fresh() {
    const d = this.data, on = {};
    for (const l of [...d.active, ...d.inactive]) on[`${l.layer}:${l.name}`] = l.layer === "global" ? d.global.includes(l.name) : !d.repo_off.includes(l.name);
    return { enabled: d.enabled, on, imports: {} };
  }
  diff() {
    const base = this.fresh(), out = {};
    if (this.draft.enabled !== base.enabled) out.enabled = this.draft.enabled;
    const lenses = {};
    for (const [k, v] of Object.entries(this.draft.on)) if (v !== base.on[k]) lenses[k] = v;
    if (Object.keys(lenses).length) out.lenses = lenses;
    const imports = Object.keys(this.draft.imports).filter((n) => this.draft.imports[n]).sort();
    if (imports.length) out.import = imports;
    return Object.keys(out).length ? out : null;
  }
  view() {
    const d = this.draft, mine = new Set(Object.keys(d.on).filter((k) => k.startsWith("repo:")).map((k) => k.slice(5)));
    const keys = (layer) => Object.keys(d.on).filter((k) => k.startsWith(layer + ":")).sort();
    const repo = keys("repo"), glob = keys("global");
    const globalRow = (k) => {
      const name = k.slice(7);
      if (mine.has(name)) return row(name, "global library; this repo has its own copy, which is the one used", h("span", { class: "st-tag" }, "in this repo"));
      const use = h("button", { class: "btn sm", type: "button", "aria-pressed": String(!!d.imports[name]), title: "Copy this lens into this repo's agents folder", onclick: () => { d.imports[name] = !d.imports[name]; this.draw(); } }, d.imports[name] ? "Will copy on save" : "Use in this repo");
      return row(name, "global library", h("span", { class: "st-model" }, use, sw(d.on[k], (v) => { d.on[k] = v; this.draw(); }, name + " (global)")));
    };
    const kids = [row("Lenses on", "Off means no role reads any lens in this repo.", sw(d.enabled, (v) => { d.enabled = v; this.draw(); }, "Lenses on"))];
    kids.push(h("h3", { class: "st-h" }, "This repo", h("span", { class: "st-src" }, repo.length + (repo.length === 1 ? " lens" : " lenses"))));
    kids.push(repo.length ? repo.map((k) => row(k.slice(5), "this repo", sw(d.on[k], (v) => { d.on[k] = v; this.draw(); }, k.slice(5)))) : h("p", { class: "muted small" }, "None yet. Add a .md file to this repo's agents folder, or copy one from the global library with Use in this repo."));
    kids.push(h("h3", { class: "st-h" }, "Global library", h("span", { class: "st-src" }, this.data.global_dir || "")), this.machineNote("global_dir"));
    kids.push(glob.length ? glob.map(globalRow) : h("p", { class: "muted small" }, this.data.global_found === false ? "No global lens library was found at that folder." : "The global library holds no lenses."));
    return h("div", null, kids);
  }
}

const TIER_ORDER = ["light", "standard", "deep"];
const TIER_USE = { light: "light work: bounded judgment with reliable checks", standard: "the default for workers", deep: "deep work: ambiguity only the work answers, or consequential choices" };

class Models extends Section {
  constructor() {
    super("models", "model-optimization.json · model_optimization.py configure", { title: "Model optimization", hint: "Which model and effort each dispatch tier uses. A save is checked by the script that owns the mapping.", note: "The catalog and the session record are read-only." });
    this.harness = null; this.localHere = null;
  }
  /* The Local model card's answer for this repo (WO-192): a tier at or below its highest tier is sent to the local model when the repo's mode is default-local. Shown read-only; local is never a choice below. */
  setLocal(d) { this.localHere = d ? { ...d.local_here, model: d.machine.model } : null; if (this.data) this.draw(); }
  localTier(tier) { const l = this.localHere; return !!l && l.automatic && TIER_ORDER.indexOf(tier) >= 0 && TIER_ORDER.indexOf(tier) <= TIER_ORDER.indexOf(l.max_tier); }
  harnesses() { return Object.keys(this.data?.harnesses || {}); }
  fresh() {
    const m = this.data.harnesses[this.harness || this.harnesses()[0]], choices = {};
    for (const [n, c] of Object.entries(m?.choices || {})) choices[n] = { model: c.model, effort: c.effort };
    return { enabled: this.data.enabled, choices };
  }
  take(j) { this.data = j.data; this.version = j.version; this.flags = j.defaults_flags || []; this.flagsError = j.defaults_flags_error || ""; if (!this.harnesses().includes(this.harness)) this.harness = this.harnesses()[0] || null; this.draft = this.fresh(); }
  diff() {
    const base = this.fresh(), out = {}, choices = {};
    if (this.draft.enabled !== base.enabled) out.enabled = this.draft.enabled;
    for (const [n, c] of Object.entries(this.draft.choices)) {
      const b = base.choices[n], ch = {};
      if (c.model !== b.model) ch.model = c.model;
      if (c.effort !== b.effort) ch.effort = c.effort;
      if (Object.keys(ch).length) choices[n] = ch;
    }
    if (Object.keys(choices).length) { out.choices = choices; out.harness = this.harness; }
    return Object.keys(out).length ? out : null;
  }
  view() {
    const d = this.draft, m = this.data.harnesses[this.harness], kids = [row("Optimization on", "Off keeps the mapping but stops all routing.", sw(d.enabled, (v) => { d.enabled = v; this.draw(); }, "Optimization on"))];
    if (this.flags?.length || this.flagsError) kids.unshift(h("div", { class: "st-err" }, icon("alert"), h("span", null, h("b", null, "Re-check: "),
      this.flagsError ? "the saved managed-session defaults could not be checked against this mapping (" + this.flagsError + "). " : "these saved managed-session defaults no longer pass the drivers' preflight: ",
      this.flags.map((f) => h("span", null, h("b", null, f.role), ": ", f.problems.join(" "), " ")),
      h("button", { class: "btn", type: "button", onclick: () => this.el.dispatchEvent(new CustomEvent("settings-open", { bubbles: true, detail: "sessions" })) }, "Open Managed sessions"))));
    if (!m) { kids.push(h("p", { class: "muted" }, "No harness is configured. Configure one with model_optimization.py configure.")); return h("div", null, kids); }
    if (this.harnesses().length > 1) kids.push(row("Harness", null, sel(this.harnesses(), this.harness, (v) => { this.harness = v; this.draft = this.fresh(); this.draw(); }, "Harness")));
    const models = Object.keys(m.catalog.models), tiers = (n) => Object.entries(m.tiers || {}).filter(([, t]) => (Array.isArray(t) ? t : [t]).includes(n)).map(([k]) => k);
    const table = h("table", { class: "st-table st-even" }, h("thead", null, h("tr", null, ["Choice", "Used for", "Model", "Effort"].map((t) => h("th", null, t)))),
      h("tbody", null, Object.keys(d.choices).sort((a, b) => m.choices[a].rank - m.choices[b].rank).map((n) => {
        const c = d.choices[n], efforts = m.catalog.models[c.model]?.efforts || [c.effort];
        if (!efforts.includes(c.effort)) c.effort = efforts[0];
        const lead = n === m.ceiling;                      // the lead is the session's own model: shown, never edited here
        return h("tr", { "data-choice": n }, h("td", null, n, lead ? h("span", { class: "st-pill", title: "The top choice: the model the lead session itself runs. Read-only here." }, "read-only") : null), h("td", { class: "muted" }, tiers(n).map((x) => TIER_USE[x] || x).join("; ") || (lead ? "the lead session itself" : "no tier uses it"),
            tiers(n).filter((x) => this.localTier(x)).map((x) => h("span", { class: "st-pill", "data-local-tier": x, title: "This repo's local mode is default-local: orders at the " + x + " tier run on the local model. Set on the Local model card." }, "→ local: " + (this.localHere.model || "no model set")))),
          h("td", null, lead ? h("span", { class: "st-fixed" }, c.model) : sel(models, c.model, (v) => { c.model = v; this.draw(); }, n + " model")),
          h("td", null, lead ? h("span", { class: "st-fixed" }, c.effort) : sel(efforts, c.effort, (v) => { c.effort = v; this.draw(); }, n + " effort")));
      })));
    kids.push(h("div", { class: "st-scroll" }, table));
    return h("div", null, kids);
  }
}

/* Local model (WO-192): send an order to a model server of your own. Off by default; with no config only the switch shows. The server, model,
   thinking, tier ceiling, slots and key are machine-wide; the mode is this repo's. A save, the Test and a Stop go through
   `local_dispatch.py`; the API key is write-only (typed here, sent once, never read back: the page only ever learns `set` or `unset`).
   The endpoint pool (WO-255) is the manager right under the on/off switch (WO-258): a section that folds, one row per endpoint with the
   implicit `default` (the top-level fields, in their own fold under it) first. A row adds, edits, tests and removes one endpoint through
   the same CLI; Test all walks the whole pool, one result per endpoint. What is folded is remembered in this browser only. */
const THINKING = ["off", "low", "medium", "high"], CUSTOM = "custom";
const LOCAL_MODES = [["inherit", "inherit: only when you say an order is local"], ["default-local", "default-local: automatic within the highest tier"], ["off", "off: never in this repo"]];
const num = (s) => (/^\d+$/.test(String(s).trim()) ? Number(s) : String(s).trim());
const clock = (s) => Math.floor(s / 3600) + ":" + String(Math.floor(s % 3600 / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
const EP_NAME_RE = /^[a-z0-9][a-z0-9_-]{0,31}$/;
const foldKey = (scope, id) => "gb-fold:" + (scope || "local") + ":local-" + id;   /* keyed by board (the origin and the tab) and card */
const LIVE_RUN = ["starting", "running", "lost"];
const FAILED_RUN = ["failed", "timeout", "context-full", "server-lost"];   /* final states that mean the run did not finish its order */
async function localGet(path, scope) {
  try { const r = await fetch(path + (scope ? (path.includes("?") ? "&" : "?") + "tab=" + encodeURIComponent(scope) : ""), { cache: "no-store" }); return { ok: r.ok, json: await r.json().catch(() => ({})) }; } catch { return { ok: false, json: { error: "The board did not answer." } }; }
}
/* One line of a run's stream-json log, as text for a person. */
function logLine(line) {
  let o; try { o = JSON.parse(line); } catch { return line.slice(0, 300); }
  if (!o || typeof o !== "object") return line.slice(0, 300);
  if (o.type === "assistant") return (Array.isArray(o.message?.content) ? o.message.content : [o]).map((b) => (b.type === "tool_use" ? "> " + b.name + " " + JSON.stringify(b.input || {}).slice(0, 160) : String(b.text ?? ""))).filter(Boolean).join("\n").slice(0, 600);
  if (o.type === "result") return "result: " + String(o.result ?? "").slice(0, 300) + (o.num_turns != null ? " (" + o.num_turns + " turns)" : "");
  if (o.type === "user") return "(tool result)";
  return o.type + (o.subtype ? " " + o.subtype : "");
}

class Local extends Section {
  constructor() {
    super("local", "gitos-local.json · local_dispatch.py set", { title: "Local model", hint: "Send an order to a model server of your own, with the orchestrator staying on its frontier model. Off by default.", note: "The API key is write-only: it is stored in your machine file and never shown again." });
    this.tested = null; this.runs = []; this.runsError = ""; this.logOrder = null; this.logAfter = null; this.logLines = [];
    this.epTests = {}; this.epForm = null; this.epError = "";   /* the endpoint pool (WO-255): last result per endpoint, the open Add/Edit form */
    this.pool = null; this.folds = {};                          /* what Test all answered; the folds chosen this visit (WO-258) */
    this.runsBox = h("div", { "data-local-runs": "" }); this.logBox = h("div", { "data-local-log": "" });
    this.timer = setInterval(() => this.tick(), 3000);
  }
  fresh() {
    const m = this.data.machine, thinking = String(m.thinking);
    return { enabled: !!m.enabled, base_url: m.base_url || "", model: m.model || "", thinking: THINKING.includes(thinking) ? thinking : CUSTOM, tokens: THINKING.includes(thinking) ? "" : thinking,
      max_tier: m.max_tier, slots: String(m.slots), max_turns: this.dflt("max_turns") ? "" : String(m.max_turns), timeout_s: this.dflt("timeout_s") ? "" : String(m.timeout_s), context_window: m.context_window == null ? "" : String(m.context_window), compact_at: m.compact_at == null ? "" : String(m.compact_at), close_when_done: this.dflt("close_when_done") ? "" : String(m.close_when_done), key: "", clear: false, mode: this.data.repo.mode };
  }
  take(j) {
    const rows = (d) => Object.fromEntries((d?.endpoints || []).map((e) => [e.name, JSON.stringify(e)])), old = rows(this.data);
    super.take(j);
    const now = rows(this.data);                                 /* a result belongs to the values it was measured on: a changed row drops it */
    this.epTests = Object.fromEntries(Object.entries(this.epTests).filter(([n]) => now[n] !== undefined && now[n] === old[n]));
    this.pool = null; this.onData?.(j.data);
  }
  /* A change to the pool re-reads the card; what was typed in the top-level fields and not saved yet stays typed. */
  keepDraft(change) {
    const before = this.data ? this.fresh() : {}, mine = this.draft || {};
    change();
    for (const k of Object.keys(mine)) if (mine[k] !== before[k]) this.draft[k] = mine[k];
  }
  async submit() {
    if (this.draft?.key.trim() || this.draft?.clear) this.epTests = {};   /* endpoints inherit the key, and a row never shows it changed */
    await super.submit();
  }
  dflt(k) { return (this.data.default || []).includes(k); }   /* a limit left at its built-in value: blank here, the built-in shown as the hint */
  diff() {
    const d = this.draft, m = this.data.machine, out = {};
    const thinking = d.thinking === CUSTOM ? num(d.tokens) : d.thinking;
    if (d.enabled !== !!m.enabled) out.enabled = d.enabled;
    if (d.enabled || d.enabled !== !!m.enabled) {
      for (const [k, v] of [["base_url", d.base_url.trim()], ["model", d.model.trim()], ["thinking", thinking], ["max_tier", d.max_tier], ["slots", num(d.slots)]]) if (String(v) !== String(m[k] ?? "")) out[k] = v;
      for (const k of ["max_turns", "timeout_s", "context_window", "compact_at", "close_when_done"]) {      /* blank = the built-in: saved as null (`set --unset`), never as a number */
        const v = String(d[k]).trim();
        if (v === "" ? (k === "context_window" || k === "compact_at" ? m[k] != null : !this.dflt(k)) : String(num(v)) !== String(m[k] ?? "")) out[k] = v === "" ? null : num(v);
      }
      if (d.mode !== this.data.repo.mode) out.mode = d.mode;
      if (d.key.trim()) out.api_key = d.key.trim();
      if (d.clear) out.clear_key = true;
    }
    return Object.keys(out).length ? out : null;
  }
  edit(fn) { fn(); this.draw(); }
  field(label, input) { return row(label, null, input); }
  text(key, label, props) { const i = h("input", { class: "input", type: "text", "aria-label": label, value: this.draft[key], oninput: () => { this.draft[key] = i.value; this.touch(); }, ...props }); return i; }
  touch() { const dirty = !!this.diff(); this.save.disabled = !dirty || this.busy; this.revert.disabled = !dirty || this.busy; }
  hasDefault() { return (this.data.endpoints || []).some((e) => e.name === "default"); }
  /* The Test under the default server's fields: it tries what is typed. Once the pair is saved it is pinned to `default`, so the typed
     URL, model and key are never tried against (or sent to) another endpoint; the rows are walked by Test all. */
  async test() {
    if (this.busy || this.testing) return;
    const d = this.draft, m = this.data.machine, pinned = this.hasDefault();
    const thinking = d.thinking === CUSTOM ? num(d.tokens) : d.thinking, body = { action: "test", base_url: d.base_url.trim(), model: d.model.trim(), thinking };
    if (d.key.trim()) body.api_key = d.key.trim();
    if (pinned) body.endpoint = "default";
    const asSaved = pinned && !body.api_key && body.base_url === m.base_url && body.model === m.model && String(thinking) === String(m.thinking);
    this.testing = "default-form"; this.tested = null; this.pool = null; this.draw();
    const r = await api("POST", "local", body, this.scope);
    this.testing = false;
    const res = r.ok ? (r.json.tests ? r.json.tests[0] : r.json.test) : null;   /* no saved pair and a pool: every line tried the same typed server */
    this.tested = res || { ok: false, models: [], message: r.json.error || "The test did not run." };
    if (asSaved && res) this.epTests.default = res;
    if (this.tested.ok && !d.model.trim() && this.tested.models.length) d.model = this.tested.models[0];
    if (this.tested.ok && this.tested.context_window && !String(d.context_window).trim()) d.context_window = String(this.tested.context_window);   /* a suggestion in an empty field, unsaved: only the owner's Save stores it */
    this.draw();
  }
  view() {
    const d = this.draft, kids = [row("Local model on", "Off by default. When off, nothing else changes.", sw(d.enabled, (v) => this.edit(() => { d.enabled = v; }), "Local model on"))];
    if (this.data.problem) kids.push(h("div", { class: "st-err" }, icon("alert"), h("span", null, this.data.problem)));
    kids.push(this.epBlock());                                 /* WO-258: the pool first, right under the switch */
    if (d.enabled) kids.push(this.defaultBlock(),
      row("This repo", "inherit uses the local model only when you ask; default-local sends orders at or below the highest tier; off never does.", sel(LOCAL_MODES.map((x) => x[1]), LOCAL_MODES.find((x) => x[0] === d.mode)[1], (v) => this.edit(() => { d.mode = LOCAL_MODES.find((x) => x[1] === v)[0]; }), "This repo's mode")));
    this.drawRuns();
    kids.push(this.runsBox, this.logBox);
    return h("div", null, kids);
  }
  /* ---- folds: a section that opens and closes. The choice stays in this browser (localStorage), never on the server. */
  isOpen(id, fallback) {
    let v = this.folds[id];
    if (v === undefined) { try { const s = localStorage.getItem(foldKey(this.scope, id)); if (s) v = s === "open"; } catch { /* private mode */ } }
    return v ?? fallback;
  }
  setOpen(id, open) {
    this.folds[id] = open;
    try { localStorage.setItem(foldKey(this.scope, id), open ? "open" : "closed"); } catch { /* private mode: it lasts until the page closes */ }
  }
  foldToggle(id, open, title) {
    return h("button", { class: "st-fold", type: "button", "data-fold": id, "aria-expanded": open, onclick: () => { this.setOpen(id, !open); this.draw(); this.body.querySelector(`[data-fold="${id}"]`)?.focus(); } },
      icon(open ? "down" : "right"), h("span", null, title));
  }
  /* The top-level server's own fields (WO-192), folded once the pool lists another endpoint. */
  defaultBlock() {
    const d = this.draft, listed = (this.data.endpoints || []).some((e) => e.name !== "default");
    const open = this.isOpen("defaults", !listed), t = this.tested;
    const head = h("div", { class: "st-fold-head" }, this.foldToggle("defaults", open, "Default server settings"),
      h("span", { class: "muted small st-ellip" }, open ? "the default endpoint, and what the others inherit" : d.base_url.trim() ? d.base_url.trim() + " · " + (d.model.trim() || "no model") : "no server set"));
    const box = h("div", { class: "st-box", "data-defaults": "" }, head);
    if (!open) return box;
    const pick = t?.models?.length ? sel(t.models.includes(d.model) ? t.models : [d.model, ...t.models], d.model, (v) => this.edit(() => { d.model = v; }), "Models on the server") : null;
    const thinking = sel([...THINKING, CUSTOM], d.thinking, (v) => this.edit(() => { d.thinking = v; if (v === CUSTOM && !d.tokens) d.tokens = "4096"; }), "Thinking");
    const keyBox = h("input", { class: "input", type: "password", autocomplete: "new-password", "aria-label": "API key", placeholder: this.data.machine.api_key === "set" ? "set (hidden): type to replace" : "none: most local servers need no key", value: "", oninput: () => { d.key = keyBox.value; if (d.key) d.clear = false; this.touch(); } });
    keyBox.value = d.key;                               // what was typed this visit survives a redraw; nothing is ever filled in from the server
    box.append(h("div", { class: "st-fold-body" },
      this.field("Server URL", this.text("base_url", "Server URL", { size: 28, placeholder: "http://host:port" })),
      this.field("Model", h("span", { class: "st-model" }, this.text("model", "Model", { size: 20, placeholder: "model name" }), pick)),
      this.field("Thinking", h("span", { class: "st-model" }, thinking, d.thinking === CUSTOM ? this.text("tokens", "Thinking tokens", { size: 6, inputmode: "numeric" }) : null)),
      this.field("Highest tier", sel(["light", "standard"], d.max_tier, (v) => this.edit(() => { d.max_tier = v; }), "Highest tier")),
      this.field("Slots", this.text("slots", "Slots", { size: 4, inputmode: "numeric" })),
      this.field("Max turns", this.text("max_turns", "Max turns", { size: 8, inputmode: "numeric", placeholder: this.dflt("max_turns") ? "default (" + this.data.machine.max_turns + ")" : "default" })),
      this.field("Timeout (s)", this.text("timeout_s", "Timeout in seconds", { size: 8, inputmode: "numeric", placeholder: this.dflt("timeout_s") ? "default (" + this.data.machine.timeout_s + ")" : "default" })),
      this.field("Close when done (s)", this.text("close_when_done", "Close the window when done, in seconds", { size: 8, inputmode: "numeric", placeholder: this.dflt("close_when_done") ? "default (" + this.data.machine.close_when_done + "), 0 = never" : "default, 0 = never" })),
      this.field("Context window", this.text("context_window", "Context window", { size: 10, inputmode: "numeric", placeholder: "unset: the server's, read at dispatch" })),
      this.field("Compact at", this.text("compact_at", "Compact at", { size: 10, inputmode: "numeric", placeholder: "default: 75% of the window" })),
      this.field("API key", h("span", { class: "st-model" }, keyBox, h("span", { class: "st-pill" + (this.data.machine.api_key === "set" && !d.clear ? "" : " off"), "data-key-state": this.data.machine.api_key }, d.clear ? "will be removed" : this.data.machine.api_key),
        this.data.machine.api_key === "set" ? h("button", { class: "btn sm", type: "button", "aria-pressed": String(d.clear), onclick: () => this.edit(() => { d.clear = !d.clear; if (d.clear) d.key = ""; }) }, "Remove key") : null)),
      this.machineNote("base_url"),
      h("div", { class: "st-actions" }, t ? h("span", { class: "st-msg" + (t.ok ? "" : " bad"), role: "status", "data-test": t.ok ? "ok" : "fail" }, t.ok ? "OK. " + t.message : "Failed: " + t.message) : h("span", { class: "muted small" }, "Test lists the server's models and sends one short request. Nothing is saved."),
        h("button", { class: "btn", type: "button", "data-default-test": "", disabled: this.busy || this.testing, onclick: () => this.test() }, this.testing === "default-form" ? "Testing… (up to 3 min)" : "Test"))));
    return box;
  }
  /* ---- endpoints (WO-255, the manager WO-258): the pool. A row adds, edits, tests and removes one endpoint through the same CLI; the
     `default` row is the top-level pair, edited by the fields under it. The form's key field is write-only: never filled in from the
     server, only `set` or `unset` is known. */
  epSync(data) {
    const names = new Set((data?.endpoints || []).filter((e) => e.name !== "default").map((e) => e.name));
    if (this.epForm && !this.epForm.isNew && !names.has(this.epForm.name)) this.epForm = null;
  }
  epFields(e) {                                   /* the endpoint's own values only: an inherited one stays blank and its placeholder says so */
    const f = {}, src = e?.sources || {};
    for (const k of ["base_url", "model", "thinking", "max_tier", "slots", "context_window", "compact_at"]) f[k] = src[k] === "own" && e[k] != null ? String(e[k]) : "";
    return f;
  }
  epShow(sel) {                                   /* bring what was just opened into view, with the cursor in it */
    const el = this.body.querySelector(sel);
    el?.scrollIntoView({ block: "nearest" });
    el?.querySelector("input:not(:disabled)")?.focus({ preventScroll: true });
  }
  epOpen(name) {
    if (name === "default") {                     /* the top-level pair has its own fields under the list */
      this.setOpen("defaults", true); this.draw(); this.epShow("[data-defaults]"); return;
    }
    const e = (this.data.endpoints || []).find((x) => x.name === name);
    if (!e) return;
    this.epForm = { isNew: false, name, fields: this.epFields(e), key: "", clear: false }; this.epError = ""; this.draw(); this.epShow("[data-ep-form]");
  }
  epAdd() {
    this.setOpen("endpoints", true);              /* from a folded section too */
    if (!this.epForm?.isNew) { this.epForm = { isNew: true, name: "", fields: { base_url: "", model: "", thinking: "", max_tier: "", slots: "", context_window: "", compact_at: "" }, key: "", clear: false }; this.epError = ""; }
    this.draw(); this.epShow("[data-ep-form]");
  }
  async epSave() {
    const f = this.epForm;
    if (!f || this.busy) return;
    const name = f.name.trim();
    if (!EP_NAME_RE.test(name) || name === "default") { this.epError = "The name is 1-32 of [a-z0-9_-], starting with a letter or digit, and is not `default` (the Default server settings are that)."; this.draw(); return; }
    if (f.isNew && (this.data.endpoints || []).some((e) => e.name === name)) { this.epError = `${name} is already listed: use Edit on its row, or pick another name.`; this.draw(); return; }
    const set = {};
    for (const [k, v] of Object.entries(f.fields)) { const t = String(v).trim(); if (t !== "") set[k] = num(t); }
    const body = { expect: this.version, endpoint: { name, set } };
    if (f.key.trim()) body.endpoint.api_key = f.key.trim();
    if (f.clear) body.endpoint.clear_key = true;
    this.busy = true; this.draw();
    const r = await api("POST", "local", body, this.scope);
    this.busy = false;
    if (r.ok) {
      this.keepDraft(() => this.take(r.json)); delete this.epTests[name]; this.epForm = null; this.epError = "";
      toast({ title: f.isNew ? "Endpoint added" : "Endpoint saved", body: name, kind: "action", icon: "checkc", life: 3500 });
    } else if (r.status === 409 && r.json.current) { this.keepDraft(() => this.take(r.json.current)); this.epSync(r.json.current.data); this.epError = r.json.error + " The current value is shown."; }
    else this.epError = r.json.error || "Not saved.";
    this.draw();
  }
  async epTest(name) {
    if (this.testing || this.busy) return;
    this.testing = name; this.pool = null; this.draw();
    const r = await api("POST", "local", { action: "test", endpoint: name }, this.scope);
    this.testing = false;
    this.epTests[name] = r.ok && r.json.test ? r.json.test : { ok: false, models: [], message: r.json.error || "The test did not run." };
    this.draw();
  }
  /* The pool test: no URL or model is sent, so every endpoint is tried on its own saved values. */
  async testAll() {
    if (this.testing || this.busy) return;
    this.testing = "all"; this.pool = null; this.draw();
    const r = await api("POST", "local", { action: "test" }, this.scope);
    this.testing = false;
    if (r.ok) {
      const list = r.json.tests || [r.json.test], eps = this.data.endpoints || [];
      for (const t of list) { const n = t.endpoint || (eps.length === 1 ? eps[0].name : null); if (n) this.epTests[n] = t; }   /* one endpoint: the script does not name it */
      const ok = list.filter((t) => t.ok).length;
      this.pool = { ok: ok === list.length, message: `${ok} of ${list.length} endpoint${list.length === 1 ? "" : "s"} answered OK` };
    } else this.pool = { ok: false, message: r.json.error || "The test did not run." };
    this.draw();
  }
  async epRemove(name) {
    if (this.busy) return;
    if (!confirm(`Remove endpoint ${name}? The machine file loses it; the default server and every other endpoint stay.`)) return;   /* asked once, in the page */
    const r = await api("POST", "local", { expect: this.version, endpoint_remove: name }, this.scope);
    if (r.ok) {
      this.keepDraft(() => this.take(r.json)); this.epSync(r.json.data);
      toast({ title: "Endpoint removed", body: name, kind: "action", icon: "checkc", life: 3500 });
    } else if (r.status === 409 && r.json.current) { this.keepDraft(() => this.take(r.json.current)); this.epSync(r.json.current.data); this.note = { bad: true, text: r.json.error + " The current value is shown." }; }
    else this.note = { bad: true, text: r.json.error || "Not removed." };
    this.draw();
  }
  epSummary(rows) {
    const done = rows.map((e) => this.epTests[e.name]).filter(Boolean), ok = done.filter((t) => t.ok).length, bad = done.length - ok;
    if (this.testing === "all") return "testing…";
    if (!done.length) return rows.length ? "not tested yet" : "";
    return [ok ? ok + " OK" : "", bad ? bad + " failed" : "", rows.length > done.length ? rows.length - done.length + " not tested" : ""].filter(Boolean).join(", ");
  }
  epBlock() {
    const rows = this.data.endpoints || [], open = this.isOpen("endpoints", true), listed = rows.filter((e) => e.name !== "default");
    const head = h("div", { class: "st-fold-head st-mgr-head" }, this.foldToggle("endpoints", open, "Endpoints"),
      h("span", { class: "st-count", "data-ep-count": "" }, rows.length + (rows.length === 1 ? " endpoint" : " endpoints")),
      open || !rows.length ? null : h("span", { class: "muted small", "data-ep-summary": "" }, "· " + this.epSummary(rows)),
      h("span", { class: "st-mgr-acts" },
        h("button", { class: "btn sm", type: "button", "data-ep-testall": "", disabled: this.busy || this.testing || !rows.length, title: "Send one short request to every endpoint, on its saved values", onclick: () => this.testAll() }, this.testing === "all" ? "Testing…" : "Test all"),
        h("button", { class: "btn sm st-add", type: "button", "data-ep-add": "", disabled: this.busy, onclick: () => this.epAdd() }, icon("plus"), "Add local model")));
    const box = h("div", { class: "st-box st-mgr", "data-endpoints": "" }, head);
    if (!open) return box;
    const body = h("div", { class: "st-mgr-body" });
    if (this.data.endpoint_problem) body.append(h("div", { class: "st-err" }, icon("alert"), h("span", null, h("b", null, "The endpoint list cannot be read: "), this.data.endpoint_problem)));
    if (this.pool) body.append(h("div", { class: "st-mgr-note" }, h("span", { class: "st-msg" + (this.pool.ok ? "" : " bad"), role: "status", "data-pool-test": this.pool.ok ? "ok" : "fail" }, this.pool.message)));
    if (this.epForm?.isNew) body.append(this.epFormView());
    const list = h("ul", { class: "st-eps" }, this.hasDefault() || this.data.endpoint_problem ? null : this.epRow(null));   /* an unreadable list says only that */
    for (const e of rows) list.append(this.epRow(e));
    body.append(list);
    if (!listed.length && !this.data.endpoint_problem) body.append(h("p", { class: "muted small st-mgr-note" }, "To run a second local model, press + Add local model. An order takes the first endpoint in this list that is free and answers."));
    box.append(body);
    return box;
  }
  /* One row. `e` null is the top-level pair before it names a server and a model. */
  epRow(e) {
    const name = e?.name || "default", isDefault = name === "default", t = this.epTests[name], busy = this.testing === name || (this.testing === "all" && !!e);
    const state = busy ? "busy" : !t ? "none" : t.ok ? "ok" : "bad";
    const said = busy ? "testing…" : !t ? "not tested" : t.ok ? "OK" + (t.latency_ms != null ? " · " + t.latency_ms + " ms" : "") : "failed";
    const tip = t && !busy ? t.message || said : said;
    const fact = (label, value, key) => h("span", { "data-ep-fact": key }, h("small", null, label), h("span", { class: "st-ellip", title: value }, value));
    const off = this.busy || !!this.testing;
    const li = h("li", { class: "st-ep", "data-endpoint": name },
      h("div", { class: "st-ep-top" },
        h("span", { class: "st-dot " + state, "data-ep-dot": state, title: tip, role: "img", "aria-label": "Last test: " + said }),
        h("b", { class: "st-ep-name" }, name),
        isDefault ? h("span", { class: "st-tag", title: "The top-level server: its fields are in Default server settings, under this list" }, "edited below") : null,
        h("span", { class: "st-ep-acts" },
          h("button", { class: "btn sm", type: "button", "data-ep-act": "test", disabled: off || !e, onclick: () => this.epTest(name) }, "Test"),
          h("button", { class: "btn sm", type: "button", "data-ep-act": "edit", disabled: off || (isDefault && !this.draft.enabled), title: isDefault && !this.draft.enabled ? "Switch Local model on to edit these" : null, onclick: () => this.epOpen(name) }, "Edit"),
          isDefault ? null : h("button", { class: "btn sm danger", type: "button", "data-ep-act": "remove", disabled: this.busy, onclick: () => this.epRemove(name) }, "Remove"))),
      e ? h("div", { class: "st-ep-url", "data-ep-fact": "url", title: e.base_url || "" }, e.base_url || "no server URL")
        : h("div", { class: "st-ep-url muted" }, "No server set yet (optional when other endpoints are listed)."),
      e ? h("div", { class: "st-ep-facts" },
        fact("Model", e.model || "—", "model"),
        fact("Thinking", String(e.thinking ?? "—"), "thinking"),
        fact("Slots", String(e.slots ?? "—"), "slots"),
        fact("Up to tier", e.max_tier || "—", "tier"),
        fact("Key", e.api_key || "unset", "key"),
        h("span", { "data-ep-test": name, title: tip }, h("small", null, "Last test"), h("span", { class: "st-said " + state }, said))) : null,
      this.epForm && !this.epForm.isNew && this.epForm.name === name ? this.epFormView() : null);
    return li;
  }
  epFormView() {
    const f = this.epForm, e = f.isNew ? null : (this.data.endpoints || []).find((x) => x.name === f.name), src = e?.sources || {}, m = this.data.machine;
    const ph = (k) => {
      if (k === "base_url") return e ? "http://host:port" : "http://host:port, required";
      if (k === "model") return e ? "model name" : "model name, required";
      if (k === "context_window") return "unset: the server's, read at dispatch";
      if (k === "compact_at") return "unset: 75% of the window";
      if (src[k] === "top") return "inherits the top level: " + e[k];
      if (src[k] === "default") return "built-in: " + e[k];
      if (!e) return "inherits the top level: " + (m[k] ?? "—");
      return "unset";
    };
    const cell = (label, control) => h("label", { class: "st-cell" }, h("span", null, label), control);
    const inp = (k, label, props) => { const i = h("input", { class: "input", type: "text", "aria-label": label, value: f.fields[k], placeholder: ph(k), oninput: () => { f.fields[k] = i.value; this.epError = ""; }, ...props }); return cell(label, i); };
    const nameBox = h("input", { class: "input", type: "text", "aria-label": "Endpoint name", value: f.name, placeholder: "a name like gpu1", oninput: () => { f.name = nameBox.value; this.epError = ""; } });
    if (!f.isNew) nameBox.disabled = true;
    const resolved = e ? e.api_key : (m.api_key || "unset");
    const keyPh = resolved === "set" ? (e ? "set (hidden): type to replace" : "inherits the top-level key") : src.api_key === "own" ? "unset: this endpoint runs keyless" : "none: most local servers need no key";
    const keyBox = h("input", { class: "input", type: "password", autocomplete: "new-password", "aria-label": "API key", value: "", placeholder: keyPh, oninput: () => { f.key = keyBox.value; if (f.key) f.clear = false; } });
    keyBox.value = f.key;                               // what was typed this visit survives a redraw; nothing is ever filled in from the server
    const grid = h("div", { class: "st-form-grid" },
      cell(f.isNew ? "Name" : "Endpoint", nameBox),
      inp("base_url", "Server URL"),
      inp("model", "Model"),
      inp("thinking", "Thinking"),
      inp("max_tier", "Highest tier"),
      inp("slots", "Slots", { inputmode: "numeric" }),
      inp("context_window", "Context window", { inputmode: "numeric" }),
      inp("compact_at", "Compact at", { inputmode: "numeric" }),
      h("div", { class: "st-cell st-wide" }, h("span", null, "API key ",
        h("span", { class: "st-pill" + (resolved === "set" && !f.clear ? "" : " off"), "data-key-state": f.clear ? "will be removed" : resolved }, f.clear ? "will be removed" : resolved)),
        h("span", { class: "st-keyrow" }, keyBox,
          resolved === "set" ? h("button", { class: "btn sm", type: "button", "aria-pressed": String(f.clear), title: e && src.api_key === "top" ? "the top-level key is set: this makes the endpoint run keyless" : "", onclick: () => this.edit(() => { f.clear = !f.clear; if (f.clear) f.key = ""; }) }, "Remove key") : null)));
    const kids = [grid];
    if (this.epError) kids.push(h("div", { class: "st-msg bad", role: "alert", "data-ep-error": "" }, this.epError));
    kids.push(h("div", { class: "st-actions" },
      h("button", { class: "btn", type: "button", disabled: this.busy, onclick: () => this.edit(() => { this.epForm = null; this.epError = ""; }) }, "Cancel"),
      h("button", { class: "btn primary", type: "button", "data-ep-save": "", disabled: this.busy, onclick: () => this.epSave() }, f.isNew ? "Add endpoint" : "Save endpoint")));
    return h("div", { class: "st-form", "data-ep-form": f.isNew ? "add" : f.name }, h("h3", { class: "st-h" }, f.isNew ? "Add a local model" : "Edit " + f.name, h("span", { class: "st-src" }, "a blank field keeps what the endpoint inherits")), kids);
  }
  /* ---- runs: a list that refreshes while this page is open, a live tail of one log, a Stop */
  async tick() {
    if (!this.el.isConnected) return;
    if (document.hidden) return;
    await this.pollRuns();
    if (this.logOrder) await this.pollLog();
  }
  async pollRuns() {
    const r = await localGet("/api/local/runs", this.scope);
    if (!this.el.isConnected) return;
    this.runs = r.ok ? r.json.runs || [] : this.runs; this.runsError = r.ok ? "" : r.json.error || "";
    this.drawRuns();
  }
  drawRuns() {
    const on = this.data?.machine.enabled || this.runs.length;
    if (!on) { this.runsBox.replaceChildren(); return; }
    const head = h("h3", { class: "st-h" }, "Local runs", h("span", { class: "st-src" }, "local_dispatch.py status · stop"));
    if (!this.runs.length) { this.runsBox.replaceChildren(head, h("p", { class: "muted small" }, this.runsError || "No local runs in this repo yet.")); return; }
    const rows = this.runs.map((r) => h("tr", { "data-run": r.order }, h("td", null, h("b", null, r.order)), h("td", null, h("span", { class: "st-pill" + (LIVE_RUN.includes(r.state) ? "" : FAILED_RUN.includes(r.state) ? " bad" : " off") }, r.state)),
      h("td", null, clock(r.elapsed_s)), h("td", null, r.model || "—"), h("td", { "data-run-mode": "" }, r.mode || "—"),
      h("td", { class: "st-choice" }, h("button", { class: "btn sm", type: "button", "aria-pressed": String(this.logOrder === r.order), onclick: () => this.openLog(r.order) }, "View log"),
        h("button", { class: "btn sm", type: "button", disabled: !LIVE_RUN.includes(r.state), onclick: () => this.stop(r.order) }, "Stop"))));
    this.runsBox.replaceChildren(head, h("div", { class: "st-scroll" }, h("table", { class: "st-table" }, h("thead", null, h("tr", null, ["Order", "State", "Elapsed", "Model", "Mode", ""].map((x) => h("th", null, x)))), h("tbody", null, rows))));
  }
  async stop(order) {
    const r = await api("POST", "local", { action: "stop", order }, this.scope);
    if (r.ok) { this.runs = r.json.runs || this.runs; toast({ title: "Stop requested", body: order, kind: "action", icon: "checkc", life: 3500 }); } else { this.note = { bad: true, text: r.json.error || "Not stopped." }; this.msg.className = "st-msg bad"; setText(this.msg, this.note.text); }
    this.drawRuns();
  }
  async openLog(order) {
    this.logOrder = this.logOrder === order ? null : order; this.logAfter = null; this.logLines = [];
    this.drawRuns(); this.drawLog();
    if (this.logOrder) await this.pollLog();
  }
  async pollLog() {
    const order = this.logOrder, r = await localGet("/api/local/log?order=" + encodeURIComponent(order) + (this.logAfter != null ? "&after=" + this.logAfter : ""), this.scope);
    if (order !== this.logOrder) return;
    if (r.ok) {
      if (this.logAfter != null && r.json.next < this.logAfter) this.logLines = [];                      // the log started over
      this.logAfter = r.json.next; this.logError = "";
      this.logLines = [...this.logLines, ...r.json.text.split("\n").filter(Boolean).map(logLine)].slice(-400);
    } else this.logError = r.json.error || "The log could not be read.";
    this.drawLog();
  }
  drawLog() {
    if (!this.logOrder) { this.logBox.replaceChildren(); return; }
    const pre = h("pre", { class: "st-log", tabindex: "0", "aria-label": "Log of " + this.logOrder }, this.logError || this.logLines.join("\n") || "(the log is empty so far)");
    const stick = this.logBox.querySelector("pre"), atEnd = !stick || stick.scrollTop + stick.clientHeight >= stick.scrollHeight - 8;
    this.logBox.replaceChildren(h("h3", { class: "st-h" }, "Log of " + this.logOrder, h("span", { class: "st-src" }, "live tail")), pre);
    if (atEnd) pre.scrollTop = pre.scrollHeight;
  }
  async load() { await super.load(); await this.pollRuns(); this.drawLog(); }
}

/* Managed sessions: the default autocompact, effort and model of the sprint driver and the managed orchestrator and assessor. An empty
   field is the built-in (shown as the placeholder). A flag on the command line always wins, and a run reads these once at launch and
   keeps them through every rotation. A save goes to `gitos_supervisor.py defaults set`, which runs the drivers' own preflight on every
   row and refuses with the driver's sentence; it saves directly, with no approval card. */
const ROLE_ROWS = [["sprint", "Sprint", "gitos-sprint.py"], ["orchestrator", "Orchestrator", "gitos-orchestrator.py"], ["assessor", "Assessor", "gitos-assessor.py"]];
const ROLE_KEYS = ["autocompact", "model", "effort"];
const MODELS = ["opus", "sonnet", "fable", "haiku"], OTHER = "(other)";
/* The model of one row: a select (built-in, the four aliases, other…); "other…" shows a text field for a pinned id. A native select
   opens under its field, which a datalist does not do everywhere. */
function modelPick(draft, builtin, label, changed) {
  const known = (v) => v === "" || MODELS.includes(v);
  const txt = h("input", { class: "input", type: "text", size: 14, "aria-label": label + " model id", placeholder: "pinned model id", value: known(draft.model) ? "" : draft.model,
    oninput: () => { draft.model = txt.value; changed(); } });
  const s = h("select", { class: "select", "aria-label": label + " model", onchange: () => {
    txt.hidden = s.value !== OTHER;
    draft.model = s.value === OTHER ? txt.value : s.value;
    if (s.value === OTHER) txt.focus();
    changed();
  } }, [h("option", { value: "" }, "built-in (" + builtin + ")"), ...MODELS.map((m) => h("option", { value: m }, m)), h("option", { value: OTHER }, "other…")]);
  s.value = known(draft.model) ? draft.model : OTHER;
  txt.hidden = s.value !== OTHER;
  return h("span", { class: "st-model" }, s, txt);
}

class Sessions extends Section {
  constructor() {
    super("sessions", "managed-defaults.json · gitos_supervisor.py defaults", { title: "Managed sessions", hint: "Defaults when you launch with no flags. A command-line flag always wins. A run reads these once at launch and keeps them through every rotation, so an edit applies to the next run. An empty field is the built-in.", note: "A save is checked by the drivers' own preflight and refused with their sentence." });
    this.reset = h("button", { class: "btn", type: "button", onclick: () => { for (const [r] of ROLE_ROWS) for (const k of ROLE_KEYS) this.draft[r][k] = ""; this.draft.orchestrator.delegate = false; this.draft.orchestrator.remote_control = true; this.draw(); } }, "Reset to built-in");
    this.el.querySelector(".st-actions").insertBefore(this.reset, this.revert);
  }
  fresh() {
    const rows = {};
    for (const [r] of ROLE_ROWS) { const s = (this.data.rows || {})[r] || {}; rows[r] = { autocompact: s.autocompact || "", model: s.model || "", effort: s.effort || "", delegate: r === "orchestrator" && s.delegate === "sprint", remote_control: r !== "orchestrator" || s.remote_control !== false }; }
    return rows;
  }
  diff() {
    const base = this.fresh(), out = {};
    for (const [r] of ROLE_ROWS) {
      const ch = {};
      for (const k of ROLE_KEYS) { const v = (this.draft[r][k] || "").trim(); if (v !== base[r][k]) ch[k] = v || null; }
      if (r === "orchestrator" && !!this.draft[r].delegate !== base[r].delegate) ch.delegate = this.draft[r].delegate ? "sprint" : null;
      if (r === "orchestrator" && !!this.draft[r].remote_control !== base[r].remote_control) ch.remote_control = this.draft[r].remote_control ? null : false;
      if (Object.keys(ch).length) out[r] = ch;
    }
    return Object.keys(out).length ? { rows: out } : null;
  }
  refresh() { const dirty = !!this.diff(); this.save.disabled = !dirty || this.busy; this.revert.disabled = !dirty || this.busy; }
  view() {
    const d = this.data, f = this.draft, ring = d.ceiling ? "model-optimization ceiling: " + d.ceiling : "model optimization is off, so no ceiling check";
    const rows = ROLE_ROWS.map(([r, label, script]) => {
      const b = d.builtin[r], c = d.checks[r], draft = f[r];
      const ac = h("input", { class: "input", type: "text", size: 7, "aria-label": label + " autocompact", placeholder: b.autocompact, value: draft.autocompact, oninput: () => { draft.autocompact = ac.value; this.refresh(); } });
      const md = modelPick(draft, b.model, label, () => this.refresh());
      const ef = h("select", { class: "select", "aria-label": label + " effort", onchange: () => { draft.effort = ef.value; this.refresh(); } },
        [h("option", { value: "" }, "built-in (" + b.effort + ")"), ...d.efforts.map((e) => h("option", { value: e }, e))]);
      ef.value = draft.effort;
      const check = c.ok ? h("span", { class: "st-pill" }, c.ceiling_checked ? "ok" : "ok · no ceiling check")
        : h("div", { class: "st-check" }, h("span", { class: "st-tag", style: { color: "var(--c-held)" } }, "refused"), h("small", { class: "muted" }, c.problems.join(" ")));
      const dg = r !== "orchestrator" ? null : h("div", null, h("label", { class: "small" }, h("input", { type: "checkbox", "aria-label": "Delegate builds to sprints", checked: !!draft.delegate,
        onchange: (e) => { draft.delegate = e.target.checked; this.refresh(); } }), " Delegate builds to sprints"),
        h("small", { class: "muted" }, "Off unless ticked. A sprint self-accepts its verified landings."),
        h("label", { class: "small" }, h("input", { type: "checkbox", "aria-label": "Start with Remote Control", checked: !!draft.remote_control,
          onchange: (e) => { draft.remote_control = e.target.checked; this.refresh(); } }), " Start with Remote Control"),
        h("small", { class: "muted" }, "Lets other machines and orchestrators reach this window."));
      return h("tr", null, h("td", null, h("b", null, label), h("br"), h("small", { class: "muted" }, script), dg), h("td", null, ac), h("td", null, md), h("td", null, ef), h("td", null, check));
    });
    return h("div", null, h("div", { class: "st-scroll" }, h("table", { class: "st-table" }, h("thead", null, h("tr", null, ["Session", "Autocompact", "Model", "Effort", "Saved values pass?"].map((t) => h("th", null, t)))), h("tbody", null, rows))),
      h("p", { class: "muted small" }, "Built-in: autocompact " + d.builtin.sprint.autocompact + ", effort " + d.builtin.sprint.effort + ", model " + d.builtin.sprint.model + " (assessor " + d.builtin.assessor.model + "). " + ring + ". Each run's first log line names where every value came from: flag, repo setting or built-in."));
  }
}

/* Managed windows: the orchestrator and assessor windows the drivers keep running, read from their lock, quiet and rotation files. Rotate now
   marks the window's rotation pending through `compact_restore.py rotate`, so the window rotates at its next turn end (never mid-reply); Quiet
   and Wake set and clear its quiet flag through `compact_restore.py quiet`. A window that is not running refuses, with the script's sentence. */
const WINDOW_ROWS = [["orchestrator", "Orchestrator", "gitos-orchestrator.py"], ["assessor", "Assessor", "gitos-assessor.py"]];

class Windows extends Section {
  constructor() {
    super("windows", "managed/ · compact_restore.py rotate|quiet", { title: "Managed windows", hint: "The windows the managed drivers keep running. Each rotates itself at a turn end once it reaches 75% of its window after its second compaction. Rotate now does the same at its next turn end.", note: "A button is the owning script's own command; a window that is not running refuses." });
    this.save.hidden = true; this.revert.hidden = true;
  }
  fresh() { return {}; }
  diff() { return null; }
  async act(role, action) {
    if (this.busy) return;
    this.busy = true; this.note = null; this.draw();
    const r = await api("POST", "windows", { expect: this.version, role, action }, this.scope);
    this.busy = false;
    if (r.ok) {
      this.take(r.json);
      toast({ title: action === "rotate" ? "Rotation requested" : action === "quiet" ? "Window set quiet" : "Window woken", body: role + (action === "rotate" ? " rotates at its next turn end." : "."), kind: "action", icon: "checkc", life: 3500 });
    } else if (r.status === 409 && r.json.current) {
      this.take(r.json.current); this.note = { bad: true, text: r.json.error + " The current state is shown." };
    } else {
      this.note = { bad: true, text: r.json.error || "Nothing was done." };
    }
    this.draw();
  }
  view() {
    const cards = WINDOW_ROWS.map(([role, label, script]) => {
      const w = this.data.windows[role], busy = this.busy;
      const state = w.rotating ? "rotating now" : w.deferred ? "rotation deferred: live subagents" : w.pending ? "rotation pending: at the next turn end" + (w.why ? " (" + w.why + ")" : "") : w.running ? "running" : "not running";
      const age = w.resume_at ? new Date(w.resume_at * 1000).toLocaleString() : "none yet";
      return h("div", { class: "card st-card", "data-window": role },
        h("h2", { class: "st-h" }, label, h("span", { class: "st-src" }, script)),
        h("div", { class: "st-row" }, h("div", { class: "st-lbl" }, h("b", null, state), h("small", null, w.running ? "pid " + w.pid + " · since " + w.since + " · " + w.rotations + " rotation" + (w.rotations === 1 ? "" : "s") : "no driver holds this window's lock")),
          h("span", { class: "st-pill" + (w.running ? "" : " off") }, !w.running ? "stopped" : w.quiet ? "quiet" : "talking")),
        h("p", { class: "muted small" }, "Resume file: ", h("code", null, w.resume), " · last written " + age),
        h("div", { class: "st-actions" },
          h("button", { class: "btn", type: "button", disabled: busy || !w.running, onclick: () => this.act(role, w.quiet ? "wake" : "quiet") }, w.quiet ? "Wake" : "Quiet"),
          h("button", { class: "btn primary", type: "button", disabled: busy || !w.running || w.pending || w.rotating, onclick: () => this.act(role, "rotate") }, "Rotate now")));
    });
    return h("div", { class: "st-stack" }, cards, h("div", { class: "st-actions" }, h("button", { class: "btn", type: "button", disabled: this.busy, onclick: () => this.load() }, "Refresh")));
  }
}

/* Federation and Harness change what other repos may do here or what the harness installs: a save makes a consent card, and
   nothing is applied until the owner approves that card (then the same save goes through). */
class Federation extends Section {
  constructor() {
    super("federation", "federation.json · federation.py enable|set|disable", { title: "Federation", hint: "Which other repos may see, consult and file into this one. Each change waits for your approval on a card.", note: "The id is set when federation is turned on and cannot be edited." });
  }
  fresh() {
    const d = this.data, c = d.config || {};
    return { federated: d.federated, groups: [...(c.groups || ["default"])], adding: "", consultable: !!c.consultable, accept_proposals: c.accept_proposals !== false };
  }
  diff() {
    const d = this.data, c = d.config || {}, f = this.draft, out = {};
    if (f.federated !== d.federated) out.federated = f.federated;
    if (f.federated) {
      const groups = [...new Set(f.groups.map((g) => g.trim().toLowerCase()).filter(Boolean))].sort();
      if (groups.length && (!d.federated || groups.join(",") !== (c.groups || []).join(","))) out.groups = groups;
      if (!d.federated || f.consultable !== !!c.consultable) out.consultable = f.consultable;
      if (!d.federated || f.accept_proposals !== (c.accept_proposals !== false)) out.accept_proposals = f.accept_proposals;
    }
    return Object.keys(out).length ? { change: out } : null;
  }
  view() {
    const d = this.data, f = this.draft;
    const kids = [row("Federated", "Off removes this repo from the machine registry.", sw(f.federated, (v) => { f.federated = v; this.draw(); }, "Federated"))];
    kids.push(row("Id", "Read-only.", h("code", null, d.config ? d.config.id : "none (not federated)")));
    if (f.federated) {
      kids.push(row("Groups", "Repos that share a group can see each other. Pick a group known on this machine or add a new one.", this.groupPick()),
        row("Consultable", "Other repos in a shared group may consult this one.", sw(f.consultable, (v) => { f.consultable = v; this.draw(); }, "Consultable")),
        row("Accept proposals", "Other repos may file proposals into this repo's intake.", sw(f.accept_proposals, (v) => { f.accept_proposals = v; this.draw(); }, "Accept proposals")));
    }
    return h("div", null, kids);
  }
  /* Chips for the chosen groups (x removes one), a select of the machine's other known groups, and a text entry for a new one. */
  groupPick() {
    const f = this.draft, have = new Set(f.groups), set = (fn) => { fn(); this.draw(); };
    const chips = f.groups.map((g) => h("span", { class: "st-chip" }, g,
      h("button", { type: "button", "aria-label": "Remove group " + g, title: "Remove", onclick: () => set(() => { f.groups = f.groups.filter((x) => x !== g); }) }, "×")));
    const rest = [...new Set([...(this.data.known_groups || []), "default"])].filter((g) => !have.has(g)).sort();
    const pick = h("select", { class: "select", "aria-label": "Add a known group", onchange: () => { if (pick.value) set(() => { f.groups = [...f.groups, pick.value]; }); } },
      [h("option", { value: "" }, rest.length ? "add a known group…" : "no other known group"), ...rest.map((g) => h("option", { value: g }, g))]);
    pick.disabled = !rest.length;
    const add = () => { const v = f.adding.trim().toLowerCase(); if (v && !have.has(v)) set(() => { f.groups = [...f.groups, v]; f.adding = ""; }); };
    const txt = h("input", { class: "input", type: "text", size: 14, "aria-label": "New group", placeholder: "new group", value: f.adding,
      oninput: () => { f.adding = txt.value; }, onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); add(); } } });
    return h("div", { class: "st-groups" }, h("div", { class: "st-chips" }, chips.length ? chips : h("small", { class: "muted" }, "none: saving keeps the current groups")),
      h("div", { class: "st-groups-add" }, pick, txt, h("button", { class: "btn", type: "button", onclick: add }, "Add")), this.machineNote("known_groups"));
  }
  refresh() { const dirty = !!this.diff(); this.save.disabled = !dirty || this.busy; this.revert.disabled = !dirty || this.busy; }
}

class Harness extends Section {
  constructor() {
    super("harness", "harness.json · harness.py update", { title: "Harness", hint: "What this repo has declared about its skills, plugins and hooks. Accept moves a skill's pin to the library's current content and waits for your approval on a card. Decline changes nothing and is only recorded.", note: "Whether claude.ai skills and plugins load is set under Context cleanup." });
  }
  fresh() { return { approve: {}, decline: {} }; }
  diff() {
    const d = this.data, f = this.draft, out = {};
    if (d.declaration === "none") return null;
    for (const k of ["approve", "decline"]) { const n = Object.keys(f[k]).filter((x) => f[k][x]); if (n.length) out[k] = n; }
    return Object.keys(out).length ? { change: out } : null;
  }
  view() {
    const d = this.data, f = this.draft;
    if (d.declaration === "none") return h("p", { class: "muted" }, "This repo declares no harness (it has no harness.json), so there is nothing to review. harness.py audit measures it and can start one.");
    const kids = [];
    if (d.pins.length) {
      const pick = (n, which, other, label) => {
        const b = h("button", { class: "btn sm", type: "button", "aria-pressed": String(!!f[which][n]), "aria-label": label + " " + n, onclick: () => { f[which][n] = !f[which][n]; if (f[which][n]) f[other][n] = false; this.draw(); } }, label);
        return b;
      };
      kids.push(h("div", { class: "st-scroll" }, h("table", { class: "st-table" }, h("thead", null, h("tr", null, ["Library skill", "What changed", ""].map((t) => h("th", null, t)))),
        h("tbody", null, d.pins.map((p) => h("tr", { "data-pin": p.name }, h("td", null, h("b", null, p.name)),
          h("td", null, p.diff.length ? h("details", null, h("summary", null, p.diff.length + " line" + (p.diff.length === 1 ? "" : "s") + " of the skill moved"), h("pre", { class: "st-dry" }, p.diff.join("\n"))) : h("span", { class: "muted" }, "its library content moved")),
          h("td", { class: "st-choice" }, pick(p.name, "approve", "decline", "Accept"), pick(p.name, "decline", "approve", "Decline"))))))));
    } else kids.push(h("p", { class: "muted" }, "Nothing is waiting for your review."));
    if (d.proposals.length) kids.push(h("details", null, h("summary", null, d.proposals.length + " audit proposal" + (d.proposals.length === 1 ? "" : "s") + ", for reading"), h("ul", null, d.proposals.map((x) => h("li", null, x)))));
    return h("div", null, kids);
  }
}

/* Context cleanup: trim skills and plugins from every window's system prompt. Nothing is ticked; unticked is kept. "Preview" is the
   dry run (writes nothing); "Raise approval card" asks for the owner's approval, and the same request repeated after Apply it goes
   through. An MCP server is a tick like a skill (nothing pre-ticked); a used one needs its own tick and is sent as forced. */
const SYNC_CHOICES = [["keep", "Keep as is"], ["off", "Turn off"], ["on", "Turn back on"]];
const fmt = (n) => (typeof n === "number" ? n.toLocaleString("en-US") : "?");
const when = (iso) => { const d = new Date(iso); return isNaN(d) ? "" : d.toLocaleString(); };

class Cleanup extends Section {
  constructor() {
    super("cleanup", "harness.py offer --measure · audit --json · sync --confirm", { title: "Context cleanup", hint: "Trim what loads into every window's system prompt. Nothing is ticked; unticked is kept. Changes take effect in the next window (a managed window picks them up at its next rotation).", note: "Preview shows a dry run first, then raises an approval card." });
    this.dry = null; this.result = null;
    this.save.textContent = "Preview";
  }
  fresh() { return { ticks: {}, mcp: {}, sync: { skills: "keep", plugins: "keep" } }; }
  take(j) { this.pending = null; this.data = j.data; this.version = j.version; this.draft = this.fresh(); this.dry = null; this.result = j.result || this.result; this.save.textContent = "Preview"; }
  ticked() { return Object.keys(this.draft.ticks).filter((k) => this.draft.ticks[k]).sort(); }
  mcpTicked() { return Object.keys(this.draft.mcp).filter((k) => this.draft.mcp[k]).sort(); }
  diff() {
    const ticks = this.ticked(), sync = this.draft.sync, mcp = this.mcpTicked();
    if (!ticks.length && !mcp.length && sync.skills === "keep" && sync.plugins === "keep") return null;
    const used = new Set(this.data.mcp.servers.filter((s) => s.calls > 0).map((s) => s.name));
    return { action: this.dry ? "apply" : "preview", ticks, sync, mcp, mcp_force: mcp.filter((n) => used.has(n)) };
  }
  edit(fn) { fn(); this.dry = null; this.pending = null; this.note = null; this.save.textContent = "Preview"; this.draw(); }
  async submit() {
    if (this.dry || this.busy) return super.submit();
    const body = this.diff();
    if (!body) return;
    this.busy = true; this.draw();
    const r = await api("POST", this.name, Object.assign({ expect: this.version }, body), this.scope);
    this.busy = false;
    if (r.ok && r.json.preview) { this.dry = r.json.preview; this.result = null; this.note = null; this.save.textContent = "Raise approval card"; }
    else if (r.status === 409 && r.json.current) { this.take(r.json.current); this.note = { bad: true, text: r.json.error + " The current listing is shown." }; }
    else this.note = { bad: true, text: r.json.error || "Not previewed." };
    this.draw();
  }
  /* Measure now: the board runs `claude -p "/context"` in this repo (up to 90 s) and the page shows the client's own token figures. */
  async measure() {
    if (this.busy) return;
    this.busy = true; this.measuring = true; this.note = null; this.draw();
    const r = await api("POST", this.name, { action: "measure" }, this.scope);
    this.busy = false; this.measuring = false;
    if (r.ok) {
      this.data = r.json.data; this.version = r.json.version; this.dry = null; this.result = null; this.save.textContent = "Preview";
      toast({ title: "Measured", body: "Skill listing as the client reports it.", kind: "action", icon: "checkc", life: 3500 });
    } else this.note = { bad: true, text: r.json.error || "Not measured." };
    this.draw();
  }
  view() {
    const d = this.data, m = d.measure, f = this.draft, c = d.context, measured = !!c, unit = measured ? "tokens" : "chars";
    const cost = (x) => (measured ? x.tokens : x.chars);
    const saved = d.candidates.filter((x) => f.ticks[x.name]).reduce((a, x) => a + (cost(x) || 0), 0);
    const used = measured ? c.skills_tokens : m.used_chars || 0, budget = measured ? 0 : m.budget_chars || 0, over = !measured && m.over_budget;
    const after = Math.max(0, used - saved), scale = Math.max(used, budget, 1);
    const kids = [];
    if (this.result) kids.push(h("div", { class: "st-ok" }, h("b", null, "Applied. "), "Listing " + fmt(this.result.before) + " → " + fmt(this.result.after) + " chars (saved " + fmt(this.result.saved) + "). ",
      "Takes effect in the next window. ", h("small", { class: "muted" }, this.result.verdict)));
    /* Measured: only what the client reports (its Skills row is the listing after its own budget is applied, in tokens, so no budget or
       headroom is derived from it). Estimated: characters against 1% of the window, the documented character budget. */
    kids.push(h("div", { class: "st-kv" },
      h("div", null, h("small", null, "Skill listing (" + (measured ? "measured " + when(c.at) : "estimated") + ")"), h("b", null, fmt(used) + " " + unit)),
      measured ? h("div", null, h("small", null, "Share of the " + fmt(c.window) + " token window"), h("b", null, (used / c.window * 100).toFixed(1) + "%"))
        : h("div", null, h("small", null, "Budget (1% of an estimated " + fmt(d.window.tokens) + " token window)"), h("b", null, fmt(budget) + " chars")),
      measured ? null : h("div", null, h("small", null, "Headroom (estimated)"), h("b", { class: over ? "bad" : "" }, over ? "over by " + fmt(used - budget) : fmt(budget - used) + " left")),
      h("div", null, h("small", null, "After ticked"), h("b", null, fmt(after) + " " + unit))));
    if (budget > 0) kids.push(h("div", { class: "st-gauge" + (over ? " over" : ""), role: "img", "aria-label": "Skill listing " + fmt(used) + " of an estimated " + fmt(budget) + " char budget" + (over ? ", over" : "") },
      after > 0 ? h("i", { style: { width: Math.max(1, Math.round(after / scale * 100)) + "%" } }) : null, h("b", { style: { left: Math.min(99, Math.round(budget / scale * 100)) + "%" }, title: "the budget" })));
    kids.push(h("div", { class: "st-measure" },
      h("button", { class: "btn", type: "button", disabled: this.busy, onclick: () => this.measure() }, this.measuring ? "Measuring… (up to 90 s)" : "Measure now"),
      h("span", { class: "muted small" }, measured ? "Read from the client (claude -p \"/context\") on " + when(c.at) + " (" + (c.model || "model unknown") + "). Window " + fmt(c.window) + " tokens."
        : "This is an estimate" + (d.window.source ? " (window: " + d.window.source + ")" : "") + ". Measure now runs claude -p \"/context\" in this repo and shows the client's own figures; it takes a few seconds.")));
    if (!d.vouched) kids.push(h("p", { class: "muted" }, "No candidate is proposed: usage is not established" + (d.why_not.length ? " (" + d.why_not.join("; ") + ")" : "") + ". An unmeasured zero is not a zero."));
    const ev = (text, full) => h("span", { class: "st-tag ev", title: full || text }, text);
    if (d.candidates.length) kids.push(h("div", { class: "st-scroll" }, h("table", { class: "st-table" }, h("thead", null, h("tr", null, ["", "Candidate", "Kind", "Saves (" + unit + ")", "Evidence"].map((x) => h("th", null, x)))),
      h("tbody", null, d.candidates.map((x) => {
        const box = h("input", { type: "checkbox", "aria-label": "Turn off " + x.name, onchange: () => this.edit(() => { f.ticks[x.name] = box.checked; }) });
        box.checked = !!f.ticks[x.name];
        return h("tr", null, h("td", null, box), h("td", null, x.name, x.kind === "plugin" ? h("small", { class: "muted" }, " (" + x.skills + " skills)") : null),
          h("td", null, x.kind), h("td", null, cost(x) == null ? "n/a" : (measured ? "" : "~") + fmt(cost(x))), h("td", null, ev("no use · " + (d.span_short || "in the logs"), "Never used: " + (d.span || ""))));
      }), h("tr", null, h("td", null, h("input", { type: "checkbox", disabled: true, "aria-label": "gitos is protected" })), h("td", null, "gitos"), h("td", null, "skill"), h("td", null, "—"), h("td", null, ev("protected", "gitos is never offered for removal")))))));
    else kids.push(h("p", { class: "muted" }, "No skill or plugin is a removal candidate in this repo right now."));
    kids.push(h("h3", { class: "st-h" }, "MCP servers"), h("p", { class: "muted small" }, "Whole servers only (Claude Code cannot turn off single tools). Counts are a lower bound from the session logs. Ticking one turns the server off in this project only (backup first, after your approval). A deferred server saves little: only its names load."));
    kids.push(d.mcp.servers.length ? h("div", { class: "st-scroll" }, h("table", { class: "st-table" }, h("thead", null, h("tr", null, ["", "Server", "Tools", "Calls in logs", "Loaded", "Evidence"].map((x) => h("th", null, x)))),
      h("tbody", null, d.mcp.servers.map((s) => {
        const box = h("input", { type: "checkbox", "aria-label": "Disable MCP server " + s.name, onchange: () => this.edit(() => { f.mcp[s.name] = box.checked; }) });
        box.checked = !!f.mcp[s.name];
        return h("tr", null, h("td", null, box), h("td", null, s.name), h("td", null, "≥" + s.tools), h("td", null, s.calls), h("td", null, d.mcp.deferred ? "deferred · small saving" : "upfront"),
          h("td", null, s.calls > 0 ? ev("in use", "In use: not proposed. Tick it only to force it off.") : ev("no calls", "No calls in the session logs")));
      }))))
      : h("p", { class: "muted" }, "No live MCP server was found."));
    kids.push(h("h3", { class: "st-h" }, "claude.ai sync"), h("p", { class: "muted small" }, "Skills and plugins you synced from claude.ai load into every window. Turning sync off stops that in this repo only; it is kept in this repo's local settings. A last resort: hide single items above first."));
    for (const [k, label] of [["skills", "claude.ai skills"], ["plugins", "claude.ai plugins"]]) {
      const s = d.sync[k];
      kids.push(row(label, "now " + (s.on ? "loading" : "off") + (s.state ? " · " + s.state : ""),
        sel(SYNC_CHOICES.map((x) => x[1]), SYNC_CHOICES.find((x) => x[0] === f.sync[k])[1], (v) => this.edit(() => { f.sync[k] = SYNC_CHOICES.find((x) => x[1] === v)[0]; }), label)));
    }
    if (this.dry) kids.push(h("div", null, h("h3", { class: "st-h" }, "Dry run — nothing is written yet"),
      h("div", { class: "st-dry" }, this.dry.lines.join("\n") + "\n\n" + this.dry.verdict + "\nListing after: about " + fmt(this.dry.after_chars) + " chars (estimated). " + this.dry.backup + ".")));
    return h("div", null, kids);
  }
}

/* Board & read-only: what the board and the repo report for reference. Nothing here is edited from this page. */
class Readonly extends Section {
  constructor() {
    super("readonly", "board.json · federation.py · model_optimization.py", { title: "Board & read-only", hint: "Shown for reference. Nothing here is edited from this page.", note: "Change these by hand or with the script that owns them." });
    this.save.hidden = true; this.revert.hidden = true;
  }
  fresh() { return {}; }
  diff() { return null; }
  view() {
    const d = this.data, b = d.board || {}, fed = d.federation || {}, cat = d.catalog || {}, s = d.session || {};
    const code = (x) => h("code", null, x);
    const kids = [row("Board address", "board/board.json · change by hand, then restart the board", b.error ? h("span", { class: "muted" }, b.error) : code(b.host + ":" + b.port))];
    kids.push(this.machineNote("board"));
    if (b.docker) kids.push(h("div", { class: "st-err" }, icon("alert"), h("span", null, h("b", null, "Docker is present: "), "a container can reach a board on 127.0.0.1 through its host gateway. Set \"host\": \"127.0.0.2\" in board/board.json and restart the board.")));
    kids.push(row("Federation id", "minted when federation is turned on", fed.error ? h("span", { class: "muted" }, fed.error) : code(fed.id || "none (not federated)")));
    kids.push(row("Model catalog", "the evidence behind the model mapping", cat.error ? h("span", { class: "muted" }, cat.error) : h("span", { class: "st-ro-text", title: cat.source || "" }, (cat.source || "no evidence recorded").split(" — ")[0].slice(0, 160), cat.models?.length ? " · models: " + cat.models.join(", ") : "")));
    kids.push(row("Session record", "model-optimization-session.json · changes every session", s.error ? h("span", { class: "muted" }, s.error)
      : s.recorded ? code([s.harness, s.model, s.effort, s.source ? "source: " + s.source : ""].filter(Boolean).join(" · ")) : h("span", { class: "muted" }, "no session recorded")));
    return h("div", null, kids);
  }
}

class ViewSettings extends HTMLElement {
  connectedCallback() {
    this.className = "page";
    this.head = pageHead({ title: "Settings" });
    this.head.update((scopeLabel() ? scopeLabel() + " · " : "") + "Each save goes through the setting's own script.");
    this.seg = h("gb-segmented", { class: "ph-tabs st-tabs", "aria-label": "Settings section" });
    this.seg.options = SECTIONS; this.seg.value = SECTIONS[0].value;
    this.seg.addEventListener("change", (e) => this.open(e.detail));
    this.local = new Local(); this.local.onData = (d) => this.sections.models.setLocal(d);
    this.sections = { lenses: new Lenses(), models: new Models(), sessions: new Sessions(), windows: new Windows(), cleanup: new Cleanup(), federation: new Federation(), harness: new Harness(), readonly: new Readonly() };
    this.holder = h("div");
    this.append(this.head.el, h("div", { class: "page-body narrow" }, this.seg, this.holder));
    this.addEventListener("settings-open", (e) => this.open(e.detail));
    this.onHash = () => { const n = this.named(); if (n && n !== this.current) this.open(n, false); };
    addEventListener("hashchange", this.onHash);
    this.open(this.named() || "lenses", false);
  }
  disconnectedCallback() { removeEventListener("hashchange", this.onHash); }
  /* `#/settings/<section>` names a section (a link to it works); an unknown name is the first section. */
  named() { const m = /^#\/(?:r\/[a-z][a-z0-9-]*\/)?settings\/([a-z]+)/.exec(location.hash || ""); return m && this.sections[m[1]] ? m[1] : null; }
  open(name, write = true) {
    const s = this.sections[name];
    this.current = name; this.seg.value = name;
    if (write && !route.drawer) history.replaceState(null, "", hashOf("settings/" + name));
    this.holder.replaceChildren(s.el, ...(name === "models" ? [this.local.el] : []));
    requestAnimationFrame(() => this.seg.querySelector('[aria-checked="true"]')?.scrollIntoView({ block: "nearest", inline: "nearest" }));   // a tab out of view in a narrow strip
    s.load();                                           // read on open: the owning script's current state
    if (name === "models") this.local.load();             // the Local model card sits under the optimization table
  }
}
customElements.define("gb-view-settings", ViewSettings);
