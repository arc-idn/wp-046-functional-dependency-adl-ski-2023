#!/usr/bin/env python3
"""AGE-A-06 figures. Every figure is promoted from a table that already exists in
outputs/ and that stays beside it in the report as its companion, so the numbers remain
exact and citable while the shape becomes visible.

House rules encoded here: vector output only, at most four panels in a composite, y axes
that include zero, and a distinct grey state for data that is structurally absent rather
than zero or missing.

Imported by the QMD, where each function draws inline as SVG. Run directly to write the
same figures to outputs/figs/ as .svg for checking:

    python py/make_figs.py   (from analysis/)
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Patch

HERE = Path(__file__).resolve().parent          # analysis/py
OUT = HERE.parent / "outputs"                   # tables written by the engine
GEO = HERE.parent / "geo"                       # province boundaries (provinces.csv, id_prov.topo.json)

# ARC chart palette, ageing centre (navy-black lead, cerulean accent; the Global Long-Term Care palette): the heart-failure house palette via arc_mpl.palette().
# Named colours only: lead, tint, accent, cat (in order), age (ordered bands), seq (ramp), grey.
import arc_mpl  # ARC house style (flagship look): Arial, black x and y axes, no grid; py/arc_mpl.py
P = arc_mpl.palette("AGE-A-06")
LEAD, TINT, ACC, GREY = P["lead"], P["tint"], P["accent"], P["grey"]
CAT = P["cat"]
ABSENT = "#D9DFE6"
SEQ = LinearSegmentedColormap.from_list("arc_seq", P["seq"])
BAND_ORDER = ["Independent", "Mild", "Moderate", "Severe", "Total"]
BAND_COLOR = dict(zip(BAND_ORDER, P["age"]))
REF = "#444444"   # reference lines and annotations stay neutral


def _ink(colour):
    """White text on a dark fill, dark text on a pale one."""
    from matplotlib.colors import to_rgb
    r, g, b = to_rgb(colour)
    return "white" if 0.299 * r + 0.587 * g + 0.114 * b < 0.55 else "#223"


arc_mpl.apply()
plt.rcParams.update({"axes.axisbelow": True, "figure.dpi": 110})


def _t(ax, title, pad=8):
    import textwrap  # long titles wrap onto two lines so they stay inside the column
    ax.set_title("\n".join(textwrap.wrap(title, 58)), loc="left", fontfamily="serif", fontsize=11.5, pad=pad)


def _zero(ax, vals, pad=1.12):
    top = float(np.nanmax(vals)) if len(vals) else 1.0
    ax.set_ylim(0, max(top * pad, 1e-9))


def _read(name):
    return pd.read_csv(OUT / name)


# ---------------------------------------------------------------------------------
# A. the measure itself
# ---------------------------------------------------------------------------------
def fig_score_distribution():
    d = _read("results_score_distribution.csv")
    d = d[d["Weighted %"] > 0]
    fig, ax = plt.subplots(figsize=(7.0, 3.6))
    ax.bar(d["Score band"], d["Weighted %"], color=LEAD, width=0.82)
    ax.set_ylabel("Weighted % of people aged 60 and over")
    ax.set_xlabel("Barthel score")
    plt.setp(ax.get_xticklabels(), rotation=60, ha="right", fontsize=9)
    _zero(ax, d["Weighted %"])
    top = d.loc[d["Weighted %"].idxmax()]
    ax.annotate(f"{top['Weighted %']:.1f}% score the full 100",
                xy=(list(d["Score band"]).index(top["Score band"]), top["Weighted %"]),
                xytext=(-140, -14), textcoords="offset points", fontsize=10,
                color=REF, arrowprops=dict(arrowstyle="->", color=REF, lw=0.9))
    _t(ax, "The Barthel score is not distributed around its mean")
    fig.tight_layout()
    return fig


def fig_bands():
    d = _read("results_band_overall.csv")
    d["Dependency band"] = pd.Categorical(d["Dependency band"], BAND_ORDER, ordered=True)
    d = d.sort_values("Dependency band")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.0, 3.4),
                                 gridspec_kw={"width_ratios": [1, 1.35]})
    left = 0.0
    for _, r in d.iterrows():
        a1.barh([0], [r["Weighted %"]], left=left,
                color=BAND_COLOR[r["Dependency band"]], edgecolor="white", height=0.5)
        left += r["Weighted %"]
    a1.set_xlim(0, 100); a1.set_ylim(-0.5, 0.5); a1.set_yticks([])
    a1.set_xlabel("Weighted % of people aged 60 and over")
    a1.grid(axis="y", visible=False)
    a1.legend(handles=[Patch(facecolor=BAND_COLOR[b], label=b) for b in BAND_ORDER],
              ncol=3, fontsize=9, frameon=False, loc="upper center",
              bbox_to_anchor=(0.5, -0.35))
    _t(a1, "All five bands")
    dd = d[d["Dependency band"] != "Independent"]
    a2.bar(dd["Dependency band"].astype(str), dd["Weighted %"],
           color=[BAND_COLOR[b] for b in dd["Dependency band"]])
    for x, v in zip(range(len(dd)), dd["Weighted %"]):
        a2.text(x, v + 0.04, f"{v:.2f}", ha="center", fontsize=10)
    a2.set_ylabel("Weighted %")
    _zero(a2, dd["Weighted %"], 1.25)
    _t(a2, "The four dependent bands, at their own scale")
    fig.tight_layout()
    return fig


def fig_items():
    d = _read("results_items.csv").sort_values("Any dependency %")
    fig, ax = plt.subplots(figsize=(7.0, 4.2))
    y = np.arange(len(d))
    ax.barh(y, d["Any dependency %"], color=LEAD, height=0.62,
            label="Needs any help")
    ax.barh(y, d["Fully unable %"], color=ACC, height=0.62,
            label="Cannot do it at all")
    ax.errorbar(d["Any dependency %"], y,
                xerr=[d["Any dependency %"] - d["CI low"],
                      d["CI high"] - d["Any dependency %"]],
                fmt="none", ecolor="#334", elinewidth=0.8, capsize=2)
    ax.set_yticks(y); ax.set_yticklabels(d["Activity"])
    ax.set_xlabel("Weighted % of people aged 60 and over")
    ax.set_xlim(0, float(d["Any dependency %"].max()) * 1.15)
    ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, fontsize=10, loc="lower right")
    _t(ax, "Which activities fail first, and how far they fail")
    fig.tight_layout()
    return fig


def fig_item_by_band():
    d = _read("results_item_by_band.csv").set_index("Dependency band")
    acts = [c for c in d.columns if c != "N"]
    m = d.loc[BAND_ORDER, acts].to_numpy(float)
    fig, ax = plt.subplots(figsize=(7.0, 3.4))
    im = ax.imshow(m, cmap=SEQ, aspect="auto", vmin=0, vmax=100)
    ax.set_xticks(range(len(acts)))
    ax.set_xticklabels(acts, rotation=35, ha="right", fontsize=9.5)
    ax.set_yticks(range(len(BAND_ORDER))); ax.set_yticklabels(BAND_ORDER)
    for i in range(m.shape[0]):
        for j in range(m.shape[1]):
            ax.text(j, i, f"{m[i, j]:.0f}", ha="center", va="center", fontsize=9,
                    color="white" if m[i, j] > 55 else "#223")
    ax.grid(False)
    fig.colorbar(im, ax=ax, shrink=0.85, pad=0.015,
                 label="Weighted % needing help, within band")
    _t(ax, "The order in which activities are lost, read across the bands")
    fig.tight_layout()
    return fig


def fig_n_adl():
    d = _read("results_n_adl.csv")
    fig, ax = plt.subplots(figsize=(7.0, 3.2))
    ax.bar(d["Activities needing help"].astype(int).astype(str), d["Weighted %"],
           color=[GREY if v == 0 else LEAD for v in d["Activities needing help"]])
    for x, v in zip(range(len(d)), d["Weighted %"]):
        if v >= 0.1:
            ax.text(x, v + 0.4, f"{v:.1f}", ha="center", fontsize=9.5)
    ax.set_xlabel("Number of the ten activities needing help")
    ax.set_ylabel("Weighted %")
    _zero(ax, d["Weighted %"])
    _t(ax, "Most older people need help with none of the ten activities")
    fig.tight_layout()
    return fig


def fig_by_age():
    d = _read("results_by_age.csv")
    order = ["60-69", "70-79", "80-89", "90+"]
    d["age_band"] = pd.Categorical(d["age_band"], order, ordered=True)
    d = d.sort_values("age_band")
    fig, ax = plt.subplots(figsize=(7.0, 3.6))
    x = np.arange(len(d))
    ax.bar(x - 0.19, d["pct"], width=0.38, color=LEAD, label="Any dependency")
    ax.bar(x + 0.19, d["severe_pct"], width=0.38, color=ACC,
           label="Severe or total")
    ax.errorbar(x - 0.19, d["pct"],
                yerr=[d["pct"] - d["ci_lo"], d["ci_hi"] - d["pct"]], fmt="none",
                ecolor="#223", elinewidth=0.9, capsize=3)
    for xi, v in zip(x, d["pct"]):
        ax.text(xi - 0.19, v + 0.9, f"{v:.1f}", ha="center", fontsize=10)
    ax.set_xticks(x); ax.set_xticklabels(d["age_band"].astype(str))
    ax.set_ylabel("Weighted %"); ax.set_xlabel("Age band")
    _zero(ax, d["ci_hi"])
    ax.legend(frameon=False, fontsize=10)
    _t(ax, "Dependency by age, with design based intervals")
    fig.tight_layout()
    return fig


def fig_age_sex():
    d = _read("results_by_age_sex.csv")
    order = ["60-69", "70-79", "80-89", "90+"]
    fig, ax = plt.subplots(figsize=(7.0, 3.4))
    for sex, col in [("Male", LEAD), ("Female", ACC)]:
        s = d[d["sex"] == sex].set_index("age_band").reindex(order)
        ax.plot(order, s["pct"], marker="o", color=col, label=sex, lw=1.8)
        ax.fill_between(order, s["ci_lo"], s["ci_hi"], color=col, alpha=0.13)
    ax.set_ylabel("Weighted % dependent"); ax.set_xlabel("Age band")
    _zero(ax, d["ci_hi"])
    ax.legend(frameon=False, fontsize=10)
    _t(ax, "The sex gap in dependency widens with age")
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------------
# B. two instruments
# ---------------------------------------------------------------------------------
def fig_instrument_agreement():
    d = _read("results_instrument_agreement.csv")
    lab = {"Dependent on Barthel and disabled on Washington Group": "Both instruments",
           "Dependent on Barthel only": "Barthel only",
           "Disabled on Washington Group only": "Washington Group only"}
    d = d[d["Classification"] != "Neither"].copy()
    d["short"] = d["Classification"].map(lab)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.0, 3.3),
                                 gridspec_kw={"width_ratios": [1.1, 1]})
    a1.bar(d["short"], d["Weighted %"], color=CAT[:3])
    for x, v in zip(range(len(d)), d["Weighted %"]):
        a1.text(x, v + 0.08, f"{v:.2f}", ha="center", fontsize=10.5)
    a1.set_ylabel("Weighted % of people aged 60 and over")
    _zero(a1, d["Weighted %"], 1.2)
    _t(a1, "Who each instrument counts")
    wg = _read("results_wg_domains.csv")
    wg = wg[wg["Domain"] != "Any of the three"]
    a2.barh(wg["Domain"], wg["Severe difficulty or unable %"], color=LEAD, height=0.55)
    a2.errorbar(wg["Severe difficulty or unable %"], range(len(wg)),
                xerr=[wg["Severe difficulty or unable %"] - wg["CI low"],
                      wg["CI high"] - wg["Severe difficulty or unable %"]],
                fmt="none", ecolor="#223", elinewidth=0.8, capsize=2)
    a2.set_xlabel("Weighted %"); a2.grid(axis="y", visible=False)
    a2.set_xlim(0, float(wg["CI high"].max()) * 1.2)
    _t(a2, "Severe difficulty by domain")
    fig.tight_layout()
    return fig


def fig_wg_by_age():
    d = _read("results_wg_by_age.csv")
    order = ["60-69", "70-79", "80-89", "90+"]
    d["age_band"] = pd.Categorical(d["age_band"], order, ordered=True)
    d = d.sort_values("age_band")
    fig, ax = plt.subplots(figsize=(7.0, 3.4))
    ax.plot(d["age_band"].astype(str), d["pct"], marker="o", color=ACC, lw=1.9,
            label="Washington Group, severe difficulty in seeing, hearing or walking")
    ax.plot(d["age_band"].astype(str), d["barthel_dependent_pct"], marker="s",
            color=LEAD, lw=1.9, label="Barthel, score below 80")
    ax.set_ylabel("Weighted %"); ax.set_xlabel("Age band")
    _zero(ax, list(d["pct"]) + list(d["barthel_dependent_pct"]))
    ax.legend(frameon=False, fontsize=9.7)
    _t(ax, "The two instruments cross over with age")
    fig.tight_layout()
    return fig


def fig_internal_consistency():
    d = _read("results_internal_consistency.csv").sort_values(
        "Corrected item rest correlation")
    fig, ax = plt.subplots(figsize=(7.0, 3.5))
    ax.barh(d["Activity"], d["Corrected item rest correlation"], color=LEAD, height=0.6)
    ax.set_xlabel("Corrected item rest correlation")
    ax.set_xlim(0, 1); ax.grid(axis="y", visible=False)
    for y, v in zip(range(len(d)), d["Corrected item rest correlation"]):
        ax.text(v + 0.012, y, f"{v:.2f}", va="center", fontsize=10)
    _t(ax, "Every activity tracks the rest of the battery")
    fig.tight_layout()
    return fig


def fig_band_frames():
    d = _read("results_band_frames.csv")
    d["Band"] = pd.Categorical(d["Band"], BAND_ORDER, ordered=True)
    d = d.sort_values("Band")
    cols = [c for c in d.columns if c != "Band"]
    fig, ax = plt.subplots(figsize=(7.0, 3.4))
    x = np.arange(len(d))
    ax.bar(x - 0.2, d[cols[0]], width=0.4, color=LEAD, label=cols[0])
    ax.bar(x + 0.2, d[cols[1]], width=0.4, color=ACC, label=cols[1])
    ax.set_xticks(x); ax.set_xticklabels(d["Band"].astype(str))
    ax.set_ylabel("Weighted %")
    _zero(ax, list(d[cols[0]]) + list(d[cols[1]]))
    ax.legend(frameon=False, fontsize=9.5, loc="upper right")
    _t(ax, "The same ten answers, two threshold rules")
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------------
# C. comorbidity
# ---------------------------------------------------------------------------------
def fig_ncd():
    d = _read("results_ncd_prevalence.csv").sort_values("Dependent % among diagnosed")
    base = _read("results_case_definitions.csv")
    ref = float(base.loc[base["Definition"].str.startswith("Any dependency"),
                         "Weighted percent"].iloc[0])
    fig, ax = plt.subplots(figsize=(7.0, 4.0))
    y = np.arange(len(d))
    ax.hlines(y, ref, d["Dependent % among diagnosed"], color="#AAB2BC", lw=1.4)
    ax.scatter([ref] * len(d), y, color=GREY, s=42, zorder=3,
               label=f"Everyone aged 60 and over ({ref:.1f}%)")
    ax.scatter(d["Dependent % among diagnosed"], y, color=ACC, s=58, zorder=3,
               label="People with that diagnosis")
    for yi, (v, r) in enumerate(zip(d["Dependent % among diagnosed"],
                                    d["Ratio to the population figure"])):
        ax.text(v + 0.9, yi, f"{v:.1f}%  ({r:.1f}x)", va="center", fontsize=10)
    ax.set_yticks(y); ax.set_yticklabels(d["Condition"])
    ax.set_xlabel("Weighted % dependent, Barthel below 80")
    ax.set_xlim(0, float(d["Dependent % among diagnosed"].max()) * 1.3)
    ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, fontsize=10, loc="lower right")
    _t(ax, "Dependency carried by each diagnosis vs the population figure")
    fig.tight_layout()
    return fig


def fig_ncd_count():
    d = _read("results_dependency_by_ncd_count.csv")
    order = ["0", "1", "2", "3 or more"]
    d["ncd_group"] = pd.Categorical(d["ncd_group"], order, ordered=True)
    d = d.sort_values("ncd_group")
    fig, ax = plt.subplots(figsize=(7.0, 3.4))
    x = np.arange(len(d))
    ax.bar(x - 0.19, d["pct"], width=0.38, color=LEAD, label="Any dependency")
    ax.bar(x + 0.19, d["severe_pct"], width=0.38, color=ACC, label="Severe or total")
    ax.errorbar(x - 0.19, d["pct"],
                yerr=[d["pct"] - d["ci_lo"], d["ci_hi"] - d["pct"]], fmt="none",
                ecolor="#223", elinewidth=0.9, capsize=3)
    for xi, v in zip(x, d["pct"]):
        ax.text(xi - 0.19, v + 0.5, f"{v:.1f}", ha="center", fontsize=10)
    ax.set_xticks(x); ax.set_xticklabels(d["ncd_group"].astype(str))
    ax.set_xlabel("Number of diagnosed noncommunicable conditions")
    ax.set_ylabel("Weighted %")
    _zero(ax, d["ci_hi"])
    ax.legend(frameon=False, fontsize=10)
    _t(ax, "Dependency rises with the number of diagnoses")
    fig.tight_layout()
    return fig


def fig_ncd_by_band():
    d = _read("results_ncd_by_band.csv").set_index("Dependency band")
    cols = [c for c in d.columns if c != "N"]
    m = d.loc[BAND_ORDER, cols].to_numpy(float)
    fig, ax = plt.subplots(figsize=(7.0, 3.2))
    im = ax.imshow(m, cmap=SEQ, aspect="auto", vmin=0)
    ax.set_xticks(range(len(cols)))
    ax.set_xticklabels(cols, rotation=30, ha="right", fontsize=9.5)
    ax.set_yticks(range(len(BAND_ORDER))); ax.set_yticklabels(BAND_ORDER)
    for i in range(m.shape[0]):
        for j in range(m.shape[1]):
            ax.text(j, i, f"{m[i, j]:.0f}", ha="center", va="center", fontsize=9,
                    color="white" if m[i, j] > np.nanmax(m) * 0.6 else "#223")
    ax.grid(False)
    fig.colorbar(im, ax=ax, shrink=0.85, pad=0.015, label="Weighted % within band")
    _t(ax, "The diagnosis mix inside each dependency band")
    fig.tight_layout()
    return fig


def fig_srq():
    d = _read("results_srq_by_band.csv")
    d["band"] = pd.Categorical(d["band"], BAND_ORDER, ordered=True)
    d = d.sort_values("band")
    fig, ax = plt.subplots(figsize=(7.0, 3.3))
    ax.bar(d["band"].astype(str), d["pct"],
           color=[BAND_COLOR[b] for b in d["band"]], edgecolor="#8892A0", linewidth=0.6)
    ax.errorbar(range(len(d)), d["pct"],
                yerr=[d["pct"] - d["ci_lo"], d["ci_hi"] - d["pct"]], fmt="none",
                ecolor="#223", elinewidth=0.9, capsize=3)
    for x, v in zip(range(len(d)), d["pct"]):
        ax.text(x, v + 0.35, f"{v:.1f}", ha="center", fontsize=10)
    ax.set_ylabel("Weighted % screening positive, SRQ-20 cut point 6")
    ax.set_xlabel("Dependency band")
    _zero(ax, d["ci_hi"])
    _t(ax, "Mental emotional distress rises with dependency")
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------------
# D. care utilisation
# ---------------------------------------------------------------------------------
def fig_utilisation():
    d = _read("results_utilisation_by_band.csv")
    fig, ax = plt.subplots(figsize=(7.0, 4.2))
    for i, (_, r) in enumerate(d.iterrows()):
        vals = [r[b] for b in BAND_ORDER]
        ax.plot(BAND_ORDER, vals, marker="o", lw=1.7, ms=5,
                color=CAT[i % len(CAT)],
                label=r["Indicator"] if len(r["Indicator"]) < 55
                else r["Indicator"][:52] + "...")
    ax.set_ylabel("Weighted %"); ax.set_xlabel("Dependency band")
    _zero(ax, d[BAND_ORDER].to_numpy(float).ravel())
    ax.legend(frameon=False, fontsize=9.1, ncol=2, loc="upper center",
              bbox_to_anchor=(0.5, -0.3))
    _t(ax, "Care seeking falls as dependency deepens")
    fig.tight_layout()
    return fig


def fig_disease_control():
    d = _read("results_disease_control_by_band.csv")
    fig, ax = plt.subplots(figsize=(7.0, 3.8))
    x = np.arange(len(BAND_ORDER))
    for i, (_, r) in enumerate(d.iterrows()):
        vals = [r[b] for b in BAND_ORDER]
        ax.plot(x, vals, marker="o", lw=1.8, ms=5, color=CAT[i % len(CAT)],
                label=f"{r['Indicator']} (n={int(r['N in denominator']):,})")
    ax.set_xticks(x); ax.set_xticklabels(BAND_ORDER)
    ax.set_ylabel("Weighted % of those diagnosed")
    ax.set_xlabel("Dependency band")
    _zero(ax, d[BAND_ORDER].to_numpy(float).ravel())
    ax.legend(frameon=False, fontsize=9.5, loc="upper center", bbox_to_anchor=(0.5, -0.3),
              ncol=2)
    _t(ax, "Returning for review, among people already diagnosed")
    fig.tight_layout()
    return fig


def fig_household_facility():
    d = _read("results_household_facility_by_band.csv").set_index("Dependency band")
    cats = ["Puskesmas", "Clinic or private practice", "Hospital",
            "No facility used"]
    cols = CAT[:4]
    fig, ax = plt.subplots(figsize=(7.0, 3.4))
    bottom = np.zeros(len(BAND_ORDER))
    for c, col in zip(cats, cols):
        v = d.loc[BAND_ORDER, c].to_numpy(float)
        ax.bar(BAND_ORDER, v, bottom=bottom, color=col, label=c, edgecolor="white",
               linewidth=0.6)
        bottom += v
    ax.set_ylim(0, 100); ax.set_ylabel("Weighted % of households")
    ax.set_xlabel("Dependency band of the older household member")
    ax.legend(frameon=False, fontsize=9.5, ncol=4, loc="upper center",
              bbox_to_anchor=(0.5, -0.3))
    _t(ax, "The facility the household uses most, by the older member's dependency")
    fig.tight_layout()
    return fig


def fig_disability_services():
    d = _read("results_disability_services.csv")
    fig, ax = plt.subplots(figsize=(7.0, 3.2))
    x = np.arange(len(BAND_ORDER))
    for i, (_, r) in enumerate(d.iterrows()):
        ax.bar(x + (i - 0.5) * 0.38, [r[b] for b in BAND_ORDER], width=0.38,
               color=[LEAD, ACC][i],
               label=r["Indicator"].replace("Nearest ", "").capitalize())
    ax.set_xticks(x); ax.set_xticklabels(BAND_ORDER)
    ax.set_ylabel("Weighted % reporting the service exists")
    ax.set_xlabel("Dependency band")
    _zero(ax, d[BAND_ORDER].to_numpy(float).ravel())
    ax.legend(frameon=False, fontsize=9.5, ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.3))
    _t(ax, "Whether the nearest facility offers anything for people with disability")
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------------
# E. geography
# ---------------------------------------------------------------------------------
NAME_TO_GEO = {"DI Yogyakarta": "Daerah Istimewa Yogyakarta",
               "Kep. Bangka Belitung": "Kepulauan Bangka Belitung"}


def fig_choropleth():
    """Joined by province NAME, never by code. The topology and SKI 2023 use two
    different official code sets for the six Papua provinces (the topology has 91 for
    Papua Tengah where SKI 2023 has 91 for Papua Barat), so a code join would paint the
    wrong polygons without failing."""
    import geopandas as gpd
    g0 = gpd.read_file(GEO / "id_prov.topo.json")
    idx = pd.read_csv(GEO / "provinces.csv")
    g0 = g0.reset_index(names="topojson_idx").merge(idx, on="topojson_idx")
    d = _read("results_province.csv").copy()
    d["name"] = d["prov"].map(lambda v: NAME_TO_GEO.get(v, v))
    g = g0.merge(d[["name", "pct", "severe_pct"]], on="name", how="left")
    unmatched = int(g["pct"].isna().sum())
    fig, axes = plt.subplots(2, 1, figsize=(7.0, 8.4))
    for ax, col, title, lab in [
            (axes[0], "pct", "Any dependency, Barthel score below 80",
             "Weighted % of people aged 60 and over"),
            (axes[1], "severe_pct", "Severe or total dependency, Barthel below 40",
             "Weighted % of people aged 60 and over")]:
        vmin, vmax = float(g[col].min()), float(g[col].max())
        g.plot(ax=ax, column=col, cmap=SEQ, vmin=vmin, vmax=vmax,
               edgecolor="white", linewidth=0.45,
               missing_kwds={"color": ABSENT, "label": "no estimate"})
        ax.set_axis_off()
        ax.set_title(title, fontfamily="serif", fontsize=11.5, loc="left")
        sm = plt.cm.ScalarMappable(cmap=SEQ, norm=plt.Normalize(vmin=vmin, vmax=vmax))
        cb = fig.colorbar(sm, ax=ax, shrink=0.75, pad=0.01)
        cb.set_label(lab, fontsize=10); cb.ax.tick_params(labelsize=9.5)
    fig.suptitle(f"Functional dependency by province, SKI 2023 "
                 f"({len(g)-unmatched} of {len(g)} polygons carry an estimate)",
                 fontfamily="serif", fontsize=13)
    fig.tight_layout()
    return fig


def fig_province_rank():
    d = _read("results_province.csv").sort_values("pct")
    fig, ax = plt.subplots(figsize=(7.0, 7.2))
    y = np.arange(len(d))
    nat = 5.02
    ax.hlines(y, d["ci_lo"], d["ci_hi"], color="#AAB2BC", lw=1.3)
    ax.scatter(d["pct"], y, s=34,
               color=[ACC if v > nat else LEAD for v in d["pct"]], zorder=3)
    ax.axvline(nat, color=REF, lw=1.3, ls="--")
    ax.text(nat, len(d) + 0.5, f"national {nat:.2f}%", color=REF, fontsize=10,
            ha="center")
    ax.set_yticks(y); ax.set_yticklabels(d["prov"], fontsize=9.5)
    ax.set_xlabel("Weighted % dependent, with design based interval")
    ax.set_xlim(0, float(d["ci_hi"].max()) * 1.06)
    ax.grid(axis="y", visible=False)
    _t(ax, "Provinces ranked, and how wide the intervals are where samples are small")
    fig.tight_layout()
    return fig


def fig_variance_partition():
    d = _read("results_variance_partition.csv")
    fig, ax = plt.subplots(figsize=(7.0, 3.0))
    left = 0.0
    cols = CAT[:3]
    for (_, r), c in zip(d.iterrows(), cols):
        ax.barh([0], [r["Share of variance %"]], left=left, color=c, height=0.45,
                edgecolor="white")
        if r["Share of variance %"] > 3:
            ax.text(left + r["Share of variance %"] / 2, 0,
                    f"{r['Share of variance %']:.1f}%", ha="center", va="center",
                    fontsize=10.5, color=_ink(c))
        left += r["Share of variance %"]
    ax.set_xlim(0, 100); ax.set_ylim(-0.4, 0.4); ax.set_yticks([])
    ax.set_xlabel("Share of the total variance in individual dependency")
    ax.grid(axis="y", visible=False)
    fig.legend(handles=[Patch(facecolor=c, label=l)
                        for c, l in zip(cols, d["Level"])],
               ncol=3, fontsize=9.5, frameon=False, loc="lower center")
    _t(ax, "Almost all of the variation in dependency sits between people, not places")
    fig.tight_layout(rect=(0, 0.14, 1, 1))
    return fig


# ---------------------------------------------------------------------------------
# F. informal care
# ---------------------------------------------------------------------------------
def fig_caregiver():
    d = _read("results_caregiver.csv")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.0, 3.4),
                                 gridspec_kw={"width_ratios": [1.25, 1]})
    cols = CAT[:5]
    a1.barh(d["Primary caregiver"][::-1], d["Weighted %"][::-1], color=cols[::-1],
            height=0.6)
    for y, v in zip(range(len(d)), d["Weighted %"][::-1]):
        a1.text(v + 1.2, y, f"{v:.1f}%", va="center", fontsize=10)
    a1.set_xlabel("Weighted % of people in the severe or total bands")
    a1.set_xlim(0, 100); a1.grid(axis="y", visible=False)
    _t(a1, "Who provides the care")
    hh = _read("results_carer_by_hhtype.csv").sort_values("pct")
    a2.barh(hh["hh_type"], hh["pct"], color=LEAD, height=0.55)
    a2.errorbar(hh["pct"], range(len(hh)),
                xerr=[hh["pct"] - hh["ci_lo"], hh["ci_hi"] - hh["pct"]], fmt="none",
                ecolor="#223", elinewidth=0.8, capsize=2)
    a2.set_xlabel("Weighted % with no carer")
    a2.set_xlim(0, float(hh["ci_hi"].max()) * 1.15)
    a2.grid(axis="y", visible=False)
    a2.tick_params(labelsize=9)
    _t(a2, "No carer, by household type")
    fig.tight_layout(w_pad=2)
    return fig


def fig_nocarer_profile():
    d = _read("results_nocarer_profile.csv").set_index("Group")
    cols = [c for c in d.columns if c not in ("N", "Mean Barthel score")]
    fig, ax = plt.subplots(figsize=(7.0, 3.8))
    y = np.arange(len(cols))
    ax.barh(y - 0.19, d.loc["No carer", cols].to_numpy(float), height=0.38,
            color=ACC, label=f"No carer (n={int(d.loc['No carer','N'])})")
    ax.barh(y + 0.19, d.loc["Has a carer", cols].to_numpy(float), height=0.38,
            color=LEAD, label=f"Has a carer (n={int(d.loc['Has a carer','N'])})")
    ax.set_yticks(y); ax.set_yticklabels([c.replace(" %", "") for c in cols], fontsize=10)
    ax.set_xlabel("Weighted % within group")
    ax.set_xlim(0, 100); ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, fontsize=10, loc="lower right")
    _t(ax, "How the group with no carer differs from the group that has one")
    fig.tight_layout()
    return fig


def fig_household_base():
    """The household quantities counted two ways: from the interviewed members of each
    household, the earlier base, and from the full BLOK 4 roster. Living alone is read from
    B3R1 and is identical on both, so its duplicate row is not drawn."""
    d = _read("results_household_base.csv")
    a_col, b_col = "Interviewed rows only (earlier build)", "Full BLOK 4 roster"
    d = d[d[a_col].notna() & ~d["Measure"].str.startswith("Lives alone (B3R1")].iloc[::-1]
    labs = [m.replace("Household type: ", "Household: ")
             .replace("No co-resident aged 18 to 59, people aged 60+",
                      "No co-resident aged 18-59, all aged 60+")
             .replace("No co-resident aged 18 to 59, dependent people aged 60+",
                      "No co-resident aged 18-59, the dependent")
            for m in d["Measure"]]
    y = np.arange(len(d))
    fig, ax = plt.subplots(figsize=(7.0, 3.8))
    ax.barh(y + 0.19, d[a_col], height=0.38, color=GREY, label="Interviewed members only")
    ax.barh(y - 0.19, d[b_col], height=0.38, color=LEAD, label="Full household roster")
    for yy, a, b in zip(y, d[a_col], d[b_col]):
        ax.text(a + 0.6, yy + 0.19, f"{a:.2f}", va="center", fontsize=9.5)
        ax.text(b + 0.6, yy - 0.19, f"{b:.2f}", va="center", fontsize=9.5)
    ax.set_yticks(y); ax.set_yticklabels(labs, fontsize=10)
    ax.set_xlabel("Weighted % of people aged 60 and over (second row: of the dependent)")
    ax.set_xlim(0, float(d[[a_col, b_col]].max().max()) * 1.45)
    ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, fontsize=10, loc="center right")
    _t(ax, "The full roster lowers the share of older people with no working-age co-resident")
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------------
# G. social determinants
# ---------------------------------------------------------------------------------
def fig_concentration_curve():
    d = _read("results_concentration_curve.csv")
    eq = _read("results_equity_ci.csv")
    ci = float(eq.loc[eq["Outcome"].str.startswith("Any dependency"),
                      "Concentration index"].iloc[0])
    cis = float(eq.loc[eq["Outcome"].str.startswith("Severe"),
                       "Concentration index"].iloc[0])
    fig, ax = plt.subplots(figsize=(6.4, 6.0))
    ax.plot([0, 1], [0, 1], color="#8892A0", ls="--", lw=1.1,
            label="Line of equality")
    ax.plot(d["Cumulative population share"], d["Cumulative share of dependency"],
            color=LEAD, lw=2.0, label=f"Any dependency, index {ci:+.4f}")
    ax.plot(d["Cumulative population share"],
            d["Cumulative share of severe or total dependency"],
            color=ACC, lw=2.0, label=f"Severe or total, index {cis:+.4f}")
    ax.fill_between(d["Cumulative population share"],
                    d["Cumulative population share"],
                    d["Cumulative share of dependency"], color=LEAD, alpha=0.09)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    ax.set_xlabel("Cumulative share of people, ranked from least to most educated")
    ax.set_ylabel("Cumulative share of dependency")
    ax.legend(frameon=False, fontsize=10, loc="upper left")
    ax.set_aspect("equal")
    _t(ax, "The curve sits above equality, so dependency is carried\nby the less educated")
    fig.tight_layout()
    return fig


def fig_edu_urban():
    d = _read("results_edu_urban.csv")
    fig, ax = plt.subplots(figsize=(7.0, 3.6))
    x = np.arange(len(d))
    ax.bar(x - 0.19, d["Urban"], width=0.38, color=LEAD, label="Urban")
    ax.bar(x + 0.19, d["Rural"], width=0.38, color=ACC, label="Rural")
    ax.set_xticks(x)
    ax.set_xticklabels(d["Education"], rotation=25, ha="right", fontsize=9.5)
    ax.set_ylabel("Weighted % dependent")
    _zero(ax, list(d["Urban"].dropna()) + list(d["Rural"].dropna()))
    ax.legend(frameon=False, fontsize=10)
    _t(ax, "The education gradient runs in both town and country")
    fig.tight_layout()
    return fig


def fig_subpop():
    d = _read("results_subpop_profiles.csv").sort_values("Dependent %")
    fig, ax = plt.subplots(figsize=(7.0, 4.2))
    y = np.arange(len(d))
    col = [GREY if "Whole population" in s else LEAD for s in d["Sub population"]]
    ax.barh(y, d["Dependent %"], color=col, height=0.6, label="Any dependency")
    ax.barh(y, d["Severe or total %"], color=ACC, height=0.6,
            label="Severe or total")
    for yi, v in zip(y, d["Dependent %"]):
        ax.text(v + 0.5, yi, f"{v:.1f}", va="center", fontsize=10)
    ax.set_yticks(y); ax.set_yticklabels(d["Sub population"], fontsize=10)
    ax.set_xlabel("Weighted % of that sub population")
    ax.set_xlim(0, float(d["Dependent %"].max()) * 1.18)
    ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, fontsize=10, loc="lower right")
    _t(ax, "Which groups carry the dependency")
    fig.tight_layout()
    return fig


def fig_insurance():
    d = _read("results_insurance_profile.csv").sort_values("Dependent %")
    fig, ax = plt.subplots(figsize=(7.0, 3.2))
    x = np.arange(len(d))
    ax.bar(x - 0.19, d["Dependent %"], width=0.38, color=LEAD, label="Any dependency")
    ax.bar(x + 0.19, d["Two or more conditions %"], width=0.38, color=ACC,
           label="Two or more diagnosed conditions")
    ax.set_xticks(x)
    ax.set_xticklabels(d["Coverage"], rotation=20, ha="right", fontsize=9.5)
    ax.set_ylabel("Weighted %")
    _zero(ax, list(d["Dependent %"]) + list(d["Two or more conditions %"]))
    ax.legend(frameon=False, fontsize=10)
    _t(ax, "Dependency and diagnosis by the coverage people hold")
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------------
# H. robustness, waves, coverage
# ---------------------------------------------------------------------------------
def fig_sensitivity():
    d = _read("results_sensitivity.csv").sort_values("Weighted %")
    base = d[d["Specification"].str.startswith("Published rule, dependency")]
    fig, ax = plt.subplots(figsize=(7.0, 3.6))
    y = np.arange(len(d))
    ax.hlines(y, 0, d["Weighted %"], color="#C6CCD4", lw=1.2)
    ax.scatter(d["Weighted %"], y, s=52,
               color=[ACC if s.startswith("Published rule, dependency below 80")
                      else LEAD for s in d["Specification"]], zorder=3)
    for yi, v in zip(y, d["Weighted %"]):
        ax.text(v + 0.3, yi, f"{v:.2f}", va="center", fontsize=10)
    ax.set_yticks(y); ax.set_yticklabels(d["Specification"], fontsize=9.5)
    ax.set_xlabel("Weighted % of people aged 60 and over judged dependent")
    ax.set_xlim(0, float(d["Weighted %"].max()) * 1.15)
    ax.grid(axis="y", visible=False)
    if len(base):
        ax.axvline(float(base["Weighted %"].iloc[0]), color=REF, lw=1.1, ls="--")
    _t(ax, "The whole specification band, not a preferred rule")
    fig.tight_layout()
    return fig


def fig_anchor():
    a = json.loads((OUT / "anchor.json").read_text())
    rows = [x for x in a["anchors"] if x["unit"] == "pct" and not x["held_out"]]
    pub = np.array([r["published"] for r in rows], float)
    rep = np.array([r["reproduced"] for r in rows], float)
    held = [x for x in a["anchors"] if x["held_out"]]
    fig, ax = plt.subplots(figsize=(6.6, 6.2))
    lim = [0, 100]
    ax.plot(lim, lim, color="#8892A0", ls="--", lw=1.1, label="Exact reproduction")
    ax.scatter(pub, rep, s=26, color=LEAD, alpha=0.75,
               label=f"Reproduced from the microdata (n={len(rows)})")
    for h in held:
        ax.scatter([h["published"]], [0], s=54, color=ABSENT, edgecolor="#8892A0",
                   zorder=3)
    ax.text(60, 4, f"{len(held)} anchors held outside the gate\n"
                   "(no released variable can reproduce them)",
            fontsize=9.5, color="#5A6472")
    ax.set_xlim(*lim); ax.set_ylim(*lim)
    ax.set_xlabel("Published value, Laporan SKI 2023")
    ax.set_ylabel("Reproduced from the microdata")
    ax.set_aspect("equal")
    ax.legend(frameon=False, fontsize=10, loc="upper left")
    _t(ax, "Every gated anchor lands on the line")
    fig.tight_layout()
    return fig


def fig_wave_rules():
    d = _read("waves/band_rule_comparison.csv")
    piv = d.pivot(index="Wave", columns="Band rule", values="Independent %")
    own = [float(piv.loc[2018, "Riskesdas 2018 rule, independent only at the full score"]),
           float(piv.loc[2023, "SKI 2023 rule, independent at 80 or more out of 100"])]
    like = [float(piv.loc[2018, "SKI 2023 rule, independent at 80 or more out of 100"]),
            float(piv.loc[2023, "SKI 2023 rule, independent at 80 or more out of 100"])]
    fig, ax = plt.subplots(figsize=(7.0, 3.8))
    x = [2018, 2023]
    ax.plot(x, own, marker="o", ms=8, lw=2.2, color=ACC,
            label="Each wave read under its own printed rule")
    ax.plot(x, like, marker="s", ms=8, lw=2.2, color=LEAD,
            label="One rule applied to both waves")
    for xi, v in zip(x, own):
        ax.annotate(f"{v:.2f}%", (xi, v), textcoords="offset points", xytext=(0, -16),
                    ha="center", fontsize=10.5, color=ACC)
    for xi, v in zip(x, like):
        ax.annotate(f"{v:.2f}%", (xi, v), textcoords="offset points", xytext=(0, 10),
                    ha="center", fontsize=10.5, color=LEAD)
    ax.set_xticks(x); ax.set_xticklabels(["Riskesdas 2018", "SKI 2023"])
    ax.set_ylabel("Weighted % called independent")
    ax.set_ylim(0, 100)
    ax.legend(frameon=False, fontsize=10, loc="lower right")
    _t(ax, "Most of the apparent improvement is the threshold moving, not function", pad=18)
    fig.tight_layout()
    return fig


def fig_synthetic_cohort():
    d = _read("waves/synthetic_cohort.csv")
    order = ["60-64", "65-69", "70-74", "75-79", "80-84", "85+"]
    fig, ax = plt.subplots(figsize=(7.0, 3.8))
    for wave, col, mk in [(2018, LEAD, "o"), (2023, ACC, "s")]:
        s = d[d["Wave"] == wave].set_index("Age band").reindex(order)
        ax.plot(order, s["Dependent %"], marker=mk, lw=1.9, color=col,
                label=f"{'Riskesdas 2018' if wave == 2018 else 'SKI 2023'}, one rule")
    a = d[(d.Wave == 2018) & (d["Age band"] == "60-64")]["Dependent %"]
    b = d[(d.Wave == 2023) & (d["Age band"] == "65-69")]["Dependent %"]
    if len(a) and len(b):
        ax.annotate("", xy=(1, float(b.iloc[0])), xytext=(0, float(a.iloc[0])),
                    arrowprops=dict(arrowstyle="->", color=REF, lw=2.0))
        ax.text(0.5, (float(a.iloc[0]) + float(b.iloc[0])) / 2 + 4.5,
                "the same cohort, five years on", color=REF, fontsize=10,
                ha="center")
    ax.set_ylabel("Weighted % dependent, Barthel below 80")
    ax.set_xlabel("Age band")
    _zero(ax, d["Dependent %"])
    ax.legend(frameon=False, fontsize=10)
    _t(ax, "Age and period separated by following age bands across the two waves")
    fig.tight_layout()
    return fig


def fig_dispersion():
    d = _read("waves/dispersion_by_wave.csv")
    fig, ax = plt.subplots(figsize=(7.0, 3.4))
    x = np.arange(len(d))
    for i, (_, r) in enumerate(d.iterrows()):
        ax.vlines(i, r["Lowest province %"], r["Highest province %"], color=TINT, lw=8,
                  alpha=0.55)
        ax.scatter([i], [r["National dependent % (one rule, below 80)"]], s=70,
                   color=LEAD, zorder=3)
        ax.text(i + 0.13, r["Highest province %"], f"highest {r['Highest province %']:.1f}",
                fontsize=9.5, va="center")
        ax.text(i + 0.13, r["Lowest province %"], f"lowest {r['Lowest province %']:.1f}",
                fontsize=9.5, va="center")
        ax.text(i + 0.13, r["National dependent % (one rule, below 80)"],
                f"national {r['National dependent % (one rule, below 80)']:.1f}",
                fontsize=9.5, va="center", color=LEAD)
    ax.set_xticks(x); ax.set_xticklabels([f"Riskesdas {int(w)}" if w == 2018
                                          else f"SKI {int(w)}" for w in d["Wave"]])
    ax.set_xlim(-0.5, len(d) - 0.1)
    ax.set_ylabel("Weighted % dependent")
    _zero(ax, d["Highest province %"], 1.2)
    _t(ax, "Provinces spread further apart in 2023 than in 2018")
    fig.tight_layout()
    return fig


# The figure shows a short token per cell; the companion table beside it in the report
# carries the full wording. A cell whose content is structurally absent gets the reserved
# grey, so it can never be read as a value.
SHORT = {
    "Collected": ("Asked", LEAD),
    "In the questionnaire but not asked at this age": ("In the form, not asked here", ABSENT),
    "Not in the questionnaire": ("Not in the form", "#EDEFF2"),
    "Not collected at this age": ("Not asked here", ABSENT),
    "Not released": ("Not released", "#EDEFF2"),
    "Not applicable": ("n/a", "#EDEFF2"),
    "Five level severity wording instead, not comparable": ("Different wording", TINT),
    "Collected, severe and total dependency only": ("Asked, severest only", LEAD),
}


def _cell(v):
    """Return (display token, colour) for one cell."""
    s = str(v).strip()
    if s in SHORT:
        return SHORT[s]
    if s.startswith("Collected,"):
        return (s.replace("Collected, ", "Asked, ").replace(" answering", ""), LEAD)
    if s.startswith("Collected"):
        return ("Asked", LEAD)
    return (s, TINT)


def _tilegrid(df, label_col, value_cols, title, legend):
    fig, ax = plt.subplots(figsize=(6.6, 0.5 * len(df) + 2.4))
    for j, c in enumerate(value_cols):
        for i, v in enumerate(df[c]):
            token, colour = _cell(v)
            ax.add_patch(plt.Rectangle((j, len(df) - i - 1), 0.96, 0.9,
                                       facecolor=colour, edgecolor="white",
                                       linewidth=1.6))
            ax.text(j + 0.48, len(df) - i - 0.55, __import__("textwrap").fill(str(token), 17), ha="center", va="center",
                    fontsize=9, color=_ink(colour), linespacing=1.05)
    ax.set_xlim(0, len(value_cols)); ax.set_ylim(0, len(df))
    ax.set_xticks([j + 0.48 for j in range(len(value_cols))])
    ax.set_xticklabels(value_cols, fontsize=10.5)
    ax.set_yticks([len(df) - i - 0.55 for i in range(len(df))])
    ax.set_yticklabels(["\n".join(__import__("textwrap").wrap(str(t), 40)) for t in df[label_col]], fontsize=9.7)
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.tick_params(length=0)
    ax.legend(handles=[Patch(facecolor=c, label=l) for l, c in legend],
              ncol=2, fontsize=9.5, frameon=False, loc="upper center",
              bbox_to_anchor=(0.5, -0.04 - 1.0 / len(df)))
    _t(ax, title)
    fig.tight_layout()
    return fig


LEGEND_STATES = [("Asked of this age group", LEAD),
                 ("In the questionnaire, not asked of this age group", ABSENT),
                 ("Not in the questionnaire, or not released", "#EDEFF2"),
                 ("Present but not comparable", TINT)]


def fig_coverage_60plus():
    d = _read("results_instrument_coverage.csv").copy()
    d["State at 60 and over"] = d["State"]
    return _tilegrid(d, "Instrument",
                     ["Questionnaire universe", "State at 60 and over"],
                     "Four instruments in the disability chapter are never put to "
                     "people aged 60 and over",
                     LEGEND_STATES[:3])


def fig_wave_coverage():
    d = _read("waves/indicator_wave_coverage.csv")
    return _tilegrid(d, "Indicator",
                     ["Riskesdas 2013", "Riskesdas 2018", "SKI 2023"],
                     "What each wave actually asked people aged 60 and over",
                     LEGEND_STATES)


def fig_ecological():
    d = _read("results_ecological_check.csv")
    ind = float(d.loc[d["Estimate"].str.startswith("Record level"), "Risk ratio"].iloc[0])
    eco = float(d.loc[d["Estimate"].str.startswith("District level"),
                      "Risk ratio"].iloc[0])
    lo = float(d.loc[d["Estimate"].str.contains("2.5th"), "Risk ratio"].iloc[0])
    hi = float(d.loc[d["Estimate"].str.contains("97.5th"), "Risk ratio"].iloc[0])
    mean = float(d.loc[d["Estimate"].str.contains("mean of 200"), "Risk ratio"].iloc[0])
    fig, ax = plt.subplots(figsize=(7.0, 2.9))
    ax.axvspan(lo, hi, color=ABSENT, alpha=0.75,
               label="Within province placebo, 200 shuffles")
    ax.axvline(1.0, color="#8892A0", ls="--", lw=1.1)
    ax.scatter([ind], [1], s=90, color=LEAD, zorder=3)
    ax.scatter([eco], [0], s=90, color=ACC, zorder=3)
    ax.scatter([mean], [0], s=50, color="#8892A0", marker="x", zorder=3)
    ax.text(ind, 1.22, f"record level {ind:.2f}", ha="center", fontsize=10.5, color=LEAD)
    ax.text(eco, -0.28, f"district level {eco:.2f}", ha="center", fontsize=10.5,
            color=ACC)
    ax.set_yticks([0, 1])
    ax.set_yticklabels(["District level join", "Record level link"], fontsize=10.5)
    ax.set_ylim(-0.6, 1.6)
    ax.set_xlabel("Risk ratio for dependency, low education vs the rest")
    ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, fontsize=10, loc="lower right")
    _t(ax, "The district level version sits inside its own placebo range")
    fig.tight_layout()
    return fig


def fig_nonresponse():
    d = _read("results_item_nonresponse.csv").sort_values("Item non response %")
    fig, ax = plt.subplots(figsize=(7.0, 4.4))
    ax.barh(d["Variable"], d["Item non response %"],
            color=[ACC if v > 1 else LEAD for v in d["Item non response %"]],
            height=0.62)
    for y, v in zip(range(len(d)), d["Item non response %"]):
        ax.text(v + 0.06, y, f"{v:.2f}", va="center", fontsize=9.5)
    ax.set_xlabel("Item non response, % of the 97,339 analysed")
    ax.set_xlim(0, max(float(d["Item non response %"].max()) * 1.2, 1))
    ax.grid(axis="y", visible=False)
    ax.tick_params(labelsize=9.5)
    _t(ax, "Item non response, where the instrument is answered at all")
    fig.tight_layout()
    return fig


ALL = {
    "score_distribution": fig_score_distribution, "bands": fig_bands,
    "items": fig_items, "item_by_band": fig_item_by_band, "n_adl": fig_n_adl,
    "by_age": fig_by_age, "age_sex": fig_age_sex,
    "instrument_agreement": fig_instrument_agreement, "wg_by_age": fig_wg_by_age,
    "internal_consistency": fig_internal_consistency, "band_frames": fig_band_frames,
    "ncd": fig_ncd, "ncd_count": fig_ncd_count, "ncd_by_band": fig_ncd_by_band,
    "srq": fig_srq, "utilisation": fig_utilisation,
    "disease_control": fig_disease_control, "household_facility": fig_household_facility,
    "disability_services": fig_disability_services, "choropleth": fig_choropleth,
    "province_rank": fig_province_rank, "variance_partition": fig_variance_partition,
    "caregiver": fig_caregiver, "nocarer_profile": fig_nocarer_profile,
    "concentration_curve": fig_concentration_curve, "edu_urban": fig_edu_urban,
    "subpop": fig_subpop, "household_base": fig_household_base, "insurance": fig_insurance, "sensitivity": fig_sensitivity,
    "anchor": fig_anchor, "wave_rules": fig_wave_rules,
    "synthetic_cohort": fig_synthetic_cohort, "dispersion": fig_dispersion,
    "coverage_60plus": fig_coverage_60plus, "wave_coverage": fig_wave_coverage,
    "ecological": fig_ecological, "nonresponse": fig_nonresponse,
}


if __name__ == "__main__":
    matplotlib.use("Agg")
    dest = OUT / "figs"; dest.mkdir(exist_ok=True)
    ok = fail = 0
    for name, fn in ALL.items():
        try:
            f = fn()
            f.savefig(dest / f"fig_{name}.svg", bbox_inches="tight")
            plt.close(f)
            ok += 1
            print(f"  ok   fig_{name}.svg")
        except Exception as exc:
            fail += 1
            print(f"  FAIL fig_{name}: {type(exc).__name__}: {exc}")
    print(f"{ok} figures written, {fail} failed")
