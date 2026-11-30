#!/usr/bin/env python3
"""Disclosure gate of this paper (rule of 10). Runs in two places.

1. After every render (post-render step in paper/_quarto.yml). For each rendered HTML file it
   a. applies the rule to every table: a count of 1 to 9 becomes "<10", a rate, share, mean or cost computed from it
      becomes "n<10", and a further cell becomes "withheld" where a total row, a column sum printed elsewhere in the
      paper, or two visible cells of the same line would reveal the hidden count by subtraction (suppress_html.py);
   b. reads the text and every figure label and STOPS the render (exit status 1) when a count under 10 is still
      written there: "3 patients", "n = 2", "1 of 154", "2 (0.4%)", "9 deaths / 98 stays", unless that exact phrase is
      listed in allow.json as reviewed (a proportion, a category label or a definition, not a count of people).
   A stopped render names each phrase; fix it in the code (the number register prints "fewer than 10" for a count
   under 10, figures fold or drop categories under 10), never by adding a count to allow.json.

2. In continuous integration (.github/workflows/disclosure.yml) with --tree: the tracked text files (paper source,
   code, notes), every table under outputs/ and any rendered HTML committed under paper/.

Usage: gate.py [rendered.html ...]      (no argument: the files Quarto lists in QUARTO_PROJECT_OUTPUT_FILES)
       gate.py --tree <repository root>
Requires Python 3.9+ and beautifulsoup4 (requirements.txt)."""
from __future__ import annotations

import base64
import csv
import io
import json
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True   # no __pycache__ beside the paper
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import disclosure as D  # noqa: E402
import suppress_html as S  # noqa: E402
from bs4 import BeautifulSoup  # noqa: E402

ALLOW = json.load(open(os.path.join(HERE, "allow.json"), encoding="utf-8"))

# ---------------------------------------------------------------------------------------------- text patterns
PRE = re.compile(r"(?i)\b(?:table|figure|fig\.|section|chapter|appendix|panel|box|step|exhibit|annex|part|H|RQ|A|Q|S|"
                 r"column|row|model|equation|eq\.|no\.|wave|version|edition|round|grade|stage|class|level|code|type|"
                 r"group|tier|week|day|month|year|aged?|ages?|FKL\d+\s*=|PSTV\d+\s*=)\s*$")
SKIPPOST = re.compile(r"^\s*(?:per\b|a year|each|in every|or more|or fewer|\+|-\d|to \d|and over|in (?:two|three|four|"
                      r"five|ten|\d))", re.I)
SKIPPRE = re.compile(r"(?i)(?:\bper|\bevery|\beach|at least|at most|or more|more than|fewer than|less than|up to|within|"
                     r"\bfirst|\blast|\bover|\bunder|\babove|\bbelow|minimum of|maximum of|\btop|\bany|>=|<=|[<>≥≤])\s*$")
ONE = re.compile(r"(?i)^(one|single|1)\s+(?:[\w-]+\s+){0,2}(patient|person|member|death|claim|episode|admission|stay|"
                 r"visit|case|referral|birth|woman|man|child|infant|mother|respondent|individual|household|"
                 r"participant|user|operation|procedure|surgery|discharge|contact|encounter|record|carer|caregiver|"
                 r"session|day case|smoker)\b")
W = r"(?:one|two|three|four|five|six|seven|eight|nine|single|[1-9])"
EXTRA = [re.compile(rf"(?i)(?<![\d.,%-])\b{W}\s+(?:of|among|out of)\s+(?:the\s+)?\d[\d,]*\s+\w+"),
         re.compile(r"(?i)(?<![\d.,%-])\b[1-9]\s+(?:have|has|had|were|was|died|received|underwent)\b"),
         re.compile(r"(?i)\bexactly\s+(?:one|two|three|four|five|six|seven|eight|nine|[1-9])\s+(?:claims?|patients?|"
                    r"deaths?|episodes?|cases?|admissions?|people|persons?)\b"),
         re.compile(r"(?i)\bthe\s+(?:single|one|two|three|four|five|six|seven|eight|nine)\s+[\w-]+\s+(?:claims?|patients?|"
                    r"deaths?|episodes?|cases?|admissions?)"),
         re.compile(r"(?i)\b(?:excludes?|excluded|removes?|removed)\s+(?:one|two|three|four|five|six|seven|eight|nine|[1-9])"
                    r"\s+(?:patients?|claims?|episodes?|people|persons?|members?|admissions?|deaths?)\b")]
