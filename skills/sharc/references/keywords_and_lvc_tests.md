# Keywords for SOC dynamics with overlap couplings, and how to test them

Status tags as in bugs_and_patched_binary.md. Abbreviations:
- **MCH:** molecular Coulomb Hamiltonian (spin-free) basis.
- **diag:** the spin–orbit eigenbasis SHARC hops in.
- **NAC:** nonadiabatic coupling vector.
- **EDC:** energy-based decoherence correction.
- **LVC:** linear vibronic coupling test model.

## Recommended set (SOC, overlap couplings, no NAC vectors) [patched binary; LVC-validated; production ensemble 13–16 Nov 2026]
```
surf sharc                # hop between spin-orbit (diagonal) states: ISC and IC on the same footing
coupling overlap          # local diabatization: robust through trivial crossings / conical intersections
nsubsteps 25
stepsize 0.2              # fs; the smoke-test trajectory uses the same step as the ensemble
nogradcorrect             # NOT tdm: see below
grad_all                  # the SO-basis force mixes all MCH gradients (strong SOC mixes states ~0.5 eV apart)
ekincorrect parallel_enac # momentum along the effective NAC (Shu, Zhang, Sun, Truhlar, JCTC 16, 4098 (2020))
reflect_frustrated none
decoherence_scheme edc    # Granucci-Persico (JCP 126, 134114 (2007)), SHARC's standard; tau = hbar/dE (1 + C/Ekin)
decoherence_param 0.1     # Ha
select_directly
```
- **Why EDC with C = 0.1 Eₕ:**
  - a pump-made superposition of states ~0.2 eV apart (E_kin ≈ 0.3 eV) stays coherent ~30 fs;
  - spin–orbit-split product channels (e.g. ground-state I vs spin–orbit-excited I*, 0.94 eV apart) decohere in ~15 fs;
  - without a decoherence correction, surface hopping is overcoherent over 100+ fs, and the amplitudes (which a coherent probe signal uses) drift away from the state the nuclei follow.
- **Literature precedent for this protocol** (MS-CASPT2/ANO-RCC-VDZP, local diabatization, EDC 0.1) in published SHARC photodissociation studies; for the method itself see the SHARC references in
  qc-workflow/references/literature.md (e.g. [H2]).
- **Initial active state:** `state k diag`, drawn from |c_k|² among all SO states (initial_conditions_and_coherent_launch.md).
- **Observable snapshots:** with a 0.2 fs step, every 5th step gives a 1 fs grid (`snapshot_every_steps 5`).

## `gradcorrect tdm` fails in production [validated 13 Nov 2026, SO-XMS-CASPT2, 17 SO states]
- **What happened:** one-step SO-basis force spikes of 27–70 eV/Å (Etot jumps of +0.5 to +77 eV per step) at near-degenerate SO states, in 4/20 trajectories within 5 fs, even with correct phases. The raw MCH gradients were normal (3–7 eV/Å).
- **Why:** `tdm` is the Shu–Truhlar TDH rescaling, which is singular when dE_MCH/dt → 0.
- **The LVC model never shows it.** An LVC test proves only that a combination runs.
- **`gradcorrect ngt`** (~2.8× cost) would not cut the energy-guard stops (energy_guard_and_ensembles.md).

## Segfaults in this build (LVC/SOC test model, 4 S + 3 T) [test-model, 13 Nov 2026]
| Keywords | Result |
|---|---|
| `ekincorrect parallel_pvel` or `parallel_penac` (projected vectors) | **segfault**: the pNACdR arrays are cleared without being allocated when no NACdR is computed (qm.f90:2887) |
| `gradcorrect tdm` + `ekincorrect parallel_vel` | **segfault** |
| `nogradcorrect` + `grad_all` + `parallel_enac`, with no decoherence or with EDC (patched binary) | runs: 25 fs, 3 hops at gaps of 0.02–0.04 eV, Etot window 0.010–0.034 eV, 6 seeds, reruns bit-identical |

