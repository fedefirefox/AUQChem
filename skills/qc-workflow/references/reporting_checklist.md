# Reporting checklist (paper, collaborator report, or handoff)

## Electronic structure
- [ ] Method, active space (electrons, orbitals, which orbitals; how chosen), number of roots per spin, state averaging, IPEA/imaginary shifts, XMS/MS.
- [ ] Basis set, relativistic Hamiltonian, SOC treatment; the atomic SOC benchmark.
- [ ] For core states: core orbital and restrictions (RAS1 one hole), projection (HEXS), orbital relaxation, number of core states, transition-moment gauge.
- [ ] Benchmarks with numbers: geometry, frequencies, UV band fit (shift, R²), static core spectrum fit (shift, width, R²).

## Dynamics
- [ ] Code and version, **including patches** (e.g. the patched SHARC 4.1 binary) and the keywords that differ from the defaults.
- [ ] Representation (spin–orbit/diagonal vs MCH), how couplings are obtained (overlaps/local diabatization vs NACs), gradient correction, decoherence scheme and parameter, velocity rescaling, time step.
- [ ] Initial conditions:
  - Wigner sampling (temperature, modes);
  - the excitation model (measured pump spectrum, transition dipoles, importance weights, effective sample size);
  - orientation sampling;
  - coherent vs single-state launch.
- [ ] Ensemble size, simulated times, how many trajectories reached which time, N(t).
- [ ] Energy-conservation criteria (window and step limits); how many trajectories were stopped and why; results under alternative windows.
- [ ] QM-failure handling (remedies, paused trajectories, data used up to the stop).

## Observable
- [ ] How it is computed at each delay (states, transition dipoles, coherences included or not), broadening (Lorentzian lifetime + Gaussian instrument), energy shift and its origin, probe polarization relative to the pump.
- [ ] How the bleach/reference is defined (e.g. S₀ at the trajectory's start geometry).
- [ ] IRF convolution and the fit model and window used for onsets/rise times, the same for measurement and theory.
- [ ] Decomposition used for interpretation, and its closure check (< 2 %).

## Comparison with experiment
- [ ] The measured data products used (the experimentalists' processing), their time-zero convention, and that theory is not shifted in time.
- [ ] Uncertainties: bootstrap over trajectories; sweep bootstrap for the measurement; systematic bands (broadening, shift, pump shift); fixed-set vs per-time averages.
- [ ] Which conclusions are robust (they hold across the bands and windows) and which are not.
- [ ] The species, charge state and detection mode of the measurement match the model (a neutral model is not a cation transient; yield ≠ absorption), or the mismatch is stated.
- [ ] **Error budget:** the effect of each numerical or protocol choice (grid, basis, step, broadening, window, shift) next to the difference from the reference. If that difference is ≥ 10× anything varied, say the cause is in the inputs (PES, model); a failure shared by independent models is a model limit, not a discriminator. [validated Nov 2026, Example B]
- [ ] Normalised curves: say what normalisation hides (absolute yields), or give the ratio; energy shifts in figures: one global labelled shift at most, the unshifted curve shown.

## Claims and their status
- [ ] Every "done", "validated" or "agrees" cites its gate evidence; results from a run that later failed a gate are withdrawn in the report, not left standing. [general guidance, Nov 2026]
- [ ] Post-hoc explanations are labelled as hypotheses, with the untested alternative and the decisive test; no unchecked extrapolation is stated as a result. The bias audit includes "bias toward a striking result". [validated 20–21 Nov 2026, Example B]
- [ ] **Scope decisions and declined checks** of the user at close-out, with their effect on the result (also in non-blind projects); pass criteria fixed before the results were not moved afterwards (or the move is a dated, reasoned REVISION). [validated, Examples B and C]
- [ ] Deviations from AUQChem defaults or gates, each with its reason and effect (router Principle 5).

## Data and reproducibility
- [ ] Inputs, scripts, versions and binaries archived. Per-trajectory archives with checksums (DONE.json).
- [ ] Figures regenerated headless from the archived data (notebook `--run`).
- [ ] A `physics.md` stating the physical interpretation and its evidence.
