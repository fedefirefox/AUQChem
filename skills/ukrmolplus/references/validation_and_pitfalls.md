# Validation, convergence and pitfalls for UKRmol+ photoionization

Paths in tags: `scripts/...` = the code bundled with this skill ([scripts_ukrmolplus.md](scripts_ukrmolplus.md)); other paths (`slurm/`, `docs/`, `work/`, `benchmark/`) are evidence files of the original project, relative to its root, and are not shipped (pattern, not shipped). Dates are when the lesson was validated.

## 1. Gates (from the project specification, all applied)
- **Gate A — installation:** documented compiler/modules, reproducible build, bundled tests pass on a compute node,
  official photoionization example runs.
- **Gate B — scientific output:** complex amplitudes genuinely extracted; channel and partial-wave labels verified
  against source/docs; energy units and thresholds checked; σ rebuilt from the amplitudes agrees with the same-code
  reference (DIPELM) to a declared tolerance.
- **Gate C — phase correctness:** stable relative phases under convergence variations, documented asymptotic
  conventions, amplitude-zero masking, refined-grid consistency, comparison with a published phase/delay reference
  where one exists. A cross-section-only benchmark does not pass this gate.
- **Gate D — end-to-end:** geometry + explicit electronic/channel settings → HDF5/CSV/plots/provenance through one
  documented command; a small test another user can rerun.
- **Gate E — production:** benchmark CPU-hours and memory, then get approval before full grids or broad sweeps.
- Never infer a phase from σ or β; a partial result is marked `INCOMPLETE` with the blocking stage.

## 2. Automatic checks in every run [validated 2026-11-10]
| check | criterion | where |
|---|---|---|
| target orbitals per irrep in the integrals log | equal to the request | stage `integrals` |
| ion energies | E_HF − ε_hole within ~1e-8 Ha (Koopmans) | after DENPROP |
| N+1 spectrum | no eigenvalue below E_HF (0.02 Ha tolerance in the initial-state irrep, 1e-3 elsewhere) | after SCATCI |
| σ from own amplitudes vs DIPELM `photo_xsec` | < 1e-3 relative (achieved ~5e-5, the DIPELM print precision) | `scripts/validate_against_dipelm.py`, `scripts/postprocess.py` |
| own MF amplitude vs DIPELM `photo_MFDip_*` | < 1e-8 relative (achieved ~1e-14; phase ~1e-13 rad) | `scripts/validate_against_dipelm.py`, `scripts/postprocess.py` |
| compute node vs interactive node, same inputs | pw dipoles ~2e-8 relative | verification job |
| localized holes | weight on own atom ≈ 1; symmetry partners exact images (~1e-15) | localization |
| channel signs | DENPROP signed transition dipoles vs PySCF (~1e-12); consistent with Dyson signs | localization |
| package self-check | σ, normalisation, hole vs channel invariance, file consistency | `check_dipole.py` (data-package checker; pattern, not shipped) |

## 3. Convergence protocol (Gate C) [validated 2026-11-10/11]
Change **one** parameter at a time against production; compare σ, β, MF dipole phases (median and 95th percentile
over directions, holes, components) and orientation-averaged phases, in both gauges.
1. **R-matrix radius scan** (here a = 11–16 bohr) with the continuum **refitted for each radius**, plus a control at
   the production radius with a regenerated set (must reproduce production; it did to < 0.05 % in σ and < 1e-3 rad).
2. **Continuum l_max + 1** (and + 2 if affordable; ~2–5× the integral cost).
3. **Deletion threshold** 1e-7 → 1e-6.
4. **Virtual space** reduced (e.g. virtuals below 2 Ha only).
5. **Other continuum family** (q0 library set at the same radius).
6. **Energy step doubled** for all accumulated phases.
7. **Gauge** (velocity vs length, same model).

Lessons from the scan:
- The smallest radius, at which a few dozen virtual orbitals had > 1e-5 of their norm outside the sphere, produced
  **sharp artificial resonances**. The plateau of intermediate radii agreed; the largest radius was smooth but drifted
  slowly in phase, consistent with the Gaussian continuum fit reaching its limit (growing linear dependence).
  Choose the production radius in the middle of the plateau.
- Narrow structures near the top of the 0–20 eV window survived radius changes but changed with l_max and with the
  virtual space, and vanished when high virtuals were removed: **basis pseudo-resonances** of the L² space and the
  partial-wave truncation, not physics. The quoted trusted range therefore ends below them.
- **Pseudo-resonance test that worked:** subtract a smooth fit of σ(E) from each run, then correlate the residuals with
  production's in a window. High correlation across radii but none across l_max/virtual-space variants identifies a
  basis artefact; in the converged window the residuals themselves were tiny.
- A coarse convergence first pass (one array job, 5 variants, ~1 h each) was enough to decide which parameters needed
  a full scan.

