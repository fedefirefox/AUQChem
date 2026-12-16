# End-to-end workflow: core-hole photoionization dipoles with UKRmol+ 3.3

The chain below produced complex partial-wave photoionization dipoles for a closed-shell neutral and frozen-orbital
(Koopmans) core-hole ions, in the static-exchange + target-virtual L² model. The namelists were written by a small
Python generator (`scripts/ukrphase/inputs.py`) and run by a resumable stage driver (`scripts/run_core_se.py`). Templates:
`ukrmol-in-3.3.0/tests/suite/C2v_photoionization_PCCHF_A/inputs` and the UKRmol-out test of the same name; keywords
were checked in `doc/congen`, `doc/scatci`, `GBTOLib-4.0.0/doc/scatci_integrals.md`, `compak/rsolve_compak.f` and
`dipelm/dipelm_procs.f90`. **Check every keyword against your own release; do not invent keywords.** [validated 2026-11-10]

## 1. Program chain and files

| step | program | reads | writes (unit / file) |
|---|---|---|---|
| 0 | PySCF RHF → Molden (fixed for GBTOlib) | geometry | `target.molden` |
| 1 | `scatci_integrals` (MPI + OpenMP) | `inp`, Molden, continuum exponents | `moints` (renamed `fort.16`), `log_file.<rank>` |
| 2 | `congen` + `scatci`, one CONGEN set per ion state | `fort.16` | target CSFs, target CI (`fort.26`) |
| 3 | `denprop` | target CI, `fort.16` | ion properties and transition moments (`fort.24`), Dyson-related data |
| 4 | `congen` + `scatci` per N+1 irrep | `fort.16`, `fort.26` | N+1 CSFs `fort.70+S`, CI vectors `fort.250+S` |
| 5 | `cdenprop` per dipole-reachable irrep | `fort.24`, `fort.16`, CI vectors | inner-region dipoles `fort.620+S`, `dyson_orbitals.ukrmolp0` |
| 6 | `swinterf` per irrep | CI vectors, `fort.16` | boundary amplitudes/channels (`fort.10`, `fort.21`) |
| 7 | `rsolve` per irrep | `fort.10`, `fort.21`, `fort.620+S` | K-matrices (`fort.19`), **pw dipoles `fort.140+S`** |
| 8 | `dipelm` | all `fort.140+S` | `photo_xsec`, `photo_total_xsec`, `photo_beta_*`, `photo_MFDip_*`, `photo_MFPAD_*` |

- `scatci_integrals` reads its namelists from a file named `inp` in the run directory; the driver writes `inp` before
  the integrals and copies the CDENPROP input to `inp` before each CDENPROP call. [validated, `scripts/run_core_se.py`]
- An outer-region rerun (new energy grid) or a new dipole operator reuses the inner region through symlinks
  (`fort.16`, `fort.24`, `fort.26`, `fort.70+S`, `fort.250+S`, target and scattering outputs). A fine-grid rerun matched
  the coarse run at shared energies to ~1e-10. [validated 2026-11-10]
- Do not run only DIPELM and assume it computes wavefunctions: it only post-processes RSOLVE's pw dipoles. [validated]

## 2. Stage driver pattern [validated 2026-11-10]

`python scripts/run_core_se.py RUN_DIR molden integrals targets denprop scattering outer dipelm [--np N] [--bin DIR] [--dry-run]`
- All settings live in `RUN_DIR/model.json` (irreps, symmetry operations, occupations, holes, radius, continuum
  exponents, deletion threshold, energy grid, Molden/SCF paths, model description). One directory per variant.
- Each stage writes `stage_<name>.done`; resubmitting resumes after the last finished stage. `--dry-run` writes all
  inputs without running (used to diff a convergence variant against production: only the intended keys may change).
- Every command is logged with its wall time and return code in `timings.txt`; a non-zero rc, `MPI_ABORT` or
  `FATAL ERROR` stops the stage.
- Automatic checks: target orbital count from the integrals log equals the request; Koopmans ion energies
  (E_HF − ε_hole) after DENPROP; no N+1 eigenvalue below E_HF after SCATCI.

## 3. Geometry and symmetry [validated 2026-11-10, `scripts/ukrphase/geometry.py`]
- GBTOlib supports **D2h and its subgroups only** and requires the Molden geometry to be **exactly** symmetric
  (`symmetry.f90:175-210`). The continuum is centred at the origin: put the centre of mass there.
