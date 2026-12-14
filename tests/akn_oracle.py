#!/usr/bin/env python3
"""Independent Akoma Ntoso extraction oracle for the AILANG Parse AKN parser.
# Vendored from sunholo-data/ailang-law-audit oracle/akn_oracle.py (keep in sync).


Shares no code with AILANG Parse. Python stdlib only. Run with `python3 -I`.

Both sides are reduced to the same event sequence, then compared:

    ("open", kind, eId)        a hierarchy element (article, paragraph, item, ...)
    ("heading", text)          num + heading of that element
    ("text", text, [targets])  a text container (p, listIntroduction, ...) with its link targets
    ("note", text, [targets])  an authorialNote, emitted after the block that hosts it
    ("close", kind)

Mapping rules (the spec both implementations follow; see the law-audit design doc, Phase P):
  * hierarchy elements become sections named by eId; containers like content/blockList are transparent
  * a link target is fedlex:rs-uri when present, else href (P2: in Fedlex, href can point
    to a taxonomy category while rs-uri names the act actually cited)
  * authorialNote text is removed from the host text and emitted as its own note event
  * text is whitespace-collapsed and trimmed

Usage:
    akn_oracle.py events <file.xml>                 # oracle events as JSON lines
    akn_oracle.py compare <file.xml> <parse.json>   # differential report; exit 1 on a gate failure
"""
import json
import re
import sys
import xml.etree.ElementTree as ET

AKN = "{http://docs.oasis-open.org/legaldocml/ns/akn/3.0}"
FEDLEX = "{http://fedlex.admin.ch/}"

HIERARCHY = {
    "book", "part", "title", "subtitle", "chapter", "subchapter", "section", "subsection",
    "division", "subdivision", "article", "paragraph", "subparagraph", "clause", "subclause",
    "point", "indent", "alinea", "list", "item", "level", "hcontainer", "transitional",
    "rule", "subrule", "proviso", "sublist",
}
TEXT_CONTAINERS = {
    "p", "listIntroduction", "listWrapUp", "intro", "wrapUp", "subheading", "crossHeading",
    "longTitle", "formula", "blockContainer", "block",
}
TOP_SECTIONS = {"preface", "preamble", "conclusions"}
LINE_BREAKS = {"br", "eol", "eop"}
WS = re.compile(r"[ \t\r\n]+")  # ASCII whitespace only: NBSP is content in legal citations


def local(tag):
    return tag.split("}")[-1] if isinstance(tag, str) else ""


def norm(s):
    # block edges: ASCII whitespace and NBSP are layout (Fedlex puts an NBSP after
    # every paragraph number); inside the text an NBSP is content and stays
    return WS.sub(" ", s).strip(" \t\r\n\u00a0")


def target(ref):
    return ref.get(FEDLEX + "rs-uri") or ref.get("href") or ""


def inline(el, notes, cur=""):
    """Text and link targets of an inline subtree; authorialNotes are diverted to `notes`.

    A character carries the target of its innermost enclosing <ref> (a nested ref
    shadows its parent, as one run can hold one link). A target is reported when at
    least one non-whitespace character carries it; consecutive duplicates collapse.
    """
    segs = segments(el, notes, cur)
    text = "".join(t for t, _ in segs)
    targets = []
    for t, tg in segs:
        if tg and t.strip(" \t\r\n\u00a0") and (not targets or targets[-1] != tg):
            targets.append(tg)
    return text, targets


def segments(el, notes, cur):
    out = [(el.text or "", cur)]
    for ch in el:
        t = local(ch.tag)
        if t == "authorialNote":
            notes.append(ch)
        elif t in LINE_BREAKS:
            out.append((" ", cur))
        else:
            inner = target(ch) if t == "ref" else cur
            out.extend(segments(ch, notes, inner or cur))
            if t == "p":  # a <p> nested in inline content (e.g. inside a note) ends a line
                out.append((" ", cur))
        out.append((ch.tail or "", cur))
    return out


