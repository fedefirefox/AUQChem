#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""auger_spectrum.py - broadened normal-Auger spectrum from auger_mol.py results at R0 and two displaced geometries,
compared with a measured spectrum.

Theory in two lines: reflection approximation along one coordinate R with a harmonic v = 0 distribution of width
sigma_R; each line gets FWHM_vib = 2.3548 sigma_R |dKE/dR| and a centre shift 0.5 KE'' sigma_R^2, then a pseudo-Voigt
with the core-hole lifetime (Lorentzian FWHM = total OCA width) and the instrument (Gaussian FWHM), weighted by its OCA
partial width. Nuclear motion in the core-hole state and vibrational structure are not included.
Lines are tracked from R0 to R0 -+ delta within (mult, irrep) blocks by a unique minimum-cost assignment on the hole
vector + |dKE| (never by root number). No parameter is fitted to the measurement; the one optional global shift is
-mean(d_exp) over the robust lines of an auger_assign.py assignment, always shown next to the unshifted curve.
Metrics: Pearson r of computed vs measured on the measured grid, for counts per eV (density at bin centres) and, for
binned data, counts per bin (density integrated over each bin), unshifted and shifted.
Usage:
  auger_spectrum.py R0.json RM.json RP.json --delta A (--sigma A | --omega-cm W --mu-amu M) --instr-fwhm EV OUTDIR
                    (--measured CSV | --no-reference REASON) [--assignment CSV] [--triplet-scale F] [--window LO HI]
                    [--tag T] [--label L]
  auger_spectrum.py selftest
  measured CSV: lo,hi,y (bins) or x,y (points); '#' comments.  --triplet-scale 0 = singlets only.
