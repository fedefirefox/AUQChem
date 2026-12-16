# Initial conditions, the coherent broadband launch, and importance-sampled ensembles

Status tags as in bugs_and_patched_binary.md. The project tools named here (`uv_spectrum.py`, `ensemble_setup.py`, `make_initial_state.py`) are pattern, not shipped (Tier 2); `wigner.py` is SHARC's own.

## Wigner sampling and single points [validated 12 Nov 2026]
1. **Frequencies:** S₀ harmonic frequencies from a parallel numerical Hessian (../../openmolcas/references/build_and_run.md), written as Molden for SHARC `wigner.py`.
2. **Sampling:** a Wigner distribution of the S₀ harmonic oscillator at 298.15 K (`wigner.py`), ~200 geometries.
3. **Single points:** one at every geometry with exactly the dynamics settings (same SO-XMS-CASPT2, through SHARC_MOLCAS). These give the energies, dipoles and SOC for the pump model and the UV absorption spectrum.
   - **Never-started or held array tasks happen:** 4 of 200 were stuck or held. Make the reports tolerate missing geometries.
   - **Start every single point from the FC CAS orbitals** (as the dynamics will), not from per-geometry orbital picks by character: character thresholds built for the planar FC geometry (π vs σ) fail at distorted Wigner geometries. [validated 20 Nov 2026, thio-nucleobase project]
4. **Soft modes: check the 1D potential before sampling harmonically.**
   - MP2 and CCSD(T) put a ring-puckering barrier many times above the measured one.
   - Sample that mode from the measured potential (exact thermal 1D Wigner along the relaxed path, mapped through the path's own kinetic coefficient) at the experiment's temperature; sample the rest harmonically.
   - Mirrored path halves need the H relabelling permutation: without it, C–H bonds came out at 0.56 Å. Gate on the minimum interatomic distance. [validated 17–18 Nov 2026, Example E]

## Pump energy shift δ: fit the band shape, never use a band maximum [validated 12 Nov 2026]
- **Definition:** δ = computed − measured position of the *pumped* UV band. Get it from a **least-squares overlay of that band's shape** over the pump's spectral range (free scale factor), not from a maximum (`uv_spectrum.py`, stage 07r).
- **What went wrong once:** a neighbouring, stronger computed band set the maximum, so the maximum-based δ belonged to a different band. The wrong δ started the smoke-test trajectory almost entirely in the top state of the manifold.
- **Gate:** look at the overlay plot, and have the starting-state printout (population per state) checked before any dynamics.
- **Sensitivity:** δ from the band fit vs from a peak difference can move the initial channel populations a lot. Estimate it from the existing single points, which is cheap. [pending]
- **Check δ against the measured origin.**
  - Optimise the pumped state's minimum at the dynamics level and add ΔZPE (the cation's ZPE is a cheap proxy for a Rydberg state).
  - Compare E00 + δ with the measured origin under a rule fixed beforehand (|Δ| > 0.1 eV → a labelled sensitivity ensemble).
  - A band fit alone does not test the excess energy above the minimum. [validated 20 Nov 2026, Example E]

## Which states the pump prepares: size the state set from the pump window [validated 20 Nov 2026, thio-nucleobase project]
- **What happened:** the handoff assumed the pump prepared S₂, as an earlier dynamics study at a lower pump energy had. The Wigner UV band (fitted shift) in a window around the actual pump energy populated S₂ only weakly; most of the weight was in higher states. The dynamics state set and the initial states had to grow.
- **Rule:**
  - compute the populations per state in the pump window (pump energy − δ, ± the shift uncertainty) from the Wigner single points *before* fixing the dynamics state set;
  - include every populated state plus **one buffer state** above the highest one, so that the top populated state can still couple upward; start no trajectory in a state without a buffer above it;
  - a handoff's or a paper's "the pump prepares state X" is a hypothesis to test, not an input (qc-workflow agent_conduct_checklist.md).

## Coherent superposition or single-state start? It depends on the pump bandwidth [general guidance, applied in two projects Nov 2026]
- **Coherent broadband launch** (below) when the pump's bandwidth (transform limit ΔE ≈ 0.44·h/τ for a Gaussian of intensity FWHM τ: 0.36 eV at 5 fs) covers the spacing of the states it excites, and the pulse is short compared with the nuclear periods. A project with a few-fs broadband UV pump and a hydrated transition-metal anion project (few-fs pump) used it.
- **Single-state start** when the bright states are many bandwidths apart (a ~100 fs transform-limited pump has ~20 meV; bright states tenths of an eV apart): draw (geometry, state) pairs from the pump window with p ∝ f, one adiabatic state per trajectory, t = 0 at the pump centre. The window may be wider than the bandwidth for statistics and the shift uncertainty; say so. [validated 22 Nov 2026, thio-nucleobase project]
- With moderate SOC (max |H_SO| ≈ 100 cm⁻¹) a single-state `state k mch` start passed the step-0 checks; with strong SOC use the diag start (below).
- Either way, store each start's pump dipole so the probe can apply the photoselection (κ = (1 + 2cos²α)/3 for parallel pump and probe).

