#!/usr/bin/env python3
"""wording.py - check new text against the writing rules (`references/writing.md`).

    python wording.py [FILE ...] [--strict] [--json] [--count]
    python wording.py --sweep HOME

With no FILE it reads the changed lines of `git diff HEAD` and the untracked files (`.md` and `.py` only), and
prints the first ten notes. A named file is read whole, and every note is printed. An order file under
`work-orders/` gets its count only. It writes nothing.

It reports a long sentence, a semicolon, a replaced step verb, a vague word, two instructions in one step and a
repo's banned synonym (`<home>/wording.md`). It skips code, quoted words, quote lines, tables, headings,
comments, front matter and resolved orders. In a `.py` file it reads the printed and raised messages only.

`--sweep HOME` lists the files an upgrade may reword, each with its flag count (`references/upgrade.md` step 4v).

Exit 0, notes or not. `--strict` exits 1 on a long sentence or a semicolon, and 2 when a named file could not be
read or no text was read at all. Where a case is doubtful it reports nothing.
"""
from __future__ import annotations

import argparse
import ast
import bisect
import json
import re
import subprocess
import sys
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1]
HOMES = (".gitos", ".pipeline", "outputs/debug", "docs/agents")   # the detection order of `SKILL.md`
STEP_LIMIT, OTHER_LIMIT, FIRST = 20, 25, 10
GATING = ("long", "semicolon")
# A keyword or a dict key with one of these names holds text that some caller prints.
MESSAGE_FIELDS = ("finding", "why", "message", "reason", "detail", "hint")
CODE, SHORT = "\x01", "\x02"      # mask characters: a code span or long quote (one word), the words of a short quote
# The bold term(s) that open a glossary entry: `**A** / **B**`.
HEADWORD = r"\*\*[^*]+\*\*(?:\s*/\s*\*\*[^*]+\*\*)*"

# Words that open an instruction. They decide which limit a sentence gets; the verb table adds its own.
STEP_VERBS = set("""add amend answer apply ask call change check close commit compare confirm copy count create cut
decide delete determine dispatch do edit ensure examine execute fetch fill find fix follow give include inspect install
invoke keep kill land launch leave list load make mark merge modify move name note obtain open pass perform pick pin
print propose pull push put read record refresh reload remove report resolve restart return run save say send set show
skip spawn split start state stop take tell terminate test treat update use utilize leverage validate verify wait
write explain infer pipe""".split())
# Of those, the ones that rarely open a sentence as a noun: any object may follow ("Run commands", "Edit files").
PLAIN_VERBS = set("""add ask confirm decide delete determine edit ensure examine execute fetch fill give include inspect
keep leave make modify obtain pick pin propose put read refresh remove resolve restart run say skip tell terminate treat
utilize leverage validate verify wait write""".split())
AUXILIARY = set("is are was were has have had of and or will can may does goes".split())
LEAD = {"then", "also", "first", "next", "now", "always", "only", "finally", "otherwise", "instead", "please", "and"}
# What may follow an imperative verb. A noun at the start of a sentence ("Report counts are ...") is followed by none.
OBJECT = set("""a an the this that these those its your their his her our my each every all any both no another some
one two three four five six it them him yourself itself what which whether how only not nothing""".split())
STARTS = OBJECT | set("""to for with in on from at into up out off down back first again exactly when where if once""".split())
# Before a second verb, one of these says that the verb is not the step's own: it belongs to a clause or to a worker.
NOT_SHARED = re.compile(r"\b(?:that|which|who|when|if|before|after|until|unless|because|so|can|could|will|would|may|"
                        r"might|should)\b", re.IGNORECASE)

VAGUE = re.compile(
    r"\b(?:as (?:needed|required|appropriate|necessary)(?! (?:by|in|under|for)\b)|if necessary|properly|if possible|"
    r"where possible|relevant|deal(?:s)? with|and so on)\b|\band/or\b|"
    r"(?<!\ba )(?<!\ban )(?<!\bthe )(?<!\bone )(?<!\bits )\bhandles?(?= (?:the|a|an|it|them|this|that|these|those|"
    r"each|any|all|every|its|their)\b)", re.IGNORECASE)

