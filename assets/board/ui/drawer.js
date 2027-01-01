/* drawer.js - order detail, shown in the side drawer over whatever view is open.
   Built once per order, then patched in place on every store update, so a slice landing under an open
   drawer changes one segment and one row, and the scroll position never moves. It has two views: the summary, and the order
   as written, which is read from the board when chosen and which a store update leaves alone. */
import { h, icon, setText, setAttr, reconcile, toast, relTime } from "./ui.js";
import { store } from "./store.js";
import { go, statStrip, percent } from "./shared.js";
import { actionLabel, actionsMenu, requestAction } from "./actions.js";
import { markdown } from "./md.js";

const chipLink = (label, onclick) => h("button", { class: "g-chip", type: "button", onclick }, label);

/* One file of an order, from its first `##` heading on (front matter, title and role banner are left out); whole when it has
   none. A file the board would not read shows its reason. */
function fileText(f) {
  if (f.error) return h("p", { class: "notice" }, f.error);
  const doc = markdown(f.text), first = doc.querySelector(":scope > h2");
  while (first && doc.firstChild !== first) doc.firstChild.remove();
  return doc;
}

/* The order first, then its slices as closed rows, each opening to its own text; a row with a reason opens on it. A row's
   state badge and the heading's count are filled from the store by the panel, which finds them by the slice's key. */
function orderText(files) {
  const slices = files.filter((f) => f.key !== "order");
  return [...files.filter((f) => f.key === "order").map(fileText),
    ...(slices.length ? [h("section", { class: "od-sec" }, h("h3", null, "Slices", h("span", { class: "od-landed" })), h("div", { class: "od-files" }, slices.map((f) =>
      h("details", { class: "od-file", open: !!f.error, "data-key": f.key },
        h("summary", null, h("span", { class: "sl-code" }, f.key === "slices" ? "" : f.key), h("span", { class: "sl-title" }, f.title), h("gb-badge", { hidden: true }), icon("down", "sl-chev")),
        fileText(f)))))] : [])];
}

/* One order's files as written, asked of the board -> what to show: their text, or why it cannot be read. `missing` marks a number
   the ledger does not have. */
async function askOrder(id, scope) {
  try {
    const res = await fetch("/api/order?id=" + encodeURIComponent(id) + (scope ? "&tab=" + encodeURIComponent(scope) : ""), { cache: "no-store" });
    const got = await res.json().catch(() => ({}));
    if (!res.ok) throw Object.assign(new Error(got.error || String(res.status)), { status: res.status });
    return { found: true, shown: orderText(got.files) };
  } catch (err) {
    return { missing: err.status === 404, shown: [h("p", { class: "notice" }, "The order could not be read. If the board was just upgraded, restart it. " + err.message)] };
  }
}

const closeButton = (onClose) => h("button", { class: "btn icon sm ghost", type: "button", "aria-label": "Close", "data-autofocus": "", onclick: onClose }, icon("x"));

/* An order the state does not hold, which may be a resolved one older than the list keeps: its id, a close button and its files
   as written, with no owner actions and no path. A reply for a drawer since closed, or given to another order or repo, is dropped. */
export function oldOrder(id, { onClose }) {
  const scope = store.scope;
  const note = h("p", { class: "muted small", hidden: true }, "Not in the board's list, which keeps the newest 20 resolved orders. Its files as written:");
  const text = h("div", { class: "od-view od-written" }, h("p", { class: "muted small" }, "Reading the order…"));
  const el = h("div", { class: "od" },
    h("header", { class: "od-head" }, h("div", { class: "od-ids" }, h("span", { class: "oid" }, "WO-" + id)), h("div", { class: "od-btns" }, closeButton(onClose))),
    h("div", { class: "od-body" }, note, text));
  askOrder(id, scope).then((got) => {
    const host = el.closest("gb-drawer");                     // null once another order's panel has replaced this one
    if (!host || !host.isOpen || store.scope !== scope) return;
    if (got.missing) {
      const held = el.contains(document.activeElement);      // the head's close button goes with the head: the drawer keeps the focus
      el.replaceChildren(h("div", { class: "od-body" }, h("gb-empty", { icon: "search", title: `No order WO-${id}`, desc: "The ledger has no order with that number." }, h("button", { class: "btn sm", type: "button", onclick: onClose }, "Close"))));
      const sheet = el.closest(".sheet");
      sheet.setAttribute("aria-label", "Order not found");
      if (held) sheet.focus({ preventScroll: true });
      return;
    }
    note.hidden = !got.found;
    text.replaceChildren(...got.shown);
  });
  return el;
}