Outputs: OUTDIR/<tag>_spectrum_scores.json, <tag>_line_widths.csv, 12_<tag>_spectrum.{png,pdf}, 12_<tag>_spectrum_data.csv
Tested 2026-12-11: selftest (sigma_R of 14N2, tracking with permuted roots, reflection widths, r = 1 on a model-made
spectrum, refusal without a reference). Regression on the N2 KLL run of Example F: r = 0.87 unshifted / 0.93 shifted
(counts per eV), as the project tool.
Provenance: generalized from a project spectrum script (N2 KLL vs Cryan et al. 2012).
"""
import argparse
import csv
import json
import math
import os
import sys

import numpy as np
from scipy.optimize import linear_sum_assignment

AU2EV = 27.211386245988
_trapz = getattr(np, 'trapezoid', None) or np.trapz      # numpy < 2.0 has only trapz


def sigma_from_omega(omega_cm, mu_amu):
    hbar, c, amu = 1.054571817e-34, 2.99792458e10, 1.66053906660e-27
    return math.sqrt(hbar / (2 * mu_amu * amu * 2 * math.pi * c * omega_cm)) * 1e10      # Angstrom


def hdist(h, t):
    return float(sum(abs(h.get(k, 0.0) - t.get(k, 0.0)) for k in set(h) | set(t)))


def track(l0, l1, max_dke=2.0):
    out, blocks = {}, {}
    for i, ln in enumerate(l0):
        blocks.setdefault((ln['mult'], ln['irrep_label']), [[], []])[0].append(i)
    for j, ln in enumerate(l1):
        blocks.setdefault((ln['mult'], ln['irrep_label']), [[], []])[1].append(j)
    for a, b in blocks.values():
        if not a or not b:
            continue
        C = np.array([[hdist(l0[i]['holes'], l1[j]['holes']) + 2.0 * abs(l0[i]['KE_eV'] - l1[j]['KE_eV']) / max_dke
                       for j in b] for i in a])
        for p, q in zip(*linear_sum_assignment(C)):
            if abs(l0[a[p]]['KE_eV'] - l1[b[q]]['KE_eV']) < max_dke:
                out[a[p]] = b[q]
    return out


def pseudo_voigt(x, x0, fg, fl):
    fg, fl = max(fg, 1e-6), max(fl, 1e-6)
    f = (fg ** 5 + 2.69269 * fg ** 4 * fl + 2.42843 * fg ** 3 * fl ** 2 + 4.47163 * fg ** 2 * fl ** 3 +
         0.07842 * fg * fl ** 4 + fl ** 5) ** 0.2
    r = fl / f
    eta = 1.36603 * r - 0.47719 * r ** 2 + 0.11116 * r ** 3
    sg = f / 2.3548
    return eta * (f / 2) / np.pi / ((x - x0) ** 2 + (f / 2) ** 2) + \
        (1 - eta) * np.exp(-0.5 * ((x - x0) / sg) ** 2) / (sg * np.sqrt(2 * np.pi))


def line_table(L0, Lm, Lp, delta, sigma, triplet_scale=1.0):
    for ln in L0:
        if ln['mult'] == 'triplet':
            ln['gamma_meV'] = ln['gamma_meV'] * triplet_scale
            ln['gamma_au'] = ln['gamma_au'] * triplet_scale
    tm, tp = track(L0, Lm), track(L0, Lp)
    rows = []
    for i, ln in enumerate(L0):
        tr = i in tm and i in tp
        if tr:
            km, kp = Lm[tm[i]]['KE_eV'], Lp[tp[i]]['KE_eV']
            slope, curv = (kp - km) / (2 * delta), (kp - 2 * ln['KE_eV'] + km) / delta ** 2
        else:
            slope, curv = np.nan, 0.0
        rows.append(dict(mult=ln['mult'], irrep=ln['irrep_label'], root=ln['root'], KE0=ln['KE_eV'],
                         KE_mean=ln['KE_eV'] + 0.5 * curv * sigma ** 2, slope_eV_per_A=slope,
                         fwhm_vib=2.3548 * sigma * abs(slope) if tr else np.nan, gamma_meV=ln['gamma_meV'], tracked=tr))
    return rows


def build(rows, x, gam_tot_eV, instr, shift=0.0, window=None):
    win = [r for r in rows if (window is None or window[0] < r['KE_mean'] < window[1]) and r['gamma_meV'] == r['gamma_meV']]
    fmed = float(np.nanmedian([r['fwhm_vib'] for r in win])) if win else 0.5
    y = np.zeros_like(x)
    for r in win:
        fv = r['fwhm_vib'] if r['tracked'] else fmed
        y += r['gamma_meV'] * pseudo_voigt(x, r['KE_mean'] + shift, math.hypot(fv, instr), gam_tot_eV)
    return y, len(win), sum(not r['tracked'] for r in win), fmed


def compare(x, y, meas):
    kind, x0, x1, ym = meas
    if kind == 'bins':
        cen = 0.5 * (x0 + x1)
        dens = np.interp(cen, x, y)
        pb = np.array([_trapz(y[(x >= a) & (x <= b)], x[(x >= a) & (x <= b)]) for a, b in zip(x0, x1)])
        return dict(density=float(np.corrcoef(dens, ym)[0, 1]), per_bin=float(np.corrcoef(pb, ym)[0, 1]))
    return dict(density=float(np.corrcoef(np.interp(x0, x, y), ym)[0, 1]))


def read_measured(path):
    a = np.loadtxt(path, delimiter=',', comments='#')
    return ('bins', a[:, 0], a[:, 1], a[:, 2]) if a.shape[1] >= 3 else ('points', a[:, 0], None, a[:, 1])


def run(a):
    L0, Lm, Lp = (json.load(open(p))['lines'] for p in (a.r0, a.rm, a.rp))
    sigma = a.sigma if a.sigma else sigma_from_omega(a.omega_cm, a.mu_amu)
    rows = line_table(L0, Lm, Lp, a.delta, sigma, a.triplet_scale)
    gam = float(np.nansum([ln['gamma_au'] for ln in L0])) * AU2EV
    meas = read_measured(a.measured) if a.measured else None
    lo = a.window[0] if a.window else (meas[1].min() - 4 if meas else min(r['KE0'] for r in rows))
    hi = a.window[1] if a.window else (meas[1].max() + 2 if meas else max(r['KE0'] for r in rows))
    x = np.arange(lo - 3, hi + 3, 0.005)
    shift = None
    if a.assignment:
        d = [float(r['d_exp']) for r in csv.DictReader(open(a.assignment))
             if r.get('assigned') == 'True' and r.get('robust') == 'True' and r.get('d_exp') not in ('', None)]
        shift = -float(np.mean(d)) if d else None
    res = dict(tag=a.tag, sigma_R_A=sigma, delta_A=a.delta, instr_fwhm_eV=a.instr_fwhm, lifetime_fwhm_eV=gam,
               triplet_scale=a.triplet_scale, global_shift_eV=shift, no_reference=a.no_ref)
    curves = {}
    for nm, sh in (('unshifted', 0.0), ('shifted', shift)):
        if sh is None:
            continue
        y, nwin, nun, fmed = build(rows, x, gam, a.instr_fwhm, sh, (lo - 3, hi + 3))
        curves[nm] = y
        res.update(n_lines=nwin, n_untracked=nun, fwhm_vib_median_eV=fmed)
        if meas:
            for k, v in compare(x, y, meas).items():
                res[f'r_{nm}_{k}'] = v
    os.makedirs(a.outdir, exist_ok=True)
    json.dump(res, open(os.path.join(a.outdir, f'{a.tag}_spectrum_scores.json'), 'w'), indent=1)
    with open(os.path.join(a.outdir, f'{a.tag}_line_widths.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in sorted(rows, key=lambda z: -z['KE0']):
            w.writerow(r)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    if meas:
        kind, x0, x1, ym = meas
        if kind == 'bins':
            ax.stairs(ym / ym.max(), np.r_[x0, x1[-1]], color='k', lw=1.2, label='measured')
        else:
            ax.plot(x0, ym / ym.max(), 'k-', lw=1.2, label='measured')
    else:
        ax.text(0.5, 0.5, f'NO MEASURED REFERENCE\n({a.no_ref})', transform=ax.transAxes, ha='center', va='center',
                color='C3', fontsize=11, alpha=0.6)
    m = (x >= lo) & (x <= hi)
    for nm, st in (('unshifted', '--'), ('shifted', '-')):
        if nm in curves:
            lab = 'calc., unshifted' if nm == 'unshifted' else f'calc., shifted {shift:+.2f} eV (robust lines)'
            if f'r_{nm}_density' in res:
                lab += f'  r={res[f"r_{nm}_density"]:.2f}'
            ax.plot(x, curves[nm] / curves[nm][m].max(), st, color='C0', lw=1.3, label=lab)
    ax.set_xlim(lo, hi)
    ax.set_ylim(0, 1.1)
    ax.set_xlabel('Auger electron kinetic energy (eV)')
    ax.set_ylabel('normalized intensity')
    ax.set_title(f'{a.label}: reflection-approximation widths, no fitted widths', fontsize=8)
    ax.legend(fontsize=6, loc='upper left')
    fig.tight_layout()
    base = os.path.join(a.outdir, f'12_{a.tag}_spectrum')
    fig.savefig(base + '.png', dpi=200)
    fig.savefig(base + '.pdf')
    np.savetxt(base + '_data.csv', np.c_[x, curves.get('unshifted', 0 * x), curves.get('shifted', 0 * x)],
               delimiter=',', fmt='%.6g', header='KE_eV,calc_unshifted,calc_shifted')
    print(json.dumps(res, indent=1))
    return res


def selftest():
    ok = True

    def check(n, c):
        nonlocal ok
        ok &= bool(c)
        print(f'{"OK  " if c else "FAIL"} {n}')
    check('sigma_R of 14N2 (2358.57 cm-1, mu 7.0015 amu) = 0.03195 A',
          abs(sigma_from_omega(2358.57, 14.0030740048 / 2) - 0.03195) < 5e-5)
    mk = lambda ke, r, h, g=10.0: dict(mult='singlet', irrep_label='a1', root=r, KE_eV=ke, holes=h, gamma_meV=g,  # noqa
                                        gamma_au=g / AU2EV / 1e3, dominant_root_weight=1.0)
    L0 = [mk(366.0, 1, {'a': 2.0}), mk(360.0, 2, {'b': 2.0})]
    Lm = [mk(359.7, 1, {'b': 2.0}), mk(365.9, 2, {'a': 2.0})]          # root order swapped at R-
    Lp = [mk(366.1, 1, {'a': 2.0}), mk(360.3, 2, {'b': 2.0})]
    rows = line_table(L0, Lm, Lp, 0.02, 0.032)
    check('tracking by character across a root swap', all(r['tracked'] for r in rows) and
          abs(rows[1]['slope_eV_per_A'] - 15.0) < 1e-9)
    check('reflection FWHM = 2.3548 sigma |slope|', abs(rows[0]['fwhm_vib'] - 2.3548 * 0.032 * 5.0) < 1e-12)
    x = np.arange(350, 372, 0.005)
    y, *_ = build(rows, x, 0.1, 0.13)
    lo = np.arange(355, 369, 0.1)
    meas = ('bins', lo, lo + 0.1, np.interp(lo + 0.05, x, y))
    check('r = 1 on a spectrum made by the same model', compare(x, y, meas)['density'] > 0.9999)
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p = [os.path.join(td, f'{k}.json') for k in 'mpz']
        for f, L in zip(p, (L0, Lm, Lp)):
            json.dump(dict(lines=L), open(f, 'w'))
        rc = os.system(f'{sys.executable} {os.path.abspath(__file__)} {p[0]} {p[1]} {p[2]} --delta 0.02 --sigma 0.032 '
                       f'--instr-fwhm 0.13 {td} > /dev/null 2>&1')
        check('refuses without a measured reference', rc != 0)
    print('SELFTEST', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'selftest':
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ('r0', 'rm', 'rp'):
        ap.add_argument(k)
    ap.add_argument('outdir')
    ap.add_argument('--delta', type=float, required=True)
    ap.add_argument('--sigma', type=float)
    ap.add_argument('--omega-cm', type=float)
    ap.add_argument('--mu-amu', type=float)
    ap.add_argument('--instr-fwhm', type=float, required=True)
    ap.add_argument('--measured')
    ap.add_argument('--no-reference', dest='no_ref')
    ap.add_argument('--assignment')
    ap.add_argument('--triplet-scale', type=float, default=1.0)
    ap.add_argument('--window', type=float, nargs=2)
    ap.add_argument('--tag', default='auger')
    ap.add_argument('--label', default='(X)MS-RASPT2 + OCA')
    a = ap.parse_args()
    if not a.measured and not a.no_ref:
        sys.exit('NO MEASURED REFERENCE: give --measured CSV, or --no-reference "<reason>" (qc-workflow rule 2)')
    if not a.sigma and not (a.omega_cm and a.mu_amu):
        sys.exit('give --sigma, or --omega-cm and --mu-amu')
    run(a)
    return 0


if __name__ == '__main__':
    sys.exit(main())
