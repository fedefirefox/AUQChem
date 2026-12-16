# The staged workflow, with gates (Nov 2026)

The pipeline below is the staged workflow of AUQChem's production campaigns on S3DF. It generalizes to any "pump → nonadiabatic dynamics → spectroscopic probe" problem. Each stage:
- has a script;
- skips its finished work;
- writes a one-line result;
- has a pass criterion that `status.sh` checks.

Costs are typical numbers from one such campaign: 17 spin–orbit states, SO-XMS-CASPT2 with a small valence active space, ANO-RCC-VDZP, 0.2 fs step, a small molecule.

| Stage | What | Pass criterion (example) | Cost |
|---|---|---|---|
| 00 | Build the codes (OpenMolcas with MKL + OpenMP; patched SHARC) | verification suite PASS | 1 h |
| 01 | Atomic benchmark of the relativistic treatment (the heavy atom's fine-structure splitting, e.g. iodine ²P₃/₂–²P₁/₂, vs the tabulated experimental value) | within ~10 % (all-electron ANO-RCC + DKH2 + AMFI passed; def2/ECP + AMFI was ~100× too small, unusable) | minutes |
| 02 | SCF + active-space check | the intended orbitals are active (print and inspect); the core orbital index is located | minutes |
| 03 | Ground-state optimization at the dynamics level | geometry vs experiment or a higher level | ~1 h |
| 04 | Numerical frequencies (parallel displaced gradients) | no imaginary mode; frequencies sensible | 6N+1 gradients in parallel (N atoms), ~1 min each |
| 05 | Franck–Condon spectrum + one gradient timing | bright states and characters; time per dynamics step | 3 min per SHARC step |
| 05p | Optional rigid PES scan | for figures only (never as a substitute for the trajectory's own surfaces) | ~2 h |
| 06 | Ground-state core spectrum, several method variants | state mapping OK; choose a variant by fit to the measured pump-off spectrum (pre-set R² threshold) | ~1 h |
| 07 | Wigner sampling + single points at ~200 geometries | ≥ 95 % succeeded; UV band fitted against the measured absorption (pump-energy shift; pre-set R² threshold) | ~1 day |
| 08 | Pump-off (Wigner-averaged) core spectrum | refits the instrument broadening on an ensemble, not a single geometry | hours |
| 09 | **Smoke-test trajectory (30 fs)**, then the ensemble | step 0 = the prepared state; step 0→1 overlaps consistent; energy drift below the window; min overlap singular value ≈ 1; observable mapping OK at all delays | 12 core-h per fs per trajectory |
| 10 | Observable along the trajectory (K-edge every 1 fs) | mapping OK per delay; failed delays listed, not hidden | ~10 min × 8 cores per delay |
| 10r | Per-trajectory maps, densities, ELF, charges, figures, archive | complete → DONE.json + write-protect | minutes to ~30 min |
| 11 | Ensemble figures + notebook (headless) | every cell runs; figures refresh automatically | ~10–20 min |

## Principles behind the table
- **Benchmarks against measurements come first.** The atomic SOC benchmark (01) decided the basis/relativistic setup before anything was expensive. The static core spectrum (06/08) fixed the core energy shift and the broadening, and the UV band fit (07r) fixed the pump-energy shift.
- **Gates live in code, not in people's memory.** `launch.sh trajectories N` refuses to start the ensemble until the gate passes, i.e. until the test trajectory's checks are green; `--force "<reason>"` overrides it and writes the reason into the report.
- **Smoke test = the full chain on one trajectory**, including the observable and the figures. Several bugs surfaced only when the observable was computed at 1 fs resolution: state phase flips, a scrambled first step, a mis-ordered state mapping.
- **Run to the observable's window first.** The main observable needed only the first ~60 fs, so unstarted trajectories were capped there and extended to 150 fs later. Same final cost, answer about one day earlier.
- **Interim results.** The observable for the steps already simulated is computed while a trajectory runs (`launch.sh xas <traj>`). The final job skips finished delays, so it costs no extra core-hours. Without this, the figures for days contained only the trajectories that had *failed early*: a biased subset.
- **Everything restartable and idempotent.**
  - finished stages are skipped;
  - per-delay locks prevent double work;
  - `resume` resubmits only what is missing;
  - finished trajectories are archived (`tar.gz`), checksummed and write-protected.
- **Cost-to-finish before production.** A one-page sheet per stage: tasks × cores × wall time (measured, or extrapolated and marked as such), CPU-h ≈ N_traj × N_steps × t_step × N_cpu plus the probe, disk, and the decisions the user can take with their cost (e.g. "10 trajectories first, 30 later"). Gated pipelines (tier-1 gate, measured costs) wasted a few % of their compute; new projects that launched before measuring wasted about half of theirs in the first two days. [general guidance from the campaign accounting, Nov 2026; the sheet itself used 20–22 Nov 2026 in two projects]
- **Scheduled audits.** At each milestone, run independent read-only audits without waiting to be asked: an all-jobs audit across projects (idle, silent, duplicate, dropped-model jobs) and a methods audit against the skills (sub-agents; every finding verified against the files before acting). Most hung-job and wrong-orbital losses were found only by audits. Before calling a phase complete, run a **goal audit**: the user's goal sentence checked item by item (done / right phase or model / gap → action / who decides), with the skill gates as criteria. [validated 22 Nov 2026, a hydrated transition-metal anion project] → [agent_conduct_checklist.md](agent_conduct_checklist.md) §9
- **Audit completeness before declaring done.** Compare the delays simulated, the delays with an observable, and those in the maps; list the gaps that no queued job will fill. On 16 Nov, 15 trajectories each lacked 1–6 delays that no job would have computed.

## Ensemble design
- **Initial conditions:** Wigner sampling of the ground state. The excitation is modelled from the *measured pump spectrum* and the computed transition dipoles (importance weights w = p_exc / p_sampling), with orientations sampled for the photoselection.
  - Report the effective sample size N_eff from the weights.
- **Coherent broadband launch (when the pulse bandwidth spans the state spacing):** a broadband few-fs pump prepares a superposition of the bright states, not a single state. The initial state is SHARC's own step-0 wavefunction; verify it. A narrow-band pump over states a few tenths of an eV apart prepares single states: launch each trajectory in one state, weighted by the pump spectrum. [validated; narrow-band case: a thio-nucleobase project, Nov 2026]
- **State set:** from the pump-window populations plus one buffer state ([benchmarking_and_smoke_tests.md](benchmarking_and_smoke_tests.md) §B #12).
- **Size:** estimate from the target observable: σ per trajectory / √N_eff. Once the statistical error is well below the measured uncertainty, the *systematics* dominate (spectral broadening, energy shifts), and more trajectories do not help.
- **Statistics:** bootstrap over trajectories (and over sweeps for the measurement). Run leave-one-out tests. Compare per-time vs fixed-set averages.

## Monitoring production
- **Energy guard.** Stop a trajectory when the total energy drifts beyond a window. SHARC's defaults: window 0.2 eV, step 0.1 eV, kinetic/potential steps 0.7 eV, hop 1.0 eV. The published range is 0.2–0.5 eV.
  - If the drift is understood (smooth, from a force term the code omits) and the stops bias the late-time ensemble, relax the window for *all* trajectories and report both. Here 0.4 eV was chosen; the drift was traced to the omitted d(SOC)/dR and NAC force terms, which predicted each trajectory's drift rate.
- **QM-failure remedies, automatic:**
  - CASPT2 linear dependence → larger threshold;
  - MCLR not converged → looser thresholds (2e-4, then 1e-3);
  - RASSCF oscillation → level shift 1.5, then 3.0, with no quasi-Newton and 600 iterations.

  A trajectory that fails twice at the same step is *paused* (data kept, used up to there). Do not blindly retry a deterministic failure.
- **Cluster-side monitoring** (status from files without a Slurm client, stalls, preemption, core caps, completeness audit, finalize): see the cluster gates in [hpc-s3df](../../hpc-s3df/SKILL.md).

## Analysis order
1. Per-trajectory figures (the same layout for every trajectory), then the ensemble.
2. Measured data exactly as the experimentalists processed and displayed them.
3. Onset/rise fits with the same model and window for measured and computed traces.
4. Orientation scenarios. Show only pump ∥ probe (the experiment) in final figures; use the others internally.
5. Physical interpretation: what the observable measures, via validated decompositions, densities, ELF basins and unpaired electrons. Write it in a `physics.md` next to the figures.