EXTRA_SKIP = re.compile(r"(?i)\d+ of \d+ (?:provinces|districts|years|codes|questions|tables|anchors|checks|values|"
                        r"indicators|items|countries|arithmetic|automatic)|one in (?:two|three|four|five|ten)|"
                        r"\b(?:provinces?|districts?|years?|codes?|segments?|islands?|groups?|hypothes\w+|questions?|"
                        r"anchors?|tables?|figures?|steps?|levels?|chapters?|categories|editions?|checks?)\b")
LABEL = [re.compile(r"(?<![\d.,])[1-9]\s*\(\s*[\d.]+\s*%\s*\)"),
         re.compile(r"(?i)\(\s*n\s*=\s*[1-9]\s*\)|\bn\s*=\s*[1-9](?![\d.,])"),
         re.compile(r"(?i)(?<![\d.,])[1-9]\s+(?:deaths?|patients?|claims?|episodes?|stays?|cases?|people|admissions?)\b")]


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def text_hits(line: str):
    """Small counts written in one piece of text: [(match, context)]."""
    out = []
    for a, b, g in S.candidates_in(line):
        ctx = line[max(0, a - 100):b + 70]
        k = ctx.find(g)
        pre, post = ctx[:k], ctx[k + len(g):]
        if PRE.search(pre) or SKIPPOST.match(post) or SKIPPRE.search(pre):
            continue
        if ONE.match(g) and not re.search(r"(?i)(rests?|based|relies|resting) on\s*(a\s*)?$", pre[-25:]):
            continue
        out.append((g, line[max(0, a - 40):a]))
    for rx in EXTRA:
        for m in rx.finditer(line):
            g = m.group(0)
            if EXTRA_SKIP.search(g) or any(g in h[0] or h[0] in g for h in out):
                continue
            out.append((g, line[max(0, m.start() - 40):m.start()]))
    return out


def svgs_of(html: str):
    for m in re.finditer(r"data:image/svg\+xml;base64,([A-Za-z0-9+/=]+)", html):
        yield base64.b64decode(m.group(1)).decode("utf-8", "replace")
    for m in re.finditer(r"<svg\b.*?</svg>", html, re.S):
        yield m.group(0)


def scan_html(html: str) -> list[list[str]]:
    """Every small count left in the text and figure labels of a rendered page: [kind, match, context before]."""
    soup = BeautifulSoup(html, "html.parser")
    hits = []
    for s in S.text_nodes(soup):
        line = norm(str(s))
        if not line:
            continue
        for g, before in text_hits(line):
            hits.append(["text", norm(g), norm(before)[-40:]])
    for svg in svgs_of(html):
        for lab in S.svg_texts(svg):
            for rx in LABEL:
                for m in rx.finditer(lab):
                    hits.append(["figure", norm(m.group(0)), norm(lab)[:60]])
    return hits


def unreviewed(hits, allow):
    ok = {tuple(a[:3]) for a in allow}
    seen, out = set(), []
    for h in hits:
        t = tuple(h)
        if t in ok or t in seen:
            continue
        seen.add(t)
        out.append(h)
    return out


def render_mode(files: list[str]) -> int:
    bad = 0
    for f in files:
        if not f.lower().endswith((".html", ".htm")) or not os.path.isfile(f):
            continue
        html = open(f, encoding="utf-8").read()
        ints = set(int(x) for x in D.paper_integers(html))
        new, log = S.suppress_doc(html, ints)
        cells = sum(len(t["changes"]) for t in log)
        if new != html:
            open(f, "w", encoding="utf-8").write(new)
        left = unreviewed(scan_html(new), ALLOW.get("render", []))
        print(f"disclosure gate: {os.path.basename(f)}: {cells} table cells suppressed, {len(left)} small counts left in "
              f"text or figure labels")
        for k, g, ctx in left:
            print(f"  {k}: '{g}'   ...{ctx}")
        bad += len(left)
    if bad:
        print("disclosure gate: the render is STOPPED. Write each count above as 'fewer than 10' in the code (or fold the "
              "category), then render again.", file=sys.stderr)
        return 1
    return 0


