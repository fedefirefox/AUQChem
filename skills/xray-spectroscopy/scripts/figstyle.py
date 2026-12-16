#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""One figure style for theory-vs-experiment plots: colour-blind-safe palette, print widths, axis-label and unit
conventions, the "measured reference is always drawn" rule, and PNG + PDF + <name>_data.npz output.

Conventions (xray-spectroscopy skill, figures_and_deliverables.md):
  - measured data in ink (black) with its own label and processing note; theory in THEORY blue; never twin y-axes;
    when a measured reference is given it is ALWAYS plotted (theory_vs_measured refuses to drop it);
  - the scale factor, energy shift and t0 convention go into the legend or caption (theory_vs_measured adds them);
  - maps of Delta-A / Delta-OD: diverging colormap with symmetric limits, the same colormap for computed and measured;
  - units: photon energy in eV, delay in fs, Delta-OD as measured, computed Delta-A in arb. u. with the factor stated;
  - every figure is re-creatable from <name>_data.npz (the plotted arrays) written next to it.
Usage
    import figstyle as fs
    fs.apply()                                   # rcParams: 7 pt print fonts, Okabe-Ito order, inward ticks
    fig, ax = fs.figure("single")                # 3.4 in wide (one column); "double" = 7.0 in
    fs.theory_vs_measured(ax, (E, y_calc, "XMS-CASPT2"), measured=(Em, ym, "pump off"), scale=0.8, shift=-1.2)
    fs.label(ax, "energy", "absorption"); fs.letter(ax, "a")
    fs.save(fig, "out/fig1", data={"E": E, "y_calc": y_calc, "Em": Em, "ym": ym})   # fig1.png, fig1.pdf, fig1_data.npz
    python figstyle.py selftest
Environment: AUQ_PDFTOPPM (optional poppler pdftoppm for check_print(); no path is assumed).
Tested 23 Nov 2026: selftest (style applied, measured drawn first and kept, all three outputs written and the data
round-trip, symmetric map limits, refusal to plot theory alone when a reference is required).
Provenance: merged from three project style modules (an Okabe-Ito publication style with PNG/PDF/_data.npz output,
a CVD-validated categorical palette, and a print-size readability check); project-specific colours dropped.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import numpy as np

MM = 1 / 25.4
WIDTH = {"single": 3.4, "onehalf": 5.0, "double": 7.0}       # inches (about 86 / 127 / 178 mm)
INK, INK2, GRID = "#222222", "#555555", "#e6e6e6"
MEASURED = "#000000"                                          # measured data: ink
THEORY = "#0072B2"                                            # this work
OKABE_ITO = ("#0072B2", "#D55E00", "#009E73", "#E69F00", "#CC79A7", "#56B4E9", "#F0E442", "#000000")
CAT = OKABE_ITO[:6]                                           # categorical order for series (theory variants, windows)
POP, COH = "#009E73", "#CC79A7"                               # population / coherence parts
DIVERGING = "RdBu_r"                                          # Delta-A / Delta-OD maps (symmetric limits)
SEQUENTIAL = "viridis"
LABELS = {"energy": "Photon energy (eV)", "energy_calc": "Photon energy, calculation axis (eV)",
          "delay": "Delay (fs)", "dA": r"$\Delta A$ (arb. u.)", "dOD": r"$\Delta$OD (mOD)", "f": "Oscillator strength",
          "absorption": "Absorption (norm.)", "binding": "Binding energy (eV)", "population": "Population"}


def apply(kind: str = "paper"):
    import matplotlib
    if not os.environ.get("DISPLAY"):
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from cycler import cycler
    base = 7 if kind == "paper" else 10
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": base, "axes.labelsize": base, "axes.titlesize": base,
        "xtick.labelsize": base - 0.5, "ytick.labelsize": base - 0.5, "legend.fontsize": base - 1, "legend.frameon": False,
        "axes.linewidth": 0.6, "lines.linewidth": 1.0 if kind == "paper" else 1.6, "lines.markersize": 3,
        "xtick.direction": "in", "ytick.direction": "in", "xtick.major.width": 0.6, "ytick.major.width": 0.6,
        "axes.edgecolor": INK, "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK, "text.color": INK,
        "axes.spines.top": False, "axes.spines.right": False, "axes.grid": False, "axes.prop_cycle": cycler(color=list(CAT)),
        "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white", "figure.dpi": 100,
        "savefig.dpi": 300, "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none", "mathtext.default": "regular",
        "image.cmap": SEQUENTIAL})
    return plt


def figure(width="single", aspect=0.72, ncols=1, nrows=1, **kw):
    plt = apply()
    w = WIDTH.get(width, width) if isinstance(width, str) else float(width)
    return plt.subplots(nrows, ncols, figsize=(w, w * aspect), **kw)


def label(ax, x=None, y=None):
    if x:
        ax.set_xlabel(LABELS.get(x, x))
    if y:
        ax.set_ylabel(LABELS.get(y, y))


def letter(ax, s, x=-0.16, y=1.02):
    ax.text(x, y, f"({s})", transform=ax.transAxes, fontsize=8, fontweight="bold", va="bottom", ha="left")


