# Example B: core-hole coherence with nuclear motion and its TR-XPS probe, reproduced with open codes (published N₂O case)

**The published case** (named here because it is published): Rodríguez-Cuenca, Picón, Oberli, Kuleff, Vendrell,
PRL 132, 263202 (2024) + SM.
- **Pump:** an attosecond X-ray pulse coherently excites the N 1s → π\* states of the terminal (Nt) and central (Nc) nitrogen of N₂O, 3.6 eV apart, which beat with T ≈ 1.14 fs.
- **Decoherence:** nuclear motion (2D stretch + 1D bend) destroys the electronic purity in ~7 fs.
- **Probe:** a second pulse at 2ω₀ ionises the other 1s (time-resolved XPS into a two-site double-core-hole cation).

The published work used the Heidelberg MCTDH package and an in-house single-centre continuum code. **This replication used only open codes** (Nov 2026, S3DF). The text gives methods, gates, timings and failures only; validation numbers against the published curves are in the mctdh skill.

## Pipeline: what was used for each step, and why
| # | Step | Tool (AUQChem script) | Why this tool | Gate | Cost |
|---|---|---|---|---|---|
| 1 | Electronic-structure benchmark at the FC point: basis, state average, IPEA, imaginary shift | OpenMolcas v26.06 (openmolcas skill; core_hole_states.md) | The published program and level (XMS-CASPT2(16e,12o)/ANO-L) | Site gap vs experiment; hole sites from the RASSCF density; reference weights | 1–2 min per variant, 1 core |
| 2 | 2D stretch PES (S₀, Nt, Nc), 437 points | OpenMolcas, Slurm array (hpc-s3df) | The published model | Per point: hole sites, min CE reference weight ≥ typical − 0.03, local-quartic residual ≤ 3 meV | ~1.5 min/point → ~10–20 core-h |
| 3 | Stretch dynamics, exact | `mctdh/scripts/core_coherence_grid.py impulsive` | An exact reference propagator (split-operator FFT, Wilson G) | Analytic 2D test; edge population < 1e-6; grid/time-step convergence | 1–3 min, 1 core |
| 4 | MCTDH-type engine on the same surfaces | `fit_sop_model.py` → `renormalizer_coherence.py` (TDVP-MPS) | Open MCTDH-class method; needs sum-of-products potentials (as MCTDH does) | Fit RMS; same polynomial on the grid vs MPS: \|Δχ\| ≤ 2e-3 | seconds |
| 5 | Bend (1D, both Renner–Teller components) | OpenMolcas Cₛ scans with site-selective state-specific core states; 1D grid | In Cₛ the in-plane π\* mixes with 1s → σ\* | A′/A″ exactly degenerate at linear geometry | ~1 core-h |
| 6 | Explicit 300-as pump (50/50) | `core_coherence_grid.py pump --w0 tune` | Tests the impulsive launch; gives the nuclear factor for TR-XPS | Norm < 1e-10; equal populations | ~5 min (fixed carrier) to ~17 min (50/50 tuning) |
| 7 | Final ions (two-site double core holes) + Dyson orbitals + signed pump dipoles | `openmolcas/scripts/core_xps_inputs.py` (5 inputs), `rassi_h5_table.py` | DEXS gives exactly two 1s holes; RASSI needs one partition | DCH energy vs published; Dyson orbital on the ionised atom | ~40 min, 1 core |
| 8 | Photoionisation dipoles at ~395 eV | `ukrmolplus/scripts/dyson_coulomb_dipoles.py` | UKRmol+ GTO continua do not reach 400 eV | G1 (Stobbe), G2 (analytic plane-wave limit), l_max and Coulomb-centre checks | minutes per polarisation (the project tool took ~30 min before the one-degree harmonics speed-up) |
| 9 | TR-XPS signal (pump + probe, nuclear factor, orientation) | `mctdh/scripts/trxps_signal.py` | The published scalar formula generalised to lm channels and several final ions | Self-test (beat period, contrast); signs from one CE basis | 10–30 s per run |
| 10 | Comparison with the published curves | `qc-workflow/scripts/digitize_curve.py` | Quantitative, not by eye | Tick-calibration residuals; check plot | minutes |

**Order of the scripts:**
```
setup_dynamics_env.sh <venv> <python> --with-pyscf          # once: numpy/scipy, Renormalizer (pinned), PySCF; self-tests
core_coherence_grid.py impulsive --pes pes.npz --masses ...   # purity, chi_AB (no pump)
fit_sop_model.py ... && renormalizer_coherence.py run ...     # MCTDH-type cross-check on the identical polynomial
core_coherence_grid.py pump --mu muA,muB --fwhm 0.3 --w0 tune # explicit pump; pump_no_decay.csv = nuclear factor input
core_xps_inputs.py ...; pymolcas gs_xps ce_xps dch dys mu     # final ions, Dyson orbitals, signed dipoles
dyson_coulomb_dipoles.py run --dyson A=...SF.1 --dyson B=...SF.2 --eps x   (and --eps z for orientation averages)
trxps_signal.py run config.json --out trxps                  # mf / int / ro detection, nuclear factor
digitize_curve.py frame|trace ...                             # published curves for the comparison
```

