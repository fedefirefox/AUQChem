#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""XCHEM run gate: compare an XCHEM run with a reference run file by file, with the arbitrary signs and phases removed.

Theory: box eigenvalues are variational energies (compared in hartree); eigenphases are defined modulo pi; eigenchannel
vectors carry an arbitrary sign per column; dipole transition amplitudes carry the arbitrary sign of the bound box
state, so a file agrees up to one global sign. Amplitudes that vanish by symmetry (~1e-15) are compared absolutely.

Usage
  python xchem_gate.py compare RUN REF [--nbox N] [--tol-e 1e-6] [--tol-phase 1e-4] [--tol-amp 1e-4] [--json out.json]
      RUN, REF: a directory holding xchem_data/ (or xchem_data itself); REF may be a tutorial's unpacked Results/.
      Every gated file present in REF must exist in RUN:
        ccm/**/BoxStates/H_Eigenvalues          all box eigenvalues (state counts must agree) or, with --nbox N,
                                                the lowest N; |dE| <= tol-e
        ccm/**/ScatteringStates/*/scat*.dat     energy grid, open channels, eigenphases mod pi (tol-phase),
                                                eigenchannel vectors up to one sign per column (tol-amp); the fit
                                                sum is reported only; a truncated line fails
        ccm/**/ScatteringStates/*/scat*.info    ion thresholds of the open channels, |dE| <= tol-e
        ccm/DipoleTransitions/DipoleTransAmp*   complex amplitudes up to one global sign,
                                                max|d| <= tol-amp * max|ref| + 1e-10
      Exit 0 = every file PASS, 1 = a FAIL, 2 = a reference file is missing from RUN or nothing to compare.
      Names of 2.0.0 vs the 2020 tutorial results: a missing scat_box.* maps to the single scat<label>.* of the same
      kind; a missing DipoleTransAmp... maps to <name>_1 (&dta appends the scattering label). The report says so.
  python xchem_gate.py summary RUN
      channel thresholds, lowest box states, scattering energies and the largest |amplitude| per dipole file.
  python xchem_gate.py selftest
      synthetic reference/run pairs. Must PASS: identical; sign-flipped amplitudes; eigenphases + pi with one
      eigenchannel column flipped; 2.0.0 file names against 2020 reference names. Must FAIL: a shifted eigenvalue,
      a perturbed amplitude, one flipped element inside an eigenchannel column, an extra box state. A missing file
      must be reported MISSING.
Tested 2026-12-20/21: selftest PASS, 9 checks (< 1 s). XCHEM 2.0.0 (ifort 19.1 + MKL 2020 build) against the shipped
Results/: hydrogen_tiny PASS 4/4 (29 box eigenvalues 1.1e-12 Eh, eigenphases 1.0e-12 rad); hydrogen_small PASS 4/4
(743 box eigenvalues 1.5e-7 Eh, eigenphases 3.3e-10 rad, eigenchannel vectors 1.4e-10, z dipoles 6.7e-11 of max
0.086 after a global sign -1); a 2.0.0 run against itself PASS 12/12. Details: the xchem skill,
references/install_and_test.md.
Provenance: written for the XCHEM install check of AUQChem (no project data).
"""
import argparse, json, math, pathlib, shutil, sys, tempfile

GATED = ('ccm/**/BoxStates/H_Eigenvalues', 'ccm/**/ScatteringStates/*/scat*.dat',
         'ccm/**/ScatteringStates/*/scat*.info', 'ccm/DipoleTransitions/DipoleTransAmp*')
ABS_AMP = 1e-10


def data_dir(p):
    p = pathlib.Path(p)
    for c in (p / 'xchem_data', p / 'Results' / 'xchem_data', p):
        if (c / 'ccm').is_dir():
            return c
    raise SystemExit(f'no xchem_data/ccm under {p}')


def rows(path):
    out = []
    for line in pathlib.Path(path).read_text().splitlines():
        t = line.split()
        if not t or t[0].startswith('#'):
            continue
        try:
            out.append([float(x) for x in t])
        except ValueError:
            out.append(t)
    return out


def read_eigen(path):
    r = [x for x in rows(path) if isinstance(x[0], float)]
    # header "<unused> nStates" (main_linkedlist.f90 reads `i, nBoxStates`), then nStates lines "index energy"
    return [x[1] for x in r[1:]]


def read_info(path):
    return [float(x[-1]) for x in rows(path)[1:] if isinstance(x, list) and len(x) == 3 and isinstance(x[0], str)]


def read_scat(path):
    out = []
    for x in rows(path):
        if not isinstance(x[0], float):
            continue
        n = int(x[1])
        out.append(dict(E=x[0], n=n, phisum=x[2], fit=x[3], phi=x[4:4 + n], eig=x[4 + n:4 + n + n * n],
                        short=len(x) < 4 + n + n * n))
    return out


def dcols(a, b, n):
    """Max deviation of n x n eigenchannel matrices (column-major, as written), up to one sign per column."""
    d = 0.0
    for j in range(n):
        u, v = a[j * n:(j + 1) * n], b[j * n:(j + 1) * n]
        d = max(d, min(max((abs(s * p - q) for p, q in zip(u, v)), default=0.0) for s in (1, -1)))
    return d


def read_amp(path):
    out = []
    for x in rows(path):
        if isinstance(x[0], float) and len(x) >= 4:
            out.append((x[0], [complex(x[i], x[i + 1]) for i in range(2, len(x) - 1, 2)]))
    return out


def dphase(a, b):
    d = (a - b) % math.pi
    return min(d, math.pi - d)


def cmp_eigen(run, ref, tol, nbox):
    a, b = read_eigen(run), read_eigen(ref)
    if not a or not b:
        return False, f'no box eigenvalues read (run {len(a)}, reference {len(b)})'
    if not nbox and len(a) != len(b):
        return False, (f'{len(a)} box states, reference {len(b)}: a different linear-dependency removal; '
                       f'gate the lowest states with --nbox N')
    n = min(len(b), nbox or len(b))
    if len(a) < n:
        return False, f'{len(a)} box states, reference has {n}'
    d = max(abs(a[i] - b[i]) for i in range(n))
    return d <= tol, (f'{n} of {len(a)} states (reference {len(b)}), E1 = {a[0]:.10f} (ref {b[0]:.10f}), '
                      f'max|dE| = {d:.2e} Eh')


def cmp_info(run, ref, tol):
    a, b = read_info(run), read_info(ref)
    if len(a) != len(b):
        return False, f'{len(a)} open channels, reference {len(b)}'
    d = max((abs(x - y) for x, y in zip(a, b)), default=0.0)
    return d <= tol, f'thresholds {", ".join(f"{x:.8f}" for x in a)} Eh, max|dE| = {d:.2e}'


def cmp_scat(run, ref, tol_e, tol_phase, tol_amp):
    a, b = read_scat(run), read_scat(ref)
    if not a or not b or len(a) != len(b):
        return False, f'{len(a)} energies, reference {len(b)}'
    if any(x['short'] for x in a + b):
        return False, 'a truncated line (fewer columns than 4 + n + n*n)'
    de = dp = dv = df = 0.0
    for x, y in zip(a, b):
        if x['n'] != y['n']:
            return False, f'E = {y["E"]}: {x["n"]} open channels, reference {y["n"]}'
        de = max(de, abs(x['E'] - y['E']))
        dp = max([dp, dphase(x['phisum'], y['phisum'])] + [dphase(p, q) for p, q in zip(x['phi'], y['phi'])])
        dv = max(dv, dcols(x['eig'], y['eig'], x['n']))
        df = max(df, abs(x['fit'] - y['fit']))
    ok = de <= tol_e and dp <= tol_phase and dv <= tol_amp
    return ok, (f'{len(a)} energies, max dphase (mod pi) = {dp:.2e} rad, max d(eigch, sign per column) = {dv:.2e}, '
                f'd(fit) = {df:.1e}')


def cmp_amp(run, ref, tol):
    a, b = read_amp(run), read_amp(ref)
    if len(a) != len(b) or any(len(x[1]) != len(y[1]) for x, y in zip(a, b)):
        return False, f'{len(a)} energies, reference {len(b)} (or a different channel count)'
    if any(abs(x[0] - y[0]) > 1e-9 for x, y in zip(a, b)):
        return False, 'energy grids differ'
    big = max((abs(v) for _, vs in b for v in vs), default=0.0)
    best = min((max((abs(s * v - w) for (_, vs), (_, ws) in zip(a, b) for v, w in zip(vs, ws)), default=0.0), s)
               for s in (1, -1))
    lim = tol * big + ABS_AMP
    return best[0] <= lim, (f'{len(a)} energies, max|ref| = {big:.3e}, max|d| = {best[0]:.2e} '
                            f'(limit {lim:.1e}, global sign {best[1]:+d})')


def compare(run_dir, ref_dir, tol_e=1e-6, tol_phase=1e-4, tol_amp=1e-4, nbox=0):
    run, ref = data_dir(run_dir), data_dir(ref_dir)
    results = []
    for pat in GATED:
        for f in sorted(ref.glob(pat)):
            rel = f.relative_to(ref)
            g = run / rel
            note = ''
            if not g.exists() and f.name.startswith('scat'):
                # 2.0.0 names the files scat<scatLabel> (default scat1); the 2020 tutorial results have scat_box
                alt = sorted(g.parent.glob('scat*' + f.suffix))
                if len(alt) == 1:
                    g, note = alt[0], f' [run file {alt[0].name}]'
            elif not g.exists() and f.name.startswith('DipoleTrans') and g.with_name(g.name + '_1').exists():
                # 2.0.0 &dta appends the scattering label: <name>_1 (the plain name is written only by &mfpad/&beta)
                g, note = g.with_name(g.name + '_1'), f' [run file {g.name}_1]'
            if not g.exists():
                results.append((str(rel), None, 'MISSING in run'))
                continue
            if f.name == 'H_Eigenvalues':
                ok, msg = cmp_eigen(g, f, tol_e, nbox)
            elif f.suffix == '.info':
                ok, msg = cmp_info(g, f, tol_e)
            elif f.suffix == '.dat':
                ok, msg = cmp_scat(g, f, tol_e, tol_phase, tol_amp)
            else:
                ok, msg = cmp_amp(g, f, tol_amp)
            results.append((str(rel), ok, msg + note))
    return results


def report(results, out=None):
    for rel, ok, msg in results:
        print(f'{"PASS" if ok else ("MISSING" if ok is None else "FAIL"):7s} {rel}: {msg}')
    if out:
        pathlib.Path(out).write_text(json.dumps([dict(file=r, ok=o, detail=m) for r, o, m in results], indent=1))
    if not results or any(o is None for _, o, _ in results):
        print('GATE: INCOMPLETE'); return 2
    bad = sum(1 for _, o, _ in results if not o)
    print(f'GATE: {"PASS" if not bad else "FAIL"} ({len(results) - bad}/{len(results)} files)')
    return 1 if bad else 0


def summary(run_dir):
    d = data_dir(run_dir)
    for f in sorted(d.glob('ccm/**/ScatteringStates/*/scat*.info')):
        print(f'{f.relative_to(d)}: thresholds {read_info(f)} Eh')
    for f in sorted(d.glob('ccm/**/BoxStates/H_Eigenvalues')):
        e = read_eigen(f)
        print(f'{f.relative_to(d)}: {len(e)} box states, lowest {[round(x, 8) for x in e[:5]]} Eh')
    for f in sorted(d.glob('ccm/**/ScatteringStates/*/scat*.dat')):
        s = read_scat(f)
        if s:
            print(f'{f.relative_to(d)}: {len(s)} energies {s[0]["E"]:.4f} .. {s[-1]["E"]:.4f} Eh, open {s[0]["n"]}')
    for f in sorted(d.glob('ccm/DipoleTransitions/DipoleTransAmp*')):
        a = read_amp(f)
        print(f'{f.relative_to(d)}: {len(a)} energies, max|amp| = {max((abs(v) for _, vs in a for v in vs), default=0):.3e}')
    return 0