def note_events(notes):
    out = []
    for n in notes:
        nested = []
        text, targets = inline(n, nested)
        out.append(("note", norm(text), targets))
        out.extend(note_events(nested))  # a note inside a note is still a note
    return out


def walk(el, out):
    t = local(el.tag)
    if t in HIERARCHY:
        out.append(("open", t, el.get("eId", "")))
        notes, head = [], []
        for ch in el:
            if local(ch.tag) in ("num", "heading"):
                head.append(norm(inline(ch, notes)[0]))
        heading = norm(" ".join(h for h in head if h))
        if heading:
            out.append(("heading", heading))
        out.extend(note_events(notes))
        for ch in el:
            if local(ch.tag) not in ("num", "heading"):
                walk(ch, out)
        out.append(("close", t))
    elif t == "table":
        notes, rows, targets = [], [], []
        for tr in el:
            if local(tr.tag) != "tr":
                continue
            cells = []
            for c in tr:
                if local(c.tag) in ("th", "td"):
                    text, tg = inline(c, notes)
                    cells.append(norm(text))
                    targets.extend(tg)
            rows.append(cells)
        out.append(("table", rows, collapse(targets)))
        out.extend(note_events(notes))
    elif t in TEXT_CONTAINERS:
        notes = []
        text, targets = inline(el, notes)
        if norm(text):
            out.append(("text", norm(text), targets))
        out.extend(note_events(notes))
    elif t in ("authorialNote",):
        out.extend(note_events([el]))
    elif t in ("meta",):
        return
    else:  # transparent containers: content, blockList, body, act, preface children, ...
        if el.text and norm(el.text):
            out.append(("text", norm(el.text), []))
        for ch in el:
            walk(ch, out)
            if ch.tail and norm(ch.tail):
                out.append(("text", norm(ch.tail), []))


def oracle_events(path):
    root = ET.parse(path).getroot()
    out = []
    doc = next(iter(root))  # act / bill / doc ...
    for part in doc:
        t = local(part.tag)
        if t == "meta":
            continue
        if t in TOP_SECTIONS:
            out.append(("open", t, ""))
            for ch in part:
                walk(ch, out)
            out.append(("close", t))
        else:
            walk(part, out)
    return out


# ---- Parse JSON -> the same events -------------------------------------------

def run_targets(block):
    out = []
    for r in block.get("runs", []):
        h = r.get("href")
        if h and r.get("text", "").strip(" \t\r\n\u00a0") and (not out or out[-1] != h):
            out.append(h)
    return out


def collapse(targets):
    out = []
    for t in targets:
        if not out or out[-1] != t:
            out.append(t)
    return out


def cell_text(c):
    return c if isinstance(c, str) else c.get("text", "")


def cell_targets(c):
    return [] if isinstance(c, str) else run_targets(c)


def coalesce_targets(targets):
    # Parse coalesces adjacent runs with identical formatting and href, so two
    # consecutive runs of one <ref> become one target; the oracle counts refs.
    # Compare targets as sequences with consecutive duplicates collapsed on both sides.
    out = []
    for t in targets:
        if not out or out[-1] != t:
            out.append(t)
    return out


def parse_events(blocks, out):
    for b in blocks:
        ty = b.get("type")
        if ty == "section":
            kind = b.get("kind", "")
            if kind in ("note", "footnote"):
                for nb in b.get("blocks", []):
                    out.append(("note", norm(nb.get("text", "")), run_targets(nb)))
            elif kind == "akn-meta":
                continue
            else:
                out.append(("open", kind, b.get("name", "")))
                parse_events(b.get("blocks", []), out)
                out.append(("close", kind))
        elif ty == "heading":
            out.append(("heading", norm(b.get("text", ""))))
        elif ty == "text":
            out.append(("text", norm(b.get("text", "")), run_targets(b)))
        elif ty == "table":
            all_rows = ([b["headers"]] if b.get("headers") else []) + b.get("rows", [])
            rows = [[norm(cell_text(c)) for c in r] for r in all_rows]
            targets = collapse([t for r in all_rows for c in r for t in cell_targets(c)])
            out.append(("table", rows, targets))
        else:
            out.append((ty or "?", json.dumps(b)[:80]))
    return out


