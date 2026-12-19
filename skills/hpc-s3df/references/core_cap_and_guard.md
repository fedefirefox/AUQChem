# Living with shared core caps: strategy, routing by restart class, and the per-user core guard

Status tags as in slurm_accounts_and_moves.md. Code: `auqjob guard` ([auqjob.md](auqjob.md) §3-5; config
template [guard.conf.example](../scripts/auqjob/templates/guard.conf.example)); state in `$AUQ_HOME/guard/`, outside
any project. The rules below were learned with a project-local predecessor (16-23 Nov 2026, four projects) and are
now config, not code.

## Strategy under a hard cap [validated 14-16 Nov 2026]
- **Know the cap and the throughput.** Example: a ~1000-core group cap held 26 SHARC jobs x 36 cores, at ~3 fs per
  wall hour per trajectory.
- **Run to the observable's window first:** give not-yet-started trajectories the `tmax` the main observable needs
  (e.g. 60 instead of 150 fs) and extend later (edit `tmax` only in inputs without `output.lis`). Same final time;
  the first answer came ~1 day earlier.
- **Keep restartable analysis on idle capacity:** per-delay arrays (`restart = rerun|resume`) may run on a
  preemptable pool; non-restartable work never does (preemption there cancels, see slurm_accounts_and_moves.md).
- **When the queue is blocked** (`AssocGrpCpuLimit`) and no preemptable pool fits, light OpenMolcas stages
  (RASSCF/RASSI) can run on the login node with a lock + heartbeat; queued Slurm copies then skip finished stages.
- **Only useful computation.** Keep idle backup jobs held (`auqjob guard keep <id> until <file> <text>`) instead of
  letting them occupy cores while they wait.

## Routing: by restart class, not by job name [lesson 17-18 Nov 2026]
- The submit tag carries `r=none|resume|rerun` and `pr=<prio>`; the guard routes with `PREFER_RESTART_<class>` (then
  `PREFER_default`, then `ASSOCS` order). `PREFER_<job-name prefix>` still works as a per-name override (legacy).
- **restart=none is never routed to a pool whose `PREEMPT_MODE` is cancel|requeue and never requeued over the cap.**
  The predecessor inferred restartability from name prefixes in its code and requeued or preempted long PT2 runs
  (the largest single compute loss of one project, several k core-h). Escape hatch: `ROUTE_NONE_TO_PREEMPT=yes`
  (logged at every use).
- Put long non-restartable runs on normal QoS first (fastest partition first), restartable arrays on the preemptable
  pool first. Check each association with a held real job (submitted *and* moved with read-back) before trusting it.

## The guard (per-user cap inside shared accounts) [validated 16 Nov 2026 (predecessor); auqjob rules mock 23 Nov]
Slurm has no per-user limit inside a shared account. The guard enforces one from outside, every INTERVAL seconds:
- **Virtual queue:** every pending managed job is held (submit always holds); managed = an `auq:` tag, or the
  workdir in `MANAGED_DIRS` (legacy). Held = priority 0 (`squeue %Q`), whatever the reason text says.
- **Release:** ready held jobs (dependencies satisfied) in the order `first` overrides -> `prio` -> age, into the
  first association of their route with room (cap - running - released-but-not-started). They are moved there first
  with read-back; a failed move means no release and that association avoided for the job.
- **Caps:** `CAP_PCT` (day) / `NIGHT_PCT` (`NIGHT_START`-`NIGHT_END`), `PCT_<assoc>` per association, `BASE_<assoc>`
  for pools without their own Slurm limit (also `N until <date> <time> then M`), `CAP_<assoc>` absolute;
  `CLASS_SHARE_<prio>` keeps a share for other classes (legacy `TRAJ_SHARE` + `TRAJ_NAME`).
- **Released but still pending:** by reason class (slurm_accounts_and_moves.md, "Pending reason classes"): wait-ok
  reasons are never stale; blocked ones are re-held and the association avoided for 1 h; dead ones are reported.
  The predecessor's rule "released > 15 min and still pending -> re-hold + avoid 1 h" had no exceptions and fired
  on JobArrayTaskLimit and BeginTime well over a hundred times.
- **Above the cap** (lowered cap, unmanaged jobs grew): re-hold released jobs (newest first); then requeue + hold
  running `rerun` jobs, then `resume` jobs; `restart=none` jobs are never requeued (`OVERCAP-PROTECTED` in the log).
  `REQUEUE_OVERCAP=no` turns requeues off entirely.
- **Sub-budgets** `BUDGET_<project>=<assoc>:<cores>`: a project with a separate share the user granted gets its own
  pool on top of the cap (replaces per-launcher budget files and `IGNORE_PREFIXES` tricks).
- **Operator actions without state edits** (drop-ins in `overrides.d/`, written by the CLI, applied next cycle):
  `auqjob guard first <id>` (released before all others while it fits; retired when it runs), `keep <id> [until
  <file> <text>]`, `clear-avoid [<id>|all]`. Short tests and benchmarks that should not wait behind hundreds of
  queued tasks go `first`. [validated 18 Nov 2026 (first list)]
- **Interface for launchers and other projects:** `auqjob guard status --json` (pools: run, committed, cap, free,
  preempt; queue by project). Never grep the guard's code or log, never compare pid-file and code mtimes.
