/* CI Flow: where each order stands between its first commit and its close, and what to do next (WO-306).
   The page draws the state's `flow` key, which holds what flow.py printed; it computes no state, count or rule of its own, and it
   only shows. Text from order files and from a repo's report is put on the page as text. */
import { h, setText, icon } from "../ui.js";
import { store } from "../store.js";
import { pageHead, hashOf, openOrder, queryParams, setQuery } from "../shared.js";

/* [id, band, label, the track's short label, what the state means]. The ten ids are flow.py's. */
const STATES = [
  ["building", "build", "Building", "Building", "A worker is on it, or its branch has commits and has not been handed back."],
  ["read", "build", "Awaiting read", "Read", "Handed back. The orchestrator has not read the diff yet."],
  ["decision", "build", "Awaiting decision", "Decision", "A card or a question is open on it. It waits on a person."],
  ["ready", "gate", "Ready", "Ready", "Read is clean and nothing is open. Not in the queue yet."],
  ["queued", "gate", "Queued", "Queued", "In the landing queue, waiting for the gate to be free."],
  ["gating", "gate", "Gating", "Gating", "The gate is running on it now."],
  ["red", "gate", "Red", "Red", "The gate ended red. It is run again, or goes back to building."],
  ["gated", "gate", "Gated", "Gated", "Passed. The pass holds for exactly this content."],
  ["merged", "after", "Merged, still open", "Merged", "On the main branch, and the order is not closed. Each row says what is owed. Never expires."],
  ["done", "after", "Done", "Done", "Closed."],
].map(([id, band, label, step, what]) => ({ id, band, label, step, what }));
const INFO = Object.fromEntries(STATES.map((s) => [s.id, s]));
const BANDS = [["build", "Build", "from the first commit to a clean read"], ["gate", "Gate", "reported by the repo's own gate and land tools"], ["after", "After the merge", "merged is not done"]];
const TRACK = STATES.map((s) => s.id).filter((id) => id !== "red");     // a red order is drawn on the gating step
const REPORTED_BY_REPO = ["queued", "gating", "red", "gated"];
const KINDS = { adjudicate: "notes to adjudicate", proof: "a proof", accept: "your accept", resolve: "to resolve", other: "other" };
const WHO = { orchestrator: "orchestrator", owner: "you", worker: "worker", repo: "repo" };
const ROWS = 12, ACTS = 5;

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const age = (at) => {
  const t = Date.parse(at || "");
  if (Number.isNaN(t)) return "n/a";
  const s = Math.max(0, (Date.now() - t) / 1000);
  return s < 3600 ? Math.floor(s / 60) + " min" : s < 86400 ? Math.floor(s / 3600) + " h" : Math.floor(s / 86400) + " d";
};
/* A time that ages while the page is open: the tick rewrites it from the same stamp. */
const aging = (at, cls, before = "", after = "") => h("span", { class: cls, dataset: { since: at || "", before, after }, title: at || "not dated" }, before + age(at) + after);
/* How long an order has been in its state. Whether that is long is flow.py's `old` flag, never worked out from the time. */
const waited = (o, cls, before) => {
  const el = aging(o.since, o.old ? `${cls} fl-old`.trim() : cls, before);
  if (o.old) el.title += " · waiting long";
  return el;
};
const when = (at) => { const d = new Date(at); return Number.isNaN(d.getTime()) ? String(at || "") : d.toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }); };

/* Replace what `box` holds, only when `sig` moved; a focused control (by data-key) keeps the focus. */
function redraw(box, sig, build) {
  if (box.__sig === sig) return;
  box.__sig = sig;
  const held = box.contains(document.activeElement) ? document.activeElement.dataset.key : null;
  box.replaceChildren(...build().filter(Boolean));
  if (held) box.querySelector(`[data-key="${CSS.escape(held)}"]`)?.focus({ preventScroll: true });
}

