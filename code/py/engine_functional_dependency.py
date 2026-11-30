#!/usr/bin/env python3
"""AGE-A-06 engine. Functional dependency, comorbidity, care utilisation and social
determinants among Indonesians aged 60 and over, SKI 2023.

Run:  python py/engine_functional_dependency.py   (from analysis/; the report runs it for you)

Writes every analytic table to outputs/ as CSV, the anchor record to outputs/anchor.json
and the single source of truth for every number quoted in prose to outputs/_numbers.json.
The anchor gate runs BEFORE any analysis output is written and stops the run on failure.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pyreadstat

HERE = Path(__file__).resolve().parent          # analysis/py
OUT = HERE.parent / "outputs"                   # everything the engine writes
OUT.mkdir(exist_ok=True)
# Optional speed-up for repeated runs: set ARC_CACHE to a scratch folder and the first read of the
# 2.3 GB .sav files is kept there as pickles. Unset (the default) every run reads the source files.
CACHE = Path(os.environ["ARC_CACHE"]) if os.environ.get("ARC_CACHE") else None
# The only place outside this folder the engine reads: the Dataverse (read-only), through one variable.
DATAVERSE = Path(os.environ.get("ARC_DATAVERSE", "data/dataverse"))

SRC = DATAVERSE / "1. Population Based" / "Riskesdas" / "SKI 2023" / "Kombinasi data SKI 2023.sav"
# The combined file is NOT a household roster: it holds the 877,531 members who were
# interviewed and measured. The full roster (1,082,958 listed members) is BLOK 4, and the
# recorded household size B3R1 is on the RUTA household file. Household composition is
# counted from BLOK 4 through the rank crosswalk in roster_composition().
ROSTER_SRC = SRC.parent / "BLOK 4 SKI 2023.sav"
RUTA_SRC = SRC.parent / "RUTA SKI 2023.sav"
# Tabel 8.17 and 8.18 of Laporan SKI 2023, transcribed. The gate fails closed without it.
PUBFILE = HERE.parent / "data" / "published_tables_ski2023.json"

# --- the Barthel battery, by codebook label ---------------------------------------
# D34..D43. The producer embeds the score of each response IN the value label, e.g.
# D38 "2 = Perlu ditolong memotong makanan (+5)". The scoring is therefore PARSED out
# of the labels below, never hardcoded, and the parsed maxima are asserted to sum to 100.
BARTHEL = [f"D{i}" for i in range(34, 44)]
BARTHEL_EN = {
    "D34": "Bowel control", "D35": "Bladder control", "D36": "Grooming",
    "D37": "Toilet use", "D38": "Feeding", "D39": "Transfer (bed to chair)",
    "D40": "Mobility on level ground", "D41": "Dressing", "D42": "Stairs",
    "D43": "Bathing",
}
# Published band cut points, Laporan SKI 2023, Bab 8 section 8.4, p. 312.
BANDS = [(-1, 19.999, "Total"), (19.999, 39.999, "Severe"), (39.999, 59.999, "Moderate"),
         (59.999, 79.999, "Mild"), (79.999, 100, "Independent")]
BAND_ORDER = ["Independent", "Mild", "Moderate", "Severe", "Total"]

# Washington Group style adult difficulty items present for ages 60+.
WG = {"D01": "Seeing", "D04": "Hearing", "D07": "Walking"}
WG_AIDED = {"D01": "D03", "D04": "D06", "D07": "D09B"}

NCD = {"B01": "Asthma", "B04": "Cancer", "B07A": "Diabetes", "B16": "Heart disease",
       "B18": "Hypertension", "B24": "Stroke", "B27": "Chronic kidney disease"}
# The six the published report uses for its dependency-by-disease table.
NCD_PUB = ["B04", "B07A", "B16", "B18", "B24", "B27"]

SRQ = [f"C{i:02d}" for i in range(13, 33)]      # SRQ-20 mental emotional distress
INSURANCE = {1: "BPJS subsidised (PBI)", 2: "BPJS contributory", 4: "Jamkesda",
             5: "BPJS PBI and Jamkesda", 8: "Private insurance",
             10: "BPJS contributory and private", 16: "Other", 32: "No coverage",
             99: "Other combination"}
EDU = {1: "No schooling", 2: "Primary not completed", 3: "Primary", 4: "Junior secondary",
       5: "Senior secondary", 6: "Diploma", 7: "University"}
EDU_PUB = {1: "No schooling", 2: "Primary not completed", 3: "Primary",
           4: "Junior secondary", 5: "Senior secondary", 6: "Diploma or university",
           7: "Diploma or university"}
WORK = {1: "Not working", 2: "In education", 3: "Government or state enterprise",
        4: "Private employee", 5: "Self employed", 6: "Farmer", 7: "Fisher",
        8: "Labourer, driver or domestic worker", 9: "Other"}
MARITAL = {1: "Never married", 2: "Married", 3: "Divorced", 4: "Widowed"}
CAREGIVER = {1: "Closest family", 2: "Domestic worker", 3: "Trained elder carer",
             4: "Nurse", 5: "No one"}

PROV_CODE = {
    11: "Aceh", 12: "Sumatera Utara", 13: "Sumatera Barat", 14: "Riau", 15: "Jambi",
    16: "Sumatera Selatan", 17: "Bengkulu", 18: "Lampung", 19: "Kep. Bangka Belitung",
    21: "Kepulauan Riau", 31: "DKI Jakarta", 32: "Jawa Barat", 33: "Jawa Tengah",
    34: "DI Yogyakarta", 35: "Jawa Timur", 36: "Banten", 51: "Bali",
    52: "Nusa Tenggara Barat", 53: "Nusa Tenggara Timur", 61: "Kalimantan Barat",
    62: "Kalimantan Tengah", 63: "Kalimantan Selatan", 64: "Kalimantan Timur",
    65: "Kalimantan Utara", 71: "Sulawesi Utara", 72: "Sulawesi Tengah",
    73: "Sulawesi Selatan", 74: "Sulawesi Tenggara", 75: "Gorontalo",
    76: "Sulawesi Barat", 81: "Maluku", 82: "Maluku Utara", 91: "Papua Barat",
    92: "Papua Barat Daya", 94: "Papua", 95: "Papua Selatan", 96: "Papua Tengah",
    97: "Papua Pegunungan",
}

NUM: dict = {}
def rec(key, value, note=""):
    """Record a number so prose can only quote what the engine computed."""
    NUM[key] = {"value": (float(value) if isinstance(value, (int, float, np.floating,
                                                            np.integer)) else value),
                "note": note}
    return value

def save(df, name):
    df.to_csv(OUT / name, index=False)
    print(f"    wrote {name:52s} {df.shape[0]:5d} x {df.shape[1]}")
    return df


# ==================================================================================
# 1. SOURCE
# ==================================================================================
DESIGN = ["IDRT", "IDART", "w_final", "PSU.x", "STRATA.x", "B1R5.x", "PTEKS", "KBTEKS",
          "B1R1.y", "B1R2.y", "B3R1",
          # the unsuffixed merge artefacts, carried ONLY so the report can state how
          # empty they are from the data rather than from an assertion. Never analysed.
          "PSU", "STRATA", "B1R5"]
DEMO = ["B4K1", "B4K3", "B4K4", "B4K5", "B4K7THN", "B4K8", "B4K9", "B4K11"]
WGC = ["D01", "D02", "D03", "D04", "D05", "D06", "D07", "D08", "D09A", "D09B",
       "D10A", "D10B1", "D10B2", "D10B3", "D10B4", "D10B5", "D10B6", "D12"]
# Carried only so the coverage matrix can show, from the data itself, which parts of the
# disability chapter are NOT put to people aged 60 and over. They are never analysed.
OTHER_MODULES = [f"D{i}" for i in range(13, 21)] + [f"D{i}" for i in range(21, 34)]
CARE = ["B03", "B09A", "B09B", "B09C", "B09D", "B10", "B12", "B20", "B21", "B23",
        "B26", "B29", "E03", "E06", "F01", "F06A", "F06D", "F10", "C11", "C12"]
HH = ["B5R1AK2", "B5R1AK4", "B5R1AK6", "B5R1BK4", "B5R1BK6", "B5R1DK2", "B5R1DK4",
      "B5R1DK6", "B5R2", "B5R4CK2"]
INFECT = ["A01", "A05", "A09", "A12", "A22", "A23", "A27", "A33"]
COLS = (DESIGN + DEMO + BARTHEL + ["D43_JML", "D44"] + WGC + OTHER_MODULES
        + list(NCD) + SRQ + [f"C{i:02d}" for i in range(1, 13)] + CARE + HH + INFECT)
COLS = list(dict.fromkeys(COLS))


def parse_barthel_scoring(value_labels: dict) -> dict:
    """Read the points out of each response LABEL. Never hardcode a scoring."""
    scoring = {}
    for item in BARTHEL:
        labs = value_labels[item]
        m = {}
        for code, label in labs.items():
            hit = re.search(r"\(\s*\+?\s*(\d+)\s*\)\s*$", str(label).strip())
            if not hit:
                raise SystemExit(f"ABORT: no embedded score in {item} label {label!r}. "
                                 "The scoring must come from the codebook, not from us.")
            m[float(code)] = int(hit.group(1))
        scoring[item] = m
    total = sum(max(v.values()) for v in scoring.values())
    if total != 100:
        raise SystemExit(f"ABORT: parsed Barthel item maxima sum to {total}, not 100.")
    print(f"    Barthel scoring parsed from value labels, item maxima sum to {total}")
    return scoring


def load():
    cache = CACHE / "engine_src.pkl" if CACHE else None
    meta_cache = CACHE / "engine_meta.json" if CACHE else None
    if CACHE and cache.exists() and meta_cache.exists():
        print("  reading cached extract")
        return pd.read_pickle(cache), json.loads(meta_cache.read_text())
    print(f"  reading {SRC.name} ({SRC.stat().st_size/1e9:.2f} GB)")
    t = time.time()
    df, meta = pyreadstat.read_sav(str(SRC), usecols=COLS)
    print(f"    {df.shape[0]:,} rows x {df.shape[1]} cols in {time.time()-t:.0f}s")
    m = {"value_labels": {k: {str(a): b for a, b in v.items()}
                          for k, v in meta.variable_value_labels.items()},
         "column_labels": dict(zip(meta.column_names, meta.column_labels))}
    if CACHE:
        CACHE.mkdir(parents=True, exist_ok=True)
        df.to_pickle(cache)
        meta_cache.write_text(json.dumps(m, ensure_ascii=False))
    return df, m


# ==================================================================================
# 2. SURVEY ESTIMATION
# ==================================================================================
def svy_prop(df, cond, by=None, wcol="w_final", design=True):
    """Weighted proportion with a Taylor linearised design based standard error.

    Stratified single stage cluster design: PSUs (`psu`) nested in strata (`stratum`).
    Strata contributing a single PSU are pooled into one collapsed stratum, the standard
    conservative treatment, and the count of pooled strata is reported.
    """
    d = df.copy()
    d["_y"] = np.where(pd.isna(cond), np.nan, cond.astype(float))
    d = d[d["_y"].notna()]
    keys = [] if by is None else ([by] if isinstance(by, str) else list(by))
    rows = []
    for k, g in (d.groupby(keys, observed=True, dropna=False) if keys else [((), d)]):
        w = g[wcol].to_numpy(float)
        y = g["_y"].to_numpy(float)
        W = w.sum()
        p = float((w * y).sum() / W) if W > 0 else np.nan
        se = np.nan
        if design and len(g) > 1:
            e = w * (y - p)
            t = pd.DataFrame({"s": g["stratum"].to_numpy(), "c": g["psu"].to_numpy(),
                              "e": e})
            psu = t.groupby(["s", "c"], observed=True)["e"].sum().reset_index()
            nps = psu.groupby("s", observed=True)["c"].size()
            lone = nps[nps < 2].index
            psu["s"] = psu["s"].where(~psu["s"].isin(lone), "_collapsed")
            v = 0.0
            for s, gg in psu.groupby("s", observed=True):
                n = len(gg)
                if n < 2:
                    continue
                v += n / (n - 1) * float(((gg["e"] - gg["e"].mean()) ** 2).sum())
            se = float(np.sqrt(v) / W) if W > 0 else np.nan
        row = dict(zip(keys, k if isinstance(k, tuple) else (k,))) if keys else {}
        row.update({"n": int(len(g)), "n_event": int(y.sum()),
                    "weighted_n": float((w * y).sum()), "weighted_total": float(W),
                    "pct": round(p * 100, 2),
                    "se_pct": round(se * 100, 3) if se == se else np.nan,
                    "ci_lo": round(max(0, (p - 1.96 * se)) * 100, 2) if se == se else np.nan,
                    "ci_hi": round(min(1, (p + 1.96 * se)) * 100, 2) if se == se else np.nan})
        rows.append(row)
    return pd.DataFrame(rows)


def svy_mean(df, col, by=None, wcol="w_final"):
    d = df[df[col].notna()].copy()
    keys = [] if by is None else ([by] if isinstance(by, str) else list(by))
    rows = []
    for k, g in (d.groupby(keys, observed=True, dropna=False) if keys else [((), d)]):
        w = g[wcol].to_numpy(float); x = g[col].to_numpy(float)
        m = float((w * x).sum() / w.sum())
        var = float((w * (x - m) ** 2).sum() / w.sum())
        row = dict(zip(keys, k if isinstance(k, tuple) else (k,))) if keys else {}
        row.update({"n": int(len(g)), "mean": round(m, 2), "sd": round(np.sqrt(var), 2),
                    "median": float(np.median(x)),
                    "p25": float(np.percentile(x, 25)), "p75": float(np.percentile(x, 75))})
        rows.append(row)
    return pd.DataFrame(rows)


def wshare(df, col, wcol="w_final", labels=None, order=None):
    """Weighted composition of one categorical column."""
    d = df[df[col].notna()]
    g = d.groupby(col, observed=True)[wcol].sum()
    n = d.groupby(col, observed=True).size()
    out = pd.DataFrame({"category": g.index, "n": n.values,
                        "weighted_n": g.values,
                        "pct": (g / g.sum() * 100).round(2).values})
    if labels:
        out["category"] = out["category"].map(lambda v: labels.get(v, labels.get(int(v), v))
                                              if not isinstance(v, str) else v)
    if order:
        out["category"] = pd.Categorical(out["category"], order, ordered=True)
        out = out.sort_values("category")
    return out.reset_index(drop=True)


def load_roster():
    """BLOK 4, the full household roster, and the RUTA household file."""
    rc, hc = (CACHE / "engine_roster.pkl", CACHE / "engine_ruta.pkl") if CACHE else (None, None)
    if CACHE and rc.exists() and hc.exists():
        print("  reading cached roster extract")
        return pd.read_pickle(rc), pd.read_pickle(hc)
    print(f"  reading {ROSTER_SRC.name} and {RUTA_SRC.name}")
    r, _ = pyreadstat.read_sav(str(ROSTER_SRC),
                               usecols=["IDRT", "IDART", "B4K1", "B4K3", "B4K4", "B4K7THN",
                                        "B4K12"], apply_value_formats=False)
    ru, _ = pyreadstat.read_sav(str(RUTA_SRC), usecols=["IDRT", "B3R1"],
                                apply_value_formats=False)
    if CACHE:
        CACHE.mkdir(parents=True, exist_ok=True)
        r.to_pickle(rc)
        ru.to_pickle(hc)
    return r, ru


def _as_int(s):
    return pd.to_numeric(s.astype(str).str.strip(), errors="raise").astype("int64")


def roster_composition(raw, r, ru):
    """Household composition from the FULL SKI 2023 roster, one row per household.

    The combined file holds only interviewed members, and in about a third of households
    they fall short of the recorded household size, mostly because working-age members were
    away at interview. Counting co-residents from those rows therefore overstates how many
    older people live without a working-age adult. The two person files use different
    identifiers: the combined file's IDART is the RANK of the BLOK 4 IDART in sort order,
    and its IDRT the rank of the BLOK 4 IDRT. The crosswalk is verified on every run for every
    interviewed person on household, line number, sex and age, and the run stops if the
    roster household size disagrees with B3R1. The logic is ported from AGE-A-04
    (engine_ltc_need.py, build_ski_frame) and reimplemented here so this engine stays
    self-contained; AGE-A-06 keeps its own 18 to 59 definition of a working-age adult."""
    for name, obj, n in (("combined file", raw, 877531), ("BLOK 4 roster", r, 1082958),
                         ("RUTA household file", ru, 315646)):
        if len(obj) != n:
            raise SystemExit(f"ABORT: SKI 2023 {name} rows = {len(obj)}, expected {n}.")
    r, ru = r.copy(), ru.copy()
    if r["IDART"].astype(str).str.len().nunique() != 1:
        raise SystemExit("ABORT: BLOK 4 IDART widths differ, so rank is not sort order.")
    r = r.sort_values("IDART", kind="mergesort").reset_index(drop=True)
    r["seq"] = np.arange(1, len(r) + 1)
    uh = np.sort(r["IDRT"].unique())
    r["hseq"] = np.searchsorted(uh, r["IDRT"].to_numpy()) + 1
    c = pd.DataFrame({"seq": _as_int(raw["IDART"]).to_numpy(),
                      "hseq": _as_int(raw["IDRT"]).to_numpy(),
                      "B4K1": raw["B4K1"].to_numpy(), "B4K3": raw["B4K3"].to_numpy(),
                      "B4K4": raw["B4K4"].to_numpy(), "B4K7THN": raw["B4K7THN"].to_numpy()})
    m = c.merge(r[["seq", "hseq", "B4K1", "B4K3", "B4K4", "B4K7THN", "B4K12"]], on="seq",
                how="left", suffixes=("", "_r"))
    if m["hseq_r"].isna().any():
        raise SystemExit("ABORT: an interviewed person has no BLOK 4 row under the crosswalk.")
    agree = {k: float((m[k] == m[f"{k}_r"]).mean())
             for k in ("hseq", "B4K1", "B4K4", "B4K7THN", "B4K3")}
    for k in ("hseq", "B4K1", "B4K4", "B4K7THN"):
        if agree[k] < 1.0:
            raise SystemExit(f"ABORT: roster crosswalk disagreement on {k}: {agree[k]:.6f}")
    if agree["B4K3"] < 0.9999:
        raise SystemExit(f"ABORT: crosswalk disagreement on relationship: {agree['B4K3']:.6f}")
    if not m["B4K12"].isin([1, 2, 3]).all():
        raise SystemExit("ABORT: an interviewed person maps to a roster member not interviewed.")
    n_not = int((~r["B4K12"].isin([1, 2, 3])).sum())
    if n_not != len(r) - len(c):
        raise SystemExit("ABORT: roster not-interviewed count differs from rows missing.")

    a = r["B4K7THN"]
    r["o60"], r["a1859"], r["u18"], r["a1559"] = a >= 60, a.between(18, 59), a < 18, \
        a.between(15, 59)
    g = r.groupby("hseq")
    comp = pd.DataFrame({"roster_n": g.size(), "n_older": g["o60"].sum(),
                         "n_adult_1859": g["a1859"].sum(), "n_child_u18": g["u18"].sum(),
                         "n_wa_1559": g["a1559"].sum()})
    ru["hseq"] = _as_int(ru["IDRT"]).to_numpy()
    b3 = ru.set_index("hseq")["B3R1"].reindex(comp.index)
    size_agree = float((comp["roster_n"] == b3).mean())
    if size_agree < 0.999:
        raise SystemExit(f"ABORT: roster household size equals B3R1 in only "
                         f"{size_agree:.5f} of households.")
    b = c["B4K7THN"]
    c["o60"], c["a1859"], c["u18"] = b >= 60, b.between(18, 59), b < 18
    gr = c.groupby("hseq")
    rows = pd.DataFrame({"rows_n": gr.size(), "n_older_rows": gr["o60"].sum(),
                         "n_adult_1859_rows": gr["a1859"].sum(),
                         "n_child_u18_rows": gr["u18"].sum()}).reindex(comp.index).fillna(0)
    has_rows = rows["rows_n"] > 0
    comp = comp.join(rows)
    xw = {"people_interviewed": len(c), "people_matched": int(len(m)),
          "agree_household_pct": 100 * agree["hseq"], "agree_line_pct": 100 * agree["B4K1"],
          "agree_sex_pct": 100 * agree["B4K4"], "agree_age_pct": 100 * agree["B4K7THN"],
          "agree_relationship_pct": 100 * agree["B4K3"],
          "roster_members": len(r), "roster_not_interviewed": n_not,
          "households": len(comp), "households_with_interviewed": int(has_rows.sum()),
          "hh_size_equals_b3r1_pct": 100 * size_agree,
          "hh_size_differs_n": int((comp["roster_n"] != b3).sum()),
          "hh_rows_short_of_b3r1_pct": 100 * float((rows["rows_n"] < b3).mean()),
          "roster_age_over_100": int((a > 100).sum())}
    print(f"    roster crosswalk verified: {xw['people_matched']:,} interviewed people matched "
          f"on household, line, sex and age; roster size equals B3R1 in "
          f"{xw['hh_size_equals_b3r1_pct']:.3f}% of {xw['households']:,} households")
    return comp, xw


# ==================================================================================
# 3. DERIVATION
# ==================================================================================
def derive(df, meta, comp=None):
    """`df` is the analytic frame. `comp` is the per-household composition counted from the
    FULL BLOK 4 roster by roster_composition(). Neither the 60+ subset nor the combined file
    can stand in for it: the first makes every household look as if it holds no working-age
    adult, the second misses the members who were not interviewed."""
    scoring = parse_barthel_scoring(meta["value_labels"])
    d = df.copy()
    if comp is None:
        raise SystemExit("ABORT: derive needs the BLOK 4 household composition.")
    d["psu"] = d["PSU.x"].astype(str).str.strip()
    d["stratum"] = d["STRATA.x"].astype(str).str.strip()
    d["age"] = d["B4K7THN"]
    d["age_band"] = pd.cut(d["age"], [59, 69, 79, 89, 200],
                           labels=["60-69", "70-79", "80-89", "90+"])
    d["prov"] = d["B1R1.y"].map(PROV_CODE)
    d["prov_text"] = d["PTEKS"].astype(str).str.strip().str.upper()
    d["district"] = d["KBTEKS"].astype(str).str.strip().str.upper()
    d["district_id"] = d["B1R1.y"].astype("Int64").astype(str) + "_" + \
                       d["B1R2.y"].astype("Int64").astype(str)
    d["urban"] = d["B1R5.x"].map({1.0: "Urban", 2.0: "Rural"})
    d["sex"] = d["B4K4"].map({1.0: "Male", 2.0: "Female"})
    d["marital"] = d["B4K5"].map(MARITAL)
    d["edu"] = d["B4K8"].map(EDU)
    d["edu_pub"] = d["B4K8"].map(EDU_PUB)
    d["work"] = d["B4K9"].map(WORK)
    d["insurance"] = d["B4K11"].map(INSURANCE)
    d["uninsured"] = (d["B4K11"] == 32).astype(float)
    d["hh_size"] = d["B3R1"]

    # --- household composition, counted from the full BLOK 4 roster ---------------
    d["hseq"] = _as_int(d["IDRT"]).to_numpy()
    d = d.merge(comp, left_on="hseq", right_index=True, how="left")
    if d["roster_n"].isna().any():
        raise SystemExit("ABORT: an analysed person's household is missing from BLOK 4.")
    d["lives_alone"] = (d["hh_size"] == 1).astype(float)
    d["no_working_age_coresident"] = (d["n_adult_1859"] == 0).astype(float)
    # Living alone is B3R1 == 1. With no member aged 18 to 59, the household is older people
    # only when nobody under 18 is listed either, otherwise it holds children.
    d["hh_type"] = np.select(
        [d["hh_size"] == 1,
         (d["n_adult_1859"] == 0) & (d["n_child_u18"] == 0),
         (d["n_adult_1859"] == 0)],
        ["Lives alone", "Older people only, two or more", "Older person with children only"],
        default="With working age adults")
    # The earlier build counted from the interviewed rows of the combined file, with the
    # older-only rule it used then. Carried ONLY to state the size of the correction.
    d["no_working_age_coresident_rows"] = (d["n_adult_1859_rows"] == 0).astype(float)
    d["hh_type_rows"] = np.select(
        [d["hh_size"] == 1,
         (d["n_adult_1859_rows"] == 0) & (d["n_older_rows"] >= 2),
         (d["n_adult_1859_rows"] == 0)],
        ["Lives alone", "Older people only, two or more", "Older person with children only"],
        default="With working age adults")

    # --- Barthel -----------------------------------------------------------------
    for item in BARTHEL:
        d[f"pts_{item}"] = d[item].map(scoring[item])
        mx = max(scoring[item].values())
        d[f"dep_{item}"] = np.where(d[item].isna(), np.nan,
                                    (d[f"pts_{item}"] < mx).astype(float))
    d["barthel"] = sum(d[f"pts_{i}"] for i in BARTHEL)
    d["band"] = pd.cut(d["barthel"], [b[0] for b in BANDS] + [100],
                       labels=[b[2] for b in BANDS])
    d["band"] = pd.Categorical(d["band"], BAND_ORDER, ordered=True)
    d["dependent_any"] = np.where(d["barthel"].isna(), np.nan,
                                  (d["barthel"] < 80).astype(float))
    d["dependent_severe"] = np.where(d["barthel"].isna(), np.nan,
                                     (d["barthel"] < 40).astype(float))
    d["n_adl_dependent"] = sum(d[f"dep_{i}"] for i in BARTHEL)
    # 2018-frame band, applied to the 2023 score, for the comparability analysis.
    # Riskesdas 2018 scored the same ten activities 0-based to a maximum of 20 and called
    # a person independent only at the full score. Rescaled that is 100 out of 100.
    d["band_2018frame"] = pd.cut(
        d["barthel"], [-1, 19.999, 39.999, 54.999, 99.999, 100],
        labels=["Total", "Severe", "Moderate", "Mild", "Independent"])
    d["independent_2018frame"] = np.where(d["barthel"].isna(), np.nan,
                                          (d["barthel"] >= 100).astype(float))

    # --- Washington Group style disability, the published SKI definition ----------
    # "sangat sulit" (3) or "tidak bisa sama sekali" (4), taken unaided where no aid is
    # used and aided where one is.
    for base, aided in WG_AIDED.items():
        raw = d[base]
        aid = d[aided]
        eff = np.where(aid.notna(), aid, raw)
        d[f"wg_{base}"] = np.where(pd.isna(eff), np.nan, (pd.Series(eff) >= 3).astype(float))
    d["wg_any"] = np.where(d[[f"wg_{b}" for b in WG]].isna().all(axis=1), np.nan,
                           (d[[f"wg_{b}" for b in WG]].max(axis=1) > 0).astype(float))

    # --- comorbidity -------------------------------------------------------------
    for v in NCD:
        d[f"dx_{v}"] = np.where(d[v].isna(), np.nan, (d[v] == 1).astype(float))
    d["n_ncd"] = d[[f"dx_{v}" for v in NCD]].sum(axis=1, min_count=1)
    d["multimorbid"] = np.where(d["n_ncd"].isna(), np.nan, (d["n_ncd"] >= 2).astype(float))
    d["ncd_group"] = pd.cut(d["n_ncd"], [-1, 0, 1, 2, 10],
                            labels=["0", "1", "2", "3 or more"])
    for v in INFECT:
        d[f"inf_{v}"] = np.where(d[v].isna(), np.nan, (d[v] == 1).astype(float))
    d["any_infection"] = d[[f"inf_{v}" for v in INFECT]].max(axis=1)

    # --- SRQ-20 mental emotional distress ----------------------------------------
    srq_ok = d[SRQ].notna().all(axis=1)
    d["srq_score"] = np.where(srq_ok, (d[SRQ] == 1).sum(axis=1), np.nan)
    d["srq_positive"] = np.where(d["srq_score"].isna(), np.nan,
                                 (d["srq_score"] >= 6).astype(float))
    dep_ok = d[[f"C{i:02d}" for i in range(1, 4)]].notna().all(axis=1)
    d["depr_screen"] = np.where(dep_ok,
                                (d[[f"C{i:02d}" for i in range(1, 4)]] == 1).sum(axis=1) > 0,
                                np.nan)

    # --- care utilisation --------------------------------------------------------
    d["dm_control"] = np.where(d["B12"].isna(), np.nan, (d["B12"] == 1).astype(float))
    d["ht_control"] = np.where(d["B20"].isna(), np.nan, (d["B20"] == 1).astype(float))
    d["ht_meds"] = np.where(d["B21"].isna(), np.nan, (d["B21"] == 1).astype(float))
    d["stroke_control"] = np.where(d["B26"].isna(), np.nan, (d["B26"] == 1).astype(float))
    d["dialysis"] = np.where(d["B29"].isna(), np.nan, (d["B29"] == 1).astype(float))
    d["dental_visit"] = np.where(d["E03"].isna(), np.nan, (d["E03"] == 1).astype(float))
    d["self_medicate"] = np.where(d["F01"].isna(), np.nan, (d["F01"] == 1).astype(float))
    d["antibiotic_noscript"] = np.where(d["F06D"].isna(), np.nan,
                                        (d["F06D"] == 1).astype(float))
    d["traditional"] = np.where(d["F10"].isna(), np.nan, (d["F10"] == 1).astype(float))
    d["hh_inpatient"] = np.where(d["B5R4CK2"].isna(), np.nan,
                                 (d["B5R4CK2"] == 1).astype(float))
    d["hh_no_facility"] = np.where(d["B5R2"].isna(), np.nan, (d["B5R2"] == 4).astype(float))
    d["hh_facility"] = d["B5R2"].map({1.0: "Puskesmas", 2.0: "Clinic or private practice",
                                      3.0: "Hospital", 4.0: "No facility used"})
    d["phc_disability_service"] = np.where(d["B5R1AK6"].isna(), np.nan,
                                           (d["B5R1AK6"] == 1).astype(float))
    d["hosp_disability_service"] = np.where(d["B5R1DK6"].isna(), np.nan,
                                            (d["B5R1DK6"] == 1).astype(float))
    d["phc_travel_min"] = pd.to_numeric(d["B5R1AK4"], errors="coerce")

    # --- caregiver, asked only of the severe and total bands ---------------------
    d["caregiver"] = d["D44"].map(CAREGIVER)
    d["no_carer"] = np.where(d["D44"].isna(), np.nan, (d["D44"] == 5).astype(float))
    d["paid_carer"] = np.where(d["D44"].isna(), np.nan, d["D44"].isin([2, 3, 4]).astype(float))
    return d, scoring


# ==================================================================================
# 4. ANCHOR GATE. Runs before any analysis output is written.
# ==================================================================================
def anchor_gate(d, scoring, pub):
    A = []
    def add(name, published, reproduced, unit, tol, source, held_out=False, why=""):
        diff = None if reproduced is None else round(float(reproduced) - float(published), 3)
        ok = (reproduced is not None) and abs(diff) <= tol
        A.append({"aggregate": name, "published": published,
                  "reproduced": None if reproduced is None else round(float(reproduced), 2),
                  "diff": diff, "unit": unit, "tolerance": tol, "source": source,
                  "pass": bool(ok), "held_out": held_out,
                  "held_out_reason": why})
        return ok

    N60 = len(d)
    add("Respondents aged 60 and over in the Barthel module", 97339, N60, "count", 0,
        "Laporan SKI 2023, Tabel 8.17, INDONESIA row, p. 313")

    # The published N column is the weighted share rescaled onto the sample total.
    tot_w = d["w_final"].sum()
    band_w = d.groupby("band", observed=False)["w_final"].sum()
    pubmap = {"Independent": 95.0, "Mild": 2.1, "Moderate": 1.1, "Severe": 0.7,
              "Total": 1.0}
    for b, p in pubmap.items():
        add(f"Indonesia 60+, {b}", p, band_w[b] / tot_w * 100, "pct", 0.05,
            "Laporan SKI 2023, Tabel 8.17 and 8.18, INDONESIA row, p. 313 and p. 314")

    # by age band
    for lo, hi, lab, vals in [(60, 69, "60-69", (97.0, 1.2, 0.7, 0.4, 0.8)),
                              (70, 79, "70-79", (93.6, 2.9, 1.5, 1.0, 1.0)),
                              (80, 200, "80+", (83.3, 7.2, 3.7, 2.9, 2.9))]:
        g = d[(d["age"] >= lo) & (d["age"] <= hi)]
        gw = g.groupby("band", observed=False)["w_final"].sum(); gt = gw.sum()
        for b, p in zip(BAND_ORDER, vals):
            add(f"{b}, age {lab}", p, gw[b] / gt * 100, "pct", 0.05,
                "Laporan SKI 2023, Tabel 8.18, p. 314")

    for code, lab, vals in [(1, "male", (95.6, 1.7, 1.1, 0.5, 1.1)),
                            (2, "female", (94.4, 2.5, 1.1, 1.0, 1.0))]:
        g = d[d["B4K4"] == code]
        gw = g.groupby("band", observed=False)["w_final"].sum(); gt = gw.sum()
        for b, p in zip(BAND_ORDER, vals):
            add(f"{b}, {lab}", p, gw[b] / gt * 100, "pct", 0.05,
                "Laporan SKI 2023, Tabel 8.18, p. 314")

    for u, lab, vals in [("Urban", "urban", (94.9, 2.1, 1.2, 0.8, 1.0)),
                         ("Rural", "rural", (95.0, 2.2, 1.1, 0.6, 1.1))]:
        g = d[d["urban"] == u]
        gw = g.groupby("band", observed=False)["w_final"].sum(); gt = gw.sum()
        for b, p in zip(BAND_ORDER, vals):
            add(f"{b}, {lab}", p, gw[b] / gt * 100, "pct", 0.05,
                "Laporan SKI 2023, Tabel 8.18, p. 314")

    for lab, vals in [("No schooling", (92.1, 3.2, 1.7, 1.4, 1.6)),
                      ("Primary not completed", (94.8, 2.4, 1.2, 0.7, 0.8)),
                      ("Primary", (95.3, 2.0, 1.1, 0.7, 0.9)),
                      ("Junior secondary", (95.1, 2.1, 1.0, 0.6, 1.2)),
                      ("Senior secondary", (96.0, 1.5, 1.0, 0.5, 1.0)),
                      ("Diploma or university", (96.4, 1.4, 0.8, 0.4, 1.2))]:
        g = d[d["edu_pub"] == lab]
        gw = g.groupby("band", observed=False)["w_final"].sum(); gt = gw.sum()
        for b, p in zip(BAND_ORDER, vals):
            add(f"{b}, education {lab}", p, gw[b] / gt * 100, "pct", 0.05,
                "Laporan SKI 2023, Tabel 8.18, p. 314")

    # caregiver distribution among the severe and total bands
    cg = d[d["D44"].notna()]
    add("Respondents answering the caregiver item", 1684, len(cg), "count", 0,
        "Laporan SKI 2023, Tabel 8.19, INDONESIA row, p. 315")
    cw = cg.groupby("D44", observed=True)["w_final"].sum(); ct = cw.sum()
    for code, p in [(1.0, 80.8), (2.0, 12.9), (3.0, 1.3), (4.0, 0.3), (5.0, 4.7)]:
        add(f"Caregiver {CAREGIVER[int(code)]}, severe or total dependency", p,
            cw.get(code, 0) / ct * 100, "pct", 0.15,
            "Laporan SKI 2023, Tabel 8.19, INDONESIA row, p. 315")

    # dependency by disease
    for var, lab, vals in [("B04", "Cancer", (90.0, 2.3, 5.0, 1.0, 1.6)),
                           ("B07A", "Diabetes", (91.0, 3.3, 1.9, 1.7, 1.8)),  # see TOL
                           ("B16", "Heart disease", (90.8, 4.4, 2.2, 1.4, 1.2)),
                           ("B18", "Hypertension", (92.4, 3.3, 1.7, 1.2, 1.4)),
                           ("B24", "Stroke", (62.4, 9.7, 8.9, 8.2, 10.8)),
                           ("B27", "Chronic kidney disease", (87.5, 5.3, 3.6, 1.1, 2.5))]:
        g = d[d[var] == 1]
        gw = g.groupby("band", observed=False)["w_final"].sum(); gt = gw.sum()
        for b, p in zip(BAND_ORDER, vals):
            # TOL. The printed diabetes independent cell reads 91,0 with a printed
            # confidence interval of 90,2 to 92,4, whose midpoint is 91,3. The point
            # estimate and its own interval disagree in the source, so this one cell
            # carries a wider tolerance and the discrepancy is recorded here.
            tol = 0.45 if (lab == "Diabetes" and b == "Independent") else 0.35
            add(f"{b}, {lab}", p, gw[b] / gt * 100, "pct", tol,
                "Laporan SKI 2023, Tabel 8.20, p. 316")

    # ---- province level, all 38, which is also what pins the Papua assignment ----
    # The printed table lists the provinces in ascending code order. Rows 0 to 31 also
    # carry the matching printed label. In the Papua block the printed LABEL column is
    # shifted by one row: it omits Papua Barat at the head and repeats Papua Barat Daya
    # at the foot, while the printed VALUES stay in code order. The anchor is therefore
    # taken positionally, and the label shift is recorded rather than silently absorbed.
    prows = [r for r in pub.get("8.17", {}).get("rows", [])
             if str(r.get("label", "")).upper() != "INDONESIA"]
    codes = sorted(PROV_CODE)
    if len(prows) != len(codes):
        raise SystemExit(f"ABORT: Tabel 8.17 extract has {len(prows)} province rows, "
                         f"expected {len(codes)}; the province anchors cannot be skipped.")
    if len(prows) == len(codes):
        for i, (row, code) in enumerate(zip(prows, codes)):
            p = row.get("Mandiri_pct")
            g = d[d["B1R1.y"] == code]
            if p is None or not len(g):
                continue
            gw = g.groupby("band", observed=False)["w_final"].sum()
            printed = str(row.get("label"))
            shifted = printed != PROV_CODE[code]
            add(f"Independent, {PROV_CODE[code]}"
                + (f" (printed in the source as {printed})" if shifted else ""),
                p, gw["Independent"] / gw.sum() * 100, "pct", 0.1,
                f"Laporan SKI 2023, Tabel 8.17 row {i+1}, p. 313")

    # HELD OUT, kept in the record and excluded from the gate expression.
    add("Indonesia 60+ by economic status quintile (Terbawah 94.2)", 94.2, None, "pct",
        0.05, "Laporan SKI 2023, Tabel 8.18, p. 314", held_out=True,
        why="The released combined and household files carry no wealth quintile, "
            "expenditure or asset index variable, so the published economic-status rows "
            "cannot be reproduced from the microdata at all.")
    add("Indonesia 60+ by economic status quintile (Teratas 95.6)", 95.6, None, "pct",
        0.05, "Laporan SKI 2023, Tabel 8.18, p. 314", held_out=True,
        why="Same reason.")

    gated = [a for a in A if not a["held_out"]]
    passed = sum(a["pass"] for a in gated)
    verdict = "PASS" if passed == len(gated) else "FAIL"
    rec = {"gate": verdict,
           "n_anchors_total": len(A),
           "n_anchors_in_gate": len(gated),
           "n_passed_in_gate": passed,
           "n_held_out": len(A) - len(gated),
           "statement": f"{passed} of {len(gated)} gated anchors reproduce; "
                        f"{len(A)-len(gated)} anchors are held OUTSIDE the gate and are "
                        f"NOT described as passing.",
           "barthel_scoring_parsed_from_labels":
               {k: {str(a): b for a, b in v.items()} for k, v in scoring.items()},
           "barthel_item_maxima_sum": sum(max(v.values()) for v in scoring.values()),
           "anchors": A}
    (OUT / "anchor.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False))
    print(f"    ANCHOR GATE {verdict}: {rec['statement']}")
    if verdict != "PASS":
        for a in gated:
            if not a["pass"]:
                print(f"      FAIL {a['aggregate']}: published {a['published']} "
                      f"reproduced {a['reproduced']} diff {a['diff']}")
        raise SystemExit("ABORT: anchor gate failed, no analysis output written.")
    return rec


# ==================================================================================
# 5. ANALYSIS
# ==================================================================================
def concentration_index(d, outcome, rankvar, wcol="w_final"):
    """Weighted concentration index with a fractional rank on `rankvar`, plus the
    points of the concentration curve. Positive means concentrated among the better
    ranked; a health SHORTFALL concentrated among the worse ranked is negative."""
    g = d[d[outcome].notna() & d[rankvar].notna()].copy()
    g = g.sort_values(rankvar)
    w = g[wcol].to_numpy(float)
    y = g[outcome].to_numpy(float)
    cw = np.cumsum(w)
    rank = (cw - w / 2) / w.sum()
    mu = (w * y).sum() / w.sum()
    ci = 2 / mu * ((w * y * (rank - ((w * rank).sum() / w.sum()))).sum() / w.sum())
    curve = pd.DataFrame({"pop_share": cw / w.sum(),
                          "outcome_share": np.cumsum(w * y) / (w * y).sum()})
    q = np.linspace(0, 1, 101)
    curve = pd.DataFrame({"pop_share": q,
                          "outcome_share": np.interp(q, curve["pop_share"],
                                                     curve["outcome_share"],
                                                     left=0, right=1)})
    curve.loc[0] = [0.0, 0.0]
    return float(ci), curve


def cronbach(d, cols):
    x = d[cols].dropna()
    k = len(cols)
    var_items = x.var(axis=0, ddof=1).sum()
    var_total = x.sum(axis=1).var(ddof=1)
    a = k / (k - 1) * (1 - var_items / var_total)
    rest = {}
    for c in cols:
        others = x[[o for o in cols if o != c]].sum(axis=1)
        rest[c] = float(np.corrcoef(x[c], others)[0, 1])
    return float(a), rest


def analysis(d, scoring, meta):
    L = meta["column_labels"]
    print("  writing analysis outputs")

    # ---------- Fondasi ----------------------------------------------------------
    flow = pd.DataFrame([
        ["Individual records in the SKI 2023 combined file", 877531],
        ["Aged 60 and over", int((d["age"] >= 60).sum())],
        ["Complete Barthel battery, all ten activities answered",
         int(d[BARTHEL].notna().all(axis=1).sum())],
        ["Analytic sample", len(d)],
        ["Routed into the caregiver item (severe or total dependency)",
         int(d["D44"].notna().sum())],
        ["Answering the twenty item SRQ in full", int(d["srq_score"].notna().sum())],
    ], columns=["Step", "Records"])
    flow["Percent of analytic sample"] = (flow["Records"] / len(d) * 100).round(2)
    save(flow, "sample_flow.csv")
    rec("n_analytic", len(d), "respondents aged 60+ with a complete Barthel battery")
    rec("weighted_pop", float(d["w_final"].sum()), "weighted population aged 60+")

    # instrument coverage by age module: the structurally absent grid
    cov = []
    for lab, cols_, ages in [
            ("Barthel activities of daily living (D34-D43)", BARTHEL, "60+"),
            ("Primary caregiver (D44)", ["D44"], "60+, severe or total dependency only"),
            ("Washington Group seeing, hearing, walking (D01, D04, D07)",
             ["D01", "D04", "D07"], "1+"),
            ("Washington Group self care (D12)", ["D12"], "5-17 child module"),
            ("Child functioning battery (D13-D20)", ["D13", "D16", "D20"], "5-17"),
            ("Graded difficulty battery (D21-D32)", ["D21", "D26", "D32"], "18-59"),
            ("Facility visited for the condition (D33)", ["D33"], "18-59"),
            ("SRQ-20 mental emotional distress (C13-C32)", ["C13", "C20", "C32"], "15+"),
            ("Doctor diagnosed noncommunicable conditions (B01-B27)", list(NCD), "15+"),
    ]:
        n60 = int(d[cols_].notna().any(axis=1).sum())
        cov.append({"Instrument": lab, "Questionnaire universe": ages,
                    "Answered by respondents aged 60+": n60,
                    "Share of the 60+ sample": round(n60 / len(d) * 100, 2),
                    "State": "Collected" if n60 > 0 else "Not collected at this age"})
    save(pd.DataFrame(cov), "results_instrument_coverage.csv")

    # the empty design columns, measured rather than asserted
    for col, key, what in [("PSU", "empty_psu_units", "distinct sampling units"),
                           ("B1R5", "empty_b1r5_people", "people with an urban or rural code")]:
        if col in d.columns:
            ser = d[col].astype(str).str.strip()
            nonblank = ser[ser != ""]
            rec(key, int(nonblank.nunique() if col == "PSU" else len(nonblank)),
                f"{what} recoverable from the unsuffixed {col} column, against "
                f"{d['psu'].nunique() if col == 'PSU' else len(d)} from the suffixed one")
    rec("n_instruments_absent_at_60", int(sum(1 for c in cov if c["State"].startswith("Not"))),
        "instruments in the disability chapter that are not put to people aged 60+")

    # case definition, broad and strict
    cd = pd.DataFrame([
        ["Any dependency, score below 80", float(d["dependent_any"].mean() * 100),
         float((d["w_final"] * d["dependent_any"]).sum() / d["w_final"].sum() * 100)],
        ["Moderate or worse, score below 60",
         float((d["barthel"] < 60).mean() * 100),
         float((d["w_final"] * (d["barthel"] < 60)).sum() / d["w_final"].sum() * 100)],
        ["Severe or total, score below 40", float(d["dependent_severe"].mean() * 100),
         float((d["w_final"] * d["dependent_severe"]).sum() / d["w_final"].sum() * 100)],
        ["Not fully independent, score below 100",
         float((d["barthel"] < 100).mean() * 100),
         float((d["w_final"] * (d["barthel"] < 100)).sum() / d["w_final"].sum() * 100)],
    ], columns=["Definition", "Unweighted percent", "Weighted percent"]).round(2)
    save(cd, "results_case_definitions.csv")

    # ---------- Table 1 ----------------------------------------------------------
    younger = None
    t1 = []
    def t1row(group, cat, series, sub):
        w = sub["w_final"]
        t1.append({"Characteristic": group, "Category": cat,
                   "N (60+)": int(len(sub)),
                   "Weighted % (60+)": round(w.sum() / d["w_final"].sum() * 100, 2)})
    for grp, col, order in [("Age band", "age_band", ["60-69", "70-79", "80-89", "90+"]),
                            ("Sex", "sex", ["Male", "Female"]),
                            ("Residence", "urban", ["Urban", "Rural"]),
                            ("Education", "edu", list(EDU.values())),
                            ("Marital status", "marital", list(MARITAL.values())),
                            ("Work status", "work", list(WORK.values())),
                            ("Health coverage", "insurance", list(INSURANCE.values())),
                            ("Household type", "hh_type",
                             ["Lives alone", "Older people only, two or more",
                              "Older person with children only", "With working age adults"])]:
        for cat in order:
            sub = d[d[col] == cat]
            if len(sub):
                t1row(grp, cat, col, sub)
    t1 = pd.DataFrame(t1)
    save(t1, "results_table1.csv")

    # ---------- A. dependency ----------------------------------------------------
    ov = wshare(d, "band", order=BAND_ORDER)
    ov.columns = ["Dependency band", "N", "Weighted N", "Weighted %"]
    ov["Weighted N"] = ov["Weighted N"].round(0)
    save(ov, "results_band_overall.csv")
    for b in BAND_ORDER:
        rec(f"band_{b.lower().replace(' ','_')}_pct",
            float(ov.loc[ov["Dependency band"] == b, "Weighted %"].iloc[0]),
            f"weighted share of people aged 60+ in the {b} band")
    rec("dependent_any_pct",
        float((d["w_final"] * d["dependent_any"]).sum() / d["w_final"].sum() * 100),
        "weighted share aged 60+ with a Barthel score below 80")
    rec("dependent_any_n_weighted",
        float((d["w_final"] * d["dependent_any"]).sum()),
        "weighted count aged 60+ with a Barthel score below 80")
    rec("dependent_severe_pct",
        float((d["w_final"] * d["dependent_severe"]).sum() / d["w_final"].sum() * 100),
        "weighted share aged 60+ with a Barthel score below 40")
    rec("dependent_severe_n_weighted",
        float((d["w_final"] * d["dependent_severe"]).sum()),
        "weighted count aged 60+ with a Barthel score below 40")

    # score distribution, the skew the mean would hide
    bins = list(range(0, 101, 5))
    d["_scorebin"] = pd.cut(d["barthel"], [-1] + bins[1:], labels=[f"{b-4}-{b}" if b else "0"
                                                                  for b in bins[1:]])
    sd = d.groupby("_scorebin", observed=False).agg(
        N=("barthel", "size"), Weighted_N=("w_final", "sum")).reset_index()
    sd["Weighted %"] = (sd["Weighted_N"] / sd["Weighted_N"].sum() * 100).round(3)
    sd.columns = ["Score band", "N", "Weighted N", "Weighted %"]
    sd["Weighted N"] = sd["Weighted N"].round(0)
    save(sd, "results_score_distribution.csv")
    sm = svy_mean(d, "barthel")
    save(sm, "results_score_summary.csv")
    rec("barthel_mean", float(sm["mean"].iloc[0]), "weighted mean Barthel score, 60+")
    rec("barthel_median", float(sm["median"].iloc[0]), "median Barthel score, 60+")
    rec("barthel_p25", float(sm["p25"].iloc[0]), "25th percentile Barthel score, 60+")
    rec("pct_score_100",
        float((d["w_final"] * (d["barthel"] == 100)).sum() / d["w_final"].sum() * 100),
        "weighted share scoring the full 100")

    for col, fname in [("age_band", "results_by_age.csv"), ("sex", "results_by_sex.csv"),
                       ("urban", "results_by_urban.csv"), ("edu", "results_by_edu.csv"),
                       ("marital", "results_by_marital.csv"),
                       ("work", "results_by_work.csv"),
                       ("insurance", "results_by_insurance.csv"),
                       ("hh_type", "results_by_hhtype.csv")]:
        r = svy_prop(d, d["dependent_any"], by=col)
        r2 = svy_prop(d, d["dependent_severe"], by=col)[[col, "pct", "ci_lo", "ci_hi"]]
        r2.columns = [col, "severe_pct", "severe_ci_lo", "severe_ci_hi"]
        r = r.merge(r2, on=col)
        r["weighted_n"] = r["weighted_n"].round(0)
        r["weighted_total"] = r["weighted_total"].round(0)
        save(r.sort_values("pct", ascending=False), fname)

    ags = svy_prop(d, d["dependent_any"], by=["age_band", "sex"])
    save(ags, "results_by_age_sex.csv")

    # item level
    items = []
    for it in BARTHEL:
        mx = max(scoring[it].values())
        r = svy_prop(d, d[f"dep_{it}"])
        full = svy_prop(d, (d[f"pts_{it}"] == 0).astype(float))
        items.append({"Item": it, "Activity": BARTHEL_EN[it],
                      "Maximum points": mx,
                      "Any dependency %": r["pct"].iloc[0],
                      "CI low": r["ci_lo"].iloc[0], "CI high": r["ci_hi"].iloc[0],
                      "Fully unable %": full["pct"].iloc[0],
                      "Weighted N dependent": round(r["weighted_n"].iloc[0])})
    items = pd.DataFrame(items).sort_values("Any dependency %", ascending=False)
    save(items, "results_items.csv")
    rec("item_hardest", items["Activity"].iloc[0],
        "activity with the highest share needing help")
    rec("item_hardest_pct", float(items["Any dependency %"].iloc[0]),
        "share needing help with that activity")
    rec("item_easiest", items["Activity"].iloc[-1], "activity least often needing help")
    rec("item_easiest_pct", float(items["Any dependency %"].iloc[-1]), "")

    # full response distribution per item
    resp = []
    for it in BARTHEL:
        for code, pts in sorted(scoring[it].items()):
            sub = d[d[it] == code]
            resp.append({"Item": it, "Activity": BARTHEL_EN[it], "Code": int(code),
                         "Points": pts,
                         "Response label": meta["value_labels"][it][str(code)],
                         "N": len(sub),
                         "Weighted %": round(sub["w_final"].sum() /
                                             d["w_final"].sum() * 100, 3)})
    save(pd.DataFrame(resp), "results_item_responses.csv")

    na = d.groupby("n_adl_dependent").agg(N=("age", "size"),
                                          Weighted_N=("w_final", "sum")).reset_index()
    na["Weighted %"] = (na["Weighted_N"] / na["Weighted_N"].sum() * 100).round(3)
    na.columns = ["Activities needing help", "N", "Weighted N", "Weighted %"]
    na["Weighted N"] = na["Weighted N"].round(0)
    save(na, "results_n_adl.csv")

    # item dependency by band, the sequence in which activities fail
    seq = []
    for b in BAND_ORDER:
        sub = d[d["band"] == b]
        row = {"Dependency band": b, "N": len(sub)}
        for it in BARTHEL:
            row[BARTHEL_EN[it]] = round(
                (sub["w_final"] * sub[f"dep_{it}"]).sum() / sub["w_final"].sum() * 100, 1)
        seq.append(row)
    save(pd.DataFrame(seq), "results_item_by_band.csv")
    return d, items


def analysis_b(d, meta):
    # ---------- B. two instruments -----------------------------------------------
    wg = []
    for base, lab in WG.items():
        r = svy_prop(d, d[f"wg_{base}"])
        aided = WG_AIDED[base]
        wg.append({"Domain": lab, "Item": base,
                   "Severe difficulty or unable %": r["pct"].iloc[0],
                   "CI low": r["ci_lo"].iloc[0], "CI high": r["ci_hi"].iloc[0],
                   "Uses an aid, N": int(d[aided].notna().sum()),
                   "Weighted N affected": round(r["weighted_n"].iloc[0])})
    r = svy_prop(d, d["wg_any"])
    wg.append({"Domain": "Any of the three", "Item": "D01, D04, D07",
               "Severe difficulty or unable %": r["pct"].iloc[0],
               "CI low": r["ci_lo"].iloc[0], "CI high": r["ci_hi"].iloc[0],
               "Uses an aid, N": np.nan,
               "Weighted N affected": round(r["weighted_n"].iloc[0])})
    save(pd.DataFrame(wg), "results_wg_domains.csv")
    rec("wg_any_pct", float(r["pct"].iloc[0]),
        "weighted share aged 60+ with severe difficulty or inability in seeing, hearing "
        "or walking, the published SKI disability definition")

    # the two instruments crossed
    ct = pd.crosstab(d["band"], d["wg_any"].map({0.0: "No disability", 1.0: "Disability"}),
                     values=d["w_final"], aggfunc="sum", dropna=False).fillna(0)
    ct = (ct / ct.to_numpy().sum() * 100).round(3).reset_index()
    save(ct, "results_wg_vs_band.csv")
    both = d[(d["dependent_any"] == 1) & (d["wg_any"] == 1)]["w_final"].sum()
    dep_only = d[(d["dependent_any"] == 1) & (d["wg_any"] == 0)]["w_final"].sum()
    wg_only = d[(d["dependent_any"] == 0) & (d["wg_any"] == 1)]["w_final"].sum()
    tot = d["w_final"].sum()
    agree = pd.DataFrame([
        ["Dependent on Barthel and disabled on Washington Group", both / tot * 100],
        ["Dependent on Barthel only", dep_only / tot * 100],
        ["Disabled on Washington Group only", wg_only / tot * 100],
        ["Neither", (tot - both - dep_only - wg_only) / tot * 100],
    ], columns=["Classification", "Weighted %"]).round(2)
    save(agree, "results_instrument_agreement.csv")
    rec("wg_only_pct", float(wg_only / tot * 100),
        "weighted share counted disabled by the Washington Group items but independent "
        "on the Barthel index")
    rec("dep_only_pct", float(dep_only / tot * 100),
        "weighted share dependent on the Barthel index but not counted disabled by the "
        "Washington Group items")
    rec("instrument_kappa_like",
        float(both / (both + dep_only + wg_only) * 100) if (both+dep_only+wg_only) else 0.0,
        "share of everyone flagged by either instrument that both instruments agree on")

    wga = svy_prop(d, d["wg_any"], by="age_band")
    dpa = svy_prop(d, d["dependent_any"], by="age_band")[["age_band", "pct"]]
    dpa.columns = ["age_band", "barthel_dependent_pct"]
    save(wga.merge(dpa, on="age_band"), "results_wg_by_age.csv")

    # internal consistency
    alpha, rest = cronbach(d, [f"pts_{i}" for i in BARTHEL])
    ic = pd.DataFrame([{"Item": i, "Activity": BARTHEL_EN[i],
                        "Corrected item rest correlation": round(rest[f"pts_{i}"], 3)}
                       for i in BARTHEL]).sort_values(
        "Corrected item rest correlation", ascending=False)
    save(ic, "results_internal_consistency.csv")
    rec("cronbach_alpha", round(alpha, 3),
        "Cronbach alpha of the ten Barthel items, unweighted, complete responses")

    # the answer frame comparison against the 2018 wave rule
    f23 = d.groupby("band", observed=False)["w_final"].sum() / d["w_final"].sum() * 100
    f18 = (d.groupby("band_2018frame", observed=False)["w_final"].sum()
           / d["w_final"].sum() * 100)
    fr = pd.DataFrame({"Band": BAND_ORDER,
                       "SKI 2023 rule, independent at 80 or more": [round(f23[b], 2) for b in BAND_ORDER],
                       "Riskesdas 2018 rule rescaled, independent only at the full score":
                           [round(f18.get(b, 0), 2) for b in BAND_ORDER]})
    save(fr, "results_band_frames.csv")
    rec("indep_2023rule", float(f23["Independent"]), "independent share under the 2023 rule")
    rec("indep_2018rule", float(f18.get("Independent", 0)),
        "share scoring the full 100, which is what the 2018 rule called independent")
    return d


def analysis_c(d):
    # ---------- C. comorbidity ---------------------------------------------------
    prev = []
    for v, lab in NCD.items():
        r = svy_prop(d, d[f"dx_{v}"])
        dep = svy_prop(d[d[v] == 1], d[d[v] == 1]["dependent_any"])
        sev = svy_prop(d[d[v] == 1], d[d[v] == 1]["dependent_severe"])
        prev.append({"Condition": lab, "Item": v,
                     "Diagnosed N": int((d[v] == 1).sum()),
                     "Prevalence %": r["pct"].iloc[0],
                     "CI low": r["ci_lo"].iloc[0], "CI high": r["ci_hi"].iloc[0],
                     "Dependent % among diagnosed": dep["pct"].iloc[0],
                     "Dependent CI low": dep["ci_lo"].iloc[0],
                     "Dependent CI high": dep["ci_hi"].iloc[0],
                     "Severe or total % among diagnosed": sev["pct"].iloc[0]})
    prev = pd.DataFrame(prev).sort_values("Prevalence %", ascending=False)
    base = float((d["w_final"] * d["dependent_any"]).sum() / d["w_final"].sum() * 100)
    prev["Ratio to the population figure"] = (prev["Dependent % among diagnosed"]
                                              / base).round(2)
    save(prev, "results_ncd_prevalence.csv")
    top = prev.sort_values("Dependent % among diagnosed", ascending=False)
    rec("ncd_most_dependency", top["Condition"].iloc[0],
        "condition whose diagnosed population carries the highest dependency")
    rec("ncd_most_dependency_pct", float(top["Dependent % among diagnosed"].iloc[0]), "")
    rec("ncd_most_dependency_ratio", float(top["Ratio to the population figure"].iloc[0]), "")
    rec("ncd_most_common", prev["Condition"].iloc[0], "commonest diagnosed condition")
    rec("ncd_most_common_pct", float(prev["Prevalence %"].iloc[0]), "")

    cnt = wshare(d, "ncd_group")
    cnt.columns = ["Diagnosed conditions", "N", "Weighted N", "Weighted %"]
    cnt["Weighted N"] = cnt["Weighted N"].round(0)
    save(cnt, "results_ncd_count.csv")
    rec("multimorbid_pct",
        float((d["w_final"] * d["multimorbid"]).sum() / d["w_final"].sum() * 100),
        "weighted share aged 60+ with two or more diagnosed conditions")

    grad = svy_prop(d, d["dependent_any"], by="ncd_group")
    g2 = svy_prop(d, d["dependent_severe"], by="ncd_group")[["ncd_group", "pct"]]
    g2.columns = ["ncd_group", "severe_pct"]
    grad = grad.merge(g2, on="ncd_group")
    save(grad, "results_dependency_by_ncd_count.csv")
    try:
        rec("dep_0ncd", float(grad.loc[grad.ncd_group == "0", "pct"].iloc[0]), "")
        rec("dep_3ncd", float(grad.loc[grad.ncd_group == "3 or more", "pct"].iloc[0]), "")
    except Exception:
        pass

    # condition mix inside each band
    mix = []
    for b in BAND_ORDER:
        sub = d[d["band"] == b]
        row = {"Dependency band": b, "N": len(sub)}
        for v, lab in NCD.items():
            row[lab] = round((sub["w_final"] * sub[f"dx_{v}"]).sum()
                             / sub["w_final"].sum() * 100, 1)
        row["Two or more"] = round((sub["w_final"] * sub["multimorbid"]).sum()
                                   / sub["w_final"].sum() * 100, 1)
        mix.append(row)
    save(pd.DataFrame(mix), "results_ncd_by_band.csv")

    inf = []
    for v in INFECT:
        r = svy_prop(d, d[f"inf_{v}"])
        dep = svy_prop(d[d[f"inf_{v}"] == 1], d[d[f"inf_{v}"] == 1]["dependent_any"]) \
            if (d[f"inf_{v}"] == 1).sum() > 30 else None
        inf.append({"Item": v, "Recent diagnosis %": r["pct"].iloc[0],
                    "N": int((d[f"inf_{v}"] == 1).sum()),
                    "Dependent % among diagnosed":
                        dep["pct"].iloc[0] if dep is not None else np.nan})
    save(pd.DataFrame(inf), "results_infectious.csv")

    srq = svy_prop(d, d["srq_positive"], by="band")
    srq["band"] = pd.Categorical(srq["band"], BAND_ORDER, ordered=True)
    save(srq.sort_values("band"), "results_srq_by_band.csv")
    rec("srq_overall",
        float((d["w_final"] * d["srq_positive"]).sum(min_count=1)
              / d.loc[d["srq_positive"].notna(), "w_final"].sum() * 100),
        "weighted share aged 60+ screening positive on the SRQ-20, cut point 6")
    try:
        rec("srq_independent", float(srq.loc[srq.band == "Independent", "pct"].iloc[0]), "")
        rec("srq_total", float(srq.loc[srq.band == "Total", "pct"].iloc[0]), "")
    except Exception:
        pass
    sm = svy_mean(d, "srq_score", by="band")
    sm["band"] = pd.Categorical(sm["band"], BAND_ORDER, ordered=True)
    save(sm.sort_values("band"), "results_srq_score_by_band.csv")
    return d


def analysis_d(d):
    # ---------- D. care utilisation ----------------------------------------------
    IND = [("dental_visit", "Saw a dental professional in the past year", None),
           ("self_medicate", "Bought medicine without a prescription in the past year", None),
           ("antibiotic_noscript", "Bought an antibiotic without a prescription", None),
           ("traditional", "Used traditional health care in the past year", None),
           ("hh_inpatient", "Household reports inpatient admission", None),
           ("hh_no_facility", "Household used no health facility in the past year", None)]
    rows = []
    for col, lab, _ in IND:
        r = svy_prop(d, d[col], by="band")
        r["band"] = pd.Categorical(r["band"], BAND_ORDER, ordered=True)
        r = r.sort_values("band")
        row = {"Indicator": lab, "Overall %": svy_prop(d, d[col])["pct"].iloc[0]}
        for b in BAND_ORDER:
            v = r.loc[r["band"] == b, "pct"]
            row[b] = float(v.iloc[0]) if len(v) else np.nan
        row["Total minus Independent"] = round(row["Total"] - row["Independent"], 2)
        rows.append(row)
    ut = pd.DataFrame(rows)
    save(ut, "results_utilisation_by_band.csv")

    # disease specific control, among the diagnosed only
    ctl = []
    for col, denom, lab in [
            ("ht_control", "B18", "Returns for hypertension review"),
            ("ht_meds", "B18", "Takes antihypertensive medication"),
            ("dm_control", "B07A", "Returns for diabetes review"),
            ("stroke_control", "B24", "Returns for stroke review"),
            ("dialysis", "B27", "Ever received haemodialysis")]:
        sub = d[d[denom] == 1]
        r = svy_prop(sub, sub[col], by="band")
        r["band"] = pd.Categorical(r["band"], BAND_ORDER, ordered=True)
        r = r.sort_values("band")
        row = {"Indicator": lab, "Denominator": f"diagnosed ({denom})",
               "N in denominator": int(len(sub)),
               "Overall %": svy_prop(sub, sub[col])["pct"].iloc[0]}
        for b in BAND_ORDER:
            v = r.loc[r["band"] == b, "pct"]
            row[b] = float(v.iloc[0]) if len(v) else np.nan
        ctl.append(row)
    ctl = pd.DataFrame(ctl)
    save(ctl, "results_disease_control_by_band.csv")
    try:
        htc = ctl[ctl["Indicator"] == "Returns for hypertension review"].iloc[0]
        rec("ht_control_independent", float(htc["Independent"]), "")
        rec("ht_control_total", float(htc["Total"]), "")
        rec("ht_control_gap", round(float(htc["Independent"] - htc["Total"]), 2),
            "percentage points by which hypertension review attendance is lower in the "
            "total dependency band than in the independent band")
    except Exception:
        pass

    fac = []
    for b in BAND_ORDER:
        sub = d[d["band"] == b]
        w = sub.groupby("hh_facility", observed=True)["w_final"].sum()
        row = {"Dependency band": b, "N": len(sub)}
        for k in ["Puskesmas", "Clinic or private practice", "Hospital",
                  "No facility used"]:
            row[k] = round(w.get(k, 0) / w.sum() * 100, 2)
        fac.append(row)
    save(pd.DataFrame(fac), "results_household_facility_by_band.csv")

    ds = []
    for col, lab, denom in [("phc_disability_service",
                             "Nearest puskesmas provides services for people with disability",
                             "B5R1AK6"),
                            ("hosp_disability_service",
                             "Nearest hospital provides services for people with disability",
                             "B5R1DK6")]:
        r = svy_prop(d, d[col], by="band")
        r["band"] = pd.Categorical(r["band"], BAND_ORDER, ordered=True)
        r = r.sort_values("band")
        row = {"Indicator": lab, "N answering": int(d[col].notna().sum()),
               "Overall %": svy_prop(d, d[col])["pct"].iloc[0]}
        for b in BAND_ORDER:
            v = r.loc[r["band"] == b, "pct"]
            row[b] = float(v.iloc[0]) if len(v) else np.nan
        ds.append(row)
    save(pd.DataFrame(ds), "results_disability_services.csv")
    rec("phc_disability_service_pct",
        float(svy_prop(d, d["phc_disability_service"])["pct"].iloc[0]),
        "weighted share of older people whose household reports the nearest puskesmas "
        "provides a service for people with disability")

    tv = svy_mean(d, "phc_travel_min", by="band")
    tv["band"] = pd.Categorical(tv["band"], BAND_ORDER, ordered=True)
    save(tv.sort_values("band"), "results_travel_time_by_band.csv")
    return d


def analysis_e(d, pub):
    # ---------- E. geography ------------------------------------------------------
    pr = svy_prop(d, d["dependent_any"], by="prov")
    sev = svy_prop(d, d["dependent_severe"], by="prov")[["prov", "pct"]]
    sev.columns = ["prov", "severe_pct"]
    _i = d[["prov", "w_final"]].copy()
    _i["_wy"] = d["w_final"] * (d["band"] == "Independent")
    _g = _i.groupby("prov", observed=True).agg(wy=("_wy", "sum"), w=("w_final", "sum"))
    ind = (_g["wy"] / _g["w"] * 100).rename("independent_pct").reset_index()
    pr = pr.merge(sev, on="prov").merge(ind, on="prov")
    pr["independent_pct"] = pr["independent_pct"].round(2)
    pr = pr.sort_values("pct", ascending=False)
    pr["weighted_n"] = pr["weighted_n"].round(0)
    pr["weighted_total"] = pr["weighted_total"].round(0)
    save(pr, "results_province.csv")
    rec("prov_highest", pr["prov"].iloc[0], "province with the highest dependency")
    rec("prov_highest_pct", float(pr["pct"].iloc[0]), "")
    rec("prov_lowest", pr["prov"].iloc[-1], "province with the lowest dependency")
    rec("prov_lowest_pct", float(pr["pct"].iloc[-1]), "")
    rec("prov_spread", round(float(pr["pct"].iloc[0] - pr["pct"].iloc[-1]), 2),
        "percentage point range in dependency across provinces")

    ext = pd.concat([pr.head(5), pr.tail(5)])
    ext["Rank"] = ["Highest"] * 5 + ["Lowest"] * 5
    save(ext[["Rank", "prov", "n", "pct", "ci_lo", "ci_hi", "severe_pct",
              "independent_pct"]], "results_province_extremes.csv")

    # settle the Papua assignment against the published table
    prows = [r for r in pub.get("8.17", {}).get("rows", [])
             if str(r.get("label", "")).upper() != "INDONESIA"]
    byname = {r["label"]: r for r in prows}
    codes = sorted(PROV_CODE)
    pin = []
    for i, code in enumerate(codes):
        g = d[d["B1R1.y"] == code]
        if not len(g):
            continue
        name = PROV_CODE[code]
        mine = (g["w_final"] * (g["band"] == "Independent")).sum() / g["w_final"].sum() * 100
        row_pos = prows[i] if i < len(prows) else {}
        p_pos = row_pos.get("Mandiri_pct")
        p_name = byname.get(name, {}).get("Mandiri_pct")
        pin.append({"Code in the file": code,
                    "Name in the file's own value labels": name,
                    "Independent province text field": g["prov_text"].mode().iloc[0],
                    "N": len(g),
                    "Reproduced independent %": round(mine, 2),
                    "Label printed on that row of the published table":
                        row_pos.get("label"),
                    "Published value on that row": p_pos,
                    "Difference, matched by row position":
                        None if p_pos is None else round(mine - p_pos, 2),
                    "Difference, matched by printed label":
                        None if p_name is None else round(mine - p_name, 2)})
    pin = pd.DataFrame(pin)
    save(pin, "results_province_mapping.csv")
    bypos = pin["Difference, matched by row position"]
    bylab = pin["Difference, matched by printed label"]
    rec("prov_mapping_matched_position",
        int((bypos.notna() & (bypos.abs() <= 0.15)).sum()),
        "provinces whose reproduced independent share matches the published table when "
        "the rows are matched by position")
    rec("prov_mapping_matched_label",
        int((bylab.notna() & (bylab.abs() <= 0.15)).sum()),
        "provinces that match when the rows are matched by the label printed beside them")
    rec("prov_mapping_total", int(len(pin)), "provinces tested")

    # district dispersion and the multilevel variance partition
    _t = d[["prov", "district_id", "w_final", "dependent_any"]].copy()
    _t["_wy"] = _t["w_final"] * _t["dependent_any"]
    dd = _t.groupby(["prov", "district_id"], observed=True).agg(
        n=("w_final", "size"), wy=("_wy", "sum"), w=("w_final", "sum")).reset_index()
    dd["dependent_pct"] = (dd["wy"] / dd["w"] * 100).round(2)
    dd = dd[["prov", "district_id", "n", "dependent_pct"]]
    dd = dd[dd["n"] >= 30]
    save(dd.sort_values("dependent_pct", ascending=False), "results_district.csv")
    rec("n_districts", int(len(dd)), "districts with at least 30 respondents aged 60+")
    rec("district_spread",
        round(float(dd["dependent_pct"].max() - dd["dependent_pct"].min()), 2),
        "percentage point range in dependency across districts with at least 30 respondents")

    # variance partition of the individual outcome across province, district, individual
    y = d["dependent_any"].astype(float)
    gm = float((d["w_final"] * y).sum() / d["w_final"].sum())
    _p = d[["prov", "w_final", "dependent_any"]].copy()
    _p["_wy"] = _p["w_final"] * _p["dependent_any"]
    pv = _p.groupby("prov", observed=True).agg(wy=("_wy", "sum"), w=("w_final", "sum"))
    pv["m"] = pv["wy"] / pv["w"]
    var_p = float((pv["w"] * (pv["m"] - gm) ** 2).sum() / pv["w"].sum())
    tmp = d[["prov", "district_id", "w_final", "dependent_any"]].copy()
    tmp["_wy"] = tmp["w_final"] * tmp["dependent_any"]
    dv = tmp.groupby(["prov", "district_id"], observed=True).agg(
        wy=("_wy", "sum"), w=("w_final", "sum")).reset_index()
    dv["m"] = dv["wy"] / dv["w"]
    dv = dv.merge(pv["m"].rename("pm"), left_on="prov", right_index=True)
    var_d = float((dv["w"] * (dv["m"] - dv["pm"]) ** 2).sum() / dv["w"].sum())
    var_tot = float((d["w_final"] * (y - gm) ** 2).sum() / d["w_final"].sum())
    var_i = max(var_tot - var_p - var_d, 0)
    tot = var_p + var_d + var_i
    vp = pd.DataFrame([
        ["Between provinces", var_p, var_p / tot * 100],
        ["Between districts within province", var_d, var_d / tot * 100],
        ["Within district, between people", var_i, var_i / tot * 100],
    ], columns=["Level", "Variance component", "Share of variance %"])
    vp["Variance component"] = vp["Variance component"].round(6)
    vp["Share of variance %"] = vp["Share of variance %"].round(2)
    save(vp, "results_variance_partition.csv")
    rec("var_between_prov", float(vp["Share of variance %"].iloc[0]), "")
    rec("var_between_dist", float(vp["Share of variance %"].iloc[1]), "")
    rec("var_within", float(vp["Share of variance %"].iloc[2]), "")
    return d, pr


def analysis_f(d):
    # ---------- F. informal care --------------------------------------------------
    cg = d[d["D44"].notna()].copy()
    dist = wshare(cg, "caregiver",
                  order=["Closest family", "Domestic worker", "Trained elder carer",
                         "Nurse", "No one"])
    dist.columns = ["Primary caregiver", "N", "Weighted N", "Weighted %"]
    dist["Weighted N"] = dist["Weighted N"].round(0)
    save(dist, "results_caregiver.csv")
    rec("carer_universe_n", len(cg),
        "respondents routed into the caregiver item, that is those in the severe or "
        "total dependency bands")
    for k, v in zip(dist["Primary caregiver"], dist["Weighted %"]):
        rec(f"carer_{k.lower().replace(' ','_')}_pct", float(v), "")
    rec("no_carer_weighted_n",
        float(cg.loc[cg["D44"] == 5, "w_final"].sum()),
        "weighted count of people in the severe or total dependency bands with no carer")

    r = svy_prop(cg, cg["no_carer"], by="band")
    r["band"] = pd.Categorical(r["band"], BAND_ORDER, ordered=True)
    save(r.sort_values("band"), "results_nocarer_by_band.csv")

    for col, fname in [("hh_type", "results_carer_by_hhtype.csv"),
                       ("edu", "results_carer_by_edu.csv"),
                       ("insurance", "results_carer_by_insurance.csv"),
                       ("urban", "results_carer_by_urban.csv"),
                       ("sex", "results_carer_by_sex.csv"),
                       ("age_band", "results_carer_by_age.csv")]:
        r = svy_prop(cg, cg["no_carer"], by=col)
        r2 = svy_prop(cg, cg["paid_carer"], by=col)[[col, "pct"]]
        r2.columns = [col, "paid_carer_pct"]
        save(r.merge(r2, on=col).sort_values("pct", ascending=False), fname)

    # the composition of the no carer group against everyone else in the same bands
    prof = []
    for lab, sub in [("No carer", cg[cg["no_carer"] == 1]),
                     ("Has a carer", cg[cg["no_carer"] == 0])]:
        prof.append({
            "Group": lab, "N": len(sub),
            "Lives alone %": round((sub["w_final"] * sub["lives_alone"]).sum()
                                   / sub["w_final"].sum() * 100, 1),
            "No working age co-resident %":
                round((sub["w_final"] * sub["no_working_age_coresident"]).sum()
                      / sub["w_final"].sum() * 100, 1),
            "Uninsured %": round((sub["w_final"] * sub["uninsured"]).sum()
                                 / sub["w_final"].sum() * 100, 1),
            "No schooling %": round((sub["w_final"] * (sub["B4K8"] == 1)).sum()
                                    / sub["w_final"].sum() * 100, 1),
            "Rural %": round((sub["w_final"] * (sub["urban"] == "Rural")).sum()
                             / sub["w_final"].sum() * 100, 1),
            "Aged 80 and over %": round((sub["w_final"] * (sub["age"] >= 80)).sum()
                                        / sub["w_final"].sum() * 100, 1),
            "Two or more conditions %": round((sub["w_final"] * sub["multimorbid"]).sum()
                                              / sub["w_final"].sum() * 100, 1),
            "Mean Barthel score": round((sub["w_final"] * sub["barthel"]).sum()
                                        / sub["w_final"].sum(), 1),
        })
    save(pd.DataFrame(prof), "results_nocarer_profile.csv")
    try:
        p = pd.DataFrame(prof).set_index("Group")
        rec("nocarer_lives_alone", float(p.loc["No carer", "Lives alone %"]), "")
        rec("hascarer_lives_alone", float(p.loc["Has a carer", "Lives alone %"]), "")
    except Exception:
        pass

    # everyone dependent, not only the routed group: the household structure available
    hh = svy_prop(d[d["dependent_any"] == 1],
                  d[d["dependent_any"] == 1]["no_working_age_coresident"], by="band")
    hh["band"] = pd.Categorical(hh["band"], BAND_ORDER, ordered=True)
    save(hh.sort_values("band"), "results_no_workingage_by_band.csv")
    rec("dep_no_workingage_pct",
        float(svy_prop(d[d["dependent_any"] == 1],
                       d[d["dependent_any"] == 1]["no_working_age_coresident"])["pct"].iloc[0]),
        "weighted share of dependent older people living in a household with no "
        "co-resident adult aged 18 to 59")
    return d


def analysis_g(d):
    # ---------- G. social determinants and equity ---------------------------------
    d["edu_rank"] = d["B4K8"].where(d["B4K8"].between(1, 7))
    ci_dep, curve_dep = concentration_index(d, "dependent_any", "edu_rank")
    ci_sev, curve_sev = concentration_index(d, "dependent_severe", "edu_rank")
    ci_unins, _ = concentration_index(d, "uninsured", "edu_rank")
    eq = pd.DataFrame([
        ["Any dependency, Barthel below 80", ci_dep],
        ["Severe or total dependency, Barthel below 40", ci_sev],
        ["No health coverage", ci_unins],
    ], columns=["Outcome", "Concentration index"])
    eq["Concentration index"] = eq["Concentration index"].round(4)
    eq["Reading"] = np.where(eq["Concentration index"] < 0,
                             "concentrated among the less educated",
                             "concentrated among the more educated")
    eq["Rank variable"] = "education ladder, seven steps, weighted fractional rank"
    save(eq, "results_equity_ci.csv")
    rec("ci_dependency", round(ci_dep, 4),
        "concentration index for any dependency, ranked on the education ladder")
    rec("ci_severe", round(ci_sev, 4), "concentration index for severe or total dependency")

    cv = curve_dep.copy()
    cv["outcome_share_severe"] = curve_sev["outcome_share"].to_numpy()
    cv = cv.round(4)
    cv.columns = ["Cumulative population share", "Cumulative share of dependency",
                  "Cumulative share of severe or total dependency"]
    save(cv, "results_concentration_curve.csv")

    # double gradient
    dg = []
    for e in EDU.values():
        row = {"Education": e}
        for u in ["Urban", "Rural"]:
            sub = d[(d["edu"] == e) & (d["urban"] == u)]
            row[u] = round((sub["w_final"] * sub["dependent_any"]).sum()
                           / sub["w_final"].sum() * 100, 2) if len(sub) else np.nan
            row[f"{u} N"] = len(sub)
        dg.append(row)
    save(pd.DataFrame(dg), "results_edu_urban.csv")

    ins = []
    for k in ["BPJS subsidised (PBI)", "BPJS contributory", "No coverage",
              "Private insurance", "Jamkesda", "Other"]:
        sub = d[d["insurance"] == k]
        if len(sub) < 30:
            continue
        ins.append({"Coverage": k, "N": len(sub),
                    "Weighted % of the 60+ population":
                        round(sub["w_final"].sum() / d["w_final"].sum() * 100, 2),
                    "Dependent %": round((sub["w_final"] * sub["dependent_any"]).sum()
                                         / sub["w_final"].sum() * 100, 2),
                    "Severe or total %": round((sub["w_final"] * sub["dependent_severe"]).sum()
                                               / sub["w_final"].sum() * 100, 2),
                    "Two or more conditions %":
                        round((sub["w_final"] * sub["multimorbid"]).sum()
                              / sub["w_final"].sum() * 100, 2)})
    save(pd.DataFrame(ins), "results_insurance_profile.csv")
    rec("uninsured_pct",
        float((d["w_final"] * d["uninsured"]).sum() / d["w_final"].sum() * 100),
        "weighted share of people aged 60+ with no health coverage")

    # subgroup profiles carrying the burden
    prof = []
    for lab, mask in [
            ("Aged 80 and over", d["age"] >= 80),
            ("Aged 80 and over, no schooling", (d["age"] >= 80) & (d["B4K8"] == 1)),
            ("Widowed women", (d["sex"] == "Female") & (d["marital"] == "Widowed")),
            ("Living alone", d["lives_alone"] == 1),
            ("No co-resident adult aged 18 to 59", d["no_working_age_coresident"] == 1),
            ("Uninsured", d["uninsured"] == 1),
            ("Rural and no schooling", (d["urban"] == "Rural") & (d["B4K8"] == 1)),
            ("Three or more diagnosed conditions", d["n_ncd"] >= 3),
            ("Diagnosed stroke", d["B24"] == 1),
            ("Whole population aged 60 and over", d["age"] >= 60)]:
        sub = d[mask]
        prof.append({"Sub population": lab, "N": len(sub),
                     "Weighted % of 60+": round(sub["w_final"].sum()
                                                / d["w_final"].sum() * 100, 2),
                     "Dependent %": round((sub["w_final"] * sub["dependent_any"]).sum()
                                          / sub["w_final"].sum() * 100, 2),
                     "Severe or total %": round((sub["w_final"] * sub["dependent_severe"]).sum()
                                                / sub["w_final"].sum() * 100, 2),
                     "Mean Barthel": round((sub["w_final"] * sub["barthel"]).sum()
                                           / sub["w_final"].sum(), 1)})
    save(pd.DataFrame(prof), "results_subpop_profiles.csv")
    return d


def analysis_h(d):
    # ---------- H. sensitivity and the specification band -------------------------
    rows = []
    base = float((d["w_final"] * d["dependent_any"]).sum() / d["w_final"].sum() * 100)
    for lab, cut in [("Published rule, dependency below 80", 80),
                     ("Dependency below 90", 90),
                     ("Dependency below 100, any lost point", 100),
                     ("Dependency below 70", 70),
                     ("Dependency below 60", 60)]:
        v = float((d["w_final"] * (d["barthel"] < cut)).sum() / d["w_final"].sum() * 100)
        rows.append({"Specification": lab, "Weighted %": round(v, 2),
                     "Difference from the published rule": round(v - base, 2)})
    unw = float((d["barthel"] < 80).mean() * 100)
    rows.append({"Specification": "Published rule, unweighted",
                 "Weighted %": round(unw, 2),
                 "Difference from the published rule": round(unw - base, 2)})
    v = float((d["w_final"] * (d["n_adl_dependent"] >= 1)).sum() / d["w_final"].sum() * 100)
    rows.append({"Specification": "Needs help with at least one activity, score ignored",
                 "Weighted %": round(v, 2),
                 "Difference from the published rule": round(v - base, 2)})
    v = float((d["w_final"] * (d["n_adl_dependent"] >= 3)).sum() / d["w_final"].sum() * 100)
    rows.append({"Specification": "Needs help with at least three activities",
                 "Weighted %": round(v, 2),
                 "Difference from the published rule": round(v - base, 2)})
    sens = pd.DataFrame(rows)
    save(sens, "results_sensitivity.csv")
    rec("sens_lo", float(sens["Weighted %"].min()), "lowest dependency estimate in the band")
    rec("sens_hi", float(sens["Weighted %"].max()), "highest dependency estimate in the band")

    # ---------- ecological inference check ---------------------------------------
    # A genuine record level link exists: education and dependency are measured on the
    # same person in the same file. The district level join is therefore run only to
    # MEASURE the inflation it would have caused, not to make a claim.
    g = d[d["B4K8"].notna() & d["dependent_any"].notna()].copy()
    g["low_edu"] = (g["B4K8"] <= 2).astype(float)
    ind_rr = ((g["w_final"] * g["dependent_any"] * g["low_edu"]).sum()
              / (g["w_final"] * g["low_edu"]).sum()) / \
             ((g["w_final"] * g["dependent_any"] * (1 - g["low_edu"])).sum()
              / (g["w_final"] * (1 - g["low_edu"])).sum())
    g["_wle"] = g["w_final"] * g["low_edu"]
    g["_wdep"] = g["w_final"] * g["dependent_any"]
    dist = g.groupby("district_id", observed=True).agg(
        wle=("_wle", "sum"), wdep=("_wdep", "sum"), w=("w_final", "sum"),
        n=("w_final", "size"))
    dist["low_edu"] = dist["wle"] / dist["w"]
    dist["dep"] = dist["wdep"] / dist["w"]
    dist = dist[dist["n"] >= 30]
    hi = dist[dist["low_edu"] >= dist["low_edu"].median()]
    lo = dist[dist["low_edu"] < dist["low_edu"].median()]
    eco_rr = float(hi["dep"].mean() / lo["dep"].mean())
    rng = np.random.default_rng(20260826)
    placebo = []
    for _ in range(200):
        gg = g.copy()
        gg["shuf"] = gg.groupby("prov", observed=True)["low_edu"].transform(
            lambda s: rng.permutation(s.to_numpy()))
        gg["_wsh"] = gg["w_final"] * gg["shuf"]
        dd = gg.groupby("district_id", observed=True).agg(
            wsh=("_wsh", "sum"), wdep=("_wdep", "sum"), w=("w_final", "sum"),
            n=("w_final", "size"))
        dd["le"] = dd["wsh"] / dd["w"]
        dd["dep"] = dd["wdep"] / dd["w"]
        dd = dd[dd["n"] >= 30]
        h = dd[dd["le"] >= dd["le"].median()]; l = dd[dd["le"] < dd["le"].median()]
        placebo.append(float(h["dep"].mean() / l["dep"].mean()))
    eco = pd.DataFrame([
        ["Record level, education and dependency on the same person", round(ind_rr, 3)],
        ["District level join, districts split at the median share with low education",
         round(eco_rr, 3)],
        ["Inflation factor, district level divided by record level",
         round(eco_rr / ind_rr, 3)],
        ["Within province placebo, mean of 200 shuffles", round(float(np.mean(placebo)), 3)],
        ["Within province placebo, 2.5th percentile",
         round(float(np.percentile(placebo, 2.5)), 3)],
        ["Within province placebo, 97.5th percentile",
         round(float(np.percentile(placebo, 97.5)), 3)],
    ], columns=["Estimate", "Risk ratio"])
    save(eco, "results_ecological_check.csv")
    rec("eco_individual", round(float(ind_rr), 3), "record level risk ratio")
    rec("eco_district", round(float(eco_rr), 3), "district level risk ratio")
    rec("eco_inflation", round(float(eco_rr / ind_rr), 3),
        "factor by which a district level join would have inflated the association")
    rec("eco_placebo_mean", round(float(np.mean(placebo)), 3), "")

    # ---------- data quality ------------------------------------------------------
    dq = []
    for col, lab in [("B4K8", "Highest education"), ("B4K9", "Work status"),
                     ("B4K11", "Health coverage"), ("B4K5", "Marital status"),
                     ("B1R5.x", "Urban or rural"), ("srq_score", "SRQ-20 complete"),
                     ("phc_travel_min", "Travel time to the puskesmas")]:
        nn = int(d[col].notna().sum())
        dq.append({"Variable": lab, "Answered": nn,
                   "Not answered": len(d) - nn,
                   "Item non response %": round((len(d) - nn) / len(d) * 100, 2)})
    for it in BARTHEL:
        nn = int(d[it].notna().sum())
        dq.append({"Variable": f"{BARTHEL_EN[it]} ({it})", "Answered": nn,
                   "Not answered": len(d) - nn,
                   "Item non response %": round((len(d) - nn) / len(d) * 100, 2)})
    save(pd.DataFrame(dq), "results_item_nonresponse.csv")
    return d


# --- the wave layer ---------------------------------------------------------------
# The same ten activities appear in Riskesdas 2018 and SKI 2023 under DIFFERENT variable
# names, DIFFERENT label wording and a DIFFERENT answer frame. Two of the ten cue phrases
# that match the 2023 wording match nothing at all in 2018 ("mengendalikan keinginan buang
# air besar" is "menahan keinginan buang air besar" that year, and "berpindah dari kursi"
# is "berpindah sendiri dari kursi"). Each wave therefore carries its own cue set, and the
# points come out of that wave's own value labels.
WAVE_SOURCES = {
    2013: {"path": str(DATAVERSE / "1. Population Based" / "Riskesdas" /
                    "Riskesdas 2013" / "Bappenas_Riskesdas 2013_IND.sav"),
           "age": "B4K7THN", "weight": "fwt"},
    2018: {"path": str(DATAVERSE / "1. Population Based" / "Riskesdas" /
                    "Riskesdas 2018" / "Individu_Riskesdas 2018_Final.sav"),
           "age": "B4K10THN", "weight": "weight_final",
           "cues": ["menahan keinginan buang air besar",
                    "mengendalikan keinginan kencing", "membersihkan diri",
                    "menggunakan wc", "makan minum sendiri",
                    "berpindah sendiri dari kursi", "berjalan di tempat rata",
                    "berpakaian sendiri", "naik turun tangga", "mandi sendiri"],
           "published": {"Independent": 74.25, "Mild": 22.01, "Moderate": 1.15,
                         "Severe": 1.02, "Total": 1.58},
           "published_n": 97407,
           "source": "Laporan Nasional Riskesdas 2018, Tabel 9.3.1, p. 289"},
}
GRADED_CUE = "seberapa sulit"


def bind_wave_barthel(path, cues):
    """Bind the ten activities in one wave by that wave's own codebook labels, then read
    that wave's own answer frame out of its own value labels."""
    _, m = pyreadstat.read_sav(path, metadataonly=True)
    L = dict(zip(m.column_names, m.column_labels))
    VL = {k: {str(a): b for a, b in v.items()}
          for k, v in m.variable_value_labels.items()}
    bound, evidence = [], []
    for cue in cues:
        hit = [c for c, lab in L.items() if lab and cue in str(lab).lower()]
        if not hit:
            evidence.append({"cue": cue, "variable": None, "label": None,
                             "verdict": "ABSENT under this cue"})
            continue
        bound.append(hit[0])
        evidence.append({"cue": cue, "variable": hit[0], "label": L[hit[0]],
                         "verdict": "BOUND"})
    if len(bound) != len(cues):
        return None, evidence, None, None
    scoring, embedded = {}, True
    for it in bound:
        mm = {}
        for code, label in VL.get(it, {}).items():
            g = re.search(r"\(\s*\+?\s*(\d+)\s*\)\s*$", str(label).strip())
            if not g:
                embedded = False
                break
            mm[float(code)] = int(g.group(1))
        if not embedded:
            break
        scoring[it] = mm
    if not embedded:
        # This wave does not print the points inside its labels. Its responses are
        # ordered best-last, so each response contributes its rank minus one, which is
        # the zero based Barthel variant. The parsed maximum is asserted, not assumed.
        scoring = {it: {float(c): int(float(c)) - 1
                        for c in VL.get(it, {})} for it in bound}
    mx = sum(max(v.values()) for v in scoring.values())
    return bound, evidence, scoring, mx