def _write_case(root, e0=-1.15, amp_sign=1, phase_shift=0.0, damp=0.0, col_flip=False, elem_flip=False,
                names='2020', extra_state=False):
    """Synthetic xchem_data/: 2 open channels; eigenchannel matrix columns (0.6, -0.8) and (0.8, 0.6)."""
    c = root / 'xchem_data/ccm'
    (c / 'CloseCoupling/1A_1A/BoxStates').mkdir(parents=True)
    (c / 'CloseCoupling/1A_1A/ScatteringStates/SPEC').mkdir(parents=True)
    (c / 'DipoleTransitions').mkdir(parents=True)
    ev = [e0, -0.8, -0.65] + ([-0.6] if extra_state else [])
    (c / 'CloseCoupling/1A_1A/BoxStates/H_Eigenvalues').write_text(
        f'   5   {len(ev)}\n' + ''.join(f'    {i + 1}   {v:.17f}\n' for i, v in enumerate(ev)))
    s1 = -1 if col_flip else 1                       # a whole column: an allowed sign choice
    e21 = 0.8 if elem_flip else -0.8                 # one element: a different channel mixing
    sd, am = [], ['#  3\n']
    for i, E in enumerate((-0.3, -0.2, -0.1)):
        phi = -0.9 - 0.3 * i + phase_shift
        sd.append(f' {E:.16E} 2 {2 * phi:.16E} {0.0:.16E} {phi:.16E} {phi:.16E} '
                  f'{s1 * 0.6:.16E} {s1 * e21:.16E} {0.8:.16E} {0.6:.16E}\n')
        re, im = 0.1 * (i + 1) + damp, -0.05 * (i + 1)
        am.append(f' {E:.16E} 2 {amp_sign * re:.16E} {amp_sign * im:.16E} {amp_sign * 1e-15:.16E} {0.0:.16E}\n')
    scat, dip = ('scat_box', '') if names == '2020' else ('scat1', '_1')    # 2.0.0: scat<label>, &dta "_<label>"
    (c / f'CloseCoupling/1A_1A/ScatteringStates/SPEC/{scat}.dat').write_text(''.join(sd))
    (c / f'CloseCoupling/1A_1A/ScatteringStates/SPEC/{scat}.info').write_text(
        '2   0.0000000000000000E+00\n2A.1X0.0                         0      -0.5671136420475870\n'
        '2A.1X1.0                         1      -0.5671136420475870\n \n')
    (c / f'DipoleTransitions/DipoleTransAmpLen_z_FromBoxState_1{dip}').write_text(''.join(am))


