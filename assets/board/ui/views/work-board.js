/* Work as a board by state: a strip of counts, the columns, and under them the same orders as a table beside their severities.
   A card that changes state glides to its new column; nothing else moves. */
import { h, icon, setText, setAttr, reconcile, reduced, fuzzy } from "../ui.js";
import { store, SEV_RANK } from "../store.js";
import { pageHead, WORK_TABS, workSummary, openOrder, route, statStrip, share, percent } from "../shared.js";
import { requestAction } from "../actions.js";

const COLUMNS = [
  { id: "active", title: "In progress", empty: ["Nothing in progress", "Orders appear here the moment a worker starts one."] },
  { id: "awaiting", title: "Awaiting accept", empty: ["Nothing to accept", "An order whose work has landed waits here for you to accept it or send it back."] },
  { id: "accepted", title: "Accepted, waiting to be closed", strip: "Accepted", empty: ["Nothing waiting to be closed", "An order you accepted waits here until the orchestrator closes it."] },
  { id: "ready", title: "Can start", empty: ["Nothing waiting to start", "Every open order is moving or blocked."] },
  { id: "waiting", title: "Waiting", empty: ["Nothing is blocked", "Orders that wait on another show up here."] },
  { id: "held", title: "Held", empty: ["Nothing held", "Hold an order from its drawer and it moves here."] },
  { id: "parked", title: "Parked", empty: ["Nothing parked", "Park an order with a trigger to set it aside."] },
];

/* The table's rows run in the columns' order, then by severity, then by number. */
const columnRank = (o) => COLUMNS.findIndex((c) => c.id === o.status);

/* One cell that is one run of text. */
const textCell = (cls, text) => ({ init: (td) => { const s = h("span", { class: cls }); td.append(s); return { s }; }, update: (r, o) => setText(r.s, text(o)) });
function ordersTable() {
  const t = h("gb-table", { label: "Orders" });
  t.setColumns([
    { key: "id", label: "Order", width: "72px", m: "", cell: textCell("oid", (o) => "WO-" + o.id) },
    { key: "title", label: "Title", width: "minmax(0,1fr)", cls: "title", m: "full", cell: {
      init: (td) => { const t_ = h("div", { class: "cell-title" }), u = h("div", { class: "cell-sub" }); td.append(t_, u); return { t: t_, u }; },
      update: (r, o) => { setText(r.t, o.title); r.u.hidden = !o.parked; setText(r.u, o.parked ? "Until: " + (o.trigger || "not recorded") : ""); } } },
    { key: "state", label: "State", width: "108px", m: "", cell: { init: (td) => { const b = h("gb-badge"); td.append(b); return { b }; }, update: (r, o) => setAttr(r.b, "state", o.status) } },
    { key: "sev", label: "Severity", width: "92px", m: "", cell: { init: (td) => { const s = h("gb-sev"); td.append(s); return { s }; }, update: (r, o) => setAttr(r.s, "level", o.sev) } },
    { key: "slices", label: "Slices", width: "72px", cls: "num", align: "end", m: "", cell: textCell("mono", (o) => (o.total ? `${o.done} / ${o.total}` : "n/a")) },
  ]);
  return t;
}

class ViewBoard extends HTMLElement {
  connectedCallback() {
    this.className = "page";
    this.head = pageHead({ title: "Work", tabs: WORK_TABS, active: "work/board" });
    this.head.el.style.viewTransitionName = "work-head";
    this.q = "";
    const search = h("input", { class: "input", type: "search", placeholder: "Filter cards", "aria-label": "Filter cards", id: "work-search" });
    search.addEventListener("input", () => { this.q = search.value; this.render(); });
    this.cols = {};
    const board = h("div", { class: "board", role: "list" });
    for (const c of COLUMNS) {
      const body = h("div", { class: "col-body", role: "list" });
      const count = h("span", { class: "count" }, "0");
      const empty = h("gb-empty", { dense: "", title: c.empty[0], desc: c.empty[1] });
      const col = h("section", { class: "col", "data-col": c.id, "aria-label": c.title, role: "listitem" },
        h("header", { class: "col-head" }, h("gb-badge", { state: c.id, label: c.title }), count), body, empty);
      this.cols[c.id] = { body, count, empty };
      board.append(col);
    }
    this.stats = statStrip();
    this.table = ordersTable();
    this.table.addEventListener("row-open", (e) => openOrder(e.detail.id));
    this.listNote = h("span", { class: "bp-n" }); this.sevNote = h("span", { class: "bp-n" });
    this.sevRows = h("tbody");
    const panel = (cls, title, note, body) => h("section", { class: "panel bp " + cls, "aria-label": title }, h("h2", { class: "st-h" }, title, note), body);
    const sevTable = h("table", { class: "st-table bp-sev-table" }, h("thead", null, h("tr", null,
      h("th", null, "Severity"), h("th", { class: "num" }, "n"), h("th", { class: "num" }, "Share"), h("th", { class: "num" }, "Cum"), h("th", { "aria-label": "Share bar" }))), this.sevRows);
    this.append(this.head.el, h("div", { class: "page-body board-body" }, this.stats.el,
      h("div", { class: "toolbar" }, h("label", { class: "search grow" }, h("span", { class: "sr-only" }, "Filter cards"), icon("search"), search)),
      h("div", { class: "board-scroll" }, board),
      h("div", { class: "board-more" }, panel("bp-orders", "Orders", this.listNote, this.table), panel("bp-sev", "By severity", this.sevNote, sevTable))));
    this.addEventListener("open-order", (e) => openOrder(e.detail));
    this.addEventListener("accept-order", (e) => requestAction("accept", e.detail));
    this.addEventListener("send-back-order", (e) => requestAction("send-back", e.detail));
    this.unsub = store.subscribe(() => this.render());
    this.render(true);
    this.onSel = () => this.select();
    addEventListener("hashchange", this.onSel);
  }
  disconnectedCallback() { this.unsub?.(); removeEventListener("hashchange", this.onSel); }
  select() { for (const c of this.querySelectorAll("gb-order-card")) { if (c.__key === route.drawer) c.dataset.selected = ""; else delete c.dataset.selected; } }

