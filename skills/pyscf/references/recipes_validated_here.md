# PySCF recipes that ran in the Nov 2026 projects

Everything in this file is **[validated]** in the named context unless tagged otherwise: `ukr` = UKRmol+
photoionization (PySCF 2.15.0, conda-forge, level-3 build), `cvd` = core–valence dipoles (PySCF 2.15.0 wheel,
geomeTRIC 1.1.1), `dyn` = heavy-atom dynamics grid analysis (numpy only). Code that ships with AUQChem is linked (the UKRmol+ helpers live in
[ukrmolplus/scripts](../../ukrmolplus/scripts/ukrphase/__init__.py)); other paths are relative to a project root `<project>/`. No project results are reproduced; the checks give the tolerances that were reached.

## 1. RHF orbitals with symmetry → `.npz` + Molden for GBTOlib/UKRmol+ [`ukr`, 2026-11-10]
```python
from pyscf import gto, scf, symm
from pyscf.tools import molden
mol = gto.M(atom=atoms, unit='Angstrom', basis='cc-pvdz', cart=False, symmetry=True, verbose=4)
mf = scf.RHF(mol); mf.conv_tol = 1e-11; e = mf.kernel()
labels = symm.label_orb_symm(mol, mol.irrep_name, mol.symm_orb, mf.mo_coeff)
np.savez('rhf.npz', e=e, mo_coeff=mf.mo_coeff, mo_energy=mf.mo_energy, mo_occ=mf.mo_occ, labels=labels)
molden.from_mo(mol, 'pyscf_raw.molden', mf.mo_coeff, ene=mf.mo_energy, occ=mf.mo_occ, symm=list(labels))
```
- Sketch of the step that was run: the saved `.npz` keys were exactly `e, mo_energy, mo_occ, mo_coeff, labels`
  (one irrep label per MO), and PySCF 2.15 wrote `[5d7f]`, `[9g]` and `Sym= A` lines into the raw Molden file.
- The geometry was pre-oriented (symmetry axis = z, centre of mass at the origin) and exactly symmetrised, because
  GBTOlib needs exact D2h-subgroup symmetry with its own axis convention; confirm PySCF's point group and that the
  coordinates were not re-oriented (compare `mol.atom_coords(unit='Angstrom')` with the input). [general guidance for
  the comparison]
- GBTOlib-readable Molden: upper-case spherical flags (`[5D7F]`, `[9G]`) and Molpro-style labels `Sym= <n>.<k>`
  (n-th orbital of irrep k, 1-based), see `fix_pyscf_molden` in [ukrmolplus/scripts/ukrphase/inputs.py](../../ukrmolplus/scripts/ukrphase/inputs.py). Irrep names must
  be the ones GBTOlib knows.
- The `.npz` is the single source for later checks (Koopmans energies E_HF − ε_hole, orbital labels per irrep).
- A Molden file can be read back into PySCF with `mol, e, C, occ, irrep, _ = molden.load(path)` (used to evaluate the
  exact orbitals GBTOlib saw).

## 2. Orbital leakage outside a sphere; "contained" Molden files [`ukr`, 2026-11-10/11]
```python
from pyscf import dft
def leakage(mol, C, radius, grid=(200, 302)):
    g = dft.gen_grid.Grids(mol); g.atom_grid = grid; g.prune = None; g.build()
    phi = dft.numint.eval_ao(mol, g.coords) @ C
    out = np.linalg.norm(g.coords, axis=1) > radius          # sphere about the origin
    return g.weights[out] @ phi[out] ** 2                    # fraction of each orbital's norm outside
```
- Unpruned (200, 302) atomic grids resolved leakage down to ~1e-14 for compact bases.
- To drop leaking virtuals for UKRmol+, reorder each irrep as occupied → kept virtuals → excluded and write the Molden
  with that order (`write_contained_molden`, [ukrmolplus/scripts/ukrphase/orbitals.py](../../ukrmolplus/scripts/ukrphase/orbitals.py)); GBTOlib then selects the first
  n_occ + n_kept per irrep.

