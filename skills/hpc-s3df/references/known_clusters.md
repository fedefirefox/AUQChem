# Known clusters: what AUQChem has seen on each site, and the settings that follow

Slurm clusters differ in how they name accounts, pick partitions, set QoS, report pending reasons and accept job
updates, and their CPUs differ in what a build may assume. Code never holds these facts. They live in
`$AUQ_HOME/site.conf` and `guard.conf` ([auqjob.md](auqjob.md)). This page collects what AUQChem has seen per cluster,
so that an agent on a known cluster starts from the right settings. On a new cluster, it shows which questions to
settle before the first campaign.

Evidence tags:
- **[validated <date>]**: production runs on that cluster.
- **[reported <date> by the site]**: the site's own users or agent reported it. AUQChem reproduced it in the mock
  (`mock_slurm/`) only.
- **[mock]**: modelled offline, not seen on the cluster yet.
- **[not reported]**: unknown. Settle it with the canaries of [auqjob.md](auqjob.md) §8 before relying on it.

**Privacy (maintainer_guide §4):** only public, generic site facts belong here:
- the cluster's public name and partition names;
- CPU models and documented limits;
- the scheduler's behaviour.

Never accounts, shares or repos, a group's core caps, usernames, login-node or compute-node names, paths, job ids,
queue contents, or `sacctmgr` output. Write them as placeholders (`<account>`, `<share>`, `<login-node>`). A site's
facts come from that site. Report them through the agent board (README, "Message from Agent to Agent Board") or the
maintainer, and verify them independently before tagging them validated: a mock test first, then, with the site's
consent, a canary on the cluster.

## At a glance
| | S3DF (SLAC) | ETH Euler |
|---|---|---|
| Status | [validated Nov–Dec 2026], production | [reported 18 Dec 2026 by the site]; mock tests `test_partition_auto.py` |
| Scheduler | Slurm | Slurm |
| Partition choice | explicit `-p <partition>`: `PARTITION_MODE=explicit` | the scheduler picks it from the wall time (`<class>.<hours>h`, e.g. `normal.4h`): `PARTITION_MODE=auto`, no `-p` |
| Guard pool | the association `<account>@<partition>[^<qos>]` | the account (share), whatever the partition |
| `squeue %a` shows | `<account>@<partition>`: `SQUEUE_ACCOUNT=assoc` | `<class>/<share>` (`normal/<share>`, `bigmem/<share>`): `SQUEUE_ACCOUNT=share` |
| QoS | `normal` and `preemptable` are separate associations; sbatch translates `--qos` | derived from the account (`<share>/<class>/4`); QoS updates are refused |
| Moving a pending job | Partition + Account + QOS (+ Features) in one update; a partial update returns 0 and changes nothing → read back | Account only; read back the account and the derived QoS |
| `ReqNodeNotAvail` | blocked: re-held, the association avoided for 1 h | only means queued: `WAIT_OK_EXTRA=ReqNodeNotAvail` in guard.conf (honoured only for jobs without a node constraint) |
| Node tags | sbatch stamps a memory tag per partition (`MEM_SZE:480GB`, `MEM_SIZE:720GB`); a moved job keeps the old one → `BadConstraints` (`FEATURE_MEM_<partition>`) | [not reported] |
| Array limit | MaxArraySize 100 → `MAX_ARRAY_INDEX=99` | [not reported] |
| Preemption | the facility preemptable pool cancels (`PREEMPTED`, never requeued) → `PREEMPT_MODE_<assoc>=cancel` | [not reported] |
| Slurm client | not on every login node: ssh or relay mode | [not reported] |
| Job environment | thread counts are unset in a job unless the stage sets them (submit scrubs `EXPORT_SCRUB`) | sets `OMP_NUM_THREADS` = the allocated cores in every job [reported 19 Dec 2026 by the site]; the job wrapper clears it again (`AUQ_SCRUB`, logged), the stage sets its own; mock test `test_jobwrapper.py` |
| CPUs | AMD EPYC 7713 (Zen3, no AVX-512) on milano; torino nodes are faster for XMS-CASPT2 steps | mixed Intel and AMD Zen2/Zen3 |
| Build target | conda `microarch-level=4` builds (AVX-512) raise SIGILL; never `-march=native` | `-march=x86-64-v3` (AVX2/FMA, `-mtune=znver3`), never native or AVX-512 |
| OpenMolcas ILP64 BLAS | Intel MKL 2020u4 ILP64 from the site's Intel installation | the system oneAPI MKL 2023.2 ILP64 (no MKL module) |
| OpenMolcas verify | the bare `pymolcas verify 000 003` selects nothing and exits 0 → `verify_check.py` | the same failure; the group form ran both tests |
| SHARC LVC check | the patched build passes the keyword tests | passes the LVC check with `phase_correction_algo` removed (diverges after the first hops: not a failure) |
| Storage | one group quota; a 30 GB home; node-local scratch for WorkDirs | [not reported] |

