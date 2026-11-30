"""ARC house style for matplotlib figures (flagship look): Arial, black x and y axes, no top or right spine,
no grid, no legend frame, text kept as text in SVG. Copy into analysis/py/ and call apply() before drawing.
It changes how figures look, never what they show."""
import matplotlib.pyplot as plt

# centre themes (same mapping as the decks and arc_report.css): navy HSS NCD CRS, maroon HFN MNC, teal INF GSC, ochre MNT,
# global-ltc AGE (AGE: the Global LTC palette since 20 Nov 2026 (PI; AGE-FG-01): navy-black lead, silver-steel tint, cerulean accent, no ochre or gold)
THEMES = {"navy": ("#1E3A5F", "#12263F", "#7FA8C9"), "maroon": ("#6E1A34", "#3A0C1C", "#C4899C"),
          "teal": ("#1F5E6B", "#0C3038", "#7FB6BF"), "ochre": ("#8F6418", "#4E360C", "#D9B26A"),
          "global-ltc": ("#14213D", "#0B1220", "#7F93AB")}
INK, MUTED, GOLD, RUST, DEEP = "#1D2B36", "#6b7280", "#C9A04F", "#c06a3d", "#8f3b17"
RAMP = ["#8f3b17", "#c06a3d", "#e2b394", "#eceff1", "#a9c3dc", "#5f8fbf", "#1E3A5F"]   # worse -> better
HEAT = ["#eef3f8", "#d2e0ee", "#a9c3dc", "#7fa1c6", "#4a74a3", "#1E3A5F"]              # more is worse

# Chart palettes per centre (PI 10 Oct 2026): the heart-failure house palette (NCD-E-06), lead series in the centre
# colour. Named colours: lead (centre), tint (its light shade), accent (contrast for a second series: gold, navy
# for ochre), plus the fixed hues teal, gold, rust, purple, green, orange, grey, navy.
#   cat  9 series colours in order: lead, tint, then the supporting hues (same meaning in every centre)
#   sev  severity, mild -> severe: teal, gold, rust          age  ordered bands: teal, green, gold, orange, rust
#   seq  one-way ramp, light -> centre colour (choropleths, heat)   div  worse -> neutral -> better (centre colour)
_FIX = {"teal": "#3d7f86", "gold": "#C9A04F", "rust": "#8f3b17", "purple": "#6b5b95", "green": "#5b8a5a",
        "orange": "#c06a3d", "grey": "#6b7280", "navy": "#1E3A5F"}
_LEAD = {"navy": ("#1E3A5F", "#7FA8C9", "gold", ["teal", "gold"]),
         "maroon": ("#6E1A34", "#C4899C", "gold", ["teal", "gold"]),
         "teal": ("#1F5E6B", "#7FB6BF", "gold", ["navy", "gold"]),
         "ochre": ("#8F6418", "#D9B26A", "navy", ["teal", "navy"]),
         "global-ltc": ("#14213D", "#7F93AB", "teal", ["teal", "gold"])}
# global-ltc keeps the names of the fixed hues but gives them Global LTC values (no gold, orange or rust on AGE charts):
# teal -> cerulean, gold -> slate, rust -> the one red, purple -> charcoal, green -> olive, orange -> warm grey
_FIX_THEME = {"global-ltc": {"teal": "#1878A5", "gold": "#5B6E85", "rust": "#A23B4E", "purple": "#3A3D42", "green": "#6E7F35",
                            "orange": "#8D9197", "grey": "#6b7280", "navy": "#4F6683"}}
_SEQ = {"navy": ["#EEF3F8", "#D2E0EE", "#A9C3DC", "#7FA1C6", "#4A74A3", "#1E3A5F", "#12263F"],
        "maroon": ["#F7EEF1", "#EBD5DC", "#D9AEBB", "#C4899C", "#9A4E66", "#6E1A34", "#3A0C1C"],
        "teal": ["#EEF6F7", "#D6E9EC", "#AED3D9", "#7FB6BF", "#4A8C99", "#1F5E6B", "#0C3038"],
        "ochre": ["#FBF5EA", "#F1E3C6", "#E3C890", "#D9B26A", "#B48A3A", "#8F6418", "#4E360C"],
        "global-ltc": ["#F1F3F6", "#DCE2E9", "#C5CED8", "#8FA0B5", "#4F6683", "#14213D", "#0B1220"]}