## 3. Ghost atom carrying extra basis functions: overlap and linear dependence [`ukr`, 2026-11-10]
Predict how many continuum GTOs GBTOlib will delete and how ill-conditioned the rest is, before an expensive run:
```python
cont = [[l, [alpha, 1.0]] for l, exps in continuum_exponents.items() for alpha in exps]
mol_all = gto.M(atom=atoms + [['X', (0, 0, 0)]], unit='Angstrom', cart=False,
                basis={**{a[0]: 'cc-pvdz' for a in atoms}, 'X': cont})
S = mol_all.intor('int1e_ovlp')
# T = target MOs padded with zeros for the ghost functions, G = ghost functions
G = G - T @ np.linalg.solve(T.T @ S @ T, T.T @ S @ G)     # Schmidt against the target orbitals
G /= np.sqrt(np.einsum('ij,ik,kj->j', G, S, G))           # normalise (as GBTOlib) before symmetric orthogonalisation
w = np.linalg.eigvalsh(G.T @ S @ G)                       # eigenvalues < del_thrs are deleted
```
- This reproduced GBTOlib's deletion counts exactly in four runs ([ukrmolplus/scripts/lindep_check.py](../../ukrmolplus/scripts/lindep_check.py)). Kept
  eigenvalues only slightly above the threshold flagged the runs that later collapsed variationally.
- The ghost atom `X` has no charge or electrons; it only carries basis functions.

## 4. Orbitals and gradients on a Becke grid: one-electron integrals the other code lacks [`ukr`, 2026-11-11]
Used for ⟨h|∂_q|a⟩ between compact core orbitals h and all other orbitals (velocity gauge for UKRmol+):
```python
g = dft.gen_grid.Grids(mol); g.level = 5; g.build()      # Becke partition, Treutler radial grids (PySCF defaults)
ao = dft.numint.eval_ao(mol, g.coords, deriv=1)           # (4, ngrid, nao): value, d/dx, d/dy, d/dz
h, dh = ao[0] @ C_hole, ao[1:4] @ C_hole                  # hole orbital and its analytic gradient
# keep points where |h| sqrt(w) is non-negligible; other orbitals a(r) come from the other code on the same points
grad_int = -np.einsum('g,xgh,ga->xha', g.weights, dh, a_values)   # <h|d/dq|a> = -<d_q h|a>
```
- Closure checks that passed: the other code's hole orbital vs PySCF's on the grid (~1e-13); grid ⟨h|q|a⟩ vs the
  other code's analytic dipole integrals (~1e-6 relative at level 5); ⟨h|h⟩ = 1 and ⟨h|a⟩ = 0 to ~1e-8.
- Pruning the grid to points where the compact orbital is non-zero cut the cost without loss.
- Same pattern for Dyson-orbital sign checks: overlap of an external orbital set with PySCF orbitals on a level-2 grid,
  requiring |overlap| = √2 within 0.01 before taking the sign.

## 5. Dipole integrals, frames and sign conventions [`ukr`, `cvd`]
```python
with mol.with_common_orig((0, 0, 0)):                     # origin = frame origin (e.g. centre of mass)
    r_ao = mol.intor_symmetric('int1e_r', comp=3)          # electron position operator, +r
r_mo = np.einsum('xpq,pi,qj->xij', r_ao, C, C)
```
- Electron position integrals are +r (no charge factor); a dipole moment μ = −Σ r_e + Σ Z R_A must add the sign and the
  nuclear term explicitly. UKRmol+ DENPROP ion dipoles matched +Σ⟨z⟩ from PySCF to ~1e-10, and its signed ion–ion
  transition dipoles matched −⟨φ_j|r|φ_i⟩ between hole MOs to ~1e-12 (used to fix channel signs). [`ukr`]
