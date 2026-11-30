#!/usr/bin/env python3
"""Round 3 suppression of this paper (third independent disclosure review, 29 November 2026). Runs after every render
(post-render step in paper/_quarto.yml), BEFORE disclosure/gate.py.

The published edition carries edits that the paper source does not make by itself: cells withheld so that a small cell
cannot be recovered by subtraction, groups merged, sentences reworded, figure bars and labels removed or moved. They are
stored in round3_patch.json as edits of the rendered page: the published text before and after each edit and the
published replacement. The text that an edit replaces is never stored, so the patch itself discloses nothing.

The step fails closed. If an edit cannot be placed exactly (the rerun's page no longer matches the page the suppression
was written for), the render stops, the rendered page is renamed <name>.NOT-FOR-PUBLICATION.html, and nothing from the
render may be published until the page has been compared with the published version and the suppression updated.

Usage: apply_round3.py [rendered.html ...]   (no argument: the files Quarto lists in QUARTO_PROJECT_OUTPUT_FILES)
Requires only the Python standard library."""
from __future__ import annotations

import base64
import json
import os
import re
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
SVG = re.compile(r"data:image/svg\+xml;base64,([A-Za-z0-9+/=]+)")
MARK = re.compile(r"@@ARCSVG(\d+)@@")


class Stop(Exception):
    pass


def split_svgs(html: str):
    """The decoded SVG figures of the page, and the page with each figure replaced by a numbered marker."""
    if MARK.search(html):
        raise Stop("the page already contains a figure marker")
    svgs = []

    def take(m):
        svgs.append(base64.b64decode(m.group(1)).decode("utf-8"))
        return f"@@ARCSVG{len(svgs) - 1}@@"
    return svgs, SVG.sub(take, html)


def apply_hunks(doc: str, hunks: list, where: str) -> str:
    out, cur = [], 0
    for k, (before, after, new, bound) in enumerate(hunks, 1):
        i = doc.find(before, cur)
        if i < 0:
            raise Stop(f"{where}, edit {k} of {len(hunks)}: the text before the edit is not found")
        s = i + len(before)
        j = doc.find(after, s)
        if j < 0 or j - s > bound:
            raise Stop(f"{where}, edit {k} of {len(hunks)}: the text after the edit is not found where expected")
        out += [doc[cur:s], new]
        cur = j
    out.append(doc[cur:])
    return "".join(out)


def patch(html: str, P: dict) -> str:
    svgs, body = split_svgs(html)
    if len(svgs) != P["figures"]:
        raise Stop(f"the page has {len(svgs)} figures, the suppression was written for {P['figures']}")
    for key, hunks in P["figure_edits"].items():
        svgs[int(key)] = apply_hunks(svgs[int(key)], hunks, f"figure {int(key) + 1}")
    body = apply_hunks(body, P["text_edits"], "page text")
    return MARK.sub(lambda m: "data:image/svg+xml;base64," + base64.b64encode(svgs[int(m.group(1))].encode("utf-8")).decode(),
                    body)


def main(files: list[str]) -> int:
    P = json.load(open(os.path.join(HERE, "round3_patch.json"), encoding="utf-8"))
    url = f"https://arcinstitute.or.id/working-papers/{P['paper']}/"
    bad = 0
    for f in files:
        if not f.lower().endswith((".html", ".htm")) or not os.path.isfile(f):
            continue
        html = open(f, encoding="utf-8").read()
        try:
            new = patch(html, P)
        except (Stop, ValueError, UnicodeDecodeError) as e:
            stopped = re.sub(r"\.html?$", "", f, flags=re.I) + ".NOT-FOR-PUBLICATION.html"
            os.replace(f, stopped)
            print(f"round 3 suppression: {os.path.basename(f)}: STOPPED ({e}).\n"
                  f"  The rerun no longer matches the page the suppression was written for. Compare it with the published "
                  f"version at {url} and update the suppression (paper/disclosure/round3/) before publishing anything from "
                  f"this render. The page was moved to {os.path.basename(stopped)}.", file=sys.stderr)
            bad += 1
            continue
        open(f, "w", encoding="utf-8").write(new)
        n_edits = len(P["text_edits"]) + sum(len(v) for v in P["figure_edits"].values())
        print(f"round 3 suppression: {os.path.basename(f)}: {n_edits} edits applied")
    return 1 if bad else 0


if __name__ == "__main__":
    args = sys.argv[1:]
    files = args or [x for x in os.environ.get("QUARTO_PROJECT_OUTPUT_FILES", "").split("\n") if x]
    if not files:
        print("round 3 suppression: no rendered file given", file=sys.stderr)
        sys.exit(1)
    sys.exit(main(files))