export function createOrderPanel(id, { onClose }) {
  const r = {};
  r.id = h("span", { class: "oid" }); r.sev = h("gb-sev"); r.state = h("gb-badge"); r.pend = h("gb-badge", { state: "pending", label: "Pending" });
  r.close = closeButton(onClose);
  r.graph = h("button", { class: "btn sm ghost", type: "button", title: "Show this order in the graph", onclick: () => go("work/graph?focus=" + id) }, icon("graph"), h("span", null, "Show in graph"));
  r.title = h("h2", { class: "od-title" });
  r.strip = h("gb-strip", { size: "lg" }); r.prog = h("div", { class: "od-prog-text" });
  r.waits = h("div", { class: "od-chips" }); r.blocks = h("div", { class: "od-chips" });
  r.accText = h("p", { class: "muted small" }); r.accBtns = h("div", { class: "od-quick" });
  r.accSec = h("section", { class: "od-sec od-accept" }, h("h3", null, "Acceptance"), r.accText, r.accBtns);
  r.depsSec = h("section", { class: "od-sec" }, h("h3", null, "Dependencies"),
    h("div", { class: "od-deprow" }, h("span", null, "Waits on"), r.waits), h("div", { class: "od-deprow" }, h("span", null, "Waited on by"), r.blocks));
  r.slices = h("ol", { class: "od-slices" });
  r.landed = h("span", { class: "od-landed" });
  r.slicesSec = h("section", { class: "od-sec" }, h("h3", null, "Slices", r.landed), r.slices);
  r.stats = statStrip();
  r.path = h("code", { class: "path" });
  r.copy = h("button", { class: "btn sm od-copy", type: "button", "aria-label": "Copy file path" }, "Copy file path");
  r.dl = h("dl", { class: "od-dl" });
  r.acts = h("button", { class: "btn sm", type: "button", "aria-haspopup": "menu" }, "Owner actions", icon("down"));
  r.quick = h("div", { class: "od-quick" });
  r.act = h("ul", { class: "activity", "aria-label": "Requests on this order" });
  r.actEmpty = h("p", { class: "muted small" }, "No owner actions yet.");
  r.actSec = h("section", { class: "od-sec" }, h("h3", null, "Owner actions"), r.quick,
    h("p", { class: "muted small" }, "Actions are requests. The orchestrator applies them to the ledger. This board never edits an order file."), r.act, r.actEmpty);

  r.detSec = h("section", { class: "od-sec" }, h("h3", null, "Details"), r.dl);
  r.tabs = h("gb-segmented", { class: "od-tabs", "aria-label": "Order view" });
  r.tabs.options = [{ value: "summary", label: "Summary" }, { value: "order", label: "The order" }];
  r.tabs.value = "summary";
  r.summary = h("div", { class: "od-view" }, r.accSec, r.depsSec, r.slicesSec, r.actSec, r.detSec);
  r.written = h("div", { class: "od-view od-written", hidden: true });

  const el = h("div", { class: "od" },
    h("header", { class: "od-head" }, h("div", { class: "od-ids" }, r.id, r.sev, r.state, r.pend), h("div", { class: "od-btns" }, r.acts, r.graph, r.close)),
    h("div", { class: "od-body" }, r.title, h("div", { class: "od-prog" }, r.strip, r.prog), r.stats.el, r.tabs, r.summary, r.written,
      h("div", { class: "od-path" }, r.path, r.copy)));
r.acts.addEventListener("click", () => { const o = store.order(id); if (o) actionsMenu(r.acts, o); });

  r.copy.addEventListener("click", () => { const o = store.order(id); navigator.clipboard?.writeText(o.path).catch(() => {}); toast({ title: "Path copied", body: o.path, kind: "info", icon: "copy", life: 2500 }); });

  /* Read afresh each time the view is chosen. A reply goes only to the view that asked for it: not one since left, not a
     panel another order has replaced, and not a closed drawer's. */
  let asked = 0;
  async function read() {
    const mine = ++asked, scope = store.scope;
    r.written.replaceChildren(h("p", { class: "muted small" }, "Reading the order…"));
    const { shown } = await askOrder(id, scope);
    if (mine === asked && el.closest("gb-drawer")?.isOpen) r.written.replaceChildren(...shown);     // a closed drawer keeps its panel
    patchWritten();
  }

  /* The order as written is read once; its slices' states and the landed count follow the store, the text stays as it is. */
  function patchWritten() {
    const o = store.order(id); if (!o) return;
    const head = r.written.querySelector(".od-landed");
    if (head) setText(head, o.total ? `${o.done} / ${o.total} landed` : "");
    for (const row of r.written.querySelectorAll(".od-file[data-key]")) {
      const s = o.slices.find((x) => x.id === row.dataset.key), badge = row.querySelector("summary > gb-badge");
      badge.hidden = !s;
      if (s) setAttr(badge, "state", s.state);
    }
  }
  r.tabs.addEventListener("change", (e) => {
    const written = e.detail === "order";
    r.summary.hidden = written; r.written.hidden = !written;
    el.parentElement.scrollTop = 0;
    if (written) read(); else asked++;
  });

  function patch() {
    const o = store.order(id); if (!o) return;
    setText(r.id, "WO-" + o.id); setAttr(r.sev, "level", o.sev); setAttr(r.state, "state", o.status);
    r.pend.hidden = !o.pending;
    r.graph.hidden = !!o.resolved;
    setText(r.title, o.title);

    r.strip.hidden = !o.total; r.prog.hidden = !o.total;
    if (o.total) { r.strip.set(o.strip, "", `${o.done} of ${o.total} slices landed`); setText(r.prog, o.resolved ? `All ${o.total} slices landed` : o.awaiting ? "All slices landed, acceptance open" : o.status === "accepted" ? "All slices landed, accepted" : `${o.done} of ${o.total} slices landed`); }

    const of = (key, label, count) => [key, label, `${count} / ${o.total}`, percent(count, o.total)];
    r.stats.set(o.total ? [of("landed", "Slices landed", o.done), of("progress", "In progress", o.slices.filter((s) => s.state === "in-progress" || s.state === "implemented").length),
      of("waiting", "Waiting", o.slices.filter((s) => s.state === "waiting").length)] : []);
    setText(r.landed, `${o.done} / ${o.total} landed`);

    // acceptance: the owner's accept or send-back on an order whose work has landed; an order owed something says what, and has no
    // Accept; an accepted order says when and where, and has neither button
    r.accSec.hidden = !(o.awaiting || o.status === "accepted") || !!o.resolved;
    setText(r.accText, o.says || (o.asked ? "Your request is waiting for the orchestrator." : "The work has landed. Accept it, or send it back with what to change."));
    const asig = (o.acceptable ? "a" : "") + (o.sendable ? "s" : "");
    if (r.accBtns.dataset.sig !== asig) {
      r.accBtns.dataset.sig = asig;
      const ask = (kind) => () => requestAction(kind, store.order(id));
      r.accBtns.replaceChildren(...(o.acceptable ? [h("button", { class: "btn sm primary", type: "button", "data-act": "accept", onclick: ask("accept") }, icon("check"), "Accept")] : []),
        ...(o.sendable ? [h("button", { class: "btn sm", type: "button", "data-act": "send-back", onclick: ask("send-back") }, icon("history"), "Send back")] : []));
    }
    r.accBtns.hidden = !asig;

    // dependencies
    const dep = (ids) => ids.length ? ids.map((x) => chipLink(x.includes("/") ? "WO-" + x.replace("/", " ") : "WO-" + x, () => go("order/" + x.split("/")[0]))) : [h("span", { class: "g-none" }, "nothing")];
    const wsig = o.waitsOn.join() + "|" + o.blocks.join();
    if (r.waits.dataset.sig !== wsig) {
      r.waits.dataset.sig = wsig;
      r.waits.replaceChildren(...dep(o.waitsOn));
      const bl = [...new Set(o.blocks.map((b) => b.split("/")[0]))].filter((b) => b !== o.id);
      r.blocks.replaceChildren(...dep(bl));
    }
    r.depsSec.hidden = !!o.resolved;

    // slices
    r.slicesSec.hidden = !o.total;
    reconcile(r.slices, o.slices, {
      move: false, key: (s) => s.key,
      create: (s) => {
        const b = h("button", { class: "sl-row", type: "button", "aria-expanded": "false" }, h("span", { class: "sl-code" }), h("span", { class: "sl-title" }), h("gb-badge"), icon("down", "sl-chev"));
        const more = h("div", { class: "sl-more" });
        const li = h("li", { class: "sl" }, b, more); li.refs = { b, more, code: b.children[0], t: b.children[1], badge: b.children[2] };
        b.addEventListener("click", () => { const on = b.getAttribute("aria-expanded") !== "true"; b.setAttribute("aria-expanded", on); li.classList.toggle("open", on); });
        return li;
      },
      update: (li, s, old) => {
        const f = li.refs;
        setText(f.code, s.id); setText(f.t, s.title); const c = setAttr(f.badge, "state", s.state);
        const after = s.dependsOn.length ? "After " + s.dependsOn.map((d) => d.split("/")[1]).join(", ") + ". " : "Starts the chain. ";
        setText(f.more, (s.scope ? s.scope + " " : "") + (o.resolved ? "" : after));
        if (c && old) { li.classList.remove("flash"); void li.offsetWidth; li.classList.add("flash"); }
      },
    });

    // details
    const items = [];
    if (o.resolved) items.push(["Released in", o.released || "not recorded"]);
    if (o.parked) items.push(["Restart trigger", o.trigger]);
    if (o.evidence) items.push(["Evidence", o.evidence]);
    if (o.origin) items.push(["Origin", o.origin]);
    const dsig = JSON.stringify(items);
    r.detSec.hidden = !items.length;
    if (r.dl.dataset.sig !== dsig) { r.dl.dataset.sig = dsig; r.dl.replaceChildren(...items.flatMap(([k, v]) => [h("dt", null, k), h("dd", null, v)])); }
    setText(r.path, o.path);

    // owner actions: the requests still open, then the newest closed ones, for this order
    r.acts.hidden = !!o.resolved; r.actSec.hidden = !!o.resolved;
    const rows = [
      ...store.state.pending.filter((p) => p.orderId === id).map((p) => ({ id: p.id, label: actionLabel(p), state: "pending", why: p.read ? "The orchestrator has read it." : "", ts: p.ts })),
      ...store.state.log.filter((p) => p.orderId === id).slice(0, 5).map((p) => ({ id: p.id, label: actionLabel(p), state: p.outcome, why: p.outcome === "rejected" ? p.reason : "", ts: p.doneAt })),
    ];
    r.actEmpty.hidden = rows.length > 0;
    reconcile(r.act, rows, {
      move: false, key: (a) => a.id,
      create: () => h("li", null, h("gb-badge"), h("span", { class: "a-label" }, h("span", { class: "a-text" }), h("span", { class: "a-why" })), h("span", { class: "a-when" })),
      update: (li, a) => {
        const lab = li.children[1];
        setAttr(li.children[0], "state", a.state); setText(lab.children[0], a.label); setText(lab.children[1], a.why); lab.children[1].hidden = !a.why;
        setText(li.children[2], relTime(Date.now() - a.ts));
      },
    });
    const qsig = [o.status, o.held, o.parked, o.approved, o.sev].join();
    patchWritten();
    if (r.quick.dataset.sig !== qsig) {
      r.quick.dataset.sig = qsig;
      const btn = (label, ic, kind) => h("button", { class: "btn sm", type: "button", onclick: () => requestAction(kind, store.order(id)) }, icon(ic), label);
      r.quick.replaceChildren(
        ...(o.parked ? [btn("Unpark", "play", "unpark")] : [btn("Reprioritize", "flag", "severity"), ...(o.status === "ready" && !o.approved ? [btn("Approve for dispatch", "check", "approve")] : []), btn(o.held ? "Release" : "Hold", o.held ? "play" : "pause", o.held ? "release" : "hold"), btn("Park", "park", "park")]),
        btn("Note", "note", "note"));
    }
  }
  patch();
  return { el, patch };
}
