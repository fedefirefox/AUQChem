# SHARC scripts shipped with the skill (AUQChem 1.0)

All in `skills/sharc/scripts/`, Python 3.8+ with numpy only. Every script has a `selftest` that runs in seconds
without SHARC, OpenMolcas or a cluster (`tests/run_all.sh --only sharc_`). The SHARC patches and the QM interface
subclass are in `patches/sharc/` (GPL-3.0-or-later, see its [README](../../../patches/sharc/README.md)).

**Shared library.** The SHARC file I/O is one module, `lib/auqlib/sharc_io.py` (merged in 1.0 with the X-ray
bridge's copy): SHARC ↔ MOLCAS spin-component ordering, QM.in / QM.out / output.dat / output.lis readers and the
writers used by the tests and mocks, stale-DM detection (`stale_dm_steps`), sign recovery
`recover_signs(n, edges, roots=(0,))` → `(p, worst, missing, components)` and `c_mch = U c_diag` per step. The
scripts import it with the plugin's lib-path convention (`<plugin root>/lib`, or `$AUQ_LIB`).
`scripts/sharc_io.py` is a thin compatibility shim (re-exports the library) kept because `run_trajectory.slurm`
imports `sharc_io` from `SHARC_TOOLS`; the runner exports `AUQ_LIB=$SHARC_TOOLS/../../../lib` when that exists.
**When the tools are copied elsewhere** (e.g. a project's `tools/`), set `AUQ_LIB=<plugin root>/lib`.

| Script | Purpose | Usage | Self-test |
|---|---|---|---|
| `traj_guard.py` | energy guard (diagnostics.py criteria), optional ground-state hand-off, time cap, `--stop`, `--recheck` | `traj_guard.py --traj DIR [--limits JSON] [--handoff 1.0,10] [--time-cap FS]` | 18 synthetic cases |
| `sharc_ctrl_check.py` | `restart.ctrl` check for the SHARC 4.1 uninitialised `army_ants` / `phase_correction_algo` | `sharc_ctrl_check.py --traj DIR` (0 ok, 1 bad, 2 not yet) | 6 synthetic files |
| `check_step0.py` | step-0 states = prepared states up to signs; step-0 wavefunction = prepared superposition; `--fix` rewrites `coeff` in SHARC's diagonal basis | `check_step0.py --traj DIR [--fix]` (0 PASS, 1 FAIL, 2 FIXED, 3 not yet) | sign flips, phase mismatch, fix + rerun, wrong states |
| `check_step1.py` | first step: off-diagonal max \|H₁ − S†H₀S\| < 0.1 eV | `check_step1.py --traj DIR` (0, 1, 3) | consistent, scrambled, one step |
| `dm_check.py` | steps without a computed dipole matrix (restart bug of unpatched 4.1) | `dm_check.py --traj DIR [--every N]`, `--step K` → exit 3 | stale copy with sign flips |
| `hop_consistency.py` | ensemble gate: hops into states holding < `--thr` population in the hopping representation (`surf` read from `input`; coefficients from data_extractor, paired by time) | `hop_consistency.py --traj DIR [DIR ...] [--thr 0.05] [--max-frac 0.05] [--rep auto\|diag\|mch] [--json F]` (0 PASS, 1 FAIL, 3 no data) | consistent hops, hop into an empty state, MCH run, time pairing |
| `sharc_io.py` | compatibility shim for `lib/auqlib/sharc_io.py` (readers/writers: `output.lis` (overflow → nan), `output.dat`, `QM.out`, `QM.in`; SHARC ↔ MOLCAS permutation; stale DM; sign recovery) | `from auqlib import sharc_io` | the library selftest (round trips, permutation, signs, components, stale DM) |
| `run_trajectory.slurm` | the trajectory runner template (lock, restart insertion, `setsid`, start checks, guard, hand-off, pruning, watchdog, kept QM failures, deterministic-failure stop, job-layer hooks) | `sbatch --array=1-N run_trajectory.slurm` or `bash run_trajectory.slurm <traj>` | `tests/test_runner_mock.sh`: 25 checks with a fake `sharc.x` (5 under the real job wrapper) |
| `tests/mock_sharc.py` | fake `sharc.x` used by the runner test | — | — |

## traj_guard.py: criteria and outputs
- Limits (eV): `etot_step 0.1` (per-step jump), `etot_window 0.2` (max − min since step 0, so the drift from t0 is
  ≤ 0.2), `ekin_step 0.7` and `epot_step 0.7` (steps without a hop: a kinetic-energy jump at conserved Etot is a force
  spike the total energy hides), `hop_energy 1.0` (|ΔEpot| in a hop), non-finite values (`*****` overflow fields are
  read as nan, not skipped). The optional `etot_drift` is the older single rule |Etot(t) − Etot(0)|.
- Override with `--limits '{"etot_window": 0.4}'` (or a JSON file) or `--etot-window 0.4`. Relaxing a limit applies
  to the whole ensemble; `--recheck` then tells which stopped trajectories pass the new limits and may be extended.
- `T_use_fs` (= `usable_until_fs`) is the last step before the first violation; every kept frame passes every check.
- Hand-off (off by default): `--handoff GAP,N`, i.e. on MCH state `--handoff-state` (1 = S0) with
  E_MCH[1] − E_MCH[0] > GAP for N consecutive steps, writes `HANDOFF.json` with geometry and velocities (a.u.) and
  exits 2. A guard trip or `--stop` on that state also writes the hand-off at T_use.
- Regression (23 Nov 2026), read-only on production data:
  - 50 SOC trajectories with the production limits (window 0.4): no energy stop, the same as the production guard.
  - 26 hand-off trajectories of a singlet ensemble with that project's rule (drift 0.2, `--handoff 1.0,10`):
    21 hand-off steps identical. The other 5 are by design: 4 were continued past the frozen guard by a later
    switch-tolerant variant (not shipped), and 1 was a QM-failure `--stop`.

## hop_consistency.py: validation [4 Dec 2026, read-only on production data]
Two LVC ensembles of a 3d-metal complex (76 SO states, 50 fs, the same launches in both representations), default
thresholds (population < 0.05, FAIL above 5 % of hops):

| Set | Hops | Into empty states | Gate |
|---|---|---|---|
| diagonal representation, full model (200 trajectories) | 3,291 | 12.3 % | FAIL |
| diagonal representation, couplings × 0.7 (100) | — | 10.5 % | FAIL |
| MCH representation, full model (200) | — | 2.5 % | PASS |
| MCH representation, couplings × 0.7 (100) | — | 2.6 % | PASS |

The failing sets carried a spurious spin-manifold population of 0.14 at 50 fs (MCH: 0.01). Run the gate on the first
chunk of an ensemble; an 8-trajectory smoke set did not show the artefact clearly.

## run_trajectory.slurm: environment and hooks
Required `SHARC_X`. Optional: `PY`, `SHARC_TOOLS` (default: the script's folder, else `$PROJ/tools`), `AUQ_LIB` (default `$SHARC_TOOLS/../../../lib` when present), `AUQ_COMMON`,
`TRAJ_LIST`, `SCRATCH_ROOT`, `STALL_MIN` (45) / `STALL_SEC`, `POLL_SEC` (60), `KILL_GRACE` (30), `MAX_ATTEMPTS` (4),
`KEEP_JOBIPH` (3), `SNAP_EVERY`, `PRUNE_CMD`, `STEP0_CHECK` / `STEP1_CHECK` (`auto|on|off`; `auto` = when
`prep/QM.out` exists), `STEP0_MAX_FIX` (2), `GUARD_ARGS`, `HANDOFF_CMD`, `QM_WRAPPER`.

What it does:
- **Start checks:** `sharc_ctrl_check.py` once `restart.ctrl` exists, then `check_step0.py` and `check_step1.py`.
  A run that ends between two polls is checked too.
- **Step-0 rephase:** stop SHARC, archive the check, remove the outputs, restore `prep/restart_seed/` and rerun
  step 0. This happens at most `STEP0_MAX_FIX` times.
- **Deterministic failures:** the same last step failing twice calls `traj_guard.py --stop`, which writes
  STOPPED.json; the data are kept. The OpenMolcas outputs without "Happy landing" are copied from the scratch into
  `prep/qm_failure_*`.
- **Job layer:** if `AUQ_JOB_SH` (set by `auqjob submit`; `AUQJOB_SH` is accepted too) points at the hpc-s3df wrapper
  `auqjob_job.sh`, the runner sources it and calls `auq_begin` first (strict mode, cd to the submit directory,
  `run/<key>.json`, heartbeat). It then calls `auq_progress <step> <nsteps> "SHARC step"` at each new step and at the
  end, and `auq_end <rc> sharc-<done|stopped|handoff|failed-deterministic|retryable|...>` from its EXIT trap.
  `AUQ_PGID` is set to SHARC's process group, so the wrapper's TERM handler stops SHARC. The runner keeps its own
  SHARC-aware watchdog (restart from the restart files) and does not use `auq_run`. Each call is guarded by a `type`
  check, so the runner behaves the same without the wrapper. Under `auqjob submit`, declare the trajectory stage
  `restart = resume`: preemption on the preemptable pool cancels the job and `auqjob resume` resubmits it. To have
  the wrapper supervise SHARC itself (`auq_run`: USR1 at the time limit, progress-based stall, resume), adopt
  `skills/hpc-s3df/scripts/auqjob/templates/sharc_trajectory.slurm` instead.
- **Exit codes** (those of the job layer):
  - 0: final (DONE.json, STOPPED.json, or the hand-off command finished);
  - 3: no trajectory input;
  - 4: deterministic (bad `restart.ctrl`, step-0/1 FAIL, crash before any restart file);
  - 75: retryable (signal or time limit, or repeated failures with restart files: resubmit);
  - 1: duplicate job (the lock is held by a live job).

## Interpretation notes
- STOPPED.json is final for SHARC. HANDOFF.json sends every resubmission to `HANDOFF_CMD`, never back to SHARC.
- DONE.json is written only when t ≥ tmax − dt/2. SHARC exiting 0 earlier counts as a failure of that step.
- A signal exit (scancel, time limit, preemption) leaves everything in place: resubmit to continue.
  After a restart with an unpatched binary, run `dm_check.py`.
