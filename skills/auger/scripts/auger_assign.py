#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""auger_assign.py - assign computed Auger lines (auger_mol.py results) to measured final states by character, score
the kinetic energies and draw the lines on the measured spectrum.

Theory in two lines: a final state is identified by spin, irrep and its hole vector (holes per labelled valence
orbital), never by energy rank; degenerate components (e.g. Pi in b1+b2, Delta in a2+a1 in C2v) are matched to their
anchor component by identical hole vector and energy, and their widths are summed.
Reference CSV (header, '#' comments allowed):
  state, mult (singlet|triplet), irreps ("a1", "b1+b2", "a2+a1": first = anchor), holes (JSON target, the labels of
  auger_mol.py), ke_exp [eV], ke_exp_err, ke_exp2 (second experiment, optional), robust (1 = both experiments agree,
  used for the score), yield_exp (%, optional)
Algorithm:
  1. assign the (mult, irrep) blocks that are not partner irreps of a multi-component state (unique minimum L1 cost
     on the hole vector + 0.01 eV^-1 x (KE below the block's top line), Hungarian);
  2. partner components: same mult, partner irrep, min L1(holes - anchor holes) + 10 |dKE|; removed from the pool;
  3. assign the remaining blocks the same way as in 1.
Scores: median |KE_calc - ke_exp| over the robust lines; RMS of the pattern relative to --ref-state (default: the first
robust state); the same against ke_exp2; mean signed errors; Pearson r of the OCA yields vs yield_exp.
The figure needs the measured spectrum (--measured CSV with lo,hi,y bins or x,y points); without it the script refuses
unless --no-reference "<reason>" is given, and then the figure is stamped NO MEASURED REFERENCE (qc-workflow rule 2).
Usage: auger_assign.py RESULTS REFCSV OUTDIR [--measured CSV | --no-reference REASON] [--tag T] [--label L]
                       [--ref-state S] [--xlim LO HI]
       auger_assign.py selftest
Outputs: OUTDIR/<tag>_assignment.csv, <tag>_scores.json, 11_<tag>_lines.{png,pdf}, 11_<tag>_lines_data.csv
Refuses when a hole label of the reference never occurs in the results (another driver version or a typo would
otherwise turn the assignment into an energy ranking).
Tested 2026-12-11: selftest (Pi pair, Delta pair near-degenerate with a Sigma+, satellites, scores, the refusal and the
stamp). 2026-12-19: the label-gap refusal (older-driver labels). Regression on the N2 KLL run of Example D: the same state -> root assignment as the project tool for all 9
states, KE and summed widths equal to rounding (5e-4), robust median 0.2365 eV identical; the relative RMS is 0.312 eV
here (relative energies from the absolute values) vs 0.307 eV in the project tool (the paper's rounded Rel. column).
Provenance: generalized from a project comparison script (N2 KLL vs Cryan et al. 2012).
"""
import argparse
import csv
import json
import os
import sys

import numpy as np
from scipy.optimize import linear_sum_assignment


def read_reference(path):
    rows = list(csv.DictReader(ln for ln in open(path) if ln.strip() and not ln.startswith('#')))
    for r in rows:
        r['irreps'] = [x.strip() for x in r['irreps'].split('+')]
        r['holes'] = json.loads(r['holes'])
        r['robust'] = str(r.get('robust', '0')).strip() in ('1', 'true', 'yes')
        for k in ('ke_exp', 'ke_exp_err', 'ke_exp2', 'yield_exp'):
            r[k] = float(r[k]) if r.get(k) not in (None, '') else None
    return rows


def hdist(h, t):
    keys = set(h) | set(t)
    return float(sum(abs(h.get(k, 0.0) - t.get(k, 0.0)) for k in keys))


def label_gap(lines, ref):
    """Hole labels the reference targets use but no computed line has: with no shared label the L1 hole cost carries
    no information and the assignment silently falls back to energy order (19 Dec 2026: a results file of an older
    driver, labels 2su/pi_u, put the N2 3Pi_g line 3.0 eV off)."""
    have = {k for ln in lines for k in ln.get('holes', {})}
    want = {k for r in ref for k in r['holes']}
    return sorted(want - have), sorted(have)


def assign(lines, ref):
    by = {}
    for i, ln in enumerate(lines):
        by.setdefault((ln['mult'], ln['irrep_label']), []).append(i)
    partner_blocks = {(r['mult'], irr) for r in ref for irr in r['irreps'][1:]}
    blocks = {}
    for r in ref:
        blocks.setdefault((r['mult'], r['irreps'][0]), []).append(r['state'])
    target = {r['state']: r for r in ref}
    out, excluded = {}, set()

    def solve(key):
        states = blocks[key]
        cand = [i for i in by.get(key, []) if i not in excluded]
        if not cand:
            return
        top = max(lines[i]['KE_eV'] for i in cand)
        C = np.array([[hdist(lines[i]['holes'], target[s]['holes']) + 0.01 * (top - lines[i]['KE_eV'])
                       for i in cand] for s in states])
        for a, b in zip(*linear_sum_assignment(C)):
            out[states[a]] = dict(index=cand[b], cost=float(C[a, b]), components=[cand[b]])
            excluded.add(cand[b])
    for key in [k for k in blocks if k not in partner_blocks]:
        solve(key)
    for r in ref:                                           # partner components of assigned anchors
        if r['state'] in out:
            a = lines[out[r['state']]['index']]
            for irr in r['irreps'][1:]:
                cand = [i for i in by.get((r['mult'], irr), []) if i not in excluded]
                if cand:
                    c = [hdist(lines[i]['holes'], a['holes']) + 10 * abs(lines[i]['KE_eV'] - a['KE_eV']) for i in cand]
                    j = cand[int(np.argmin(c))]
                    out[r['state']]['components'].append(j)
                    excluded.add(j)
    for key in [k for k in blocks if k in partner_blocks]:
        solve(key)
    for r in ref:                                           # partners of anchors solved in step 3
        st = r['state']
        if st in out and len(out[st]['components']) < len(r['irreps']):
            a = lines[out[st]['index']]
            for irr in r['irreps'][len(out[st]['components']):]:
                cand = [i for i in by.get((r['mult'], irr), []) if i not in excluded]
                if cand:
                    c = [hdist(lines[i]['holes'], a['holes']) + 10 * abs(lines[i]['KE_eV'] - a['KE_eV']) for i in cand]
                    j = cand[int(np.argmin(c))]
                    out[st]['components'].append(j)
                    excluded.add(j)
    return out


def score(lines, ref, asg, ref_state=None):
    rows = []
    for r in ref:
        st = r['state']
        if st not in asg:
            rows.append(dict(state=st, assigned=False))
            continue
        ln = lines[asg[st]['index']]
        g = float(np.nansum([lines[i]['gamma_meV'] for i in asg[st]['components']]))
        rows.append(dict(state=st, assigned=True, mult=ln['mult'], irrep=ln['irrep_label'], root=ln['root'],
                         components=len(asg[st]['components']), holes=json.dumps(ln['holes']),
                         assign_cost=round(asg[st]['cost'], 3), dominant_root_weight=round(ln['dominant_root_weight'], 3),
                         KE_calc=round(ln['KE_eV'], 4), ke_exp=r['ke_exp'], ke_exp2=r['ke_exp2'], robust=r['robust'],
                         d_exp=None if r['ke_exp'] is None else round(ln['KE_eV'] - r['ke_exp'], 4),
                         d_exp2=None if r['ke_exp2'] is None else round(ln['KE_eV'] - r['ke_exp2'], 4),
                         gamma_meV_sum=round(g, 4), yield_exp=r['yield_exp']))
    ok = [r for r in rows if r['assigned']]
    gs = sum(r['gamma_meV_sum'] for r in ok) or 1.0
    for r in ok:
        r['yield_oca_pct'] = round(100 * r['gamma_meV_sum'] / gs, 2)
    rob = [r for r in ok if r['robust'] and r['d_exp'] is not None]
    rs = ref_state or (rob[0]['state'] if rob else None)
    rr = next((r for r in ok if r['state'] == rs), None)

    def rel_rms(sub, key_exp):
        v = [(r['KE_calc'] - rr['KE_calc']) - (r[key_exp] - rr[key_exp]) for r in sub
             if r is not rr and r[key_exp] is not None and rr and rr[key_exp] is not None]
        return float(np.sqrt(np.mean(np.square(v)))) if v else None
    ye = [(r['yield_exp'], r['yield_oca_pct']) for r in ok if r['yield_exp'] is not None]
    sc = dict(n_assigned=len(ok), n_states=len(ref), ref_state=rs,
              median_abs_err_robust_eV=float(np.median([abs(r['d_exp']) for r in rob])) if rob else None,
              errors_robust_eV={r['state']: r['d_exp'] for r in rob},
              rms_rel_robust_eV=rel_rms(rob, 'ke_exp'),
              rms_rel_all_eV=rel_rms(ok, 'ke_exp'), rms_rel_all_exp2_eV=rel_rms(ok, 'ke_exp2'),
              mean_signed_err_eV=float(np.mean([r['d_exp'] for r in ok if r['d_exp'] is not None])) if ok else None,
              mean_signed_err_exp2_eV=float(np.mean([r['d_exp2'] for r in ok if r['d_exp2'] is not None]))
              if any(r['d_exp2'] is not None for r in ok) else None,
              yield_pearson_r=float(np.corrcoef(*zip(*ye))[0, 1]) if len(ye) > 2 else None)
    return rows, sc


def read_measured(path):
    a = np.loadtxt(path, delimiter=',', comments='#')
    return ('bins', a[:, 0], a[:, 1], a[:, 2]) if a.shape[1] >= 3 else ('points', a[:, 0], None, a[:, 1])


def figure(lines, rows, measured, no_ref, base, label, xlim):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    if measured:
        kind, x0, x1, y = measured
        if kind == 'bins':
            ax.stairs(y / y.max(), np.r_[x0, x1[-1]], color='k', lw=1.2, label='measured')
        else:
            ax.plot(x0, y / y.max(), 'k-', lw=1.2, label='measured')
    else:
        ax.text(0.5, 0.5, f'NO MEASURED REFERENCE\n({no_ref})', transform=ax.transAxes, ha='center', va='center',
                color='C3', fontsize=11, alpha=0.6)
    ke = np.array([ln['KE_eV'] for ln in lines])
    g = np.array([ln['gamma_meV'] for ln in lines], float)
    mult = np.array([ln['mult'] for ln in lines])
    lo, hi = xlim if xlim else (ke.min(), ke.max())
    win = (ke >= lo) & (ke <= hi) & np.isfinite(g)
    gmax = g[win].max() if win.any() and g[win].max() > 0 else 1.0
    for m, col in (('singlet', 'C0'), ('triplet', 'C3')):
        s = win & (mult == m)
        ax.vlines(ke[s], 0, 0.9 * g[s] / gmax, color=col, lw=1.5, label=f'calc. {m} finals (OCA width)')
    for r in rows:
        if r.get('assigned') and r['ke_exp'] is not None:
            ax.plot(r['ke_exp'], 1.04, 'v', color='0.3', ms=4)
        if r.get('assigned') and r.get('ke_exp2') is not None:
            ax.plot(r['ke_exp2'], 1.09, 'v', color='0.65', ms=4)
    ax.set_xlim(lo, hi)
    ax.set_ylim(0, 1.13)
    ax.set_xlabel('Auger electron kinetic energy (eV)')
    ax.set_ylabel('normalized intensity')
    ax.set_title(f'{label} (unshifted)', fontsize=8)
    ax.legend(fontsize=6, loc='upper left')
    fig.tight_layout()
    fig.savefig(base + '.png', dpi=200)
    fig.savefig(base + '.pdf')
    with open(base + '_data.csv', 'w') as fh:
        fh.write('# KE_eV,gamma_meV,mult,irrep,root\n')
        for ln in lines:
            fh.write(f"{ln['KE_eV']:.4f},{ln['gamma_meV']:.5g},{ln['mult']},{ln['irrep_label']},{ln['root']}\n")


def selftest():
    ok = True

    def check(n, c):
        nonlocal ok
        ok &= bool(c)
        print(f'{"OK  " if c else "FAIL"} {n}')
    L = lambda m, irr, r, ke, h, g=1.0: dict(mult=m, irrep_label=irr, root=r, KE_eV=ke, holes=h, gamma_meV=g,  # noqa
                                              dominant_root_weight=1.0)
    lines = [L('singlet', 'a1', 1, 367.1, {'sg_p': 1.5, 'su_s': 0.5}),
             L('singlet', 'a1', 2, 362.78, {'pu': 2.0}, 0.4),                 # Delta(a1), same holes as the a2 one
             L('singlet', 'a1', 3, 362.77, {'pu': 1.7, 'su_s': 0.3}, 1.2),    # Sigma+(pi_u^-2), 0.01 eV away
             L('singlet', 'a1', 4, 359.2, {'su_s': 0.9, 'sg_p': 1.1}, 2.0),
             L('singlet', 'a1', 5, 353.0, {'su_s': 1.0, 'sg_p': 1.0, 'pg': -1.0}, 0.1),   # satellite of the same kind
             L('singlet', 'a2', 1, 362.786, {'pu': 2.0}, 0.4),
             L('singlet', 'b1', 1, 364.5, {'sg_p': 1.0, 'pu': 1.1}, 0.8),
             L('singlet', 'b2', 1, 364.5, {'sg_p': 1.0, 'pu': 1.1}, 0.8)]
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        ref = os.path.join(td, 'ref.csv')
        open(ref, 'w').write(
            'state,mult,irreps,holes,ke_exp,ke_exp_err,ke_exp2,robust,yield_exp\n'
            'X,singlet,a1,"{""sg_p"": 2}",366.8,0.03,366.9,1,5\n'
            'Sg(pi-2),singlet,a1,"{""pu"": 2}",363.0,0.1,362.9,1,38\n'
            'Dg,singlet,a2+a1,"{""pu"": 2}",362.5,0.1,364.1,0,19\n'
            'Su,singlet,a1,"{""sg_p"": 1, ""su_s"": 1}",359.0,0.04,359.07,1,9\n'
            'Pu,singlet,b1+b2,"{""sg_p"": 1, ""pu"": 1}",364.4,0.07,365.3,0,7\n')
        R = read_reference(ref)
        asg = assign(lines, R)
        check('Delta: anchor a2 and a1 partner with the same hole vector', asg['Dg']['index'] == 5 and
              asg['Dg']['components'] == [5, 1])
        check('Sigma+ (pi^-2) is the other near-degenerate a1 state', asg['Sg(pi-2)']['index'] == 2)
        check('Sigma_u main line, not its satellite', asg['Su']['index'] == 3)
        check('Pi: b1 anchor + b2 partner, widths summed later', asg['Pu']['components'] == [6, 7])
        rows, sc = score(lines, R, asg)
        check('robust median |dKE| (X +0.3, Sg -0.23, Su +0.2) = 0.23', abs(sc['median_abs_err_robust_eV'] - 0.23) < 1e-9)
        check('Pi width summed over components', next(r for r in rows if r['state'] == 'Pu')['gamma_meV_sum'] == 1.6)
        res = os.path.join(td, 'res.json')
        json.dump(dict(lines=lines), open(res, 'w'))
        rc = os.system(f'{sys.executable} {os.path.abspath(__file__)} {res} {ref} {td} > /dev/null 2>&1')
        check('refuses without a measured reference', rc != 0)
        rc = os.system(f'{sys.executable} {os.path.abspath(__file__)} {res} {ref} {td} --no-reference "selftest" '
                       f'--tag t > /dev/null 2>&1')
        check('--no-reference: runs and writes the stamped figure', rc == 0 and os.path.exists(os.path.join(td, '11_t_lines.png')))
        old = [dict(ln, holes={{'sg_p': '3sg', 'su_s': '2su', 'pu': 'pi_u', 'pg': 'pi_g'}[k]: v for k, v in ln['holes'].items()})
               for ln in lines]                                  # the labels of an older driver
        json.dump(dict(lines=old), open(res, 'w'))
        check('label_gap names the unmatched labels', label_gap(old, R)[0] == ['pu', 'sg_p', 'su_s'])
        rc = os.system(f'{sys.executable} {os.path.abspath(__file__)} {res} {ref} {td} --no-reference "selftest" '
                       f'--tag t2 > /dev/null 2>&1')
        check('refuses when no reference hole label occurs in the results', rc != 0 and
              not os.path.exists(os.path.join(td, 't2_assignment.csv')))
    print('SELFTEST', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'selftest':
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('results')
    ap.add_argument('reference')
    ap.add_argument('outdir')
    ap.add_argument('--measured')
    ap.add_argument('--no-reference', dest='no_ref')
    ap.add_argument('--tag', default='auger')
    ap.add_argument('--label', default='(X)MS-RASPT2 + OCA')
    ap.add_argument('--ref-state')
    ap.add_argument('--xlim', type=float, nargs=2)
    a = ap.parse_args()
    if not a.measured and not a.no_ref:
        sys.exit('NO MEASURED REFERENCE: give --measured CSV, or --no-reference "<reason>" (qc-workflow rule 2)')
    os.makedirs(a.outdir, exist_ok=True)
    lines = json.load(open(a.results))['lines']
    ref = read_reference(a.reference)
    gap, have = label_gap(lines, ref)
    if gap:
        sys.exit(f'REFUSE: the reference hole labels {gap} never occur in the computed hole vectors (labels there: '
                 f'{have}). A results file of another driver version, or a typo in the reference: the assignment would '
                 'fall back to energy order. Rerun auger_mol.py collect, or fix the reference labels.')
    asg = assign(lines, ref)
    rows, sc = score(lines, ref, asg, a.ref_state)
    sc.update(tag=a.tag, reference=os.path.basename(a.reference), measured=a.measured and os.path.basename(a.measured),
              no_reference=a.no_ref)
    keys = sorted({k for r in rows for k in r}, key=lambda k: (k not in ('state', 'assigned'), k))
    with open(os.path.join(a.outdir, f'{a.tag}_assignment.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    json.dump(sc, open(os.path.join(a.outdir, f'{a.tag}_scores.json'), 'w'), indent=1)
    figure(lines, rows, read_measured(a.measured) if a.measured else None, a.no_ref,
           os.path.join(a.outdir, f'11_{a.tag}_lines'), a.label, a.xlim)
    print(json.dumps(sc, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