  render(first) {
    this.head.update(workSummary());
    this.strip();
    const q = this.q.trim().replace(/^wo-?/i, "");
    const orders = store.orders().filter((o) => !q || o.id.includes(q) || fuzzy(q, o.title).score > 0).sort((a, b) => SEV_RANK[a.sev] - SEV_RANK[b.sev] || Number(a.id) - Number(b.id));

    // 1. remember where every card is, 2. move cards that changed column, 3. patch each column, 4. glide what moved
    const before = new Map(); const known = new Map();
    for (const el of this.querySelectorAll("gb-order-card")) { if (el.classList.contains("is-leaving")) continue; known.set(el.__key, el); before.set(el.__key, el.getBoundingClientRect()); }
    for (const o of orders) { const el = known.get(o.id), body = this.cols[o.status]?.body; if (el && body && el.parentElement !== body) body.append(el); }
    for (const c of COLUMNS) {
      const items = orders.filter((o) => o.status === c.id), ref = this.cols[c.id];
      reconcile(ref.body, items, {
        move: false, key: (o) => o.id,
        create: (o) => { const el = h("gb-order-card"); el.order = o; return el; },
        update: (el, o) => { el.order = o; },
      });
      setText(ref.count, items.length); ref.empty.hidden = items.length > 0;
    }
    if (!first && !reduced()) for (const [k, a] of before) {
      const el = known.get(k); if (!el || !el.isConnected || el.classList.contains("is-entering")) continue;
      const b = el.getBoundingClientRect(), dx = a.left - b.left, dy = a.top - b.top;
      if (Math.abs(dx) > 2 || Math.abs(dy) > 2) el.animate([{ transform: `translate(${dx}px, ${dy}px)`, zIndex: 5 }, { transform: "none", zIndex: 5 }], { duration: 520, easing: "cubic-bezier(.2,.8,.2,1)" });
    }
    this.listed(orders);
    this.select();
  }

  /* The counts of the strip: every open and parked order, whatever the filter says. */
  strip() {
    const all = store.orders(), n = all.length, open = all.filter((o) => !o.parked).length, loose = store.state.looseEnds.count;
    const of = (k, label, count) => [k, label, count, share(count, n)];
    this.stats.set([of("open", "Open", open),
      ...COLUMNS.map((c) => of(c.id, c.strip || c.title, all.filter((o) => o.status === c.id).length)),
      ["loose", "Loose ends", loose, loose ? "open" : "none"]]);
  }

  /* The table and the severities of the orders the filter lists. */
  listed(orders) {
    const rows = [...orders].sort((a, b) => columnRank(a) - columnRank(b) || SEV_RANK[a.sev] - SEV_RANK[b.sev] || Number(a.id) - Number(b.id));
    this.table.rows = rows;
    const total = rows.reduce((a, o) => a + o.total, 0), done = rows.reduce((a, o) => a + o.done, 0), n = rows.length;
    setText(this.listNote, `${n} listed · slices landed ${total ? `${done} / ${total} · ${percent(done, total)}` : "n/a"}`);
    setText(this.sevNote, `n = ${n}`);
    const count = new Map();
    for (const o of rows) count.set(o.sev, (count.get(o.sev) || 0) + 1);
    let cum = 0;
    const sevs = [...count].sort((a, b) => b[1] - a[1] || SEV_RANK[a[0]] - SEV_RANK[b[0]]).map(([sev, k]) => ({ sev, k, cum: (cum += k), n }));
    reconcile(this.sevRows, sevs, {
      move: false, key: (s) => s.sev,
      create: (s) => {
        const tr = h("tr", { "data-sev": s.sev }, h("td", null, h("gb-sev", { level: s.sev })), h("td", { class: "num mono" }), h("td", { class: "num mono" }), h("td", { class: "num mono" }),
          h("td", null, h("span", { class: "bp-bar", "aria-hidden": "true" }, h("i"))));
        return tr;
      },
      update: (tr, s) => {
        const [, num, part, upto, bar] = tr.children;
        setText(num, s.k); setText(part, percent(s.k, s.n)); setText(upto, percent(s.cum, s.n));
        bar.firstChild.firstChild.style.width = (100 * s.k / s.n) + "%";
      },
    });
  }
}
customElements.define("gb-view-board", ViewBoard);