CHECKS = {
    "long": "long sentence, {n} words (a step takes %d, other text %d): split it" % (STEP_LIMIT, OTHER_LIMIT),
    "semicolon": "semicolon: write two sentences, or a list",
    "verb": 'step verb "{word}": write "{use}"',
    "vague": 'vague word "{word}": name the number, the case or the person',
    "two": "two instructions in one step: give each its own sentence",
    "synonym": 'one name for one thing: write "{term}", not "{word}"',
}


# ---------------------------------------------------------------- the word layers

def _cells(line: str) -> list:
    return [c.strip().replace("`", "").strip("*") for c in line.strip().strip("|").split("|")]


def _rows(text: str, first: str) -> list:
    """The rows of the table whose header starts with `first` and has a `do not write` column, as cell lists."""
    rows, column = [], None
    for line in text.split("\n"):
        if not line.strip().startswith("|"):
            column = None
            continue
        cells = _cells(line)
        head = [c.lower() for c in cells]
        if column is None:
            if head[0] == first and "do not write" in head:
                column = head.index("do not write")
        elif len(cells) > column and not set(cells[0]) <= set("-: "):
            rows.append((cells[0], [w.strip() for w in cells[column].split(",") if w.strip()]))
    return rows


def _read(path: Path) -> "str | None":
    try:
        data = path.read_bytes()
    except OSError:
        return None
    return None if b"\0" in data else data.decode("utf-8-sig", errors="replace").replace("\r\n", "\n")


def verb_table() -> "tuple[dict, set]":
    """-> ({replaced word: [verbs to write]}, the listed verbs). Both empty when the table is not there."""
    banned, listed = {}, set()
    for verb, words in _rows(_read(ENGINE / "references" / "writing.md") or "", "verb"):
        listed.add(verb.lower())
        for word in words:
            banned.setdefault(word.lower(), []).append(verb.lower())
    return banned, listed


def fold(term: str) -> str:
    t = " ".join(term.lower().split())
    return t[:-1] if t.endswith("s") and not t.endswith("ss") else t


def core_terms() -> set:
    """The glossary's headwords. A line that starts with a bold term opens an entry (`**A** / **B**`)."""
    terms = set()
    for line in (_read(ENGINE / "references" / "glossary.md") or "").split("\n"):
        head = re.match(HEADWORD, line)
        if head:
            terms.update(fold(t) for t in re.findall(r"\*\*([^*]+)\*\*", head.group(0)))
    return terms


def repo_words(root: Path, home: "Path | None" = None) -> "tuple[list, list]":
    """-> ([(banned word pattern, term)], the collision messages) from `<home>/wording.md`, when there is one."""
    homes = [home] if home else [root / h for h in HOMES]
    path = next((h / "wording.md" for h in homes if (h / "wording.md").is_file()), None)
    if path is None:
        return [], []
    core, words, clashes = core_terms(), [], []
    name = path.as_posix() if home else path.relative_to(root).as_posix()
    if not core:
        clashes.append(f"{name} core terms not found (references/glossary.md): collisions were not checked")

    def clash(term):
        clashes.append(f'{name} "{term}" already has a meaning in the glossary: pick another term')

    for term, banned in _rows(_read(path) or "", "term"):
        if fold(term) in core:
            clash(term)
            continue
        for word in banned:
            if fold(word) in core:
                clash(word)
            else:
                stem = r"\s+".join(map(re.escape, fold(word).split()))
                words.append((re.compile(rf"(?<![\w-]){stem}s?(?![\w-])", re.IGNORECASE), term))
    return words, clashes


# ---------------------------------------------------------------- reading a file into blocks

