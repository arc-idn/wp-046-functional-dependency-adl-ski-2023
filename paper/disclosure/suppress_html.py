"""Small-cell suppression of a rendered working paper edition (HTML), for the version 1 PDF.

Tables: a count cell (column or row named for people, claims, episodes, deaths ... and not a rate, share, mean,
cost or weighted estimate) holding 1 to 9 becomes "<10"; the rate, mean, cost, share and weighted cells of the same
row (or of the same column for tables whose rows name the count) become "n<10"; where the hidden value could be
recovered (a total row, the sum of the column printed elsewhere in the paper, or two visible cells that differ by
it) a further cell is withheld ("withheld"), repeated until nothing recovers it. Text and figure labels are changed
only through a reviewed list of exact phrases (text_fixes.json), never by an unreviewed rule.
"""
from __future__ import annotations

import base64
import re
import urllib.parse

from bs4 import BeautifulSoup, NavigableString, Tag

NOUN = (r"patients?|people|persons?|members?|deaths?|died|claims?|episodes?|admissions?|stays?|visits?|cases?|"
        r"referrals?|births?|deliveries|women|men|girls|boys|children|child|infants?|babies|neonates?|newborns?|"
        r"mothers?|respondents?|individuals?|households?|participants?|users?|operations?|procedures?|"
        r"surger(?:y|ies)|discharges?|contacts?|encounters?|events?|records?|readmissions?|decedents?|"
        r"amputations?|transplants?|transfusions?|elderly|adults?|pregnancies|day cases?|dialysis sessions?|"
        r"sessions?|caesareans?|cohort|sample|pasien|peserta|klaim|kematian|perforations?|"
        r"infections?|fractures?|injuries|amputees|consultations?|operated|added|raw|FKP02|link present")
COUNTH = re.compile(rf"(?i)\b(?:{NOUN})\b|^\s*n\s*$|^\s*n\b|\bn\s*\(|\(n\)|\bcount\b|\bnumber\b|\bfrequency\b|"
                    r"\bdied\b|\bcases\b|\bjumlah\b")
NPCT = re.compile(r"(?i)\bn\s*\(\s*%\s*\)")
DERIVED = re.compile(r"(?i)%|\bper\b|\bshares?\b|\brates?\b|\bratios?\b|\bmeans?\b|\bmedians?\b|\baverages?\b|\bavg\b|"
                     r"\bcosts?\b|\bIDR\b|\bRp\b|\brupiah|\bamounts?\b|\bspend|\bexpenditure|\bbillion|\bmillion|"
                     r"\bthousand|\bdays?\b(?![-\u2011])|length of stay|\bLOS\b|\bage\b|\bindex\b|\bscores?\b|\bodds\b|"
                     r"\bhazard|\bOR\b|\bHR\b|\bRR\b|\bIRR\b|\bCI\b|\bintervals?\b|\bfatality|\bCFR\b|"
                     r"\bproportions?\b|\bpercent|\bprevalen|\bincidence|\bgrowth\b|\bchanges?\b|\bdifferences?\b|"
                     r"p-value|\bSD\b|\bSE\b|\bIQR\b|\bQ[13]\b|\bquartile|\bpercentile|\bP\d{2}\b|\bmin(?:imum)?\b|"
                     r"\bmax(?:imum)?\b|\bestimates?\b|\bcoefficients?\b|\bbeta\b|\blower\b|\bupper\b|\btariffs?\b|"
                     r"\bprices?\b|\bconcentration|\bgini\b|\belasticit|\bcontribution|\bpp\b|\btimes\b|\bfold\b|"
                     r"\bweights?\b|\bprobabilit|\brisks?\b|\bAUC\b|\bkappa\b|\bstatistic|\bchi\b|\beffects?\b|"
                     r"\bstay\b|\bduration|\blags?\b|\bmonths?\b|\byears? of\b|\bper cent\b|\bmultiple\b|\brelative\b")
ROW_DERIVED = re.compile(r"(?i)%|\bper\b|\bshares?\b|\brates?\b|\bratios?\b|\bmeans?\b|\bmedians?\b|\baverages?\b|"
                         r"\bcosts?\b|\bamounts?\b|\bspending|\bexpenditure|\bdays\b|length of stay|\bpercent|per cent|"
                         r"\bproportions?\b|\bfatality|\bCFR\b|\bIQR\b|\bQ[13]\b|\bSD\b|\bCI\b|\binterval|\bIDR\b|\bRp\b|"
                         r"\bbillion|\bmillion|\bodds\b|\bhazard|\bpercentile|\bquartile|\bminimum|\bmaximum|\bindex\b|\brelative\b")
