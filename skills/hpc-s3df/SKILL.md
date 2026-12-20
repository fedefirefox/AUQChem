---
name: hpc-s3df
description: Running quantum-chemistry and dynamics campaigns on SLAC's S3DF Slurm cluster with the shipped auqjob job layer, and the home of all cluster-side gates (before/during/after submission). Covers config/stages.ini manifests, auqjob submit (always held, tagged, wall-time budget, duplicate check, array chunking at MaxArraySize, env scrub), the per-user core guard (virtual queue, caps per association, sub-budgets, pending-reason classes, restart-aware routing; non-restartable jobs never requeued or sent to preempting pools), the job wrapper (heartbeat, progress-based stall, finished-but-hung check, USR1 time limit; never SIGSTOP), status/audit with separate scheduler/run/result columns ("done" only with a gate PASS), versioned run-once commandNOW scripts, resume after preemption, retiring dropped models, bounded waits, the three access modes (local Slurm, ssh to a login node, user relay), accounts as associations (facility:repo@partition, ^preemptable), moving jobs with read-back, node-tag BadConstraints, afterok pitfalls, finalize/archive/write-protect, environment traps (sandbox /usr, Python, --export=ALL leaks, threads, 30 GB home), storage and mock testing. Use it to design, launch, monitor, audit or fix batch pipelines on S3DF, diagnose stuck, pending, held, preempted or hung jobs, or manage cores, queues and disk.
---
# HPC on S3DF: the auqjob job layer and the cluster gates

The job layer ships as code: [scripts/auqjob/](scripts/auqjob/) (Python >= 3.8 stdlib + bash). Architecture, CLI,
config keys, formats, fix-it map and cut-over: [references/auqjob.md](references/auqjob.md). Learned in production
campaigns (Nov 2026, anonymized in [case-studies](../case-studies/SKILL.md)).
Other clusters (ETH Euler; a new site): what differs and the starting settings,
[references/known_clusters.md](references/known_clusters.md).

**Placeholders:** `<account>` = `facility:repo`; associations `<account>@<partition>[^qos]`; `<login-node>`;
`$PY` = the standalone Python from `site.conf`; `$AUQ_HOME` = state outside any project (site.conf, guard/).
**Status tags:** [validated <date>] on the cluster; [mock] fake Slurm (`auqjob selftest`); [pending] unconfirmed.
**Scientific gates** (benchmarks, smoke tests, observables) live in [qc-workflow](../qc-workflow/SKILL.md); this
skill holds the cluster-side ones. Gates here are **evidence requirements with a documented override**, not walls:
every default has a flag, every override is logged. The only hard stops are safety guards: id+name+state check
before a cancel, never route around a refusal, never SIGSTOP.

## When to use / when not
- **Use:** writing `config/stages.ini` and `.slurm` stages; submitting, moving, cancelling, resuming; core caps and
  the guard; stuck/pending/held/preempted/hung jobs; status and audits; commandNOW scripts; storage and finalizing.
- **Not here:** what to compute and whether it is right ([qc-workflow](../qc-workflow/SKILL.md)); program inputs
  ([openmolcas](../openmolcas/SKILL.md), [sharc](../sharc/SKILL.md), [pyscf](../pyscf/SKILL.md),
  [ukrmolplus](../ukrmolplus/SKILL.md), [mctdh](../mctdh/SKILL.md)).