def load_parse(path):
    d = json.load(open(path, encoding="utf-8"))
    d = d.get("document", d)
    return d.get("blocks", []), d.get("metadata", {})


def merge_notes(events):
    # A host block with several notes: the oracle emits one note event per
    # authorialNote; Parse emits one note section per note. Same shape; nothing to merge.
    return events


def compare(xml_path, parse_path):
    exp = oracle_events(xml_path)
    blocks, meta = load_parse(parse_path)
    got = parse_events(blocks, [])
    report = {"oracle_events": len(exp), "parse_events": len(got)}

    def ids(ev):
        return [(e[1], e[2]) for e in ev if e[0] == "open"]

    def tgts(ev):
        return [coalesce_targets(e[2]) for e in ev if e[0] in ("text", "note", "table")]

    exp_ids, got_ids = ids(exp), ids(got)
    report["sections_oracle"] = len(exp_ids)
    report["sections_parse"] = len(got_ids)
    report["eid_sequence_equal"] = exp_ids == got_ids
    report["targets_oracle"] = sum(len(t) for t in tgts(exp))
    report["targets_parse"] = sum(len(t) for t in tgts(got))
    report["target_sequence_equal"] = tgts(exp) == tgts(got)

    # Text comparison, aligned on event position (only meaningful when shapes agree).
    kinds_equal = [e[0] for e in exp] == [g[0] for g in got]
    report["event_shape_equal"] = kinds_equal
    exact = ws_only = mismatch = 0
    examples = []
    if kinds_equal:
        for e, g in zip(exp, got):
            if e[0] == "table":
                if e[1] == g[1]:
                    exact += 1
                else:
                    flat = lambda rows: "".join("".join(c) for c in rows).replace(" ", "")
                    if flat(e[1]) == flat(g[1]):
                        ws_only += 1
                    else:
                        mismatch += 1
                    if len(examples) < 10:
                        examples.append({"kind": "table", "oracle": e[1][:3], "parse": g[1][:3]})
            elif e[0] in ("text", "note", "heading"):
                if e[1] == g[1]:
                    exact += 1
                elif e[1].replace(" ", "") == g[1].replace(" ", ""):
                    ws_only += 1
                    if len(examples) < 5:
                        examples.append({"kind": "whitespace", "oracle": e[1][:160], "parse": g[1][:160]})
                else:
                    mismatch += 1
                    if len(examples) < 10:
                        examples.append({"kind": "text", "oracle": e[1][:160], "parse": g[1][:160]})
    else:
        for i, (e, g) in enumerate(zip(exp, got)):
            if e[0] != g[0] or (e[0] == "open" and e[1:] != g[1:]):
                report["first_shape_divergence"] = {"index": i, "oracle": exp[max(0, i - 2):i + 3], "parse": got[max(0, i - 2):i + 3]}
                break
        else:
            report["first_shape_divergence"] = {"index": min(len(exp), len(got)), "note": "one sequence is a prefix of the other"}
    report["text_exact"] = exact
    report["text_whitespace_only_diff"] = ws_only
    report["text_mismatch"] = mismatch
    report["examples"] = examples
    note_leaks = [g[1][:120] for g in got if g[0] in ("text", "heading") and ("Eingefügt durch" in g[1] or "Fassung gemäss" in g[1] or "Aufgehoben durch" in g[1])]
    report["note_text_in_body"] = len(note_leaks)
    report["metadata"] = meta
    gate = (report["eid_sequence_equal"] and report["target_sequence_equal"]
            and kinds_equal and mismatch == 0 and ws_only == 0 and not note_leaks)
    report["GATE"] = "PASS" if gate else "FAIL"
    return report, gate


def main(argv):
    if len(argv) >= 3 and argv[1] == "events":
        for e in oracle_events(argv[2]):
            print(json.dumps(e, ensure_ascii=False))
        return 0
    if len(argv) >= 4 and argv[1] == "compare":
        report, gate = compare(argv[2], argv[3])
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return 0 if gate else 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
