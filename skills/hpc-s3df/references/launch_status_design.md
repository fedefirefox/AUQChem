# Stages, status, commandNOW: pipelines a collaborator can run alone

Status tags as in slurm_accounts_and_moves.md. Implementation: `auqjob` ([auqjob.md](auqjob.md)): the manifest
`config/stages.ini` replaces per-project `launch.sh` case blocks, `auqjob status` replaces per-project status scripts,
`auqjob cmdnow` writes the commandNOW. A project keeps only thin phase helpers and its science (gates, analysis).

## The user-facing contract [validated 12-14 Nov 2026]
- **A few commands with automatic chaining:** `auqjob submit <stage>` (dependencies from `after =`), `auqjob status`,
  `auqjob resume`, plus project phase helpers if they add value (e.g. `./launch.sh trajectories N` calling submit).
- **Docs are plain how-tos:** `TO_LAUNCH.md` (how to run, failure table), `QUICKSTART.md` ("what to type now", a
  table of every `Next:` line status can print), `commandNOW.sh` for any multi-step action.
- **No "send me / tell me / I will check" steps.** It must be clear what is done, running, failed and missing, and
  every failure message says what to do. Prefer automatic settings to manual decisions.
  - A 10-stage manual TO_LAUNCH.md with "tell me when stage N is done" was rejected.
  - Back-to-back submissions without dependencies ran stages before the build existed.
- **Before building anything:** plan first on new problems, and review the existing folder content.
- **Reporting:** lead with the answer and the one command to run. When the user pastes shell output, restate what it
  shows, then act. If the user is also waiting on an operational step, answer that first.

## Stages [validated; auqjob mock 23 Nov 2026]
- **One section per stage** in `config/stages.ini`: script, resources, `est_h`/`phases`, `restart`, `prio`, units
  (`array =` task list or `units =`), `marker`, `progress` + `stall_min`, `gate`, `after`, `version`/`retired`.
- **Dependencies:** `after = <stage>:ok` (afterok, for inputs) or `:any` (afterany, for reports that check their
  inputs themselves); always `--kill-on-invalid-dep=yes`. Submit refuses a dependency whose job already failed
  (`DEP-DEAD`; `--ignore-dead-deps` or `--after none`, logged).
- **Do not wire dependants to a choice whose benchmark has not finished** (an active space later rejected took its
  dependants with it): submit the dependants after the decision.
- **Fail fast:** every sbatch output must be a numeric id, else "SUBMISSION FAILED" (submit checks it).
- **Ledger:** every submission is a line of `logs/jobs.jsonl` (written by submit only). Status considers the latest
  record per unit, so old failures don't show as FAILED.
- **Idempotent stages:** each script skips finished work (its marker) and checks inputs (`auq_need` -> exit 3).
  **An old marker is not evidence:** a fallback that ran in diverged orbitals still printed "Happy landing" and would
  have been reused; move a failed run directory aside before resubmitting, and gate on the numbers, not the line.
- **Unique scratch and checkpoint names per task variant** (`$SLURM_TMPDIR/auq_<key>`): shared names crashed three
  tasks of one array.
- **A fallback inside the same job never runs if the first attempt eats the wall time:** cap the first attempt below
  the limit, or make the fallback its own stage.
- **Deferred launch:** if a prerequisite is still queued, `after =` handles it; the user never waits and retries.
- **Write-protect** generated scripts (commandNOW is 555). A pasted line starting with `>` once truncated a launcher
  twice; tell users to press Ctrl-C at a `>` continuation prompt.
- **Count cores with `squeue -r`.** Otherwise a pending array is one line. [validated 18 Nov 2026]

## Status: three columns, flags, one Next: line [validated; auqjob mock 23 Nov 2026]
- **sched** (squeue/sacct, or the snapshot with its age), **run** (heartbeat age, progress i/n, end record), and
  **result** (marker + gate PASS/FAIL) are separate. "Done" = marker AND gate PASS (or `gate = none`). Counts read
  "exited 0 = N, gate PASS = M, gate FAIL = F, gate not needed = G (`gate = none`), no gate = K"; an exit code or a fresh log is never "done".
  - A status that called jobs RUNNING because a lock was refreshed reported hung jobs as "wrapping up"; a "13 of 16
    done" counted landings of wrong-physics runs. Both are why the columns are separate.
- **Flags with the exact action:** `HUNG-AFTER-DONE` (marker present, job still RUNNING past `grace_min`),
  `STALLED`, `HEARTBEAT-LOST`, `DUPLICATE`, `PREEMPTED-NOT-RESUBMITTED`, `RESUMABLE`, `FAILED`, `DEP-DEAD`,
  `SUPERSEDED`, `OLD-VERSION-LIVE`, `WILL-TIMEOUT` (elapsed / i x n > limit), `UNBUDGETED`, `GUARD-DOWN`,
  `CMDNOW-PENDING`, `CLAIM-MISMATCH` (audit), `UNTRACKED`.
