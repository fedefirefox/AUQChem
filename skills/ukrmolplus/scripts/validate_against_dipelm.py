#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Gate B: independent reconstruction of DIPELM sigma and complex MF amplitudes from the RSOLVE pw-dipole files.

Theory: sigma_i = 4 pi^2 alpha omega (1/3) sum |D|^2 a0^2 and A_i(k, q) = sum_lm X_lm(k) (-i)^l e^{i sigma_l} conj(D)
(ukrphase.amplitudes); DIPELM writes the same quantities (photo_xsec, photo_MFDip_ion_state_i_neutral_state_1).
Agreement shows that the files are read, the conventions are right and the energy/IP bookkeeping is consistent.

Usage
  python validate_against_dipelm.py RUN_DIR [--ip HA] [--pw fort.141 fort.142 ...] [--json out.json]
      RUN_DIR holds the pw-dipole files, photo_xsec and (optionally) photo_MFDip_* files from DIPELM.
      --ip: photon energy = escat + IP [Ha]; default model.json ip_used_ha / first_ip_ha, else the calculated IP.
      --pw: default fort.(140+S) for the dipole irreps of model.json, else every fort.14? file.
      Exit 0 if sigma (rel. < 1e-3, photo_xsec has 5 digits), photon energies (rel. < 1e-4) and MF amplitudes
      (rel. < 1e-8) agree; 1 otherwise. Writes validation_gateB.json in RUN_DIR unless --json is given.
  python validate_against_dipelm.py selftest
      synthetic run (pw files + DIPELM-format photo_xsec / photo_MFDip): PASS, then a perturbed MF phase must FAIL.