def analysis_waves(d):
    outw = OUT / "waves"; outw.mkdir(exist_ok=True)
    state = {}

    # ---------------- Riskesdas 2018, the second Barthel wave --------------------
    cfg = WAVE_SOURCES[2018]
    src = Path(cfg["path"])
    if not src.exists():
        state[2018] = {"status": "SOURCE ABSENT", "path": str(src)}
        (outw / "wave_binding.json").write_text(json.dumps(state, indent=1,
                                                           ensure_ascii=False))
        print("    Riskesdas 2018 source absent, wave layer reported as absent")
        return None
    items18, ev18, sc18, mx18 = bind_wave_barthel(str(src), cfg["cues"])
    if items18 is None:
        state[2018] = {"status": "CONCEPT PARTIAL", "evidence": ev18}
        (outw / "wave_binding.json").write_text(json.dumps(state, indent=1,
                                                           ensure_ascii=False))
        print("    Riskesdas 2018 binding incomplete, wave layer withheld")
        return None
    if mx18 != 20:
        raise SystemExit(f"ABORT: Riskesdas 2018 parsed maximum is {mx18}, its report "
                         "states 20. The answer frame does not hold.")
    df18, _ = pyreadstat.read_sav(str(src),
                                  usecols=items18 + [cfg["age"], cfg["weight"], "B1R1",
                                                     "B1R5"])
    e = df18[df18[cfg["age"]] >= 60].copy()
    e = e[e[items18].notna().all(axis=1)]
    e["score"] = sum(e[i].map(sc18[i]) for i in items18)
    e["score_100"] = e["score"] / mx18 * 100
    e["w"] = e[cfg["weight"]]

    # per wave anchor: the 2018 binding must reproduce the 2018 report before the two
    # waves are put beside one another.
    bands18 = {"Independent": e["score"] >= 20, "Mild": e["score"].between(12, 19),
               "Moderate": e["score"].between(9, 11), "Severe": e["score"].between(5, 8),
               "Total": e["score"] <= 4}
    a18 = []
    okall = True
    for b, mask in bands18.items():
        got = float((e["w"] * mask).sum() / e["w"].sum() * 100)
        pubv = cfg["published"][b]
        ok = abs(got - pubv) <= 0.05
        okall &= ok
        a18.append({"aggregate": f"Riskesdas 2018, 60+, {b}", "published": pubv,
                    "reproduced": round(got, 2), "diff": round(got - pubv, 3),
                    "unit": "pct", "tolerance": 0.05, "source": cfg["source"],
                    "pass": ok})
    ok = len(e) == cfg["published_n"]
    okall &= ok
    a18.append({"aggregate": "Riskesdas 2018, respondents aged 60+",
                "published": cfg["published_n"], "reproduced": len(e),
                "diff": len(e) - cfg["published_n"], "unit": "count", "tolerance": 0,
                "source": cfg["source"], "pass": ok})
    (outw / "anchor_2018.json").write_text(json.dumps(
        {"gate": "PASS" if okall else "FAIL", "anchors": a18,
         "binding_evidence": ev18,
         "parsed_scoring": {k: {str(a): b for a, b in v.items()}
                            for k, v in sc18.items()},
         "parsed_maximum": mx18}, indent=1, ensure_ascii=False))
    print(f"    wave 2018 anchor {'PASS' if okall else 'FAIL'} "
          f"({sum(x['pass'] for x in a18)} of {len(a18)})")
    if not okall:
        raise SystemExit("ABORT: the Riskesdas 2018 binding does not reproduce its own "
                         "published table, so the two waves are not comparable.")
    rec("wave2018_n", int(len(e)), "Riskesdas 2018 respondents aged 60+ with a complete "
                                   "Barthel battery")

    # ---------------- the band rule is the whole story ---------------------------
    rows = []
    for wave, score100, w, n in [(2018, e["score_100"].to_numpy(float),
                                  e["w"].to_numpy(float), len(e)),
                                 (2023, d["barthel"].to_numpy(float),
                                  d["w_final"].to_numpy(float), len(d))]:
        for rule, cut in [("SKI 2023 rule, independent at 80 or more out of 100", 80),
                          ("Riskesdas 2018 rule, independent only at the full score", 100)]:
            v = float((w * (score100 >= cut)).sum() / w.sum() * 100)
            rows.append({"Wave": wave, "Band rule": rule, "Independent %": round(v, 2),
                         "N": n})
    comp = pd.DataFrame(rows)
    comp.to_csv(outw / "band_rule_comparison.csv", index=False)
    print("    wrote waves/band_rule_comparison.csv")
    piv = comp.pivot(index="Wave", columns="Band rule", values="Independent %")
    own18 = float(piv.loc[2018, "Riskesdas 2018 rule, independent only at the full score"])
    own23 = float(piv.loc[2023, "SKI 2023 rule, independent at 80 or more out of 100"])
    like18 = float(piv.loc[2018, "SKI 2023 rule, independent at 80 or more out of 100"])
    like23 = own23
    rec("indep_2018_ownrule", own18, "share the 2018 report called independent")
    rec("indep_2023_ownrule", own23, "share the 2023 report calls independent")
    rec("indep_2018_2023rule", like18,
        "share independent in 2018 when the 2023 band rule is applied to the 2018 data")
    rec("indep_2023_2018rule",
        float(piv.loc[2023, "Riskesdas 2018 rule, independent only at the full score"]),
        "share scoring the full 100 in 2023, which is what the 2018 rule called independent")
    rec("naive_wave_change", round(own23 - own18, 2),
        "apparent change in independence between the two waves if each wave's own printed "
        "band rule is taken at face value")
    rec("like_for_like_wave_change", round(like23 - like18, 2),
        "change in independence between the two waves once one band rule is applied to both")
    rec("band_rule_artefact", round((own23 - own18) - (like23 - like18), 2),
        "percentage points of the apparent between wave change that come from the band "
        "rule rather than from the data")

    # dependency by wave, one rule, and the dispersion around it
    disp = []
    for wave, score100, w, prov in [
            (2018, e["score_100"].to_numpy(float), e["w"].to_numpy(float),
             e["B1R1"].to_numpy()),
            (2023, d["barthel"].to_numpy(float), d["w_final"].to_numpy(float),
             d["B1R1.y"].to_numpy())]:
        t = pd.DataFrame({"s": score100, "w": w, "p": prov})
        nat = float((t["w"] * (t["s"] < 80)).sum() / t["w"].sum() * 100)
        t["_wy"] = t["w"] * (t["s"] < 80)
        agg = t.groupby("p").agg(wy=("_wy", "sum"), w=("w", "sum"), n=("w", "size"))
        pv = (agg["wy"] / agg["w"] * 100)[agg["n"] >= 50]
        disp.append({"Wave": wave, "National dependent % (one rule, below 80)":
                     round(nat, 2),
                     "Provinces": int(len(pv)),
                     "Lowest province %": round(float(pv.min()), 2),
                     "Highest province %": round(float(pv.max()), 2),
                     "Between province range": round(float(pv.max() - pv.min()), 2),
                     "Between province SD": round(float(pv.std()), 3),
                     "Coefficient of variation": round(float(pv.std() / pv.mean()), 3)})
    disp = pd.DataFrame(disp)
    disp.to_csv(outw / "dispersion_by_wave.csv", index=False)
    print("    wrote waves/dispersion_by_wave.csv")
    rec("disp_cv_2018", float(disp.loc[disp.Wave == 2018,
                                       "Coefficient of variation"].iloc[0]), "")
    rec("disp_cv_2023", float(disp.loc[disp.Wave == 2023,
                                       "Coefficient of variation"].iloc[0]), "")

    # synthetic cohort. Those aged 60-64 in 2018 are aged 65-69 in 2023.
    sc = []
    for wave, ages, score100, w in [
            (2018, e[cfg["age"]].to_numpy(float), e["score_100"].to_numpy(float),
             e["w"].to_numpy(float)),
            (2023, d["age"].to_numpy(float), d["barthel"].to_numpy(float),
             d["w_final"].to_numpy(float))]:
        for lo, hi in [(60, 64), (65, 69), (70, 74), (75, 79), (80, 84), (85, 200)]:
            m = (ages >= lo) & (ages <= hi)
            if m.sum() < 50:
                continue
            sc.append({"Wave": wave,
                       "Age band": f"{lo}-{hi}" if hi < 200 else "85+",
                       "N": int(m.sum()),
                       "Dependent %": round(float((w[m] * (score100[m] < 80)).sum()
                                                  / w[m].sum() * 100), 2)})
    sc = pd.DataFrame(sc)
    sc.to_csv(outw / "synthetic_cohort.csv", index=False)
    print("    wrote waves/synthetic_cohort.csv")
    try:
        a = float(sc[(sc.Wave == 2018) & (sc["Age band"] == "60-64")]["Dependent %"].iloc[0])
        b = float(sc[(sc.Wave == 2023) & (sc["Age band"] == "65-69")]["Dependent %"].iloc[0])
        c = float(sc[(sc.Wave == 2018) & (sc["Age band"] == "65-69")]["Dependent %"].iloc[0])
        rec("cohort_6064_2018", a, "dependency at 60-64 in 2018")
        rec("cohort_6569_2023", b, "the same cohort five years later, aged 65-69 in 2023")
        rec("cohort_ageing_effect", round(b - a, 2),
            "change within the followed cohort, an age effect plus any period effect")
        rec("cohort_period_effect", round(b - c, 2),
            "difference between the 2023 65-69 band and the 2018 65-69 band, the period "
            "component at a fixed age")
    except Exception:
        pass

    # ---------------- Riskesdas 2013, a different instrument ---------------------
    c13 = WAVE_SOURCES[2013]
    s13 = Path(c13["path"])
    graded = {}
    if s13.exists():
        _, m13 = pyreadstat.read_sav(str(s13), metadataonly=True)
        L13 = dict(zip(m13.column_names, m13.column_labels))
        g13 = [c for c, lab in L13.items() if lab and GRADED_CUE in str(lab).lower()]
        df13, _ = pyreadstat.read_sav(str(s13), usecols=g13 + [c13["age"], c13["weight"]])
        x = df13[df13[c13["age"]] >= 60]
        graded[2013] = {"items": g13, "n_60plus_answering": int(x[g13].notna().any(axis=1).sum()),
                        "n_60plus": int(len(x))}
    # 2018 and 2023 both carry the graded battery in the file but do not put it to
    # people aged 60 and over. That is a structural absence, not missing data.
    _, m18b = pyreadstat.read_sav(str(src), metadataonly=True)
    L18b = dict(zip(m18b.column_names, m18b.column_labels))
    g18 = [c for c, lab in L18b.items() if lab and GRADED_CUE in str(lab).lower()]
    df18b, _ = pyreadstat.read_sav(str(src), usecols=g18 + [cfg["age"]])
    x18 = df18b[df18b[cfg["age"]] >= 60]
    graded[2018] = {"items": g18, "n_60plus_answering": int(x18[g18].notna().any(axis=1).sum()),
                    "n_60plus": int(len(x18))}
    graded[2023] = {"items": [f"D{i}" for i in range(21, 33)],
                    "n_60plus_answering": int(d[[f"D{i}" for i in range(21, 33)]]
                                              .notna().any(axis=1).sum()),
                    "n_60plus": len(d)}
    (outw / "graded_battery_universe.json").write_text(
        json.dumps(graded, indent=1, ensure_ascii=False))

    def state_of(instr, wave):
        return instr

    cov = []
    for name, per_wave in [
        ("Barthel activities of daily living, ten items",
         {2013: "Not in the questionnaire", 2018: "Collected", 2023: "Collected"}),
        ("Scale maximum for those ten items",
         {2013: "Not applicable", 2018: str(mx18), 2023: "100"}),
        ("Points printed inside the value labels",
         {2013: "Not applicable", 2018: "No", 2023: "Yes"}),
        ("Independence threshold used by the report",
         {2013: "Not applicable", 2018: "Full score only",
          2023: "80 per cent of the scale"}),
        ("Graded difficulty battery put to people aged 60 and over",
         {2013: f"Collected, {graded[2013]['n_60plus_answering']:,} answering"
                if 2013 in graded else "Source absent",
          2018: "In the questionnaire but not asked at this age"
                if graded[2018]["n_60plus_answering"] == 0
                else f"Collected, {graded[2018]['n_60plus_answering']:,}",
          2023: "In the questionnaire but not asked at this age"
                if graded[2023]["n_60plus_answering"] == 0
                else f"Collected, {graded[2023]['n_60plus_answering']:,}"}),
        ("Washington Group four level difficulty items",
         {2013: "Not in the questionnaire",
          2018: "Five level severity wording instead, not comparable",
          2023: "Collected"}),
        ("Primary caregiver item",
         {2013: "Not in the questionnaire", 2018: "Not in the questionnaire",
          2023: "Collected, severe and total dependency only"}),
        ("Wealth quintile in the released file",
         {2013: "Not released", 2018: "Not released", 2023: "Not released"}),
    ]:
        cov.append({"Indicator": name, "Riskesdas 2013": per_wave[2013],
                    "Riskesdas 2018": per_wave[2018], "SKI 2023": per_wave[2023]})
    pd.DataFrame(cov).to_csv(outw / "indicator_wave_coverage.csv", index=False)
    print("    wrote waves/indicator_wave_coverage.csv")
    rec("graded_2013_n", graded.get(2013, {}).get("n_60plus_answering", 0),
        "people aged 60 and over answering the graded difficulty battery in 2013")
    rec("graded_2018_n", graded[2018]["n_60plus_answering"],
        "people aged 60 and over answering the graded difficulty battery in 2018")
    rec("graded_2023_n", graded[2023]["n_60plus_answering"],
        "people aged 60 and over answering the graded difficulty battery in 2023")
    return comp


