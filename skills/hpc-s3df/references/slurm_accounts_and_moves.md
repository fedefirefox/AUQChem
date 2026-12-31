# Slurm on S3DF: partitions, accounts (associations), QoS, preemption, moving jobs, arrays

Status tags:
- **[validated <date>]**: tested on the cluster.
- **[mock]**: tested with `mock_slurm/` (`auqjob selftest`).
- **[pending]**: not yet confirmed.

Placeholders: `<account>` = a group Slurm account `facility:repo`; `<facility>:default` = a facility-wide default
repo; `<partition-a>`, `<partition-b>`; `<login-node>`. Site facts (limits, tags, preempt modes) go into
`$AUQ_HOME/site.conf` ([template](../scripts/auqjob/templates/site.conf.example)), never into code.

## Partitions and nodes [validated Nov 2026]
- **milano:** AMD EPYC 7713, 128 cores per node, the main CPU partition. **torino:** 56 nodes x 128 cores, tagged
  `MEM_SIZE:720GB`. Others (roma, ampere, hopper) have their own associations.
- **Speed per node type:** an XMS-CASPT2 SHARC step on 16 cores ran ~1.75x faster on torino than on milano (same
  energies), so run excited-state work there first; 32 cores per trajectory were slower than 16: the wait is the
  queue. [validated 18-19 Nov 2026, Example C]
- **Harmless sbatch message:** "No OS_VER constraint ... Defaulting to OS_VER:9.6".
- **Scratch:** node-local `/lscratch/$USER` (also on the interactive/login nodes).
- **Time limits per partition** (`MAX_TIME_<partition>` in site.conf): read them with `scontrol show partition`.

## Accounts are associations [validated 16 Nov 2026]
- **An S3DF account is the association `facility:repo@partition`.** The preemptable QoS is a *separate*
  association, `facility:repo@partition^preemptable`. `squeue -o %a` shows the `@partition` form.
- **sbatch translates for you:** `sbatch -A <account> -p <partition> --qos=preemptable` works.
- **`scontrol update` does not translate.** A pending job needs Partition + Account=<association> + QOS together
  (plus Features, below). A plain `scontrol update JobId=... QOS=preemptable` fails with "Invalid qos specification".
- **A partial update returns 0 and changes nothing** (e.g. `Account=` alone, or with a new `JobName`): it "did not take
  effect" and nothing said so. Always **read back** `%a|%P|%q` after a move. `auqjob move <id> <assoc>` sends one
  complete update and reads back; the guard releases only after a successful read-back (`MOVE-NOT-APPLIED`
  otherwise). [validated 21 Nov 2026 (the silent failure); read-back mock]
- **`sbatch --test-only` does NOT validate QoS associations.** It accepted `--qos=preemptable` for an account that
  may not use it. The real checks: `sacctmgr show assoc user=$USER format=account,qos`, one real tiny held job
  (`--hold`, then cancel), and the read-back of a moved job (the canaries in [auqjob.md](auqjob.md) §8).
- **Core limits (GrpTRES cpu) are per account, shared by all its users** (a group account can hold of the order of a
  thousand cores on one partition and fewer on another; read yours with `sacctmgr`). A facility default repo has no core limit of its own but is preemptable only: it runs
  on idle cores and gives them back when their owners need them.
- **Experiment allocations** (`<facility>:<experiment>`) are for that experiment. Don't charge unrelated work to
  them unless the PI says so.
- **Tools:** `auqjob doctor` (mode, Python, site.conf); `auqjob guard status --json` (cap, running, committed and
  free cores per association); `auqjob move` (the full association + Features, with read-back).

## Preemption: what it does depends on the QoS [validated 17-21 Nov 2026]
- **On the facility preemptable pool, preemption CANCELS the job**: it ends in state `PREEMPTED` and is not
  requeued; `--requeue` does not help there (dozens of cases, none auto-resumed; one cancelled a whole afterok chain).
  Settle it per QoS with `sacctmgr show qos <qos> format=name,preemptmode` and write `PREEMPT_MODE_<assoc>=cancel`
  (or `requeue`) into site.conf. [pending: the exact preemptmode string per QoS]
- **Consequences:**
  - only restartable work goes there (`restart = resume` checkpointed, or `rerun` < ~1 h): per-delay analysis
    arrays, SHARC with restart files; never PT2/RASSCF/DFT runs of many hours;
  - `auqjob resume` resubmits PREEMPTED units (status flags `PREEMPTED-NOT-RESUBMITTED`); the dependants of a
    preempted job are rewired (DEP-DEAD);
  - read the sacct State before explaining a loss: PREEMPTED is not a time limit.
