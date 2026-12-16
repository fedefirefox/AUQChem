# SPDX-License-Identifier: Apache-2.0
"""Self-test of the ukrphase library on synthetic data (no UKRmol+ binaries, no PySCF; numpy, scipy, h5py).

Usage: python -m ukrphase selftest      (from skills/ukrmolplus/scripts; ~5 s; exit 1 on any failure)
Checks: pw-dipole file round trips (UNFORMATTED, FORMATTED, photo_MFDip) and corrupt-marker detection; real-harmonic
orthonormality and the X_1m <-> (y, z, x) mapping; Coulomb-phase recurrence; sigma from the angle-integrated MF
amplitude; dipoles.h5 round trip (sigma equal to IonChannelSet); beta = 2 / I_perp = 0 for an atomic-like p wave and
beta = 0 for an s wave; phase unwrapping / relative phase / tau; the alias-free (v2) orientation-averaged phase;
momentum-space dipoles (MomentumDipole = kspace_dipoles on the grid); phase table; CoreHoleModel inputs; continuum
basis reader; integrals-log and Molden fixers; C2 orientation; localization algebra.
Tested 2026-11-23: all checks PASS (python 3.11, numpy 2.4, scipy 1.17, h5py 3.16).
Provenance: written for the AUQChem release from the checks of a photoionization-dipole project.
"""
import os, sys, tempfile, pathlib, warnings
import numpy as np

from . import HARTREE_EV, HBAR_EV_FS
from .parsers import PWDipoles, read_pw_dipoles, write_pw_dipoles, read_dipelm_mfdip, write_dipelm_mfdip
from .amplitudes import IonChannelSet, real_sph_harm, coulomb_phase
from .orientation import sphere_quadrature, lab_correlations, integrated_correlations, effective_phase
from .phase import valid_mask, unwrap_segments, relative_phase, phase_derivative

FAIL = []


def check(name, ok, detail=''):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f'  ({detail})' if detail else ''), flush=True)
    if not ok:
        FAIL.append(name)


def synthetic_sets(seed=3, nesc=7):
    """Three scattering symmetries, two ion states (thresholds 0 and 0.04 Ry), smooth random amplitudes."""
    rng = np.random.default_rng(seed)
    escat = np.linspace(0.004, 0.6, nesc)
    chans = {1: [(1, 0, 0), (1, 1, 0), (1, 2, 0), (2, 1, 0), (2, 3, 0)],
             2: [(1, 1, 1), (1, 2, 1), (2, 1, 1), (2, 2, 1)],
             3: [(1, 1, -1), (1, 2, -1), (2, 2, -2), (2, 3, -1)]}
    comp = {1: [0, 1, 0], 2: [0, 0, 1], 3: [1, 0, 0]}        # z, x, y polarisation reaches mgvn 1, 2, 3
    sets = []
    for mg, ch in chans.items():
        ichl = np.array([c[0] for c in ch]); lv = np.array([c[1] for c in ch]); mv = np.array([c[2] for c in ch])
        ev = np.where(ichl == 1, 0.0, 0.04)
        a = rng.normal(size=(1, len(ch), 3, 1)) + 1j * rng.normal(size=(1, len(ch), 3, 1))
        D = a * np.exp((0.3 + 1.1j) * escat)[None, None, None, :]
        D = D * np.array(comp[mg])[None, None, :, None]
        sets.append(PWDipoles(f'synthetic_{mg}', f'e + TEST+ - singlet {mg}', mg, 1, 0, -10.0, np.array([-10.5]),
                              np.array([2, 2]), np.array([0, 1]), np.array([0, 0]), ichl, lv, mv, ev, escat.copy(),
                              np.array(comp[mg]), D, {'nset': 1}))
    return sets


