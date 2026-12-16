#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Digitize a curve from a published figure (PNG extracted from the PDF) for quantitative theory-vs-theory comparisons.
AUQChem qc-workflow skill. numpy + Pillow (+ matplotlib for the check plot).

Two steps (never guess the axes by eye):
  1. frame: find the panel frame and the tick marks inside a region of the image
       python digitize_curve.py frame fig.png --region y0,y1,x0,x1 [--dark 450]
     prints the frame rows/columns (lines darker than --dark over > 50 % of the region) and, for each frame side, the
     tick-mark positions just outside and just inside it. Read the tick labels off the image and pair them with these.
  2. trace: follow one coloured curve column by column and calibrate x and y by least squares on the ticks
       python digitize_curve.py trace fig.png --box top,bottom,left,right --xticks 507,650,... --xvals -1,0,... \
              --yticks 1063.5,1201,... --yvals 1.5,1.0,... --color blue --out curve.csv [--step 0.02 --check check.png]
     --color: blue | orange (matplotlib defaults) | R,G,B[,tol]. Continuity tracking keeps the run of curve pixels
     nearest the previous point, so legend samples and crossing curves are skipped; columns where the curve jumps by
     more than 40 px are dropped. Output: x, y on a regular x grid (NaN outside the traced range) + calibration residuals.
