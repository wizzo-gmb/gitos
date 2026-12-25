/* Dashboard (WO-281/S8): the figures the board computes from what the home records (GET /api/stats): a strip of counts and, under
   it, one panel per source, each with its n and period. The board computes; this page formats and draws. A panel whose source the
   home lacks is not drawn, and one line at the foot says which and why. A figure that changes is patched in place. */
import { h, setText, setAttr, reconcile } from "../ui.js";
import { store } from "../store.js";
import { pageHead, scopeLabel, openOrder, statStrip, percent } from "../shared.js";

const EVERY = 30000;      // ms between looks: a commit or a new log line need not change the live state

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const num = (v) => (Number.isInteger(v) ? String(v) : v.toFixed(1));
const days = (d) => (d < 1 ? d.toFixed(2) : d.toFixed(1)) + " d";
const took = (s) => (s < 90 ? Math.round(s) + " s" : s < 5400 ? Math.round(s / 60) + " min" : s < 129600 ? (s / 3600).toFixed(1) + " h" : (s / 86400).toFixed(1) + " d");
const span = (from, to) => (from === to ? from : from + " to " + to);

const PANELS = [
  ["throughput", "Orders resolved per week"],
  ["age", "Open orders by age"],
  ["severity", "State by severity"],
  ["dispatch", "Dispatch mix by tier"],
  ["runs", "Windows and sprints"],
  ["decisions", "Decisions"],
];
const TESTS = "Test run time by area";

/* A table whose rows are patched by key. `cols` are the headers; `bar` adds a column of bars, a row's `bar` in 0..1. */
function grid(label, cols, bar) {
  const body = h("tbody"), foot = h("tfoot");
  const cell = (c, i) => h("th", { class: i ? "num" : "", scope: "col" }, c);
  const el = h("div", { class: "dh-x" }, h("table", { class: "dh-t", "aria-label": label },
    h("thead", null, h("tr", null, ...cols.map(cell), bar ? h("th", { class: "dh-barcol", "aria-label": "Share bar" }) : null)), body, foot));
  const patch = (parent, rows) => reconcile(parent, rows, {
    move: false, key: (r) => r.key,
    create: () => h("tr", null, ...cols.map((c, i) => h("td", { class: i ? "num mono" : "mono" })), bar ? h("td", null, h("span", { class: "dh-bar", "aria-hidden": "true" }, h("i"))) : null),
    update: (tr, r) => {
      r.cells.forEach((v, i) => setText(tr.children[i], v));
      if (bar) { const i = tr.children[cols.length].firstChild; i.hidden = r.bar == null; i.firstChild.style.width = 100 * (r.bar || 0) + "%"; }
    },
  });
  return { el, set: (rows, totals = []) => { patch(body, rows); patch(foot, totals); el.hidden = !rows.length; } };
}

/* Columns of counts over labelled buckets, the count above each bar. */
function histogram(label) {
  const el = h("div", { class: "dh-hist", role: "list", "aria-label": label });
  return { el, set: (buckets) => {
    const top = Math.max(1, ...buckets.map((b) => b.n));
    reconcile(el, buckets, {
      move: false, key: (b) => b.label,
      create: () => h("div", { class: "dh-col", role: "listitem" }, h("span", { class: "dh-n mono" }), h("span", { class: "dh-plot", "aria-hidden": "true" }, h("i")), h("span", { class: "dh-l mono" })),
      update: (c, b) => {
        setText(c.children[0], b.n); setText(c.children[2], b.label);
        c.children[1].firstChild.style.height = 100 * b.n / top + "%";
      },
    });
  } };
}

/* One panel: its title, a short tag beside it, what the maker puts in the body, and the note lines under it. */
function panel(key, title, make) {
  const tag = h("span", { class: "bp-n" }), note = h("div", { class: "dh-f mono" });
  const body = make();
  const el = h("section", { class: "panel dh", "data-panel": key, "aria-label": title, hidden: true },
    h("h2", { class: "st-h" }, h("span", null, title), tag), ...body.els, note);
  const notes = (lines) => reconcile(note, lines.filter(Boolean).map((text, i) => ({ text, i })), {
    move: false, key: (l) => l.i, create: () => h("p"), update: (p, l) => setText(p, l.text) });
  return { el, set: (data) => { const got = body.draw(data); setText(tag, got.tag || ""); notes(got.notes); } };
}