def t_parsers(tmp):
    sets = synthetic_sets()
    f = tmp / 'pw.bin'
    write_pw_dipoles(f, sets[:1])
    with open(f, 'ab') as fh:                                        # second set in the same file
        pass
    r = read_pw_dipoles(f)[0]
    s = sets[0]
    ok = (r.mgvn == s.mgvn and np.array_equal(r.ichl, s.ichl) and np.array_equal(r.mvchl, s.mvchl)
          and np.array_equal(r.escat, s.escat) and np.array_equal(r.D, s.D) and r.target_energy == s.target_energy)
    check('UNFORMATTED pw-dipole round trip (bit-exact)', ok)
    ff = tmp / 'pw.txt'
    write_pw_dipoles(ff, sets[:1], form='FORMATTED')
    rf = read_pw_dipoles(ff)[0]
    rel = np.max(np.abs(rf.D - s.D)) / np.max(np.abs(s.D))
    check('FORMATTED pw-dipole round trip (8 digits)', rel < 1e-7 and np.array_equal(rf.lvchl, s.lvchl)
          and rf.meta['format'] == 'FORMATTED', f'max rel {rel:.1e}')
    b = bytearray(f.read_bytes()); b[-1] ^= 0xFF
    (tmp / 'bad.bin').write_bytes(bytes(b))
    try:
        read_pw_dipoles(tmp / 'bad.bin'); ok = False
    except ValueError:
        ok = True
    check('corrupt record marker detected', ok)
    th = np.linspace(0, np.pi, 5); ph = np.linspace(0, 2 * np.pi, 8, endpoint=False)
    mf = (np.arange(5 * 8 * 3 * 4).reshape(5, 8, 3, 4) * (1 + 0.5j)).astype(complex)
    write_dipelm_mfdip(tmp / 'mf', 2, 1, np.linspace(10, 11, 4), th, ph, mf)
    m = read_dipelm_mfdip(tmp / 'mf')
    check('photo_MFDip stream round trip', m['ion_state'] == 2 and np.array_equal(m['MFDip'], mf)
          and np.allclose(m['theta'], th))


def t_harmonics():
    n, w = sphere_quadrature(12, 24)
    th = np.arccos(np.clip(n[:, 2], -1, 1)); ph = np.arctan2(n[:, 1], n[:, 0])
    lm = [(l, m) for l in range(5) for m in range(-l, l + 1)]
    X = np.array([real_sph_harm(l, m, th, ph) for l, m in lm])
    G = 4 * np.pi * (X * w) @ X.T
    err = np.max(np.abs(G - np.eye(len(lm))))
    check('real harmonics orthonormal up to l = 4', err < 1e-12, f'{err:.1e}')
    c = np.sqrt(3 / (4 * np.pi))
    ok = all(np.allclose(real_sph_harm(1, m, th, ph), c * n[:, k], atol=1e-13) for m, k in ((1, 0), (-1, 1), (0, 2)))
    check('X_1,1 ~ x, X_1,-1 ~ y, X_1,0 ~ z (DIPELM)', ok)
    eta = -1 / np.array([0.05, 0.3, 1.0, 4.0])
    err = max(np.max(np.abs(np.angle(np.exp(1j * (coulomb_phase(l + 1, eta) - coulomb_phase(l, eta)
                                                   - np.arctan(eta / (l + 1))))))) for l in range(6))
    check('Coulomb phase recurrence sigma_l+1 - sigma_l = atan(eta/(l+1))', err < 1e-12, f'{err:.1e}')