Lessons: composite transparent PNGs on white (RGBA transparency reads as black); report the calibration residuals; check
the traced curve over the original (--check) before using it. Tested 18 Nov 2026 on published TR-XPS and purity panels
(calibration residuals 0.005 fs and 0.25 % of full scale). Tested 23 Nov 2026: `selftest` (synthetic panel with a
blue sine crossed by an orange line: frame/ticks found, traced curve within 0.01 of the analytic one, 0.03 across
the crossing, where the hidden pixels are interpolated).
Self-test: python digitize_curve.py selftest
Provenance: generalized from a project's figure-digitizing tool.
"""
import argparse

import numpy as np
from PIL import Image


def load(path):
    src = Image.open(path).convert("RGBA")
    bg = Image.new("RGBA", src.size, (255, 255, 255, 255))
    return np.asarray(Image.alpha_composite(bg, src).convert("RGB")).astype(int)


def groups(idx, gap=2):
    if len(idx) == 0:
        return []
    out, cur = [], [idx[0]]
    for k in idx[1:]:
        if k - cur[-1] <= gap:
            cur.append(k)
        else:
            out.append(float(np.mean(cur)))
            cur = [k]
    out.append(float(np.mean(cur)))
    return out


def colour_mask(im, spec):
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    if spec == "blue":
        return (b > 130) & (b - r > 60) & (g < 170)
    if spec == "orange":
        return (r > 200) & (g > 90) & (g < 185) & (b < 110)
    v = [float(x) for x in spec.split(",")]
    tol = v[3] if len(v) > 3 else 40.0
    return (abs(r - v[0]) < tol) & (abs(g - v[1]) < tol) & (abs(b - v[2]) < tol)


def frame(a):
    im = load(a.image)
    y0, y1, x0, x1 = (int(v) for v in a.region.split(","))
    s = im.sum(axis=2)
    D = s < a.dark
    sub = D[y0:y1, x0:x1]
    rows = groups(np.where(sub.mean(axis=1) > 0.5)[0] + y0)
    cols = groups(np.where(sub.mean(axis=0) > 0.5)[0] + x0)
    print(f"image {im.shape[1]} x {im.shape[0]} px; frame rows {rows}; frame cols {cols}")
    if len(rows) >= 2 and len(cols) >= 2:
        T, B, L, R = int(min(rows)), int(max(rows)), int(min(cols)), int(max(cols))
        for lab, sl in (("left, outside", slice(L - 12, L - 2)), ("left, inside", slice(L + 2, L + 12)),
                        ("right, outside", slice(R + 2, R + 12)), ("right, inside", slice(R - 12, R - 2))):
            print(f"  ticks {lab:15s} rows: {groups(np.where(D[T - 5:B + 6, sl].sum(axis=1) >= 5)[0] + T - 5)}")
        for lab, sl in (("bottom, outside", slice(B + 2, B + 12)), ("bottom, inside", slice(B - 12, B - 2)),
                        ("top, outside", slice(T - 12, T - 2)), ("top, inside", slice(T + 2, T + 12))):
            print(f"  ticks {lab:15s} cols: {groups(np.where(D[sl, L - 3:R + 4].sum(axis=0) >= 5)[0] + L - 3)}")
        print(f"  -> --box {T},{B},{L},{R}")


def calib(px, vals):
    A = np.vstack([px, np.ones(len(px))]).T
    (s, o), *_ = np.linalg.lstsq(A, np.array(vals), rcond=None)
    return (s, o), float(np.max(np.abs(A @ np.array([s, o]) - np.array(vals))))


def trace(a):
    im = load(a.image)
    top, bot, left, right = (int(round(float(v))) for v in a.box.split(","))
    fl = lambda s: [float(v) for v in s.split(",")]
    xcal, ex = calib(fl(a.xticks), fl(a.xvals))
    ycal, ey = calib(fl(a.yticks), fl(a.yvals))
    m = colour_mask(im, a.color)[top + 3:bot - 2, left + 3:right - 2]
    xs, ys, prev = [], [], None
    for c in range(m.shape[1]):
        r = np.where(m[:, c])[0]
        if not len(r):
            continue
        runs = np.split(r, np.where(np.diff(r) > 2)[0] + 1)
        cen = np.array([np.mean(g) for g in runs])
        if prev is None and len(runs) > 1:
            continue                                  # start where the curve is alone in its column
        k = 0 if prev is None else int(np.argmin(np.abs(cen - prev)))
        if prev is not None and abs(cen[k] - prev) > 40:
            continue
        prev = cen[k]
        xs.append(c + left + 3)
        ys.append(cen[k] + top + 3)
    x = xcal[0] * np.array(xs) + xcal[1]
    y = ycal[0] * np.array(ys) + ycal[1]
    xv = fl(a.xvals)
    grid = np.round(np.arange(min(xv), max(xv) + 1e-9, a.step), 6)
    yy = np.interp(grid, x, y, left=np.nan, right=np.nan)
    np.savetxt(a.out, np.column_stack([grid, yy]), delimiter=",", comments="",
               header=f"x,y (digitized {a.image}; x-cal residual {ex:.4g}, y-cal residual {ey:.4g})")
    print(f"{len(xs)} columns traced, x {x.min():.3f}..{x.max():.3f}; calibration residuals x {ex:.3g}, y {ey:.3g}; "
          f"max y {np.nanmax(yy):.4g} at x = {grid[np.nanargmax(yy)]:.3f} -> {a.out}")
    if a.check:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 2, figsize=(10, 3.4))
        ax[0].imshow(im[top - 10:bot + 10, left - 10:right + 10])
        ax[0].plot(np.array(xs) - left + 10, np.array(ys) - top + 10, "r.", ms=1)
        ax[0].set_title("traced pixels over the original")
        ax[1].plot(grid, yy)
        ax[1].set_title("digitized curve (calibrated)")
        fig.tight_layout()
        fig.savefig(a.check, dpi=110)


def selftest():
    """Synthetic panel: frame rows 100/400, cols 100/600, ticks every 100 px; blue y = sin(x) crossed by an orange line."""
    import contextlib
    import io
    import os
    import tempfile
    from types import SimpleNamespace as NS
    H, W = 500, 700
    im = np.full((H, W, 3), 255, np.uint8)
    im[99:102, 100:601] = 0
    im[399:402, 100:601] = 0
    im[100:401, 99:102] = 0
    im[100:401, 599:602] = 0
    for x in range(100, 601, 100):
        im[402:410, x - 1:x + 2] = 0                       # bottom ticks, outside
    for y in range(100, 401, 100):
        im[y - 1:y + 2, 91:99] = 0                         # left ticks, outside
    # data: x = 0..5 over cols 100..600, y = -1.5..1.5 over rows 400..100
    xd = np.linspace(0, 5, 2001)
    cols = 100 + xd * 100
    rows = 250 - np.sin(xd) * 100
    for c, r in zip(cols, rows):
        im[int(round(r)) - 1:int(round(r)) + 2, int(round(c))] = (31, 119, 180)          # matplotlib blue
    for c in range(150, 560):
        r = 380 - 0.6 * (c - 150)
        im[int(round(r)) - 1:int(round(r)) + 2, c] = (255, 127, 14)                     # orange, crosses the blue
    tmp = tempfile.mkdtemp(prefix="auq_digit_")
    png = os.path.join(tmp, "panel.png")
    Image.fromarray(im).save(png)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        frame(NS(image=png, region="80,420,80,620", dark=450.0))
    out = buf.getvalue()
    ok = "--box 100,400,100,600" in out
    print("frame:", "ok" if ok else "FAIL", out.strip().splitlines()[-1])
    csv = os.path.join(tmp, "c.csv")
    with contextlib.redirect_stdout(io.StringIO()):
        trace(NS(image=png, box="100,400,100,600", xticks="100,200,300,400,500,600", xvals="0,1,2,3,4,5",
                 yticks="100,200,300,400", yvals="1.5,0.5,-0.5,-1.5", color="blue", out=csv, step=0.02, check=None))
    d = np.loadtxt(csv, delimiter=",", skiprows=1)
    good = np.isfinite(d[:, 1])
    dev = np.abs(d[good, 1] - np.sin(d[good, 0]))
    near = np.abs(d[good, 0] - 2.96) < 0.1                 # where the orange line hides the blue one
    err, err_x = float(dev[~near].max()), float(dev[near].max())
    cover = float(good.mean())
    ok2 = err < 0.01 and err_x < 0.03 and cover > 0.95
    print("trace: %s max |y - sin x| = %.4f (%.4f across the crossing, interpolated) over %.0f %% of the x grid"
          % ("ok" if ok2 else "FAIL", err, err_x, 100 * cover))
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    print("SELFTEST", "PASS" if ok and ok2 else "FAIL")
    return 0 if ok and ok2 else 1


def main():
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(selftest())
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="mode", required=True)
    f = sp.add_parser("frame")
    f.add_argument("image")
    f.add_argument("--region", required=True, help="y0,y1,x0,x1 (px) containing one panel")
    f.add_argument("--dark", type=float, default=450.0, help="R+G+B below this counts as dark")
    t = sp.add_parser("trace")
    t.add_argument("image")
    for k in ("--box", "--xticks", "--xvals", "--yticks", "--yvals"):
        t.add_argument(k, required=True)
    t.add_argument("--color", default="blue")
    t.add_argument("--out", required=True)
    t.add_argument("--step", type=float, default=0.02)
    t.add_argument("--check", default=None)
    a = ap.parse_args()
    frame(a) if a.mode == "frame" else trace(a)


if __name__ == "__main__":
    main()