class ViewFlow extends HTMLElement {
  connectedCallback() {
    this.className = "page";
    const q = queryParams();
    this.stage = INFO[q.get("state")] ? q.get("state") : null;
    this.sel = q.get("order"); this.kind = ""; this.all = false; this.allActs = false;
    this.head = pageHead({ title: "CI Flow" });
    this.notice = h("div", { class: "notice fl-notice", role: "status", hidden: true });
    this.off = h("div", { class: "panel pad", hidden: true });
    this.next = h("section", { class: "panel fl-next", "aria-label": "Next up" });
    this.tiles = {}; this.bandNotes = {};
    const pipe = h("section", { class: "fl-pipe", "aria-label": "States of the pipeline" }, BANDS.map(([id, label]) => {
      this.bandNotes[id] = h("small");
      const tiles = h("div", { class: "fl-tiles" }, STATES.filter((s) => s.band === id).map((s) => {
        const t = h("button", { class: "fl-tile", type: "button", dataset: { state: s.id, key: s.id }, onclick: () => this.pick(s.id) },
          h("span", { class: "fl-lbl" }, h("i"), h("span", null, s.id === "merged" ? "Merged, open" : s.label)), h("span", { class: "fl-n" }), h("span", { class: "fl-sub" }, h("span"), h("span", { class: "fl-old" })));
        this.tiles[s.id] = t;
        return t;
      }));
      return h("div", { class: "fl-band", dataset: { band: id } }, h("h2", null, h("span", null, label), this.bandNotes[id]), tiles);
    }));
    this.heading = h("h3");
    this.search = h("input", { class: "input fl-q", type: "search", placeholder: "Filter this state", "aria-label": "Filter this state", oninput: () => { this.all = false; this.drawList(); } });
    this.what = h("div", { class: "fl-what" });
    this.kinds = h("div", { class: "fl-kinds", role: "group", "aria-label": "Kind of thing owed" });
    this.rows = h("div", { class: "fl-rows" });
    this.detail = h("aside", { class: "panel fl-detail", "aria-live": "polite", "aria-label": "The picked order" });
    const split = h("div", { class: "fl-split" },
      h("section", { class: "panel fl-list" }, h("header", null, this.heading, this.search), this.what, this.kinds, this.rows), this.detail);
    this.unknown = h("section", { class: "panel fl-unknown", hidden: true });
    this.main = h("div", { class: "fl-main", hidden: true }, this.next, pipe, split, this.unknown,
      h("p", { class: "muted small" }, "This page only shows. It runs no gate and no land, and it changes no order. A state with no facts in this repo reads “not reported”, never 0."));
    this.append(this.head.el, h("div", { class: "page-body" }, this.notice, this.off, this.main));
    this.unsubscribe = store.subscribe((_s, changes) => { if (changes.has("flow")) this.render(); });
    this.tick = setInterval(() => this.ages(), 30000);
    this.render();
  }
  disconnectedCallback() { this.unsubscribe?.(); clearInterval(this.tick); }

  get status() { return store.state.flow?.status || null; }
  order(id) { return this.status?.orders.find((o) => o.id === id); }
  stateRow(id) { return this.status?.states.find((r) => r.id === id); }
  ages() { for (const el of this.querySelectorAll("[data-since]")) setText(el, el.dataset.before + age(el.dataset.since) + el.dataset.after); }

  /* Open a state (and an order in it). */
  pick(state, order = null) {
    if (state !== this.stage) { this.kind = ""; this.all = false; this.search.value = ""; }
    this.stage = state; this.sel = order;
    if (order) { this.kind = ""; this.search.value = ""; }
    this.drawTiles(); this.drawList();
    this.remember();
  }
  remember() {
    const p = new URLSearchParams();
    if (this.stage) p.set("state", this.stage);
    if (this.sel) p.set("order", this.sel);
    setQuery(p);
  }

  render() {
    const f = store.state.flow, s = this.status;
    this.main.hidden = !s; this.off.hidden = !!s;
    this.notice.hidden = true;
    if (!s) {
      this.head.update(""); this.head.el.querySelector(".sub").__sig = null;
      const reading = f ? f.state === "reading" : !store.state.version;     // a state with no `flow` at all is an older server's
      redraw(this.off, JSON.stringify([reading, f?.why]), () => reading ? [h("gb-skeleton", { lines: 4 }), h("p", { class: "muted" }, "Reading where each order stands…")]
        : [h("gb-empty", { icon: "zap", title: "CI Flow is not available", desc: f ? f.why || "The flow script has given no answer." : "The board's server is older than this page: restart the board." })]);
      return;
    }
    const problem = f.state === "failed" ? "The last run of the flow script failed, so this is the picture from before it: " + f.why
      : s.report.state === "failed" ? "The repo's report failed: " + (s.report.why || "no reason given") : "";
    this.notice.hidden = !problem; setText(this.notice, problem);
    this.drawHead();
    if (!this.stage || !this.stateRow(this.stage)?.reported) {
      this.stage = ["gated", "ready", "red", "read", "decision", "building", "gating", "queued", "merged", "done"].find((id) => this.stateRow(id)?.orders > 0) || "building";
      this.sel = null;
    }
    this.drawNext(); this.drawTiles(); this.drawList(); this.drawUnknown();
  }