## The components (what to call, where to look)
| Need | Call | Component / file |
|---|---|---|
| declare stages, budgets, restart class, markers, gates | edit `config/stages.ini` | manifest |
| submit | `auqjob submit <stage> [units] [--dry-run]` | submit -> ledger `logs/jobs.jsonl` |
| keep a per-user cap | `auqjob guard start` (user's login shell) | guard, `$AUQ_HOME/guard/` |
| run the program inside the job | `source $AUQ_JOB_SH; auq_begin; auq_run -- cmd; auq_end` | `auqjob_job.sh`, `run/<key>.*` |
| what is going on | `auqjob status`, `auqjob audit [--all-projects]` | status (sched / run / result) |
| actions for the human | `auqjob cmdnow new/add/finalize` | `commandNOW.sh`, `logs/commandNOW.d/` |
| after preemption, timeout, a dead chain | `auqjob resume [stage]` | resume |
| a model was dropped | `auqjob retire <stage> <ver> "<decision>"` + `audit --to-cmdnow` | manifest `retired` |
| wait | `auqjob wait <cond> --max 270` or `auqjob watch <cond>` in the background | ops |
| check the setup | `auqjob doctor`, `$PY bin/auqjob selftest` | ops / tests |

## Three access modes (the shim decides; `auqjob doctor` says which)
- **local**: Slurm client present (the user's login shell, a commandNOW). Everything runs and is logged.
- **ssh**: no client here, but `ssh -o BatchMode=yes <login-node> true` works: read-only and mutating calls go
  through ssh. Use it for read-only checks (squeue/sacct) instead of asking the user to paste output.
- **relay**: neither (typical agent sandbox): status reads the newest `logs/slurm_snapshot/` (with its age);
  submit/cancel/move/release become lines of the commandNOW draft. If an action is refused or blocked (permission
  denial, the agent's safety check), it goes to the draft as well; **never retry it another way**.

## Golden rules
1. **Accounts are associations** (`<account>@<partition>[^preemptable]`). A move needs Partition + Account + QOS
   (+ Features without the memory tag) in ONE update, then a **read-back**: a partial update returns 0 and does
   nothing. `sbatch --test-only` does not validate QoS. `auqjob move` does both. [validated 16 Nov; read-back mock]
2. **Core caps are per account, shared by all its users.** A per-user cap needs the guard's virtual queue: every
   managed job is submitted **held** (always; `--no-hold` is logged), the guard releases within the cap. [validated 16 Nov]
3. **Preemptable pools may CANCEL, not requeue** (`--requeue` does not help there; the job ends PREEMPTED). Only
   restartable work (`restart = resume|rerun`) goes there; `auqjob resume` resubmits PREEMPTED units. Settle the mode
   with `sacctmgr show qos <qos> format=name,preemptmode` into `PREEMPT_MODE_<assoc>`. [validated 17-21 Nov]
4. **Non-restartable work is never requeued and never routed to a preempting pool** (PT2, RASSCF, DFT/TDA, anything
   not checkpointed or > ~1 h). The submit tag carries `r=none`; the guard logs `OVERCAP-PROTECTED` instead.
5. **Budget the wall time before an array**: a cost test, then `est_h` or `phases` per stage including the LAST phase
   (a final multistate coupling can dominate), `time_factor` >= 1.5, clamped to the partition limit. Without it the
   submission is tagged `UNBUDGETED` (allowed, flagged). A fallback inside the same job never runs if the first
   attempt eats the limit: cap it or make the fallback its own stage. [lesson: several k core-h lost]
6. **Stalls are progress-based, never a timeout shorter than the Slurm limit**: `stall_min` on files that move
   (OpenMolcas `.status`, SHARC `output.*`); TERM the process group, then KILL. **Never SIGSTOP** a job's wrapper or
   program from outside: a stopped process holds its cores and ignores TERM. [lesson: finished runs idle for a day]
7. **Arrays: MaxArraySize is a site limit** (here 100: indices <= 99): `MAX_ARRAY_INDEX` in site.conf, submit chunks.
   Under the guard drop `%N` throttles: they only produce JobArrayTaskLimit (submit drops them; `--keep-throttle`). [validated 21 Nov]
8. **The environment is not inherited**: submit scrubs `EXPORT_SCRUB` (MOLCAS_MEM, thread counts, PYTHONPATH...), and
   the job wrapper clears the same names again at job start (some sites set them in every job: Euler's
   OMP_NUM_THREADS); every `.slurm` sets its own values. An inherited small MOLCAS_MEM once made CASPT2 20-100x slower. [validated 22 Nov]
9. **"Done" means marker + gate PASS.** Status shows three columns (sched / run / result) and counts "exited 0 = N,
   gate PASS = M, gate FAIL = F, gate not needed = G, no gate = K"; never report "done" or "wrapping up" from exit codes or log freshness. [lesson]
10. **One live commandNOW per project**, versioned, run-once, expiring, read-only; batch every user action of a
    check-in into one; it ends with a read-only snapshot. Verify "done" from `vN.done` and the ledger. [lesson]
11. **Waits are bounded**: `auqjob wait ... --max 270` (the prompt cache lives ~5 min), or `auqjob watch` as a
    background task and end the turn. No sleep loops. [lesson: hundreds of dollars of re-reads]
12. **At every model decision, retire the dropped version** and cancel its running and queued jobs (guarded) in the
    same commandNOW. Do not wire dependants to a choice whose benchmark has not finished. [lesson: ~1k core-h]
13. **Slurm copies the batch script at submission; never edit a running bash script in place** (`.new` + `mv`;
    generated scripts are 555). Logic that may change goes into code the job reads at run time. [validated 13-22 Nov]
14. **WorkDirs on node-local scratch, unique per task variant**, never the 30 GB home; check the group quota. [validated 15 Nov]
15. **Shared builds under ONE per-user root (`AUQ_SW` in site.conf), decided before the first install**: one copy of
    each code, never `$HOME`, never inside a project (per-project Python envs are fine). `REGISTRY.md` is checked before any install (reuse first); versioned `openmolcas/ sharc/ ukrmolplus/
    envs/ kernels/`; every package cache in `cache/`. Moving installs: copy, verify, link; delete only with the user's
    permission ([software_root.md](references/software_root.md)). [validated 4 Dec]

## Standard procedure
1. **Setup once:** find or create the software root and check its `REGISTRY.md` ([software_root.md](references/software_root.md));
   `$AUQ_HOME/site.conf` from `templates/site.conf.example` (AUQ_SW, PY, SLURM_BIN, LOGIN_NODES, limits,
   node tags, PREEMPT_MODE_*); `auqjob doctor`; `$PY bin/auqjob selftest`.
2. **Access:** list associations (`sacctmgr show assoc user=$USER format=account,qos`); run the live canaries of
   [references/auqjob.md](references/auqjob.md) §8 once per site (user-run commandNOW).
3. **Project:** `config/stages.ini` from `templates/stages.ini.example`; stages from `templates/stage_array.slurm`
   (SHARC: `templates/sharc_trajectory.slurm`); layout per [qc-workflow project_layout](../qc-workflow/references/project_layout.md).
4. **Dry run:** `auqjob submit <stage> --dry-run` prints the exact sbatch line and ledger record; `auqjob doctor`.
5. **Submit** behind the gates below (from the agent: relay/ssh mode or `--to-cmdnow`, then `auqjob cmdnow finalize`).
6. **Operate:** `auqjob status` (one `Next:` line); `auqjob audit --to-cmdnow` at each milestone and before telling
   the user "nothing to do"; `auqjob resume` after preemptions; `wait`/`watch` instead of sleeps.
7. **Close:** completeness per unit, `auqjob finalize <unit dir>`, storage cleanup (dry run first).

## Cluster gates (evidence to have; the override if you go ahead without it)
**Before submission**
- [ ] Association works: a held real job submitted *and* moved with read-back (canary). Override: none needed, but
      say "unverified association" in the commandNOW header.
- [ ] Cost measured: `est_h`/`phases` incl. the last phase. Override: submit anyway -> `UNBUDGETED` tag + warning.
- [ ] Restart class declared (`none|resume|rerun`); `none` never on a preempting pool. Override `--allow-preempt` (logged).
- [ ] Guard alive (`auqjob guard status`) or the project `managed = no`. Status prints `GUARD-DOWN` with the fix.
- [ ] A new project under a running guard is managed (tagged by submit) or has its own `BUDGET_<project>`
      (`guard status --json` shows the pools). Never grep the guard's code or log for room.
- [ ] No duplicates: submit refuses units that are live or have their marker (`--force-dup`, `--rerun-done` logged).
- [ ] Inputs current: the production input = the passing test input except tmax/seed (diff; hash start orbitals);
      move a failed run directory aside before resubmitting: an old "Happy landing" is not evidence. [validated 18 Nov]
- [ ] Disk: free space >= need (~3 GB per running trajectory), group quota has room.

**During the run**
- [ ] `auqjob status`: no `HUNG-AFTER-DONE`, `STALLED`, `WILL-TIMEOUT`, `DEP-DEAD`, `DUPLICATE`, `SUPERSEDED`; every
      stage, not only dynamics, has a progress file and `stall_min`.
- [ ] Guard healthy: no `ALERT`, last `guard.log` line a `cycle` line, heartbeat < 3 x INTERVAL; `CONFIG-REJECTED`
      means your edit was refused (the last good config is in force).
- [ ] Explain losses from sacct State (PREEMPTED vs TIMEOUT vs FAILED vs a guard stop) before acting.
- [ ] Deterministic failures (exit 4, same step twice) are not resubmitted blindly.

**After the run**
- [ ] Completeness per unit against the observable's window; gaps -> `auqjob submit <stage> <units>`.
- [ ] Finalize: DONE.json + checksums, `_archive/*.tar.gz` (never overwritten), `chmod a-w`; leftovers cancelled.
- [ ] Status claims in PROGRESS/STATUS match `auqjob audit` (no `CLAIM-MISMATCH`).

## Pitfalls
- **Moved jobs sit in `BadConstraints`:** the memory node tag differs between partitions; the move strips it.
- **`%A` vs `%i`:** `%A` of an array's first task is the parent; a requeuehold on it hits the whole array.
- **Pending != capped:** JobArrayTaskLimit, BeginTime and Dependency are not the cap; `AssocGrpCpuLimit` is.
- **A held array task** blocks an `afterany` report forever; `afterok` chains on long dynamics hide running work.
- **`n=$(cat missing | wc -l)` under `set -euo pipefail`** kills the job; capture failures with `( ... ) || rc=$?`.
- **A sandbox Python** (`/usr/bin/python3` of the agent's shell) is not the login node's; use `$PY` from site.conf.
- **conda AVX-512 builds raise SIGILL on milano** at the first compute call ([pyscf](../pyscf/SKILL.md)).
- **Login-node runs started from a chat die with it**; `pkill -f <pattern>` kills the agent's own shell.
- **A suspended local check script** (Ctrl-Z) kept an `sbatch --test-only` hanging for days: TERM, CONT, KILL by PID.
- **Hand edits of a hot-reloading guard** (`startswith("a-", "b-")`) stopped enforcement silently: use config keys
  and drop-ins; the guard self-tests code reloads and validates config every cycle.
- **A sandbox built from symlinks** writes into the real project: copies only.

## References in this skill
- [references/auqjob.md](references/auqjob.md): architecture, CLI, config keys, ledger/log formats, fix-it map F1-F21, canaries, cut-over.
- [references/slurm_accounts_and_moves.md](references/slurm_accounts_and_moves.md): partitions, associations, QoS, preemption, node tags, moves, arrays, pending reasons.
- [references/known_clusters.md](references/known_clusters.md): what AUQChem has seen per cluster (S3DF, ETH Euler), the starting site.conf for each, and the questions to settle on a new cluster.
- [references/launch_status_design.md](references/launch_status_design.md): the user contract, stages, status rules, stalls, afterok, bash traps, finalize/resume, queue audits.
- [references/core_cap_and_guard.md](references/core_cap_and_guard.md): cap strategy, routing by restart class, the guard's rules and history, new projects, changing a live guard.
- [references/environment_storage_testing.md](references/environment_storage_testing.md): agent shell vs user node, the relay, human-only actions, compiled packages, storage, testing.
- [references/software_root.md](references/software_root.md): the one per-user software root: layout, REGISTRY.md, first-install protocol, caches, moving scattered installs, install cleanup.

## Related skills
[qc-workflow](../qc-workflow/SKILL.md) (scientific gates, cost tests), [sharc](../sharc/SKILL.md) (trajectory runner,
restarts), [openmolcas](../openmolcas/SKILL.md) (run wrapper, memory, threads), [xray-spectroscopy](../xray-spectroscopy/SKILL.md)
(per-delay arrays), [case-studies](../case-studies/SKILL.md), [pyscf](../pyscf/SKILL.md), [ukrmolplus](../ukrmolplus/SKILL.md).