- Procedure: find the best symmetry axis (here C2) through the centre of mass, rotate it onto z, average each atom with
  the symmetry image of its partner, force on-axis atoms onto the axis. Record the input SHA256, the RMS deviation from
  symmetry and the maximum displacement (it should be ≲ 0.01 Å; report it).
- `sym_op` examples: C2(z) = `'XY'` (irreps A, B; z ∈ A, x,y ∈ B); D2 = `'XZ','YZ'` (A, B3, B2, B1 ↔ x→B3, y→B2,
  z→B1); D2h = `'X','Y','Z'` (Ag, B3u, B2u, B1g, B1u, B2g, B3g, Au). Irrep products are bit-wise XOR of the GBTOlib
  irrep indices. [validated on the three systems]
- Equivalent atoms in a lower symmetry give delocalized, nearly degenerate core orbitals; plan the channel coupling
  and the localization step from the start (section 9).

## 4. Target orbitals → Molden [validated 2026-11-10]
- PySCF RHF with point-group symmetry, spherical basis (`cart=False`), tight convergence. Save `mo_coeff`, `mo_energy`,
  `mo_occ`, irrep labels and E_HF (`.npz`) for later checks.
- GBTOlib needs spherical functions (`[5D7F]`, `[9G]` in upper case) and Molpro-style labels `Sym= <n>.<irrep>`: the
  PySCF Molden file is rewritten accordingly (`fix_pyscf_molden` in `scripts/ukrphase/inputs.py`). Irrep names must be the
  ones GBTOlib knows (`const.f90:324-332`). [validated]
- `select_orbitals_by = 1` + `nob = n per irrep` takes the first n orbitals of each irrep in Molden order. To exclude
  diffuse virtuals that leak out of the sphere, reorder each irrep as occupied → kept virtuals → excluded virtuals and
  set nob = n_occ + n_kept (`write_contained_molden` in `scripts/ukrphase/orbitals.py`, leakage threshold 1e-4 there;
  1e-5 was used as the stricter acceptance in the radius scan). [validated]
- CONGEN limits: ≤ 10 orbital sets, ≤ 75 pqn triplets, ≤ 150 electrons (`congen_data.f90:39-49`). [validated, source]

## 5. Inner region

### 5.1 Integrals (`&target_data`, `&continuum_data`, `&process_control`)
```
&target_data  a = <radius>, no_sym_op = <n>, sym_op = 'XY', molden_file = 'target.molden',
              nob = <target orbitals per irrep>, select_orbitals_by = 1, /
&continuum_data  del_thrs = 1.0e-7, <one per irrep>, min_l = 0, max_l = <lmax>,
                 exponents(:,0) = ..., exponents(:,1) = ..., ... /
&process_control  max_ijrs_size = 2000, calc_radial_densities = .true., delta_r1 = 0.25,
                  molecular_2el_algorithm = 0, /
```
- Continuum exponents: UKRmol-scripts `swmol3.continuum.q1.r<a>.L<l>` (q = 1: fitted to Coulomb functions of charge
  +1, correct for a singly charged ion), or refitted sets ([validation_and_pitfalls.md](validation_and_pitfalls.md) §3).
  Files marked as optimised for a mixed GTO/BTO continuum must not be used for a pure GTO continuum.
- Continuum orbitals are Schmidt-orthogonalised to the target orbitals and then symmetrically orthogonalised; overlap
  eigenvalues below `del_thrs` are deleted. The integrals log prints "Orbitals for symmetry i, for target, PCO,
  continuum" per irrep; parse it to get `nob` (target + continuum) for CONGEN/SCATCI. GBTOlib aborts if the projected
  norm² of a continuum GTO drops below 1e-7. [validated]

### 5.2 Ion (target) states: one CONGEN set per core hole
- Each ion state = closed shells minus one electron in hole orbital h (frozen orbitals, doublet). `&state` with
  `qntot = 2,<irrep>,0`, `iscat = 1`, `nelect = N−1`, reference determinant per irrep, `&wfngrp` with the closed shells
  except h as one product and h singly occupied as the other (`ndprod = 2`). SCATCI `nstat = 1`, one CI set per hole
  (`nciset = k`). [validated, template PCCHF_A]
- **Check:** each ion energy equals E_HF − ε_h; it agreed to ~5e-9 Ha in every run. [validated]
- DENPROP (`ipol = 0`, `ntgt = <n holes>`, `npflg(9) = 1`, `zlast = .true.`, `isw = 1`) gives the ion–ion transition
  moments needed for the channel coupling (and, signed, for the relative channel phases).