- Löwdin-localized core holes from symmetry-adapted hole MOs: M = ⟨1s_a|φ_i⟩ from `S @ C_hole` rows of each atom's
  first 1s AO (`mol.ao_labels(fmt=False)`), U = (M Mᵀ)^(−1/2) M; check the Mulliken population of each localized hole
  on its own atom (`mol.aoslice_by_atom()`). [`ukr`]

## 6. DFT geometry optimisation with geomeTRIC [`cvd`, 2026-11-15]
```python
from pyscf import gto, dft
from pyscf.geomopt.geometric_solver import kernel as geometric_kernel
mol = gto.M(atom=atoms, basis='aug-cc-pvtz', unit='Angstrom', charge=0, spin=0, symmetry=False,
            max_memory=24000, verbose=4, output='pyscf.log')
mf = dft.RKS(mol).density_fit(auxbasis='aug-cc-pvtz-jkfit'); mf.xc = 'b3lypg'; mf.grids.level = 4; mf.conv_tol = 1e-10
tight = dict(convergence_energy=1e-8, convergence_grms=1e-5, convergence_gmax=1.5e-5,
             convergence_drms=4e-5, convergence_dmax=6e-5)      # = Gaussian opt=tight
conv, mol_eq = geometric_kernel(mf, maxsteps=100, **tight)      # returns (converged, Mole)
```
- Gaussian default criteria: energy 1e-6, grms 3e-4, gmax 4.5e-4, drms 1.2e-3, dmax 1.8e-3.
- `geometric_solver.optimize()` returns only the Mole; use `kernel()` to get the convergence flag.
- `b3lypg` = B3LYP with Gaussian's VWN-RPA correlation, needed to match a Gaussian-based reference geometry.
- Cost on 8 threads for a ~15-atom molecule at B3LYP/aug-cc-pVTZ with DF: ~1 min per optimisation step; analytic DF
  Hessian ~45 min (frequency check of the minimum). Expect ~1e-3 Å differences against another program (DF, grids).
- Start from all plausible rotamers; mirror-image results are one conformer.

## 7. TDA and restricted-excitation-window (CVS/REW) TDA for K edges [`cvd`, 2026-11-15]
```python
from pyscf import tdscf
td = tdscf.TDA(mf); td.nstates = 15; td.singlet = True
w_val, xy = td.kernel()
A, _ = td.get_ab()                                    # singlet A matrix, shape (nocc, nvir, nocc, nvir)
nocc, nvir = A.shape[:2]
check = np.abs(np.linalg.eigvalsh(A.reshape(nocc*nvir, -1))[:15] - w_val).max()   # must be ~0
ic = core_index('N')                                  # 1s orbital by Mulliken population on N and eps < -5 Ha
w, V = np.linalg.eigh(A[ic, :, ic, :])                # REW = CVS-TDA: occupied window = {1s}
mu = np.sqrt(2) * np.einsum('ka,xa->kx', V.T, r_mo[:, ic, nocc:])  # closed-shell singlet transition dipoles
f = 2/3 * w * (mu**2).sum(1)
```
- Restricting the TDA A matrix to the 1s occupied orbital is exactly the restricted-excitation-window TDA of NWChem;
  building it with PySCF's own kernel (`get_ab`) guarantees the same response kernel as the full TDA, and the full-A
  diagonalisation reproducing `td.kernel()` is the built-in check. It reproduced an NWChem REW-TDA benchmark.
  [literature: Stener, Fronzoni, de Simone, CPL 373, 115 (2003); Besley & Asmuruf, PCCP 12, 12024 (2010)]
- Identify the 1s orbital by element population and orbital energy, never by index; characterise each root by NTOs
  (SVD of its amplitude matrix) and element/π populations of hole and particle.
- Print raw energies; apply and print alignment shifts separately (TDDFT K-edge energies need large shifts).
- NWChem 7.3.1 from conda-forge installed into group storage ran the original REW-TDDFT/TDA for comparison
  (`CONDA_PKGS_DIRS=<software-root>/cache/conda-pkgs conda create -p <software-root>/envs/nwchem -c conda-forge nwchem`;
  unset `CONDA_ENVS_PATH`/`CONDA_ENVS_DIRS` first; set `NWCHEM_BASIS_LIBRARY=<env>/share/nwchem/libraries/`).

