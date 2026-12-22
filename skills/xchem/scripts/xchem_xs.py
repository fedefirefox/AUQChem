#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Partial photoionization cross sections (Mb) from the dipole transition amplitudes of an XCHEM 2.0.0 run.

Theory: the cm=spec amplitudes D are energy-normalized, in atomic units. Per channel and fixed polarization axis,
sigma = 4 pi^2 alpha omega |D|^2 (length gauge) or 4 pi^2 alpha |D|^2 / omega (velocity gauge), the expression of
pyxchem's &plot step; a0^2 = 28.0028521 Mb. A randomly oriented molecule averages the three axes,
sigma_iso = (sigma_x + sigma_y + sigma_z) / 3; with fewer axes present the cross section of the first axis is given
for the fixed molecule and the header says so. The partial cross section of an ion sums its open channels, grouped
by the threshold that scat<label>.info lists for each channel. omega = E - E_0, with E_0 the energy of the initial box
state (H_Eigenvalues, state `boxi`).
Normalization check (boxcheck): the box eigenstates discretize the same continuum, so over a window [E_a, E_b] the
mean of sigma equals 4 pi^2 alpha sum_n omega_n |<n|d|boxi>|^2 / (E_b - E_a) (length; 1/omega_n for velocity), the
sum over the box states n with E_a <= E_n <= E_b (BoxStates/Dipole<gauge>_<axis>.box, the column of state boxi).
Box states that do not couple to the open channels (a polarization the channel set cannot carry, closed-channel
states) enter the box sum but not the amplitudes: compare per axis.

Usage
  python xchem_xs.py RUN [--gauge Len|Vel] [--boxi 1] [--merged LABEL] [--csv OUT.csv]
      RUN: a directory holding xchem_data/ (or xchem_data itself) with one close-coupling block (pyxchem's default
      &rdm forceC1 = T). Every window scat<label>.info is read with DipoleTransAmp<gauge>_<axis>_FromBoxState_<boxi>_<label>.
      Each window keeps the rows of its own scat<label>.dat energies, so a label's file may also hold earlier windows:
      ComputeProjections called with -scatlabellist 1:2:...:n writes windows 1..k into label k's file (the
      workaround of reported-bugs/xchem XC-001).
      --merged LABEL: read every window from the files of that label instead (the last label holds them all).
      Output: a two-line # header (frame, gauge, E_0; the thresholds), then E_au, photon_eV, sigma_ion<k> per
      threshold in increasing energy (0 where the ion is closed), total, window. Exit 0, or 1 on an inconsistent run
      (a window's energies missing from the file read, e.g. --merged below the last label; open-channel count
      differs from .info; axes on different energy grids; no amplitude files; several close-coupling blocks).
  python xchem_xs.py boxcheck RUN [--gauge Len|Vel] [--boxi 1] [--merged LABEL]
      per window and axis: the mean sigma from the amplitudes, the box-state estimate, their ratio, the numbers of box
      states and of energies in the window; then the ratio of the sums over the axes. A report (exit 0); judge it per
      axis, on windows with a fine energy grid (a note flags fewer than 50 energies: narrow resonances then dominate the
      mean; water at the same level gave 0.46 with 20 energies and 1.01 with 80).
  python xchem_xs.py selftest
      synthetic runs with known answers and complex amplitudes: the unit constants against literal values; isotropic
      length gauge; a single window written without the label suffix; velocity gauge; one axis and two axes (fixed molecule); two windows read from merged files (rows
      split by window energy, one then two ions); ten windows in numeric label order; boxcheck = 1 on an isotropic
      run in both gauges (non-linear sigma, box states on the window edges). Must fail: --merged below the last
      label; an open-channel count that disagrees with .info; axes on different energy grids.
