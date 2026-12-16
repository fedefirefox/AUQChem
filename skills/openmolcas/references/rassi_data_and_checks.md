# RASSI: partitions, data on disk, ordering and phases, validation checks, cost

Status tags as in build_and_run.md. RASSI (RAS state interaction) computes overlaps, transition dipoles and densities, and SOC between wavefunctions stored in JobIph files. There is one JobIph per RASSCF/CASSCF run, or a JobMix after XMS-CASPT2.

## The partition rule [validated, checked in the source code 11 Nov 2026]
- **RASSI aborts unless every JobIph has the same:**
  - inactive count (NISH + NFRO) and NASH;
  - RAS1/RAS2/RAS3 sizes;
  - maximum RAS1 holes and maximum RAS3 electrons.

  The check is in `src/rassi/rdjob.F90`.
- **Consequence 1 (one edge along a trajectory):** XMS-CASPT2 JobMix files cannot go into RASSI together with 1s-hole states. Bridge them with CI-only runs in both partitions plus ⟨CAS′|MIX⟩ overlaps (../../xray-spectroscopy/references/kedge_along_trajectories.md).
- **Consequence 2 (several edges at a fixed geometry):** put every needed 1s in RAS1 for *all* JobIphs, valence included (core_hole_states.md).
- **Consequence 3: the valence runs carry the core RAS1 with the same hole count** [validated 23 Nov 2026, a hydrated transition-metal anion project, L-edge in C1].
  - A valence run with RAS1 held full (`nActEl n 0 0`, to keep the CI small) is refused against `n 1 0` core runs (`Error(3)`, "inconsistent RAS holes").
  - It also segfaults in v26.06 (convergence_remedies.md #16).
  - No keyword keeps only the 0-hole configurations: `HEXS` keeps only holes, and `DEXS` removes both.
  - So the valence CI runs in the full `n 1 0` space; its lowest roots are pure valence, because the hole configurations lie hundreds of eV higher.
  - **A symmetry trick does not survive lower symmetry.** In D2h, the gerade valence blocks exclude the (ungerade) 1-hole configurations by parity: ~7k CSFs per block. In C1 they all enter: 28k → 175k CSFs for 2p³ + 10 orbitals.
  - **Test a new partition through the whole chain** (CI → RASSI → observable) on a tiny molecule first, in seconds. That would have caught both failures; instead four production runs crashed.
- **Different orbitals are fine.** Each manifold can keep its own state-averaged orbitals (core-hole relaxation of ~10–15 eV for second-row 1s holes).
  - RASSI handles the non-orthogonal sets by a biorthonormal transformation.
  - It then diagonalises the Hamiltonian in their span (Löwdin-orthonormalised).

## Keywords used
- **`NROF`:** number of files and roots per file, e.g. `NROF 3 10 12 12`.
- **`MEES`:** prints the matrix elements.
- **`DIPR 1e-14`:** prints every dipole.
- **`EJOB`:** puts the CASPT2 energies (JobMix) on the diagonal; also usable for CI-only JobIphs on common orbitals (see the `EJOB` cost notes below).
- **`SPINORBIT`:** SOC between all input states.
  - **`SFS_AMFIINT` in `rassi.h5` is all zeros unless `AMFI` is in &GATEWAY (or &SEWARD) *and* `SPINORBIT` is in RASSI.** A
    phase or character tool that reads the AMFI integrals then sees no edges. Assert a nonzero norm after the run.
    [validated 2 Dec 2026, a 3d-metal complex]
- **`STOVERLAPS`:** wavefunction overlaps only. SHARC_MOLCAS uses it between the previous and current step's JobIph, in the current-geometry AO basis.
- **`TRD1`:** writes the transition densities.

## What is in the files [validated]
- **`SFS_TRANSITION_DENSITIES`** (nstate × nstate × nbas²), filled by `TRD1`.
  - Only the upper triangle i ≤ j is stored, with D_ji = D_ijᵀ.
  - Pairs of different multiplicity are zero.
  - **Without TRD1 the dataset exists but is all zeros.**
  - Cost: ~30 s and ~14 MB for 9 states; ~70 MB and ~10 min for 25 states; 230+ MB for 34 states.
- **`rassi.h5` datasets:**
  - `AO_OVERLAP_MATRIX` (flat nbas²);
  - `BASIS_FUNCTION_IDS` (center 1-based, shell, l, m);
  - `CENTER_COORDINATES` (bohr), `CENTER_CHARGES`;
  - `SFS_ENERGIES`, `SFS_EDIPMOM` (3, n, n);
  - `SOS_COEFFICIENTS_REAL/IMAG`, `HSO_MATRIX_*`.
- **Spin–orbit dipoles in the shared v26.06 build: build them yourself** [validated 20 Nov 2026, a hydrated transition-metal anion project].
  - `SOS_EDIPMOM` is all zeros. A script that read `SOS_EDIPMOM` would produce a silently empty SO spectrum.
  - **`SOS_COEFFICIENTS` holds U^H**, the conjugate transpose of the SO eigenvector matrix U [validated 23 Nov 2026, regression on a 344-SF/976-SO production file, eigen-residual 3.8·10⁻¹⁴]. One production tool read it as Uᵀ: that gives the right |µ| and f (the SF dipoles are real), but conjugated phases and an eigen-residual of 8·10⁻⁵ instead of 4·10⁻¹⁴. Coherent sums with complex SO amplitudes need U^H. **Detect the convention, don't assume it:** `lib/auqlib/molcas_h5.py` (`read_rassi`) picks U, Uᵀ, U* or U^H by the H_SO residual and lists what it found in `r["quirks"]`.
  - Rule: µ_SO = Uᴴ µ_SF U, with µ_SF from `SFS_EDIPMOM` expanded over the M_S components (spin-diagonal, zero between different multiplicities) and U the SO eigenvectors in the detected orientation (`molcas_h5.so_dipoles`).
  - Gate: recomputed SO oscillator strengths vs the RASSI-printed SO f (agreed to ~4·10⁻⁹ relative; `molcas_h5.validate(r, log)`, `scripts/optical_spectrum.py --log`). **Compare the printed SO pairs in RASSI's file order:** re-sorting by energy permutes Kramers/M_S partners of degenerate levels and looks like a 1600× error [validated 23 Nov 2026].
    - **The same trap came back in a project-local copy of the check** [validated 27 Nov 2026, same project]. `np.argsort(E_so)` uses an unstable quicksort. It passed on one file (113 printed pairs) by luck and failed on the next (122 pairs, max deviation 897×, every exactly degenerate Kramers pair swapped). With `kind="stable"` (identity on the already sorted file) both files agree to 4·10⁻⁹. Call `auqlib.molcas_h5.validate`, which uses file order, instead of keeping a local copy; a local copy does not get the library's fixes. Check this again after any OpenMolcas update; a later build may fill `SOS_EDIPMOM` or change the orientation.
- **The full basis is in every RASSCF/RASSI `.h5`** (`PRIMITIVE_IDS`, `PRIMITIVES`). That is enough to evaluate orbitals on grids without another package (../../xray-spectroscopy/references/wavefunction_elf_charges.md).
  - **Molcas renormalises contracted basis functions:** a grid evaluator must do the same, or its AO-overlap self-check stalls at 1e-6 to 1e-8 instead of ~1e-15 [validated 23 Nov 2026: `lib/auqlib/gto.py` reproduced the AO overlap of two production C1 files to 1.1e-15 / 3.9e-15; the earlier evaluator without renormalisation gave 1.1e-6 / 1.7e-8].
- **`rasscf.h5` datasets:**
  - `MO_VECTORS` (flat; row = MO);
  - `MO_TYPEINDICES` (b'I', b'1', b'2', b'3', b'S');
  - `DENSITY_MATRIX` (nroots, nact, nact);
  - `CI_VECTORS`, `ROOT_ENERGIES`.
  - Only the last RASSCF of an input survives in `$Project.rasscf.h5`.
- **AO density of root k (spin-summed):** P = 2 Σ_inactive c cᵀ + C_actᵀ D_k C_act. Check it with tr(PS) = number of electrons.
- **The `SFS_EDIPMOM` diagonal is the TOTAL dipole** (electronic + nuclear), equal to the RASSCF printed dipole. It is origin-independent for a neutral molecule. The off-diagonal elements are transition dipoles between orthonormal RASSI eigenstates.
- **Dipole from the densities:** −Tr(TRD × AO_MLTPL) reproduces `SFS_EDIPMOM`. For TRD1 in C1: nbas² per pair, sign −1, not transposed.

## Ordering and phases [validated against a pilot run, 11 Nov 2026]
- **Spin components.** SHARC orders them (multiplicity, M_S ascending, state); MOLCAS/RASSI orders them (JobIph, state, M_S descending).
  - SHARC_MOLCAS maps one to the other by a pure permutation with no phase factors (`sharc_perm`). Verified to 5·10⁻⁸ Eₕ.
- **Phases are arbitrary per state.** Every RASSI/XMS run may return any state with either sign; only relative signs within one consistent set matter.
  - With `coupling overlap`, SHARC's `output.dat` keeps the raw QM phases; the overlap diagonal can keep −1 entries.
  - So never assume a sign convention between runs. Recover it from dipole/SOC sign edges (../../sharc/references/step0_step1_checks.md).
- **XMS-CASPT2 sign flips between runs on the same JobIph:** at SHARC's step 0, 5 of 9 XMS states came back with the opposite sign compared with the single point, while the energies agreed to 3·10⁻⁷ eV.
- **Signed dipole plots:** the overall sign per pair is a RASSI eigenvector phase. Only the relative x/y/z signs within one pair are physical; say so on the plot.
- **RASSI eigenstates = input roots** (diagonal +1, off-diagonal < 10⁻⁴) means the phases are consistent between RASSI and CASPT2.

## Validation checks for any dipole matrix [validated 15–16 Nov 2026]
| Check | How | Achieved (9-state test / 34-state production) |
|---|---|---|
| Hermiticity | max \|μ_ij − μ_ji\| | 4·10⁻¹⁶ / 1.3·10⁻¹⁵ a.u. |
| Printed vs recomputed f | f = (2/3) ΔE \|μ\|² vs the RASSI print | 3·10⁻⁹ / 4·10⁻⁹ relative |
| Eigenvector orthonormality | CᵀSC − 1 | 3·10⁻¹⁵ / 1.7·10⁻¹⁴ |
| Independent contraction | −Tr(TRD × AO dipole integrals) vs SFS_EDIPMOM | 8·10⁻¹⁵ / 4·10⁻¹⁴ a.u. |
| Origin test | same JobIphs, molecule translated by (3, −2, 5) Å; off-diagonal dipoles must not change | 2.4·10⁻¹¹ / 3·10⁻¹² a.u. |
| Manifold purity | weight of each RASSI eigenstate in its input manifold | > 0.999999 / > 0.999998 |
| Core occupations | n(1s) = 1.000 at the hole site and 2.000 elsewhere, for every selected root | exact |
| NaN | none | – |

- **Consistency across a variant:** every JobIph must have the same geometry (check the SHA256 of each `geom.xyz`), frame, basis, partition and frozen/inactive definition. The PT2 runs must read the same, unchanged JobIph files as the RASSI.
- **Why the origin test matters:** residual overlap contamination between non-orthogonal manifolds would appear as S_ij·R, ~58·S_ij a.u. for that shift. 10⁻¹¹ shows there is none. It is cheap: run it on a 4+4+4 subset.
- **Gauge test** (free, from the logs): f_velocity/f_length from the RASSI-printed VELOCITY and MLTPL 1 matrices.
  - In a double-ζ basis, ratios of 0.8–1.0 were typical, i.e. a 10–20 % honest uncertainty of MCSCF f values.
  - A ratio far from 1 for a dark state means its dipole is only "≈ 0".
- **XMS mixing** (free, from the CASPT2 log): the "In terms of the input states" matrix gives the PT2 mixing, and from it the PT2-mixed dipoles.
  - Near-degenerate core states can be mixed by tens of percent, which changes their ground→core dipoles by up to ~2×. Well-separated ones mix by a few %.
  - **XMS also reorders near-degenerate roots** (XMS state 3 = RASSCF root 4 in one irrep). Characters of a model built
    on XMS / JobMix states (energies, SOC, dipoles) must be taken from the XMS states through these weights, never from
    the RASSCF root of the same number: a dark π-LMCT and a ligand-field triplet had been swapped in the docs that way.
    [validated 2 Dec 2026, a 3d-metal complex]
- **Cross-edge dipoles are computed, not assumed:** 1s orbitals on atoms ~5–6 Å apart give core↔core dipoles of ~10⁻⁵ a.u. These are real, not imposed, zeros.

## Cost [validated]
- **Pairs with different orbital sets:** ~35–50 s per state pair for ~96k CSFs (348k determinants), dominated by the transition density matrices.
- **Totals:** 9 states ~35 min; 34 states ~9 h (595 pairs, then ~1 h writing the TRD/spin/WE densities). Run tests on subsets.
- **What the cost depends on:** it is **basis-independent** (a 12-state subset took ~3550 s with cc-pVDZ and ~3650 s with ANO-RCC-VTZP). It scales with the active space (RAS3 12 → 16 doubled it) and with the number of pairs.
- **Per-snapshot RASSIs along trajectories (K-edge pipeline):** ~1 min (CAS′ stage) + ~3 min (valence + core stage) on 8 cores.
- **`EJOB` instead of a computed Hamiltonian in the valence + core stage** [validated 21–22 Nov 2026, a thio-nucleobase project]: RASSI skips the two-electron transition densities. On the same layout (35 spin-free states, one core site) it took 2.5 min instead of 89 min, and the oscillator strengths agreed with the computed-H run to 0.1 %. What is lost is only the small valence–core mixing across a gap of many Eₕ. Use it whenever the input roots are already eigenstates of their CI problems.
  - **At C1 scale it decides feasibility** [validated 23–25 Nov 2026, a hydrated transition-metal anion project; L-edge, 175k CSFs]. A 17-state test took 56 s with `EJOB` and more than 18 min without it (stopped). The 344-state production RASSI-SO took ~2.6 h with `EJOB`, against an extrapolated several days without.
  - A 1s-hole model run both ways gave SO energies within 0.03 meV and dipoles within ~1 %.
  - Point charges still enter through GATEWAY (dipoles, AMFI); the CI energies already contain them.
  - **RASSI is mostly serial:** ~3.8 of 16 allocated cores were busy. D2h reference with `EJOB`: 344 states in 11 min, 560 in 33 min.
  - **Every purpose-built RASSI needs the same review** [validated 2 Dec 2026, a 3d-metal complex]: a dipole RASSI over 32
    same-orbital CI roots (470k CSFs) written without `EJOB` built the two-electron TDMs of all 528 pairs (~14 h on one
    core projected); with `EJOB` 590 s. All the project's other chains had it. Grep new RASSI inputs for `EJOB` before
    submission whenever the roots share orbitals.
- **`SUBSets` only shortens the print loops** [validated 21 Nov 2026, same project]: `SFS_EDIPMOM` stays complete (all pairs, valence–valence included) and the SO Hamiltonian is bit-identical. It saves log size, not compute; there is no need for an extra valence-only RASSI.
- **Full RASSI-SO over many core states is the expensive probe.** Time one real snapshot (spin-free and SO) before launching an array: [xray-spectroscopy](../../xray-spectroscopy/SKILL.md) (cost test, spin-free + atomic 2p SO model).

## Failure seen
- RASSI "orbital spaces too dissimilar" in a SHARC step overlap: deterministic, an active orbital left the active space. One entry with cause and prevention: convergence_remedies.md, last section. [validated Nov 2026]
