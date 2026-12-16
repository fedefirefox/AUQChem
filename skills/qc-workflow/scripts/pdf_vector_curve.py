#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""pdf_vector_curve.py - extract a published curve exactly from the vector paths of a PDF figure (no pixel digitizing).

Theory in two lines: many journal figures are vector graphics; the drawing commands hold the data points in page
coordinates, and the axis ticks give the linear map to data units. Use digitize_curve.py only for raster figures.
Procedure:
  frame  the largest drawing of the frame colour inside --region (its bounding box = the plot area);
  ticks  short segments perpendicular to the bottom (x) and left (y) frame edges. Ticks of one axis share one length,
         so the most common length is kept; longer segments (line markers, fit sticks) are dropped. The number must
         equal the number of values given. Each axis is calibrated by a linear fit; the residual is reported.
  curve  the path of --color with the most segments (segments as long as the frame are dropped: some plots draw the
         frame and the data in one path). stairs: horizontal segments = bins (lo, hi, y); polyline: all vertices (x, y).
Usage: pdf_vector_curve.py PDF --page N --xticks 356,358,... --yticks 0,0.2,... --out CSV
                           [--region x0,y0,x1,y1] [--color r,g,b] [--kind stairs|polyline] [--json META]
       pdf_vector_curve.py selftest                     (needs PyMuPDF: pip install pymupdf)
  --page is 1-based; --region in PDF points (origin top left), default the whole page; --color default 0,0,0.