Tested 2026-11-23: selftest PASS (< 5 s); on a CH4 C 1s run (UNFORMATTED) sigma 4.2e-5, MF 1.6e-14; on the UKRmol-out
PCCHF_A test (FORMATTED, 30 ion states) sigma 4.7e-5, MF 6.8e-11.
Provenance: generalized from a photoionization-dipole project (gate B script + the post-processing validation).
"""
import argparse, glob, json, pathlib, sys, tempfile
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from ukrphase import HARTREE_EV                                         # noqa: E402
from ukrphase.parsers import read_pw_dipoles, read_dipelm_mfdip       # noqa: E402
from ukrphase.amplitudes import IonChannelSet                          # noqa: E402

TOL = dict(sigma=1e-3, ephot=1e-4, mf=1e-8)


def default_pw(run):
    mj = run / 'model.json'
    if mj.exists():
        from ukrphase.inputs import CoreHoleModel
        cfg = json.loads(mj.read_text())
        m = CoreHoleModel(**{k: v for k, v in cfg.items() if k in CoreHoleModel.__dataclass_fields__})
        files = [run / f'fort.{140 + S}' for S in m.dipole_irreps]
        if all(f.exists() for f in files):
            return files
    return [pathlib.Path(f) for f in sorted(glob.glob(str(run / 'fort.14?')))]


def default_ip(run, sets):
    mj = run / 'model.json'
    if mj.exists():
        cfg = json.loads(mj.read_text())
        for k in ('ip_used_ha', 'first_ip_ha'):
            if cfg.get(k) is not None:
                return float(cfg[k])
    return float(sets[0].target_energy - sets[0].bound_energies[0])


def validate(run, sets, ip, tol=TOL):
    """Return the report dict (with 'passed')."""
    run = pathlib.Path(run)
    rep = dict(n_sets=len(sets), symmetries=[int(s.mgvn) for s in sets], n_energies=int(sets[0].escat.size), ip_ha=ip)
    ions = sorted({int(i) for s in sets for i in s.ichl})
    xs_file = run / 'photo_xsec'
    if xs_file.exists():
        xs = np.atleast_2d(np.loadtxt(xs_file))
        omega_ev = (sets[0].escat + ip) * HARTREE_EV
        rep['ephot_vs_dipelm_max_rel'] = float(np.max(np.abs(xs[:, 0] - omega_ev) / omega_ev)) \
            if xs.shape[0] == omega_ev.size else float('inf')
        worst = 0.0
        for ion in ions:
            if ion >= xs.shape[1]:
                continue
            mine = IonChannelSet(sets, ion).sigma_mb(ip)
            ref = xs[:, ion]
            m = ref > 1e-3 * max(ref.max(), 1e-300)
            if m.any():
                worst = max(worst, float(np.max(np.abs(mine[m] - ref[m]) / ref[m])))
        rep['sigma_vs_dipelm_max_rel'] = worst
    worst_a = worst_p = None
    for f in sorted(glob.glob(str(run / 'photo_MFDip_ion_state_*_neutral_state_1'))):
        mf = read_dipelm_mfdip(f)
        ch = IonChannelSet(sets, mf['ion_state'])
        A = ch.mf_amplitude(mf['theta'], mf['phi'])
        Bm = mf['MFDip']
        ok = ch.kinetic_energy() > 0
        a = float(np.max(np.abs(A[..., ok] - Bm[..., ok])) / np.max(np.abs(Bm[..., ok])))
        w = np.abs(Bm[..., ok]) > 1e-3 * np.abs(Bm[..., ok]).max()
        p = float(np.max(np.abs(np.angle(A[..., ok][w] / Bm[..., ok][w]))))
        rep[f'mfdip_ion{mf["ion_state"]}_relerr'] = a
        rep[f'mfdip_ion{mf["ion_state"]}_maxdphase'] = p
        worst_a = a if worst_a is None else max(worst_a, a)
        worst_p = p if worst_p is None else max(worst_p, p)
    if worst_a is not None:
        rep['mfdip_vs_dipelm_max_rel'] = worst_a
        rep['mfdip_vs_dipelm_max_dphase_rad'] = worst_p
    checks = [rep.get('sigma_vs_dipelm_max_rel', np.inf) < tol['sigma'],
              rep.get('ephot_vs_dipelm_max_rel', np.inf) < tol['ephot'],
              rep.get('mfdip_vs_dipelm_max_rel', 0.0) < tol['mf']]
    rep['compared'] = [k for k in ('sigma_vs_dipelm_max_rel', 'mfdip_vs_dipelm_max_rel') if k in rep]
    rep['passed'] = bool(all(checks) and 'sigma_vs_dipelm_max_rel' in rep)
    return rep


def selftest():
    from ukrphase.selftest import synthetic_sets
    from ukrphase.parsers import write_pw_dipoles, write_dipelm_mfdip
    ok = True
    with tempfile.TemporaryDirectory() as t:
        run = pathlib.Path(t)
        sets = synthetic_sets()
        for s in sets:
            write_pw_dipoles(run / f'fort.{140 + s.mgvn}', [s])
        sets = [s for f in sorted(run.glob('fort.14?')) for s in read_pw_dipoles(f)]
        ip = 11.0
        cols = [(sets[0].escat + ip) * HARTREE_EV] + [IonChannelSet(sets, i).sigma_mb(ip) for i in (1, 2)]
        np.savetxt(run / 'photo_xsec', np.array(cols).T, fmt='%20.5E')        # DIPELM: E12.5-like precision
        th = np.linspace(0, np.pi, 7); ph = np.linspace(0, 2 * np.pi, 12, endpoint=False)
        for ion in (1, 2):
            A = IonChannelSet(sets, ion).mf_amplitude(th, ph)
            write_dipelm_mfdip(run / f'photo_MFDip_ion_state_{ion}_neutral_state_1', ion, 1, cols[0] / HARTREE_EV, th, ph, A)
        r = validate(run, sets, ip)
        print(f"  {'PASS' if r['passed'] else 'FAIL'}  synthetic run agrees (sigma {r['sigma_vs_dipelm_max_rel']:.1e}, "
              f"MF {r['mfdip_vs_dipelm_max_rel']:.1e})")
        ok &= r['passed']
        A = IonChannelSet(sets, 2).mf_amplitude(th, ph) * np.exp(0.01j)
        write_dipelm_mfdip(run / 'photo_MFDip_ion_state_2_neutral_state_1', 2, 1, cols[0] / HARTREE_EV, th, ph, A)
        r2 = validate(run, sets, ip)
        print(f"  {'PASS' if not r2['passed'] else 'FAIL'}  perturbed MF phase (0.01 rad) is detected "
              f"(max dphase {r2['mfdip_vs_dipelm_max_dphase_rad']:.3f} rad)")
        ok &= not r2['passed']
        r3 = validate(run, sets, ip + 0.01)
        print(f"  {'PASS' if not r3['passed'] else 'FAIL'}  wrong IP (+0.01 Ha) is detected "
              f"(photon-energy rel. {r3['ephot_vs_dipelm_max_rel']:.1e})")
        ok &= not r3['passed']
    print('== validate_against_dipelm selftest', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['selftest']:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('run_dir'); ap.add_argument('--ip', type=float)
    ap.add_argument('--pw', nargs='+'); ap.add_argument('--json')
    a = ap.parse_args(argv)
    run = pathlib.Path(a.run_dir).resolve()
    files = [run / f for f in a.pw] if a.pw else default_pw(run)
    if not files:
        print(f'no pw-dipole files in {run}'); return 2
    sets = [s for f in files for s in read_pw_dipoles(f)]
    ip = a.ip if a.ip is not None else default_ip(run, sets)
    rep = validate(run, sets, ip)
    rep['pw_files'] = [pathlib.Path(f).name for f in files]
    out = pathlib.Path(a.json) if a.json else run / 'validation_gateB.json'
    out.write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))
    print('gate B', 'PASS' if rep['passed'] else 'FAIL', '->', out)
    return 0 if rep['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