### 3.1 Containment of the target orbitals [validated 2026-11-11, project `containment.py` (pattern, not shipped; `scripts/lindep_check.py` and `scripts/ukrphase/orbitals.py` report the leakage)]
Fraction of each orbital's norm outside r = a on a fine molecular grid (PySCF Becke grid, unpruned; see
[pyscf](../../pyscf/SKILL.md)). Accept occupied ≪ 1e-6 and every virtual < 1e-5; drop or reorder leaking virtuals
(contained Molden file). The molecule's extent (outermost nucleus) plus ~8 bohr was needed for a cc-pVDZ basis.

### 3.2 Continuum refit recipe for a new radius [validated 2026-11-11, `work/continuum_basis/README.md`]
- **NUMCBAS** (`bas/numcbas.f`): numerical eigenfunctions of −d²/dr² + l(l+1)/r² − 2q/r on [0, rlim] with zero
  derivative at rlim, eigenvalues < `ecmax` (Ry), including box-bound hydrogenic states for q = 1 (they produce the
  tight s/p exponents).
- **GTOBAS** (`bas/gtobas.f`): Powell minimisation in log α of the Nestmann–Peyerimhoff functional over all NUMCBAS
  functions; `iguess = 2` starts from α_i = β γ^i (defaults 0.016, 1.39). Limits: noexp ≤ 20, mesh ≤ 1000 points;
  noexp ≫ nfun is ill-posed (exponents collapse or "STOP no convergence in svdcmp").
- **Recipe that reproduces the library set `q1.r13.L6`** (max relative exponent deviation 7e-5): rlim = a + 2,
  q = 1, ecmax = 5 Ry (l ≤ 3) / 3 Ry (l ≥ 4), noexp = nfun(a, l) + (2, 2, 1, 1, 0, 0, 0), `iguess = 2`. The same rule at
  other radii keeps the same energy window; the number of exponents grows with a. l = 7, 8 blocks: rlim 15, ecmax 3 Ry,
  noexp = nfun = 5 (a smooth continuation of l = 6). Other (rlim, ecmax) combinations missed the library set by
  10–400 %.
- Quality checks: relative residual of the regular Coulomb function F_l (q = 1) on [0, a] over the energy window
  (~1e-2–4e-2 for all sets), minimum eigenvalue of the normalised radial overlap (falls steeply with a), predicted
  deletions.
- **Predict deletions and conditioning before running integrals** (`scripts/lindep_check.py`, PySCF ghost atom carrying
  the continuum GTOs at the origin; Schmidt against target MOs, then symmetric orthogonalisation). The model
  reproduced GBTOlib's deletions exactly for four existing runs. Kept eigenvalues only slightly above `del_thrs` mean an
  ill-conditioned continuum and spurious N+1 states.

## 4. External benchmarks [validated 2026-11-10; literature in `docs/benchmark_literature.md`]
- **CH₄ C 1s (1a₁)⁻¹ vs ePolyScat test34** (distributed with ePolyScat; HF/aug-cc-pVTZ, frozen-core HF, IP 290.84 eV,
  R(C–H) = 1.0890 Å; reference at KE 4.35 eV: σ_L = 0.9693 Mb, σ_V = 1.0318 Mb, β_L = 1.6031, β_V = 1.6014). Same model
  as the production recipe, single carbon, fits D2. Lessons: target-virtual L² terms are **essential** (without them σ
  and β were far off); the production-like compact basis (cc-pVDZ, a = 13, all virtuals) behaved well; cc-pVDZ →
  cc-pVTZ changed σ negligibly; velocity gauge agreed best. [literature for the reference numbers: López-Domínguez &
  Lucchese, PRA 93, 033421 (2016); ePolyScat test34]
- **N₂ (3σg)⁻¹ vs an ePolyScat reference run** (valence, shape resonance): established the phase-convention mapping
  ([conventions_and_outputs.md](conventions_and_outputs.md) §3). cc-pVQZ and aug-cc-pVQZ targets with all virtuals
  collapsed (N+1 states below E_HF, stopped by the guard); pure static exchange with aug-cc-pVQZ occupied orbitals
  only was stable but missed the shape resonance (virtuals are needed for it); a compact cc-pVDZ target was close to
  ePolyScat. The collapsed run is kept as a warning example.
- Phase/delay references for later: CO C 1s MF Wigner delays (Rist et al., Nat. Commun. 12, 6657 (2021), data on
  Zenodo 10.5281/zenodo.5569678); C₂H₄ C 1s ePolyScat runs with full matrix elements in ePSdata (Zenodo 3706967,
  3706969; valence IPot in those inputs, so rescale photon energies). [literature]
- No peer-reviewed UKRmol/UKRmol+ molecular C 1s photoionization calculation was found in a Nov 2026 literature
  search (OpenAlex; general web search unavailable). [literature search, not exhaustive]

## 5. Audit of derived quantities [validated 2026-11-12]
An independent audit reran only post-processing (DIPELM in scratch) and found one real error: the ensemble phase
accumulated from wrapped increments was aliased below ~0.04 eV, because the Coulomb phase changes by more than π per
grid step there (it also produced a spurious spike in the delay panel). Fix: subtract the analytic l = 1 Coulomb
increment per step (the remaining steps are then far below π), accumulate, add σ₁ back; identical to the original
above 0.05 eV to ~1e-13 rad.
Lessons: audit every derived figure with an independent code path, double the energy step for accumulated phases,
restrict figures to where the construction is valid, and keep originals next to corrected (v2) files.

