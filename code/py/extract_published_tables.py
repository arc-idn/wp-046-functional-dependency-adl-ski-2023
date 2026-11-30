#!/usr/bin/env python3
"""Transcribe the two published SKI 2023 tables the AGE-A-06 anchor gate reads.

    python py/extract_published_tables.py   (from analysis/)

Reads Laporan SKI 2023 Dalam Angka (revision I) and writes ../data/published_tables_ski2023.json:

  Tabel 8.17, p. 313 (pdf index 351): the printed province label and the printed Mandiri
      (independent) percentage for every row, in printed order, plus the INDONESIA row.
  Tabel 8.18, p. 314 (pdf index 352): the printed N Tertimbang for the three age rows.

The values are read off the page text, never typed. The printed decimal comma becomes a point
and the printed thousands point is removed. The label column is kept exactly as printed, including
the one-row shift across the Papua block, because the engine records that shift rather than
correcting it. The run stops if the page does not carry 38 province rows and an INDONESIA row, or
if any age row is missing.

This file replaces a scratchpad extract of 2026-08-26 that no longer exists. The engine now reads
this file and aborts if it is absent, instead of skipping the 38 province anchors.
"""
import json
import os
import re
import sys
from pathlib import Path

import pymupdf

HERE = Path(__file__).resolve().parent
DATAVERSE = Path(os.environ.get("ARC_DATAVERSE", "data/dataverse"))
PDF = (DATAVERSE / "1. Population Based" / "Riskesdas" / "SKI 2023" /
       "LAPORAN SKI 2023 DALAM ANGKA_REVISI I_OK.pdf")
DEST = HERE.parent / "data" / "published_tables_ski2023.json"
NUM = re.compile(r"^\d{1,3}(?:\.\d{3})*(?:,\d+)?$|^\d+(?:,\d+)?\*?$")


def num(tok):
    tok = tok.strip().rstrip("*")
    return float(tok.replace(".", "").replace(",", "."))


def lines_of(page):
    return [l.strip() for l in page.get_text().split("\n") if l.strip()]


def table_817(doc):
    ls = lines_of(doc[351])
    if not any("Tabel 8. 17" in l or "Tabel 8.17" in l for l in ls):
        sys.exit("ABORT: pdf index 351 is not Tabel 8.17")
    start = next(i for i, l in enumerate(ls) if l.startswith("Aceh"))
    rows = []
    i = start
    while i < len(ls):
        lab = ls[i]
        if re.match(r"^[A-Za-z][A-Za-z .]*$", lab):
            first = ls[i + 1].split()[0]
            rows.append({"label": lab.strip(), "Mandiri_pct": num(first)})
            if lab.strip().upper() == "INDONESIA":
                break
        i += 1
    prov = [r for r in rows if r["label"].upper() != "INDONESIA"]
    if len(prov) != 38 or rows[-1]["label"].upper() != "INDONESIA":
        sys.exit(f"ABORT: Tabel 8.17 parse found {len(prov)} province rows")
    return rows


def table_818(doc):
    ls = lines_of(doc[352])
    if not any("Tabel 8. 18" in l or "Tabel 8.18" in l for l in ls):
        sys.exit("ABORT: pdf index 352 is not Tabel 8.18")
    rows = []
    for lab in ("60 – 69", "70 – 79", "80+"):
        i = ls.index(lab)
        j = i + 1
        while not re.match(r"^\d{1,3}\.\d{3}$", ls[j]):
            j += 1
        rows.append({"label": lab.replace("–", "-"), "N": num(ls[j])})
    return rows


def main():
    doc = pymupdf.open(str(PDF))
    out = {"source": str(PDF), "source_bytes": PDF.stat().st_size,
           "tables": [{"table": "8.17", "page": 313, "pdf_index": 351, "rows": table_817(doc)},
                      {"table": "8.18", "page": 314, "pdf_index": 352, "rows": table_818(doc)}]}
    DEST.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"wrote {DEST}")
    for t in out["tables"]:
        print(f"  Tabel {t['table']}: {len(t['rows'])} rows")


if __name__ == "__main__":
    main()