const MAKERS = {
  throughput: () => {
    const t = grid("Orders resolved per week", ["Week of", "n", "Share"], true);
    return { els: [t.el], draw: (d) => {
      const top = Math.max(1, d.max);
      t.set(d.weeks.map((w) => ({ key: w.week, cells: [w.week, w.n, percent(w.n, d.n)], bar: w.n / top })));
      const period = d.weeks.length === 12 ? "last 12 weeks" : `${plural(d.weeks.length, "week")} since the ledger's first commit`;
      return { tag: "weeks start Monday", notes: [`median ${num(d.median)} · mean ${num(d.mean)} · max ${d.max} per week`,
        `n = ${d.n} · ${period}, this one so far`, d.undated ? `${d.undated} resolved with no commit that dates ${d.undated === 1 ? "it" : "them"}: not counted` : ""] };
    } };
  },
  age: () => {
    const g = histogram("Open orders by days open");
    const link = h("button", { class: "dh-link", type: "button" }), line = h("p", { class: "dh-old mono" }, link);
    let id = null;
    link.addEventListener("click", () => { if (id) openOrder(id); });
    return { els: [g.el, line], draw: (d) => {
      g.set(d.buckets);
      id = d.oldest?.id || null; link.disabled = !id;
      setText(link, d.oldest ? `oldest: WO-${d.oldest.id} ${d.oldest.title} · ${days(d.oldest.days)}` : "oldest: no dated open order");
      return { tag: "days open", notes: [`n = ${d.n} open · today · parked not counted`, d.undated ? `${d.undated} open with no commit that dates ${d.undated === 1 ? "it" : "them"}: not counted` : ""] };
    } };
  },
  severity: () => {
    const t = grid("Open and parked orders by severity", ["Severity", "Open", "Parked", "Total", "Share"], false);
    return { els: [t.el], draw: (d) => {
      const sum = (k) => d.rows.reduce((a, r) => a + r[k], 0), open = sum("open"), parked = sum("parked");
      t.set(d.rows.map((r) => ({ key: r.sev, cells: [r.sev, r.open, r.parked, r.open + r.parked, percent(r.open + r.parked, d.n)] })),
        [{ key: "total", cells: ["total", open, parked, open + parked, percent(d.n, d.n)] }]);
      return { notes: [`n = ${d.n} open and parked · now`] };
    } };
  },
  dispatch: () => {
    const t = grid("Recorded dispatches by tier", ["Tier", "Count", "Share"], true);
    return { els: [t.el], draw: (d) => {
      const top = Math.max(1, ...d.tiers.map((x) => x.n));
      t.set(d.tiers.map((x) => ({ key: x.tier, cells: [x.tier, x.n, percent(x.n, d.n)], bar: x.n / top })));
      return { tag: "canary sample", notes: [`n = ${d.n} · ${d.from ? span(d.from, d.to) : "period not recorded"} · this machine's record of allowed dispatches`] };
    } };
  },
  runs: () => {
    const w = grid("Rotations per managed window", ["Window", "Starts", "Rotations", "Period"], false);
    const s = grid("Orders taken and landed per sprint", ["Sprint", "Taken", "Landed", "Rotations", "Period"], false);
    return { els: [w.el, s.el], draw: (d) => {
      w.set(d.windows.map((x) => ({ key: x.role, cells: [x.role, x.starts, x.rotations, span(x.from, x.to)] })));
      s.set(d.sprints.map((x) => ({ key: x.key, cells: [x.name, x.taken, x.landed, x.rotations, span(x.from, x.to)] })));
      const all = [...d.windows, ...d.sprints], from = all.map((x) => x.from).sort()[0], to = all.map((x) => x.to).sort().at(-1);
      const shown = d.sprintLogs > d.sprints.length ? `newest ${d.sprints.length} of ${d.sprintLogs} sprint logs` : plural(d.sprintLogs, "sprint log");
      return { notes: [`n = ${plural(d.windows.length, "window log")} · ${shown} · ${span(from, to)}`] };
    } };
  },
  decisions: () => {
    const t = grid("Cards in the last 30 days", ["Cards", "n"], false), g = histogram("Time from answer to close");
    const head = h("h3", { class: "dh-sub" }, "Answer to close");
    return { els: [t.el, head, g.el], draw: (d) => {
      t.set([["asked", d.asked], ["answered", d.answered], ["closed", d.closed]].map(([k, v]) => ({ key: k, cells: [k, v] })));
      g.set(d.buckets);
      return { tag: "last 30 days", notes: [`n = ${d.n} closed after an answer · last 30 days`] };
    } };
  },
};