def t_amplitudes(tmp):
    sets = synthetic_sets()
    ch = IonChannelSet(sets, 2)
    ek = ch.kinetic_energy(); ok = ek > 0
    x, wx = np.polynomial.legendre.leggauss(16)
    phi = np.arange(32) * 2 * np.pi / 32
    A = ch.mf_amplitude(np.arccos(x), phi)                                    # (nt, nphi, 3, nE)
    W = wx[:, None] * (2 * np.pi / 32)
    integ = np.einsum('tp,tpqe->e', W, np.abs(A) ** 2)
    ref = sum(np.sum(np.abs(a) ** 2, axis=0) for a in ch.amp.values())
    err = np.max(np.abs(integ[ok] - ref[ok]) / ref[ok])
    check('angle-integrated |A|^2 = sum |D|^2 (open channels)', err < 1e-12 and np.all(A[..., ~ok] == 0),
          f'{err:.1e}; {np.sum(~ok)} closed energies')
    from .export import build, write_h5, kspace_dipoles, long_table, write_table_csv
    from .observables import load, sigma_beta
    from .kspace import MomentumDipole
    ds = build(None, sets=sets, ip_ha=11.0)
    write_h5(tmp / 'dipoles.h5', ds, {'note': 'synthetic'})
    d = load(tmp / 'dipoles.h5')
    e1, sig, beta = sigma_beta(d, ion=1)
    ref = ch.sigma_mb(11.0)[ok]
    err = np.max(np.abs(sig - ref) / ref)
    check('dipoles.h5 -> sigma equals IonChannelSet.sigma_mb', err < 1e-12 and np.all(np.isfinite(beta)), f'{err:.1e}')
    ks = kspace_dipoles(ds, ntheta=7, nphi=8)
    md = MomentumDipole(tmp / 'dipoles.h5')
    j = int(np.where(ok)[0][1])
    T, P = np.meshgrid(ks['theta'], ks['phi'], indexing='ij')
    kv = ks['k'][1, j] * np.stack([np.sin(T) * np.cos(P), np.sin(T) * np.sin(P), np.cos(T)], -1)
    err = max(np.max(np.abs(md(kv, 2, e) - ks['d'][1, q, j])) / np.max(np.abs(ks['d'][1, q, j]))
              for q, e in enumerate(np.eye(3)))
    check('MomentumDipole = kspace_dipoles on the grid (x, y, z)', err < 1e-12, f'{err:.1e}')
    tab = long_table(ds, e_ref_ev=1.0)
    n = {len(v) for v in tab.values()}
    write_table_csv(tmp / 'phases.csv', tab)
    nrow = len((tmp / 'phases.csv').read_text().splitlines()) - 1
    check('phase table: equal columns, CSV rows', len(n) == 1 and nrow == n.pop() and nrow > 0, f'{nrow} rows')


def _pure_wave(l_wave, nE=5):
    lm = np.array([(l, m) for l in range(2) for m in range(-l, l + 1)])
    B = np.zeros((1, len(lm), 3, nE), complex)
    if l_wave == 1:                                     # D_{1m,q} = c delta(m, q): storage q index y=0, z=1, x=2
        for (m, q) in ((1, 2), (-1, 0), (0, 1)):
            B[0, [i for i, (a, b) in enumerate(lm) if a == 1 and b == m][0], q] = 0.7 - 0.2j
    else:
        B[0, 0, 1] = 1.3
    return dict(B=B, lm=lm, escat_ha=np.linspace(0.1, 1, nE), thr=np.zeros(1), ip=10.0)


def t_orientation():
    from .observables import sigma_beta
    _, _, beta_p = sigma_beta(_pure_wave(1))
    _, _, beta_s = sigma_beta(_pure_wave(0))
    check('beta = 2 for an atomic-like p wave, 0 for an s wave', np.allclose(beta_p, 2, atol=1e-12)
          and np.allclose(beta_s, 0, atol=1e-12), f'{beta_p[0]:.12f}, {beta_s[0]:.12f}')
    d = _pure_wave(1)
    S0, _ = lab_correlations(d['B'][0], d['lm'], 'perp')
    check('p wave: I(k perpendicular to eps) = 0', np.max(np.abs(S0)) < 1e-26, f'{np.max(np.abs(S0)):.1e}')
    n, w = sphere_quadrature()
    check('sphere quadrature weights sum to 1', abs(w.sum() - 1) < 1e-14)
    # v2 effective phase: l = 1 wave with Coulomb phase (Z = 1) and a short-range phase delta = 0.5 rad/eV * E
    e = np.arange(0.0005, 2.0, 0.005)
    k = np.sqrt(2 * e / HARTREE_EV)
    s1 = coulomb_phase(1, -1 / k)
    delta = 0.5 * e
    Bw = np.zeros((4, 3, e.size), complex)
    Bw[3, 2] = -1j * np.exp(1j * (s1 + delta))                         # (-i)^1 e^{i sigma_1} conj(e^{-i delta})
    _, C1 = integrated_correlations(Bw)
    v2 = effective_phase(C1, e, e_ref_ev=1.0)
    v1 = effective_phase(C1, e, e_ref_ev=1.0, coulomb_l=None)
    i = int(np.argmin(np.abs(e - 1.0)))
    exact = (s1 - s1[i]) + (delta - delta[i])
    err2 = np.max(np.abs(v2['phi'] - exact)); err1 = np.max(np.abs(v1['phi'] - exact))
    tau_cc = np.max(np.abs(v2['tau_cc'] - HBAR_EV_FS * 0.5))
    check('v2 effective phase exact through the threshold Coulomb phase; v1 aliases', err2 < 1e-9 and err1 > 1.0
          and tau_cc < 1e-9, f'v2 {err2:.1e} rad, v1 {err1:.1f} rad, tau_cc error {tau_cc:.1e} fs')


