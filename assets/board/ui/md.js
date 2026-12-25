/* md.js - Markdown text as DOM nodes, for text the owner judges. The text reaches the page only as text nodes (no innerHTML, no parser),
   and its marks set no attribute but a list item's number and a right column's class. What is not formatted here is shown as written
   and nothing is dropped. The lines are read a bounded number of times, no pattern backtracks and a table has a limit on its cells, so a very large
   file does not stall the page.

   Formatted: headings, paragraphs (hard-wrapped lines joined), bulleted and numbered lists nested by indentation, `>` quotes,
   fenced and indented code, pipe tables, code spans, **bold**, a front matter block and `---` rules.

   A mark that can carry meaning stays in sight: a bullet shows the mark that was typed (`*`, `-` or `+`) and a quote a `>`, both
   drawn by the style sheet. A `#` line is a heading unless the line directly above it is a line of paragraph text, or it is inside
   a list item; then it is text. At the margin under a list item, two or more `#` end the list as a heading; one `#`, which can mean
   "number", stays the item's line. */

const MAX_DEPTH = 8;                       // lists and quotes inside one another; deeper is shown as written
const TEXT = /\S/;
const MARKER = /^(?:([-*+])|(0|[1-9]\d{0,8})([.)]))(?=[ \t])/;     // a number with a leading zero would be shown renumbered, so it is text
const BULLET = { "*": "md-star", "-": "md-minus", "+": "md-plus" };   // the class that draws the typed mark

const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
};

/* ---------------------------------------------------------------- one line */
function indentOf(s) {                     // [columns, characters] of the leading spaces and tabs
  let col = 0, i = 0;
  for (; i < s.length; i++) {
    if (s[i] === " ") col++; else if (s[i] === "\t") col += 4 - (col % 4); else break;
  }
  return [col, i];
}
function strip(s, n) {                     // `s` without its first `n` columns of indentation
  let col = 0, i = 0;
  while (i < s.length && col < n && (s[i] === " " || s[i] === "\t")) col += s[i++] === "\t" ? 4 - (col % 4) : 1;
  return " ".repeat(Math.max(0, col - n)) + s.slice(i);
}
function fenceAt(line) {
  const [col, k] = indentOf(line), c = line[k];
  if (col > 3 || (c !== "`" && c !== "~")) return null;
  let n = 0;
  while (line[k + n] === c) n++;
  const info = line.slice(k + n).trim();
  return n < 3 || (c === "`" && info.includes("`")) ? null : { c, n, col, info };
}
function closes(line, f) {
  const [col, k] = indentOf(line);
  let n = 0;
  while (line[k + n] === f.c) n++;
  return col <= 3 && n >= f.n && !TEXT.test(line.slice(k + n));
}
function headingAt(line) {
  const [col, k] = indentOf(line);
  let n = 0;
  while (line[k + n] === "#") n++;
  if (col > 3 || n < 1 || n > 6 || (line[k + n] !== " " && line[k + n] !== "\t")) return null;
  const text = line.slice(k + n).trim();
  return text ? { n, text } : null;
}
function isRule(line) {
  const [col] = indentOf(line), t = line.replace(/[ \t]/g, "");
  return col <= 3 && t.length >= 3 && /^-+$/.test(t);
}
function quoted(line) {                    // the text of a quote line, or null. `>5` and `>=` are not quotes
  const [col, k] = indentOf(line), after = line[k + 1];
  if (col > 3 || line[k] !== ">" || (after !== undefined && after !== " " && after !== "\t")) return null;
  return line.slice(k + 2);
}
function markerAt(line) {
  const [col, k] = indentOf(line), rest = line.slice(k), m = MARKER.exec(rest);
  if (!m || /^[-*+ \t]+$/.test(rest)) return null;      // a line of marks alone is text
  let i = m[0].length, gap = 0;
  while (rest[i] === " " || rest[i] === "\t") gap += rest[i++] === "\t" ? 4 : 1;
  if (i >= rest.length) return null;                    // an item with nothing in it would hide its number
  const own = col + m[0].length, wide = gap > 4;
  return { col, kind: m[1] || m[3], num: m[2] === undefined ? null : Number(m[2]), contentCol: own + (wide ? 1 : gap),
    content: wide ? " ".repeat(gap - 1) + rest.slice(i) : rest.slice(i) };
}
/* May this marker start a list right under a line of text? A wrapped sentence whose next line begins with "2024." stays a sentence. */
const interrupts = (m, before) => m.num === null || m.num === 1 || before.trimEnd().endsWith(":");