def symmetric_limits(*arrays, q=None):
    """Symmetric colour limits (+-v) for diverging maps; q = percentile instead of the maximum."""
    vals = np.concatenate([np.abs(np.asarray(a, float)).ravel() for a in arrays if a is not None])
    vals = vals[np.isfinite(vals)]
    v = float(np.percentile(vals, q)) if q else float(vals.max()) if vals.size else 1.0
    return -v, v


def theory_vs_measured(ax, theory, measured=None, *, scale=None, shift=None, require_measured=False, theory_color=THEORY,
                       measured_note=None, **kw):
    """theory = (x, y, label) or a list of them; measured = (x, y, label) [+ optional (x, y, label, yerr)].
    The measured reference is drawn first, in ink, and always kept; scale/shift are written into the theory label."""
    if measured is None and require_measured:
        raise ValueError("a measured reference is required for this figure (theory alone would be misleading)")
    handles = []
    if measured is not None:
        xm, ym, lm = measured[:3]
        lab = lm + (f" ({measured_note})" if measured_note else "")
        handles.append(ax.plot(xm, ym, color=MEASURED, lw=1.2, label=lab, zorder=3)[0])
        if len(measured) > 3 and measured[3] is not None:
            ax.fill_between(xm, ym - measured[3], ym + measured[3], color=MEASURED, alpha=0.15, lw=0, zorder=2)
    th = [theory] if isinstance(theory, tuple) else list(theory)
    for k, (x, y, lt) in enumerate(th):
        extra = []
        if scale is not None:
            extra.append(f"x {scale:.3g}")
        if shift is not None:
            extra.append(f"shift {shift:+.2f} eV")
        lab = lt + (f" ({', '.join(extra)})" if extra else "")
        col = theory_color if k == 0 else CAT[(k + 1) % len(CAT)]
        y = np.asarray(y) * (scale if scale is not None else 1.0)
        handles.append(ax.plot(np.asarray(x) + (shift or 0.0), y, color=col, label=lab, zorder=4, **kw)[0])
    ax.legend()
    return handles


def save(fig, base, data: dict | None = None, formats=("png", "pdf")):
    """base = path without extension: base.png (300 dpi), base.pdf and base_data.npz (the plotted arrays)."""
    base = Path(base)
    base.parent.mkdir(parents=True, exist_ok=True)
    for f in formats:
        fig.savefig(base.with_suffix(f".{f}"), bbox_inches="tight", pad_inches=0.03)
    np.savez(base.parent / f"{base.name}_data.npz", **({k: np.asarray(v) for k, v in (data or {}).items()}),
             _note=np.array("arrays plotted in " + base.name))
    return base


def check_print(pdf, dpi=300):
    """Rasterise the PDF at print size with poppler (AUQ_PDFTOPPM) for a readability check; None if unavailable."""
    exe = os.environ.get("AUQ_PDFTOPPM")
    if not exe:
        return None
    out = str(Path(pdf).with_suffix("")) + "_print"
    subprocess.run([exe, "-r", str(dpi), "-png", "-singlefile", str(pdf), out], check=True)
    return Path(out + ".png")


def selftest() -> int:
    import tempfile
    ok = True

    def check(c, m):
        nonlocal ok
        print(("PASS " if c else "FAIL ") + m)
        ok = ok and bool(c)

    plt = apply()
    check(plt.rcParams["font.size"] == 7 and plt.rcParams["pdf.fonttype"] == 42, "print style applied")
    fig, ax = figure("single")
    x = np.linspace(280, 300, 201)
    yt = np.exp(-0.5 * ((x - 290) / 0.5) ** 2)
    ym = np.exp(-0.5 * ((x - 291.2) / 0.7) ** 2)
    h = theory_vs_measured(ax, (x, yt, "theory"), measured=(x, ym, "measured", 0.05 * np.ones_like(x)), scale=0.9, shift=1.2)
    check(h[0].get_color() == MEASURED and h[0].get_label().startswith("measured") and h[0].get_zorder() < h[1].get_zorder(),
          "measured reference drawn first, in ink")
    check("x 0.9" in h[1].get_label() and "shift +1.20 eV" in h[1].get_label(), "scale and shift in the theory label")
    label(ax, "energy", "absorption")
    check(ax.get_xlabel() == "Photon energy (eV)", "unit convention for axis labels")
    try:
        theory_vs_measured(ax, (x, yt, "t"), None, require_measured=True)
        check(False, "theory alone refused when a reference is required")
    except ValueError:
        check(True, "theory alone refused when a reference is required")
    lo, hi = symmetric_limits(np.array([-0.2, 0.5]), np.array([0.1]))
    check(lo == -0.5 and hi == 0.5, "symmetric diverging limits")
    with tempfile.TemporaryDirectory() as td:
        b = save(fig, Path(td) / "fig", data={"x": x, "y_theory": yt, "y_measured": ym})
        check(all((Path(td) / f"fig.{e}").exists() for e in ("png", "pdf")) and (Path(td) / "fig_data.npz").exists(),
              "PNG + PDF + _data.npz written")
        d = np.load(Path(td) / "fig_data.npz")
        check(np.allclose(d["y_measured"], ym), "data file round trip")
    plt.close(fig)
    print("figstyle selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    print(__doc__)
    sys.exit(2)
