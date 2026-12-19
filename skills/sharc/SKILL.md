---
name: sharc
description: SHARC 4.1 surface-hopping dynamics with OpenMolcas (SHARC_MOLCAS) and strong spin-orbit coupling on S3DF. Covers Wigner initial conditions, a coherent broadband launch from a measured pump spectrum (or a single-state start for narrow-band pumps), state-set sizing from the pump window, importance-sampled ensembles, the validated keyword set, time-step errors at hops, QM/MM and point-charge setups including LVC/MM (SHARC_QMMM + SHARC_LVC + SHARC_OPENMM: multipole fits, the multipole-rotation and OpenMM gradient-only fixes), the SHARC 4.1 bugs (uninitialized army_ants/phase_correction_algo; restarts drop the dipoles) and the patched binary, step-0 sign/rephase and step-0-to-1 checks, the in-run energy guard and drift interpretation, watchdog/restart/QM-failure handling, per-time vs fixed-set ensemble averages, PES plotting rules and the leaving-fragment convention. Bundled: the energy guard with ground-state hand-off, step-0/1, restart.ctrl and stale-dipole checks, a trajectory runner with job-layer (auqjob) hooks and a mock test, and the SHARC 4.1 patch series with a build script and a QM remedy interface. Use it to set up, launch, check, extend or analyse SHARC trajectories, or when populations jump, hops never happen, sharc.x hangs or dipoles go stale.
---
# SHARC: surface hopping with spin–orbit coupling and a coherent launch