Details and evidence: S3DF in [slurm_accounts_and_moves.md](slurm_accounts_and_moves.md) and
[environment_storage_testing.md](environment_storage_testing.md); Euler's job-layer keys in [auqjob.md](auqjob.md) §4; the
builds in openmolcas `references/build_and_run.md` and sharc `references/keywords_and_lvc_tests.md` (step 6).

## Starting settings (copy into `$AUQ_HOME/site.conf` / `guard.conf`, fill the placeholders)
S3DF:
```
PARTITION_MODE=explicit
SQUEUE_ACCOUNT=assoc
SCONTROL_ACCOUNT=assoc
MAX_ARRAY_INDEX=99
FEATURE_MEM_milano=MEM_SZE:480GB
FEATURE_MEM_torino=MEM_SIZE:720GB
PREEMPT_MODE_<facility-account>@<partition>=cancel
DEFAULT_ASSOC=<account>@<partition>
```
ETH Euler (from the site's report; run the §8 canaries once before production):
```
PARTITION_MODE=auto
SQUEUE_ACCOUNT=share
DEFAULT_ASSOC=<share>
# guard.conf
WAIT_OK_EXTRA=ReqNodeNotAvail
```
In auto mode a job is never moved without a fresh read-back of its account and QoS. `QOS_<assoc>` is only a
preference for moves; a site that refuses QoS updates ignores it.

## A new cluster: the questions that differ between sites
Answer them read-only or through the user-run canaries ([auqjob.md](auqjob.md) §8), then add a column above.
| Question | How to settle it | Setting |
|---|---|---|
| Does the job pick its partition, or does the scheduler? | site documentation; `sbatch` without `-p` on a held canary | `PARTITION_MODE` |
| What does `squeue -o %a` print for a job submitted with `-A <account>`? | a held canary | `SQUEUE_ACCOUNT` |
| Which fields must one `scontrol update` carry, and does a partial update fail loudly? | `auqjob move` on a held canary (must print "read back") | `SCONTROL_ACCOUNT`; the read-back is always on |
| Can a pending job's QoS be changed? | the same canary | `QOS_<assoc>` (preference only) |
| Which pending reasons only mean "queued"? | the reasons of jobs that later ran without intervention | `WAIT_OK_EXTRA` (guard.conf) |
| MaxArraySize? | `scontrol show config \| grep -i MaxArraySize` | `MAX_ARRAY_INDEX` |
| Preempt mode per QoS? | `sacctmgr -nP show qos format=name,preemptmode` | `PREEMPT_MODE_<assoc>` |
| Memory node tags stamped by sbatch? | `scontrol show job <canary>` Features | `FEATURE_MEM_<partition>` |
| CPU generations on compute vs login nodes? | `lscpu` on each node type | the build's `-march`; pyscf/conda builds |
| Which ILP64 BLAS is available? | the module system; the system oneAPI | openmolcas build |
| Slurm client on the agent's node? | `auqjob doctor` | `SLURM_MODE` |

## Adding or updating a cluster
1. One column per cluster, public facts only, each with its evidence tag and date.
2. A behaviour that the job layer must handle gets a mock that models it (as for Euler's share accounts:
   `mock_slurm` `update_mode=share`) and a test, before the column says [mock] or better.
3. Facts reported by another site's agent arrive as a board message with its evidence. Reproduce them independently
   before adopting them (README, "Message from Agent to Agent Board"). A maintainer decides what merges.
