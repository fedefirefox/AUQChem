#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Stage driver: core-hole photoionization in the static-exchange + target-virtual L2 model (UKRmol+ 3.3.0).

Chain: Molden fix -> scatci_integrals -> per-hole CONGEN/SCATCI (ion targets) -> DENPROP -> N+1 CONGEN/SCATCI per
irrep (+ variational-collapse guard) -> CDENPROP -> SWINTERF/RSOLVE per dipole irrep -> DIPELM. Inputs come from
ukrphase.inputs.CoreHoleModel; the model lives in RUN_DIR/model.json and is updated in place (nob, idtarg, energies).

Usage
  python run_core_se.py RUN_DIR STAGE [STAGE ...] [--np N] [--bin DIR] [--dry-run] [--force]
  python run_core_se.py selftest
Stages: molden integrals targets denprop scattering outer dipelm | all. Each stage writes RUN_DIR/stage_<name>.done;
finished stages are skipped unless --force (idempotent resubmission). --dry-run writes the inputs and prints the
commands but runs no binary and writes no marker.
Binaries: --bin, else $UKRMOL_BIN (the UKRmol-in/out install bin directory). MPI launcher for scatci_integrals:
$UKRMOL_MPIRUN (default `mpirun --oversubscribe`), used when --np > 1 and mpi_integrals is true.
model.json: the CoreHoleModel fields (inputs.py) plus `pyscf_molden` (raw PySCF Molden file) and `scf_npz`
(PySCF RHF: e, mo_energy, mo_occ, mo_coeff, labels = irrep label per MO); paths absolute or relative to RUN_DIR.
Guards: stale `moints` from an unfinished integrals attempt is removed (GBTOlib aborts on it); target orbital
counts from the integrals log must equal nob0; Koopmans check |E_target - (E_HF - eps_hole)|; no N+1 eigenvalue
below E_HF (2e-2 Ha in irrep 0, 1e-3 Ha elsewhere): otherwise near-linear dependence (variational collapse) -> stop;
any 'MPI_ABORT was invoked' / 'FATAL ERROR' in a log is a failure even with rc 0.

