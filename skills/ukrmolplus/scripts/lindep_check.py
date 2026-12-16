#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Predict near-linear dependence between target orbitals and the GTO continuum before running scatci_integrals.

Theory (mimics GBTOlib): the continuum GTOs (centred at the origin = R-matrix centre) are Schmidt-orthogonalised
against the selected target orbitals, normalised, then symmetrically orthogonalised; overlap eigenvalues below
del_thrs are deleted. Kept eigenvalues only slightly above del_thrs (many below 1e-5..1e-4) mean an ill-conditioned
continuum, the precursor of spurious N+1 states below E_HF (variational collapse, see run_core_se.py).
Target orbitals = the first nob0 orbitals of each irrep in the Molden file the run reads (select_orbitals_by = 1),
so reordered "contained" Molden files are handled exactly. Needs PySCF.

Usage
  python lindep_check.py RUN_DIR [RUN_DIR ...] [--molden FILE] [--lmax L] [--del-thrs X] [--json OUT]
      RUN_DIR/model.json gives irreps, nob0, continuum_exponents (and del_thrs); the Molden file defaults to
      RUN_DIR/<model.molden> if it exists, else model.json `pyscf_molden` (absolute or relative to RUN_DIR).
      Prints n_target, n_cont, deleted, min kept eigenvalue, kept < 1e-5 and < 1e-4 per run.
  python lindep_check.py selftest
      H2 (cc-pVDZ, D2h) with a small continuum: an exactly duplicated exponent gives exactly 2l+1 extra deletions,
      a contained occupied orbital has leakage < 1e-10 outside 10 bohr, a diffuse s function leaks.