## Pump model: first-order, impulsive, coherent [validated]
- **Coefficients:** c_k ∝ ⟨k|ε·μ|0⟩ √I(ω_k − δ), with flat spectral phase and t = 0 at the pump centre.
  - I is the *measured* pump spectrum per unit energy, with the Jacobian λ²/hc applied when it was recorded per unit wavelength.
  - The orientation average of |⟨k|ε·μ|0⟩|² is |μ_k0|²/3.
- **Excitation probability** of an initial condition (geometry, orientation): p_exc = Σ_k |c_k|². It is used as the weight (below).
- **Basis:** write the prepared superposition in the **MCH basis of that geometry's single point**, then convert it to the diag basis at step 0 (step0_step1_checks.md).
- **Polarization:** pick it along a molecular axis for a single smoke-test trajectory; use random orientations for an ensemble.
- **Pump spectrum available only as an image** (e.g. a slide): pixel-trace it.
  - Find the frame (dark rows/columns) and the gridlines (light-gray rows/columns spanning the frame), and map pixels to axis values.
  - Pick the line colour, excluding the alpha fill and the legend region. Take the top cluster per column and subtract the baseline.
  - Save the trace as CSV in `config/`.
- **Use only the pump spectrum the experimentalists approve.** If they discard a recording, don't reintroduce it.
- **Photoselection matrix** for analysis: p_exc(ε) = εᵀMε with M = Σ_k I(E_k) Re(μ_k μ_k†) in the molecular frame (../../xray-spectroscopy/references/orientation_and_polarization.md).

## Strong SOC: start on a diag state, not on an MCH state [validated 12 Nov 2026]
- **`state m mch` fails with strong SOC.** SHARC maps an MCH start state to the diag state argmax_k |U_mk|². Many populated diag states are the image of *no* MCH state, so it can start on an unpopulated state.
- **Instead:**
  - sample the active diag state from |c_k|², and use `state k diag` with diag coefficients;
  - after step 0, compare SHARC's U·c_diag with the prepared c_MCH;
  - on a mismatch (LAPACK `zheev` eigenvector phases), rewrite the coefficients (step0_step1_checks.md).

  SHARC's diagonalizer is plain `zheev('V','L')` with no phase convention.
- **In the MCH representation (`surf mch`)** the start index is an MCH index (`state k diag` is read as MCH k): launch
  in the MCH component of maximum weight in the sampled SO state and record that weight (keywords_and_lvc_tests.md).
- **Paired ensembles:** drawing (geometry, SO state) pairs ∝ p with a fixed seed reproduces the same launches for a
  second representation or a model variant (λ × 0.7 bracket), so the comparison is paired [validated 4 Dec 2026].

## Importance-sampled ensembles [sandbox-tested; used in production 13–16 Nov 2026]
- **Sampling:** draw geometries ∝ p̄ (the orientation-averaged excitation probability), with uniformly random orientations (`ensemble_setup.py`, then the trajectory stage: `auqjob submit`, after the readiness gate).
- **Weights:** w = p_exc(geometry, ε) / p̄(geometry), stored in `initial_state.json` as `ensemble_weight`.
- **Checks:** the mean weight should be ≈ 1. Report the effective sample size (Kish), e.g. ~37 of 50.
- **Size the pool for the draw.** With ESS ≈ N, drawing N without replacement uses nearly the whole effective pool and flattens the pump-window weighting [validated 18 Nov 2026, Example E: ESS 30 for N = 30]. Aim for ESS ≥ 3N [general guidance].
  - Even with no orientation selection, the geometries are still drawn by absorption. Label such a scenario "no orientation selection", not "no photoselection".
- **Averages:** average populations and observables with w, and bootstrap over trajectories for 68 % bands.
- **Report both** the quantum populations (|c|²) and the active-state fractions. Group the states by asymptotic product channel, as the literature does.
- **Reproducibility:** `ensemble_setup.py --repeat <names>` rebuilds the same initial states bit-identically (the book entry + seed reproduce geometry, orientation, coefficients and active state). Use it to rerun a bugged batch as a paired before/after comparison at no extra sampling cost.
- **IC ranking:** rank the initial conditions by excitation probability (`ic_ranking.txt`) to pick a representative smoke-test trajectory.
- **Size (planning estimate):** an effective sample size of ~19–36 trajectories gives a ±2.5 to ±1.8 fs statistical error on an onset delay with a few-fs IRF. Run the not-yet-started members to the observable's window first, and extend them later (../../hpc-s3df/references/core_cap_and_guard.md).