Tested 2026-11-23: selftest (synthetic model + mock UKRmol+ binaries: dry run writes no marker; full chain sets nob,
idtarg, Koopmans check 0; resubmission skips; stale moints removed; collapse guard fires; FATAL ERROR with rc 0 is
caught) PASS in ~2 s. The same driver ran the production CH4, N2 and saturated-hydrocarbon C 1s runs.
Provenance: generalized from a photoionization-dipole project stage driver (binary dir, paths and names from the
model/environment instead of a fixed project tree).
"""
import argparse, json, os, pathlib, shlex, shutil, subprocess, sys, tempfile, time
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from ukrphase.inputs import CoreHoleModel, parse_integrals_orbitals, fix_pyscf_molden   # noqa: E402

STAGES = ['molden', 'integrals', 'targets', 'denprop', 'scattering', 'outer', 'dipelm']


def rpath(run, p):
    p = pathlib.Path(p)
    return p if p.is_absolute() else run / p


def load_model(run):
    cfg = json.loads((run / 'model.json').read_text())
    m = CoreHoleModel(**{k: v for k, v in cfg.items() if k in CoreHoleModel.__dataclass_fields__})
    m.continuum_exponents = {int(k): v for k, v in m.continuum_exponents.items()}
    return m, cfg


def save_model(run, m, cfg):
    d = dict(cfg); d.update({k: getattr(m, k) for k in CoreHoleModel.__dataclass_fields__})
    tmp = run / 'model.json.tmp'
    tmp.write_text(json.dumps(d, indent=1))
    os.replace(tmp, run / 'model.json')


def sh(cmd, run, log, stdin=None, dry=False):
    print(f'  $ {cmd}' + (f' < {stdin}' if stdin else '') + f'  > {log}', flush=True)
    if dry:
        return
    t0 = time.time()
    with open(run / log, 'w') as out:
        fin = open(run / stdin) if stdin else subprocess.DEVNULL
        try:
            p = subprocess.run(cmd, shell=True, cwd=run, stdout=out, stderr=subprocess.STDOUT, stdin=fin)
        finally:
            if stdin:
                fin.close()
    dt = time.time() - t0
    with open(run / 'timings.txt', 'a') as f:
        f.write(f'{time.strftime("%F %T")} {dt:9.1f} s  rc={p.returncode}  {cmd}\n')
    if p.returncode != 0:
        raise RuntimeError(f'{cmd} failed (rc={p.returncode}); see {run / log}')
    txt = (run / log).read_text(errors='replace')
    if 'MPI_ABORT was invoked' in txt or 'FATAL ERROR' in txt:
        raise RuntimeError(f'{cmd} aborted (MPI_ABORT / FATAL ERROR); see {run / log}')
    for bad in ('ERROR', 'Error termination', 'STOP 1', 'SEVERE'):
        if bad in txt:
            print(f'  ! "{bad}" found in {log}; inspect it', flush=True)


def write(run, name, text):
    (run / name).write_text(text)
    return name


def stage_molden(run, m, cfg, a):
    count = fix_pyscf_molden(rpath(run, cfg['pyscf_molden']), run / m.molden, m.irreps)
    print('  orbitals per irrep in Molden:', count)


def stage_integrals(run, m, cfg, a):
    # outputs of an earlier, unfinished attempt of this stage (no stage_integrals.done): GBTOlib aborts if moints exists
    stale = [run / 'moints', run / 'fort.16'] + sorted(run.glob('log_file.*'))
    if not a.dry_run:
        for f in stale:
            if f.exists():
                print(f'  removing stale {f.name} from an unfinished integrals attempt')
                f.unlink()
    write(run, 'inp', m.integrals_inp())
    mpirun = os.environ.get('UKRMOL_MPIRUN') or f'{shutil.which("mpirun") or "mpirun"} --oversubscribe'
    launcher = f'{mpirun} -np {a.np} ' if m.mpi_integrals and a.np > 1 else ''
    sh(f'{launcher}{a.bin}/scatci_integrals', run, 'scatci_integrals.out', dry=a.dry_run)
    if a.dry_run:
        return
    log = run / 'log_file.0'
    if 'FATAL ERROR' in log.read_text(errors='replace'):
        raise RuntimeError(f'scatci_integrals reported a FATAL ERROR; see {log}')
    nob0, nob = parse_integrals_orbitals(log)
    if nob0 != list(m.nob0):
        raise RuntimeError(f'target orbitals from integrals {nob0} != requested {m.nob0}')
    m.nob = nob
    print('  nob (target+continuum) per irrep:', nob)
    os.replace(run / 'moints', run / 'fort.16')


def stage_targets(run, m, cfg, a):
    for k in range(len(m.holes)):
        f = write(run, f'target.congen.{k + 1:02d}.inp', m.target_congen(k))
        sh(f'{a.bin}/congen', run, f'target.congen.{k + 1:02d}.out', stdin=f, dry=a.dry_run)
        f = write(run, f'target.scatci.{k + 1:02d}.inp', m.target_scatci(k))
        sh(f'{a.bin}/scatci {f}', run, f'target.scatci.{k + 1:02d}.out', stdin=f, dry=a.dry_run)


def first_eigenvalue(path):
    """First value after the last EIGEN-ENERGIES header (skips non-numeric lines such as gfortran's stderr notes)."""
    lines = path.read_text().splitlines()
    hdr = [j for j, l in enumerate(lines) if 'EIGEN-ENERGIES' in l]
    if not hdr:
        raise ValueError(f'no EIGEN-ENERGIES header in {path}')
    for l in lines[hdr[-1] + 1:]:
        try:
            return float(l.split()[0].replace('D', 'E'))
        except (ValueError, IndexError):
            continue
    raise ValueError(f'no eigenvalue after EIGEN-ENERGIES in {path}')


def target_energies(run, n):
    """Last EIGEN-ENERGIES entry of each target.scatci.NN.out (one state per target set)."""
    return np.array([first_eigenvalue(run / f'target.scatci.{k + 1:02d}.out') for k in range(n)])


def stage_denprop(run, m, cfg, a):
    f = write(run, 'target.denprop.inp', m.target_denprop())
    sh(f'{a.bin}/denprop', run, 'target.denprop.out', stdin=f, dry=a.dry_run)
    if a.dry_run:
        return
    e = target_energies(run, len(m.holes))
    order = np.argsort(e, kind='stable')
    idtarg = np.empty(len(e), int); idtarg[order] = np.arange(1, len(e) + 1)
    cfg['idtarg'] = idtarg.tolist()
    cfg['target_energies_ha'] = e.tolist()
    # Koopmans check: frozen-orbital hole energy must equal E_HF - eps_hole exactly
    scf = np.load(rpath(run, cfg['scf_npz']))
    lab, eps = scf['labels'], scf['mo_energy']
    kp = []
    for s, h in m.holes:
        idx = np.where(lab == m.irreps[s])[0][h - 1]
        kp.append(float(scf['e']) - eps[idx])
    cfg['koopmans_check_max_abs_ha'] = float(np.max(np.abs(np.array(kp) - e)))
    print('  target energies (Ha):', np.round(e, 8).tolist())
    print('  idtarg:', idtarg.tolist(), ' max |E - (E_HF - eps)| =', cfg['koopmans_check_max_abs_ha'])


def check_no_collapse(run, m, cfg, tol0=2e-2, tol=1e-3):
    """No N+1 eigenvalue may lie below the neutral HF energy: states below it signal near-linear dependence
    between target orbitals and the continuum (variational collapse), as found with diffuse (aug-) virtuals."""
    e_hf = float(np.load(rpath(run, cfg['scf_npz']))['e'])
    low = {m.irreps[S]: first_eigenvalue(run / f'scattering.scatci.{S + 1:02d}.{m.irreps[S]}.out')
           for S in m.scattering_irreps}
    cfg['lowest_n1_eigenvalues_ha'] = low; cfg['e_hf_ha'] = e_hf
    # irrep 0 holds the initial state: a small lowering below E_HF from continuum relaxation is physical (tol0);
    # in any other irrep nothing may lie below the neutral ground state (tol)
    bad = {m.irreps[S]: low[m.irreps[S]] for S in m.scattering_irreps
           if low[m.irreps[S]] < e_hf - (tol0 if S == 0 else tol)}
    print(f'  E_HF = {e_hf:.8f}; lowest N+1 eigenvalue per irrep:', {k: round(v - e_hf, 6) for k, v in low.items()},
          '(rel. to E_HF)')
    if bad:
        raise RuntimeError(f'variational collapse: N+1 eigenvalues below E_HF (tol {tol0}/{tol} Ha) in {sorted(bad)} '
                           f'(near-linear dependence of target orbitals and continuum); reduce/compactify the target '
                           f'virtual space or raise del_thrs (check with lindep_check.py)')


def stage_scattering(run, m, cfg, a):
    for S in m.scattering_irreps:
        tag = f'{S + 1:02d}.{m.irreps[S]}'
        f = write(run, f'scattering.congen.{tag}.inp', m.scattering_congen(S))
        sh(f'{a.bin}/congen', run, f'scattering.congen.{tag}.out', stdin=f, dry=a.dry_run)
        f = write(run, f'scattering.scatci.{tag}.inp', m.scattering_scatci(S))
        sh(f'{a.bin}/scatci {f}', run, f'scattering.scatci.{tag}.out', stdin=f, dry=a.dry_run)
    if not a.dry_run:
        check_no_collapse(run, m, cfg)
    for S in m.dipole_irreps:       # initial (neutral ground) state lives in irrep 0
        tag = f'{S + 1:02d}.{m.irreps[S]}'
        f = write(run, f'scattering.cdenprop.{tag}.inp', m.scattering_cdenprop(S))
        shutil.copy(run / f, run / 'inp')                     # CDENPROP also reads ./inp
        sh(f'{a.bin}/cdenprop', run, f'scattering.cdenprop.{tag}.out', stdin=f, dry=a.dry_run)


def stage_outer(run, m, cfg, a):
    idtarg = cfg.get('idtarg') or list(range(1, len(m.holes) + 1))
    for S in m.dipole_irreps:
        tag = f'{S + 1:02d}.{m.irreps[S]}'
        f = write(run, f'scattering.swinterf.{tag}.inp', m.swinterf(S, idtarg))
        sh(f'{a.bin}/swinterf', run, f'scattering.swinterf.{tag}.out', stdin=f, dry=a.dry_run)
        f = write(run, f'scattering.rsolve.{tag}.inp', m.rsolve(S))
        sh(f'{a.bin}/rsolve', run, f'scattering.rsolve.{tag}.out', stdin=f, dry=a.dry_run)


def stage_dipelm(run, m, cfg, a):
    f = write(run, 'dipelm.inp', m.dipelm())
    sh(f'{a.bin}/dipelm', run, 'dipelm.out', stdin=f, dry=a.dry_run)


def run_stages(run, stages, a):
    stages = STAGES if stages == ['all'] else stages
    for st in stages:
        if st not in STAGES:
            raise SystemExit(f'unknown stage {st!r}; choose from {STAGES} or all')
        marker = run / f'stage_{st}.done'
        if marker.exists() and not a.force:
            print(f'== {st}: already done'); continue
        m, cfg = load_model(run)
        print(f'== {st} ({time.strftime("%F %T")})', flush=True)
        if a.dry_run and m.nob is None and st != 'integrals':
            print('  (dry run: nob is known only after the integrals stage; nob0 used as a placeholder)')
            m.nob = list(m.nob0)
        globals()[f'stage_{st}'](run, m, cfg, a)
        if not a.dry_run:
            save_model(run, m, cfg)
            marker.write_text(time.strftime('%F %T') + '\n')


# ------------------------------------------------------------------ self-test with mock binaries
_MOCK = {
    'scatci_integrals': """#!/bin/bash
echo "mock integrals" ; : > moints
{ echo " 3.1 Orbitals for symmetry  1, for target, PCO, continuum   4   0  10"
  echo " 3.1 Orbitals for symmetry  2, for target, PCO, continuum   2   0   6"
  echo " 3.1 Orbitals for symmetry  3, for target, PCO, continuum   2   0   6"
  echo " 3.1 Orbitals for symmetry  4, for target, PCO, continuum   1   0   5"
  if [ -f mock_fatal ]; then echo " FATAL ERROR mock"; fi; } > log_file.0
""",
    'congen': '#!/bin/bash\ncat > /dev/null; echo "mock congen"\n',
    'scatci': """#!/bin/bash
cat > /dev/null; echo "mock scatci $1"; echo " EIGEN-ENERGIES"
echo "Note: The following floating-point exceptions are signalling: IEEE_DENORMAL"
grep "^$1 " mock_energies.txt | awk '{print $2}'
""",
    'denprop': '#!/bin/bash\ncat > /dev/null; echo "mock denprop"\n',
    'cdenprop': '#!/bin/bash\ncat > /dev/null; echo "mock cdenprop"\n',
    'swinterf': '#!/bin/bash\ncat > /dev/null; echo "mock swinterf"\n',
    'rsolve': '#!/bin/bash\ncat > /dev/null; echo "mock rsolve"\n',
    'dipelm': '#!/bin/bash\ncat > /dev/null; echo "mock dipelm"\n',
}


def _mock_run(tmp, collapse=False):
    run = tmp / ('run_collapse' if collapse else 'run'); run.mkdir()
    bindir = tmp / 'bin'; bindir.mkdir(exist_ok=True)
    for n, t in _MOCK.items():
        (bindir / n).write_text(t); (bindir / n).chmod(0o755)
    irreps = ['A1', 'B1', 'B2', 'A2']
    labels = np.array(['A1', 'A1', 'B1', 'A1', 'B2', 'A1', 'B1', 'B2', 'A2'])
    eps = np.array([-15.6, -11.3, -0.9, -0.8, -0.7, 0.1, 0.2, 0.3, 0.4])
    e_hf = -100.0
    np.savez(run / 'rhf.npz', e=e_hf, mo_energy=eps, mo_occ=np.array([2, 2, 2, 2, 2, 0, 0, 0, 0.]),
             mo_coeff=np.eye(9), labels=labels)
    (run / 'raw.molden').write_text('[Molden Format]\n[5d]\n[MO]\n' + ''.join(f' Sym= {l}\n' for l in labels))
    cfg = dict(name='MOCK', irreps=irreps, sym_op=['YZ', 'XZ'], nocc=[3, 1, 1, 0], nob0=[4, 2, 2, 1],
               holes=[[0, 2], [0, 1]], nelect=10, molden='target.molden', rmatrix_radius=10.0,
               continuum_exponents={'0': [1.0, 0.5], '1': [0.7]}, hole_label='X1s',
               pyscf_molden='raw.molden', scf_npz='rhf.npz', idtarg=None)
    (run / 'model.json').write_text(json.dumps(cfg))
    # hole 1 = 2nd A1 orbital (eps -11.3), hole 2 = 1st A1 (eps -15.6): energy order of the ions is (hole 1, hole 2)
    lines = [f'target.scatci.01.inp {e_hf + 11.3:.10f}', f'target.scatci.02.inp {e_hf + 15.6:.10f}']
    for S, ir in enumerate(irreps):
        low = e_hf - (0.5 if (collapse and S == 2) else 0.0) + (0.0 if S == 0 else 0.3)
        lines.append(f'scattering.scatci.{S + 1:02d}.{ir}.inp {low:.10f}')
    (run / 'mock_energies.txt').write_text('\n'.join(lines) + '\n')
    return run, bindir


def selftest():
    fails = []

    def check(name, ok):
        print(f"  {'PASS' if ok else 'FAIL'}  {name}", flush=True)
        if not ok:
            fails.append(name)
    with tempfile.TemporaryDirectory() as t:
        tmp = pathlib.Path(t)
        run, bindir = _mock_run(tmp)
        ns = argparse.Namespace(np=1, bin=str(bindir), dry_run=True, force=False)
        run_stages(run, ['all'], ns)
        check('dry run writes no stage markers', not list(run.glob('stage_*.done')))
        (run / 'moints').write_text('stale')
        ns.dry_run = False
        run_stages(run, ['all'], ns)
        cfg = json.loads((run / 'model.json').read_text())
        check('all stages done; markers written', all((run / f'stage_{s}.done').exists() for s in STAGES))
        check('nob from the integrals log; moints -> fort.16', cfg['nob'] == [14, 8, 8, 6] and (run / 'fort.16').exists()
              and (run / 'fort.16').read_text() == '')
        check('idtarg from target energies; Koopmans check exact', cfg['idtarg'] == [1, 2]
              and cfg['koopmans_check_max_abs_ha'] < 1e-9)
        check('RSOLVE/DIPELM inputs for the dipole irreps', all((run / f'scattering.rsolve.{S + 1:02d}.{ir}.inp').exists()
              for S, ir in ((1, 'B1'), (2, 'B2'), (3, 'A2'))) and 'X1s hole 2' in (run / 'target.congen.02.inp').read_text())
        n_before = len((run / 'timings.txt').read_text().splitlines())
        run_stages(run, ['all'], ns)
        check('resubmission skips finished stages', len((run / 'timings.txt').read_text().splitlines()) == n_before)
        runc, _ = _mock_run(tmp, collapse=True)
        try:
            run_stages(runc, ['all'], ns); ok = False
        except RuntimeError as e:
            ok = 'variational collapse' in str(e) and not (runc / 'stage_scattering.done').exists()
        check('variational-collapse guard stops the scattering stage', ok)
        (run / 'mock_fatal').write_text('')
        ns.force = True
        try:
            run_stages(run, ['integrals'], ns); ok = False
        except RuntimeError as e:
            ok = 'FATAL ERROR' in str(e)
        check('FATAL ERROR in a log with rc 0 is a failure', ok)
    print('== run_core_se selftest', 'FAILED: ' + ', '.join(fails) if fails else 'PASS')
    return 1 if fails else 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['selftest']:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('run_dir'); ap.add_argument('stages', nargs='+')
    ap.add_argument('--np', type=int, default=int(os.environ.get('SLURM_NTASKS', 1)))
    ap.add_argument('--bin', default=os.environ.get('UKRMOL_BIN'), help='UKRmol+ bin directory (default $UKRMOL_BIN)')
    ap.add_argument('--dry-run', action='store_true'); ap.add_argument('--force', action='store_true')
    a = ap.parse_args(argv)
    if not a.bin:
        if not a.dry_run:
            ap.error('set --bin or UKRMOL_BIN to the UKRmol-in/out bin directory')
        a.bin = '$UKRMOL_BIN'
    a.bin = a.bin if a.dry_run else shlex.quote(str(pathlib.Path(a.bin).resolve()))
    run_stages(pathlib.Path(a.run_dir).resolve(), a.stages, a)
    return 0


if __name__ == '__main__':
    sys.exit(main())
