# Worked project: C 1s photoionization dipoles of a saturated hydrocarbon (Nov 2026)

Decisions, failures and fixes only; the scientific results of this project are unpublished and are not reproduced
here. Paths are relative to the project root `<project>/` (project files, not shipped; the generic tools are in `../scripts/`).

## 1. Task
- One soft-X-ray photon ionizes a C 1s electron of a closed-shell saturated hydrocarbon with several
  symmetry-equivalent carbons, at a fixed user-supplied geometry; photoelectron KE 0–20 eV.
- Wanted: complex molecular-frame dipoles and their energy- and direction-dependent phase ("dipole phase"), per final
  core-hole state, in a form usable by (a) a velocity-gauge SFA-type code, (b) a TDSE in a discrete state basis, and
  (c) as orientation-averaged curves for comparison with gas-phase data.
- Execution: Claude Code on S3DF, from a written specification with gates A–E
  ([validation_and_pitfalls.md](validation_and_pitfalls.md) §1).

## 2. Decisions and why
| item | decision | reason |
|---|---|---|
| code | UKRmol+ 3.3 (R-matrix); ePolyScat only as an independent benchmark | open source, complex pw dipoles accessible, channel coupling |
| geometry | kept as supplied (no optimisation), rotated (symmetry axis = z, COM at origin), exactly symmetrised (≲ 0.01 Å) | GBTOlib needs exact D2h-subgroup symmetry and the continuum centred at the origin |
| point group | the largest D2h subgroup the geometry has (here C2) | fewer configurations per irrep; equivalent carbons pair up |
| target | RHF/cc-pVDZ (spherical) in PySCF, all virtuals | compact basis fits the sphere; diffuse bases collapsed in the N₂ tests |
| ion states | one frozen-orbital (Koopmans) doublet per C 1s MO, all channels coupled | standard static-exchange core model, same level as ePolyScat |
| N+1 space | hole × continuum + hole × every virtual (L²) + neutral HF configuration | L² terms essential in the CH₄ benchmark |
| radius | middle of the plateau of a radius scan (13 bohr for this size) | containment of all virtuals < 1e-7 there; smaller radius gave artificial resonances |
| continuum | `swmol3.continuum.q1.r13.L6` (l ≤ 6), `del_thrs = 1e-7` | Coulomb-fitted for a +1 ion at this radius; l ≤ 7 changed little |
| energy grid | 0.002–1 eV in 2 meV, 1.01–20 eV in 10 meV (two RSOLVE subranges) | Coulomb phase near threshold; outer region rerun on the same inner region |
| initial state | HF determinant (final version) | needed for a consistent velocity gauge; the UKRmol+ default kept as a variant |
| gauge | length (native) + velocity (extension); velocity recommended | velocity form agreed best with the benchmark; phases gauge-robust |
| final states | holes localized on each carbon from the coupled delocalized channels | equivalent atoms (Marante et al. 2020) |
| sign convention | Dyson orbital = +√2 × hole orbital for every final state | gives a defined "absolute" phase |
| ensemble | probabilities averaged; effective spectral phase from ensemble correlations, with its coherence | no averaged complex dipole exists |

## 3. What went wrong, in order, and the fix
1. **Integrals OOM** with 8 MPI ranks on one node (killed after ~18 min) and with 16 ranks in benchmark jobs.
   → 2 ranks × 16 threads, 128 GB; ~46 min. [2026-11-10]
2. **Retry aborted at once** (rc 1): stale `moints` from the killed attempt. → the stage deletes stale files. [2026-11-10]
3. **Benchmark job started before its run directories existed** (FileNotFoundError on `model.json`). → generate run
   directories with a script and dry-run them before submitting. [2026-11-10]
4. **N₂ with large/diffuse target bases and all virtuals collapsed** (N+1 states up to tenths of a hartree below
   E_HF). → the collapse guard stops such runs; compact bases or occupied-only targets. [2026-11-10]