def t_phase():
    e = np.linspace(0.5, 20, 200)
    phi_true = 0.7 * e - 3.0
    amp = np.exp(1j * phi_true) * (1 + 0.1 * e)
    amp[80:90] = 0.0                                                   # a gap: two segments
    ok = valid_mask(amp, e)
    unw, seg, jumps = unwrap_segments(np.angle(amp), ok)
    rel, eref = relative_phase(unw, seg, e, 15.0)
    d, tau = phase_derivative(unw, seg, e)
    m = seg == seg[np.argmin(np.abs(e - 15.0))]
    good = (len(set(seg[seg >= 0])) == 2 and not jumps.any() and np.all(np.isnan(rel[~m]))
            and np.allclose(rel[m], 0.7 * (e[m] - eref), atol=1e-10) and np.allclose(tau[ok], HBAR_EV_FS * 0.7, atol=1e-9))
    check('segments, unwrapping, relative phase, tau = hbar dphi/dE', good)


def t_inputs(tmp):
    from .inputs import CoreHoleModel, read_continuum_basis, parse_integrals_orbitals, fix_pyscf_molden
    m = CoreHoleModel(name='TEST', irreps=['A1', 'B1', 'B2', 'A2'], sym_op=['YZ', 'XZ'], nocc=[3, 1, 1, 0],
                      nob0=[6, 3, 3, 1], holes=[[0, 1], [0, 2]], nelect=10, molden='target.molden', rmatrix_radius=10.0,
                      continuum_exponents={0: [1.0, 0.5], 1: [0.8], 2: [0.6]}, nob=[20, 10, 10, 5], hole_label='X1s')
    txt = [m.integrals_inp(), m.target_denprop(), m.dipelm()]
    for k in range(2):
        txt += [m.target_congen(k), m.target_scatci(k)]
    for S in m.scattering_irreps:
        txt += [m.scattering_congen(S), m.scattering_scatci(S)]
    for S in m.dipole_irreps:
        txt += [m.scattering_cdenprop(S), m.swinterf(S, [2, 1]), m.rsolve(S)]
    allt = '\n'.join(txt)
    nopen = sum(1 for l in allt.splitlines() if l.lstrip().startswith('&'))
    nclose = sum(1 for l in allt.splitlines() if l.strip() == '/')
    check('CoreHoleModel: balanced namelists, irreps of x/y/z, dipole irreps',
          nopen == nclose and nopen > 20 and [m.comp_irrep(c) for c in 'xyz'] == [2, 1, 3]
          and m.dipole_irreps == [1, 2, 3] and 'lu_pw_dipoles     = 141,142,143' in m.dipelm()
          and 'X1s hole 2' in m.target_congen(1) and 'idtarg = 2,1' in m.swinterf(1, [2, 1]),
          f'{nopen} namelists')
    head = "&atom\n  q = 0.0,\n  iqm = 2,\n  jco = {},\n! test continuum\n/\n"
    body = ''.join(f'    1    1\n {e:.6f}    1.\n' for e in (0.9, 0.3, 0.1, 0.5, 0.2))
    (tmp / 'c1').write_text(head.format('3,2') + body)
    (tmp / 'c2').write_text(head.format('2,2') + body)               # inconsistent: 4 declared, 5 present
    r1 = read_continuum_basis(tmp / 'c1')
    with warnings.catch_warnings(record=True) as wl:
        warnings.simplefilter('always')
        r2 = read_continuum_basis(tmp / 'c2')
    check('continuum basis reader (consistent + inconsistent jco)', r1 == {0: [0.9, 0.3, 0.1], 1: [0.5, 0.2]}
          and r2 == r1 and len(wl) == 1)
    (tmp / 'log').write_text(''.join(f' 3.1 Orbitals for symmetry  {i + 1}, for target, PCO, continuum'
                                     f'   {a}   0   {b}\n' for i, (a, b) in enumerate(((6, 14), (3, 7)))))
    check('integrals log -> (nob0, nob)', parse_integrals_orbitals(tmp / 'log') == ([6, 3], [20, 10]))
    (tmp / 'p.molden').write_text('[Molden Format]\n[5d]\n[MO]\n Sym= A1\n Sym= B1\n Sym= A1\n')
    cnt = fix_pyscf_molden(tmp / 'p.molden', tmp / 'f.molden', ['A1', 'B1'])
    out = (tmp / 'f.molden').read_text()
    check('PySCF Molden fixer: [5D], Sym= n.k labels', '[5D]' in out and ' Sym= 2.1' in out and ' Sym= 1.2' in out
          and cnt == {'A1': 2, 'B1': 1})


