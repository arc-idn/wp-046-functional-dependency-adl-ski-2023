"""Show, under a figure the report embeds from a file, the code in this folder that draws it (PI 15 Oct).

In a qmd chunk with `#| echo: false` and `#| output: asis`:
    from arc_figcode import figure_code
    figure_code("fig03_twelve_services")
prints a folded "Code" block with the function or block of the folder's script that writes that figure.
A figure no script in the folder draws stops the render: a report must not show a picture it cannot redraw.
"""
import ast
import glob
import os
import re

KIT = {"arc_mpl.py", "arc_report.py", "arc_figcode.py", "arc_style.R"}
SAVE = re.compile(r"save|ggsave|svglite|write|out\(|\.svg|\.png", re.I)


def _scripts(dirs=("py", "R", "figures", "scripts")):   # figures/make_*.py: MNT-B-07
    for d in dirs:
        for p in sorted(glob.glob(f"{d}/**/*", recursive=True)):
            if p.endswith((".py", ".R")) and "_archive" not in p and "/_arc/" not in p and os.path.basename(p) not in KIT:
                yield p


def _pattern(lit):
    """f-string or paste0 pieces -> regex over a file stem: literal text kept, every {expr} / variable becomes .+"""
    base = re.split(r"[/\\]", lit)[-1]
    base = re.sub(r"\.(svg|png|pdf)$", "", base)
    return re.compile("".join(".+" if p.startswith("{") else re.escape(p) for p in re.split(r"(\{[^}]*\})", base)) + "$")


DRAW = re.compile(r"plt\.|\bax\.|\baxes\b|subplots\(|\.plot\(|\.bar[h]?\(|\.scatter\(|\.imshow\(|ggplot\(|geom_|\.fill_between\(|gw\.plot|\bdraw\w*\(|labs\(|scale_\w+\(|\bsv_\w+\(|ggarrange\(|plot_grid\(|tm_shape\(")


def _candidates(stem):
    """(path, 0-based line) where this figure is named, best first: on a save line, in a figure script, anywhere,
    then names built in code (f"d_{v}", paste0("I_map_", LANG))."""
    lit = re.compile(r"""["'/]""" + re.escape(stem) + r"""(\.(svg|png|pdf|\{\w+\}))?["']""")   # also f"...{stem}.{ext}"
    tiers = ([], [], [], [])
    for p in _scripts():
        lines = open(p, encoding="utf-8", errors="ignore").read().split("\n")
        for i, ln in enumerate(lines):
            if ln.lstrip().startswith("#"):
                continue
            if re.match(r"\s*def " + re.escape(stem) + r"\(", ln):
                tiers[0].append((p, i))     # a drawing function named like the figure (F.fig_age_profile(), AGE-A-06)
                continue
            if lit.search(ln):
                tiers[0 if SAVE.search(ln) else 1 if re.search(r"fig|plot|map|chart|draw|visual", os.path.basename(p), re.I) else 2].append((p, i))
                continue
            pieces = re.findall(r"""f["']([^"']*\{[^"']*)["']""", ln)
            for args in re.findall(r"paste0\(([^()]*)\)", ln):
                pieces.append("".join(a.strip()[1:-1] if a.strip()[:1] in "\"'" else "{v}" for a in args.split(",")))
            if any(_pattern(x).match(stem) and re.search(r"[A-Za-z]", re.sub(r"\{[^}]*\}", "", x)) for x in pieces):
                tiers[3].append((p, i))
    return [c for tier in tiers for c in tier]


def _spans(path, i):
    text = open(path, encoding="utf-8", errors="ignore").read()
    return _block_py(text, i) if path.endswith(".py") else [_block_r(text.split("\n"), i)]


def _find(stem):
    """The best place that names this figure AND whose shown block really draws (a registry or a reconcile script that
    only mentions the name is passed over); the first mention when no block draws."""
    cands = _candidates(stem)
    for p, i in cands:
        lines = open(p, encoding="utf-8", errors="ignore").read().split("\n")
        if any(DRAW.search("\n".join(lines[a:b + 1])) for a, b in _spans(p, i)):
            return p, i
    for p, i in cands:                      # the save line calls a drawing function of a sibling module: show that function
        q = _redirect(p, i)
        if q:
            return q
    return cands[0] if cands else None