### 5.3 N+1 (scattering) space per singlet irrep S
Configuration groups (`&wfngrp`), all with the neutral reference occupation:
1. **hole_k × continuum** (`qntar = 2,<irrep of hole>,0`), continuum irrep = irrep(hole) XOR S. Close-coupling part:
   all hole channels coupled.
2. **hole_k × every target virtual** (`qntar = -1,0,0`): L² functions that describe the photoelectron close to the
   nuclei, where one-centre continuum GTOs are inadequate. Essential for core ionization (CH₄ benchmark). [validated]
3. **the neutral HF configuration** (only in the irrep of the initial state).

SCATCI: `icidg = 1, iexpc = 1, icitg = 1, idiag = 2, ntgsym = <n holes>, mcont = <continuum irrep per hole>,
notgt = <continuum orbitals in that irrep>, numtgt = 1,…, ntgtf = 1..n, ntgts = 1,…, ukrmolp_ints = .true.`; all
~1300 configurations per irrep were diagonalised exactly in minutes.

**Collapse guard:** no N+1 eigenvalue may lie below E_HF (tolerance 0.02 Ha in the initial-state irrep, where a small
lowering from continuum relaxation is physical; 1e-3 Ha elsewhere). States below it signal near-linear dependence of
target virtuals and continuum. Fix by a compact target basis, fewer/contained virtuals or a larger `del_thrs`, never by
ignoring it. [validated 2026-11-10: N₂ cc-pVQZ and aug-cc-pVQZ runs stopped here]

### 5.4 CDENPROP
```
&DENINP lutdip = 24, luprop = 16, lutargci = 26, lupropw = 620+S, lucsf = 70, 70+S, lucivec = 250, 250+S,
        nstat = 1, 0, nciset = 1, 1, numtgt = 1,…, ibra_or_ket_bound = 1, itarget_spin = 2,…,
        target_phase_correction = .false., gflag = 0, isw = 1, /
&L2CONTRACT /
```
Initial state = the lowest eigenvector of irrep 0 (the default; see §7); the dipole-reachable irreps are those of x,
y and z. CDENPROP also writes Dyson orbitals (`dyson_orbitals.ukrmolp0`, `.molden0`), used for the sign convention.

## 6. Outer region
```
&swintfin luamp = 16, luci = 250+S, mgvn = S, stot = 1, ntarg = <n>, idtarg = <ion states in energy order>,
          rmatr = <a>, ismax = 2, ukrmolp_ints = .true., /
&rslvin mgvn = S, stot = 1, newbut = 0, nerang = 2, nescat = 500, 1905,
        einc = 0.002, 0.002, 1.01, 0.01, ieunit = 2, ikform = 'F',
        calcdip = 1, 1, <n ion states>, lu_inner_dipoles = 620+S, lu_pw_dipoles = 140+S,
        form_pw_dipoles = 'UNFORMATTED', /
&bprop raf = <a>, igail = 2, /
```
- `idtarg` maps the CONGEN order of the ion states onto energy order; compute it from the target energies.
- `ismax = 2`: ion multipoles up to quadrupole for the outer-region potential. `raf = a` (no outward propagation, as in
  the UKRmol+ photoionization tests), `igail = 2` (Coulomb asymptotics). Long-range couplings beyond a are therefore
  neglected; the radius scan tests this. [validated]
- `calcdip(1) = 1` enables pw dipoles, `calcdip(2)` = number of initial (neutral) states, `calcdip(3)` = highest ion
  state kept. Up to 10 energy subranges (`MAXENR`); `einc` gives (start, step) per subrange. [validated, source]
- **Energies** are electron energies relative to the **lowest ion state included**; each channel's KE is
  E − (E_i − E_1). With `ieunit = 2` (eV) RSOLVE converts with an approximate Rydberg constant (0.0735,
  `rsolve_compak.f:170`); keep your own bookkeeping in hartree. [validated]
- **Grid:** start ≥ 0.002 eV, 2 meV steps below 1 eV, 10 meV above. Coarse 0.1 eV grids leave the threshold region
  aliased: the Coulomb phase changes by > π/2 per 0.1 eV below ~0.5 eV. [validated 2026-11-10]