def t_geometry(tmp):
    from .geometry import orient_c2, write_xyz, read_xyz, center_of_mass
    X0 = np.array([[0.7, 0.1, 0.0], [-0.7, -0.1, 0.0], [0.9, 0.8, 0.5], [-0.9, -0.8, 0.5], [0.0, 0.0, -0.6]])
    sym = ['O', 'O', 'H', 'H', 'N']
    rng = np.random.default_rng(5)
    Q, _ = np.linalg.qr(rng.normal(size=(3, 3)))
    X = X0 @ Q.T + np.array([1.0, -2.0, 0.5])
    write_xyz(tmp / 'm.xyz', sym, X, 'synthetic C2 molecule')
    s2, X2, _ = read_xyz(tmp / 'm.xyz')
    Xo, Xs, rep = orient_c2(s2, X2, ntrial=2000)
    C2 = np.diag([-1.0, -1.0, 1.0])
    perm = rep['perm']
    dm = lambda Y: np.linalg.norm(Y[:, None] - Y[None], axis=-1)
    ok = (rep['rms_c2_A'] < 1e-6 and np.allclose(Xs[perm] @ C2.T, Xs, atol=1e-12)
          and np.linalg.norm(center_of_mass(s2, Xs)) < 1e-12 and np.allclose(dm(Xs), dm(X0), atol=1e-6))
    check('C2 orientation + exact symmetrisation', ok, f"rms {rep['rms_c2_A']:.1e} A, max disp {rep['max_disp_A']:.1e} A")
    try:
        center_of_mass(['Xq'], [[0, 0, 0]]); ok = False
    except KeyError:
        ok = True
    check('unknown element refused by the mass table', ok)


def t_localize(tmp):
    from .localize import denprop_signed_dipoles, localized_amplitudes, c2_partner_check
    (tmp / 'den.out').write_text(' header\n1  2  0  1  0 19  1  0 -0.5D+00\n1  2  0  1  0 19  1  1  0.25D+00\n'
                                 '1  2  0  1  0 19  1 -1  0.125D+00\n')
    T = denprop_signed_dipoles(tmp / 'den.out', 2)
    check('DENPROP signed transition dipoles (x, y, z; symmetric)',
          np.allclose(T[1, 0], [0.25, 0.125, -0.5]) and np.allclose(T[0, 1], T[1, 0]) and np.isnan(T[0, 0]).all())
    from .export import build
    sets = synthetic_sets()
    for s in sets:
        s.evchl = np.zeros_like(s.evchl)                                   # degenerate holes
    ds = build(None, sets=sets)
    L = localized_amplitudes(ds, dict(U=np.eye(2), s=np.ones(2), idtarg=[1, 2]))
    ok = ds['escat_ha'] > 0
    err = np.max(np.abs(L['B'] - ds['B'][0][..., ok]))
    check('localized_amplitudes: U = 1, s = 1 reproduces the channels', err < 1e-12, f'{err:.1e}')
    sig = np.array([-1, 1, -1])[None, :, None]
    par = np.array([(-1) ** abs(int(m)) for l, m in ds['lm']])[:, None, None]
    Bp = np.stack([ds['B'][0, 0], -par * sig * ds['B'][0, 0]])
    check('C2 partner relation check', c2_partner_check(Bp, ds['lm'], [(0, 1)]) < 1e-14)


def main():
    import h5py  # noqa: F401  (fail early with a clear message if missing)
    with tempfile.TemporaryDirectory() as t:
        tmp = pathlib.Path(t)
        print('ukrphase selftest')
        for f in (t_parsers, t_amplitudes, t_inputs, t_geometry, t_localize):
            f(tmp)
        t_harmonics(); t_orientation(); t_phase()
    print(f"== {'FAILED: ' + ', '.join(FAIL) if FAIL else 'all ukrphase checks PASS'}")
    return 1 if FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
