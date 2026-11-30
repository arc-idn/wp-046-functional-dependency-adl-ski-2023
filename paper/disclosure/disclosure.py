"""Disclosure check for aggregate tables (deny by default).

A table is KEPT only when every rule below passes; anything the rules cannot verify is DROPPED.

R0  format: a CSV file (workbooks, JSON, RDS, images and other data files are dropped).
R1  no row-level columns (identifiers, names, dates of individual events) and at most 1,000 rows.
R2  no individual values (minimum or maximum columns) and no suppression markers (a table with blanked cells can
    leak them by subtraction).
R3  every count cell (any column that counts people, claims, visits or other units, or any integer column that is
    not a year, rank or code) is 10 or more; zero cells fail.
R4  every row that carries a number has a RAW count of PEOPLE in the same row (a column named for patients, members,
    persons, deaths or respondents with a raw or sample marker, e.g. raw_pts, n_pts, "Patients (sample)"), and that
    count is 10 or more. Rates, shares, means, costs and weighted estimates are kept only on such rows.
R5  shares: under either reading (the raw count as the share's denominator or as its numerator) the implied
    numerator and complement are 10 or more; 0% and 100% fail outside total rows and cumulative columns.
R6  differencing inside the table: total minus the sum of the other rows, and total minus each row, is 0 or 10 or
    more; without a total row, no two values of a count column differ by 1 to 9.
R1b (29 Nov 2026, after review) a text cell that states a count in words ("the three episodes of 2016") fails like
    one that states it in digits.
R7  differencing across tables (applied by check_repo): no count value of a kept table lies 1 to 9 away from a
    count value of another kept table of the same repository or from an integer printed in the paper.
"""
from __future__ import annotations

import csv
import io
import math
import re

ROW_LIMIT = 1000
THRESH = 10

ROWLEVEL = {"id", "nik", "noka", "psnoka", "nokapst", "pstv01", "pstv02", "fkp02", "fkl02", "fkl03", "nosep", "sep",
            "kartu", "dob", "birth", "birthdate", "tgl", "tanggal", "date", "datetime", "timestamp", "name", "nama",
            "address", "alamat", "phone", "email", "uuid"}
MAXMIN = {"max", "min", "maximum", "minimum", "p100", "p0", "largest", "smallest"}
ORDINAL = {"yr", "year", "years", "tahun", "ord", "order", "rank", "grank", "step", "row", "k", "idx", "seq", "no",
           "nr", "code", "icd", "icd3", "level", "lvl", "band", "grp", "group", "cat", "sort", "wave", "edition",
           "version", "month", "quarter", "week", "decile", "quintile", "page", "digits", "prec", "x", "y", "pos",
           "position", "tier", "stage", "panel", "col", "line", "ageband", "aband", "age", "from", "to", "start",
           "end", "kode", "bps", "kdprov", "kdkab", "id_prov", "time", "t", "kat", "kategori", "category",
           "period", "lag", "horizon", "order_", "sev", "severity", "class", "kelas"}
DERIVED = {"pct", "percent", "share", "prop", "proportion", "rate", "rates", "per", "ratio", "mean", "avg", "average",
           "median", "med", "cost", "costs", "idr", "bil", "billion", "juta", "million", "rp", "rupiah", "spend",
           "spending", "amount", "tariff", "price", "lo", "hi", "low", "high", "lower", "upper", "lcl", "ucl", "ci",
           "se", "sd", "var", "variance", "q1", "q3", "iqr", "p", "pval", "or", "hr", "rr", "irr", "aor", "beta",
           "coef", "est", "estimate", "index", "los", "cfr", "gap", "repr", "z", "score", "days", "cum", "surv",
           "std", "standardised", "standardized", "prev", "prevalence", "incidence", "mort", "readm", "value", "v",
           "diff", "change", "growth", "delta", "pp", "log", "elasticity", "effect", "contrib", "contribution",
           "per100k", "per1000", "per_1000", "observed", "expected", "oe", "smr", "sir", "odds", "risk", "pr",
           "excess", "lab", "label_value", "fmt", "pos_share", "weight", "kappa", "auc", "r2", "rsq", "tstat",
           "statistic", "chi", "chisq", "df", "wald", "conc", "ci_lo", "ci_hi", "mean_cost", "sum", "total_cost",
           "bed", "beddays", "bedday", "alos", "concentration", "gini", "theil", "slope", "intercept", "re30",
           "mort30", "surv1", "w_share", "x100", "pctl", "percentile", "quantile", "visits_pp", "pp_cost", "cpp"}
