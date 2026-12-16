#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""oca_table_check.py - sanity check of an AugerOca one-centre integral table (OCA.dat) before trusting its widths.

Theory in two lines: OCA.dat holds per element < 1s | I J > Auger integrals (I,J = 2s 2pz 2px 2py 3s 3p..., partial
wave L, M) that vary smoothly along a period; a transcription error shows as one element far off its neighbours.
Layout read as AugerOca's oca_integrals.py does: comment lines start with '#', then blocks of 84 rows (I J L M G) in
the order C, O, N, F, Ne, S, Cl, Mg, P, Ar, Al.
Checks:
  ratio    per element R = G(1,2,1,0)/G(2,1,1,0) vs the median of its period (2nd row C N O F Ne; 3rd row Mg Al P S
           Cl Ar); FAIL if off by more than --factor (default 3).
  entries  every non-zero |G| vs the period median of the same (I,J,L,M); FAIL if off by more than --factor.
  copies   identical non-zero values (to 1e-12 relative) shared by different elements: WARN (possible copy error).
  signs    per (L, M) channel, the sign pattern of the entries vs the period majority: a pattern equal up to one
           global sign is reported as INFO (harmless: AugerOca sums |M_LM|^2 over channels), any other as WARN.
Usage: oca_table_check.py OCA.dat [--factor 3] [--json OUT]    exit 0 = no FAIL, 1 = FAIL, 2 = unreadable
       oca_table_check.py selftest