def _redirect(path, i):
    """save(T.atlas_endpoints(), "fig01") in py/atlas_figures.py with `import theme_figs as T`: the code that draws the
    figure is atlas_endpoints() in py/theme_figs.py. Returns (that file, 0-based line of the def) when it draws, else None."""
    if not path.endswith(".py"):
        return None
    text = open(path, encoding="utf-8", errors="ignore").read()
    mods = {}
    for n in ast.walk(ast.parse(text)):
        if isinstance(n, ast.Import):
            mods.update({(a.asname or a.name): a.name for a in n.names})
    for n in ast.walk(ast.parse(text)):
        if not (isinstance(n, ast.stmt) and n.lineno - 1 <= i <= n.end_lineno - 1) or isinstance(n, (ast.FunctionDef, ast.For, ast.If, ast.With)):
            continue
        for c in ast.walk(n):
            f = c.func if isinstance(c, ast.Call) else None
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in mods \
                    and not re.search(r"save|write|export", f.attr):
                q = os.path.join(os.path.dirname(path), mods[f.value.id] + ".py")
                if not os.path.isfile(q):
                    continue
                qt = open(q, encoding="utf-8", errors="ignore").read()
                d = next((x for x in ast.parse(qt).body if isinstance(x, ast.FunctionDef) and x.name == f.attr), None)
                if d and DRAW.search(ast.get_source_segment(qt, d) or ""):
                    return q, d.lineno - 1
    return None


def _block_py(text, i):
    """Line ranges to show. A statement naming the figure that calls a function of the same file shows that function
    and the call; otherwise the top-level function holding line i, or, at module level, the statements from the figure's start."""
    tree = ast.parse(text)
    body = tree.body
    defs = {n.name: n for n in body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    blocks = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.For, ast.While, ast.With, ast.If, ast.Try)
    stmts = [n for n in ast.walk(tree) if isinstance(n, ast.stmt) and not isinstance(n, blocks)
             and n.lineno - 1 <= i <= n.end_lineno - 1]
    outer0 = next((n for n in body if n.lineno - 1 <= i <= n.end_lineno - 1), None)
    if not stmts and outer0 is not None and not isinstance(outer0, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        stmts = [outer0]                    # the name sits in a loop header: for (stem, ...) in [...]: helper(...)
    if stmts:
        s = min(stmts, key=lambda n: n.end_lineno - n.lineno)
        outer = next((n for n in body if n.lineno <= s.lineno <= n.end_lineno), None)
        called = [c.func.id for c in ast.walk(s) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)
                  and c.func.id in defs and not re.search(r"save|write|export|out$", c.func.id)]
        if isinstance(outer, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            called = []                     # inside a function: that function is where the figure is drawn
        if called:
            d = defs[called[0]]
            a = min([d.lineno] + [x.lineno for x in d.decorator_list])
            return [(a - 1, d.end_lineno - 1), (s.lineno - 1, s.end_lineno - 1)]
    d0 = next((n for n in body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.lineno - 1 == i), None)
    if d0 is not None and not DRAW.search(ast.get_source_segment(text, d0) or ""):
        for c in ast.walk(d0):              # def fig_x(): return _tilegrid(...): show the local function that draws too (AGE-A-06)
            if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id in defs \
                    and DRAW.search(ast.get_source_segment(text, defs[c.func.id]) or ""):
                g = defs[c.func.id]
                return sorted([(g.lineno - 1, g.end_lineno - 1), (d0.lineno - 1, d0.end_lineno - 1)])
    return [_block_one(body, text, i)]


def _block_one(body, text, i):
    for k, node in enumerate(body):
        a = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
        if a - 1 <= i <= node.end_lineno - 1:
            seg = lambda n: ast.get_source_segment(text, n) or ""
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) or (
                    isinstance(node, (ast.For, ast.While, ast.With, ast.If)) and DRAW.search(seg(node))):
                return a - 1, node.end_lineno - 1   # a loop that only saves walks back to where the figure starts
            j = k                           # walk back to where this figure starts, never past an import, def or earlier save
            while j > 0 and k - j < 40:
                if "save" not in seg(body[j]) and (re.search(r"subplots\(|plt\.figure\(", seg(body[j]))
                                                   or re.match(r"\s*fig\w*(\s*,\s*\w+)*\s*=(?!=)", seg(body[j]))):
                    break
                prev = body[j - 1]
                if isinstance(prev, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)) or "save" in seg(prev):
                    break
                j -= 1
            return body[j].lineno - 1, node.end_lineno - 1
    return i, i


def _block_r(lines, i):
    """The function holding line i, or the assignment of the plotted object down to line i."""
    depth = 0
    for j in range(i, -1, -1):              # enclosing top-level function: walk up counting braces
        depth += lines[j].count("}") - lines[j].count("{")
        if depth < 0 and re.search(r"<-\s*function\s*\(", lines[j]) and not lines[j].startswith((" ", "\t")):
            k, d = j, 0
            for k in range(j, len(lines)):
                d += lines[k].count("{") - lines[k].count("}")
                if d == 0 and k > j:
                    break
            return j, k
        if depth < 0:
            depth = 0
    m = re.search(r"\(\s*([A-Za-z_.][\w.]*)\s*,|plot\s*=\s*([A-Za-z_.][\w.]*)", lines[i])
    obj = m and (m.group(1) or m.group(2))
    if obj:
        for j in range(i - 1, -1, -1):
            if re.match(rf"{re.escape(obj)}\s*(<-|=)", lines[j]):
                return j, i
    j = i
    while j > 0 and lines[j - 1].strip():
        j -= 1
    return j, i


