# UKRmol+ scripts shipped with the skill (`skills/ukrmolplus/scripts/`)

All scripts are Apache-2.0, run with Python 3.8+ and numpy/scipy (h5py for the HDF5 outputs, PySCF where stated).
Run them from `skills/ukrmolplus/scripts/` or by absolute path: each adds its own directory to `sys.path`, so
`import ukrphase` works without installation. None of the self-tests needs UKRmol+ binaries or a cluster.
Conventions behind every number: [conventions_and_outputs.md](conventions_and_outputs.md); the chain itself:
[workflow_photoionization_dipoles.md](workflow_photoionization_dipoles.md); gates:
[validation_and_pitfalls.md](validation_and_pitfalls.md).

## 1. Scripts

| Script | Purpose | Usage | Self-test (registry name) |
|---|---|---|---|
| `run_core_se.py` | Resumable stage driver for the core-hole static-exchange + target-virtual L2 model: Molden fix, `scatci_integrals`, ion targets, DENPROP, N+1 CONGEN/SCATCI, CDENPROP, SWINTERF/RSOLVE, DIPELM | `run_core_se.py RUN_DIR STAGE... [--np N] [--bin DIR] [--dry-run] [--force]`; stages `molden integrals targets denprop scattering outer dipelm` or `all` | `run_core_se.py selftest`: mock binaries, ~2 s (`ukr_run_core_se_selftest`) |
| `lindep_check.py` | Predicts continuum deletions and conditioning (GBTOlib-style orthogonalisation) before the integrals; the variational-collapse precursor check | `lindep_check.py RUN_DIR... [--molden F] [--lmax L] [--del-thrs X] [--json OUT]` | `lindep_check.py selftest`, PySCF (`ukr_lindep_selftest`, needs pyscf) |
| `validate_against_dipelm.py` | Gate B: rebuilds DIPELM σ (`photo_xsec`), photon energies and the complex MF amplitudes (`photo_MFDip_*`) from the pw-dipole files | `validate_against_dipelm.py RUN_DIR [--ip HA] [--pw fort.141 ...] [--json OUT]`; exit 1 on failure | `validate_against_dipelm.py selftest` (`ukr_validate_dipelm_selftest`) |
| `postprocess.py` | Finished run → `results/`: `dipoles.h5`, `dipoles_kspace.h5`, `phases.csv`, `validation.json`, `run_manifest.json` (sha256), `native/` copy; Dyson sign convention; localized per-atom holes | `postprocess.py RUN_DIR [--out DIR] [--e-ref 10] [--element C] [--c2-perm perm.json] [--orbital-values EXE] [--no-dyson] [--no-localize]` | `postprocess.py selftest` (`ukr_postprocess_selftest`) |
| `ukrphase/` | The library (below) | `python -m ukrphase selftest` | 25 checks, ~5 s (`ukr_ukrphase_selftest`) |
| `dyson_coulomb_dipoles.py` | High-energy alternative (Dyson + Coulomb waves): [dyson_coulomb_high_energy.md](dyson_coulomb_high_energy.md) | see its header | `test` (needs pyscf) |

Environment: `UKRMOL_BIN` (UKRmol-in/out `bin` directory; or `--bin`), `UKRMOL_MPIRUN` (launcher for
`scatci_integrals`, default `mpirun --oversubscribe`), `UKRMOL_ORBITAL_VALUES` (evaluator of CDENPROP Dyson orbitals on
points, needed only for the Dyson sign convention; it is a GBTOlib-based helper, not part of UKRmol+ releases and not
shipped). PySCF: on nodes where the conda PySCF build crashes with "Illegal instruction" (AVX-512 builds on AMD
login nodes), run the PySCF parts with a portable build (see the pyscf skill).

## 2. The `ukrphase` library