TEXT_EXT = re.compile(r"\.(R|r|qmd|py|md|csv|sql|Rmd|yml|yaml|txt|cff)$")


def tracked(root: str) -> list[str]:
    try:
        r = subprocess.run(["git", "-C", root, "ls-files"], capture_output=True, text=True, check=True)
        return [x for x in r.stdout.split("\n") if x]
    except (OSError, subprocess.CalledProcessError):
        return [os.path.relpath(os.path.join(dp, f), root) for dp, dn, fn in os.walk(root) for f in fn
                if ".git" not in dp.split(os.sep)]


OUTPUTS_ALLOW = re.compile(r"^outputs/(?:[^/]+/)*README(?:\.md|\.txt)?$")


def tree_mode(root: str) -> int:
    """Every tracked file, deny by default under outputs/ (security review of 29 Nov 2026):
    a. text files: the same text rule as a rendered page (text_hits, with the EXTRA patterns), line by line;
    b. outputs/: only .csv tables (and a README) may be there; each table passes check_table, and all of them together
       pass check_repo against every integer the paper prints (a count that lies within 9 of a number printed elsewhere
       would let a small cell be recovered by subtraction);
    c. a rendered page committed under paper/: the render-mode scan."""
    allow = {(a[0], a[1]) for a in ALLOW.get("tree", [])}
    fails = []
    files = tracked(root)
    tables, paper_ints = {}, set()
    for f in files:
        p = os.path.join(root, f)
        if os.path.islink(p) or not os.path.isfile(p):
            if f.startswith("outputs/"):
                fails.append(f"outputs {f}: not a regular file")
            continue
        if f.startswith("paper/disclosure/"):
            continue
        if f.startswith("outputs/"):
            if f.endswith(".csv"):
                tables[f] = open(p, encoding="utf-8", errors="replace").read()
            elif not OUTPUTS_ALLOW.match(f):
                fails.append(f"outputs {f}: only .csv tables may be published under outputs/")
                continue
        if TEXT_EXT.search(f) and not f.endswith(".bib"):
            body = open(p, encoding="utf-8", errors="replace").read()
            if f.startswith("paper/"):
                paper_ints.update(D.paper_integers(body))
            if f.endswith(".csv") and f.startswith("outputs/"):
                continue            # tables are judged as tables below, not as prose
            for i, line in enumerate(body.split("\n"), 1):
                for g, _before in text_hits(line):
                    if (f, g) not in allow:
                        fails.append(f"text {f}:{i} '{g}'")
        if f.startswith("paper/") and f.endswith((".html", ".htm")):
            html = open(p, encoding="utf-8").read()
            paper_ints.update(D.paper_integers(html))
            left = unreviewed(scan_html(html), ALLOW.get("render", []))
            fails += [f"rendered {f}: {k} '{g}'" for k, g, _ in left]
    for f, r in D.check_repo(tables, sorted(paper_ints)).items():
        if not r.get("ok"):
            fails.append(f"table {f}: {'; '.join(map(str, r.get('reasons', [])))[:200]}")
    for x in fails:
        print(x)
    print(f"disclosure gate (tree): {len(files)} files, {len(tables)} tables, {len(fails)} findings")
    return 1 if fails else 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--tree"]:
        sys.exit(tree_mode(a[1] if len(a) > 1 else "."))
    files = a or [x for x in os.environ.get("QUARTO_PROJECT_OUTPUT_FILES", "").split("\n") if x]
    if not files:
        print("disclosure gate: no rendered file given", file=sys.stderr)
        sys.exit(1)
    sys.exit(render_mode(files))