  drawHead() {
    const s = this.status, c = s.counts, open = s.orders.filter((o) => o.state !== "done").length, m = s.main_check;
    const reds = m?.reds || [];
    redraw(this.head.el.querySelector(".sub"), JSON.stringify([open, c, m, s.at]), () => [
      h("span", { class: "fl-sum" }, `${plural(open, "order")} in the pipeline · `), aging(s.at, "fl-at", "last change ", " ago"),
      h("span", null, ` · ${c.not_started ?? 0} not started, ${c.parked ?? 0} parked, ${c.held ?? 0} held are on `, h("a", { href: hashOf("work/list") }, "Work")),
      m ? h("span", { class: "fl-check" + (m.status === "green" ? "" : " bad"), title: reds.join("\n") }, ` · Last check of main: ${when(m.at)}, ${m.status}${reds.length ? ", " + plural(reds.length, "failure") : ""}`) : null,
    ]);
  }

  drawTiles() {
    const none = REPORTED_BY_REPO.every((id) => !this.stateRow(id)?.reported);
    for (const [id, , note] of BANDS) setText(this.bandNotes[id], id === "gate" && none ? "this repo reports no gate" : note);
    for (const info of STATES) {
      const t = this.tiles[info.id], r = this.stateRow(info.id), on = !!r?.reported;
      t.disabled = !on;
      t.classList.toggle("off", !on);
      t.classList.toggle("zero", on && !r.orders);
      if (on) t.setAttribute("aria-pressed", String(info.id === this.stage)); else t.removeAttribute("aria-pressed");
      setText(t.querySelector(".fl-n"), on ? String(r.orders) : "not reported");
      const parts = r.orders && r.parts && r.parts !== r.orders ? ` · ${plural(r.parts, "part")}` : "";
      setText(t.querySelector(".fl-sub > span"), !on ? "n/a" : (r.orders === 1 ? "order" : "orders") + parts);
      setText(t.querySelector(".fl-old"), on && r.old ? ` · ${r.old} old` : "");
    }
  }

  drawNext() {
    const n = store.state.flow.next;
    const titles = n ? [...n.acts, ...n.owner].map((a) => this.order(a.order)?.title || "") : [];
    redraw(this.next, JSON.stringify([n && { ...n, at: 0 }, titles, this.allActs]), () => {
      if (!n) return [h("h2", null, "Next up"), h("p", { class: "muted" }, "Not available.")];
      const shown = this.allActs ? n.acts : n.acts.slice(0, ACTS), more = n.acts.length - shown.length;
      const acts = h("ol", { class: "fl-acts" }, shown.map((a, i) => h("li", { class: i ? null : "first" },
        h("button", { type: "button", dataset: { act: a.act, order: a.order, key: `${a.act}:${a.order}:${a.part || ""}` }, onclick: () => { const o = this.order(a.order); if (o) this.pick(o.state, o.id); } },
          h("b", null, a.text || `${a.act} WO-${a.order}`), " ", h("span", { class: "muted" }, this.order(a.order)?.title || "")))));
      const st = n.start, ids = st.orders || [];
      const start = !st.k ? "Start nothing" : !ids.length ? "Nothing to start" : `Start ${plural(ids.length, "order")}`;
      return [
        h("h2", null, "Next up ", h("span", null, "the same answer the orchestrator's command prints")),
        h("div", { class: "fl-two" },
          h("div", null, h("h3", null, "The orchestrator's act now ", h("span", null, "one at a time, nearest done first")),
            n.acts.length ? acts : h("p", { class: "muted fl-noact" }, "Nothing to resolve, land, gate, read or adjudicate."),
            n.acts.length > ACTS ? h("button", { class: "btn sm fl-more", type: "button", dataset: { key: "acts" }, onclick: () => { this.allActs = !this.allActs; this.drawNext(); } }, more ? `then ${more} more` : "show fewer") : null),
          h("div", null, h("h3", null, "Worker slots ", h("span", null, "beside those acts")),
            h("p", { class: "fl-start" }, h("b", null, start), ids.length && st.k ? ": " + ids.map((i) => "WO-" + i).join(", ") : "",
              h("span", { class: "muted" }, ` · ${st.workers} at once, ${st.busy} busy (building, awaiting read, red)` + (st.k > ids.length ? `, ${plural(st.k - ids.length, "slot")} free` : ""))),
            h("p", { class: "muted fl-listed" }, `Listed, not ordered: ${plural(n.listed.proof || 0, "proof")} owed, ${plural(n.listed.other || 0, "other thing")} pending.`))),
        h("p", { class: "fl-you" }, h("b", null, n.owner.length ? "Waiting on you (blocks nothing else): " : "Waiting on you: "),
          n.owner.length ? n.owner.map((o) => `WO-${o.order}: ${o.what}`).join("; ") + "." : "nothing."),
      ];
    });
  }