- `restart = resume` jobs are submitted `--requeue --open-mode=append`; `restart = none` jobs `--no-requeue`. Every
  job gets `--signal=B:USR1@<s>`: 600 s (300 s for `restart = rerun`), but at most a quarter of the time limit and at
  least 60 s, and an `est_h`-based limit is at least 5 min. A fixed offset at or above the limit fires at job start
  and the wrapper stops the job. An explicit `--sbatch=--signal=...` replaces it.

## The node-tag trap when moving jobs between partitions [validated 16 Nov 2026]
- **sbatch stamps each job with its partition's node tag:** on milano `Features=(OS_VER:9.6)&MEM_SZE:480GB`, while
  torino nodes are tagged `MEM_SIZE:720GB` (`FEATURE_MEM_<partition>` in site.conf).
- **A job moved to torino with scontrol keeps the milano tag** and sits in `BadConstraints` forever, while the same
  job submitted there directly runs. **Fix:** on a partition change set `Features=` without the memory term
  (`auqjob move` does). Test one moved job before moving many.

## Moving pending and running jobs [validated 16 Nov 2026]
- **Pending:** `scontrol update JobId=<id> Partition=<p> Account=<facility:repo@p[^preemptable]> QOS=<q>
  Features=<tag without memory>`, then read back. Or `auqjob move <id> <assoc>`.
- **Running:** `scontrol requeuehold <id>` -> update as above -> `scontrol release <id>`. Only for restartable jobs:
  SHARC trajectories resume from `restart/` (requeue right after a step was written); **requeue truncates the
  job's `.out` log**; a requeue of a non-restartable job throws away its hours.
- **Move without scontrol:** submit the new task first with `--dependency=afterany:<job>_<task>`; cancel the old
  task only if an id came back, by task id, never the whole array. A rejected submission moves nothing. [validated 19 Nov 2026, Example C]
- **Array tasks: use the task id (`%i`).** `%A` of the *first* task is the array's parent id, and a requeuehold on it
  hits the whole array.
- **Moving another project's jobs:** a separate commandNOW for its owner; a safety check blocked a combined script.

## Arrays and pending reasons [validated 12-21 Nov 2026]
- **MaxArraySize is a site limit.** On S3DF it is 100: indices <= 99 (a reference task at index 999 and
  `--array=1-200%40` were both rejected with "Invalid job array specification"; the throttle was not the cause).
  Set `MAX_ARRAY_INDEX=99`; `auqjob submit` chunks larger task lists and maps indices to units through an index map
  (no offsets to compute by hand). [validated 21 Nov 2026]
- **`%N` throttles fight a core guard:** throttled tasks pend with `JobArrayTaskLimit`, and an older guard counted
  them as committed cores and avoided the account for an hour (well over a hundred such events). Under the guard,
  submit drops `%N` (`--keep-throttle` keeps it, logged). [validated 16-22 Nov 2026]
- **Pending reason classes** (what the guard does with a released job that still pends):
  - wait-ok, never stale: `Dependency`, `BeginTime`, `JobArrayTaskLimit`, `Priority`, `Resources`; the first three
    hold no cores and are not counted as committed;
  - blocked: `AssocGrpCpuLimit` (the account's shared cap is full), `QOS*Limit`, `BadConstraints` (node-tag trap),
    `ReqNodeNotAvail`: re-held and that association avoided for the job for 1 h;
  - dead: `DependencyNeverSatisfied`: never released; the audit flags `DEP-DEAD` with the cancel/rewire line.
- **Pending != capped.** Many "pending cores" can be arrays waiting on `afterok`.
- **`--export=ALL` exports the submitting shell**, including `MOLCAS_MEM`, thread counts and `PYTHONPATH`. A shell
  `MOLCAS_MEM=8000` made CASPT2 20-100x slower in one campaign. `auqjob submit` scrubs `EXPORT_SCRUB` and every stage
  script sets its own values; the job log prints them (`auq_begin`). [validated 22 Nov 2026]
- **Never-started array tasks:** in one 50-task array, tasks 1-3 never produced a Slurm log while the others ran
  (likely "launch failed requeued held") [pending: `squeue -r -j <job> -o "%i %T %r"`]. A held task never ends, so a
  downstream `afterany` report waits forever. Detect missing logs below the highest started index (> 15 min) and let
  the reports tolerate the missing piece.
- **Tasks dying together on one node:** resubmit them with `--exclude=<node>`; that node had also been ~2x slower.
  Show s/step per node in the status. [validated 18 Nov 2026]