| Module | Content |
|---|---|
| `parsers` | RSOLVE pw-dipole reader (UNFORMATTED with 8-byte integers, FORMATTED), DIPELM `photo_MFDip` reader; writers of the same layouts for fixtures |
| `amplitudes` | DIPELM real harmonics X_lm, Coulomb phase σ_l, `IonChannelSet` (channels of one ion over all symmetries, coherent MF amplitude, σ) |
| `phase` | validity mask, segment-wise unwrapping, relative phase (never across a gap), dφ/dE and τ = ħ dφ/dE |
| `orientation` | orientation-averaged interference correlations C(E_i, E_i+1) for k ∥ ε, k ⊥ ε and angle-integrated; `effective_phase` (v2, alias-free) |
| `observables` | σ(E), β(E) from `dipoles.h5` |
| `export` | `build` (all symmetries → one dataset), `write_h5`, `long_table` + `write_table_csv` (no pandas), k-space export |
| `kspace` | `MomentumDipole`: d_ε(k) at arbitrary momentum (Coulomb factor exact at each k, smooth part interpolated) |
| `inputs` | `CoreHoleModel` (all native inputs), continuum-basis reader (recovers the inconsistent `jco` of a library file), integrals-log parser, `fix_pyscf_molden` |
| `geometry` | strict XYZ reader, isotope mass table (Z ≤ 56 + common heavy elements), centre of mass, optional C2 orientation and exact symmetrisation |
| `orbitals` | leakage of orbitals outside r = a, reordered "contained" Molden file (PySCF) |
| `localize` | DENPROP signed ion–ion dipoles, Löwdin-localized holes, relative channel signs, Dyson signs, per-atom amplitudes, C2 partner check (PySCF) |

## 3. `model.json` (the run description read by every script)
CoreHoleModel fields (`name, irreps, sym_op, nocc, nob0, holes, nelect, molden, rmatrix_radius, continuum_exponents`,
optional `del_thrs, nob, ismax, raf, energy_start_ev, energy_step_ev, n_energies, energy_ranges, form_pw_dipoles,
mpi_integrals, max_ijrs_size, scat_irreps, first_ip_ha, l2_virtuals, dipelm_grid, hole_label`) plus
`pyscf_molden` (raw PySCF Molden), `scf_npz` (PySCF RHF: `e, mo_energy, mo_occ, mo_coeff, labels`), `geometry`
(XYZ, Å), `target_basis` (first word = PySCF basis name, used by `localize`), optional `ip_used_ha`, `gauge`.
Paths are absolute or relative to the run directory. `run_core_se.py` adds `nob`, `idtarg`, `target_energies_ha`,
`koopmans_check_max_abs_ha`, `lowest_n1_eigenvalues_ha`, `e_hf_ha`. Irreps are 0-based in GBTOlib order; products
are XORs of the indices; holes are `[irrep, index within the irrep (1-based)]` in CONGEN order.
Unit numbers: target CI 7001+k, N+1 CSFs 70+S, N+1 CI vectors 250+S, CDENPROP 620+S, pw dipoles 140+S.

## 4. Conventions fixed in code
- Stored RSOLVE quantity: ket ⟨Φ₀|Σr|Ψ⁻(E)⟩, energy-normalised, no Coulomb phase; component order **y, z, x**.
- `bra_coulomb = (−i)^l e^{iσ_l} conj(ket)`, σ_l = arg Γ(l+1+iη), η = −Z/k; MF amplitude A = Σ X_lm(k̂) bra.
- X_1,1 ∝ x, X_1,−1 ∝ y, X_1,0 ∝ z; ε not conjugated.
- Momentum normalisation: d = A/√k.
- Effective orientation-averaged phase: **use `effective_phase` (v2)**. The plain cumulative arg C (v1,
  `coulomb_l=None`) aliases where the Coulomb phase step exceeds π. That happens below ~0.04 eV on a 0.01 eV grid,
  and from threshold on coarse grids: on a 0.5 eV grid starting at 0.05 eV, v1 was off by 8π in a CH4 C 1s run.
  v2 removes the l = L Coulomb increments analytically and adds σ_L back, so it is exact wherever the
  short-range phase is resolved.
- Final-state signs: arbitrary unless the Dyson convention ran (`validation.json: dyson_convention`). The metadata
  `phase_convention` says which.

## 5. Validation record (23 Nov 2026)
- All five self-tests PASS (ukrphase 25 checks; run_core_se 8; validate 3; postprocess 4; lindep 5).
- Regression against the production project tools on real runs (read-only):
  - `run_core_se.py --dry-run` reproduced byte-identical inputs for all 22 input files of a CH4 C 1s run (with
    `hole_label = "C1s"`).
  - `postprocess.py` reproduced `dipoles.h5` exactly and `phases.csv` value-identically.
  - Gate B: CH4 σ 4.2e-5, MF 1.6e-14. UKRmol-out `PCCHF_A` FORMATTED test (30 ion states): σ 4.7e-5, MF 6.8e-11.
  - `lindep_check.py`: identical counts on CH4 and on two N2 aug-cc-pVQZ runs.
- Not re-run for this release: `localize.localization` and `dyson_signs`, which need PySCF and the evaluator. They
  were used in production on a six-hole C 1s run, where the DENPROP and Dyson sign routes agreed.