WEIGHTED = {"wt", "weighted", "w", "projected", "proj", "wsum", "posw", "genpop", "epi_w", "wgt", "estimated",
            "projection", "national", "scaled"}
RAWMARK = {"raw", "sample", "sampled", "unweighted", "unw", "crude", "n", "s_unw", "insample", "in_sample"}
PERSON = {"patients", "patient", "pts", "pt", "persons", "person", "people", "members", "member", "women", "woman",
          "men", "mothers", "mother", "children", "child", "infants", "infant", "babies", "newborns", "neonates",
          "respondents", "respondent", "individuals", "individual", "participants", "users", "peserta", "pasien",
          "orang", "deaths", "death", "died", "decedents", "cases", "case", "survivors", "elderly", "adults",
          "older", "girls", "boys", "pasangan", "ibu", "anak", "balita", "lansia"}
COUNTISH = {"n", "raw", "count", "counts", "cnt", "claims", "claim", "visits", "visit", "episodes", "episode",
            "admissions", "admission", "adm", "inp", "discharges", "disc", "events", "event", "records", "at_risk",
            "atrisk", "tot", "total", "freq", "frequency", "num", "numerator", "den", "denom", "denominator", "new",
            "igd", "fkrtl", "fktp", "pop", "population", "number", "rujukan", "kunjungan", "klaim", "jumlah"}
SUPPRESS = re.compile(r"^\s*(<\s*\d+|\*+|s|supp(ressed)?|n\s*<\s*\d+|x|\.\.|c|n/?p|withheld|redacted)\s*$", re.I)
TOTAL_LABEL = re.compile(r"^\s*(total|all\b|overall|indonesia|national|nasional|semua|jumlah|sum\b|grand total|"
                         r"all patients|all members|seluruh)", re.I)
NUMLIKE = re.compile(r"^\s*[-+]?(?=\.?\d)(\d{1,3}(,\d{3})+|\d*)(\.\d+)?([eE][-+]?\d+)?\s*%?\s*$")
EMBEDDED = re.compile(r"(?i)^\s*[-+]?\d+(?:\.\d+)?\s*[(\[]|\bn\s*=\s*\d|\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?\s*%|\(\s*\d+\s*\)|"
                      r"\b\d+\s+(?:sampled\s+|weighted\s+|raw\s+)?(?:patients?|people|persons?|members?|children|women|men|"
                      r"mothers?|deaths?|claims?|visits?|cases?|respondents?|admissions?|episodes?|records?|individuals?)\b"
                      r"|(?<!at least )(?<!at most )(?<!than )(?<!only one of )(?<!each )(?<!every )(?<!per )"
                      r"\b(?:one|two|three|four|five|six|seven|eight|nine|single)\s+(?:[\w-]+\s+){0,2}(?:patients?|people|"
                      r"persons?|members?|children|women|men|mothers?|deaths?|claims?|visits?|cases?|respondents?|"
                      r"admissions?|episodes?|records?|individuals?|operations?|procedures?|stays?|referrals?)\b")


def tokens(name: str) -> list[str]:
    s = name.lower().replace("%", " pct ")
    return re.findall(r"[a-z]+|\d+", s)


def parse_num(cell: str):
    c = cell.strip()
    if c == "" or c.upper() in ("NA", "NAN", "NULL", "NONE", "-", "INF", "-INF"):
        return None
    if not NUMLIKE.match(c):
        return "text"
    try:
        return float(c.replace(",", "").replace("%", "").strip())
    except ValueError:
        return "text"


def classify_column(name: str, nums: list, ntext: int) -> str:
    """Return one of: rowlevel, maxmin, label, ordinal, derived, weighted, verifier, count."""
    toks = tokens(name)
    tset = set(toks)
    low = name.strip().lower()
    numeric = [v for v in nums if isinstance(v, float)]
    if tset & ROWLEVEL or low.endswith("_id") or low.startswith("id_"):
        return "rowlevel"
    if tset & MAXMIN:
        return "maxmin"
    if not numeric:
        return "label"
    if ntext and len(numeric) < ntext:      # mostly text, a few numbers: a label column with stray numbers
        return "label_mixed"
    allint = all(abs(v - round(v)) < 1e-9 for v in numeric)
    if (tset & {"yr", "year", "years", "tahun"}) and all(1900 <= v <= 2100 for v in numeric):
        return "ordinal"
    if tset & DERIVED or "%" in name or "per 100" in low or "per 1" in low:
        return "derived"
    if tset & WEIGHTED:
        return "weighted"
    if (tset & PERSON) and (tset & RAWMARK or low.startswith("n_") or low.startswith("raw")):
        return "verifier"
    if tset and tset <= ORDINAL and allint:
        return "ordinal"
    if tset & COUNTISH or tset & PERSON:
        return "count"
    return "count" if allint else "derived"


