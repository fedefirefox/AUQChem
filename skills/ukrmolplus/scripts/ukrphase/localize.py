# SPDX-License-Identifier: Apache-2.0
"""Localized core-hole (per-atom) photoionization amplitudes from coupled delocalized-hole channels (needs PySCF).

For equivalent atoms the frozen-orbital 1s holes are delocalised, symmetry-adapted combinations phi_i. A hole on
atom a is chi_a = sum_i U_ai phi_i (U real orthogonal: Loewdin-orthonormalised projections of the hole MOs onto the
atomic 1s functions). The corresponding ion state is |a^-1> = sum_i U_ai s_i |i^-1>_UKRmol, where s_i = +-1 is the
(arbitrary) phase of UKRmol's i-th ion state relative to a_phi_i|Phi_0>. The s_i are recovered from the SIGNED
inter-hole transition dipoles printed by DENPROP: <i^-1| sum r |j^-1> = -s_i s_j <phi_j| r |phi_i>.
The localized-hole dipole amplitudes are then d_a = sum_i U_ai s_i d_i, combined at a common photoelectron kinetic
energy (channel thresholds of equivalent holes differ slightly). Following Marante et al., PRA 102, 012815 (2020),
these are the physically meaningful per-atom amplitudes when the delocalised channels are coupled.

Dyson convention (`dyson_signs`): needs an `orbital_values` evaluator of CDENPROP Dyson orbitals (a GBTOlib-based
helper, not part of UKRmol+ releases); pass its path or set UKRMOL_ORBITAL_VALUES.

model.json paths (scf_npz, geometry, pyscf_molden) may be absolute or relative to the run directory.
Tested 2026-11-23: selftest (DENPROP signed-dipole parser on synthetic lines, U = 1 / s = 1 identity of
localized_amplitudes, C2 partner relation of an exactly symmetric pair) PASS. `localization` and `dyson_signs` were
used in production on a six-hole C 1s run (DENPROP and Dyson sign routes agreed); not re-run for this release.
Provenance: generalized from a photoionization-dipole project library (element argument, run-relative paths,
evaluator path from the environment).
"""
import json, os, pathlib
import numpy as np

from . import HARTREE_EV


def denprop_signed_dipoles(path, n):
    """<I| sum_e r_e |J> (x, y, z) between energy-ordered target states I, J (1-based) from target.denprop.out."""
    T = np.full((n, n, 3), np.nan)
    comp = {1: 0, -1: 1, 0: 2}                     # real-harmonic m of l=1 -> x, y, z
    for line in pathlib.Path(path).read_text().splitlines():
        p = line.split()
        if len(p) == 9 and p[0] == '1' and p[5] == '19' and p[6] == '1':
            try:
                I, J, M, v = int(p[1]), int(p[3]), int(p[7]), float(p[8].replace('D', 'E'))
            except ValueError:
                continue
            T[I - 1, J - 1, comp[M]] = v
            T[J - 1, I - 1, comp[M]] = v
    return T


def run_path(run_dir, p):
    """Path from model.json: absolute, or relative to the run directory."""
    p = pathlib.Path(p)
    return p if p.is_absolute() else pathlib.Path(run_dir) / p


def hole_orbitals(cfg, run_dir):
    """PySCF molecule + hole MO coefficients (CONGEN order) for a CoreHoleModel run."""
    from pyscf import gto
    scf = np.load(run_path(run_dir, cfg['scf_npz']))
    lab, C = scf['labels'], scf['mo_coeff']
    idx = [np.where(lab == cfg['irreps'][s])[0][h - 1] for s, h in cfg['holes']]
    atoms = [l.split() for l in run_path(run_dir, cfg['geometry']).read_text().splitlines()[2:] if l.strip()]
    basis = cfg['target_basis'].split()[0].lower()
    mol = gto.M(atom=[[a[0], tuple(map(float, a[1:]))] for a in atoms], unit='Angstrom', basis=basis, cart=False, verbose=0)
    return mol, C[:, idx]


def dyson_file(run_dir):
    """CDENPROP Dyson orbitals of the run; runs that re-use an inner region find it next to the CI vectors."""
    run = pathlib.Path(run_dir)
    for d in (run, (run / 'fort.250').resolve().parent):
        if (d / 'dyson_orbitals.ukrmolp0').exists():
            return d / 'dyson_orbitals.ukrmolp0'
    return None