def markdown_blocks(text: str) -> list:
    """-> [[(line number, text), ...]]: each paragraph or list item, wrapped lines together. Code, tables,
    headings, quote lines, comments and front matter are left out. A fence marked `markdown` is text, not code:
    the order forms are written that way."""
    text = re.sub(r"(?<!`)(`+)(?!`)(?:(?!\n[ \t]*\n).)+?(?<!`)\1(?!`)|<!--.*?-->",
                  lambda m: "\n" * m.group(0).count("\n") if m.group(0).startswith("<!--") else m.group(0),
                  text, flags=re.DOTALL)
    lines = text.split("\n")
    start = 0
    if lines and lines[0].strip() == "---":
        start = next((i + 1 for i in range(1, len(lines)) if lines[i].strip() in ("---", "...")), 0)
    blocks, cur = [], []
    fence, blank, quote, code, column = "", True, False, False, 0
    fence_indent, form, matter = 0, "", ""             # `form`: the open markdown fence; `matter`: its front matter

    def flush():
        if cur:
            blocks.append(list(cur))
            cur.clear()

    for number, raw in enumerate(lines[start:], start + 1):
        line = raw.expandtabs(4)
        s = line.strip()
        indent = len(line) - len(line.lstrip())
        if fence:
            if re.fullmatch(rf"{fence[0]}{{{len(fence)},}}", s) and indent <= fence_indent + 3:
                fence = ""
            continue
        if matter:
            matter = "" if s == "---" and matter == "in" else "in"
            if not matter or s == "---":
                continue
            matter = ""
        if form and re.fullmatch(rf"{form[0]}{{{len(form)},}}", s) and indent <= 3:
            flush()
            form, blank = "", True
            continue
        if not s:
            flush()
            blank, quote = True, False
            continue
        after_blank, blank = blank, False
        opening = re.match(r"(`{3,}|~{3,})([^`]*)$", s)
        if opening:
            flush()
            if not form and opening.group(2).strip().lower() in ("markdown", "md"):
                form, blank, matter = opening.group(1), True, "open"
            else:
                fence, fence_indent = opening.group(1), indent
            continue
        if indent >= column + 4 and (code or after_blank):
            code = True
            continue
        code = False
        item = re.match(r"(?:[-*+]|\d{1,3}[.)])\s+(?:\[[ xX]\]\s+)?", s)
        if after_blank and not item and indent < column:
            column = 0
        if s.startswith(">"):
            flush()
            quote = True
            continue
        if quote and not item and not s.startswith("#"):
            continue                                   # a lazy continuation of the quote
        quote = False
        if re.fullmatch(r"=+|-{2,}", s):
            cur.clear()                                # the line above was a heading
            continue
        if re.match(r"#{1,6}(\s|$)|\||\[[^\]]+\]:\s|([*_-] ?){3,}$|:?-{3,}:?\s*\|", s):
            if re.match(r":?-{3,}", s):
                cur.clear()                            # the header row of a table without outer pipes
            flush()
            continue
        if item:
            flush()
            column = indent + len(item.group(0))
            cur.append((number, s[len(item.group(0)):]))
            continue
        if not cur and re.fullmatch(HEADWORD + r"(?:\s*\((?:[^()]|\([^()]*\))*\))*", s):
            continue                                   # a headword alone on its line is a heading
        if re.match(r"\*\*[^*]+(:\*\*|\*\*:)", s) or (cur and lines[number - 2].endswith(("  ", "\\"))):
            flush()
        cur.append((number, s))
    flush()
    return blocks


