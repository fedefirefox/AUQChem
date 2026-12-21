# Benchmarks and smoke tests: what to run before a big simulation

Rule: **write the pass criterion before running the test**, and record PASS/FAIL with the number in the status page. A benchmark without a criterion is a picture, not a gate.

## Minimum necessary: tiers (read first)
Each check must name the decision it can change. The goal is the ensemble and its observable, not a complete benchmark table.
| Tier | When | What | Examples |
|---|---|---|---|
| 1 | **before the launch** | checks without which the ensemble would be wasted | FC energies vs measurement/high-level reference; UV band → pump shift; atomic SOC if SOC drives the physics; 3–4 short test trajectories (energy conserved, no jumps, step 0/1 consistent); the dynamics binary's known bugs |
| 2 | **alongside production**, before the result is used | needed for a later stage or the analysis | the observable's benchmarks (static core spectrum, state mapping); a method used only later in a trajectory (e.g. a ground-state continuation after internal conversion: trajectories that reach it wait); a second level for comparison |
| 3 | report only, or skip | does not change a decision | timing on other core counts; diagnostics of a problem already solved; re-validating a node type (production's step 0 = the initial condition's single point) |

Rules:
- **Parallel by default.** Run tier 2 while the ensemble runs. Serialising checks the launch does not need costs days of wall time for nothing.
- **Built-in checks beat separate tests.** For example: production step 0 vs the initial condition's single point (new nodes or builds); the in-run energy guard (continuity); the step-1 overlap check.
- **Time-box diagnostics.** Once the decision is taken (a level rejected, a fix adopted), stop diagnosing unless the answer changes the next decision. **Stop the waiters too:** a dependency waiter for optional work auto-submitted a 160-core spectrum while production sat unlaunched for six hours; cancel such waiters in the commandNOW that records the decision. [general guidance; Example C, 18 Nov 2026]
- **Measure one point before estimating cost.** An estimate made from scaling arguments before any timing was 20–50× too high (and the opposite error launches arrays that hit their limits, §A). [general guidance; seen Nov 2026, a reproduction of a published case]
- **Big delays are the user's call.** A check that delays the launch by more than a few hours goes to the user as a choice, with its cost (e.g. "6 h for a better Hessian = 4 % of the run").
- **Escalate only on failure.** When a tier-1 check fails, add the targeted test that decides between the candidate fixes, not a new benchmark suite.

## A. Code and build checks (hours, once per cluster/build)
| Check | Pass | What it caught |
|---|---|---|
| Code verification suite (OpenMolcas `verify`) | all PASS | — |
| Keyword smoke tests of the dynamics code: a 2–3-step run per keyword combination, checking that hops happen, phases are applied, it doesn't hang and doesn't segfault | behaves as documented | SHARC 4.1 gfortran builds: uninitialized `army_ants` (never hops) and `phase_correction_algo` (hang); some keyword combinations segfault → patched `sharc.x` [validated] |
| Compiled Python packages (PySCF, numpy MKL) on the *target CPU*, with a real compute call (e.g. `mol.intor("int1e_ovlp")`, not just import) | runs on every node type | conda PySCF built for microarch level 4 (AVX-512 in `libcgto.so`) → SIGILL on AMD EPYC 7713; use level 3 (`conda list | grep microarch`) or the PyPI wheel [validated] |
| XCHEM build: the fork's OpenMolcas `test/standard` 000 and 003 with `MOLCAS_TEST=CHECK`, then the bundled H₂ tutorials (`hydrogen_tiny`, `hydrogen_small`) through `xchem_gate.py compare` against their shipped results, on the target nodes | every check PASS; gate PASS 4/4 per tutorial | a gcc-C/ifort build of the 2018 fork fails (`-qopenmp` passed to gcc); pyparsing 3 breaks the fork's pymolcas; 2.0.0 output names differ from the 2020 results (the gate maps them) → [xchem install_and_test.md](../../xchem/references/install_and_test.md) [validated 20–21 Dec 2026] |
| Restart/idempotency of every stage (kill mid-run, rerun) | resumes, no duplicates | duplicate-job lock; per-delay locks [validated] |
| **Cost test of every expensive per-item stage** (the smallest *real* snapshot or block, at production settings, incl. the full-SO variant of a probe and every phase of the job: CASSCF, each PT2 root, the XMS coupling, RASSI) | per-item cost × items ≤ the wall-time limit with a 3× margin; the last phase budgeted too | full-SO RASSI probes launched untimed hit 8–12 h limits (≈ 1–2k core-h); an XMS multistate coupling that grows with N² state pairs killed a job whose roots were all done, at the time limit (a few thousand core-h) → XMS over the bright/target subset + SS for the rest ([openmolcas](../../openmolcas/references/methods_soc_and_benchmarks.md)) [general guidance; failures Nov 2026, two projects] |
| Interface FD check | FD within max(2e-4 Eₕ/Å, 2 %) where the curvature residual < 2e-5 Eₕ; FD started from step 0's JobIph; repeated at a 0.02 Å distorted geometry; RASSCF thrs 1e-10/1e-6/1e-6 | an exactly symmetric reference converged to a symmetric SA solution → false FD failure [validated 17 Nov 2026, Example C] |