/* ---------------------------------------------------------------- inside a line */
function escaped(s, i) {
  let n = 0;
  while (s[i - 1 - n] === "\\") n++;
  return n % 2 === 1;
}
function codeSpans(s) {                    // [start, end, ticks] of each code span, left to right
  const runs = [], same = new Map();
  for (let i = s.indexOf("`"); i >= 0;) {
    let j = i;
    while (s[j] === "`") j++;
    let l = same.get(j - i);
    if (!l) same.set(j - i, (l = { at: [], k: 0 }));
    l.at.push(i); runs.push([i, j - i]);
    i = s.indexOf("`", j);
  }
  const out = [];
  let end = 0;
  for (const [pos, n] of runs) {
    if (pos < end || escaped(s, pos)) continue;
    const l = same.get(n);
    while (l.k < l.at.length && l.at[l.k] <= pos) l.k++;
    if (l.k < l.at.length) { end = l.at[l.k] + n; out.push([pos, end, n]); }
  }
  return out;
}
/* The only emphasis is **bold**, and only where the stars cannot be a sign: a letter or digit just inside the first mark; a letter,
   a digit or one of `: . ! ?` just inside the second (a label); the line's edge or a space before the first, and the line's edge, a
   space or sentence punctuation after the second. A single star never formats. So a sum, a glob, a wildcard or a path keeps its stars. */
const ALNUM = /[\p{L}\p{N}]/u, CLOSES = /[\p{L}\p{N}:.!?]/u, BEFORE = /^\s?$/, AFTER = /^[\s.,;:!?]?$/;     // empty is the line's edge
function bolds(s, spans) {                 // [open, close] of each bold
  const out = [];
  let from = -1, k = 0;
  for (const m of s.matchAll(/\*+/g)) {
    const i = m.index;
    while (k < spans.length && spans[k][1] <= i) k++;
    if (m[0].length !== 2 || (k < spans.length && spans[k][0] <= i)) continue;     // inside a code span the code span wins
    if (from >= 0 && CLOSES.test(s.charAt(i - 1)) && AFTER.test(s.charAt(i + 2))) {
      out.push([from, i]);
      from = -1;
    } else if (BEFORE.test(s.charAt(i - 1)) && ALNUM.test(s.charAt(i + 2))) from = i;
  }
  return out;
}
function inline(parent, s) {
  const spans = codeSpans(s), marks = spans.map(([a, b, n]) => [a, b - a, "code", n]);
  for (const [a, b] of bolds(s, spans)) marks.push([a, 2, "open"], [b, 2, "close"]);
  marks.sort((a, b) => a[0] - b[0]);
  let to = parent, at = 0;
  for (const [pos, len, what, ticks] of marks) {
    if (pos > at) to.append(s.slice(at, pos));
    if (what === "code") {
      const code = s.slice(pos + ticks, pos + len - ticks);
      to.append(el("code", code.length <= 16 ? "md-short" : null, code));      // a short one is kept whole in a table
    }
    else if (what === "open") parent.append(to = el("strong"));
    else to = parent;
    at = pos + len;
  }
  if (at < s.length) parent.append(s.slice(at));
}
const filled = (tag, text) => { const e = el(tag); inline(e, text); return e; };