## Decisions that mattered
- **State average balanced by site:** SA-2 (one root per site) instead of SA-4. SA-4 had three Nt-hole roots, and its site gap came out 1 eV low.
- **Imaginary shift 0.5 for the whole grid.** At 0.3, 7–16 % of the points had intruders (CE weight 0.01–0.5). One intruder spoils both XMS roots, and a point with weight 0.82 was still 0.48 eV off. The whole grid was rerun rather than interpolated.
- **Site-selective, state-specific core states for the bend:** an SA with σ\* roots split A′/A″ artificially. Root-selective CIROOT failed because the RASSCF and PT2 rankings differ.
- **Both Renner–Teller components:** only the in-plane one decoheres.
- **Signed dipoles and Dyson orbitals from one CE JobMix:** with |µ| the beat phase came out off by π.
- **Molecular frame vs angle-integrated vs random orientation are three different observables** for a two-centre coherence (Cohen–Fano). Compute the probe dipoles for ε ⊥ and ∥ to the axis.
- **Nuclear factor linear in χ_AB** (Condon probe). A variant damped by |S|² (the purity's coherent term) kills the beats much earlier. This is a derivation valid for a Condon probe with geometry-independent final-ion energies, adopted after the first comparison (post hoc); the untested alternative is a final-ion gap that varies along the nuclear path. [derived, not validated against that alternative]

## Failures and fixes
| What happened | Fix |
|---|---|
| Atom labels "Nt"/"Nc" rejected by GATEWAY; "=" in the Coord title → "Error reading geometry" | labels N1/N2/O3; no "=" in the title |
| SA-4 site imbalance (gap 2.56 vs 3.6 eV) | SA-2, balanced by site |
| Intruders at imaginary shift 0.1/0.3 | 0.5, with a min-weight gate set just below the typical weight |
| Renormalizer: MPS tensor surgery broke the quantum-number bookkeeping | coherent launch by imaginary time inside the model |
| Renormalizer TDVP stuck at bond dimension 1 | `expand_bond_dimension` once (re-expanding asserts) |
| Coherence sign wrong (extra conj) | caught by the grid-vs-MPS test |
| RASSI "RAS SPECIFICATIONS DIFFER" (CE 1 hole vs DCH 2 holes) | CE recomputed with RAS1 ≤ 2 holes + HEXS; energies kept from production |
| Numerov unstable for high l near the origin | Frobenius-series start |
| WKB normalisation missing √(q/k) (2 % at 10 eV) | caught by G1 |
| Brute-force e^(−ik·r) quadrature erratic | gate against the analytic Fourier transform via partial waves |
| Random orientation first equated with "aligned, angle-integrated" | dipoles for ε ∥ axis + exact orientation average |
| Pump dipoles used as \|µ\| | signs from RASSI(GS × the Dyson CE JobMix) |
| Digitizer read the transparent background as black; it traced legend samples | white composite; continuity tracking |
| PySCF scripts crashed with "Illegal instruction" under the wrong Python | run with the PySCF venv (pyscf skill) |

## Bias audit (do this in every reproduction)
List, before writing up:
- every choice made to match the reference (level, model, protocol);
- every choice triggered by a mismatch (here SA-4 → SA-2, the basis, adding the bend to the nuclear factor);
- every selection (which component or final state, slice energy, normalisation, fitted offsets);
- every post-hoc explanation of a residual difference.

State what was independent of the reference. Report a spread over the reasonable alternatives rather than the closest variant.

## Follow-up validation beyond the published observable (methods only) [validated 20–21 Nov 2026]
The reproduction stops at the published TR-XPS curves; the surfaces were then tested against measured static spectra
and a ladder of theory levels. Only the methods are here; the numbers stay in the project.
- **Measured band shapes as an independent check of the surfaces.** Compute the static core → π\* Condon band shapes
  from the autocorrelation of the same grid wavepacket (× the bend correlation), with Auger Lorentzians, the
  instrument's Gaussian resolution and thermally populated bend levels at the measurement temperature; compare widths,
  half-widths and the shape rms with several independent measurements.
  - Digitise from the PDF's vector paths when they exist; combine angle-resolved spectra the way the paper defines
    (e.g. I(0°) + 2·I(90°)); a paper's quoted widths can disagree with its own figure, so re-measure from the figure.
  - Independent measurements can scatter by more than two theories differ (detection mode, e.g. gas-cell transmission
    vs ion yield, changes widths). Then say that the data cannot pick a winner.
  - A failure shared by both surface sets (e.g. hot-band shifts too small in an uncoupled 1D bend) is a model limit,
    not a discriminator.
- **"Reference-equivalent" surfaces:** scale your difference potentials about the FC point, D → D_FC + λ(D − D_FC),
  with λ fitted to reproduce the reference's observable (here its purity decay). Comparing λ needed by each measurement
  with λ = 1 (yours) and λ_ref shows where each set of surfaces sits, in one number per mode.
- **Theory ladder, one change at a time:** IPEA, imaginary shift, site-selective states, a larger basis, a relativistic
  basis, each as a 9-point FC stencil (gradients and curvatures of every core-excited surface and of their difference,
  the decoherence driver). Gate every stencil on the CASPT2 reference weights (all within 0.02 of the centre point);
  a stencil that fails is rerun at a larger imaginary shift, not interpolated.
  - Fix the rerun rule before the ladder runs: the grid, dynamics and TR-XPS are rerun only if the decoherence driver
    moves by more than a stated threshold. Here it did not, and nothing was rerun.
  - Withdraw any number that came from a run that later failed the gate (an early "hint" from an intruder-affected
    variant was withdrawn).
- **Record the checks the user declined** (delay jitter, valence photoelectrons, final-ion energies along the path,
  Auger, a spread over choices) at close-out, so the limits of the result stay visible.

## Cost (one core unless noted)
- PES grid: ~15 core-h.
- Bend: ~1 core-h.
- Dynamics: minutes.
- Final ions + Dyson orbitals: 40 min.
- Dipoles: minutes per polarisation (~30 min with the original tool).
- TR-XPS: < 1 min per run.
- Environment build with self-tests: ~8 min.
- Total wall time: about one day, dominated by the cluster PES grid.