def figure_code(stem):
    stem = re.sub(r"\.(svg|png|pdf)$", "", os.path.basename(str(stem)))
    hit = _find(stem)
    if not hit:
        raise RuntimeError(f"no script in this folder draws the figure '{stem}'")
    path, i = hit
    lines = open(path, encoding="utf-8", errors="ignore").read().split("\n")
    spans = _spans(path, i)
    code = "\n\n".join("\n".join(lines[a:b + 1]) for a, b in spans).replace("\u2014", "-").replace("\u2013", "-")
    where = " and ".join(f"{a + 1} to {b + 1}" for a, b in spans)
    lang = "python" if path.endswith(".py") else "r"
    print(f'<details class="code-fold figure-code"><summary>Code: how this figure is drawn ({path}, lines {where})</summary>\n\n'
          f"```{lang}\n{code}\n```\n\n</details>\n")


if __name__ == "__main__":                  # self-check on a throwaway folder
    import tempfile
    d = tempfile.mkdtemp(); os.makedirs(f"{d}/py"); os.makedirs(f"{d}/R")
    open(f"{d}/py/figs.py", "w").write(
        "import matplotlib\n\ndef draw_a():\n    fig, ax = 1, 2\n    save(fig, 'fig_a')\n\n"
        "fig, ax = 3, 4\nx = 1\nsave(fig, 'fig_b')\n\nfor v in ['x', 'y']:\n    nm = f'd_{v}'\n    save(1, nm)\n"
        "\ndef draw(d, stem):\n    fig = 1\n    save(fig, stem)\n\ndraw(1,\n     'fig_map')\n"
        "\ndef save(f, n):\n    pass\n\ndef fig_c():\n    fig = 2\n    save(fig, 'fig_c')\n")
    open(f"{d}/py/kw.py", "w").write("fig, axes = plt.subplots(1, 2)\naxes[0].plot([1])\nfig.tight_layout(rect=[0, 0, 1, 0.9])\nsave(fig, 'fig_kw')\n")
    open(f"{d}/py/loop.py", "w").write("x = 1\nfig, ax = plt.subplots()\nax.plot([1])\nfor ext in ('svg', 'png'):\n    fig.savefig(f'out/fig_loop.{ext}')\n")
    open(f"{d}/py/forest.py", "w").write("def forest(df, name):\n    f, ax = plt.subplots()\n    ax.plot([1])\n    save(f, name)\n\nfor nm, c in [\n    ('fig_f9', 1),\n    ('fig_f10', 2)]:\n    forest(c, nm)\n")
    open(f"{d}/py/_setup.py", "w").write("FIGS = {'fig_reg': 'Figure 1'}\n")
    open(f"{d}/py/zz_draw.py", "w").write("def make():\n    fig, ax = plt.subplots()\n    ax.plot([1])\n    fig.savefig('out/fig_reg.svg')\n")
    open(f"{d}/R/maps.R", "w").write(
        "library(x)\nmap_plot <- ggplot(d)\nsave_map(map_plot, out = paste0('I_rate_map_', LANG))\n")
    os.chdir(d)
    assert _find("fig_a") == ("py/figs.py", 4) and _block_py(open("py/figs.py").read(), 4) == [(2, 4)]
    assert _block_py(open("py/figs.py").read(), 8) == [(6, 8)]
    assert _find("d_x")[1] == 11 and _block_py(open("py/figs.py").read(), 11) == [(10, 12)]
    assert _find("I_rate_map_EN") == ("R/maps.R", 2) and _block_r(open("R/maps.R").read().split("\n"), 2) == (1, 2)
    assert _find("nothing_draws_this") is None
    assert _find("fig_reg") == ("py/zz_draw.py", 3)
    assert _block_py(open("py/kw.py").read(), 3) == [(0, 3)]
    assert _block_py(open("py/forest.py").read(), _find("fig_f9")[1]) == [(0, 3), (5, 8)]
    assert _find("fig_c") == ("py/figs.py", 25) or _find("fig_c")[0] == "py/figs.py"
    assert _find("fig_loop") == ("py/loop.py", 4) and _block_py(open("py/loop.py").read(), 4) == [(1, 4)]
    assert _block_py(open("py/figs.py").read(), _find("fig_map")[1]) == [(14, 16), (18, 19)]
    assert _block_py(open("py/figs.py").read(), _find("fig_c")[1]) == [(24, 26)]
    print("arc_figcode self-check ok")
