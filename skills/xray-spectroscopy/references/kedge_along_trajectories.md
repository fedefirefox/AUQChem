# Core-level (K- and L-edge) absorption of a SHARC wavepacket, every femtosecond

The recipe was built for a carbon K-edge and ported unchanged to the S L1/L2,3 edges of a thio-nucleobase (only the RAS1 orbitals and the probe virtuals change). L-edge specifics (spin-orbit, lifetimes, RIXS/PFY, ionisation edges): [ledge_rixs_pfy.md](ledge_rixs_pfy.md).

Status tags:
- **[validated <date>]**: ran on production data.
- **[mock]**: tested on mock or pseudo-trajectories only.
- **[pending]**: not yet confirmed in production.

Implementation (bundled; usage and pitfalls in [scripts_xray.md](scripts_xray.md)):
- `scripts/xas_bridge.py`: snapshots (`from-traj`, `from-qm`), stage A/B inputs, `analyze` (signed, gated mapping; `compute_bridge` is a pure function), `spectrum`; unit tests in `xas_bridge.py selftest`.
- `scripts/run_bridge_xas.sh`: one snapshot (delay) per call, with an owner lock; `scripts/csf_map.py`: CSF maps for the CI-overlap mapping.
- `scripts/assemble_xas.py`: static fit, maps and traces.
- Shared code: `lib/auqlib/sharc_io.py` (ordering, SHARC readers, stale-DM detection, `recover_signs`), `molcas_h5.py` (RASSI reader), `xas_math.py` (absorption algebra).

## Why a bridge is needed [validated]
SHARC propagates in XMS-CASPT2 (JobMix) states with arbitrary phases. Core-hole states need a different RAS partition, and RASSI cannot mix partitions (../../openmolcas/references/rassi_data_and_checks.md). So every snapshot runs:
1. **Stage A (CAS′ bridge):**
   - CAS′ = CASSCF CI-only in the JobMix orbitals;
   - RASSI `STOVerlaps` gives W = ⟨CAS′|MIX⟩;
   - RASSI `SPINORBIT` over CAS′ gives the properties (dipoles, SOC);
   - `TRD1` gives the (transition) densities for charges and densities on grids.
2. **Stage B (core hole):**
   - move the core orbital to RAS1;
   - VAL = CI-only valence states in that partition;
   - core states via `HEXS` (relaxed with `SUPSYM`, or CI-only);
   - RASSI `SPINORBIT` over VAL + CORE.
3. **Mapping:**
   - recover SHARC's phases p from dipole/SOC sign edges (`recover_signs`);
   - match VAL ↔ CAS′ (default: Löwdin-orthonormalised CI-vector overlaps, below; fallback: a signed permutation from dipoles and energies);
   - build the SHARC SO eigenstates in VAL components, X = Tc·(p·V);
   - compute the core–valence transition dipoles t_fk.
4. **Gate per snapshot: `mapping_ok`.**
   - Required: dipole/SOC residuals < tol, W orthonormal, mapped states normalized, no mixed core/valence SO states; with the overlap mapping, the smallest singular value of ⟨VAL|CAS′⟩ > 0.9 per multiplicity.
   - At the FC point all 5 method variants passed, with residuals ~10⁻⁴.
   - **A delay that fails the mapping is excluded from the maps.**

## VAL ↔ CAS′ by CI-vector overlaps, not by a permutation [validated 22 Nov 2026, a thio-nucleobase project at the S L-edges]
- **What happened:** the probe's RAS3 virtuals (needed to reproduce the measured ground-state band) add a small RAS3 admixture to the valence states. At the first real trajectory geometry two near-degenerate VAL states came back as a **rotation** of the CAS′ pair by tens of degrees, not a swap; the signed-permutation mapping (Hungarian on dipoles/energies) then failed its residual gate although the states were the same. Later along the trajectory a RAS3-type valence state entered the root window and pushed a dynamics state out.
- **The rule:**
  - compute ⟨VAL_k|CAS′_j⟩ directly from the CI vectors: VAL uses the CAS′ orbitals, and the CAS′ CSFs are the VAL CSFs with RAS1 full, RAS3 empty and the same RAS2 step vector, so the overlap is a sum over matched CSFs. The CSF index map depends only on the probe space (electrons, RAS sizes, spin), so build it once per set-up (single-root runs with `PRWF 0.0`) and store it;
  - map with the Löwdin-orthonormalised overlap U = u vᵀ (from the SVD), |MIX⟩ = Σ_k (U W)_ki |VAL_k⟩; this handles rotations as well as swaps;
  - gate: smallest singular value > 0.9 per multiplicity; keep the dipole residual as a diagnostic;
  - compute **2 extra valence roots per multiplicity** and keep the ones with the largest projection Σ_j |⟨VAL_k|CAS′_j⟩|² (drop intruders with a small CAS′ projection); record which were dropped.
