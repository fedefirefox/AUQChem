#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=16 --mem=64G
#SBATCH --output=logs/%x-%A_%a.out
# molcas_array.slurm - one OpenMolcas run per array task (template; copy and adapt the #SBATCH resources).
#   Account, partition, QOS and time come from the submitter (auqjob submit, or sbatch -A/-p/-t): never written here.
# Usage:  sbatch --array=1-N [--export=ALL,AUQ_ROOT=<plugin root>] molcas_array.slurm tasks.txt
#   tasks.txt line k = "<run dir> <name>.input" (relative to the submit dir or absolute).
# Behaviour:
#   - restartable: a task whose run already landed (log newer than the input, all $CurrDir copies present) exits 0;
#   - MOLCAS_MEM is never inherited from the submitting shell (unset here; run_molcas.sh uses AUQ_MOLCAS_MEM_MB or
#     75 % of the job memory); threads = --cpus-per-task;
#   - exit code of run_molcas (0 landed, 3 missing input, 4 deterministic failure, 75 retryable) is the job's;
#   - if the hpc-s3df job wrapper is given (AUQ_JOB_SH, exported by `auqjob submit`; AUQ_JOB_WRAPPER is accepted
#     too), it is sourced and supervises the run (heartbeat, progress-based stall, finish-hang, deadline, USR1);
#     no watcher of our own. Under auqjob declare the stage `restart = none` (PT2/RASSCF do not restart) and set
#     stall_min no shorter than a legitimate silent phase (or leave it 0).
# Tested 23 Nov 2026: run locally by `run_molcas.sh selftest` with a fake pymolcas and fake Slurm variables (task
#   selection, skip-landed, exit-code propagation); `bash -n`; under the real auqjob_job.sh by
#   tests/integration/test_run_molcas_under_auqjob.sh (delegation, stall, finish-hang, USR1, missing COPY, MOLCAS_MEM).
# Provenance: generalised from a project's task-list array script; fixes its `run_molcas; rc=$?` under set -e
#   (the rc line was never reached) and its MOLCAS_MEM leak through --export=ALL.
set -euo pipefail
shopt -s inherit_errexit 2>/dev/null || true
cd "${SLURM_SUBMIT_DIR:-$PWD}"
unset MOLCAS_MEM MOLCAS_MEM_FROM_JOB
list=${1:?usage: sbatch --array=1-N molcas_array.slurm tasks.txt}
lib=${RUN_MOLCAS_SH:-${AUQ_ROOT:+$AUQ_ROOT/skills/openmolcas/scripts/run_molcas.sh}}
[[ -n $lib && -f $lib ]] || { echo "set AUQ_ROOT (plugin root) or RUN_MOLCAS_SH (Slurm copies this script, so its own path is unknown)"; exit 3; }
# shellcheck source=run_molcas.sh
source "$lib"
AUQ_JOB_WRAPPER=${AUQ_JOB_SH:-${AUQ_JOB_WRAPPER:-}}
if [[ -n $AUQ_JOB_WRAPPER ]]; then
  # shellcheck disable=SC1090
  source "$AUQ_JOB_WRAPPER"
  declare -F auq_begin >/dev/null && auq_begin
fi
task=${SLURM_ARRAY_TASK_ID:?not an array task}
line=$(sed -n "${task}p" "$list")
read -r d inp <<< "$line" || true
[[ -n ${d:-} && -n ${inp:-} ]] || { echo "task $task: no '<dir> <input>' on line $task of $list"; exit 3; }
cd "$d"
echo "task $task: $PWD/$inp on $(hostname -s 2>/dev/null || hostname), cpus ${SLURM_CPUS_PER_TASK:-?}"
SECONDS=0
rc=0
RUN_MOLCAS_SKIP_LANDED=1 run_molcas "$inp" || rc=$?
echo "task $task: elapsed ${SECONDS} s rc=$rc"
declare -F auq_end >/dev/null && auq_end "$rc"
exit "$rc"