## B. Physics benchmarks (≤ 1 day, against measurements first)

**Describe the reference before comparing to it** [user rule, 21 Nov 2026]. Every benchmark table, figure caption and report states:

| Reference | State |
|---|---|
| Measurement | sample and phase (gas, solution, solid, cluster); temperature; technique and detection mode (e.g. transmission vs fluorescence/partial-fluorescence yield, which are *different observables*); spectral and time resolution; energy calibration and its source; units (absolute or arbitrary); the band or feature assignments the authors give; **raw data, Source Data, or digitized from a figure** (with the provenance file and px-to-unit resolution) |
| Previous theory | method, basis, active space or functional, state set, geometry, and every applied shift or broadening |
| Comparison | which quantities are compared (positions, ratios, shapes), how both curves are normalized, and what the reference *cannot* test (e.g. a solution measurement does not test an isolated-cluster model) |

The reference curve goes on the same axis as the result in every panel. Dotted lines at "reference energies" are not a benchmark.
- **Geometries:** compare r_e with the closest experimental structure type and name it. Microwave r_s and diffraction r_g/r_α values are vibrationally averaged and longer (~0.01–0.02 Å for C–H). [validated 17 Nov 2026, Example C]
- **What happened:** an excitation-energy figure showed only lines at the measured band maximum and the pump wavelengths. The user asked where the measured spectrum was. Digitizing the published spectrum (`scripts/digitize_curve.py`) and overlaying it showed that one functional placed the pumped band far outside its expected error, while a second band that agreed had made the comparison look acceptable. [validated 21 Nov 2026, a solvated transition-metal complex]
- **Enforce the rule in code.** The rule above existed and was still broken three more times in the next project. Benchmark and figure scripts take the reference as a required argument and refuse to draw without it, or stamp "NO MEASURED REFERENCE" across the panel; the figure audit greps for the stamp; a `--no-reference "<reason>"` override writes the reason into the caption. [general guidance; failures 21–22 Nov 2026]
- **The same species, charge state and origin.** A neutral-molecule tensor cannot be compared with a cation transient; check which species the experiment probes before building the comparison. Vertical energies vs measured 0–0 origins or band maxima: state the expected gap (maxima sit 0.1–0.4 eV below vertical). When the target has no absolute core-level reference, calibrate absolute core energies on the parent chromophores' gas-phase ISEELS/XPS, labelled. [general guidance; Example A, Nov 2026]
- **Measurement-side biases** [general guidance; a reproduction of a published case, Nov 2026]:
  - the detection mode changes band widths and ratios (thick-sample transmission saturates; ion or electron yield ≠ absorption);
  - independent measurements of the same quantity can scatter more (tens of %) than the theories differ: then say the data cannot pick a winner;
  - a value quoted in a paper's text can disagree with its own plot: re-measure from the figure, and digitise vector paths when the PDF has them;
  - colour maps can be digitised only with an independent check (e.g. the map integrated over one axis vs a separately digitised line plot); an obscured marker cannot establish a peak ([blind_prediction_protocol.md](blind_prediction_protocol.md) §8).