Lessons from AUQChem's production trajectory campaigns (among them Example C, a thio-nucleobase and a hydrated transition-metal anion), plus tests on SHARC's own LVC/SOC model.
- Software: upstream SHARC 4.1 (tested at commit ec7ae737) + the patch series in [patches/sharc/](../../patches/sharc/README.md) (GPL-3.0), run as `$SHARC_X`; the checks and the runner are in `scripts/` (Scripts below).
- Agent conduct around launches (gate tables, no launch request before the launch gate, cancel dropped models' jobs, bounded waits): [qc-workflow agent_conduct_checklist.md](../qc-workflow/references/agent_conduct_checklist.md).

**Acronyms:**
- MCH: spin-free (molecular Coulomb Hamiltonian) basis.
- diag: the spin–orbit eigenbasis SHARC hops in.
- NAC: nonadiabatic coupling.
- EDC: energy-based decoherence.
- LVC: linear vibronic coupling test model.
- T_use: the last good time of a trajectory.
- IC: initial condition.
- IRF: instrument response function.

**Status tags:**
- **[validated <date>]**: production data.
- **[test-model]**: LVC model.
- **[sandbox-tested] / [mock]**: fake programs.
- **[pending]**: not yet confirmed.

## When to use / when not
- **Use:**
  - SHARC_MOLCAS trajectories: setup, initial conditions, coherent launch, keywords;
  - checks at step 0/1, monitoring, restarts and extensions, QM-failure handling;
  - ensemble statistics, PES/trajectory plots.
- **Not here:**
  - OpenMolcas inputs and convergence remedies: [openmolcas](../openmolcas/SKILL.md);
  - the X-ray observable along trajectories: [xray-spectroscopy](../xray-spectroscopy/SKILL.md);
  - Slurm, pools, core cap, storage: [hpc-s3df](../hpc-s3df/SKILL.md);
  - choosing surface hopping vs wavepacket methods: [qc-workflow](../qc-workflow/SKILL.md), [mctdh](../mctdh/SKILL.md).

## Golden rules
1. **SHARC 4.1 gfortran builds: run the patched sharc.x (`$SHARC_X`; patches in `patches/sharc/`)** unless `sharc_ctrl_check.py` shows a newer upstream fixed it. The gfortran build reads uninitialized `army_ants`, which ≠ 0 means no hopping (13/20 trajectories), and `phase_correction_algo`, which gives no phase correction or Zhou's endless loop.
   - Check `restart.ctrl` after step 0 (`sharc_ctrl_check.py`). [validated 13 Nov 2026]
2. **After ANY restart** (extend, resume, watchdog, requeue, preemption), unpatched SHARC 4.1 stops requesting dipoles: `calc_dipole` is not in `restart.ctrl`. Dynamics are fine, but dipole observables are stale.
   - Use the patched `restart.f90` (`patches/sharc/0003-…`); `dm_check.py` lists the affected steps. [validated 16 Nov 2026]
3. **Validated default production set** (strong-SOC bond fission; change it after an LVC keyword test): `surf sharc`, `coupling overlap`, 25 substeps, 0.2 fs, `nogradcorrect`, `grad_all`, `ekincorrect parallel_enac`, EDC 0.1.
   - **Never `gradcorrect tdm`** with near-degenerate SO states: 27–70 eV/Å force spikes. [validated 13 Nov 2026]
   - **Weak SOC (3d metals, ≲ 50 meV) with exactly uncoupled degenerate manifolds: `surf mch`.** The diagonal representation hopped into empty, uncoupled states and EDC drained the population after them (spurious ISC 0.14 vs 0.01). **Run `hop_consistency.py` on the first chunk of every ensemble** (FAIL > 5 % of hops into states with < 5 % population). [validated 4 Dec 2026, LVC ensemble, 2 × 300 trajectories]
4. **Test new keyword combinations on the LVC/SOC model with the patched binary.** Projected rescaling vectors and tdm + parallel_vel segfault. LVC proves only that a combination *runs*. [test-model]
5. **Strong SOC:** start with `state k diag` (sampled from |c_k|²). After step 0, absorb the XMS sign flips and the zheev phases, then rerun step 0 once.
   - Uncorrected overlap with the prepared state: 0.13. [validated 12 Nov 2026]
6. **Samestep start: step 1 must use step 0's own states.** Save `JobIph.0` in the wrapper.
   - Guard every trajectory with `check_step1.py` (|H₁ − S†H₀S| < 0.1 eV, stop on FAIL). [validated 13 Nov 2026]
7. **Before trusting a launch, plot the ensemble group populations over the first steps.** A jump within 0.2 fs is a bug, not physics.
8. **Energy guard in every run:** `diagnostics.py` criteria → `STOPPED.json` with T_use.
   - A guard stop is final; a QM-failure stop is continuable once fixed; a failure that survives every remedy twice is deterministic. [validated 13–15 Nov 2026]
   - **Decide before production what an excited-state solution switch does** (a single step of 0.1–0.5 eV, e.g. after ring opening): stop, or absorb.
     - An absorbing guard can be identical to the stopping one until that trips. If the trip is in an excited state, it sets aside single steps > 50 meV and applies the limit to the remaining drift; one step > 1.5 eV still stops.
     - A trip on S₀ stays the S₀ hand-off (rule 13). Record each frozen stop so both versions stay reproducible. [validated 20–21 Nov 2026, case-studies Example C: 7 of 30 trajectories]
9. **Smooth drift vs a jump at a hop.** Smooth drift with `nogradcorrect` = the missing NAC term + dSOC/dR (in no SHARC 4.1 force); a smaller time step removes ≲ 10 % of it. Report it under two energy windows, with N(t). [validated 14 Nov 2026]
   - **A jump right after a hop can be a time-step error.** A deterministic jump of a few tenths of an eV one step after a hop (at 0.5 fs) survived identical reruns and another `ekincorrect` choice, and vanished when the same IC was rerun at 0.25 fs. Before blaming the electronic structure, rerun the hop from the same IC at half the step and close a per-step work–energy balance (work W = Σ m (Δv/Δt)·Δx from output.dat vs −ΔEpot; it closed to a few meV per step everywhere else). [validated 21 Nov 2026, thio-nucleobase project; production step halved]
10. **Pump energy shift δ:** take it from a least-squares overlay of the pumped band, never from a band maximum. A neighbouring band hijacked the maximum. [validated 12 Nov 2026]
11. **Keep the failing QM outputs** before any retry. Deploy wrapper changes through `runQM.sh` atomically, **keeping the execute bit**. [validated 13–14 Nov 2026]
12. **Plot trajectories on their own state energies.** If symmetry-equivalent groups can leave, label them by fate (decided at the end) and draw the leaving one on the same side. [validated / convention 14 Nov 2026]
13. **Hot ground state after internal conversion: hand off, don't patch.**
   - A Rydberg orbital needed at FC can leave the SA space once a bond has broken. All states then jump together within ~10 fs of reaching S₀.
   - Rule: on S₀ with S₁ − S₀ > 1 eV for 10 steps, stop SHARC and continue on S₀ by broken-symmetry UKS BOMD in the same job. Etot stays continuous through a constant offset; no hops back.
   - A guard trip or a QM failure on S₀ also hands off, at T_use. Rescaling velocities hides the error.
   - → running_restarts_and_qm_failures.md; the functional gate: ../pyscf/references/recipes_validated_here.md §9. [validated 18–21 Nov 2026, Example C]

## Standard procedure
1. **Binary.** Build `$SHARC_X` with `patches/sharc/build_sharc_patched.sh` (or point to a patched build); source SHARC's own `bin/sharcvars.sh` (upstream file). Run the LVC recipe with the production keywords.
   - SHARC 4.1's Python interfaces (its LVC and MOLCAS interfaces, …) import pyscf, numba, sympy and more: give them their own Python environment, and test pyscf on a compute node first (AVX-512 builds crash on Zen2/Zen3, pyscf skill). [reported 18 Dec 2026 by a group site, ETH Euler]
   - Gate: hops occur; `army_ants`/`phase_correction_algo` = 0; Etot window < 0.05 eV; reruns bit-identical.
2. **Initial conditions.** Molden frequencies → `wigner.py` → single points at every geometry (from the FC orbitals) → UV spectrum → δ from a band-shape fit.
   - Gate: overlay plot inspected; δ physically sensible.
   - **Size the state set from the pump-window populations:** every state the pump populates plus one buffer state above the highest one (the pump window populated higher states than a handoff assumed). [validated 20 Nov 2026, thio-nucleobase project]
3. **Launch per IC.** Default: a coherent superposition c_k ∝ ⟨k|ε·μ|0⟩ √I(ω_k − δ), written in the MCH basis, when the pump bandwidth covers the spacing of the pumped states (few-fs pulse). When it does not (narrow-band pump, bright states many bandwidths apart), start in one state drawn from the pump window. Print the population per state. → initial_conditions_and_coherent_launch.md
   - Gate: populations look like the pumped band, not like one edge state.
4. **Ensemble book** (the project's `ensemble_setup.py`: pattern, not shipped): geometries ∝ p̄, random ε, weight p_exc/p̄.
   - Gate: mean weight ≈ 1; effective sample size reported.
5. **Step 0.** Samestep seed → step 0 → `check_step0.py` (`--fix`, ≤ 2 rewrites) + `sharc_ctrl_check.py` (`run_trajectory.slurm` runs both and reruns step 0 itself).
   - Gate: overlap with the prepared state 1.000000.
6. **Step 1.** `check_step1.py`.
   - Gate: PASS (residual typically < 20 meV).
7. **Smoke test.** One trajectory to the observable's window (plus 3–4 short ones), through the readiness gate (`auqjob status` gate PASS, [hpc-s3df](../hpc-s3df/SKILL.md)).
   - **Dynamics gate (blocks the launch):** step 0 = prepared, step 1 PASS, |ΔEtot| < 0.2 eV, overlap continuity, and a clean first hop (rule 9).
   - **Probe gate (blocks the analysis):** observable mapping OK at every delay. It blocks the launch too unless geometry + JobMix are kept at every observable step, so the probe can be redone offline. [validated 22 Nov 2026, thio-nucleobase project: a probe-mapping fix came after the launch, from kept files]
   - Scientific gates: [qc-workflow](../qc-workflow/SKILL.md). Report them as a gate table; ask for the production launch only once the dynamics gate has passed ([agent_conduct_checklist.md](../qc-workflow/references/agent_conduct_checklist.md)).
8. **Ensemble launch** (`auqjob submit <trajectory stage>`, stage `restart = resume`; preemption on the preemptable pool cancels the job, so `auqjob resume` resubmits it). Within the first hour, check the step-1 PASS lines and the populations at t = 0⁺. When a model or setting is dropped, cancel its running and queued trajectories at once.
9. **Monitor.** Energy guard (`traj_guard.py`, every poll of the runner), watchdog, QM-failure reruns, `dm_check.py` after every restart. Cluster gates: [hpc-s3df](../hpc-s3df/SKILL.md).
10. **Analyse.** T_use per trajectory; per-time and fixed-set averages; N(t); bootstrap; both energy windows; check that early-cut trajectories are not special, with the stop class (QM failure / guard / cap) counted per product channel (late failures can be channel-biased); interpretation heuristics in energy_guard_and_ensembles.md.

## Pitfalls
- **`state m mch` with strong SOC** can start on an unpopulated diag state.
- **Under `surf mch`, `state k diag` is read as MCH state k**; and a model change reorders the diag states (a +0.4 eV shift turned "diag 40" into a sextet). Recompute launch indices by overlap for every variant. → keywords_and_lvc_tests.md
- **MCH indices are not characters** (energy-ordered per multiplicity): group populations by projection on a diabatic or character basis, never by MCH index. → energy_guard_and_ensembles.md
- **`ekincorrect parallel_enac` gives NaN velocities after a hop between M_S components** of one spin-free state (zero effective NAC): 2 of 300 trajectories. Loaders must cut at the first non-finite record.
- **Disk:** 76 states → output.dat ~1.6 MB per record, restart.traj ~58 MB; 300 concurrent runs filled a 100 GB scratch quota. Estimate the peak and gzip in the job.
- **The step-0 overlap in output.dat is a placeholder** (all 123). From step 1 on, use the smallest singular value of the *raw* step overlap (QM.out; next line).
- **The overlaps in output.dat are already orthonormalised.** Their smallest singular value was 1.000000 at every step of three trajectories (2,663 steps), even across a 0.5 eV SA solution switch; QM.out's raw wfoverlap matrix gave 0.995. Take manifold closure from QM.out's raw S, and detect solution switches by energy continuity. [validated 21 Nov 2026, Example C]
- **`ezero 0`** overflows output.lis energies (`****`). Set ezero, or compute Etot from output.dat.
- **The input's printlevel is ignored on restart** (edit line 1 of `restart.ctrl`). Extending means editing `tmax`, which is read from the input, not the restart.
- **SHARC_MOLCAS keeps OpenMolcas output only in node scratch.** A failed QM job is unexplainable unless copied out.
- **SHARC_MOLCAS's own code-96 retry** reruns the identical input. Build the remedy ladder into the wrapper before production (`patches/sharc/SHARC_MOLCAS_remedies.py`; openmolcas convergence_remedies): it lost 3 of 30 trajectories to recoverable MCLR/RASSCF failures. [validated 20 Nov 2026]
- **SHARC 4.1 SHARC_MOLCAS with OpenMolcas v26.06: every NACDR request dies (IndexError).**
  - `_get_overlaps` expects a `++` line after "OVERLAP MATRIX FOR THE ORIGINAL STATES", but v26.06 ends that block with `--- Stop Module`. Fix it in a subclass: read numeric lines until the first non-numeric one (done in `patches/sharc/SHARC_MOLCAS_remedies.py`).
  - Smoke tests must request `H` explicitly (SOC requested it implicitly before). SHARC's NAC sign is opposite to the overlap-derived one, so compare magnitudes. [validated 17 Nov 2026, Example C]
- **`os.replace` of a new wrapper** installs mode 644: "Permission denied" in running trajectories.
- **No relativity key in the SHARC_MOLCAS template.** DKH2 comes only automatically with an ANO-RCC basis; with cc-pVxZ the dynamics Hamiltonian has no DKH even if the static benchmarks had it. Benchmark the Hamiltonian as SHARC runs it, and calibrate a per-snapshot probe on that Hamiltonian: a static (DKH) probe shift does not transfer (the bridge core energies came out eV-scale lower). [validated 20–21 Nov 2026, thio-nucleobase project]
- **pymolcas under SHARC_MOLCAS needs the OpenMolcas Python environment's `bin` on PATH** in the QM run script; otherwise every QM call dies within seconds (missing `pyparsing`). [validated 20 Nov 2026]
- **Solvated systems (SHARC_QMMM, point charges):** the subtractive scheme needs zero MM charges on the QM atoms; finite-difference-test the point-charge gradients once. → keywords_and_lvc_tests.md, [environment_embedding_and_anions.md](../qc-workflow/references/environment_embedding_and_anions.md)
- **LVC/MM (an LVC model in a moving MM solvent: SHARC_QMMM + SHARC_LVC multipolar fits + SHARC_OPENMM):**
  - apply the overlay patches: the quadrupole-rotation bug (P2), and the OpenMM crash at the first hop (P4);
  - dipoles × −1 in the template (P1);
  - use `nowrite_restart_files` with sharc.x patch 0004, and patch 0005 (P6: SOC hops without a coupling vector ended in NaN);
  - build a two-layer droplet in the LVC reference frame, equilibrated with the ground-state fits;
  - pass the single-point, FD and ground-state-control gates.

  → keywords_and_lvc_tests.md "LVC/MM", bugs_and_patched_binary.md
- **A plain "no SOC sign change" test** gives false alarms (3 % of steps): MCH swaps are legitimate.
- **A grouped-population jump** at a 2–5 meV SO crossing on a group boundary is physics, if the pair sum is smooth.
- **Interim ensembles** built from trajectories that paused or stopped are biased. Say so.
- **Survivorship:** per-time means jump when a heavy trajectory ends. Always show N(t).
- **Old-protocol trajectories** are never mixed into the ensemble average.
- **A rigid cut plotted against a spectator distance** is not the surface of a dissociating trajectory. Never plot a mean energy vs a mean coordinate.
- **Reading the SHARC manual on S3DF:** zlib-decompress the PDF streams (no pdftotext).

## Scripts [tested 23 Nov 2026: selftests + mock runner]
Usage, options, exit codes and regressions: [references/scripts_sharc.md](references/scripts_sharc.md). Every script has a `selftest` (no SHARC, no cluster); the SHARC file I/O is the shared `lib/auqlib/sharc_io.py`.
- [scripts/run_trajectory.slurm](scripts/run_trajectory.slurm): the runner: lock, restart insertion, `setsid`, start checks (ctrl, step 0 with rephase + rerun, step 1), guard every poll, ground-state hand-off (`HANDOFF_CMD`), JobIph pruning, stall watchdog, kept QM failures, same step failing twice → STOPPED, `QM_WRAPPER` swap; job-layer hooks when `AUQ_JOB_SH` is set; exit codes 0/3/4/75. Test: `tests/test_runner_mock.sh` (fake sharc.x; 5 cases under the real auqjob wrapper). Alternative: adopt `hpc-s3df/scripts/auqjob/templates/sharc_trajectory.slurm`.
- [scripts/traj_guard.py](scripts/traj_guard.py): energy guard with the `diagnostics.py` criteria (Etot step 0.1, window 0.2, Ekin/Epot 0.7, hop 1.0 eV, non-finite), `--stop`, `--recheck`, `--time-cap`, optional hand-off `--handoff GAP,N`.
- [scripts/check_step0.py](scripts/check_step0.py), [scripts/check_step1.py](scripts/check_step1.py): step 0 = prepared states up to signs (`--fix` rewrites coeff); step 1 |H₁ − S†H₀S| < 0.1 eV.
- [scripts/sharc_ctrl_check.py](scripts/sharc_ctrl_check.py), [scripts/dm_check.py](scripts/dm_check.py): uninitialised `restart.ctrl` fields; stale-dipole steps (`--step K` → exit 3).
- [scripts/hop_consistency.py](scripts/hop_consistency.py): ensemble gate, fraction of hops into states with < 5 % population in the hopping representation (0 PASS, 1 FAIL, 3 no data); needs only SHARC's outputs.
- [patches/sharc/](../../patches/sharc/README.md) (GPL-3.0): `series` 0001 (LP-ZPE restart write), 0002 (wfoverlap Perl ≥ 5.18), 0003 (army_ants/phase_correction_algo defaults, Zhou cap, calc_dipole after restart); `build_sharc_patched.sh`; `SHARC_MOLCAS_remedies.py` (v26.06 overlap parser, remedy ladder, samestep JobIph save).
- **Tests to run before production:**
  - finish → DONE.json;
  - resubmit → no-op;
  - extend `tmax` → the restart reproduces a continuous run bit for bit;
  - a broken trajectory → guard stop.
- **Strict bash:** under `set -euo pipefail`, two things exit the job: a `kill` of an already finished process, and an `ls` with no match inside a pipe. Guard both with `|| true`.

## References in this skill
- [references/bugs_and_patched_binary.md](references/bugs_and_patched_binary.md): uninitialized fields, the restart/dipole bug, the patch, its validation, rescue, debugging.
- [references/keywords_and_lvc_tests.md](references/keywords_and_lvc_tests.md): the recommended set and why, tdm failure, segfault table, LVC recipe, SHARC_LVC production (representation, launch, NaN, output cadence, disk), step cost.
- [references/initial_conditions_and_coherent_launch.md](references/initial_conditions_and_coherent_launch.md): Wigner, pump shift, pump model, diag start, importance sampling.
- [references/step0_step1_checks.md](references/step0_step1_checks.md): the samestep trick, sign recovery, the step 0 → 1 trap, diagnosis recipe.
- [references/running_restarts_and_qm_failures.md](references/running_restarts_and_qm_failures.md): output quirks, watchdog, restarts, QM wrapper deployment, extend/cap, disk.
- [references/energy_guard_and_ensembles.md](references/energy_guard_and_ensembles.md): guard criteria, literature windows, drift analysis, per-time vs fixed set, reporting.
- [references/pes_and_plotting_conventions.md](references/pes_and_plotting_conventions.md): PES rules, rigid scans, movies, motion analysis, equivalent leaving groups.

## Related skills
- [qc-workflow](../qc-workflow/SKILL.md): staged plan, scientific gates, smoke-test protocol.
- [openmolcas](../openmolcas/SKILL.md): the electronic structure under SHARC_MOLCAS, convergence remedies, RASSI ordering/phases.
- [xray-spectroscopy](../xray-spectroscopy/SKILL.md): K-edge observables from SHARC wavepackets, orientation, density/ELF.
- [hpc-s3df](../hpc-s3df/SKILL.md): launch/status, cluster gates, core guard, requeue/move, storage.
- [case-studies](../case-studies/SKILL.md): worked examples with pipelines, failures and fixes (Example C: a SHARC trajectory campaign).
- [mctdh](../mctdh/SKILL.md), [pyscf](../pyscf/SKILL.md), [ukrmolplus](../ukrmolplus/SKILL.md): other dynamics and electronic-structure routes.