## Fast test recipe on the LVC/SOC model [test-model]
1. Copy `tests/INPUT/LVC_overlap` (4 S + 3 T) from the SHARC source tree.
2. Change only the keywords under test, and remove any `phase_correction_algo` line.
3. Source `$SHARC/bin/sharcvars.sh` first. Its `SHARC` points at `…/bin`, unlike a project site.sh.
4. Run the **patched** binary; ~1 s per step.
5. Compare the Etot window (output.lis column 7), count the "Surface Hop" lines, and read `army_ants` and `phase_correction_algo` in `restart.ctrl`.
6. **Against the shipped reference (`tests/RESULTS/LVC_overlap`) compare step 0 and the energy conservation only.** The
   reference was made with `phase_correction_algo zhou2020`; with that line removed (step 2) the trajectory diverges
   from the reference after the first hops, which is not a failure. [reported 18 Dec 2026 by a group site, ETH Euler,
   whose build check uses exactly this pass rule]

## SHARC_LVC production: representation, launch, outputs [validated 2–4 Dec 2026, a 3d-metal complex, 76 SO states, 600 trajectories]
- **Representation:** with weak SOC and exactly uncoupled degenerate manifolds use `surf mch` (diagonal-representation
  hops into empty states, energy_guard_and_ensembles.md "Hop consistency"); keep `coupling overlap`, EDC 0.1.
- **`state k diag` under `surf mch` is read as MCH state k** (the run started 1.3 eV too high). Launch in the MCH state
  of maximum weight in the pump-selected SO state (median weight 0.994 here; record the mixed ones, 24 of 200 < 0.9).
- **A model change reorders the diagonal states:** shifting one state by +0.4 eV moved a 6-fold manifold above the launch
  state, so "diag 40" became a sextet component (launch character 0.997 sextet). Recompute the launch index for every
  variant by maximum overlap with the reference launch vector, and gate the launch character at t = 0.
- **`ekincorrect parallel_enac` → NaN velocities after a hop between M_S components of one spin-free state** (the
  effective NAC is zero; 2 of 300 trajectories, `QM call was not successful` with NaN coordinates). Use `parallel_vel`
  when SOC-only hops between M_S components are possible; loaders must cut a trajectory at its first non-finite record.
- **Step 0 → 1 residual with λ ≠ 0 is physical:** 14–29 meV (κ-only model: 0.000). It scales with the step (28.7 meV at
  0.25 fs, 14.0 at 0.125 fs), as a first-order change does; a scrambled step shows eV and no scaling.
- **Output cadence:** with `output_dat_steps n`, `output.lis` / `output.xyz` hold every step, `output.dat` and the
  data_extractor files every n-th: pair records by time, never by index.
- **Disk per trajectory (76 states):** output.dat ~1.6 MB per record, restart.traj ~58 MB, QM/QM.log ~0.5 MB per step
  (SHARC_LVC prints; safe to truncate between steps). 300 concurrent 50 fs runs peaked near 70 GB and filled a 100 GB
  scratch quota (48 lost): estimate the peak (N_concurrent × per-trajectory) and gzip output.dat / QM.log / restart.traj
  in the job after a successful run.
- **Cost:** SHARC_LVC on one core: ~0.4 core-h per 50 fs at 0.25 fs (76 states, 31 modes); sharc.x itself is the cost.