- Unit test: a planted permutation must give identical spectra, a few-% noisy overlap must still pass.

## Ordering and phases [validated]
- **Spin components.** SHARC orders them (mult, M_S ascending, state); MOLCAS/RASSI orders them (JobIph, state, M_S descending). A pure permutation (`sharc_perm`), no phase factors.
- **Phases.** With `coupling overlap`, output.dat holds the raw QM phases, so recover them at every snapshot.
- **Missing dipoles after a SHARC restart** (the calc_dipole bug, ../../sharc/references/bugs_and_patched_binary.md): `xas_bridge.py from-traj` marks such steps `dm_stale` (the same test as `sharc/scripts/dm_check.py`), and `analyze` then uses SOC-only sign recovery, with a SOC residual tolerance of 0.02. [validated 16 Nov 2026; bundled tool regression 23 Nov 2026]
- **Complex SO amplitudes need U^H.** This OpenMolcas build stores `SOS_COEFFICIENTS` as U^H; reading it as Uᵀ gives the right |μ| and f (the SF dipoles are real) but conjugated phases, which corrupts the coherence part of the impulsive probe. Detect the convention (`auqlib.molcas_h5` does, by the H_SO residual), do not assume it. [validated 23 Nov 2026, 344-SF/976-SO production RASSI: residual 3.8e-14 vs 8e-5 with Uᵀ]
- **Check SO oscillator strengths against the log in RASSI's file order.** Re-sorting by energy permutes Kramers/M_S partners and looks like a 1600× error. [validated 23 Nov 2026, printed f reproduced to 5e-9 on 114,982 SO pairs]

## The spectrum [validated]
- **Impulsive probe of the wavepacket Σ_k d_k|k⟩:**

  A(ω) = −Im Σ_f S_f Σ_l d_l* t_fl* / (ω − ω_fl + iγ) · ω, with S_f = Σ_k d_k t_fk.

  - The k = l terms are the **population** part; the rest is the **coherence** part. Store ΔA full / pop / coherence.
- **Probe polarization:**
  - isotropic = the average over x, y, z;
  - "parallel" = the probe dipoles projected on the trajectory's pump ε;
  - perpendicular = (3·iso − par)/2 (orientation_and_polarization.md).
- **Broadening:** a Lorentzian for the core-hole lifetime (C 1s: 0.10 eV FWHM) plus a Gaussian fitted to the measured static spectrum (fits_onsets_and_experiment.md).
  - **No temporal broadening in the computed probe.** Convolve with the IRF only for comparisons (onsets, final figure).
  - A second, narrower Gaussian (e.g. 0.3 eV) shows the line motion in a final figure.
- **Scale:** computed ΔA is per excited molecule. Window traces: one least-squares factor **per window** (sweep-SEM weighted, never sign-flipping); maps and delay-window spectra: **one** factor and a stated colour limit (figures_and_deliverables.md). Absolute ΔOD would need the excitation fraction and the density; the scale-free excitation-fraction test of fits_onsets_and_experiment.md checks whether the per-window factors are consistent.
- **Ground-state reference of ΔA:** the S₀ spectrum at each trajectory's *own start geometry*. After weighting, that is the photoselected bleach. Keep the Wigner-ensemble pump-off spectrum as an alternative reference.
  - **It matters in a window that holds both an S₀ line and an excited-state line.** For one trajectory, the two cancelled with the matched reference but looked clearly positive with the ensemble reference.
  - Report onsets only for windows that rise with the expected sign; mark the others n/a.
- **Use the calculation-scale line energies with the calculation grid.** Mixing in the shifted energies gave a 4–15 % mismatch in labelled-part decompositions.
- **The bleach is the full S₀ spectrum at t = 0**, not the S₀ amplitude left in the wavepacket.
- **An active-state K-edge estimator as a cross-check** of the wavepacket probe above. [pending]

## Choosing and costing the probe before the arrays [validated 20–22 Nov 2026, a thio-nucleobase project at the S L1 and L2,3 edges, unless tagged]
- **Cost test first.** What happened: full spin-orbit RASSI probes over a few tens of spin-free states took > 1 h per snapshot on one core even for the smallest edge, ~95 % of it in the SO RASSI; every L2,3 probe of the first batch hit its 8 h limit, and a dozen full-SO probes ran into 8–12 h limits (≈ 1–2k core-h lost). The rule:
  - run the **smallest real snapshot** once (and the full-SO variant, if you plan one) and record per-stage times;
  - budget = per-snapshot cost × number of snapshots (× variants), which must fit the time limit and the allocation **with a 3× margin**; otherwise choose a cheaper probe before submitting;
  - one tier-1 dynamics step does not time the probe: they are different calculations.
