#!/usr/bin/env python3
"""Text helpers for the paper edition of the functional dependency report.

Every number printed in the prose passes through one of these functions, which read the
analysis outputs in outputs/ and record each value shown. `write_numbers()` saves the record
to outputs/narrative_numbers.csv, so a reader or editor can check each printed value against
the file and cell it came from. No analysis is computed here: the functions only look up,
format and (in `calc`) combine values that the analysis has already written.

  n(key)                         a value from outputs/_numbers.json
  t(csv, row_col, row, col)      a cell of an outputs/ table, found by the label of its row
  r(csv, i, col)                 a cell of an outputs/ table, found by row position
  calc(label, x)                 a value derived from cells already looked up (a ratio, a sum)
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pandas as pd

OUT = Path("outputs")
_N = json.loads((OUT / "_numbers.json").read_text())
_LOG: dict[str, str] = {}
_CACHE: dict[str, pd.DataFrame] = {}


def _table(name: str) -> pd.DataFrame:
    """Read an outputs/ table once; `name` is the file name with or without .csv."""
    if name not in _CACHE:
        fn = name if name.endswith(".csv") else name + ".csv"
        _CACHE[name] = pd.read_csv(OUT / fn)
    return _CACHE[name]


def fm(x, dp: int = 2, label: str | None = None) -> str:
    """Format a number with thousands separators and a fixed number of decimals, and record it."""
    if isinstance(x, str):
        s = x
    elif dp == 0:
        s = f"{float(x):,.0f}"
    else:
        s = f"{float(x):,.{dp}f}"
    if label:
        _LOG[label] = s
    return s


def n(key: str, dp: int = 2) -> str:
    """A value from outputs/_numbers.json, the register the analysis wrote for the prose."""
    v = _N[key]["value"]
    return fm(v, dp, f"_numbers.json: {key}")


def V(key: str) -> float:
    """The raw numeric value of a key in outputs/_numbers.json (not recorded; use n() to print it)."""
    return float(_N[key]["value"])


def T(name: str, row_col: str, row, col: str) -> float:
    """The raw value of one table cell, found by the label in `row_col`."""
    df = _table(name)
    hit = df[df[row_col].astype(str) == str(row)]
    if len(hit) != 1:
        raise KeyError(f"{name}: {row_col}={row!r} matches {len(hit)} rows")
    return float(hit.iloc[0][col])


def t(name: str, row_col: str, row, col: str, dp: int = 2) -> str:
    """One table cell, formatted and recorded."""
    return fm(T(name, row_col, row, col), dp, f"{name}.csv: {row_col}={row} | {col}")


def TM(name: str, where: dict, col: str) -> float:
    """The raw value of one table cell, found by several row labels at once (a dict of column: label)."""
    df = _table(name)
    mask = True
    for c, v in where.items():
        mask = mask & (df[c].astype(str) == str(v))
    hit = df[mask]
    if len(hit) != 1:
        raise KeyError(f"{name}: {where!r} matches {len(hit)} rows")
    return float(hit.iloc[0][col])


def tm(name: str, where: dict, col: str, dp: int = 2) -> str:
    """One table cell found by several row labels, formatted and recorded."""
    return fm(TM(name, where, col), dp, f"{name}.csv: {where} | {col}")


def MAXABS(name: str, col: str) -> float:
    """The largest absolute value in one column of an outputs/ table."""
    return float(_table(name)[col].abs().max())


def R(name: str, i: int, col: str) -> float:
    """The raw value of one table cell, found by row position (0 is the first row)."""
    return float(_table(name).iloc[i][col])


def r(name: str, i: int, col: str, dp: int = 2) -> str:
    """One table cell found by position, formatted and recorded."""
    return fm(R(name, i, col), dp, f"{name}.csv: row {i} | {col}")


def dcn(key: str, dp: int = 0) -> str:
    """A count from outputs/design_constants.json (file sizes and sampling design, read from the source files)."""
    v = json.loads((OUT / "design_constants.json").read_text())[key]
    return fm(v, dp, f"design_constants.json: {key}")


def calc(label: str, x, dp: int = 2) -> str:
    """A value derived from looked-up cells, recorded under a label that says how it was made."""
    return fm(x, dp, f"derived: {label}")


def cited(label: str, x, dp: int = 2) -> str:
    """A value quoted from a source outside this analysis (published report or earlier ARC work)."""
    return fm(x, dp, f"cited: {label}")


def write_numbers() -> None:
    """Save every value the prose displayed, with where it came from."""
    with open(OUT / "narrative_numbers.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["source", "value shown"])
        for k, v in _LOG.items():
            w.writerow([k, v])