def messages(tree: ast.Module) -> list:
    """-> [(node, text)] for each string that is printed or raised: the direct argument, a message field, a
    returned or appended line of five words or more, and what a name in one of those holds in the same function.
    A wrapper call is read through."""
    found: dict = {}

    def strings(node, names, follow=True):
        if isinstance(node, ast.Constant):
            return [(node, node.value)] if isinstance(node.value, str) else []
        if isinstance(node, ast.JoinedStr):
            return [(node, "".join(str(v.value) if isinstance(v, ast.Constant) else CODE for v in node.values))]
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left, right = strings(node.left, names, follow), strings(node.right, names, follow)
            if len(left) == 1 and len(right) == 1:
                return [(node, left[0][1] + right[0][1])]
            return left + right
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
            return [(n, re.sub(r"%(?:\(\w+\))?[-#0-9.]*[sdrfix]", CODE, t))
                    for n, t in strings(node.left, names, follow)]
        if isinstance(node, ast.IfExp):
            return strings(node.body, names, follow) + strings(node.orelse, names, follow)
        if isinstance(node, (ast.List, ast.Tuple)):
            return [s for e in node.elts for s in strings(e, names, follow)]
        if isinstance(node, (ast.ListComp, ast.GeneratorExp)):
            return strings(node.elt, names, follow)
        if isinstance(node, ast.Starred):
            return strings(node.value, names, follow)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "format":
                return [(n, re.sub(r"\{[^{}]*\}", CODE, t)) for n, t in strings(node.func.value, names, follow)]
            if node.func.attr == "join" and node.args:
                return strings(node.args[0], names, follow)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            return [s for a in node.args for s in strings(a, names, follow)]
        if isinstance(node, ast.Name) and follow:
            return [s for value in names.get(node.id, []) for s in strings(value, names, False)]
        return []

    def shown(call) -> list:
        func = call.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        out = []
        if name in ("add_argument", "add_parser", "ArgumentParser", "add_subparsers", "add_argument_group"):
            out = [k.value for k in call.keywords if k.arg in ("help", "description", "epilog")]
        elif (name in ("print", "exit", "warn", "warning", "error", "err", "_err", "say", "die", "fail", "input")
              or name.endswith(("Error", "Refused", "Exception"))
              or (name == "write" and isinstance(func, ast.Attribute)
                  and ast.unparse(func.value) in ("sys.stdout", "sys.stderr"))):
            out = call.args
        return out

    def own(scope):
        """The nodes of one scope, not those of the functions inside it."""
        todo = list(ast.iter_child_nodes(scope))
        while todo:
            node = todo.pop()
            yield node
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                todo.extend(ast.iter_child_nodes(node))

    for scope in [tree] + [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        nodes, names = list(own(scope)), {}
        for node in nodes:
            if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)) and node.value is not None:
                for target in getattr(node, "targets", None) or [node.target]:
                    if isinstance(target, ast.Name):
                        names.setdefault(target.id, []).append(node.value)
            elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "append"
                  and isinstance(node.func.value, ast.Name)):
                names.setdefault(node.func.value.id, []).extend(node.args)
        for node in nodes:
            args, least = [], 3                            # fewer words: a separator or a data value, not prose
            if isinstance(node, ast.Call):
                args = list(shown(node)) + [k.value for k in node.keywords if k.arg in MESSAGE_FIELDS]
                if not args and isinstance(node.func, ast.Attribute) and node.func.attr in ("append", "extend"):
                    args, least = node.args, 5             # a line of a report, printed later
            elif isinstance(node, ast.Dict):
                args = [v for k, v in zip(node.keys, node.values)
                        if isinstance(k, ast.Constant) and k.value in MESSAGE_FIELDS]
            elif isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                args = node.exc.args
            elif isinstance(node, ast.Return) and node.value is not None:
                args, least = [node.value], 5              # a message the caller prints
            for arg in args:
                for where, text in strings(arg, names):
                    if len(re.findall(r"[A-Za-z]{2,}", text)) >= least:
                        found[(where.lineno, where.col_offset, text)] = (where, text)
    return [found[key] for key in sorted(found)]


def kind(path: Path) -> str:
    """The suffix that says how to read a file. A template `x.md.tmpl` is Markdown."""
    return Path(path.name[:-5] if path.name.lower().endswith(".tmpl") else path.name).suffix.lower()


def blocks_of(path: Path, text: str) -> "list | None":
    """-> [(lines, end)], or None for a `.py` file that does not parse. `end` is a message's last source line."""
    if kind(path) != ".py":
        return [(b, None) for b in markdown_blocks(text)]
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return None
    return [([(node.lineno, line.strip())], node.end_lineno)
            for node, message in messages(tree) for line in message.split("\n") if line.strip()]


# ---------------------------------------------------------------- sentences and checks