- **Cheaper probes that were validated:**
  - **RASSI `EJOB` in stage B** instead of a RASSI-computed Hamiltonian (the VAL and CORE roots are already eigenstates of their CI problems; only the tiny VAL–CORE mixing is lost): one snapshot's stage-B RASSI went from ~1.5 h to a few minutes, with lines identical and f within 0.1 % against the computed Hamiltonian on the same JobIphs. Details: ../../openmolcas/references/rassi_data_and_checks.md.
  - **Spin-free probe + atomic 2p SO model** for L2,3 (and any 2p edge whose SO splitting is essentially atomic): compute the spin-free core lines, then split each line into 2p₃/₂ with weight 2/3 at E_SF − Δ_SO/3 and 2p₁/₂ with weight 1/3 at E_SF + 2Δ_SO/3 (statistical ratio, atomic splitting Δ_SO from an atomic SOC benchmark; for coherences use √weight × t). Validated against full SO at one geometry: the calibration shift agreed to ~20 meV and the lines to ~0.1 eV, at a small fraction of the cost. The full-SO L₂/L₃ branching was not statistical: state that the model fixes it at 2 : 1. Spin-free L1 (2s) probes: measure the SO effect per state on a few snapshots and report it as a systematic.
  - Valence-only **SUBSets** in RASSI shorten the print loops only; all pairs are still computed (openmolcas rassi_data_and_checks.md).
- **RAS3 / probe virtuals by character, not orbital energy.** What happened: the "lowest three" virtuals had almost no weight on the probed atom and missed the σ* of its bond, so a line came out eV off and the first batch of L-edge results was not used; a set chosen by character (the σ* of the probed atom + the X–H σ* that carry the measured ground-state band) reproduced the band spacing. Rules:
  - pick virtuals by atomic population and character, and rerun the ground-state gate (static spectrum vs measurement) after **any** probe change;
  - a per-snapshot reselection (e.g. "the n most S-rich virtuals") can change composition along a trajectory and make spectral jumps: fix the set, or record it per snapshot and check for jumps;
  - more virtuals are not automatically better: one larger set reproduced one band but contaminated a near-degenerate valence pair (mapping failure), which the extra-root rule above then fixed.
- **Core roots for excited-state finals.** Size the number of core roots at FC so that the lines of every **excited** state (not only S₀) cover the measured window; S₀-only sizing left the upper part of an excited-state window empty.
- **One Hamiltonian for bridge and dynamics.** SHARC_MOLCAS has no DKH template key, so the dynamics ran without DKH (with RICD). Stage A and B then ran with the dynamics Hamiltonian (no DKH, RICD in &GATEWAY), and their core lines came out a couple of eV away from the static (DKH) probe: **calibrate the bridge separately; never reuse a static probe's shift**.
- **Label valence states through the XMS rotation.** A probe that labels valence states by RASSCF energy order while the dynamics uses XMS-CASPT2 states produced apparent multi-fold intensity changes that were a label swap; build t_fk = Σ_i U_ik t_fi with the XMS rotation U ("in terms of the input states").

## Rates, timing, robustness [validated 12–16 Nov 2026]
- **Timing** (31 delays on 8 cores): stage A ~1 min (max 1.4), stage B ~3 min (max 4.1).
- **Hangs:** 2 of 31 delays hung (once in A, once in B), both twice. A 15 min `MOLCAS_TIMEOUT` is safe, and it cuts a stall from 16 to 4 core-h.
- **Reports tolerate missing delays.** Status counts "report done with ≥ 90 % of inputs" as DONE; otherwise it would send the user back to relaunch a whole stage.
- **Finalizing at ≥ 90 % can freeze gaps** [validated 19–20 Nov 2026]. Trajectories were finalized (write-protected) while their last K-edge tasks still ran or had just been killed by the stall timeout. About 1.7 % of all delays then had no spectrum and no queued job to fill them.
  - After the run, audit every simulated delay against its result file. Classify the missing ones: no directory, stage A only, stage B started but cut, stale lock.
  - "No result after 900 s (stalled) - killed (attempt 2 of 2)" for every delay of one array task points to a slow node, not to the chemistry. Refill with `xas <traj> --reopen` (missing delays only, re-finalized afterwards).
  - One refill recovered more than half of the gaps. Delays that fail a second time are likely deterministic: stop there, the analysis skips them.