Tested 2026-12-11: selftest (smooth synthetic table, an injected 10x outlier, a copied value, a whole-channel sign
flip (INFO) and one flipped entry (WARN)). On the table shipped in
OpenMolcas v26.06 Tools/AugerOca it flags N (1,J,1,M) (R = 18.5 vs period median 1.97, entries 8.8x; reported-bugs
OM-001) and warns that C and O share G(1,2,1,0). Both that table and the McGuire table of PyPI auger-oca 2.0.0 flag Ar
(1,J,1,M) and (5,J,1,M) at 3.2-3.3x the 3rd-row median (suspected, OM-004); the McGuire table passes N.
Provenance: written for the AUQChem auger skill after the N2 KLL benchmark (Example D).
"""
import argparse
import json
import sys

import numpy as np

ORDER = ['C', 'O', 'N', 'F', 'Ne', 'S', 'Cl', 'Mg', 'P', 'Ar', 'Al']
PERIOD = {'C': 2, 'N': 2, 'O': 2, 'F': 2, 'Ne': 2, 'Mg': 3, 'Al': 3, 'P': 3, 'S': 3, 'Cl': 3, 'Ar': 3}
NROW = 84


def read_table(path):
    rows = []
    for ln in open(path):
        t = ln.split()
        if not t or ln.lstrip().startswith('#'):
            continue
        rows.append(t)
    if len(rows) % NROW:
        raise ValueError(f'{len(rows)} numeric rows, not a multiple of {NROW}')
    tab = {}
    for k in range(len(rows) // NROW):
        el = ORDER[k] if k < len(ORDER) else f'el{k}'
        tab[el] = {tuple(int(x) for x in r[:4]): float(r[4]) for r in rows[k * NROW:(k + 1) * NROW]}
    return tab


def check(tab, factor=3.0):
    fails, warns, ratios = [], [], {}
    for el, d in tab.items():
        a, b = d.get((1, 2, 1, 0)), d.get((2, 1, 1, 0))
        if a and b:
            ratios[el] = a / b
    for per in (2, 3):
        els = [e for e in ratios if PERIOD.get(e) == per]
        if len(els) < 3:
            continue
        med = float(np.median([ratios[e] for e in els]))
        for e in els:
            if not (med / factor <= ratios[e] <= med * factor):
                fails.append(f'ratio {e}: G(1,2,1,0)/G(2,1,1,0) = {ratios[e]:.2f}, period-{per} median {med:.2f}')
        keys = set().union(*(tab[e].keys() for e in els))
        for k in sorted(keys):
            vals = {e: abs(tab[e].get(k, 0.0)) for e in els if abs(tab[e].get(k, 0.0)) > 0}
            if len(vals) < 3:
                continue
            m = float(np.median(list(vals.values())))
            for e, v in vals.items():
                if not (m / factor <= v <= m * factor):
                    fails.append(f'entry {e} {k}: |G| = {v:.4e}, period-{per} median {m:.4e} ({v / m:.1f}x)')
    shared = {}                                        # (element, element) -> [keys with identical non-zero values]
    els = list(tab)
    for a_, e in enumerate(els):
        for e2 in els[a_ + 1:]:
            for k, v in tab[e].items():
                v2 = tab[e2].get(k, 0.0)
                if v != 0 and abs(v - v2) <= 1e-12 * abs(v):
                    shared.setdefault((e, e2), []).append(k)
    for (e, e2), ks in shared.items():
        warns.append(f'copy? {e} and {e2} share {len(ks)} identical non-zero entries, e.g. G{ks[0]} = '
                     f'{tab[e][ks[0]]!r}')
    info = []
    for per in (2, 3):
        els = [e for e in tab if PERIOD.get(e) == per]
        chans = sorted({(k[2], k[3]) for e in els for k in tab[e]})
        for ch in chans:
            keys = sorted({k for e in els for k in tab[e] if (k[2], k[3]) == ch})
            S = np.array([[np.sign(tab[e].get(k, 0.0)) for k in keys] for e in els])
            maj = np.sign(S.sum(axis=0))                           # per-entry majority sign (zeros ignored)
            for e, s in zip(els, S):
                valid = (s != 0) & (maj != 0)                      # compare only entries non-zero in both
                if valid.sum() < 2 or np.all(s[valid] == maj[valid]):
                    continue
                if np.all(s[valid] == -maj[valid]):
                    info.append(f'sign {e} (L,M)={ch}: whole channel flipped vs the period majority (harmless for rates)')
                else:
                    warns.append(f'sign {e} (L,M)={ch}: relative sign pattern differs from the period majority')
    return dict(ratios=ratios, fails=fails, warnings=warns, info=info,
                shared={f'{e}-{e2}': [list(k) for k in ks] for (e, e2), ks in shared.items()})


def selftest():
    ok = True
    rng = np.random.default_rng(0)
    rows = []
    keys = [(1, 2, 1, 0), (2, 1, 1, 0)] + [(i, j, l, 0) for l in (0, 2) for i in range(1, 9) for j in range(1, 9)]
    base = {k: rng.uniform(0.002, 0.01) for k in keys[:NROW]}
    for k, el in enumerate(ORDER):
        for key, v in base.items():
            rows.append((el, key, v * (1 + 0.05 * k) * (1.0 if key != (1, 2, 1, 0) else 2.0)))
    import os
    import tempfile
    made = []

    def write(rows_):
        f = tempfile.NamedTemporaryFile('w', suffix='.dat', delete=False)
        made.append(f.name)
        f.write('# synthetic\n')
        for el, key, v in rows_:
            f.write(' '.join(str(x) for x in key) + f' {v:.13f}\n')
        f.close()
        return f.name
    r0 = check(read_table(write(rows)))
    good = not r0['fails']
    ok &= good
    print(f'{"OK  " if good else "FAIL"} smooth table: no FAIL ({len(r0["fails"])})')
    bad = [(el, key, v * (10 if el == 'N' and key[0] == 1 and key[2] == 1 else 1)) for el, key, v in rows]
    r1 = check(read_table(write(bad)))
    good = any(f.startswith('ratio N') for f in r1['fails'])
    ok &= good
    print(f'{"OK  " if good else "FAIL"} 10x outlier in N (1,J,1,M) flagged')
    cp = [(el, key, (rows[0][2] if (el in ('C', 'O') and key == rows[0][1]) else v)) for el, key, v in rows]
    r2 = check(read_table(write(cp)))
    good = any('C' in w and 'O' in w for w in r2['warnings'])
    ok &= good
    print(f'{"OK  " if good else "FAIL"} value copied between C and O warned')
    fl = [(el, key, -v if (el == 'F' and key[2] == 0) else v) for el, key, v in rows]
    r3 = check(read_table(write(fl)))
    good = any(i.startswith('sign F (L,M)=(0, 0)') for i in r3['info']) and not any('sign F' in w for w in r3['warnings'])
    ok &= good
    print(f'{"OK  " if good else "FAIL"} whole-channel sign flip in F -> INFO, not WARN')
    one = [(el, key, -v if (el == 'Ne' and key == (2, 1, 1, 0)) else v) for el, key, v in rows]
    r4 = check(read_table(write(one)))
    good = any('sign Ne (L,M)=(1, 0)' in w for w in r4['warnings'])
    ok &= good
    print(f'{"OK  " if good else "FAIL"} one flipped entry in Ne -> WARN')
    for f in made:
        os.remove(f)
    print('SELFTEST', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'selftest':
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('table')
    ap.add_argument('--factor', type=float, default=3.0)
    ap.add_argument('--json')
    a = ap.parse_args()
    try:
        tab = read_table(a.table)
    except (OSError, ValueError) as e:
        print(f'unreadable table: {e}')
        return 2
    r = check(tab, a.factor)
    for e, v in r['ratios'].items():
        print(f'  {e:3s} G(1,2,1,0)/G(2,1,1,0) = {v:7.2f}')
    for f in r['fails']:
        print('FAIL', f)
    for w in r['warnings']:
        print('WARN', w)
    for i in r.get('info', []):
        print('INFO', i)
    print('TABLE CHECK', 'FAIL' if r['fails'] else 'PASS', f'({len(r["fails"])} fail, {len(r["warnings"])} warn)')
    if a.json:
        json.dump(r, open(a.json, 'w'), indent=1)
    return 1 if r['fails'] else 0


if __name__ == '__main__':
    sys.exit(main())
