#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""auger_gates.py - scientific gates of an auger_mol.py state run, before any comparison with experiment.

Gates (the core-hole gate G2 is openmolcas/scripts/core_hole_gate.py with the localized 1s as --ref-orb):
  G1 partition   the RAS1 orbital has Mulliken weight >= 0.95 on the core atom; every RAS2 virtual has the parity
                 sign and dominant l its selector asked for (orbital_partition.json). The SCF Mulliken l-weights of
                 diffuse virtuals can be unphysical: G4 is the real proof of the active-space character.
  G3 roots       in every dication (mult, irrep) block the lowest computed KE is below --window-lo, so the measured
                 window is fully covered by the computed roots (results.json).
  G4 character   after every dication SA-RASSCF: with an inversion centre every active orbital has |parity| >= 0.95;
                 with spec "active_expect" {irrep: [labels]} the labels per irrep match (rasscf.h5 files).
Usage: auger_gates.py SPEC STATEDIR --window-lo KE [--results FILE] [--json OUT]   exit 0 all PASS, 1 a FAIL
  --results: default STATEDIR/results.json, else the only STATEDIR/results_*.json (auger_mol.py collect --oca NAME)
       auger_gates.py selftest
Tested 2026-12-11: selftest (partition, root coverage and a synthetic rasscf.h5 for G4). On the primary N2 KLL run of
Example F with active_expect a1 {sg_s su_s sg_p su_p}, b1/b2 {pu pg}: G1, G3, G4 PASS, as the project gate tool
(which also passed the five sensitivity and displaced-geometry runs).
Provenance: generalized from a project gate script.
"""
import argparse
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import auger_mol as am  # noqa: E402


def gate_g1(spec, rep):
    msgs, ok = [], True
    for ir in rep['irreps']:
        for o in ir['orbitals']:
            if o['type'] == '1' and o['w_core_atom'] < 0.95:
                ok = False
                msgs.append(f"irrep {ir['irrep']}: RAS1 weight on {spec['core_atom']} {o['w_core_atom']}")
        sel = spec.get('ras2_virtual_select', {}).get(str(ir['irrep']), [])
        virt = [o for o in ir['orbitals'] if o['type'] == '2' and o['occ'] < 0.5]
        for q, o in zip(sel, virt):
            ldom = int(max(o['w_l'], key=o['w_l'].get))
            if (q.get('parity') is not None and (o['parity'] or 0) * q['parity'] <= 0) or \
                    ('l' in q and ldom != q['l']):
                ok = False
                msgs.append(f"irrep {ir['irrep']}: RAS2 virtual {o['scf_index']} parity {o['parity']} l {ldom}")
    return dict(status='PASS' if ok else 'FAIL', notes=msgs or ['RAS1 on the core atom; RAS2 virtuals by character'])


def gate_g3(spec, lines, window_lo):
    notes, ok = [], True
    blocks = {}
    for ln in lines:
        blocks.setdefault((ln['mult'], ln['irrep_label']), []).append(ln['KE_eV'])
    for (m, irr), ke in sorted(blocks.items()):
        good = min(ke) < window_lo
        ok &= good
        notes.append(f'{m} {irr}: lowest KE of {len(ke)} roots {min(ke):.2f} eV {"<" if good else ">="} {window_lo}')
    return dict(status='PASS' if ok else 'FAIL', notes=notes)


def gate_g4(spec, h5files):
    notes, ok = [], True
    expect = spec.get('active_expect')
    for f in h5files:
        act, _ = am.dication_characters(f, spec)
        par = [abs(a['parity']) for a in act if a['parity'] is not None and a['label'] != 'core']
        if par and min(par) < 0.95:
            ok = False
            notes.append(f'{os.path.basename(f)}: an active orbital has |parity| {min(par):.2f} < 0.95 (mixed g/u)')
        if expect:
            for irr, labs in expect.items():
                got = sorted(a['label'] for a in act if a['irrep'] == int(irr) and a['label'] != 'core')
                if got != sorted(labs):
                    ok = False
                    notes.append(f'{os.path.basename(f)} irrep {irr}: active {got}, expected {sorted(labs)}')
    return dict(status='PASS' if ok else 'FAIL', notes=notes or [f'{len(h5files)} dication JobIphs: characters kept'])


def selftest():
    import tempfile
    import h5py
    ok = True

    def check(n, c):
        nonlocal ok
        ok &= bool(c)
        print(f'{"OK  " if c else "FAIL"} {n}')
    spec = dict(core_atom='N1', ras2_virtual_select={'1': [{'parity': -1, 'l': 1}]}, irreps=['a1'], linear=True,
                active_expect={'1': ['sg_s', 'su_p']})
    rep = dict(irreps=[dict(irrep=1, orbitals=[
        dict(type='1', w_core_atom=1.0, occ=2.0, parity=0.0, w_l={'0': 1.0}, scf_index=1),
        dict(type='2', w_core_atom=0.5, occ=2.0, parity=1.0, w_l={'0': 0.9, '1': 0.1}, scf_index=2),
        dict(type='2', w_core_atom=0.5, occ=0.0, parity=-1.0, w_l={'0': -3.0, '1': 4.0}, scf_index=4)])])
    check('G1 PASS on a correct partition', gate_g1(spec, rep)['status'] == 'PASS')
    rep['irreps'][0]['orbitals'][2]['parity'] = 1.0
    check('G1 FAIL when the RAS2 virtual has the wrong parity', gate_g1(spec, rep)['status'] == 'FAIL')
    lines = [dict(mult='singlet', irrep_label='a1', KE_eV=k) for k in (367.0, 352.0)] + \
            [dict(mult='triplet', irrep_label='a1', KE_eV=k) for k in (366.0, 360.0)]
    g3 = gate_g3(spec, lines, 356.0)
    check('G3 FAIL when a block does not reach below the window', g3['status'] == 'FAIL')
    with tempfile.TemporaryDirectory() as td:
        f = os.path.join(td, 'x_D1_1.rasscf.h5')
        ids = np.array([[1, 1, 0, 0], [2, 1, 0, 0], [1, 2, 1, 0], [2, 2, 1, 0]])
        C = np.array([[1, 1, 0, 0], [1, 1, 0, 0], [0, 0, 1, 1], [1, -1, 0, 0]], float) / np.sqrt(2)
        with h5py.File(f, 'w') as h:
            h['BASIS_FUNCTION_IDS'] = ids
            h['CENTER_LABELS'] = np.array([b'N1', b'N2'])
            h['AO_OVERLAP_MATRIX'] = np.eye(4).ravel()
            h['MO_VECTORS'] = C.ravel()
            h['MO_TYPEINDICES'] = np.array([b'i', b'2', b'2', b's'])
            h['DENSITY_MATRIX'] = np.array([np.diag([2.0, 0.1])])
            h.attrs['NBAS'] = np.array([4])
            h.attrs['IRREP_LABELS'] = np.array([b'a1'])
        g4 = gate_g4(spec, [f])
        check('G4 PASS: sg_s and su_p (pz1 + pz2 is sigma_u) with |parity| = 1', g4['status'] == 'PASS')
        g4b = gate_g4(dict(spec, active_expect={'1': ['sg_s', 'sg_p']}), [f])
        check('G4 FAIL when the labels differ from active_expect', g4b['status'] == 'FAIL')
    print('SELFTEST', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'selftest':
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('spec')
    ap.add_argument('sdir')
    ap.add_argument('--window-lo', type=float, required=True)
    ap.add_argument('--results')
    ap.add_argument('--json')
    a = ap.parse_args()
    spec = am.load_spec(a.spec)
    rep = json.load(open(os.path.join(a.sdir, 'orbital_partition.json')))
    res = a.results or os.path.join(a.sdir, 'results.json')
    if not os.path.exists(res):
        import glob
        cand = glob.glob(os.path.join(a.sdir, 'results_*.json'))
        if len(cand) != 1:
            sys.exit(f'give --results: {len(cand)} results_*.json in {a.sdir}')
        res = cand[0]
    lines = json.load(open(res))['lines']
    meta = json.load(open(os.path.join(a.sdir, 'states_meta.json')))
    h5 = [os.path.join(a.sdir, f"{spec['name']}_{t}.rasscf.h5") for sp in spec['dication_spins']
          for t in meta['jobs'][str(sp)][1:]]
    out = dict(G1=gate_g1(spec, rep), G3=gate_g3(spec, lines, a.window_lo), G4=gate_g4(spec, h5))
    print(json.dumps(out, indent=1))
    if a.json:
        json.dump(out, open(a.json, 'w'), indent=1)
    return 0 if all(v['status'] == 'PASS' for v in out.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
