# Running trajectories: output quirks, watchdog, restarts, QM failures, live deployment

Status tags as in bugs_and_patched_binary.md. For the Slurm side (dependencies, resume, requeue between accounts, the core guard) see [hpc-s3df](../../hpc-s3df/SKILL.md).

## output.dat / output.lis quirks [validated]
- **The step-0 "overlap matrix" is a placeholder** (all 123). Skip it in continuity checks.
- **From step 1 on**, use the smallest singular value of the raw step overlap S in QM.out: ≪ 1 means a state left the computed manifold. The copy in output.dat is already orthonormalised (always 1.000). [corrected 21 Nov 2026, Example E]
- **`ezero 0` overflows** the Epot/Etot columns in output.lis (`****`). Set `ezero` to the initial ground-state energy, or compute Etot = ½Σmv² + E_active from output.dat.
- **H in output.dat** is the MCH Hamiltonian minus ezero, and the diag energies are its eigenvalues.
- **Phases:** with `coupling overlap`, output.dat holds the raw QM phases.

## Robust running [mock-tested with a fake sharc.x; in production 13–16 Nov 2026]
- **Process group:** start sharc.x with `setsid`, so a stalled QM call can be killed together with its children.
- **Watchdog:** if no `output.*` / `QM.log` changes for 60 min (a step normally takes ~3–4 min), kill the run and continue from the restart files (insert `restart` at the top of the input).
  - Set the stall limit to ~4× the longest normal step (20 min for ≤ 5 min XMS steps). With a 60 min limit, an ALASKA hang cost 45 min. [validated 18 Nov 2026, Example E]
- **Crashes** are retried the same way.
  - **The same step failing twice is deterministic.** Write STOPPED.json (T_use = that step) and exit 0, so the dependent observable jobs (`afterok`) still run. Otherwise `resume` would resubmit forever.
- **Signal exits** (rc ≥ 128 without a stall: scancel or the time limit) end the job without a retry.
- **Keep the failing QM output.** SHARC_MOLCAS runs OpenMolcas in node-local scratch, which is wiped when the job ends. Before retrying, copy every job's MOLCAS.out/err/input that lacks "Happy landing" into the trajectory (`prep/qm_failure_*`). Without that, the cause of a QM crash cannot be known.
- **After ANY restart** (watchdog, extend, resume, requeue, preemption), the unpatched SHARC 4.1 stops requesting dipoles. Use the patched binary and run `dm_check.py` (bugs_and_patched_binary.md).
- **Moving a running trajectory** to another account or partition: `scontrol requeuehold`, update, `scontrol release`. It resumes from `restart/`. Requeue right after a step was written. Requeue truncates the job's `.out` log. [validated 16 Nov 2026]
- **Lock against duplicates:** the dynamics job keeps a `.running_job` lock checked against squeue, so a duplicate exits non-zero and its dependants are cancelled.
- **Preemption cancels, it does not requeue** (on the preemptable pool; hpc-s3df). The trajectory keeps its `restart/` files and continues when resubmitted: declare trajectory stages `restart = resume` in `config/stages.ini` and let `auqjob resume` resubmit PREEMPTED / TIMEOUT / exit-75 jobs (never exit 4). The bundled runner (`scripts/run_trajectory.slurm`) sources the job wrapper when `AUQ_JOB_SH` is set (heartbeat, progress, end record) and keeps its own SHARC-aware watchdog; `hpc-s3df/scripts/auqjob/templates/sharc_trajectory.slurm` is the alternative that uses `auq_run` (USR1, stall, resume) directly.

## QM failures near dissociation: the interface wrapper [validated 13–14 Nov 2026]
The OpenMolcas side (which module, which message, which remedy) is in ../../openmolcas/references/convergence_remedies.md.
- **Summary:**
  - CASPT2 gradient "Colossal value detected in SIGMA" → `THRESHOLD` ×10 ladder;
  - MCLR stuck → explicit `&MCLR THREshold` 2e-4 → 1e-3;
  - RASSCF oscillation → `LEVShift` 1.5 → 3.0 + `NOQUne` + `ITERations` 600,100 (damps, often too slowly), then a restart of that &RASSCF from its own last iterate with default settings [validated 20 Nov 2026, Example E: converged after the first level failed again].
  - **The restarted iterate may land on another SA solution** (a single-step energy jump of ~0.1 eV in that trajectory). The energy guard must catch it: after any remedy, check energy continuity at the step it fixed.
  - Late MCLR failures after a bond fission had no remedy in one ensemble and ended many trajectories; count them per product channel (energy_guard_and_ensembles.md).
- **SHARC_MOLCAS's own code-96 loop reruns the identical input.** Only a wrapper that edits `MOLCAS.input` between runs helps. Implement it as a subclass of SHARC_MOLCAS (`run_program` override) and leave SHARC's file untouched: shipped as `patches/sharc/SHARC_MOLCAS_remedies.py` (each applied remedy is logged in `prep/qm_remedies.txt`).
- **Deploying to running trajectories:** SHARC executes `QM/runQM.sh` at every step, so switching what that file calls changes the interface of running trajectories from their next step, without a restart.
  - Use an atomic replace (`sed -i` on `runQM.sh`, or write a new wrapper file and `os.replace` it). The runner's `QM_WRAPPER=<path>` does the `sed -i` swap in `QM/runQM.sh`, which keeps the execute bit.
- **Keep the execute bit.** `os.replace` of a freshly written file installs mode 644, and `runQM.sh` executes the wrapper directly.
  - In production, the 2.5 min until the chmod cost two trajectories a "Permission denied" twice, and they paused.
  - Correct order: write the new file, `shutil.copymode(old, new)`, `os.replace`, then verify `ls -l` and one import in a trajectory's QM directory.