/* ---------------------------------------------------------------- tables */
function cellsOf(line) {                   // the cells of a pipe row, and whether any pipe split it; a `|` in code or written `\|` is cell text
  const s = line.trim(), spans = codeSpans(s), cells = [];
  let from = 0, k = 0;
  for (let i = 0; i < s.length; i++) {
    if (k < spans.length && i === spans[k][0]) { i = spans[k][1] - 1; k++; } else if (s[i] === "\\") i++;
    else if (s[i] === "|") { cells.push(s.slice(from, i)); from = i + 1; }
  }
  cells.push(s.slice(from));
  const split = cells.length > 1;
  if (split && cells[0] === "") cells.shift();
  if (cells.length > 1 && cells[cells.length - 1] === "") cells.pop();
  return { cells: cells.map((c) => c.trim()), split };
}
function tableAt(lines, i) {               // the header cells when a table starts at line `i`, else null
  const head = lines[i], rule = lines[i + 1];
  if (rule === undefined || !head.includes("|") || !rule.includes("|") || indentOf(head)[0] > 3 || indentOf(rule)[0] > 3) return null;
  const r = cellsOf(rule);
  if (!r.split || !r.cells.every((c) => /^:?-+:?$/.test(c))) return null;
  const h = cellsOf(head);
  return h.split && h.cells.length === r.cells.length ? h.cells : null;
}
function table(parent, lines, i, head) {   // -> the line after the table
  const rows = [];
  let j = i + 2;
  for (; j < lines.length; j++) {
    const l = lines[j];
    if (!TEXT.test(l) || !l.includes("|") || fenceAt(l) || headingAt(l) || quoted(l) !== null || markerAt(l)) break;
    const row = cellsOf(l);
    if (!row.split) break;
    rows.push(row.cells);
  }
  const ran = (r) => r.length < head.length && r.some((c) => codeSpans(c).some(([a, b]) => c.slice(a, b).includes("|")));     // stray backticks in two cells ran over a `|`
  if (head.length > 16 || head.length * rows.length > 20000 || rows.some(ran)) {     // too large to draw cell by cell, or cells run into one: as written
    parent.append(el("pre", "md-raw", lines.slice(i, j).join("\n")));
    return j;
  }
  if (rows.some((r) => r.length > head.length)) {      // a cell with no column would be lost: the whole table as written
    parent.append(el("pre", "md-raw", lines.slice(i, j).join("\n")));
    return j;
  }
  const t = el("table"), thead = el("thead"), tbody = el("tbody"), top = el("tr");
  for (const c of head) top.append(filled("th", c));
  thead.append(top);
  for (const r of rows) {
    const tr = el("tr");
    for (let n = 0; n < head.length; n++) tr.append(filled("td", r[n] ?? ""));
    tbody.append(tr);
  }
  t.append(thead, tbody); parent.append(t);
  cellsOf(lines[i + 1]).cells.forEach((c, n) => { if (/^-+:$/.test(c)) for (const row of t.rows) row.cells[n].className = "md-right"; });
  return j;
}

/* ---------------------------------------------------------------- lists */
function list(parent, lines, i, first, depth) {        // -> the line after the list
  const box = el(first.num === null ? "ul" : "ol", BULLET[first.kind]);
  parent.append(box);
  let m = first;
  for (;;) {
    const item = [m.content], deeper = m.col + 2;
    let fence = fenceAt(m.content), wraps = !fence;
    for (i++; i < lines.length; i++) {
      const line = lines[i];
      if (fence) {                                     // every line of an open fence is the item's
        const t = strip(line, m.contentCol);
        item.push(t); wraps = false;
        if (closes(t, fence)) fence = null;
        continue;
      }
      if (!TEXT.test(line)) {
        let j = i + 1;
        while (j < lines.length && !TEXT.test(lines[j])) j++;
        if (j >= lines.length || indentOf(lines[j])[0] < deeper) break;
        for (; i < j; i++) item.push("");
        i--; wraps = false;
        continue;
      }
      const col = indentOf(line)[0];
      if (col >= deeper) {
        const t = strip(line, Math.min(col, m.contentCol));
        item.push(t); fence = fenceAt(t); wraps = !fence;
        continue;
      }
      const next = markerAt(line);                     // at the margin: the next item, another block, or a wrapped line of this item
      if (!wraps || (next && (next.kind === first.kind || interrupts(next, item[item.length - 1])))
        || fenceAt(line) || headingAt(line)?.n > 1 || isRule(line) || tableAt(lines, i)) break;
      item.push(line.trim());
    }
    const li = el("li");
    if (m.num !== null) li.value = m.num;
    box.append(li);
    blocks(li, item, depth + 1, true);
    let j = i;
    while (j < lines.length && !TEXT.test(lines[j])) j++;
    const next = j < lines.length && !isRule(lines[j]) ? markerAt(lines[j]) : null;
    if (!next || next.kind !== first.kind || next.col >= deeper) return i;
    i = j; m = next;
  }
}