- **Queue size:** one task per delay would mean ~7,500 array tasks for 50 trajectories. Use 16 tasks per trajectory instead, each a stride of delays (`SNAP_STRIDE`/`SNAP_LAST` via `--export`). A failed delay doesn't stop the loop.
- **Declare the per-delay arrays in `config/stages.ini` with `restart = rerun`** (a delay is cheap and idempotent, so preemption or requeue only reruns it). `auqjob submit` chunks them at the site's MaxArraySize; do not add a `%N` throttle under the core guard (it fights the guard's release logic): [hpc-s3df auqjob.md](../../hpc-s3df/references/auqjob.md). [general guidance; mechanics tested on mock Slurm 23 Nov 2026]
- **Per-delay lock** [validated 16 Nov 2026]. Interim and final arrays of the same trajectory once computed the same delay at the same time and crashed each other.
  - Fix: an mkdir lock `.lock_<variant>` per delay, swapped in atomically so that running jobs were not disturbed.
  - The lock stores its owner's `SLURM_JOB_ID` and is honoured only while that job runs, so a requeued task takes over its own delay.
- **Restartable per-delay jobs:** they skip finished delays and steps not yet written. So interim runs on *running* trajectories (the project's `xas <traj>` stage; `--reopen` if the trajectory is already DONE) cost no extra core-hours, because the final job skips them.
  - Why they are needed: K-edge arrays chained `afterok` on the dynamics hide running trajectories for days (../../hpc-s3df/references/launch_status_design.md).
- **Interim figure refresh:** `assemble_xas.py --contiguous` plus the charges/ELF chain on a login node, ~20 min per 100 delays.
- **Storage:** prune each snapshot right after its analysis (81 → 12 MB). Keep only what the analysis reads, and strip unused RASSI datasets.
- **Re-plot without recomputing** after a display change: `assemble_xas.py plot --traj … --variant …` redraws from `xas_<v>.npz`. `assemble_xas.py traj` would rebuild from snapshots that the storage step may already have archived.
- **Ensemble averages must align delays:** a trajectory with a stalled delay has a shorter time axis. Interpolate every trajectory onto the common 1 fs grid (the project's results layer, pattern, not shipped); never truncate by index.
- **Build the ensemble K-edge from the subset that has spectra, and say so in the label.** A helper that added the K-edge only when *all* members had spectra silently dropped those panels.

## Testing before production [validated on pseudo-trajectories]
- **Unit tests:** ordering, synthetic mapping, absorption algebra, RasOrb format (`xas_bridge.py selftest`, `lib/auqlib/*.py selftest`).
- **Pseudo-trajectory:** real FC/Wigner snapshots, each with its own pump-prepared superposition evolved as U e^{−iEt} Uᴴ c₀. It exercises every file format and code path before any real trajectory exists.
- **Mock trajectories** for the notebook (a notebook builder with a headless `--run`; pattern, not shipped).

## Is the probe the limiting error? A separate probe-level benchmark [validated 18 Nov 2026]
- **Symptoms that point at the probe rather than the dynamics:** ground-state lines too close together, a fitted broadening stuck at its upper bound, a missing Rydberg-region feature, and a bleach/absorption intensity ratio that forces one factor per window.
- **Design:** fixed geometries (the S₀ minimum against the measured pump-off spectrum; one dissociated snapshot for the radical's excited-state absorption), one change at a time:
  - L0 = the production probe, as the driver check;
  - L1 = + (X)MS-RASPT2 for valence and core states (RASSI `EJOB` on the JobMix files; `FROZen` set explicitly, the 1s active in RAS1; imaginary shift);
  - L2 = a bigger carbon basis (maximal ANO-RCC contraction, orbitals from EXPBAS) **with RAS3 virtuals**;
  - L3 = both.
- **Diffuse functions alone do nothing for Rydberg finals if RAS3 is empty:** the 1s electron can only go into the valence active orbitals. Add RAS3 virtuals selected by C/H (and ghost) character.
- **Analysis without the trajectory mapping:** the valence and core SO states of each RASSI. Validate this standalone path on the production RASSI first (it reproduced the production core energies exactly and the intensities within 0.1 %), then write the production `result.npz` format so that the production fit to the measured static spectrum applies unchanged.
- **Observables:** shift, width, R² and line spacing of the static fit; the excited-state-absorption peak over the S₀ main-line peak at the same broadening, relative to L0.
- **Outcome in one project:**
  - Neither PT2 on the core states nor the bigger basis moved the ground-state line spacing or freed the broadening from its bound.
  - Neither changed the excited-state-absorption/bleach ratio enough to explain the per-window factors: PT2 by about 1 %, the basis in the wrong direction. So that mismatch is not the probe level.
  - The bigger basis with RAS3 virtuals did produce the missing above-edge band.
  - Cost: 8 jobs on 16 cores each, from minutes (L0) to ~13 h (PT2 at the dissociated geometry, where the core RASSCF needed ~50 iterations).
- **Run the report on the finished levels as they come in** (it skips missing ones): the ground-state answers arrived a day before the slowest PT2 job.