NONPERSON = re.compile(r"(?i)^\s*(?:N\s+|number of\s+|count of\s+)?(?:codes?\b|ICD|provinces?\b|districts?\b|regenc|df\b|"
                       r"degrees|quarters?\b|cells?\b|values?\b(?! *\()|checks?\b|anchors?\b|items?\b|variables?\b|"
                       r"years?\b|hospitals\b|facilities\b|packages?\b|models?\b|tables?\b|sheets?\b|observed\b|"
                       r"expected\b|equal\b|status\b|results?\b|categories\b|levels?\b|questions?\b|indicators?\b|"
                       r"countries\b|spellings?\b|rows?\b|ranks?\b|groups\b|steps?\b|editions?\b|weeks?\b|months?\b|days?\b)")
REVEAL = re.compile(r"(?i)%|\bper\s*(?:100|1,?000|10,?000|100,?000|million|mille)|\bshare|\brate|proportion|fatality|\bCFR\b|"
                    r"prevalen|incidence|weighted|national|projection|projected|\bwt\b|scaled|cumulative")
AGGREGATE = re.compile(r"(?i)\btotal|\ball\b|overall|\beither\b|\bany\b|\bboth\b|combined|subtotal|\bsum\b|altogether")
WEIGHTED = re.compile(r"(?i)weighted|national|projection|projected|\(w\)|\bwt\b|scaled|estimated number")
YEAR = re.compile(r"^\s*(?:19|20)\d{2}\s*$")
INT = re.compile(r"^\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.0+)?(?![\d.,]\d)(?:\s*(?:\([^)]*\)|\[[^\]]*\]))?\s*$")
NUM = re.compile(r"^\s*[-+−]?\s*(?:Rp\s*|IDR\s*)?\d[\d,]*(?:\.\d+)?\s*(?:%|[kKmM]|bn|million|billion)?\s*"
                 r"(?:\([^)]*\)|\[[^\]]*\])?\s*$")
TOTAL = re.compile(r"(?i)^\s*(total|all\b|overall|indonesia\b|national|nasional|semua|jumlah|sum\b|grand total|"
                   r"all patients|all members|all episodes|all claims|seluruh|cohort total)")

MARK_PRIMARY, MARK_DERIVED, MARK_COMP = "<10", "n<10", "withheld"
CAPTION_NOTE = (" Counts under 10 are shown as <10, values computed from them as n<10, and further cells that would "
                "reveal a hidden count by subtraction as withheld.")


def ctext(c: Tag) -> str:
    return re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip()


def leading_int(s: str):
    m = INT.match(s)
    if not m:
        return None
    return int(m.group(1).replace(",", ""))


def grid(table: Tag):
    """Header text per column and body rows as lists of cells (colspans expanded to the same cell)."""
    thead = table.find("thead")
    head_rows = thead.find_all("tr") if thead else []
    body_rows = []
    for tr in table.find_all("tr"):
        if tr.find_parent("table") is not table:
            continue
        if thead and tr.find_parent("thead") is thead:
            continue
        body_rows.append(tr)
    if not head_rows and body_rows and body_rows[0].find_all("th") and not body_rows[0].find_all("td"):
        head_rows, body_rows = [body_rows[0]], body_rows[1:]
    width = 0
    rows = []
    for tr in body_rows:
        cells = []
        for c in tr.find_all(["td", "th"], recursive=False):
            span = int(c.get("colspan", 1) or 1) if str(c.get("colspan", "1")).isdigit() else 1
            cells += [c] * span
        rows.append(cells)
        width = max(width, len(cells))
    heads = [""] * width
    for tr in head_rows:
        k = 0
        for c in tr.find_all(["td", "th"], recursive=False):
            span = int(c.get("colspan", 1) or 1) if str(c.get("colspan", "1")).isdigit() else 1
            for _ in range(span):
                if k < width:
                    heads[k] = (heads[k] + " " + ctext(c)).strip()
                k += 1
    return heads, rows


def kind_of(label: str, row: bool = False) -> str:
    if not label:
        return "none"
    if NPCT.search(label):
        return "count"
    if WEIGHTED.search(label):
        return "weighted"
    if (ROW_DERIVED if row else DERIVED).search(label):
        return "derived"
    if NONPERSON.search(label):
        return "nonperson"
    if COUNTH.search(label):
        return "count"
    return "none"