Tested 2026-12-21: selftest PASS, 14 checks (< 1 s). 19 mutations each fail it: the gauge power of omega, the 1/3
average, iso with two axes, the energy filter, the window split and its completeness check, a0^2, alpha, the
imaginary part in either sum, label order, the grid check, box state boxi, the unsuffixed-file fallback, and in
boxcheck omega, 1/omega, the
per-axis x3, the trapezoid and the window edges. On the water runs (XCHEM 2.0.0, three windows, both gauges, 240
energies) the CSVs are byte-identical to those of the project script this tool was written from, with or without
--merged. boxcheck: see the xchem skill, references/workflow_and_inputs.md section 4, for the recorded ratios.
Provenance: written for AUQChem's XCHEM water work (no project data in this file).
"""
import argparse, glob, math, os, sys, tempfile

ALPHA = 1 / 137.035999084
HARTREE_EV = 27.211386245988
AU2_MB = 0.529177210903 ** 2 * 100.0          # a0^2 in Mb (1 Mb = 1e-18 cm^2; a0^2 = 0.280028e-16 cm^2)


def read_rows(path):
    rows = []
    with open(path) as fh:
        for line in fh:
            t = line.split()
            if t and not t[0].startswith('#'):
                rows.append(t)
    return rows


def _one(pattern, what):
    hits = sorted(glob.glob(pattern))
    if not hits:
        raise FileNotFoundError(f'no {what} ({pattern})')
    return hits


def _block(data):
    hits = _one(os.path.join(data, 'ccm/CloseCoupling/*/BoxStates/H_Eigenvalues'), 'H_Eigenvalues')
    if len(hits) > 1:
        raise ValueError(f'{len(hits)} close-coupling blocks; this tool reads runs with one (forceC1)')
    return os.path.dirname(hits[0])


def box_energies(data):
    return [float(r[1]) for r in read_rows(os.path.join(_block(data), 'H_Eigenvalues'))[1:]]   # row 0 = header


def box_energy(data, boxi):
    return box_energies(data)[boxi - 1]


def _label_key(label):
    return (0, int(label), '') if label.isdigit() else (1, 0, label)


def windows(data):
    """[(label, [threshold of each open channel, in .info order])] for every scattering window."""
    out = []
    for info in _one(os.path.join(data, 'ccm/CloseCoupling/*/ScatteringStates/*/scat*.info'), 'scat*.info'):
        label = os.path.basename(info)[4:-5]
        ths = [float(t[-1]) for t in read_rows(info)[1:] if len(t) == 3]
        out.append((label, ths))
    return sorted(out, key=lambda w: _label_key(w[0]))


def window_energies(data, label):
    f = _one(os.path.join(data, f'ccm/CloseCoupling/*/ScatteringStates/*/scat{label}.dat'), f'scat{label}.dat')[0]
    return [float(r[0]) for r in read_rows(f)]


def cross_sections(data, gauge='Len', boxi=1, merged=None):
    """(E_0, rows); each row has sigma per ion (the orientation average, or the fixed molecule), total, and
    axis_sigma: the unaveraged sigma of each axis read (summed over channels)."""
    e0 = box_energy(data, boxi)
    res = []
    for label, ths in windows(data):
        ions = sorted(set(round(t, 8) for t in ths))
        amp = {}
        for ax in 'xyz':
            f = os.path.join(data, f'ccm/DipoleTransitions/DipoleTrans{"Amp" + gauge}_{ax}_FromBoxState_{boxi}_{merged or label}')
            if not os.path.exists(f):
                f = f[:-len(merged or label) - 1]               # a single window may be written unsuffixed
            if os.path.exists(f):
                amp[ax] = [[float(x) for x in r] for r in read_rows(f)]
        if not amp:
            raise FileNotFoundError(f'no DipoleTransAmp{gauge}_* files for window {label}')
        ref = sorted(amp)[0]
        for ax, rows in amp.items():                           # every axis on the first axis' energy grid
            if len(rows) != len(amp[ref]) or any(abs(a[0] - b[0]) > 1e-8 for a, b in zip(rows, amp[ref])):
                raise ValueError(f'window {label}: axis {ax} and axis {ref} are on different energy grids')
        ew = window_energies(data, label)                      # keep this window's rows; all of them must be there
        keep = [k for k, r in enumerate(amp[ref]) if any(abs(r[0] - e) < 1e-8 for e in ew)]
        if len(keep) != len(ew):
            hint = (f'; is {merged} the last label?' if merged else
                    '; was ComputeProjections run with -scatlabellist (XC-001)?')
            raise ValueError(f'window {label}: {len(keep)} of its {len(ew)} energies found in the amplitude file '
                             f'({len(amp[ref])} rows){hint}')
        amp = {ax: [rows[k] for k in keep] for ax, rows in amp.items()}
        iso = set(amp) == set('xyz')                           # the orientation average needs all three axes
        axes = sorted(amp) if iso else sorted(amp)[:1]
        for k, row in enumerate(amp[axes[0]]):
            E, n = row[0], int(row[1])
            if n != len(ths):
                raise ValueError(f'window {label}: {n} open channels at E={E}, .info lists {len(ths)}')
            w = E - e0
            fac = 4 * math.pi ** 2 * ALPHA * (w if gauge == 'Len' else 1 / w) * AU2_MB / (3 if iso else 1)
            sig = {t: 0.0 for t in ions}
            per_axis = {}
            for ax in sorted(amp):
                r = amp[ax][k]
                s_ax = sum(r[2 + 2 * c] ** 2 + r[3 + 2 * c] ** 2 for c in range(n))
                per_axis[ax] = fac * (3 if iso else 1) * s_ax
                if ax in axes:
                    for c in range(n):
                        sig[round(ths[c], 8)] += fac * (r[2 + 2 * c] ** 2 + r[3 + 2 * c] ** 2)
            res.append(dict(E=E, photon_eV=w * HARTREE_EV, sigma=sig, total=sum(sig.values()), window=label,
                            frame='isotropic' if iso else f'fixed molecule, polarization {axes[0]}',
                            axis_sigma=per_axis))
    return e0, res


def boxcheck(data, gauge='Len', boxi=1, merged=None):
    """[(window, axis, mean sigma from the amplitudes, box-state estimate, n box states, n energies)] in Mb,
    unaveraged per axis."""
    e0, res = cross_sections(data, gauge, boxi, merged)
    eb = box_energies(data)
    out = []
    for label, _ in windows(data):
        rows = [r for r in res if r['window'] == label]
        E = [r['E'] for r in rows]
        if len(E) < 2:
            continue
        lo, hi = min(E), max(E)
        for ax in sorted(rows[0]['axis_sigma']):
            s = [r['axis_sigma'][ax] for r in rows]
            mean = sum((s[i] + s[i + 1]) / 2 * (E[i + 1] - E[i]) for i in range(len(E) - 1)) / (hi - lo)
            f = os.path.join(_block(data), f'Dipole{gauge}_{ax}.box')
            col = [float(t[0]) for t in read_rows(f)[1:]]         # row 0 = header "nStates nColumns"; column of boxi
            if boxi != 1:
                raise ValueError('boxcheck reads the .box column of box state 1 only')
            tot, nb = 0.0, 0
            for En, d in zip(eb, col):
                if lo - 1e-12 <= En <= hi + 1e-12:
                    w = En - e0
                    tot += (w if gauge == 'Len' else 1 / w) * d * d
                    nb += 1
            out.append((label, ax, mean, 4 * math.pi ** 2 * ALPHA * AU2_MB * tot / (hi - lo), nb, len(E)))
    return out


def render(e0, res, gauge):
    ions = sorted({t for r in res for t in r['sigma']})
    frame = sorted({r['frame'] for r in res})
    lines = [f'# XCHEM partial photoionization cross sections (Mb), {"; ".join(frame)}, {gauge} gauge; E0 = {e0:.8f} Eh',
             '# thresholds (Eh): ' + ' '.join(f'{t:.8f}' for t in ions),
             'E_au,photon_eV,' + ','.join(f'sigma_ion{i + 1}' for i in range(len(ions))) + ',total,window']
    for r in res:
        lines.append(f'{r["E"]:.8f},{r["photon_eV"]:.5f},' + ','.join(f'{r["sigma"].get(t, 0.0):.6f}' for t in ions)
                     + f',{r["total"]:.6f},{r["window"]}')
    return '\n'.join(lines) + '\n'


def _write_run(t, windows_spec, axes='xyz', gauge='Len', merged=None, bad_open=False, shift_axis=None, box=None,
               all_labels=False, unsuffixed=False):
    """windows_spec: [(label, [thresholds per channel], [(E, [|amp| per channel])])]; written complex (0.6 + 0.8 i) |amp|,
    the same on every axis scaled by (1, 2, 0) for x, y, z. box: [(E_n, d_n)] box states after the ground state, d_n on
    x and scaled like the amplitudes on y and z."""
    d = os.path.join(t, 'xchem_data/ccm')
    cc = os.path.join(d, 'CloseCoupling/1A_1A')
    for sub in ('BoxStates', 'ScatteringStates/SPEC'):
        os.makedirs(os.path.join(cc, sub), exist_ok=True)
    os.makedirs(os.path.join(d, 'DipoleTransitions'), exist_ok=True)
    states = [(-1.0, 0.0)] + (box or [(-0.5, 0.0)])
    with open(os.path.join(cc, 'BoxStates/H_Eigenvalues'), 'w') as fh:
        fh.write(f'5 {len(states)}\n' + ''.join(f'{i + 1} {e}\n' for i, (e, _) in enumerate(states)))
    for ax, sc in (('x', 1.0), ('y', 2.0), ('z', 0.0)):          # the same scale per axis as the amplitudes
        with open(os.path.join(cc, f'BoxStates/Dipole{gauge}_{ax}.box'), 'w') as fh:
            fh.write(f'{len(states)} 1\n' + ''.join(f'{sc * dn}\n' for _, dn in states))
    rows_all = []
    for label, ths, pts in windows_spec:
        with open(os.path.join(cc, f'ScatteringStates/SPEC/scat{label}.info'), 'w') as fh:
            fh.write(f'{len(ths)} 0.0\n' + ''.join(f'X.{i} {i % 2} {th}\n' for i, th in enumerate(ths)) + ' \n')
        with open(os.path.join(cc, f'ScatteringStates/SPEC/scat{label}.dat'), 'w') as fh:
            fh.write(''.join(f'{E} {len(ths)} 0 0\n' for E, _ in pts))
        rows_all.append((label, ths, pts))
    scale = dict(x=1.0, y=2.0, z=0.0)
    for ax in axes:
        for i, (label, ths, pts) in enumerate(rows_all):
            if merged and label != merged and not all_labels:   # all_labels: every label's cumulative file, as
                continue                                       # ComputeProjections -scatlabellist writes them
            src = rows_all[:i + 1] if merged else [(label, ths, pts)]
            dE = 0.05 if ax == shift_axis else 0.0
            body = ''.join(f' {E + dE} {len(th) + (1 if bad_open else 0)} '      # complex: |0.6 a + 0.8 a i| = |a|
                           + ' '.join(f'{0.6 * scale[ax] * a} {0.8 * scale[ax] * a}' for a in amps) + '\n'
                           for _, th, p in src for E, amps in p)
            name = f'DipoleTransAmp{gauge}_{ax}_FromBoxState_1' + ('' if unsuffixed else f'_{label}')
            with open(os.path.join(d, 'DipoleTransitions', name), 'w') as fh:
                fh.write(f'#  {sum(len(p) for _, _, p in src)}\n' + body)
    return os.path.join(t, 'xchem_data')


def selftest():
    k = 4 * math.pi ** 2 * ALPHA * AU2_MB
    one = [('1', [-0.6, -0.6], [(-0.2, [0.1, 0.2])])]          # omega = 0.8 Eh, one ion with two channels
    amp2 = 0.1 ** 2 + 0.2 ** 2
    ok_all = True

    def check(name, cond, detail=''):
        nonlocal ok_all
        ok_all &= bool(cond)
        print(f'{"PASS" if cond else "FAIL"}  {name}{": " + detail if detail else ""}')

    def must_fail(name, fn):
        try:
            fn()
            check(name, False, 'no error')
        except ValueError as e:
            check(name, True, str(e))

    # literal values (CODATA 2018), independent of the module's constants
    check('constants: a0^2 = 28.00285 Mb, 4 pi^2 alpha a0^2 = 8.06728 Mb', abs(AU2_MB - 28.002852) < 1e-5
          and abs(k - 8.067284) < 1e-5, f'{AU2_MB:.6f}, {k:.6f}')
    with tempfile.TemporaryDirectory() as t:
        e0, res = cross_sections(_write_run(os.path.join(t, 'a'), one))
        want = 8.067284 * 0.8 * amp2 * (1 + 4 + 0) / 3
        check('isotropic, length gauge', abs(e0 + 1) < 1e-12 and abs(res[0]['total'] - want) < 1e-5
              and abs(res[0]['photon_eV'] - 0.8 * 27.211386) < 1e-5, f'{res[0]["total"]:.6f} Mb, expected {want:.6f}')
        _, res = cross_sections(_write_run(os.path.join(t, 'b'), one, gauge='Vel'), gauge='Vel')
        want = 8.067284 / 0.8 * amp2 * 5 / 3
        check('isotropic, velocity gauge (1/omega)', abs(res[0]['total'] - want) < 1e-5, f'{res[0]["total"]:.6f} Mb')
        _, res_u = cross_sections(_write_run(os.path.join(t, 'u'), one, unsuffixed=True))
        check('a single window written without the label suffix is read the same',
              [r['total'] for r in res_u] == [r['total'] for r in cross_sections(os.path.join(t, 'a', 'xchem_data'))[1]],
              f'{len(res_u)} row(s)')
        _, res = cross_sections(_write_run(os.path.join(t, 'c'), one, axes='x'))
        want = 8.067284 * 0.8 * amp2
        check('one axis: fixed molecule, no 1/3', abs(res[0]['total'] - want) < 1e-5
              and res[0]['frame'].startswith('fixed'), res[0]['frame'])
        _, res = cross_sections(_write_run(os.path.join(t, 'c2'), one, axes='xy'))
        check('two axes: still the fixed molecule (first axis), no average', abs(res[0]['total'] - want) < 1e-5
              and res[0]['frame'] == 'fixed molecule, polarization x', res[0]['frame'])
        two = [('1', [-0.6], [(-0.55, [0.1]), (-0.5, [0.2])]),
               ('2', [-0.6, -0.4, -0.4], [(-0.3, [0.1, 0.3, 0.0]), (-0.2, [0.2, 0.0, 0.1])])]
        _, res = cross_sections(_write_run(os.path.join(t, 'd'), two, merged='2'), merged='2')
        w2 = [r for r in res if r['window'] == '2']
        want = k * 0.7 * 5 / 3 * 0.3 ** 2                      # window 2, E = -0.3: ion at -0.4, channels 2 + 3
        want1 = k * 0.45 * 5 / 3 * 0.1 ** 2                    # window 1, E = -0.55: ion at -0.6 only
        got = w2[0]['sigma'].get(-0.4, 0.0) if w2 else float('nan')
        check('merged files: two windows split by energy, second ion only in window 2',
              [r['window'] for r in res] == ['1', '1', '2', '2'] and abs(got - want) < 1e-12
              and -0.4 not in res[0]['sigma'] and abs(res[0]['total'] - want1) < 1e-12,
              f'{len(res)} rows, sigma(ion 2, E=-0.3) = {got:.6f} Mb, expected {want:.6f}')
        ten = [(str(i), [-0.9], [(-0.85 + 0.01 * i, [0.1])]) for i in range(1, 11)]
        _, res = cross_sections(_write_run(os.path.join(t, 'f'), ten))
        check('ten windows in numeric label order', [r['window'] for r in res] == [str(i) for i in range(1, 11)],
              ' '.join(r['window'] for r in res))
        # boxcheck: isotropic run, |D| non-linear in E on [-0.5, -0.3]; one box state on each grid energy (edges
        # included) with |d_i|^2 = |D_i|^2 w_i, w_i the trapezoid weights -> the box sum is the trapezoid mean exactly
        h = 0.02
        grid = [(-0.5 + h * i, [0.3 + 2 * (h * i) ** 2]) for i in range(11)]
        box = [(E, a[0] * math.sqrt(h / 2 if i in (0, 10) else h)) for i, (E, a) in enumerate(grid)]
        for g in ('Len', 'Vel'):
            rows = boxcheck(_write_run(os.path.join(t, 'g' + g), [('1', [-0.6], grid)], gauge=g, box=box), gauge=g)
            r = {ax: m / b for _, ax, m, b, _, _ in rows if b}
            want_x = 8.067284 * sum((h / 2 if i in (0, 10) else h) * (E + 1 if g == 'Len' else 1 / (E + 1)) * a[0] ** 2
                                    for i, (E, a) in enumerate(grid)) / 0.2
            check(f'boxcheck, isotropic run, {g} gauge: ratio 1 on x and y, the per-axis sigma unaveraged',
                  len(rows) == 3 and all(abs(r.get(ax, 0) - 1) < 1e-9 for ax in 'xy') and rows[0][4] == 11
                  and abs(rows[0][2] - want_x) < 1e-5,
                  f'x {r.get("x", 0):.12f}, y {r.get("y", 0):.12f}, sigma_x {rows[0][2]:.6f} (expected {want_x:.6f}), '
                  f'{rows[0][4]} box states')
        _, res_m = cross_sections(_write_run(os.path.join(t, 'p'), two, merged='2', all_labels=True), merged='2')
        _, res_p = cross_sections(os.path.join(t, 'p', 'xchem_data'))
        check('cumulative label files read without --merged give the merged result',
              [(r['window'], r['total']) for r in res_p] == [(r['window'], r['total']) for r in res_m] and len(res_p) == 4,
              f'{len(res_p)} rows')
        must_fail('--merged below the last label is an error (windows would be dropped)',
                  lambda: cross_sections(_write_run(os.path.join(t, 'm'), two, merged='2', all_labels=True), merged='1'))
        must_fail('open-channel count differing from .info is an error',
                  lambda: cross_sections(_write_run(os.path.join(t, 'e'), one, bad_open=True)))
        must_fail('axes on different energy grids are an error',
                  lambda: cross_sections(_write_run(os.path.join(t, 'h'), two, merged='2', shift_axis='z'), merged='2'))
    print('SELFTEST', 'PASS' if ok_all else 'FAIL')
    return 0 if ok_all else 1


def main():
    if sys.argv[1:2] == ['selftest']:
        return selftest()
    box = sys.argv[1:2] == ['boxcheck']
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('run'); ap.add_argument('--gauge', default='Len', choices=['Len', 'Vel'])
    ap.add_argument('--boxi', type=int, default=1); ap.add_argument('--csv')
    ap.add_argument('--merged', help='read all windows from the DipoleTransAmp files of this label')
    a = ap.parse_args(sys.argv[2:] if box else sys.argv[1:])
    data = os.path.join(a.run, 'xchem_data') if os.path.isdir(os.path.join(a.run, 'xchem_data')) else a.run
    try:
        if box:
            rows = boxcheck(data, a.gauge, a.boxi, a.merged)
        else:
            e0, res = cross_sections(data, a.gauge, a.boxi, a.merged)
    except (OSError, ValueError, IndexError) as e:
        print(f'error: {e}', file=sys.stderr)
        return 1
    if box:
        print(f'# boxcheck, {a.gauge} gauge: per window and axis, mean sigma from the amplitudes vs the box-state '
              'estimate (Mb, unaveraged)')
        print('window,axis,sigma_amplitudes,sigma_box,ratio,n_box_states')
        for lab, ax, m, b, nb, _ in rows:
            print(f'{lab},{ax},{m:.6f},{b:.6f},{m / b if b else float("nan"):.4f},{nb}')
        for lab in dict.fromkeys(r[0] for r in rows):
            m = sum(r[2] for r in rows if r[0] == lab); b = sum(r[3] for r in rows if r[0] == lab)
            ne = [r[5] for r in rows if r[0] == lab][0]
            note = f' (note: only {ne} energies; narrow resonances dominate the mean)' if ne < 50 else ''
            print(f'# window {lab}, sum over axes: ratio {m / b if b else float("nan"):.4f}{note}')
        return 0
    text = render(e0, res, a.gauge)
    if a.csv:
        with open(a.csv, 'w') as fh:
            fh.write(text)
    print(text, end='')
    return 0


if __name__ == '__main__':
    sys.exit(main())