_DIV = {"navy": ["#8F3B17", "#C06A3D", "#E2B394", "#ECEFF1", "#A9C3DC", "#5F8FBF", "#1E3A5F"],
        "maroon": ["#2F3B47", "#5B6B7A", "#AEB8C2", "#ECEFF1", "#D9AEBB", "#A05A72", "#6E1A34"],
        "teal": ["#8F3B17", "#C06A3D", "#E2B394", "#ECEFF1", "#AED3D9", "#4A8C99", "#1F5E6B"],
        "ochre": ["#2F3B47", "#5B6B7A", "#AEB8C2", "#ECEFF1", "#E3C890", "#B48A3A", "#8F6418"],
        "global-ltc": ["#5C6066", "#8D9197", "#C4C7CB", "#ECEFF1", "#B9C8DA", "#6F8DB0", "#14213D"]}
PALETTES = {}
for _k, (_lead, _tint, _acc, _mid) in _LEAD.items():
    _fx = dict(_FIX, **_FIX_THEME.get(_k, {}))
    PALETTES[_k] = dict(_fx, lead=_lead, tint=_tint, accent=_fx[_acc],
                        cat=[_lead, _tint] + [_fx[m] for m in _mid] + [_fx[h] for h in ("rust", "purple", "green", "orange", "grey")],
                        sev=[_fx["teal"], _fx["gold"], _fx["rust"]],
                        age=[_fx["teal"], _fx["green"], _fx["gold"], _fx["orange"], _fx["rust"]],
                        seq=_SEQ[_k], div=_DIV[_k])
CENTRE = {"HSS": "navy", "NCD": "navy", "CRS": "navy", "HFN": "maroon", "MNC": "maroon",
          "INF": "teal", "GSC": "teal", "AGE": "global-ltc", "MNT": "ochre"}


def palette(code):
    """The chart palette of a work code (e.g. "MNC-F-08") or a centre name: dict with cat, sev, age, seq, div lists
    and the named colours (lead, tint, accent, teal, gold, rust, purple, green, orange, grey, navy)."""
    key = code if code in PALETTES else CENTRE.get(str(code)[:3].upper(), "navy")
    return PALETTES[key]


def apply(max_width_in=7.0, code=None):
    """House rcParams, and every figure saved at most max_width_in wide (the report column) so its text stays readable.
    With code (a work code or centre name) the default colour cycle becomes that centre's categorical palette."""
    plt.rcParams.update({"font.family": "Arial", "font.size": 11, "svg.fonttype": "none",
                         "axes.edgecolor": "black", "axes.linewidth": 0.8, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.grid": False, "axes.labelcolor": "black",
                         "axes.titlesize": 12, "axes.titlelocation": "left", "xtick.color": "black",
                         "ytick.color": "black", "legend.frameon": False, "figure.facecolor": "white"})
    if code:
        from cycler import cycler
        plt.rcParams["axes.prop_cycle"] = cycler(color=palette(code)["cat"])

    # ponytail: Figure.savefig is wrapped once; a wider figure is shrunk to the column width keeping its shape,
    # so text keeps its point size instead of being scaled down by the browser. Same idea as arc_fig_width() in R.
    from matplotlib.figure import Figure
    if not getattr(Figure.savefig, "_arc_fit", False):
        orig = Figure.savefig

        def savefig(self, *a, **k):
            w, h = self.get_size_inches()
            if w > max_width_in:
                self.set_size_inches(max_width_in, h * max_width_in / w)
            return orig(self, *a, **k)
        savefig._arc_fit = True
        Figure.savefig = savefig


if __name__ == "__main__":   # self-check: NCD = the heart-failure palette exactly; every centre has 9 distinct series colours
    hf = ["#1E3A5F", "#7FA8C9", "#3d7f86", "#C9A04F", "#8f3b17", "#6b5b95", "#5b8a5a", "#c06a3d", "#6b7280"]
    assert palette("NCD-E-06")["cat"] == hf
    for k, v in PALETTES.items():
        assert len(v["cat"]) == 9 and len(set(v["cat"])) == 9 and len(v["seq"]) == 7 and len(v["div"]) == 7, k
    assert palette("MNC-F-08")["lead"] == "#6E1A34" and palette("AGE-A-01")["accent"] == "#1878A5"
    assert not any(c.upper() in ("#C9A04F", "#8F3B17", "#C06A3D", "#8F6418") for c in palette("AGE-A-01")["cat"])
    print("ok")