def household_base(d, xw):
    """The roster crosswalk record, and every household quantity on both bases."""
    save(pd.DataFrame([
        ["Interviewed people in the combined file", xw["people_interviewed"]],
        ["Interviewed people matched to a BLOK 4 row", xw["people_matched"]],
        ["Crosswalk agreement, household (%)", round(xw["agree_household_pct"], 3)],
        ["Crosswalk agreement, line number (%)", round(xw["agree_line_pct"], 3)],
        ["Crosswalk agreement, sex (%)", round(xw["agree_sex_pct"], 3)],
        ["Crosswalk agreement, age in years (%)", round(xw["agree_age_pct"], 3)],
        ["Crosswalk agreement, relationship to head (%)", round(xw["agree_relationship_pct"], 3)],
        ["Members listed on the BLOK 4 roster", xw["roster_members"]],
        ["Roster members not interviewed", xw["roster_not_interviewed"]],
        ["Households on the roster", xw["households"]],
        ["Roster household size equal to B3R1 (%)", round(xw["hh_size_equals_b3r1_pct"], 3)],
        ["Households whose roster size differs from B3R1", xw["hh_size_differs_n"]],
        ["Households whose interviewed rows fall short of B3R1 (%)",
         round(xw["hh_rows_short_of_b3r1_pct"], 2)],
        ["Roster members with a recorded age above 100", xw["roster_age_over_100"]],
    ], columns=["Measure", "Value"]), "results_roster_crosswalk.csv")
    for k, v in xw.items():
        rec(f"xw_{k}", v, "SKI 2023 roster crosswalk, BLOK 4 against the combined file")

    w = d["w_final"]
    def ws(mask, sub=None):
        m = np.ones(len(d), bool) if sub is None else sub.to_numpy()
        return float((w[m] * np.asarray(mask, float)[m]).sum() / w[m].sum() * 100)
    dep = d["dependent_any"] == 1
    rows = [["No co-resident aged 18 to 59, people aged 60+",
             ws(d["no_working_age_coresident_rows"]), ws(d["no_working_age_coresident"])],
            ["No co-resident aged 18 to 59, dependent people aged 60+",
             ws(d["no_working_age_coresident_rows"], dep), ws(d["no_working_age_coresident"], dep)],
            ["No co-resident aged 15 to 59, people aged 60+",
             np.nan, ws(d["n_wa_1559"] == 0)],
            ["Lives alone (B3R1 = 1), people aged 60+", ws(d["lives_alone"]), ws(d["lives_alone"])]]
    for t in ["Lives alone", "Older people only, two or more", "Older person with children only",
              "With working age adults"]:
        rows.append([f"Household type: {t}", ws(d["hh_type_rows"] == t), ws(d["hh_type"] == t)])
    hb = pd.DataFrame(rows, columns=["Measure", "Interviewed rows only (earlier build)",
                                     "Full BLOK 4 roster"])
    hb["Difference, percentage points"] = hb["Full BLOK 4 roster"] - \
        hb["Interviewed rows only (earlier build)"]
    save(hb.round(2), "results_household_base.csv")
    rec("nowa_1859_roster_pct", round(ws(d["no_working_age_coresident"]), 2),
        "weighted share of people aged 60+ with no co-resident aged 18 to 59, full roster")
    rec("nowa_1859_rows_pct", round(ws(d["no_working_age_coresident_rows"]), 2),
        "the same share counted from interviewed rows only, the earlier build's base")
    rec("nowa_1859_correction_pp", round(ws(d["no_working_age_coresident_rows"])
                                         - ws(d["no_working_age_coresident"]), 2),
        "percentage points the interviewed-rows base overstated the share")
    rec("dep_nowa_rows_pct", round(ws(d["no_working_age_coresident_rows"], dep), 2),
        "dependent people aged 60+ with no co-resident aged 18 to 59, interviewed rows only")
    rec("nowa_1559_roster_pct", round(ws(d["n_wa_1559"] == 0), 2),
        "no co-resident aged 15 to 59 on the full roster, AGE-A-04's definition, as a check")
    rec("lives_alone_pct", round(ws(d["lives_alone"]), 2),
        "weighted share of people aged 60+ in a household of one, B3R1")
    # Cited, not computed here: AGE-A-04 report of 2026-09-15, section B.6 and table B.6.1.
    for k, v, note in [
            ("cite_a04_ski_nowa1559", 45.3, "SKI 2023, no co-resident aged 15-59, people 60+"),
            ("cite_a04_susenas_nowa1559", 26.9, "Susenas March 2023, same definition"),
            ("cite_a04_ski_alone", 17.0, "SKI 2023, living alone, people 60+"),
            ("cite_a04_susenas_alone", 7.10, "Susenas March 2023, living alone, BPS published"),
            ("cite_a04_susenas_range_lo", 26.6, "Susenas March 2007-2023, lowest wave"),
            ("cite_a04_susenas_range_hi", 27.2, "Susenas March 2007-2023, highest wave")]:
        rec(k, v, "cited from AGE-A-04 (functional-limitation-household-support-ltc), report "
                  "of 2026-09-15, section B.6: " + note)