- RSOLVE prints "K-matrices will be calculated for <n> energies in the range [...] EV": check it against the request.

### DIPELM (native cross-check)
```
&dipelminp lu_pw_dipoles = 140, 141, ..., nset_pw_dipoles = 1, ..., format_pw_dipoles = 'UNFORMATTED',
           no_neutral_states = 1, no_ion_states = <n>, smooth = .false., calc_oriented_observables = .true.,
           first_IP = <Ha, optional: fixes the photon-energy scale>, /
&orient ngrdproj = 37, 72, no_ion_states_orient = <n>, select_ion_states_orient = 1..n,
        no_neutral_states_orient = 1, select_neutral_states_orient = 1,
        calc_mol_frame_observables = .true., write_dipoles = .true., /
```
`write_dipoles = .true.` writes the coherent MF amplitude to `photo_MFDip_ion_state_i_neutral_state_j` (stream
binary, θ fastest, components y, z, x, complex double, energies in Ha). Use it to validate your own reconstruction
(Gate B). DIPELM's text cross sections have only ~5 significant digits, which limits the σ comparison to ~5e-5.
[validated]

## 7. Initial state and photon energy [validated 2026-11-11, [velocity_gauge_extension.md](velocity_gauge_extension.md)]
- UKRmol+ default: the lowest N+1 eigenstate of the initial-state irrep, i.e. Φ_HF plus a small admixture of
  1s → continuum singles (energy lowering of order 0.1 mHa). Its extra length-gauge terms changed σ by a few percent.
- For a gauge-consistent model, the HF determinant was used as initial state in both gauges (the ePolyScat model).
- The photon energy is ω = I_p + E_kin. With the HF initial state use I_p = E_ion − E_HF; the default initial state
  lies slightly below E_HF, a relative effect of ~1e-5 on ω. For localized holes one ω was used for channels whose
  thresholds differ by meV (~1e-4 relative). Both negligible, but document them.
- Frozen-orbital (Koopmans) core IPs lie well above experiment (no core-hole relaxation). Report dipoles against KE;
  users add the experimental I_p for photon energies. [general guidance, consistent with the literature]

## 8. Where the energies are in the output [validated 2026-11-12]
- Ion thresholds: `target.scatci.NN.out`, block `EIGEN-ENERGIES` (last block, first value per file).
- Neutral reference: first value of `EIGEN-ENERGIES` in `scattering.scatci.01.<irrep0>.out`.
- KE grid: the `einc` line of `scattering.rsolve.*.inp` and the RSOLVE summary line.
- Photon energies: column 1 of `photo_total_xsec` (= I_p + KE).
- All other `EIGEN-ENERGIES` of `scattering.scatci.*.out` are R-matrix box states. Above threshold they move with
  the radius (the lowest one moved from several hundred meV to a few meV above threshold between a = 11 and
  15 bohr) and are not continuum energies; the physical continuum exists at every E. Below threshold, genuine
  core-excited bound states appear at radius-independent energies.

## 9. Post-processing chain [validated 2026-11-10/11, `scripts/postprocess.py`, `scripts/ukrphase/`]
1. Parse `fort.140+S` (UNFORMATTED, 8-byte integers; record layout in [conventions_and_outputs.md](conventions_and_outputs.md)).
2. Build `dipoles.h5` (raw ket and Coulomb-phased bra, all labels), `phases.csv` (long form, masks, jump flags, dφ/dE),
   momentum-normalised `dipoles_kspace.h5`, `validation.json` (Gate B) and a manifest with SHA256 of every input/output.
3. Fix final-state signs (Dyson), relative channel signs (DENPROP), localize equivalent holes, rebuild the same
   files for the localized holes.
4. Optional velocity gauge on the same inner region ([velocity_gauge_extension.md](velocity_gauge_extension.md)).
5. Orientation-averaged observables (σ, β, ensemble correlations, effective spectral phase).
6. Data package: HDF5 per gauge (localized holes and channels), explicit partial-wave tables in three conventions,
   a numpy/scipy/h5py loader (`d(k, state, eps)`, `p(...)`, lab-frame rotation, SO(3) quadrature, ensemble
   correlation) and a self-check script (σ vs DIPELM, normalisation, hole-vs-channel invariance, file consistency).
7. Figures from a notebook (cross sections, |d| and arg d along fixed directions, (θ, φ) maps, 3-D MF dipole coloured
   by phase, partial-wave matrix elements, gauge and convergence comparisons).