def mask(text: str) -> str:
    """The same length as `text`, with code spans, links and quoted words made unreadable to the checks."""
    def blank(m, ch=CODE):
        return ch * len(m.group(0))

    def quoted(m):
        span = m.group(0)
        keep = 0
        if len(span) > 2 and span[-2] in ".!?" and re.match(r"\s+[A-Z*`]", m.string[m.end():]):
            keep = 2                                   # the quote ends the sentence around it
        head = span[:len(span) - keep]
        head = CODE * len(head) if len(span) - 2 >= 12 else re.sub(r"\S", SHORT, head)
        return head + span[len(span) - keep:]

    text = re.sub(r"(?<!`)(`+)(?!`).+?(?<!`)\1(?!`)", blank, text)
    text = re.sub(r"https?://[^\s)>]+", blank, text)
    text = re.sub(r"(?<=\])\([^()\s]*(?:\([^()]*\))?[^()]*\)", lambda m: blank(m, " "), text)
    text = re.sub(r"&#?\w+;", lambda m: blank(m, SHORT), text)
    return re.sub(r'"[^"]*"|“[^”]*”|‘[^’]*’(?!\w)|(?<![\w\x01])\'(?=\S)[^\']*?(?<=\S)\'(?!\w)', quoted, text)


def sentences(masked: str):
    """-> (start, end) of each sentence in one masked block."""
    start = 0
    for m in re.finditer(r"[.!?]+[)\]\"'’”*_\x02]*(?=\s|$)", masked):
        rest = masked[m.end():].lstrip()
        word = masked[:m.start() + 1].split()[-1].lstrip("([*_").lower()
        if word in ("e.g.", "i.e.", "vs.", "cf.", "approx."):
            continue
        if (word == "etc." or m.group(0).startswith("..")) and not rest[:1].isupper():
            continue
        yield start, m.end()
        start = m.end()
    if masked[start:].strip():
        yield start, len(masked)


def words_of(sentence: str) -> list:
    return [t for t in sentence.split() if re.search(r"[A-Za-z0-9\x01\x02]", t)]


def _tokens(text: str) -> list:
    """(word, offset) pairs: a plain word lower-cased, or a mask character for a masked token."""
    return [(m.group(0).lower(), m.start()) for m in re.finditer(r"[A-Za-z][\w'’-]*|[\x01\x02]+|\d+|[,:;()]", text)]


def _is_object(word: str, among: set) -> bool:
    return word in among or word[:1] in (CODE, SHORT) or word[:1].isdigit()


def opening_verb(sentence: str, verbs: set) -> "tuple[str, int] | None":
    """-> (verb, offset) when the sentence starts with an instruction verb, after `Then`, `Never`. After `Do not`
    any word is the verb."""
    m = re.match(r"[\s*_\[(→]*", sentence)
    headword = re.match(r"\*\*[\w-]+\*\*\s*[\x01\x02(/]", sentence)          # `**Land** `x``: a term, not a verb
    if headword or sentence[m.end():m.end() + 1] in (CODE, SHORT):
        return None
    tokens = _tokens(sentence)
    i, never, do_not = 0, False, False
    while i < len(tokens):
        word = tokens[i][0]
        if word in LEAD or word == ",":
            i += 1
        elif word == "never":
            i, never = i + 1, True
        elif word in ("don't", "don’t"):
            i, do_not = i + 1, True
        elif word == "do" and i + 1 < len(tokens) and tokens[i + 1][0] == "not":
            i, do_not = i + 2, True
        else:
            break
    if i >= len(tokens) or not (do_not or tokens[i][0] in verbs):
        return None
    after, then = ([t[0] for t in tokens[i + 1:i + 3]] + ["", ""])[:2]
    object_follows = (_is_object(after, STARTS) or ((never or do_not) and after)
                      or (tokens[i][0] in PLAIN_VERBS and after[:1].isalpha()
                          and after not in AUXILIARY and then not in AUXILIARY - {"and", "or", "of"}))
    return (tokens[i][0], tokens[i][1]) if do_not or object_follows else None