| # | Benchmark | Pass criterion used | What it decided or caught |
|---|---|---|---|
| 1 | Atomic spin–orbit splitting of the heavy atom, e.g. iodine ²P₃/₂–²P₁/₂ (basis + relativistic Hamiltonian + SOC) | within ~10 % of the tabulated experimental value | all-electron ANO-RCC/DKH2/AMFI passed; def2/ECP + AMFI was ~100× too small → rejected |
| 2 | Active space contains the intended orbitals (print them, classify by atomic character) | yes | a σ* orbital had a slightly *negative* carbon Mulliken population, so classify by the heavy atom's p character instead |
| 3 | Ground-state geometry and frequencies at the dynamics level | no imaginary mode; geometry vs experiment | passed; replaced a slow serial numerical Hessian with parallel displaced gradients |
| 4 | Franck–Condon excited states: energies, oscillator strengths, characters; timing of one dynamics step | bright states where the UV band is; cost known | strongly mixed singlet/triplet bright states (SOC essential); ~3 min per step |
| 5 | **UV absorption band vs measurement**, from a Wigner ensemble (~200 geometries) with the measured pump spectrum | band fit above a pre-set R² → pump-energy shift | a least-squares band fit; fitting the band *maximum* first picked the wrong band |
| 6 | **Static core spectrum vs measured pump-off spectrum**, on a Wigner ensemble | above a pre-set R²; fit energy shift + Gaussian width | chose the core-hole method variant; a single geometry hits the width bound, so fit on the ensemble |
| 7 | State mapping between the dynamics code's states and the observable code's states, at FC and displaced geometries | consistent at every geometry | RASSI ordering rule + SHARC↔RASSI phase map |
| 8 | **Active-space continuity beyond FC**: LIIC or a relaxed scan along the reactive coordinate (bond fission, toward MECIs), with the dynamics' active space and state averaging | no discontinuity, hysteresis or cusp (they predict energy non-conservation and missing states) | not done in one production project (only a rigid bond scan) → **add in future projects** [literature: best-practice guide §4.1.3] |
| 9 | Initial-condition validation: nuclear-ensemble absorption spectrum; low-frequency/torsional modes; conformers | the spectrum matches; no important conformer missed | UV band from the Wigner ensemble ✔ |
| 10 | **Active-space identity over the whole Wigner ensemble** | one class (sorted occupations within 0.03) | an extra SA root gave two solutions, seen only here and in test trajectories [validated 18 Nov 2026, Example C] |
| 11 | **SA-size stability of the pump-window states**: the same states with SA n vs n+k (and the next active space) | ≤ 0.1 eV, same character; on FAIL use the larger SA or enlarge the active space; cross-check the state order with EOM-CCSD where affordable | an FC-only SA criterion pointed the wrong way in Example C; used as a gate in a thio-nucleobase project [validated 18–20 Nov 2026] |
| 12 | **Dynamics state set from the pump-window populations** (Wigner ensemble × measured pump spectrum × transition dipoles) | every state with a non-negligible population, plus one buffer state above | the pump prepared mainly higher states than the handoff assumed; the state set was enlarged before the launch [validated 20 Nov 2026, a thio-nucleobase project] |
| 13 | **Electron binding of an anion** (any model with net negative charge) | VDE(model) > E(pump) + margin, criterion fixed in advance | small explicit-solvent clusters of a multiply charged anion were unbound or barely bound → bulk embedding ([environment_embedding_and_anions.md](environment_embedding_and_anions.md)) [validated 20–21 Nov 2026] |