def read_csv_text(text: str):
    try:
        rows = list(csv.reader(io.StringIO(text)))
    except csv.Error:
        return None
    rows = [r for r in rows if any(c.strip() for c in r)]
    return rows


def check_table(text: str, fname: str = "") -> dict:
    """Within-table rules R1-R6. Returns {ok, reasons, counts:[values], cols:{name:kind}}."""
    reasons: list[str] = []
    rows = read_csv_text(text)
    if rows is None or len(rows) < 2:
        return {"ok": False, "reasons": ["unreadable or empty"], "counts": [], "cols": {}}
    header, body = rows[0], rows[1:]
    if len(body) > ROW_LIMIT:
        return {"ok": False, "reasons": [f"{len(body)} rows: too granular to vet"], "counts": [], "cols": {}}
    width = len(header)
    body = [r + [""] * (width - len(r)) if len(r) < width else r[:width] for r in body]
    parsed = [[parse_num(c) for c in r] for r in body]
    kinds = {}
    for j, h in enumerate(header):
        col = [parsed[i][j] for i in range(len(body))]
        ntext = sum(1 for v in col if v == "text")
        kinds[j] = classify_column(h or f"col{j}", col, ntext)
    names = {j: header[j] for j in range(width)}
    # R1, R2
    for j, k in kinds.items():
        if k == "rowlevel":
            reasons.append(f"row-level column '{names[j]}'")
        if k == "maxmin":
            reasons.append(f"individual value column '{names[j]}'")
    for i, r in enumerate(body):
        for j, c in enumerate(r):
            if SUPPRESS.match(c) and kinds[j] not in ("label",):
                reasons.append(f"suppressed cell '{c.strip()}' in '{names[j]}'")
                break
        if reasons and reasons[-1].startswith("suppressed"):
            break
    label_cols = [j for j, k in kinds.items() if k in ("label", "label_mixed")]
    for j in label_cols:
        hit = next((body[i][j] for i in range(len(body)) if EMBEDDED.search(body[i][j] or "")), None)
        if hit is not None:
            reasons.append(f"numbers embedded in the text of '{names[j]}' cannot be verified")
            break
    first_label = label_cols[0] if label_cols else None
    total_rows = set()
    for i, r in enumerate(body):
        for j in label_cols:
            if TOTAL_LABEL.match(r[j] or ""):
                total_rows.add(i)
                break
    count_cols = [j for j, k in kinds.items() if k in ("count", "verifier")]
    verifier_cols = [j for j, k in kinds.items() if k == "verifier"]
    value_cols = [j for j, k in kinds.items() if k in ("derived", "weighted", "count", "verifier")]
    # R3
    for j in count_cols:
        for i in range(len(body)):
            v = parsed[i][j]
            if isinstance(v, float) and v < THRESH:
                reasons.append(f"count cell {v:g} < {THRESH} in '{names[j]}' (row {i + 2})")
                break
    # stray numbers inside label columns count as derived values
    mixed_numeric_rows = set()
    for j in label_cols:
        if kinds[j] == "label_mixed":
            for i in range(len(body)):
                if isinstance(parsed[i][j], float):
                    mixed_numeric_rows.add(i)
    # R4
    if value_cols or mixed_numeric_rows:
        if not verifier_cols:
            reasons.append("no raw count of people to verify the cells (rates, estimates or counts of other units only)")
        else:
            for i in range(len(body)):
                has_num = any(isinstance(parsed[i][j], float) for j in value_cols) or i in mixed_numeric_rows
                if not has_num:
                    continue
                vs = [parsed[i][j] for j in verifier_cols if isinstance(parsed[i][j], float)]
                if not vs or max(vs) < THRESH:
                    reasons.append(f"row {i + 2} has no raw count of people of {THRESH} or more")
                    break
    # R5 shares
    share_cols = [j for j, k in kinds.items() if k == "derived" and (set(tokens(names[j])) & {"pct", "percent", "share", "prop", "proportion", "cfr"} or "%" in names[j])
                  and not set(tokens(names[j])) & {"cum", "lo", "hi", "lower", "upper", "ci", "se", "change", "diff", "gap", "growth", "delta", "pp", "ratio"}]
    for j in share_cols:
        vals = [parsed[i][j] for i in range(len(body)) if isinstance(parsed[i][j], float)]
        if not vals:
            continue
        scale = 100.0 if max(abs(v) for v in vals) <= 1.0 and set(tokens(names[j])) & {"prop", "proportion", "share"} else 1.0
        bad = None
        for i in range(len(body)):
            p = parsed[i][j]
            if not isinstance(p, float):
                continue
            p *= scale
            if i in total_rows:
                continue
            if p <= 0 or p >= 100:
                if p == 100 and len(body) == 1:
                    continue
                bad = f"share {p:g}% in '{names[j]}' (row {i + 2}): a zero or complete cell"
                break
            vs = [parsed[i][k] for k in verifier_cols if isinstance(parsed[i][k], float)]
            if not vs:
                continue
            V = max(vs)
            num_a = V * p / 100.0
            comp_a = V * (100.0 - p) / 100.0
            comp_b = V * (100.0 / p - 1.0)
            if num_a < THRESH or comp_a < THRESH or comp_b < THRESH:
                bad = f"share {p:g}% with {V:g} people in '{names[j]}' (row {i + 2}) implies a cell under {THRESH}"
                break
        if bad:
            reasons.append(bad)
    # R6 differencing inside the table
    for j in count_cols:
        vals = [(i, parsed[i][j]) for i in range(len(body)) if isinstance(parsed[i][j], float)]
        tots = [v for i, v in vals if i in total_rows]
        others = [v for i, v in vals if i not in total_rows]
        hit = None
        if tots and others:
            for t in tots:
                rest = t - sum(others)
                if 0 < rest < THRESH:
                    hit = f"total minus the rows of '{names[j]}' leaves {rest:g}"
                for v in others:
                    if 0 < t - v < THRESH:
                        hit = f"total minus a row of '{names[j]}' leaves {t - v:g}"
                        break
        else:
            sv = sorted(set(v for _, v in vals))
            for a, b in zip(sv, sv[1:]):
                if 0 < b - a < THRESH:
                    hit = f"two values of '{names[j]}' differ by {b - a:g}"
                    break
        if hit:
            reasons.append(hit)
    counts = sorted({parsed[i][j] for j in count_cols for i in range(len(body)) if isinstance(parsed[i][j], float)})
    return {"ok": not reasons, "reasons": reasons, "counts": counts,
            "cols": {names[j]: kinds[j] for j in range(width)}}