def second_instruction(sentence: str, verbs: set, first: "tuple[str, int] | None") -> "int | None":
    """-> the offset of a second instruction verb in a step, or None."""
    if first:
        begin = first[1] + len(first[0])
    else:
        must = re.search(r"\bmust(?: not)? ([a-z]+)\b", sentence)
        if not must or must.group(1) not in verbs:
            return None
        begin = must.end()
    aside = re.sub(r"\([^()]*\)", lambda m: " " * len(m.group(0)), sentence[begin:])     # same length
    for m in re.finditer(r"(?:,\s+(?:and\s+)?(?:then\s+)?|\s+and\s+(?:then\s+)?|\s+then\s+|\s*→\s*|;\s+(?:then\s+)?)"
                         r"(never\s+|do not\s+)?([A-Za-z-]+)(?=\s+(\S+))", aside):
        verb, after = m.group(2).lower(), m.group(3).strip(",.:;()").lower()
        plain_then = re.search(r"then\s+$", m.group(0)[:m.start(2) - m.start()])
        forbids = (m.group(1) or "").startswith("do") and verb != "not"      # `do not` + any verb
        if forbids or (verb in verbs and (_is_object(after, OBJECT) or (plain_then and after))):
            between = aside[:m.start()]
            infinitive = any(v in verbs for v in re.findall(r"\bto ([a-z]+)", between))
            return None if infinitive or NOT_SHARED.search(between) else begin + m.start(2)
    return None


def check(blocks: list, banned: dict, listed: set, synonyms: list, changed: "set | None") -> "tuple[list, int]":
    """-> ([(line, check, message)], the number of sentences read)."""
    notes, count, verbs = [], 0, STEP_VERBS | listed
    for lines, block_end in blocks:
        offsets, parts, at = [], [], 0
        for number, part in lines:
            offsets.append(at)
            parts.append(part)
            at += len(part) + 1
        masked = mask(" ".join(parts))

        def line_at(offset):
            return lines[bisect.bisect_right(offsets, offset) - 1][0]

        for start, end in sentences(masked):
            sentence = masked[start:end]
            words = words_of(sentence)
            if not words:
                continue
            start += len(sentence) - len(sentence.lstrip())
            sentence = sentence.strip()
            last_line = block_end or line_at(start + len(sentence) - 1)
            if changed is not None and not changed.intersection(range(line_at(start), last_line + 1)):
                continue
            count += 1

            def note(kind, offset, **values):
                notes.append((line_at(start + offset), kind, CHECKS[kind].format(**values)))

            opening = opening_verb(sentence, verbs)
            step = bool(opening) or bool(re.search(r"\bmust\b", sentence, re.IGNORECASE))
            if len(words) > (STEP_LIMIT if step else OTHER_LIMIT):
                note("long", 0, n=len(words))
            if ";" in sentence:
                note("semicolon", sentence.index(";"))
            if opening and opening[0] in banned:
                word = sentence[opening[1]:opening[1] + len(opening[0])]
                note("verb", opening[1], word=word, use='" or "'.join(banned[opening[0]]))
            for m in VAGUE.finditer(sentence):
                note("vague", m.start(), word=m.group(0))
            second = second_instruction(sentence, verbs, opening) if step else None
            if second is not None:
                note("two", second)
            for pattern, term in synonyms:
                for m in pattern.finditer(sentence):
                    note("synonym", m.start(), term=term, word=m.group(0))
    return sorted(notes), count


# ---------------------------------------------------------------- what to read