def dyson_signs(run_dir, orbital_values=None, level=2):
    """Sign d_k of <Dyson_k | h_k> for each hole k (CONGEN order), Dyson_k = sqrt(N) <Theta_k | Psi_0> from CDENPROP.

    UKRmol+ fixes the signs of the ion and N+1 CI vectors arbitrarily; their product is the sign of the Dyson orbital
    relative to the hole MO h_k (Molden file). Multiplying channel k by d_k makes every amplitude refer to a Dyson
    orbital = +sqrt(2) h_k. Returns None if no Dyson file is available.
    """
    import subprocess, tempfile
    from pyscf.tools import molden
    from pyscf.dft import gen_grid, numint
    run = pathlib.Path(run_dir)
    f = dyson_file(run)
    if f is None:
        return None
    exe = orbital_values or os.environ.get('UKRMOL_ORBITAL_VALUES')
    if not exe:
        raise RuntimeError('dyson_signs needs an orbital_values evaluator: pass orbital_values= or set UKRMOL_ORBITAL_VALUES')
    cfg = json.loads((run / 'model.json').read_text())
    mol, e, C, occ, irr, _ = molden.load(str(run / 'target.molden'))
    g = gen_grid.Grids(mol); g.level = level; g.build()
    cols = [list(irr).index(f'{h}.{s + 1}') for s, h in cfg['holes']]
    H = numint.eval_ao(mol, g.coords) @ C[:, cols]
    keep = np.abs(H).max(1) * np.sqrt(g.weights) > 1e-12
    x, w, H = g.coords[keep], g.weights[keep], H[keep]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        with open(tmp / 'p.bin', 'wb') as fh:
            np.array([len(x)], np.int64).tofile(fh); x.astype(np.float64).tofile(fh)
        (tmp / 'in.nml').write_text(f"&vals_nml\n filename='{f.resolve()}', a=0.0,\n pointsfile='{tmp / 'p.bin'}', "
                                    f"outfile='{tmp / 'v.bin'}',\n/\n")
        subprocess.run([str(exe)], stdin=open(tmp / 'in.nml'),
                       stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, check=True, cwd=tmp)
        with open(tmp / 'v.bin', 'rb') as fh:
            no, n = np.fromfile(fh, np.int64, 2); V = np.fromfile(fh, np.float64, no * n).reshape(no, n)
    O = (V * w) @ H                                              # <Dyson_d | h_k>
    match = np.argmax(np.abs(O), axis=0)
    ov = O[match, np.arange(O.shape[1])]
    if len(set(match.tolist())) != len(match) or np.max(np.abs(np.abs(ov) - np.sqrt(2))) > 0.01:
        raise RuntimeError(f'Dyson orbitals do not map onto the hole orbitals: overlaps {ov}')
    return dict(d=np.sign(ov), overlap=ov.tolist(), file=str(f))


def localization(run_dir, element):
    """Return dict(U (n_atom x n_hole), s (n_hole), atoms (indices), report) for a finished run."""
    run = pathlib.Path(run_dir)
    cfg = json.loads((run / 'model.json').read_text())
    mol, Ch = hole_orbitals(cfg, run)
    n = Ch.shape[1]
    S = mol.intor('int1e_ovlp')
    # atomic 1s = first s shell AO on each atom of `element` (the element of the equivalent core holes)
    atoms = [i for i in range(mol.natm) if mol.atom_symbol(i) == element]
    ao1s = [next(j for j, lbl in enumerate(mol.ao_labels(fmt=False)) if lbl[0] == a and lbl[2] == '1s') for a in atoms]
    M = (S @ Ch)[ao1s, :]                                         # <1s_a | phi_i>
    w, V = np.linalg.eigh(M @ M.T)
    U = V @ np.diag(w ** -0.5) @ V.T @ M                           # Loewdin: closest orthogonal to M
    # localisation quality: Mulliken population of chi_a on atom a
    chi = Ch @ U.T
    pop = []
    for k, a in enumerate(atoms):
        sl = slice(*mol.aoslice_by_atom()[a][2:])
        pop.append(float((chi[:, k] @ S)[sl] @ chi[sl, k]))
    # channel signs from DENPROP signed transition dipoles
    with mol.with_common_orig(np.zeros(3)):
        r = mol.intor_symmetric('int1e_r', comp=3)
    rmo = np.einsum('xpq,pi,qj->ijx', r, Ch, Ch)
    idt = cfg['idtarg']
    T = denprop_signed_dipoles(run / 'target.denprop.out', n)
    Tc = T[np.ix_([i - 1 for i in idt], [i - 1 for i in idt])]     # -> CONGEN order
    ratio = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            if i != j:
                c = np.argmax(np.abs(rmo[i, j]))
                ratio[i, j] = Tc[i, j, c] / (-rmo[j, i, c]) if abs(rmo[i, j, c]) > 1e-3 else np.nan
    s = np.ones(n)
    for j in range(1, n):
        s[j] = np.sign(ratio[0, j]) if np.isfinite(ratio[0, j]) else np.nan
    off = ~np.eye(n, dtype=bool) & np.isfinite(ratio)
    consistency = float(np.max(np.abs(np.abs(ratio[off]) - 1)))
    sign_ok = all(np.isclose(np.sign(ratio[i, j]), s[i] * s[j]) for i in range(n) for j in range(n)
                  if i != j and np.isfinite(ratio[i, j]))
    return dict(U=U, s=s, atoms=atoms, pop=pop, idtarg=list(idt), report=dict(
        population_on_own_atom=pop, sign_pattern=s.tolist(), dipole_ratio_max_dev_from_1=consistency,
        sign_pattern_consistent=bool(sign_ok)))


