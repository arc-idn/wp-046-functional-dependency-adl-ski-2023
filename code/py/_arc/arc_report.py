#!/usr/bin/env python3
"""ARC report render helpers for the Quarto plus python path.

Companion to `arc-report.scss`. These are the python analogue of the `th()` / `gfmt()` /
unit-badge helpers that the R Markdown JKN template carries, so a survey work built on
Quarto and python produces the same page furniture as a JKN report built on R Markdown.

Use from a QMD:

    import sys
    sys.path.insert(0, os.path.join(os.environ.get("ARC_SHARED_DIR", "R"), "quarto"))
    from arc_report import peta_pilar, big_nums, tbl, box, unit_badge

Every helper returns an `IPython.display.HTML` object, so a chunk ends with the call.

House rules encoded here:
  - every table and figure carries a UNIT OF ANALYSIS badge and states weighted or sample,
    because a share with no stated denominator is not a result;
  - callouts use a uniform border and a full coloured chip, never a one-sided coloured rail
    (the half-colour border is banned on every ARC surface);
  - never an em dash, anywhere, in any caption this module emits.
"""
from __future__ import annotations

import os
import html as _html

try:                                              # pragma: no cover
    from IPython.display import HTML
except ImportError:                               # allows import outside a notebook
    def HTML(x):                                  # type: ignore
        return x

__all__ = ["peta_pilar", "big_nums", "tbl", "box", "unit_badge", "fig_caption"]

BOX_KINDS = {"data", "def", "ktr", "warn"}


def _esc(s) -> str:
    return _html.escape(str(s), quote=False)


def unit_badge(unit: str, basis: str | None = None) -> str:
    """The unit-of-analysis badge as a raw HTML string.

    `unit`  what one row of the table counts, for example "person" or "activity response".
    `basis` "weighted" or "sample", so a reader never has to infer it.
    """
    out = f'<span class="unit">{_esc(unit)}</span>'
    if basis:
        out += f'<span class="unit">{_esc(basis)}</span>'
    return out


def peta_pilar(pillars, dropped: str | None = None, intro: str | None = None):
    """The Peta Pilar navigator: one pill per pillar, linking to its anchor.

    `pillars` is a sequence of (anchor, label) pairs, or of (anchor, tag, label) triples
    where `tag` is the pillar letter and is rendered bold.
    """
    pills = []
    for p in pillars:
        if len(p) == 3:
            anchor, tag, label = p
            inner = f"<b>{_esc(tag)}</b> {_esc(label)}"
        else:
            anchor, label = p
            inner = _esc(label)
        pills.append(f'<a class="pill" href="#{_esc(anchor)}">{inner}</a>')
    sub = f'<div class="sub">{intro}</div>' if intro else ""
    drop = f'<div class="dropped">{dropped}</div>' if dropped else ""
    return HTML(
        '<div class="peta-pilar"><div class="hd">Peta Pilar</div>'
        f'{sub}<div class="pills">{"".join(pills)}</div>{drop}</div>'
    )


def big_nums(items):
    """A row of headline number cards.

    `items` is a sequence of (value, label) pairs or (value, label, css_class) triples,
    where css_class is one of "decline", "recovery", "grey" or "".
    """
    cards = []
    for it in items:
        val, lab = it[0], it[1]
        cls = it[2] if len(it) > 2 else ""
        cards.append(
            f'<div class="big-num {cls}"><span class="v">{val}</span>'
            f'<span class="l">{lab}</span></div>'
        )
    return HTML(f'<div class="big-num-row">{"".join(cards)}</div>')


def box(kind: str, body: str):
    """A callout. `kind` is one of data, def, ktr, warn.

    Point lists must arrive already broken with <br>, because HTML collapses source
    newlines and a run-on "(1) ... (2) ..." on one line is a house-style defect.
    """
    if kind not in BOX_KINDS:
        raise ValueError(f"unknown box kind {kind!r}, expected one of {sorted(BOX_KINDS)}")
    return HTML(f'<div class="{kind}-box">{body}</div>')


def tbl(df, note: str | None = None, unit: str = "person", basis: str | None = None,
        prec: int = 1, index: bool = False, rename: dict | None = None):
    """Render a dataframe as an ARC table with its unit badge and note.

    The table is wrapped so a wide table scrolls inside its own container rather than
    making the page body scroll sideways.
    """
    d = df.rename(columns=rename) if rename else df
    t = d.to_html(index=index, border=0, na_rep="not shown", escape=False,
                  float_format=lambda v: f"{v:,.{prec}f}")
    foot = unit_badge(unit, basis)
    if note:
        foot += " " + note
    return HTML(f'<div class="table-wrap">{t}</div><div class="tblnote">{foot}</div>')


def fig_caption(unit: str = "person", basis: str | None = None, note: str | None = None):
    """The companion note printed under a figure, matching the table convention."""
    out = unit_badge(unit, basis)
    if note:
        out += " " + note
    return HTML(f'<div class="tblnote">{out}</div>')