/* [key, label, value, detail] of the strip from the figures; a figure the home cannot give reads "n/a" with why. */
function cells(strip) {
  const cell = (key, label, c, value, detail) => (c.absent ? [key, label, "n/a", c.absent] : [key, label, value(c), detail(c)]);
  return [
    cell("open", "Open orders", strip.open, (c) => c.n, (c) => `${c.parked} parked, not counted`),
    cell("resolved", "Resolved", strip.resolved, (c) => c.n, () => "all time"),
    cell("recent", "Resolved, 30 d", strip.recent, (c) => c.n, (c) => (c.undated ? `${c.undated} undated, not counted` : "last 30 days")),
    cell("median", "Median to resolve", strip.median, (c) => (c.days == null ? "n/a" : days(c.days)), (c) => (c.n ? `opened to resolved · last ${c.n}` : "no dated resolved order") + (c.undated ? ` · ${c.undated} undated` : "")),
    cell("slices", "Slices landed", strip.slices, (c) => `${c.landed} / ${c.of}`, (c) => (c.of ? `${percent(c.landed, c.of)} · open orders` : "no open order has slices")),
    cell("loose", "Loose ends", strip.loose, (c) => c.n, () => "open"),
    cell("needs", "Cards for you", strip.needs, (c) => c.n, () => "need an answer"),
    cell("close", "Answer to close", strip.close, (c) => (c.seconds == null ? "n/a" : took(c.seconds)), (c) => (c.n ? `median · ${c.n} in 30 d` : "none closed in 30 d")),
  ];
}

class ViewDashboard extends HTMLElement {
  connectedCallback() {
    this.className = "page";
    this.head = pageHead({ title: "Dashboard" });
    this.stats = statStrip();
    this.msg = h("div", { class: "st-msg", role: "status" });
    this.panels = new Map(PANELS.map(([key, title]) => [key, panel(key, title, MAKERS[key])]));
    this.foot = h("p", { class: "dh-none mono", hidden: true });
    this.append(this.head.el, h("div", { class: "page-body" }, this.msg, this.stats.el,
      h("div", { class: "dh-grid" }, ...[...this.panels.values()].map((p) => p.el)), this.foot));
    this.scope = store.scope; this.busy = false; this.again = false;
    this.unsubscribe = store.subscribe((s, ch) => { if (ch.meta.kind && ch.meta.kind !== "conn") this.load(); });
    this.timer = setInterval(() => this.load(), EVERY);
    this.load();
  }
  disconnectedCallback() { this.unsubscribe?.(); clearInterval(this.timer); }

  /* One read at a time; a change during a read asks for one more after it. */
  async load() {
    if (store.scope !== this.scope || !this.isConnected) return;       // a hub switched repo: this page is being replaced
    if (this.busy) { this.again = true; return; }
    this.busy = true;
    let data = null, why = "The board did not answer.";
    try {
      const r = await fetch("/api/stats" + (this.scope ? "?tab=" + encodeURIComponent(this.scope) : ""), { cache: "no-store" });
      const j = await r.json();
      if (r.ok) data = j; else why = j.error || "The read failed.";
    } catch { /* keep the sentence above */ }
    this.busy = false;
    if (!this.isConnected || store.scope !== this.scope) return;
    this.msg.className = "st-msg" + (data ? "" : " bad"); setText(this.msg, data ? "" : why);
    if (data) this.draw(data);
    if (this.again) { this.again = false; this.load(); }
  }

  draw(d) {
    this.head.update([scopeLabel(), "as of " + d.now.slice(0, 16).replace("T", " "), "all figures observed"].filter(Boolean).join(" · "));
    this.stats.set(cells(d.strip));
    const gone = [], broken = [];
    for (const [key, title] of [...PANELS, ["tests", TESTS]]) {
      const p = this.panels.get(key), got = d.panels[key];
      if (got.absent) (got.failed ? broken : gone).push(`${title.toLowerCase()} (${got.absent})`);
      if (p) { setAttr(p.el, "hidden", got.absent ? "" : null); if (!got.absent) p.set(got); }
    }
    const lines = [gone.length ? "Not recorded in this home: " + gone.join("; ") + "." : "", broken.length ? "Could not read: " + broken.join("; ") + "." : ""].filter(Boolean);
    this.foot.hidden = !lines.length;
    setText(this.foot, lines.join("\n"));
  }
}
customElements.define("gb-view-dashboard", ViewDashboard);