# ==================================================================================
# 6. MAIN
# ==================================================================================
def main():
    t0 = time.time()
    print("AGE-A-06 engine")
    print("  loading source")
    raw, meta = load()
    ro, ru = load_roster()
    comp, xw = roster_composition(raw, ro, ru)
    d, scoring = derive(raw[raw["B4K7THN"] >= 60].copy(), meta, comp)
    d = d[d[BARTHEL].notna().all(axis=1)].copy()
    print(f"  analytic sample {len(d):,} people aged 60 and over")

    if not PUBFILE.exists():
        raise SystemExit(f"ABORT: {PUBFILE} is missing; the anchor gate does not run without "
                         "the transcribed Tabel 8.17 and 8.18.")
    pub = {t["table"]: t for t in json.loads(PUBFILE.read_text())["tables"]}
    print(f"  loaded {len(pub)} published tables for the anchor gate")

    print("  anchor gate")
    anchor_gate(d, scoring, pub)
    household_base(d, xw)

    # The published "N Tertimbang" column of Tabel 8.18, quoted so that the prose
    # discussing what that column actually counts traces to a recorded value.
    for row in pub.get("8.18", {}).get("rows", []):
        lab = str(row.get("label", "")).strip()
        if lab in ("60 - 69", "70 - 79", "80+", "60-69", "70-79"):
            rec("published_N_col_" + lab.replace(" ", "").replace("-", "_").replace("+", "plus"),
                row.get("N"),
                f"the value printed in the N Tertimbang column of Tabel 8.18 for {lab}")

    d, items = analysis(d, scoring, meta)
    d = analysis_b(d, meta)
    d = analysis_c(d)
    d = analysis_d(d)
    d, prov = analysis_e(d, pub)
    d = analysis_f(d)
    d = analysis_g(d)
    d = analysis_h(d)
    analysis_waves(d)

    NUM["_meta"] = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "source": str(SRC), "roster_source": str(ROSTER_SRC),
                    "household_source": str(RUTA_SRC), "engine": Path(__file__).name,
                    "analytic_n": len(d)}
    (OUT / "_numbers.json").write_text(json.dumps(NUM, indent=1, ensure_ascii=False))
    print(f"  wrote _numbers.json with {len(NUM)-1} recorded values")
    print(f"done in {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