- **Name the stop class** of every ended unit from sacct State and the end record: PREEMPTED, TIMEOUT, a deterministic
  failure (exit 4), a guard or energy-guard stop, a stall. A preemption was once explained as a "time limit".
- **A report done with >= 90 % of its inputs** may count as done if its gate says so; otherwise status sends the user
  back to relaunch a whole stage for one stalled geometry.
- **`remedies_exhausted`-type rules** stay in the project's gate: a deterministic QM failure (same step twice after
  every remedy) is exit 4 and is never resubmitted by `resume`.

## Stall and failure detection [validated / mock]
- **Inside the job** (`auq_run`): progress-based stall (no change of the declared progress files for `stall_min`) ->
  TERM the process group, KILL after a grace; finish-hang check (marker present but the program still alive after
  `grace_min` -> ended as done); deadline file; USR1 near the time limit -> exit 75. **Never SIGSTOP.** An external
  watcher that SIGSTOPped a timeout wrapper died, and finished runs then sat on their cores for a day.
- **Fixed timeouts only for short stages** (~10-20x the normal time of a per-snapshot step). For long PT2-type runs
  a stall timeout shorter than the Slurm limit killed a run that had solved all its states (~70 h lost): use a
  progress-based stall (OpenMolcas `.status` files) or none.
- **Every stage needs progress evidence**, not only dynamics: a task silent for > 1 day on 16 cores was found only by
  an accounting audit. SHARC_MOLCAS writes `QM.log` only at start and end: use the "Starting job ... at <time>" stamp
  (> 30 min with no QM.out = stalled).
- **Never-started or held array tasks:** missing logs below the highest started index (slurm_accounts_and_moves.md).
- **Status without a Slurm client** comes from the newest snapshot (relay mode); `auqjob snapshot` is the read-only
  command, and every commandNOW ends with one.
- **Stale prepared inputs:** when an upstream result is redone or a setting changes, compare every prepared unit's
  inputs with the current values and print `Outdated: ...` with the exact commands; guard deletions on outputs
  (`test ! -e output.dat && rm -rf ...`). Never continue stale inputs.

## Slurm copies batch scripts at submission [validated 13-14 Nov 2026]
- **The batch script is frozen when you submit, but the tools it calls are read at run time.** Logic that may change
  (analysis, remedies, guards) belongs in code the job reads at run time.
- **Hooking a new analysis into already-queued jobs:** call it from a tool that job already runs, guarded by
  try/except so it can't break the original output.
- **Running SHARC trajectories** read `QM/runQM.sh` at every step; switching it atomically changes their QM interface
  from the next step (../../sharc/references/running_restarts_and_qm_failures.md).
- **Defaults in the batch script follow the submission time:** a raised end time reached only later jobs. Record the
  change time, list the older jobs, keep a repeatable extension step; better, a config file read at run time.
  [validated 19-20 Nov 2026, Example C]
- **Ending runs early by decision:** a commandNOW that cancels by task id (guarded) and writes a marker per unit
  (last time, job, reason); loaders report the status and keep every step. [validated 21 Nov 2026, Example C]

## afterok chains hide running work [validated 14 Nov 2026]
- **Problem:** per-trajectory observable arrays with `afterok:<dynamics job>` run only when that trajectory ends,
  after days. Until then the ensemble figures contain only trajectories that paused or stopped early.
- **Remedy:** restartable per-delay jobs (skip finished delays and steps not yet written) and interim jobs on running
  trajectories. No extra core-hours: the final job skips what is done.
- **Guard the archiving/protect step** so it finalizes only complete units; interim jobs on a finalized unit then fail
  harmlessly with PermissionError.
- **A gap finder in the project:** per unfinished trajectory, the simulated delays without an observable; submit
  interim jobs only above a threshold. [validated 17 Nov 2026]
- **A preempted or cancelled dynamics job kills its `afterok` array** (`--kill-on-invalid-dep`): `auqjob resume`
  resubmits both (it rewires DEP-DEAD dependants).
- **"Spectra done" must count valid delays** (validity flag) against simulated ones, not "a map exists".

## Re-processing must not undo rescues [validated 17 Nov 2026]
- A per-delay rescue flag decided only for delays not yet marked OK was lost on every second pass (about 290 delays
  dropped; two trajectories looked complete at half their length). **Rule:** decide such flags from the data at every
  pass, never from the previous result; audit valid-delay counts after any rescue tool.

## Strict-mode bash traps [validated]
- `n=$(cat maybe_missing | wc -l)` under `set -euo pipefail` kills the job: `n=0; [[ -f f ]] && n=$(wc -l < f)`.
- Under `set -e`, capture tool failures with `( ... ) || rc=$?`.
- Mock tests source the same strict header as production (`auqjob_job.sh` sets it in `auq_begin`).
- **Never edit a running bash script in place** (`open(p,'w')` and `sed -i` keep the inode; bash reads on at its old
  byte offset). Write a new file and `mv` it over: running shells keep the old inode. Four snapshots died with garbled
  lines when this rule was broken once more. [validated 15-22 Nov 2026]