  /* The orders of the opened state: the oldest first, the newest first among the done ones. */
  inStage() {
    const at = (o) => Date.parse(o.since || "") || (this.stage === "done" ? 0 : Infinity);
    return this.status.orders.filter((o) => o.state === this.stage)
      .sort((a, b) => (this.stage === "done" ? at(b) - at(a) : at(a) - at(b)) || a.id.localeCompare(b.id));
  }

  drawList() {
    if (!this.status) return;
    const info = INFO[this.stage], all = this.inStage(), q = this.search.value.trim().toLowerCase();
    let list = this.stage === "merged" && this.kind ? all.filter((o) => (o.kind || "other") === this.kind) : all;
    if (q) list = list.filter((o) => [`wo-${o.id}`, o.title, o.next?.what, o.owed].join(" ").toLowerCase().includes(q));
    if (!this.order(this.sel) || this.order(this.sel).state !== this.stage || !list.some((o) => o.id === this.sel)) this.sel = list[0]?.id || null;
    if (!this.all && list.findIndex((o) => o.id === this.sel) >= ROWS) this.all = true;
    setText(this.heading, `${info.label} · ${plural(all.length, "order")}`);
    redraw(this.what, JSON.stringify([this.stage, this.status.settings.done_days]), () => this.stage !== "done" ? [info.what]
      : [`${info.what} Leaves this page after ${plural(this.status.settings.done_days, "day")} (`, h("a", { href: hashOf("settings/flow") }, "Settings, CI Flow"), ")."]);
    const counts = [["", "all", all.length], ...Object.entries(KINDS).map(([k, name]) => [k, name, all.filter((o) => (o.kind || "other") === k).length])];
    this.kinds.hidden = this.stage !== "merged";
    redraw(this.kinds, JSON.stringify([this.stage, counts, this.kind]), () => this.stage !== "merged" ? [] : counts.map(([k, name, n]) =>
      h("button", { class: "chip", type: "button", "aria-pressed": String(k === this.kind), dataset: { kind: k, key: "kind:" + k }, onclick: () => { this.kind = k; this.all = false; this.drawList(); this.remember(); } },
        name, h("span", { class: "n" }, String(n)))));
    const shown = this.all ? list : list.slice(0, ROWS);
    const elsewhere = this.status.orders.flatMap((o) => (o.state === this.stage ? [] : (o.parts || []).filter((p) => p.state === this.stage).map((p) => (p.id ? `WO-${o.id} ${p.id}` : `WO-${o.id}`))));
    redraw(this.rows, JSON.stringify([this.stage, shown, list.length, elsewhere, this.sel]), () => [
      ...shown.map((o) => this.row(o)),
      list.length ? null : h("p", { class: "muted fl-none" }, all.length ? "Nothing in this state matches the filter." : "No order is in this state."),
      list.length > shown.length ? h("button", { class: "btn sm fl-more", type: "button", dataset: { key: "rows" }, onclick: () => { this.all = true; this.drawList(); } },
        `${list.length - shown.length} more: show all ${list.length}`) : null,
      elsewhere.length ? h("p", { class: "muted small fl-else" }, "Parts in this state whose order sits elsewhere: " + elsewhere.join(", ")) : null,
    ]);
    this.drawDetail();
  }

  row(o) {
    const nx = o.next || {};
    return h("button", { class: "fl-row", type: "button", "aria-current": o.id === this.sel ? "true" : null, dataset: { id: o.id, key: o.id },
      onclick: () => {
        this.sel = o.id; this.drawList(); this.remember();
        if (matchMedia("(max-width: 1100px)").matches) this.detail.scrollIntoView({ block: "start" });
      } },
      h("span", { class: "fl-who" }, h("span", { class: "fl-id" }, "WO-" + o.id), h("gb-sev", { level: o.sev })),
      h("span", { class: "fl-mid" }, h("span", { class: "fl-title" }, o.title),
        h("span", { class: "fl-nx" }, nx.who ? h("b", null, WHO[nx.who] || nx.who) : null, nx.who ? " " : "", nx.what || "",
          o.detail ? h("span", { class: "fl-chip" }, o.detail) : null, o.kind ? h("span", { class: "fl-chip fl-kind" }, KINDS[o.kind] || o.kind) : null),
        o.owed ? h("span", { class: "fl-owed" }, "owed: " + o.owed) : null,
        o.parts?.length ? h("span", { class: "fl-chips" }, o.parts.map((p) => h("span", { class: "fl-chip", dataset: { state: p.state } }, h("i"), `${p.id || p.branch || "WO-" + o.id} ${(INFO[p.state]?.label || p.state).toLowerCase()}`))) : null),
      waited(o, "fl-age"));
  }