- **Files:** `guard.conf`, `overrides.d/`, `state.json` (guard-owned), `guard.log` (key=value, daily rotation,
  never overwritten), `heartbeat`, `status.json`, `ALERT`, `guard.pid`, `STOP`.
- **Commands:** `guard start` (detached; from the user's login shell or a commandNOW), `run` (foreground), `once
  [--dry-run]` (a dry run writes nothing, not even the log), `status [--json]`, `explain <id>` (why a job is or is not
  released), `stop` (STOP file, works from any node; held jobs stay held), `check-config`.
- **Bugs found in the predecessor and how 1.0 handles them:** requeue-held jobs not recognised by their reason text
  (held = priority 0); `status` from another node said "NOT running" (health = heartbeat age, node in the heartbeat
  file); a partial move that "worked" (read-back); a hot edit `name.startswith("a-", "b-")` (the second argument is a
  start index) made every cycle fail while the loop looked alive (config-only policy, validated config, self-tested
  code reload, ALERT after 3 failed cycles); a code backup overwritten by the live file (archives never overwrite).
- **An empty limit lookup is not a cap of 0 (F22)** [incident 24 Nov 2026 in the predecessor; fix mock-tested in 1.0, 25 Nov 2026].
  - What happened: one cycle's `scontrol show assoc_mgr` returned no `GrpTRES`. The limit parsed as none, the cap as 0, and every running job of the account was requeued "over cap". A 24 h CASPT2 and a 4 h RASSI restarted from scratch (~0.45k core-h); two minutes later the lookup worked again.
  - 1.0 had the same code path, and worse: it caches the lookup for the loop's lifetime, so an empty answer at start would have kept the cap at 0. `restart=none` jobs were protected by F4, but resumable jobs were not.
  - Now:
    - an empty answer is never cached;
    - the last good limit, kept in `limits_last_good.json`, is used and logged (`WARN limit-lookup-empty`);
    - with no known limit, the association is no pool that cycle, so nothing is released or requeued there.
  - test_guard `F22`: the mock reproduces the requeue on the old code, and it does not happen on the fixed one.
- **A guard can die silently; a held submission then waits forever** [validated 18 Dec 2026, the predecessor guard].
  - What happened: the loop's log stopped mid-stream on a Tuesday evening, with no stop line; the process was gone
    (probably with its login-node session) and the pid file stale. Nothing failed: jobs submitted `--hold` would simply
    never have been released. A pre-launch check found it 2.2 days later.
  - Rule: read the guard's own status ("guard loop: running" and the heartbeat age; `auqjob status` for the job layer)
    in the same script that submits held jobs, and restart it the documented way (`setsid nohup … run`, on a Slurm login
    node) only when the status says it is not running. Capture the status output in a variable before testing it, so a
    pipe error cannot read as "not running" and start a second guard.
  - Watchers that diff `squeue` listings: a pending array task prints as `JOB_[i]` and the same task as `JOB_i` once it
    runs; normalize the id first, or every start looks like a departure.

## Adding a new project under a running guard [mock 23 Nov 2026]
The per-user cap covers *all* your projects, so a new project competes for the same budget.
- **Why an unmanaged project is not harmless:** its running jobs count toward the cap, but its pending jobs are
  invisible to the free budget; when they start, the account is above the cap and the guard requeues restartable
  managed jobs. Slurm does not stop it: the cap is the user's rule, not a Slurm limit.
- **Option A, managed (default):** `[project] managed = yes`; `auqjob submit` holds and tags every job; the guard
  routes by restart class and releases by `prio`. With a long virtual queue the new jobs can wait: decide the priority
  with the user (a `first` override, a lower `prio` number, or a higher cap).
- **Option B, its own budget:** the user grants a share; add `BUDGET_<project>=<assoc>:<cores>` (a guard config
  change: a commandNOW action for the human). Its jobs are still held and released, inside their own pool.
- **Option C:** shrink the new project to fit (one chain on one association), or wait for the managed load to drop.
- Report the free cores per association (`guard status --json`) before asking.

## Changing a live guard safely [validated 17 Nov 2026 (predecessor); mock 23 Nov 2026]
- **Prefer configuration over code.** `guard.conf` and `overrides.d/` are re-read and validated every cycle: a bad
  edit is rejected (`CONFIG-REJECTED`) and the last good config stays in force. `auqjob guard check-config` before
  saving. Adding a project or changing a share never needs a code edit.
- **Code changes** (a new auqjob version): the loop reloads only after a dry-run cycle of the new code passes in a
  subprocess (`reload-refused` otherwise, the running version continues). Build and test in a sandbox (a *copy*, with
  `mock_slurm/`), then install with an atomic `mv`; never type into the live files.
- **After any change**, within one INTERVAL: a `cycle` line per association, a fresh heartbeat, no `ALERT`.
- **Cut-over from a project-local guard to `auqjob guard`:** shadow day (`guard start --shadow`), compare `ACT`
  lines, then one user-run commandNOW (stop old, start new, verify the heartbeat); plan in [auqjob.md](auqjob.md) §9.
- **Agent side:** an agent's edits of shared infrastructure may be refused by its safety check even when the user
  owns it. Ask once with the exact old -> new line (or the drop-in the CLI would write), the backup path and what to
  check afterwards; then verify read-only. A /permissions grant covers one retry; never route around a refusal.
  Several sessions editing the same guard config must tell each other.