def selftest():
    cases = [('identical', {}, 0), ('amplitude sign flipped', dict(amp_sign=-1), 0),
             ('eigenphases + pi, one eigenchannel column sign flipped', dict(phase_shift=math.pi, col_flip=True), 0),
             ('2.0.0 file names (scat1.*, DipoleTrans..._1) vs 2020 reference names', dict(names='2.0'), 0),
             ('box eigenvalue shifted 1e-4 Eh', dict(e0=-1.1499), 1),
             ('amplitude perturbed 1e-3', dict(damp=1e-3), 1),
             ('one eigenchannel element sign flipped (other channel mixing)', dict(elem_flip=True), 1),
             ('one more box state than the reference (no --nbox)', dict(extra_state=True), 1)]
    ok = True
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t)
        _write_case(t / 'ref')
        for name, kw, want in cases:
            run = t / 'run'
            shutil.rmtree(run, ignore_errors=True)
            _write_case(run, **kw)
            res = compare(run, t / 'ref')
            got = 0 if all(o for _, o, _ in res) else 1
            ok &= got == want and len(res) == 4
            print(f'{"ok  " if got == want else "BAD "} {name}: {"PASS" if got == 0 else "FAIL"} (want '
                  f'{"PASS" if want == 0 else "FAIL"})')
        (run / 'xchem_data/ccm/DipoleTransitions/DipoleTransAmpLen_z_FromBoxState_1').unlink()
        res = compare(run, t / 'ref')
        miss = any(o is None for _, o, _ in res)
        ok &= miss
        print(f'{"ok  " if miss else "BAD "} missing amplitude file reported as MISSING')
    print('SELFTEST', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['selftest']:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('compare'); c.add_argument('run'); c.add_argument('ref')
    c.add_argument('--nbox', type=int, default=0); c.add_argument('--tol-e', type=float, default=1e-6)
    c.add_argument('--tol-phase', type=float, default=1e-4); c.add_argument('--tol-amp', type=float, default=1e-4)
    c.add_argument('--json')
    s = sub.add_parser('summary'); s.add_argument('run')
    a = ap.parse_args(argv)
    if a.cmd == 'summary':
        return summary(a.run)
    return report(compare(a.run, a.ref, a.tol_e, a.tol_phase, a.tol_amp, a.nbox), a.json)


if __name__ == '__main__':
    sys.exit(main())