  drawDetail() {
    const o = this.order(this.sel);
    redraw(this.detail, JSON.stringify(o || null), () => {
      if (!o) return [h("p", { class: "muted fl-none" }, "Pick an order to see where it is in the flow.")];
      const unused = new Set(o.unused || []), nx = o.next || {}, info = INFO[o.state];
      const at = (state) => TRACK.indexOf(state === "red" ? "gating" : state), now = at(o.state);
      const track = h("ol", { class: "fl-track", "aria-label": "Where this order is in the flow" }, TRACK.map((id, k) => {
        const current = k === now, skip = !current && unused.has(id);
        const cls = ["fl-step", current && "now", current && o.state === "red" && "red", skip && "unused", !skip && k < now && "done"].filter(Boolean).join(" ");
        const name = current && o.state === "red" ? "Red" : INFO[id].step;
        return h("li", { class: cls, "aria-current": current ? "step" : null, dataset: { step: id }, title: INFO[id].label + (skip ? ": not used by this repo" : "") }, h("span", null, name));
      }));
      const kv = (k, ...v) => [h("dt", null, k), h("dd", null, ...v)];
      const bar = (state) => h("span", { class: "fl-bar", "aria-hidden": "true" }, TRACK.map((_id, k) => h("i", { class: k < at(state) ? "d" : k === at(state) ? (state === "red" ? "r" : "n") : null })));
      return [
        h("header", null, h("h3", null, h("span", { class: "fl-id" }, "WO-" + o.id), " ", o.title), h("gb-sev", { level: o.sev }),
          h("button", { class: "btn sm", type: "button", dataset: { key: "open" }, onclick: () => openOrder(o.id) }, icon("out"), "Open order")),
        h("div", { class: "fl-body" }, track,
          h("h4", null, "Now"),
          h("dl", { class: "fl-kv" }, kv("State", info?.label || o.state, o.since ? waited(o, "", ", for ") : ", not dated"),
            kv("Next", nx.who ? `${WHO[nx.who] || nx.who}: ` : "", nx.what || "nothing"),
            o.detail ? kv("Detail", o.detail) : null, o.owed ? kv("Owed", o.owed) : null,
            unused.size ? kv("Not used here", [...unused].map((x) => (INFO[x]?.label || x).toLowerCase()).join(", ") + " (dashed steps)") : null),
          o.parts?.length ? [h("h4", null, "Parts (the order sits at its least advanced one)"), o.parts.map((p) => h("div", { class: "fl-part", dataset: { part: p.id } },
            h("span", { class: "fl-id" }, p.id || "WO-" + o.id), h("span", { class: "fl-pt" }, p.title ? p.title + " · " : null, h("span", { class: "muted" }, (INFO[p.state]?.label || p.state).toLowerCase()),
              p.branch ? h("span", { class: "muted fl-ref" }, ` · ${p.branch}${p.head ? " " + p.head : ""}`) : null,
              p.with?.length ? h("span", { class: "muted" }, ` · lands with ${p.with.join(", ")}`) : null), bar(p.state)))] : null,
          h("h4", null, "How it got here (newest first)"),
          o.history?.length ? o.history.map((e) => h("div", { class: "fl-ev" }, h("span", { class: "muted" }, when(e.at)), h("b", null, e.what),
            h("span", null, h("span", { class: "muted" }, e.by ? e.by + (e.ref ? " · " : "") : ""), e.ref || ""))) : h("p", { class: "muted small" }, "No dated event is recorded.")),
      ];
    });
  }

  drawUnknown() {
    const u = this.status.unknown || [];
    this.unknown.hidden = !u.length;
    redraw(this.unknown, JSON.stringify(u), () => u.length ? [h("h3", null, `Cannot be placed · ${plural(u.length, "order")}`),
      h("ul", null, u.map((x) => h("li", { dataset: { id: x.id } }, h("span", { class: "fl-id" }, "WO-" + x.id), " ", x.why || "")))] : []);
  }
}
customElements.define("gb-view-flow", ViewFlow);