## Solvated systems and many states: QM/MM, point charges, gradient selection [code reading + tests 20 Nov 2026, hydrated transition-metal anion project; no production run yet]
Embedding choices, binding checks for anions and Δ-corrections: [qc-workflow environment_embedding_and_anions.md](../../qc-workflow/references/environment_embedding_and_anions.md).
- **Interfaces present in SHARC 4.1:** `SHARC_MOLCAS` with `point_charges` (electrostatic embedding in a fixed or moving charge field), `SHARC_QMMM` (subtractive only, link atoms) and `SHARC_OPENMM` for the MM part.
- **Subtractive QM/MM: the QM atoms must carry zero MM charges** in the MM topology (prmtop); otherwise the solute–solvent electrostatics are counted twice (once by the QM density in the charge field, once by MM). Keep their Lennard-Jones and bonded terms. Check one OpenMM energy and force before any SHARC run. [code reading]
- **Finite-difference-test the point-charge gradient once:** analytic vs central differences (±0.002 Å on one coordinate) agreed to ~1 % on a small CASSCF in a few dozen water charges (the residual from a near-degenerate root). Do it for the forces on the point charges too (`grad_pc`) before a moving-charge run. [validated 20 Nov 2026]
- **Many states (30+):** `grad_all` (minutes per state per gradient) becomes unaffordable. Use SHARC's gradient selection (active state + states within an energy window), or a state set reduced by character, after an LVC keyword test (rule 4); measure t_step with a 2-step smoke run before planning. Cheaper forces (RASSCF with PT2 single-point checks along pilot trajectories, or CMS-PDFT) are options with a stated bias. [general guidance]

## LVC/MM: a vibronic model in a moving MM solvent (SHARC_QMMM → SHARC_LVC + SHARC_OPENMM) [validated 5 Dec 2026: gates, smoke runs and a paired ensemble of 100 launched pairs (94 gate-passing in the primary set), hydrated transition-metal anion]
Use it when the solute is an LVC model (bare-ion parameters) and the question is what a moving solvent's field does
to the state dynamics: shifts, couplings between states of opposite parity, symmetry breaking. The solvent enters
electrostatically only (no polarization, no exchange); say so.
- **Template.** In `LVC.template`, after the states line, a `charge` line per multiplicity, then a block
  `Multipolar Density Fit` / number of lines / `mult i j atom q px py pz Qxx Qyy Qzz Qxy Qxz Qyz` (i ≤ j, atom 0-based,
  Q traceless = 3M − tr M). One line per atom for every diabatic pair whose density you have (transition densities
  off the diagonal, state densities + nuclei on it). Fits: Becke-cell charge, dipole and second moment of the model's
  own diabatic densities. Check that Σ_A (q_A R_A + p_A) reproduces the template's transition dipoles.
- **Calibrate the diagonal, keep the couplings.** Frozen gas-phase densities overestimate the solvent shift of
  charge-transfer states (+0.3 eV frozen vs +0.01 eV from a full liquid PT2 on the same snapshots). Scale the diagonal
  differences to the ground state, fit_kk = fit_GS + s (fit_kk − fit_GS), with s from that comparison (0.16 here). The
  couplings stay unscaled, which is an assumption to state.