Tested 2026-11-23: selftest PASS (~2 s, PySCF 2.15); reproduces the project tool exactly on a CH4 C 1s run and two
N2 aug-cc-pVQZ runs (with and without contained virtuals): identical n_target, n_cont, deletions, min kept.
Provenance: generalized from a photoionization-dipole project tool (Molden-based orbital selection instead of a
project basis-name table; calibration cases removed).
"""
import argparse, json, pathlib, sys, tempfile
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))


def _irrep_index(label, irreps):
    """'n.k' (GBTOlib-style after fix_pyscf_molden) -> k-1, or a plain irrep name -> its index."""
    label = str(label).strip()
    if '.' in label:
        return int(label.split('.')[1]) - 1
    low = [i.lower() for i in irreps]
    return low.index(label.lower())


def spectrum_from_molden(molden_file, irreps, nob0, exponents, del_thrs=1e-7, lmax=None):
    """Overlap eigenvalues of the orthogonalised continuum; returns a summary dict."""
    from pyscf import gto
    from pyscf.tools import molden
    mol_t, _, C, _, irr, _ = molden.load(str(molden_file))
    irr_idx = np.array([_irrep_index(l, irreps) for l in irr])
    sel = []
    for i, n in enumerate(nob0):
        idx = np.where(irr_idx == i)[0]
        if idx.size < n:
            raise ValueError(f'Molden file has {idx.size} orbitals in irrep {irreps[i]}, nob0 asks for {n}')
        sel += list(idx[:n])
    ex = {int(k): v for k, v in exponents.items()}
    if lmax is not None:
        ex = {l: v for l, v in ex.items() if l <= lmax}
    cont = [[l, [e, 1.0]] for l, v in sorted(ex.items()) for e in v]
    atoms = [(a, tuple(r)) for a, r in mol_t._atom]
    mol_all = gto.M(atom=atoms + [('X', (0.0, 0.0, 0.0))], unit='Bohr', basis=dict(mol_t._basis, X=cont),
                    cart=mol_t.cart, verbose=0)
    nt = mol_t.nao
    S = mol_all.intor('int1e_ovlp')
    if np.max(np.abs(S[:nt, :nt] - mol_t.intor('int1e_ovlp'))) > 1e-10:
        raise RuntimeError('AO order of the combined molecule differs from the Molden molecule')
    T = np.zeros((mol_all.nao, len(sel))); T[:nt] = C[:, sel]
    G = np.zeros((mol_all.nao, mol_all.nao - nt)); G[nt:] = np.eye(mol_all.nao - nt)
    G = G - T @ np.linalg.solve(T.T @ S @ T, T.T @ S @ G)          # Schmidt against target orbitals
    nrm = np.sqrt(np.einsum('ij,ik,kj->j', G, S, G)); G = G / nrm   # GBTOlib normalises before symmetric orth.
    w = np.linalg.eigvalsh(G.T @ S @ G)
    kept = w[w >= del_thrs]
    return dict(n_target=len(sel), n_cont=int(G.shape[1]), n_deleted=int((w < del_thrs).sum()),
                min_kept=float(kept.min()) if kept.size else float('nan'),
                n_kept_below_1e5=int((kept < 1e-5).sum()), n_kept_below_1e4=int((kept < 1e-4).sum()),
                eigenvalues_lowest=[float(x) for x in w[:10]])


def spectrum(run_dir, molden_file=None, lmax=None, del_thrs=None):
    run = pathlib.Path(run_dir)
    c = json.loads((run / 'model.json').read_text())
    if molden_file is None:
        cand = run / c.get('molden', 'target.molden')
        molden_file = cand if cand.exists() else pathlib.Path(c['pyscf_molden'])
        if not molden_file.is_absolute():
            molden_file = run / molden_file
    dt = del_thrs if del_thrs is not None else float(c.get('del_thrs', 1e-7))
    return spectrum_from_molden(molden_file, c['irreps'], c['nob0'], c['continuum_exponents'], dt, lmax)


def selftest():
    from pyscf import gto, scf
    from pyscf.tools import molden as pmolden
    from ukrphase.orbitals import leakage
    fails = []

    def check(name, ok, detail=''):
        print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f'  ({detail})' if detail else ''), flush=True)
        if not ok:
            fails.append(name)
    mol = gto.M(atom='H 0 0 -0.37; H 0 0 0.37', basis='cc-pvdz', symmetry='D2h', verbose=0)
    mf = scf.RHF(mol).run()
    from pyscf import symm
    labels = np.array(symm.label_orb_symm(mol, mol.irrep_name, mol.symm_orb, mf.mo_coeff))
    irreps = list(mol.irrep_name)
    nob0 = [int((labels == ir).sum()) for ir in irreps]
    with tempfile.TemporaryDirectory() as t:
        f = pathlib.Path(t) / 'h2.molden'
        pmolden.from_mo(mol, str(f), mf.mo_coeff, ene=mf.mo_energy, occ=mf.mo_occ, symm=list(labels))
        base = {0: [2.0, 0.6, 0.2, 0.07], 1: [1.0, 0.3, 0.1], 2: [0.5, 0.15]}
        r0 = spectrum_from_molden(f, irreps, nob0, base)
        check('continuum size = sum over l of (2l+1) n_l', r0['n_cont'] == 4 + 3 * 3 + 5 * 2, f"{r0['n_cont']}")
        for l in (0, 1):
            dup = {k: list(v) for k, v in base.items()}; dup[l] = dup[l] + [dup[l][1]]
            r = spectrum_from_molden(f, irreps, nob0, dup)
            check(f'duplicated l = {l} exponent -> {2 * l + 1} extra deletion(s)',
                  r['n_deleted'] - r0['n_deleted'] == 2 * l + 1, f"{r0['n_deleted']} -> {r['n_deleted']}")
        rl = spectrum_from_molden(f, irreps, nob0, base, lmax=0)
        check('--lmax truncates the continuum', rl['n_cont'] == 4)
        leak = leakage(mol, mf.mo_coeff[:, :1], 10.0)
        mold = gto.M(atom='He 0 0 0', basis={'He': [[0, [0.01, 1.0]]]}, verbose=0)
        leak_d = leakage(mold, np.array([[1 / np.sqrt(mold.intor('int1e_ovlp')[0, 0])]]), 10.0)
        check('leakage: H2 1sigma_g contained, diffuse s leaks', leak[0] < 1e-10 and leak_d[0] > 0.1,
              f'{leak[0]:.1e}, {leak_d[0]:.2f}')
    print('== lindep_check selftest', 'FAILED: ' + ', '.join(fails) if fails else 'PASS')
    return 1 if fails else 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['selftest']:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('run_dirs', nargs='+'); ap.add_argument('--molden'); ap.add_argument('--lmax', type=int)
    ap.add_argument('--del-thrs', type=float); ap.add_argument('--json')
    a = ap.parse_args(argv)
    out = {}
    for rd in a.run_dirs:
        r = spectrum(rd, a.molden, a.lmax, a.del_thrs)
        out[rd] = r
        print(f'{pathlib.Path(rd).name:32s} ntarg={r["n_target"]:4d} ncont={r["n_cont"]:4d} deleted={r["n_deleted"]:3d} '
              f'min_kept={r["min_kept"]:.1e} kept<1e-5:{r["n_kept_below_1e5"]:3d} kept<1e-4:{r["n_kept_below_1e4"]:3d}',
              flush=True)
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(out, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