## 6. Pitfall table
| pitfall | symptom | fix | source |
|---|---|---|---|
| too many MPI ranks for `scatci_integrals` | rc 137, oom_kill | 2 ranks × 16 threads, 128–256 GB | `log/bench-*.out`, run `timings.txt` (2026-11-10) |
| stale `moints` after a failed integrals run | immediate abort, rc 1 | delete `moints`, `fort.16`, `log_file.*` | `scripts/run_core_se.py` |
| model.json missing / wrong run path | FileNotFoundError at stage start | create runs with a generator, dry-run first | `log/bench-<jobid>.out` |
| target orbital count not parsed | "target orbitals from integrals [] != requested" | integrals failed earlier: read `scatci_integrals.out`, `log_file.0` | `log/bench-<jobid>.out` |
| diffuse virtuals + continuum | N+1 states below E_HF; huge unphysical σ | compact basis, contained virtuals, guard | project benchmark driver (pattern, not shipped) |
| no L² hole × virtual terms | σ, β far from ePolyScat for C 1s | always include them for core holes | CH₄ benchmark |
| reusing a continuum set at another radius | uncontrolled radius test | refit per radius (recipe above) | `work/continuum_basis/README.md` |
| library continuum file inconsistent (`q0.r13.L6`: `jco` > exponents present) | wrong block lengths | parse decreasing runs per l and check counts | `scripts/ukrphase/inputs.py` |
| GTO/BTO-optimised continuum file used for pure GTO | poor fit | reject files marked BTO | `scripts/ukrphase/inputs.py` |
| gfortran IEEE note interleaved in output | parser ValueError, stage "failed" with good data | `GFORTRAN_UNBUFFERED_PRECONNECTED=y`, robust parsing | project radius-scan job (pattern, not shipped) |
| "ERROR" in every output | false alarms | check message counts, rc, MPI_ABORT | outputs |
| ctest stages interleaved | serial UKRmol-out tests fail | run serial and parallel separately, no `-j` | project ctest job (pattern, not shipped) |
| FORMATTED pw dipoles | phases noisy at 8 digits | UNFORMATTED | `scripts/ukrphase/parsers.py` |
| component order assumed x, y, z | wrong polarisation | order is y, z, x | `scripts/ukrphase/parsers.py` |
| treating RSOLVE ket as the amplitude | wrong phase, missing Coulomb phase | bra = (−i)^l e^{iσ_l} conj(ket) | `dipelm_procs.f90` |
| arbitrary CI signs | π jumps between runs/versions | Dyson convention + DENPROP signs | `scripts/ukrphase/localize.py` |
| delocalized equivalent holes | unphysical single-channel results | coupled channels + localized holes | Marante 2020 |
| coarse grid near threshold | aliased phases, spurious delay spike | 2 meV grid; analytic Coulomb increments | audit 2026-11-12 |
| averaging complex dipoles over orientations/holes | non-physical "average phase" | average probabilities or C(k₁,k₂) | audit 2026-11-12 |
| box eigenvalues read as continuum energies | "E depends on the radius" | E = E_ion + k²/2 exact; box states move with a | project notes 2026-11-12 |
| eV input to RSOLVE | small energy inconsistency | hartree bookkeeping | `rsolve_compak.f:170` |
| default initial state in velocity gauge | not representable in CDENPROP | HF initial state for both gauges | [velocity_gauge_extension.md](velocity_gauge_extension.md) |
| first production with default initial state, length gauge, raw signs | phases differ by π from the final convention | keep superseded figures labelled as such | `figures/README.md` |

## 7. Model limitations to state with every result [validated, general guidance]
Static exchange with frozen orbitals: no core-hole relaxation (IP too high, resonance positions can shift by eV),
no correlation/polarisation of the photoelectron, no coupling to valence or shake-up channels, fixed nuclei, no
Auger lifetime or post-collision interaction. Long-range ion multipole couplings beyond a are neglected without outer
propagation (tested by the radius scan).

## 8. Open questions
- Full 338-test UKRmol+ suite: no complete logged run (only the photoionization subset was verified). Run
  the full `ctest` once in a job (one mode at a time, no `-j`) and archive the log.
- Multi-node MPI (`srun`, `mpi-scatci`, `mpi_rsolve`) is untested on S3DF.
- 1 rank × 32 threads for `scatci_integrals` (halves replicated memory) is untested.
- Upper energy range: needs a larger partial-wave set or a mixed GTO/B-spline continuum; not done.
- Relaxed-core or correlated targets (beyond static exchange), and below-edge core-excited resonances coupled to the
  continuum: not done.
- Continuum–continuum couplings for TDSE users: not computed; RMT is the route.
- The ePolyScat test34 column semantics (length/velocity) were inferred, not confirmed with the ePolyScat authors.
- Whether `PHOTODELAYS`/`MULTIDIP` outputs agree with the post-processed delays: not cross-checked.