**Numeric launch-gate criteria.** Write the thresholds into the gate file (e.g. R² of the static spectrum fit, R² of the UV band fit, the energy windows), not "looks good". A gate may be forced for reruns of the same initial conditions only if each trajectory still self-checks steps 0 and 1. [validated 13 Nov 2026]

## C. The smoke-test trajectory (the gate before any ensemble)
Run **one fully checked trajectory**, then **3–4 short test trajectories** from different initial conditions, chosen to cover the regions where the electronic structure may change character. The best-practice guide recommends up to about 10, then production in small batches. One production project used one, and a few more would have exposed the early QM failures sooner. Default 1 + 3–4; add more when these fail or when the chemistry has more regions of concern. Each runs for about 30 fs. Compute the full observable at every delay (here 1 fs) and the per-trajectory figures. The launcher refuses the ensemble until the dynamics checks pass (`--force "<reason>"` overrides and is logged):

| Check | Criterion | Why it matters |
|---|---|---|
| Step 0 = the prepared state | the coherent initial superposition is the code's own step-0 wavefunction | SHARC "samestep" restarts did not save wavefunctions; sign flips were absorbed twice and **scrambled the launch at 0.2 fs in 21 trajectories** |
| Step 0 → 1 consistency | off-diagonal of H₁ − S⁺H₀S below ~0.1 eV (here 4 meV) | catches phase/overlap errors at the first step |
| Energy conservation | total-energy drift well below the guard window | catches force errors |
| Manifold closure | minimum singular value of the raw step overlap (QM.out, not output.dat's orthonormalised copy) ≈ 1.00 | no state leaves the chosen state space |
| Observable mapping | OK at every delay | wrong state ordering/phases silently corrupt spectra. **Gates the analysis, not the dynamics launch,** when the geometry and the wavefunction file (JobMix) are kept at every observable step: a mapping failure in the probe basis was then fixed in the analysis on saved data, with no recomputation. Otherwise (nothing kept) it also gates the launch. [validated 22 Nov 2026, a thio-nucleobase project] |
| Figures | the per-trajectory summary looks physical (populations, geometry, densities, observable) | the user spots what the checks miss |

**Re-run the smoke test** whenever the binary, the interface, the time step or the representation changes.

## D. Production checks (continuous)
- **Energy guard:** total-energy window and per-step limits; record T_use, the time a trajectory stays usable.
- **Drift diagnosis:** is the drift smooth (a missing force term) or spiky (a numerical error)? Predict the drift rate from the omitted terms before relaxing the window.
- **QM failures:** automatic remedies, then pause. A failure repeated at the same step after all remedies is deterministic; don't retry blindly.
- **Completeness audit at the end:** delays simulated vs delays with the observable vs delays in the maps.

## E. Convergence of the result (before claiming agreement)
- **Statistics:** bootstrap CI of the target quantity vs N. Estimate σ per trajectory and the effective sample size from the importance weights.
- **Survivorship:** compare per-time and fixed-set averages.
- **Energy window:** compare 0.2 vs 0.4 eV results.
- **Systematics band:**
  - observable broadening (scan a realistic range; it can move timing results by several fs);
  - energy shift (± a few tenths of an eV);
  - pump-energy shift (alternative fits of the UV band can change the initial state populations substantially).
- **Same-window fits:** measured and computed traces fitted with the same model and time window. Measured errors from a sweep bootstrap; the fit's own error bar was several times too small.
- **Number of electronic states** (core manifolds, dense valence manifolds), before you interpret the upper features [validated 25 Nov 2026]:
  - compute the registered metric (e.g. map-norm change between root counts) and quote it;
  - histogram the state energies: the density must not drop within ~2–3 eV above the highest feature you interpret;
  - compare your state count with the reference calculation's (xray-spectroscopy ledge_rixs_pfy.md).