def suppress_table(table: Tag, doc_ints: set) -> list[dict]:
    heads, rows = grid(table)
    if not rows:
        return []
    width = len(heads)
    rows = [r for r in rows if len(r) == width and len(set(map(id, r))) > 1]
    if not rows:
        return []
    hk = [kind_of(h) for h in heads]
    nlab = 1
    for j in range(1, width - 1):
        col = [ctext(r[j]) for r in rows]
        texty = sum(1 for x in col if x and not NUM.match(x) and leading_int(x) is None)
        if texty * 2 > len(col) and kind_of(heads[j]) == "none":
            nlab = j + 1
        else:
            break
    labels = [" ".join(ctext(r[k]) for k in range(nlab)) for r in rows]
    rk = [kind_of(l, row=True) for l in labels]
    year_rows = sum(bool(YEAR.match(l)) for l in labels) >= max(2, len(labels) // 2)
    year_cols = sum(bool(YEAR.match(h.split()[-1] if h.split() else "")) for h in heads) >= 2

    def cell_kind(i, j):
        if j < nlab:
            return "label"
        if hk[j] == "nonperson" or rk[i] == "nonperson":
            return "none"
        if rk[i] in ("derived", "weighted"):
            return rk[i]
        if hk[j] in ("derived", "weighted"):
            return hk[j]
        if hk[j] == "count":
            return "count"
        if rk[i] == "count":
            return "count_row"
        return "none"

    val = {}
    kinds = {}
    for i, r in enumerate(rows):
        for j in range(nlab, width):
            k = cell_kind(i, j)
            kinds[i, j] = k
            t = ctext(r[j])
            val[i, j] = leading_int(t) if k in ("count", "count_row") else None
    hidden = {}   # (i,j) -> mark

    def hide(i, j, mark):
        if (i, j) not in hidden and ctext(rows[i][j]) and ctext(rows[i][j]) not in ("-", "–", "NA", "..", ""):
            hidden[i, j] = mark

    primary = [(i, j) for (i, j), v in val.items() if v is not None and 1 <= v <= 9]
    if not primary:
        return []
    for i, j in primary:
        hide(i, j, MARK_PRIMARY)

    def derived_of(i, j, mark):
        if kinds[i, j] == "count":            # columns name the count: derived cells sit in the same row
            for jj in range(nlab, width):
                if kinds[i, jj] in ("derived", "weighted") and NUM.match(ctext(rows[i][jj]) or "x") and (
                        mark != MARK_COMP or kinds[i, jj] == "weighted" or REVEAL.search(heads[jj])):
                    hide(i, jj, mark)
        else:                                  # rows name the count: derived cells sit in the same column
            for ii in range(len(rows)):
                if kinds[ii, j] in ("derived", "weighted") and NUM.match(ctext(rows[ii][j]) or "x") and (
                        mark != MARK_COMP or kinds[ii, j] == "weighted" or REVEAL.search(labels[ii])):
                    hide(ii, j, mark)

    for i, j in primary:
        derived_of(i, j, MARK_DERIVED)

    # complementary suppression, per line (a count column, or a count row)
    def lines():
        out = []
        for j in range(nlab, width):
            cells = [(i, j) for i in range(len(rows)) if kinds[i, j] == "count" and val[i, j] is not None]
            if cells:
                out.append(cells)
        for i in range(len(rows)):
            cells = [(i, j) for j in range(nlab, width) if kinds[i, j] == "count_row" and val[i, j] is not None]
            if cells:
                out.append(cells)
        return out

    def is_total(i, j, line):
        lab = labels[i] if kinds[i, j] == "count" else heads[j]
        return bool(TOTAL.match(lab or ""))

    for _ in range(6):
        changed = False
        for line in lines():
            hid = [c for c in line if c in hidden]
            if not hid:
                continue
            vis = [c for c in line if c not in hidden and not is_total(*c, line)]
            tots = [c for c in line if c not in hidden and is_total(*c, line)]
            hv = sum(val[c] for c in hid)
            visv = [val[c] for c in vis]
            need = False
            # a visible total or a number printed in the paper equals the sum of the line
            s_all = sum(visv) + hv
            if len(hid) == 1 and (any(val[t] == s_all for t in tots) or (s_all >= 10 and s_all in doc_ints and len(vis) >= 1)):
                need = True
            # a single hidden value equals the difference of two visible cells of the line (or total minus a cell)
            def lab(c):
                return labels[c[0]] if kinds[c] == "count" else heads[c[1]]
            aggs = [c for c in vis + tots if AGGREGATE.search(lab(c) or "")]
            if len(hid) == 1:
                v = val[hid[0]]
                pool = {val[c] for c in vis + tots if c not in aggs and val[c] > 0}
                if any((val[a] - v) in pool for a in aggs):
                    need = True
            if need:
                cand = sorted((c for c in vis if val[c] >= 10), key=lambda c: val[c])
                pick = None
                if len(hid) == 1:
                    v = val[hid[0]]
                    for a in aggs:
                        if a in tots:
                            continue
                        if any(val[c] == val[a] - v for c in vis + tots if c not in aggs):
                            pick = a
                            break
                if pick is None and cand:
                    pick = cand[0]
                if pick is not None and pick not in hidden:
                    hide(*pick, MARK_COMP)
                    derived_of(*pick, MARK_COMP)
                    changed = True
        if not changed:
            break
    changes = []
    for (i, j), mark in hidden.items():
        c = rows[i][j]
        changes.append({"row": labels[i][:60], "col": heads[j][:60], "was": ctext(c)[:40], "now": mark,
                        "row_full": labels[i], "kind": kinds[i, j], "tag": c})
    return changes


def caption_of(table: Tag):
    fig = table.find_parent(["figure"])
    if fig is not None:
        fc = fig.find("figcaption")
        if fc is not None:
            return fc
    cap = table.find("caption")
    if cap is not None:
        return cap
    div = table.find_parent("div", id=re.compile(r"^tbl-"))
    if div is not None:
        fc = div.find(["figcaption", "caption"])
        if fc is not None:
            return fc
    return None


def norm_label(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def propagate(tables, hidden_vals, done) -> list[dict]:
    """A rate, share, mean or weighted value hidden in one table is hidden too where another table prints the same
    value on a row of the same label (a companion table of a figure repeats the case fatality, for example)."""
    out = []
    for k, t in tables:
        heads, rows = grid(t)
        for r in rows:
            if not r:
                continue
            lab = norm_label(ctext(r[0]))
            for c in r[1:]:
                v = ctext(c)
                if (lab, v) in hidden_vals and id(c) not in done:
                    out.append({"table": k, "row": lab[:60], "was": v, "now": MARK_DERIVED, "tag": c})
                    done.add(id(c))
    return out


def _line_starts(html: str) -> list[int]:
    starts, pos = [0], 0
    for line in html.splitlines(keepends=True):
        pos += len(line)
        starts.append(pos)
    return starts


def _inner_span(html: str, starts, tag) -> tuple[int, int]:
    """(start, end) of the inner HTML of an element in the source (no nesting of the same tag inside it)."""
    a = starts[tag.sourceline - 1] + tag.sourcepos
    if not html.startswith("<" + tag.name, a) and not html[a:a + 20].lower().startswith("<" + tag.name):
        raise ValueError(f"source position of <{tag.name}> does not match")
    gt = html.index(">", a) + 1
    close = re.compile(rf"</{tag.name}\s*>", re.I)
    m = close.search(html, gt)
    nested = re.compile(rf"<{tag.name}[\s>]", re.I).search(html, gt, m.start())
    if nested:
        raise ValueError(f"nested <{tag.name}> inside a cell")
    return gt, m.start()


def suppress_doc(html: str, doc_ints: set) -> tuple[str, list[dict]]:
    """Returns the HTML with the table edits spliced into the ORIGINAL source (nothing else re-serialised) and a log."""
    soup = BeautifulSoup(html, "html.parser")
    log = []
    tables = list(enumerate(soup.find_all("table")))
    hidden_vals = set()
    edits = []          # (start, end, text)
    done = set()
    starts = _line_starts(html)
    for k, t in tables:
        ch = suppress_table(t, doc_ints)
        if ch:
            cap = caption_of(t)
            capt = ctext(cap)[:120] if cap is not None else ""
            if cap is not None and "Counts under 10" not in cap.get_text():
                a, b = _inner_span(html, starts, cap)
                end = ctext(cap)[-1:] if ctext(cap) else "."
                edits.append((b, b, ("" if end in ".!?" else ".") + CAPTION_NOTE))
            for c in ch:
                generic = norm_label(c["row_full"]) in ("other", "others", "lainnya", "missing", "unknown", "total",
                                                         "severe", "mild", "moderate", "none", "all")
                sig = re.sub(r"[^1-9]", "", c["was"])
                if (c["now"] == MARK_DERIVED and c["kind"] in ("derived", "weighted") and len(sig) >= 1
                        and not generic):
                    hidden_vals.add((norm_label(c["row_full"]), c["was"]))
                    hidden_vals.add((norm_label(c["row_full"].split("  ")[-1]), c["was"]))
                a, b = _inner_span(html, starts, c["tag"])
                edits.append((a, b, c["now"].replace("<", "&lt;")))
                done.add(id(c["tag"]))
            log.append({"table": k, "caption": capt, "changes": [{x: c[x] for x in ("row", "col", "was", "now")} for c in ch]})
    prop = propagate(tables, hidden_vals, done)
    for c in prop:
        a, b = _inner_span(html, starts, c.pop("tag"))
        edits.append((a, b, MARK_DERIVED.replace("<", "&lt;")))
    if prop:
        log.append({"table": "propagated", "caption": "", "changes": prop})
    edits = sorted(set(edits), key=lambda e: (e[0], e[1]))
    for x, y in zip(edits, edits[1:]):
        if y[0] < x[1]:
            raise ValueError("overlapping edits")
    out = html
    for a, b, txt in reversed(edits):
        out = out[:a] + txt + out[b:]
    return out, log


# ---------------------------------------------------------------- text and figure labels (reviewed list only)
TNOUN = (r"patients?|people|persons?|members?|deaths?|died|claims?|episodes?|admissions?|stays?|visits?|cases?|"
         r"referrals?|births?|deliveries|women|men|girls|boys|children|child|infants?|babies|neonates?|newborns?|"
         r"mothers?|respondents?|individuals?|households?|participants?|users?|operations?|procedures?|"
         r"surger(?:y|ies)|discharges?|contacts?|encounters?|readmissions?|decedents?|amputations?|transplants?|"
         r"transfusions?|elderly|adults?|pregnancies|day cases?|records?|perforations?|carers?|caregivers?|"
         r"dependants?|older people|smokers?|sessions?")
WORDN = r"one|two|three|four|five|six|seven|eight|nine|single"
MID = (r"(?:(?!(?:in|of|with|from|and|or|to|for|per|at|by|on|the|a|an|among|than|is|are|was|were|when|that|which|"
       r"who|one|two|three|four|five|six|seven|eight|nine|years?|months?|days?|weeks?|times|more|fewer|less|out)\b)"
       r"[A-Za-z][\w\-]*\s+){0,2}")
NOT_AFTER = (r"(?!\s*(?:-|definitions?|mix|fatality|types?|groups?|codes?|levels?|files?|series|counts?|numbers?|rates?|"
             r"shares?|ids?|weights?|data\b|tables?|sets?|status|selection|settings?|class(?:es)?|universe|base|"
             r"level|load|volume|definition|in\s+(?:two|three|four|five|six|seven|eight|nine|ten|\d)))")
TEXT_PATTERNS = [
    re.compile(rf"(?<![\d.,\-/=<>])([1-9])(?![\d.,%:/\-]\d|\d|%)\s+{MID}(?:{TNOUN})\b{NOT_AFTER}", re.I),
    re.compile(rf"\b({WORDN})\s+{MID}(?:{TNOUN})\b{NOT_AFTER}", re.I),
    re.compile(r"\b[nN]\s*[=:]\s*[1-9](?![\d.,])"),
    re.compile(r"\b(?:rests?|based|resting|relies|relying)\s+on\s+(?:only\s+|just\s+)?(?:a\s+single|one|two|three|four|five|six|seven|eight|nine|[1-9])\b", re.I),
]
SKIP = re.compile(r"(?i)\b(?:per|every|each|at least|no more than|any|only one of|one of the|one in|a year|per year)\b")


def text_nodes(soup):
    for s in soup.find_all(string=True):
        if s.parent is None or s.parent.name in ("script", "style", "code", "pre", "title", "head", "meta"):
            continue
        if s.find_parent(["script", "style", "code", "pre"]) is not None:
            continue
        yield s


def candidates_in(text: str):
    out = []
    for rx in TEXT_PATTERNS:
        for m in rx.finditer(text):
            out.append((m.start(), m.end(), m.group(0)))
    out.sort()
    merged = []
    for a, b, g in out:
        if merged and a < merged[-1][1]:
            pa, pb, pg = merged[-1]
            merged[-1] = (pa, max(pb, b), text[pa:max(pb, b)])
        else:
            merged.append((a, b, g))
    return merged


def svg_texts(svg: str):
    """Visible label strings of an SVG (each <text>, with its tspans joined)."""
    sp = BeautifulSoup(svg, "xml")
    for t in sp.find_all("text"):
        yield re.sub(r"\s+", " ", t.get_text(" ", strip=True))