- **The QM run script's environment:** pymolcas is a Python script; under SHARC_MOLCAS it runs with whatever `python3` is first on PATH. Put the OpenMolcas environment's `bin` (the Python with `pyparsing`) first in the run script, or every QM call dies within seconds and all `afterok` dependants never start. Test the run script once by hand on a compute node. [validated 20 Nov 2026, thio-nucleobase project]
- **Two kinds of stop:**
  - a trajectory stopped by repeated QM failures may be continued (the project launcher's `extend <dir> <tmax>`: edit `tmax`, insert `restart`, resubmit) once the cause is fixed;
  - an energy-guard stop is final, except that `extend` re-admits guard stops whose data pass the current (relaxed) limits (`scripts/traj_guard.py --recheck`).
- **Remedies exhausted:** a failure that survives every rerun level at the same step twice is deterministic. Don't recommend extending it (the project status tool's `remedies_exhausted()`: pattern, not shipped); use its data up to there.

## Extending and capping trajectories [validated]
- **Extending:** with fixed-step velocity Verlet, the simulation time comes from the input's `tmax`, not the restart file. So `extend` = edit `tmax` + insert `restart`, and unprotect a finalized directory deliberately.
- **Long extensions keep the production time step.** A larger step to save cost (e.g. 2 fs instead of 0.2 fs) breaks energy conservation (X–H periods are ~10 fs) and state tracking in near-degenerate dissociation limits, and mixes two protocols in one trajectory. [validated 17 Nov 2026: extension to several hundred fs at the production step]
- **Auto-extend helper for long campaigns** [validated 17 Nov 2026]: a background loop (started from `commandNOW.sh`, pid file, own log) that every ~30 min
  - extends each listed trajectory as soon as the launcher accepts it (the launcher refuses while observable jobs are still queued);
  - runs the resume step (`auqjob resume` with the job layer; rate-limited, e.g. at most every 6 h) when an extended trajectory stops writing for > 2 h without finishing or pausing (e.g. the job time limit);
  - exits by itself when every target is reached or paused. Say in the `commandNOW.sh` header how to stop it.
- **Per-trajectory `tmax`:** under a core cap, give not-yet-started trajectories the `tmax` the main observable needs (e.g. 60 fs instead of 150 fs), and extend them later.
  - Edit only inputs with no `output.lis` yet.
  - The final completion time is the same, and the first answer comes about a day earlier.
- **Before extending far, estimate who will get there** [validated 18 Nov 2026]:
  - Count the stops (deterministic QM failures, guard stops) per fs of trajectory time beyond the current end, and project each running trajectory's survival (exponential, with the rate's Poisson uncertainty).
  - In one ensemble the rate rose ~5× once the fragments separated: half of 20 extensions stopped within ~60 fs. The per-time floor (20) could then never be met past the first stop, so the planned long extensions could not deliver an ensemble.
  - Report the expected end of the ensemble for each floor (e.g. 10, 5, 3) and let the user choose the floor and the extension length.
- **Capping running trajectories** [validated 18 Nov 2026]: SHARC reads `tmax` only at start, so lowering it does not stop a running job.
  - Put a time cap into a check the running job already calls (the in-run energy guard): at the cap it writes the stop record, the job ends SHARC normally, and the observable jobs chained `afterok` still run up to T_use. A `scancel` would block them.
  - Make it continuable: `extend` lifts the stop, and a lifted cap stop is not applied again.
  - The guard's exit code stops the trajectory, so a failing cap check must never stop: catch every error. Test the new guard read-only on every trajectory (same energy verdicts), and on copies (cap, lift, broken config). Then install code and config atomically (temp file + rename).
- **An old-protocol trajectory** (e.g. the smoke test before a settings change) can keep running for its own interest. **Never mix it into the ensemble average.**

## Ground-state continuation after internal conversion [validated 18–21 Nov 2026, Example E]
- **HANDOFF.json** holds the geometry, velocities, masses, the MCH S₀ energy and Etot of the hand-off step.
- **BOMD:** velocity Verlet with the same dt; Epot = E_DFT(t) − E_DFT(t_h) + Epot_SHARC(t_h); a 0.2 eV guard and ⟨S²⟩ logged over the segment; the restart state written atomically every step.
- **Same job:** the S₀ part runs right after SHARC stops. A resubmission resumes it, and a larger end time extends a finished segment (self-test: extension = continuous run).
- **Report:** hand-off times and gaps, the fraction handed off, and the functional with its known bias.

## Disk during the run [validated]
- **The per-step SHARC JobIph** is ~5.5 MB per step for a 9-state SO-XMS-CASPT2. Prune it during the run: keep the last 3 steps plus the observable steps until they are copied.
- **The launcher** checks free space (≈ 3 GB per running trajectory for 150 fs). See ../../hpc-s3df/references/environment_storage_testing.md.
- **Decide before launch which wavefunctions the analysis needs.**
  - Densities asked for after launch needed JobIph files the runner had already pruned.
  - Have the prune step move a snapshot set into `snap/` (every 4th step up to step 400, then every 10th). A keeper copies them from jobs already running.
- **Lost frames:** recompute them by chained single points along output.dat (guess = the previous accepted frame). Accept a frame only if its energies equal SHARC's H diagonal to 1e-5 Eₕ; otherwise refine step by step. ~1 min per frame on 4 cores. [validated 19 Nov 2026, Example E]

## What looks like a bug but is not [validated 14 Nov 2026]
- **A population "jump" in a channel-grouped plot** at the passage through a 2–5 meV SO crossing between two states that sit on a group boundary.
  - Check that the sum of the two states is smooth. If it is, there is no error.
  - Contrast this with the step 0 → 1 trap (step0_step1_checks.md), where the jump happens at the first step and the MCH populations stay smooth.