## 8. When PySCF is not available: numpy-only grid code [`dyn`, 2026-11-13]
- **Basis from OpenMolcas HDF5:** `PRIMITIVE_IDS` (centre, l, shell), `PRIMITIVES` (exponent, coefficient of a
  normalised primitive), `BASIS_FUNCTION_IDS` (centre, shell, l, m), `CENTER_COORDINATES` (bohr). Real solid harmonics
  (Helgaker convention; p ordered x, y, z = m +1, −1, 0). **Always reproduce `AO_OVERLAP_MATRIX` analytically** (checks
  ordering, signs and normalisation at once; ~1e-8 achieved, limited by file rounding).
- **Becke cells:** Gauss–Chebyshev radial grids × Lebedev spheres; `scipy.integrate.lebedev_rule(n)` takes the
  **degree** (29 → 302, 41 → 590, 53 → 974 points). Electron count to ~1e-5 was the closure check.
- Gradients of the numpy GTOs were checked against finite differences (~1e-9).

## 9. Broken-symmetry UKS ground-state MD after a hand-off [Example E, 2026-11-18]
- **SCF:** DF-UKS, conv_tol 1e-9, guess = the previous step's α/β densities.
- **BS search:** at the hand-off (HOMO/LUMO rotated ±45° in α/β) and every 5th closed-shell step (±0.1 rad), run a second SCF from mixed orbitals and keep the lower one.
- **Functional gate:** pass both the dynamics-level S₀ surface (cut + hot frames: RMSD ≤ 0.15, max ≤ 0.30 eV) and the CCSD(T) asymptotes (≤ 0.15 eV).
  - A hybrid can pass the surface and miss an asymptote by tenths of an eV. If none passes, the user decides and the bias goes with the products.
  - [literature] alternative: stay multireference on S₀ until the fragments separate.
- **Failure sign:** an ⟨S²⟩ jump 0 → ~1 with a large energy step is a BS solution switch, and the guard stops the segment.
- **Cost:** 3–15 s per 0.5 fs step (median 7 s; def2-TZVP, 16 threads, ~10 atoms), about 20× cheaper than the XMS-CASPT2 step it replaces.

## 10. Open-shell UKS/DFT screens: SCF solutions are not unique [a hydrated transition-metal anion project, 2026-11-20]
- **What happened:** in a DFT screen of open-shell cluster models, two reruns of the same task landed on SCF solutions
  0.06 and 0.16 eV above the first one; they were quarantined and the tasks resubmitted with a stability check (≈ 0.1k
  core-h superseded). Separately, several array tasks crashed because they shared one checkpoint/scratch file name.
- **Rule:** after every open-shell (UKS/UHF) SCF, run the stability analysis and follow the unstable direction until
  stable; keep the lowest solution and record ⟨S²⟩ and the energy, so reruns can be compared:
```python
mf = dft.UKS(mol).set(xc=xc, conv_tol=1e-10); mf.kernel()
for _ in range(5):                       # follow internal instabilities until stable
    mo_new, _, stable, _ = mf.stability(return_status=True)
    if stable: break
    dm = mf.make_rdm1(mo_new, mf.mo_occ); mf.kernel(dm)
print(mf.e_tot, mf.spin_square())
```
  `stability(return_status=True)` returns `(mo_internal, mo_external, stable_internal, stable_external)` in PySCF 2.15
  (checked in the source); the loop itself is [general guidance], the rule is validated.
- **Unique names per task variant:** `mf.chkfile` and `PYSCF_TMPDIR` must contain the task id and the variant
  (functional, basis, conformer), never a shared name. Scratch rules: [hpc-s3df](../../hpc-s3df/SKILL.md).