def localized_amplitudes(ds, loc, ek_ev=None):
    """d_a = sum_i U_ai s_i d_i at common kinetic energies (bra_coulomb convention, Coulomb factor at exact k).

    ds ion states are in UKRmol energy order; U and s are in CONGEN (hole) order: idtarg maps CONGEN k -> energy rank.
    """
    from .amplitudes import coulomb_phase
    U, s = loc['U'], loc['s']
    order = [i - 1 for i in loc['idtarg']]
    thr = ds['ion_threshold_ha'][order]
    if ek_ev is None:
        ek_ev = (ds['escat_ha'] - thr.max()) * HARTREE_EV
        ek_ev = ek_ev[ek_ev > 0]
    ek = ek_ev / HARTREE_EV
    D = ds['D'][0][order]                                         # (nI, nLM, 3, nE) RSOLVE ket, CONGEN order
    Di = np.empty(D.shape[:3] + (ek.size,), complex)
    for i in range(D.shape[0]):
        e_i = ds['escat_ha'] - thr[i]
        Di[i] = np.apply_along_axis(lambda y: np.interp(ek, e_i, y.real) + 1j * np.interp(ek, e_i, y.imag), -1, D[i])
    Dloc = np.einsum('ai,ilqe->alqe', U * s[None, :], Di)
    k = np.sqrt(2 * ek)
    f = np.array([(-1j) ** int(l) * np.exp(1j * coulomb_phase(int(l), -ds['charge'] / k)) for l, m in ds['lm']])
    Bloc = f[None, :, None, :] * np.conj(Dloc)
    return dict(ek_ev=ek_ev, D=Dloc, B=Bloc)


def c2_partner_check(Bloc, lm, atoms_perm):
    """C2(z) relation between partner atoms: B_b[lm, q] = +-(-1)^m sigma_q B_a[lm, q], sigma = (y:-1, z:+1, x:-1)."""
    sig = np.array([-1, 1, -1])[None, :, None]                   # storage order y, z, x
    par = np.array([(-1) ** abs(int(m)) for l, m in lm])[:, None, None]
    worst = 0.0
    for a, b in atoms_perm:
        ref = par * sig * Bloc[a]
        best = min(np.max(np.abs(Bloc[b] - sgn * ref)) for sgn in (1, -1)) / np.max(np.abs(Bloc[a]))
        worst = max(worst, float(best))
    return worst


def localized_dataset(ds, L):
    """Package localized-hole amplitudes in the dipoles.h5 schema (one 'ion state' per atom, common energy grid)."""
    n = L['D'].shape[0]
    ek = L['ek_ev'] / HARTREE_EV
    out = dict(ds)
    out.update(escat_ha=ek, D=L['D'][None], B=L['B'][None], ion_threshold_ha=np.zeros(n),
               ion_energy_ha=np.full(n, np.nan), ion_irrep=np.full(n, -1), ion_spin=np.full(n, 2),
               present=np.ones((n, len(ds['lm'])), bool), sym_of=np.full((n, len(ds['lm'])), -1))
    return out