def near(values: list[float], others: list[float]):
    """First pair (v, u) with 0 < |u - v| < THRESH, both lists sorted."""
    import bisect
    for v in values:
        k = bisect.bisect_left(others, v - THRESH + 1e-9)
        while k < len(others) and others[k] < v + THRESH:
            u = others[k]
            if 0 < abs(u - v) < THRESH:
                return v, u
            k += 1
    return None


def check_repo(tables: dict[str, str], paper_ints: list[float]) -> dict[str, dict]:
    """tables: {relpath: csv text}. Returns {relpath: result} with R7 applied across candidates and the paper."""
    res = {p: check_table(t, p) for p, t in tables.items()}
    cand = [p for p, r in res.items() if r["ok"]]
    paper = sorted(set(paper_ints))
    for p in cand:
        hit = near(res[p]["counts"], paper)
        if hit:
            res[p]["ok"] = False
            res[p]["reasons"].append(f"count {hit[0]:g} lies {abs(hit[1] - hit[0]):g} from {hit[1]:g} printed in the paper")
    cand2 = [p for p in cand if res[p]["ok"]]
    flagged = set()
    for a in cand2:
        others = sorted({v for b in cand2 if b != a for v in res[b]["counts"]})
        hit = near(res[a]["counts"], others)
        if hit:
            flagged.add(a)
            res[a]["reasons"].append(f"count {hit[0]:g} lies {abs(hit[1] - hit[0]):g} from {hit[1]:g} in another table")
    for a in flagged:
        res[a]["ok"] = False
    return res


def paper_integers(html: str) -> list[float]:
    """Integers of 10 or more printed in the paper's text (years written without separators are skipped)."""
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"&[a-z]+;|&#\d+;", " ", text)
    out = []
    for m in re.finditer(r"(?<![\d.,])(\d{1,3}(?:,\d{3})+|\d+)(?![\d]|[.,]\d)", text):
        s = m.group(1)
        v = float(s.replace(",", ""))
        if v < THRESH:
            continue
        if "," not in s and 1900 <= v <= 2100:
            continue
        out.append(v)
    return out
