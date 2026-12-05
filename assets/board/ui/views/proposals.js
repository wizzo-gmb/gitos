/* Proposals: the federation proposals other repos filed into this repo (Incoming) and the ones this repo filed out (Outgoing),
   metadata only (the board's state never holds a proposal body). On a pending incoming one the owner asks to Accept or Decline:
   a request the orchestrator carries out (it authors the native work-order, runs the federation command and closes the action);
   the board runs nothing itself. Outgoing is read-only. The view exists only for a repo that is federated. */
import { h, setText, setAttr } from "../ui.js";
import { store } from "../store.js";
import { pageHead } from "../shared.js";
import { requestIntake } from "../actions.js";

const days = (n) => (n == null ? "" : n === 0 ? "today" : n === 1 ? "1 day ago" : `${n} days ago`);
const short = (id) => String(id).slice(0, 8);
const OPEN = { "intake-accept": "Accept requested", "intake-decline": "Decline requested" };
const NOT_LIVE = { superseded: "Superseded", withdrawn: "Withdrawn" };

/* What the owner has asked about one proposal: the open request, else the newest closed one (applied, or why not). */
function askOf(id) {
  const mine = (a) => a.orderId === id && (a.kind === "intake-accept" || a.kind === "intake-decline");
  return { open: store.state.pending.find(mine) || null, closed: store.state.log.find(mine) || null };
}

const text2 = (td) => { const t = h("div", { class: "cell-title" }), s = h("div", { class: "cell-sub" }); td.append(t, s); return { t, s }; };
const muted = (td) => { const s = h("span", { class: "muted" }); td.append(s); return { s }; };

function incomingColumns() {
  return [
    { key: "from", label: "From", width: "160px", m: "", cell: { init: muted, update: (r, x) => setText(r.s, x.from) } },
    { key: "title", label: "Proposal", width: "minmax(0,1fr)", cls: "title", m: "full", cell: { init: text2, update: (r, x) => {
      const ch = setText(r.t, x.title);
      const ask = x.closed && !x.open ? (x.closed.outcome === "rejected" ? `Not applied: ${x.closed.reason || "the orchestrator rejected it."}` : "Applied") : "";
      const sub = [short(x.id), x.filed && "filed " + x.filed, days(x.ageDays), x.overdue && "overdue", !x.registered && "sender not in the registry", ask].filter(Boolean).join(" · ");
      const c2 = setText(r.s, sub);
      return ch || c2;
    } } },
    { key: "act", label: "", width: "minmax(190px,220px)", m: "", cell: {
      init: (td) => {
        const badge = h("gb-badge", { state: "pending" }), yes = h("button", { class: "btn sm primary", type: "button" }, "Accept"), no = h("button", { class: "btn sm", type: "button" }, "Decline");
        const r = { badge, yes, no, x: null };
        yes.addEventListener("click", () => requestIntake("intake-accept", r.x));
        no.addEventListener("click", () => requestIntake("intake-decline", r.x));
        td.append(badge, yes, no);
        return r;
      },
      update: (r, x) => {
        r.x = x;
        const live = x.state === "pending";
        const ch = setAttr(r.badge, "label", x.open ? OPEN[x.open.kind] : live ? null : NOT_LIVE[x.state] || x.state);
        setAttr(r.badge, "state", x.open ? "pending" : live ? null : "superseded");
        r.badge.hidden = live && !x.open;
        r.yes.hidden = r.no.hidden = !live || !!x.open;
        return ch;
      } } },
  ];
}

function outgoingColumns() {
  return [
    { key: "to", label: "To", width: "160px", m: "", cell: { init: muted, update: (r, x) => setText(r.s, x.to) } },
    { key: "title", label: "Proposal", width: "minmax(0,1fr)", cls: "title", m: "full", cell: { init: text2, update: (r, x) => {
      const ch = setText(r.t, x.title || short(x.id));
      const c2 = setText(r.s, [short(x.id), x.sent && "sent " + x.sent, days(x.ageDays)].filter(Boolean).join(" · "));
      return ch || c2;
    } } },
    { key: "seen", label: "Target", width: "minmax(190px,220px)", m: "", cell: { init: muted, update: (r, x) => setText(r.s,
      x.state === "error" ? "Record unreadable" : x.unseen ? "Not seen running gitos since" : "Has run gitos since") } },
  ];
}

class ViewProposals extends HTMLElement {
  connectedCallback() {
    this.className = "page";
    this.head = pageHead({ title: "Proposals" });
    const table = (label, cols) => { const t = h("gb-table", { class: "panel", label, static: "" }); t.label = label; t.setColumns(cols); return t; };
    this.inTable = table("Incoming proposals", incomingColumns());
    this.outTable = table("Outgoing proposals", outgoingColumns());
    this.inEmpty = h("div", { class: "panel" }, h("gb-empty", { icon: "inbox", title: "Nothing pending", desc: "No other repo has a proposal waiting in this repo's intake." }));
    this.outEmpty = h("div", { class: "panel" }, h("gb-empty", { icon: "inbox", title: "Nothing filed", desc: "This repo has not filed a proposal into another repo." }));
    this.inHead = h("h2", null, "Incoming");
    this.outHead = h("h2", null, "Outgoing");
    this.note = h("p", { class: "muted" }, "");
    const sec = (label, head, ...kids) => h("section", { class: "pr-sec", "aria-label": label }, head, ...kids);
    this.body = h("div", { class: "page-body narrow" }, sec("Incoming proposals", this.inHead, this.inTable, this.inEmpty), sec("Outgoing proposals", this.outHead, this.outTable, this.outEmpty), this.note);
    this.append(this.head.el, this.body);
    this.unsub = store.subscribe(() => this.render());
    this.render();
  }
  disconnectedCallback() { this.unsub?.(); }
  render() {
    const p = store.state.proposals || { incoming: [], outgoing: [] };
    const live = p.incoming.filter((x) => x.state === "pending").length;
    this.head.update(live ? `${live} waiting for you` : "Nothing waiting");
    setText(this.inHead, `Incoming (${p.incoming.length})`); setText(this.outHead, `Outgoing (${p.outgoing.length})`);
    this.inTable.rows = p.incoming.map((x) => ({ ...x, ...askOf(x.id) }));
    this.outTable.rows = p.outgoing;
    this.inTable.hidden = !p.incoming.length; this.inEmpty.hidden = p.incoming.length > 0;
    this.outTable.hidden = !p.outgoing.length; this.outEmpty.hidden = p.outgoing.length > 0;
    setText(this.note, p.malformed ? `${p.malformed} file${p.malformed === 1 ? "" : "s"} in the intake could not be read as a proposal.` : "");
    this.note.hidden = !p.malformed;
  }
}
customElements.define("gb-view-proposals", ViewProposals);