## commandNOW: one live, versioned, run-once script per project [validated 13-22 Nov; auqjob mock 23 Nov 2026]
- **Batch every action of a check-in into one commandNOW** (the relay of human actions was the largest human time
  cost: ~100 round trips). `auqjob cmdnow new "<why>"`, `add -- auqjob ...` per action, `finalize`.
- **What finalize guarantees:** version vN monotonic in `logs/commandNOW.d/` (never overwritten), header with
  why/what/cost/expiry and the ledger hash it was planned against; refuses without Slurm, when vN already ran
  (`--again`), after expiry (`--force-expired`), when superseded by v(N+1), and while another runs (flock); body only
  guarded `auqjob` calls (raw shell only with `--raw`, logged); stops at the first failing action (`vN.partial`);
  ends with a read-only snapshot, tees `vN.log`, touches `vN.done`.
  - The same commandNOW ran twice and duplicated two jobs; two live copies in two folders ("run only one of the
    two") confused a later session; an older commandNOW ran instead of the new one. These are the reasons.
- **Cancels are guarded by id + name + state** (`auqjob cancel <id> --name <name>`) and belong inside the commandNOW
  that motivates them (the user's rule), never in a separate step.
- **Verify the user's "done"** from `vN.done`, the ledger and the snapshot before reporting.

## Long ensembles: cumulative, resumable, protected [sandbox-tested 12 Nov; production 13-16 Nov 2026]
- **Finalize each unit** at the end of its last job (`auqjob finalize <unit dir>`): DONE.json with completeness and
  checksums, a tar.gz of the small results in `_archive/` (never overwritten; a second run gets `_2`), `chmod a-w`.
  Launch, job and prepare scripts refuse DONE directories; extensions unprotect deliberately (`--unprotect`, logged).
- **`auqjob resume`** classifies from the ledger + scheduler: preempted, timed out with a restartable class, exit 75
  -> resubmit; exit 4 -> never; it refuses without a scheduler view rather than guessing and double-submitting.
- **No overwrites:** new members are numbered from max(existing index, bookkeeping) + 1; bookkeeping JSON via tmp +
  rename; the dynamics job keeps a lock checked against squeue, so a duplicate exits and its dependants are cancelled.
- **Retire, don't delete:** bugged runs go to `_retired/<name>_<reason>`; the owner deletes later.

## Auditing the queue for useless jobs, across projects [validated 18 Nov 2026]
- **`auqjob audit --all-projects --to-cmdnow`** at each milestone (and before saying "nothing to do"): it joins the
  ledgers of all registered projects with the queue and drafts the guarded actions.
- **Typical useless jobs:** a held backup whose release condition can never come true; `afterok` dependants of a
  superseded or failed chain (`DEP-DEAD`); a duplicate report job (`DUPLICATE`); live jobs of a dropped model
  (`SUPERSEDED` after `auqjob retire`: at every model decision cancel the running and queued jobs of the dropped
  model; about 1k core-h ran after one such decision).
- **"Needed but stuck" is its own class** (ready for days because its associations are full): report it and offer
  a `guard first` or a release-order change; don't cancel it.
- **Check running jobs from their files, not from squeue:** OpenMolcas `.status` files update while the main log stays
  buffered for hours; compare progress (state i of N) with the wall time (`WILL-TIMEOUT`).

## Size jobs from measured CPU efficiency, not from habit [validated 23 Nov 2026, a hydrated transition-metal anion project]
- **Measure it:** `sacct -j <ids> -n -o JobID,NCPUS,Elapsed,TotalCPU` on the `.batch` steps (with `-X`, TotalCPU reads 0). Efficiency = TotalCPU / (NCPUS × Elapsed). For a running job, `ps -o time,etime` on the node gives the same.
- **Seen with OpenMolcas (MKL + OpenMP, no MPI), 16 threads:**

  | Step | Efficiency | Action taken |
  |---|---|---|
  | XMS/SS-CASPT2 in C1 with point charges (no symmetry) | 8–13 % (1.3–2.2 busy cores) | moved to 4 cores / 24 GB. By Amdahl, from the measured CPU time, that costs ≤ 6 % (XMS) to ≤ 23 % (SS) wall for 1/4 of the core-hours (~1k core-h saved); afterwards ~1.1 busy cores of 4 |
  | CASPT2 in D2h | 70–80 % | keep 16 |
  | CI-only RASSCF Davidson, 175k CSFs, 88 roots | ~12.6 of 16 cores | keep 16 |
  | RASSI-SO | ~3.8 of 16 cores | fewer cores, or accept the idle ones |

- **The same CASPT2 was 2.5–4.4× slower on another node type.** Time it per partition before setting wall limits: six 24 h runs would have died on the slower type.
- One OpenMolcas process cannot span nodes in this build. "Use more of the cluster" means more independent jobs (symmetry blocks, snapshots, CI runs), not more cores per job.