/* ---------------------------------------------------------------- blocks */
function blocks(parent, lines, depth, inItem) {
  let para = [], after = "";               // after: what the line before was, when it was not text
  const flush = () => { if (para.length) { parent.append(filled("p", para.join(" "))); para = []; } };
  let i = 0;
  if (!depth && lines[0].trimEnd() === "---") {       // front matter, as written
    let j = 1;
    while (j < lines.length && lines[j].trimEnd() !== "---") j++;
    if (j < lines.length) { parent.append(el("pre", "md-front", lines.slice(0, j + 1).join("\n"))); i = j + 1; }
  }
  while (i < lines.length) {
    const line = lines[i];
    if (!TEXT.test(line)) { flush(); after = "blank"; i++; continue; }
    const [col, k] = indentOf(line);
    if (col >= 4 && !para.length) {                   // indented code, kept with its spacing
      let j = i, last = i;
      for (; j < lines.length && (!TEXT.test(lines[j]) || indentOf(lines[j])[0] >= 4); j++) if (TEXT.test(lines[j])) last = j;
      parent.append(el("pre", "md-code", lines.slice(i, last + 1).join("\n")));
      i = last + 1; after = "";
      continue;
    }
    const fence = fenceAt(line);
    if (fence) {
      flush();
      const body = [];
      for (i++; i < lines.length && !closes(lines[i], fence); i++) body.push(strip(lines[i], fence.col));
      i++;                                            // the closing fence; an unclosed one has run to the end
      if (fence.info) parent.append(el("div", "md-info", fence.info));
      parent.append(el("pre", "md-code", body.join("\n")));
      after = "";
      continue;
    }
    if (line.startsWith("<!--", k) && !line.includes("-->", k + 4)) {     // a comment over several lines, line by line as written
      flush();
      let j = i + 1;
      while (j < lines.length && !lines[j].includes("-->")) j++;       // an unclosed one runs to the end
      parent.append(el("pre", "md-raw", lines.slice(i, j + 1).join("\n")));
      i = j + 1; after = "";
      continue;
    }
    const head = !inItem && !para.length ? headingAt(line) : null;     // under a line of text a `#` may mean "number"
    if (head) { flush(); parent.append(filled("h" + head.n, head.text)); after = "heading"; i++; continue; }
    if (isRule(line)) { flush(); parent.append(el("hr")); after = ""; i++; continue; }
    const cells = tableAt(lines, i);
    if (cells) { flush(); i = table(parent, lines, i, cells); after = ""; continue; }
    if (line[k] === "|") {                                   // pipe rows that make no table, line by line as written
      let j = i + 1;
      while (j < lines.length && lines[j].trimStart().startsWith("|") && !tableAt(lines, j)) j++;
      if (j - i > 1 || !para.length) {                       // one wrapped line that begins with a `|` stays in its sentence
        flush();
        parent.append(el("pre", "md-raw", lines.slice(i, j).join("\n")));
        i = j; after = "";
        continue;
      }
    }
    const q = !para.length && after ? quoted(line) : null;            // inside a paragraph a `>` is a sign
    const m = markerAt(line), starts = m && (!para.length || interrupts(m, para[para.length - 1]));
    if ((q !== null || starts) && depth >= MAX_DEPTH) {
      flush(); parent.append(el("pre", "md-raw", lines.slice(i).join("\n")));
      return;
    }
    if (q !== null) {
      const body = [];
      for (let t = q; t !== null; t = ++i < lines.length ? quoted(lines[i]) : null) body.push(t);
      const box = el("blockquote");
      parent.append(box);
      blocks(box, body, depth + 1, inItem);
      after = "quote";
      continue;
    }
    if (starts) { flush(); i = list(parent, lines, i, m, depth); after = ""; continue; }
    const text = line.slice(k).trimEnd();
    if (/^\[[^\]]*\]:/.test(text)) { flush(); parent.append(filled("p", text)); } else para.push(text);     // a reference line stays its own line
    after = ""; i++;
  }
  flush();
}

/* `text` as a `div.md` of formatted nodes. */
export function markdown(text) {
  const root = el("div", "md");
  blocks(root, String(text ?? "").replace(/^\uFEFF/, "").split(/\r\n|\r|\n/), 0);
  return root;
}