def _git(cwd: Path, *args) -> "str | None":
    try:
        cp = subprocess.run(["git", "-C", str(cwd), "-c", "core.quotepath=off", *args], capture_output=True,
                            text=True, encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return cp.stdout if cp.returncode == 0 else None


def changed_files(root: Path) -> "dict | None":
    """-> {path: changed line numbers, or None for a whole untracked file}, or None when git could not say."""
    diff = _git(root, "diff", "HEAD", "-U0", "--no-color", "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/")
    untracked = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    if diff is None or untracked is None:
        return None
    files, path, header = {}, None, False
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            path, header = None, True
        elif header and line.startswith("+++ b/"):
            path = line[6:].rstrip("\t")
        else:
            hunk = re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", line)
            if hunk:
                header = False
                first, length = int(hunk.group(1)), int(hunk.group(2) or 1)
                if path and length:
                    files.setdefault(path, set()).update(range(first, first + length))
    files.update({p: None for p in untracked.split("\0") if p})
    return {p: v for p, v in sorted(files.items()) if kind(Path(p)) in (".md", ".py")}


def read_one(path: Path, changed, banned, listed, synonyms) -> "tuple[list, int, str]":
    """-> (notes, sentences read, why it was skipped or "")."""
    resolved = path.resolve().as_posix()
    if "/work-orders/resolved/" in resolved:
        return [], 0, "a resolved order"
    if kind(path) not in ("", ".md", ".markdown", ".txt", ".py"):
        return [], 0, "not a Markdown, text or Python file"
    text = _read(path)
    if text is None:
        return [], 0, "cannot be read"
    blocks = blocks_of(path, text)
    if blocks is None:
        return [], 0, "cannot be parsed"
    notes, count = check(blocks, banned, listed, synonyms, changed)
    return notes, count, "" if count else "no changed text to read" if changed is not None else "no text to read"


# ---------------------------------------------------------------- the upgrade sweep

def rule_pages(wiki: Path) -> "set | None":
    """The standing-rules pages and every page that one of them links. None when one cannot be read."""
    pages = sorted(wiki.rglob("*.md"))
    core = {p for p in pages if p.name.lower() == "standing-rules.md"}
    named = set()
    for page in core:
        text = _read(page)
        if text is None:
            return None
        for wiki_link, link in re.findall(r"\[\[([^\]|#]+)|\]\(([^)#]+\.md)", text):
            named.add(Path(wiki_link.strip() or link.strip()).name.lower().removesuffix(".md"))
    return core | {p for p in pages if p.stem.lower() in named}


def _closed(path: Path) -> bool:
    """A landed or dropped slice is a record, like a resolved order."""
    from ledger_index import parse_front_matter
    meta = parse_front_matter(_read(path) or "")[0]
    return str(meta.get("status", "")).strip().lower() in ("landed", "dropped")


def sweep_files(home: Path) -> "tuple[list, list]":
    """-> (the files a sweep may reword, why a group was left out). The list names what is in: the open and parked
    order files with their slices that are not landed or dropped, the brain pages that are not standing rules, and `RESUME.md`. Nothing else in a repo is listed.
    A file that is reached through a link is left out too."""
    from ledger_index import _orders
    found, left = [], []

    def add(base, paths):
        found.extend(p for p in paths if p.is_file() and p.resolve() == base.resolve() / p.relative_to(base))

    add(home, [home / "RESUME.md"])
    orders = home / "work-orders"
    for _, order in _orders(orders):
        slices = sorted(order.parent.glob("slices/*.md")) if order.name == "order.md" else []
        add(orders, [order, *[s for s in slices if not _closed(s)]])
    brain = home / "brain"
    if not brain.is_dir() and home.resolve().parts[-2:] == ("outputs", "debug"):
        brain = home.parent / "brain"                  # the legacy split layout
    wiki = brain / "wiki"
    if wiki.is_dir():
        rules = rule_pages(wiki)
        if rules is None:
            left.append("brain pages left out: a standing-rules page cannot be read")
        else:
            generated = {wiki / "index.md", wiki / "log.md"}
            add(wiki, [p for p in sorted(wiki.rglob("*.md")) if p not in rules and p not in generated])
    return found, left


def sweep(home: Path, root: Path) -> int:
    """Print the files a sweep may reword, each with its count of notes. -> 2 when there is no home to read."""
    if not ((home / "INDEX.md").is_file() or (home / "work-orders").is_dir()):
        print(f"sweep: not run, no home at {home.as_posix()}")
        return 2
    banned, listed = verb_table()
    synonyms, clashes = repo_words(root, home)
    files, left = sweep_files(home)
    if not listed:
        print("wording: verb table not found (references/writing.md): step verbs were not checked")
    for line in clashes + left:
        print(line)
    total, noted, unread = 0, 0, len(left)
    for path in files:
        notes, _, skipped = read_one(path, None, banned, listed, synonyms)
        if skipped == "cannot be read":
            unread += 1
            print(f"{path.as_posix()} skipped, {skipped}")
            continue
        total, noted = total + len(notes), noted + bool(notes)
        print(f"{path.as_posix()}: {len(notes)} flags")
    if total:
        print(f"sweep: {total} flags in {noted} of {len(files)} files" + (f", {unread} not read" if unread else ""))
    elif unread:
        print(f"sweep: not complete, {unread} not read")
    else:
        print(f"sweep: nothing to reword in {len(files)} files")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="wording.py", description="Check new text against the writing rules.")
    ap.add_argument("files", nargs="*", help="files to read whole (none: the changed lines of git diff)")
    ap.add_argument("--strict", action="store_true", help="exit 1 on a long sentence or a semicolon")
    ap.add_argument("--json", action="store_true", help="print the result as JSON")
    ap.add_argument("--count", action="store_true", help="print one total per file")
    ap.add_argument("--sweep", metavar="HOME", help="list the files an upgrade may reword, with their counts")
    args = ap.parse_args(argv)
    if args.sweep and (args.files or args.strict or args.json or args.count):
        ap.error("--sweep takes a home and nothing else")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    top = _git(Path.cwd(), "rev-parse", "--show-toplevel")
    root = Path(top.strip()) if top else Path.cwd()
    if args.sweep:
        return sweep(Path(args.sweep), root)
    banned, listed = verb_table()
    synonyms, clashes = repo_words(root)
    diff = not args.files
    if diff:
        changes = changed_files(root) if top else None
        todo = [(name, root / name, lines) for name, lines in (changes or {}).items()]
    else:
        todo = [(name, Path(name), None) for name in args.files]

    results, unread = [], False
    for name, path, lines in todo:
        notes, count, skipped = read_one(path, lines, banned, listed, synonyms)
        unread = unread or (not diff and skipped in ("cannot be read", "cannot be parsed"))
        results.append((name.replace("\\", "/"), notes, count, skipped))
    total = sum(r[2] for r in results)
    found = [(name, *note) for name, notes, _, _ in results for note in notes]
    failed = any(f[2] in GATING for f in found)
    code = 0 if not args.strict else 1 if failed else 2 if unread or not total else 0

    if args.json:
        print(json.dumps({
            "verb_table": bool(listed), "sentences": total, "skipped": not total,
            "files": [{"file": n, "sentences": c, "notes": len(x), "skipped": s} for n, x, c, s in results],
            "notes": [{"file": f, "line": line, "check": kind, "message": text} for f, line, kind, text in found],
            "collisions": clashes}, indent=1))
        return code
    if not listed:
        print("wording: verb table not found (references/writing.md): step verbs were not checked")
    for clash in clashes:
        print(clash)
    out = []
    for name, notes, _, skipped in results:
        if skipped:
            out.append(f"{name} skipped, {skipped}")
        elif args.count:
            out.append(f"{name}: {len(notes)} notes")
        elif notes and "work-orders" in Path(name).resolve().parts:
            out.append(f"{name}: {len(notes)} notes (an order file: count only)")
        else:
            out += [f"{name}:{line} {text}" for line, _, text in notes]
    if diff and len(out) > FIRST:
        out[FIRST:] = [f"wording: {len(out) - FIRST} more lines not shown: name a file to see its notes"]
    for line in out:
        print(line)
    if not total:
        print(f"wording: skipped, no {'changed ' if diff else ''}text could be read")
    else:
        print(f"wording: {len(found)} notes in {total} {'changed ' if diff else ''}sentences"
              f" ({'strict' if args.strict else 'advisory'})")
    return code


if __name__ == "__main__":
    sys.exit(main())