5. **CH₄ without target virtuals** far from ePolyScat. → L² hole × virtual terms always included. [2026-11-10]
6. **Serial ctest failures** in the verification job: test stages share directories. → run modes separately, no `-j`.
   [2026-11-10]
7. **First production version** used the UKRmol+ default initial state, length gauge only and raw CI signs; phases
   were "relative to 10 eV". A collaborator asked "relative to what?". → Dyson sign convention (absolute phase), HF
   initial state, velocity gauge; superseded figures kept in a labelled folder. [2026-11-11]
8. **A convergence variant "failed" with good data:** the gfortran IEEE note landed inside an `EIGEN-ENERGIES`
   block. → `GFORTRAN_UNBUFFERED_PRECONNECTED=y`, robust parser, rerun of that variant. [2026-11-11]
9. **Radius scan needed new continuum sets:** no recipe in the distribution reproduced the library sets except the one
   found by trial (rlim = a + 2, …). → validated recipe, sets for a = 11–16 and l = 7, 8, cost predicted before
   submitting. [2026-11-11]
10. **Audit of the ensemble phase** found aliasing below ~0.04 eV (Coulomb phase > π per step) and a spurious delay
    spike. → analytic Coulomb increments; v2 files next to the originals. [2026-11-12]

## 4. Questions users asked, and the answers that held
- *"Do we have the complex MF matrix elements?"* Yes: per final state, partial wave, component and energy; DIPELM on the
  raw files reproduces the reconstructed MF amplitudes to ~1e-14.
- *"Relative phase — relative to what?"* Fix each final state's sign physically (Dyson orbital), plot the absolute
  phase, and reference only the ensemble phase (defined up to a constant).
- *"Does the molecule fit; are there artificial resonances?"* Containment table + radius scan with refitted continua.
- *"Is there a velocity gauge?"* Not in UKRmol+ 3.3; added as an extension and validated.
- *"Are the continuum states plane waves?"* No: exact static-exchange scattering states, Coulomb waves outside the
  sphere; the structure is in d[k], while E[k] = I_p + k²/2 holds exactly.
- *"Should E include an effective potential v_eff?"* No; that would count the potential twice. Box eigenvalues are not
  continuum energies.
- *"Is k the canonical momentum in velocity gauge?"* Yes; kinetic = k + A(t) during the pulse.
- *"Near-molecule effects of the laser?"* Included in ground → continuum dipoles; continuum–continuum couplings between
  structured states are not, and need RMT.
Details: [using_dipoles_in_tdse_sfa.md](using_dipoles_in_tdse_sfa.md).

## 5. Deliverables that worked (reuse the structure)
- `METHODS.md` (email-length summary + step-by-step parameters), an explainer of conventions/convergence/gauge, a
  one-page note for users of the dipoles, an audit note answering reviewer questions, a LaTeX write-up of the physics.
- Data package: HDF5 per gauge (localized holes and channels; explicit pw tables in real, complex and ePolyScat
  conventions), numpy/scipy/h5py loader, a self-check script (pattern, not shipped), an executed plotting notebook.
- TDSE export: energies + complex dipoles on a k grid in the user's text format and HDF5, a full-triangle demo, an
  export script to regenerate any grid in seconds, tutorial and explanation notebooks, copies of the native outputs that
  hold the energies.
- A `HOW_TO_SUBMIT.md` with "nothing to launch / already done — do not resubmit" tables and job ids.

## 6. Cost (one node, milano) [operational]
Integrals ~46 min (2 × 16) and ~17 GB `fort.16`; the rest of the chain ~7 min. Measured integral times of the
radius-scan variants: ~34 min (a = 11, 12) to ~1.7 h (a = 16); l ≤ 7 at a = 13: ~2.3 h (the l ≤ 8 variant was
prepared but not run). Velocity-gauge variant ~10 min on the existing inner region.