- **Conventions and bugs (bugs_and_patched_binary.md, P1–P6):** dipoles × −1 in the template (P1); the overlay with
  the rotation fix (P2), otherwise errors appear as soon as the solute turns (it does in water: 0.2–2.4° in 50 fs);
  the OpenMM fix (P4), otherwise every trajectory dies at its first hop; patch 0004 + `nowrite_restart_files` (P5);
  patch 0005 (P6), otherwise spin-orbit hops between states without a coupling vector end in NaN.
  **Build the solvent in the LVC reference frame** (Kabsch-align the droplet onto the template's reference geometry):
  the rotation then starts at ~0 and stays small, and the analysis can report its maximum.
- **MM side.** QM atoms with zero MM charge (above), Lennard-Jones kept; set the solute–solute LJ type pairs to zero
  (no bonded MM terms for the solute), so MML − MMS is exact. MMS = the solute alone. sharc.x input: all atoms in
  geom/veloc, `atommask` = solute (decoherence and the kinetic-energy adjustment act on the solute, as in gas phase).
- **Droplet size: check the coupling, not only the shift.** Diagonal shifts converged by 6–8 Å from the metal, but the
  coupling between the bright state and a dark state of opposite parity did not converge with the radius (6–20 Å:
  maxima 99–337 meV with no trend), because a cut droplet has a spurious dipolar field. A 20 Å droplet (3270 atoms)
  costs ~5 min and 11 GB of restart file per step (sharc.x ∝ nstates² × natom). **Two layers:** waters with O within
  8 Å of the metal move (~70 waters, ~220 atoms); the rest of the 20 Å droplet is a frozen point-charge shell seen
  only by the QM child (`qmmm-static-point-charges.patch`). The frozen shell exerts no force on the inner waters,
  acceptable for ~50 fs.
- **Equilibrate with the Hamiltonian you run.** Equilibrating the droplet with the solute as ground-state point
  charges, then switching on the full fits (atomic dipoles and quadrupoles) at t = 0, left the inner shell
  under-coordinated: 1.7 H-bonds per N against 3.3–3.7 in the classical MD. It reorganized from t = 0 (H···N
  1.98 → 1.66 Å; bright/dark coupling 0.18 → 0.88 eV in 26 fs). Equilibrate with the ground-state fits as an
  external field on the solvent (OpenMM `CustomExternalForce`, solute fixed, its MM charges 0). That gave 3.0–3.5
  H-bonds per N, H···N 1.82–1.92 Å, and an equilibrium bright/dark coupling of 216 ± 81 meV.
  Check the external-field energy against the multipole energy of the analysis code (3e-12 Eh).
- **Gates** (all passed):

  | # | Gate | Result |
  |---|---|---|
  | 1 | single point: SHARC_QMMM eigenvalues vs an independent reconstruction (LVC H(Q) + fits contracted with the charges in the physical convention + OpenMM energies); this fixes the dipole sign, units, the quadrupole convention and the subtraction together | 0.03 meV at t = 0; 0.007 meV at a 2.4° frame with the rotation fix |
  | 2 | negative control: drop the frozen shell | 316 meV change → the shell enters |
  | 3 | central finite-difference gradient on a solute atom and a water atom, at t = 0 and at a rotated frame | ≤ 1.7e-3 relative |
  | 4 | 2-step run: time per step and restart size | 2.5 s per step without restart.traj |
  | 5 | one trajectory through a hop; in the ensemble, `grep -l NaN */output.lis` and count hops across (multiplicity, M_S) blocks | P4 and P6 found here |
  | 6 | analysis: rebuild H_LVC + V(X) per record and compare the MCH gaps with SHARC's (the diagonal also carries E_MM) | < 1e-6 Eh along the trajectory; this is how P2 was found |
  | 7 | ground-state control: the same droplets run on the ground state | the solvent coupling stays in its equilibrium spread |

- **Energy:** flexible TIP3P at 0.25 fs makes the total energy fluctuate by ~±10 meV (O–H vibrations). Judge the solute
  and the solvent separately.
- **Cost:** 7-12 min per 50 fs on one core (76 states, ~220 dynamic atoms + 3000 frozen charges); measured 23.5
  core-h for an ensemble of 100 launched pairs (94 in the primary set; a pair = one 50 fs LVC/MM trajectory in the solvent
  started from the initial condition of an existing gas-phase trajectory, which is not rerun) including the per-pair droplets (2-4 min each) and 10 ground-state controls, one
  Slurm task per pair (droplet -> topology -> set-up -> single-point gate -> dynamics) [validated 5 Dec 2026].
- **Smoke runs are not a result.** In 3 paired smoke runs a solvent effect came out four times larger than in the
  paired ensemble (94 gate-passing pairs of 100 launched). Report paired differences with bootstrap intervals over pairs, keep failed-gate runs out of the
  primary set, and show the exclusion's effect in a labelled sensitivity run.

## Cost of a production step [validated 12–13 Nov 2026]
- **SO-XMS-CASPT2 (small valence active space) with 5 S + 4 T on a small molecule (ANO-RCC-VDZP):** a step is 9 analytic gradients of ~100 s each plus a ~90 s single point.
- **Layout:** SHARC_MOLCAS with `ncpu 9`, 4 threads each, on 36 cores gives ≈ 3.3 min per step.
- **Throughput under a group core cap:** ~3 fs per wall hour per trajectory, ~12 core-h per simulated fs. 50 trajectories × 150 fs ≈ 90k core-h. Plan the queue around this (../../hpc-s3df/references/core_cap_and_guard.md).