Tested 2026-12-11: selftest (synthetic PDF: frame, ticks, two longer marker lines, a stairs curve; recovered to 1e-6).
Used on Cryan et al., J. Phys. B 45, 055601 (2012), Fig. 5 (case-studies Example F): 129 bins, tick residual
0.002 eV, matching the page render.
Provenance: generalized from a project extraction script.
"""
import argparse
import collections
import json
import sys

import numpy as np


def _color(d):
    return tuple(round(c, 2) for c in (d.get('color') or ()))


def extract(pdf, page, xticks, yticks, region=None, color=(0.0, 0.0, 0.0), kind='stairs'):
    import pymupdf
    pg = pymupdf.open(pdf)[page - 1]
    R = pymupdf.Rect(*region) if region else pg.rect
    draws = [d for d in pg.get_drawings() if R.contains(d['rect'])]
    col = tuple(round(c, 2) for c in color)
    frame = max(draws, key=lambda d: d['rect'].width * d['rect'].height)
    fx0, fy0, fx1, fy1 = frame['rect']
    segs = [(it[1], it[2]) for d in draws for it in d['items'] if it[0] == 'l']

    def ticks(axis):
        cand = []
        for p, q in segs:
            if axis == 'x' and abs(p.x - q.x) < 0.05 and min(abs(p.y - fy1), abs(q.y - fy1)) < 0.5 and \
                    0 < abs(p.y - q.y) < 0.1 * (fy1 - fy0):
                cand.append((round(abs(p.y - q.y), 2), p.x))
            if axis == 'y' and abs(p.y - q.y) < 0.05 and min(abs(p.x - fx0), abs(q.x - fx0)) < 0.5 and \
                    0 < abs(p.x - q.x) < 0.1 * (fx1 - fx0):
                cand.append((round(abs(p.x - q.x), 2), p.y))
        if not cand:
            return []
        length = collections.Counter(c[0] for c in cand).most_common(1)[0][0]
        return sorted({round(v, 3) for ln, v in cand if ln == length}, reverse=(axis == 'y'))
    xt, yt = ticks('x'), ticks('y')
    if len(xt) != len(xticks) or len(yt) != len(yticks):
        raise ValueError(f'tick detection: {len(xt)} x ticks (expected {len(xticks)}), {len(yt)} y ticks '
                         f'(expected {len(yticks)})')
    ax, bx = np.polyfit(xt, xticks, 1)
    ay, by = np.polyfit(yt, yticks, 1)
    cal = dict(x_slope=ax, x_intercept=bx, y_slope=ay, y_intercept=by,
               x_tick_residual=float(np.abs(np.array(xticks) - (ax * np.array(xt) + bx)).max()),
               y_tick_residual=float(np.abs(np.array(yticks) - (ay * np.array(yt) + by)).max()))
    curves = [d for d in draws if _color(d) == col]
    cur = max(curves, key=lambda d: len(d['items']))
    pts = []
    for it in cur['items']:
        if it[0] != 'l':
            continue
        p, q = it[1], it[2]
        if abs(p.x - q.x) > 0.9 * (fx1 - fx0) or abs(p.y - q.y) > 0.9 * (fy1 - fy0):
            continue
        for v in (p, q):
            if not pts or abs(pts[-1][0] - v.x) > 1e-6 or abs(pts[-1][1] - v.y) > 1e-6:
                pts.append((v.x, v.y))
    P = np.array(pts)
    X, Y = ax * P[:, 0] + bx, ay * P[:, 1] + by
    if kind == 'stairs':
        out = sorted((min(X[i], X[i + 1]), max(X[i], X[i + 1]), Y[i]) for i in range(len(P) - 1)
                     if abs(P[i + 1, 1] - P[i, 1]) < 1e-6 and abs(P[i + 1, 0] - P[i, 0]) > 1e-6)
    else:
        out = sorted(zip(X, Y))
    return np.array(out), cal


def selftest():
    try:
        import pymupdf
    except ImportError:
        print('SKIP: PyMuPDF not installed')
        return 0
    import tempfile
    import os
    ok = True
    with tempfile.TemporaryDirectory() as td:
        f = os.path.join(td, 't.pdf')
        doc = pymupdf.open()
        pg = doc.new_page(width=400, height=300)
        x0, y0, x1, y1 = 50.0, 50.0, 350.0, 250.0
        sh = pg.new_shape()
        for a, b in (((x0, y0), (x1, y0)), ((x0, y1), (x1, y1)), ((x0, y0), (x0, y1)), ((x1, y0), (x1, y1))):
            sh.draw_line(a, b)
        for k in range(7):                                      # x ticks: 10..70 every 50 pt, length 4
            sh.draw_line((x0 + 50 * k, y1), (x0 + 50 * k, y1 - 4))
        for k in range(5):                                      # y ticks: 0..1 every 50 pt, length 3
            sh.draw_line((x0, y1 - 50 * k), (x0 + 3, y1 - 50 * k))
        sh.draw_line((x0 + 75, y1), (x0 + 75, y1 - 60))         # a marker line, longer than the ticks
        sh.draw_line((x0 + 125, y1), (x0 + 125, y1 - 30))
        sh.finish(color=(0, 0, 0), width=1)
        vals = [0.2, 0.5, 0.9, 0.4, 0.1]
        cs = pg.new_shape()
        px, prev = x0 + 25, None
        for v in vals:
            yy = y1 - 200 * v
            if prev is not None:
                cs.draw_line((px, prev), (px, yy))
            cs.draw_line((px, yy), (px + 50, yy))
            px, prev = px + 50, yy
        cs.finish(color=(0, 0, 1), width=1)
        sh.commit()
        cs.commit()
        doc.save(f)
        data, cal = extract(f, 1, [10, 20, 30, 40, 50, 60, 70], [0, 0.25, 0.5, 0.75, 1.0], color=(0, 0, 1))
        good = data.shape == (5, 3) and np.allclose(data[:, 2], vals, atol=1e-6) and \
            np.allclose(data[:, 0], [15, 25, 35, 45, 55], atol=1e-6)
        ok &= good
        print(f'{"OK  " if good else "FAIL"} stairs recovered (5 bins, values and edges to 1e-6)')
        good = cal['x_tick_residual'] < 1e-6 and cal['y_tick_residual'] < 1e-6
        ok &= good
        print(f'{"OK  " if good else "FAIL"} tick calibration residuals < 1e-6 (marker lines ignored)')
    print('SELFTEST', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'selftest':
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pdf')
    ap.add_argument('--page', type=int, required=True)
    ap.add_argument('--xticks', required=True)
    ap.add_argument('--yticks', required=True)
    ap.add_argument('--region')
    ap.add_argument('--color', default='0,0,0')
    ap.add_argument('--kind', choices=['stairs', 'polyline'], default='stairs')
    ap.add_argument('--out', required=True)
    ap.add_argument('--json')
    a = ap.parse_args()
    fl = lambda s: [float(v) for v in s.split(',')]                         # noqa: E731
    data, cal = extract(a.pdf, a.page, fl(a.xticks), fl(a.yticks), fl(a.region) if a.region else None,
                        tuple(fl(a.color)), a.kind)
    hdr = 'x_lo,x_hi,y' if a.kind == 'stairs' else 'x,y'
    np.savetxt(a.out, data, delimiter=',', fmt='%.6g', header=f'{hdr}  (vector paths of {a.pdf}, page {a.page})')
    meta = dict(pdf=a.pdf, page=a.page, n=int(len(data)), **cal)
    if a.json:
        json.dump(meta, open(a.json, 'w'), indent=1)
    print(json.dumps(meta, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
