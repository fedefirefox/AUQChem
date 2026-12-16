#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Generic task-list stage for `auqjob submit <stage>` (one array task per unit = one line of the stage's task list).
# Copy to slurm/<stage>.slurm and edit the CONFIGURE block. Resources, time, account, hold, comment tag and
# dependencies come from config/stages.ini via `auqjob submit`: no #SBATCH account/partition/time lines here.
# Contract: AUQ_JOB_SH (the job wrapper) and AUQ_ENV_FILE are exported by `auqjob submit`.
# Idempotent: a unit whose completion marker is present exits 0 at once (submit skips it anyway).
#SBATCH --nodes=1 --ntasks=1

source "${AUQ_JOB_SH:?submit this script with auqjob submit}"
auq_begin                                     # strict bash, cd project, run/<key>.json, heartbeat
auq_set_unit; unit=$AUQ_UNIT_VALUE            # e.g. "snap_017" (first token of the task-list line)

# ---- CONFIGURE ----------------------------------------------------------------------------------------------------
# Set every program resource here, never inherit it from the submitting shell (submit scrubs MOLCAS_MEM, thread
# counts, PYTHONPATH...): an inherited 8 GB MOLCAS_MEM once made CASPT2 20-100x slower.
export OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK:-1} MKL_NUM_THREADS=${SLURM_CPUS_PER_TASK:-1}
export MOLCAS_THREADS=${SLURM_CPUS_PER_TASK:-1}
export MOLCAS_MEM=${STAGE_MOLCAS_MEM:-48000}  # MB; STAGE_* values come only from `export = ...` in stages.ini
workdir=work/$AUQ_STAGE/$unit                 # unit directory (relative to the project)
input=$workdir/input.inp
# --------------------------------------------------------------------------------------------------------------------

auq_need "$input"
if [[ -n ${AUQ_MARKER:-} ]] && _auq_marker_ok "${AUQ_MARKER//\{unit\}/$unit}"; then
  auq_log "marker already present for $unit: nothing to do"; auq_end 0 done
fi
scratch=${SLURM_TMPDIR:-/tmp}/auq_${AUQ_KEY}
mkdir -p "$scratch"
export WorkDir=$scratch                       # program scratch on node-local disk, unique per task
# The command (stall/progress/marker/retries from the manifest; override here with --stall-min etc.):
auq_run --name main -- bash -c "cd '$workdir' && pymolcas input.inp > out.log 2> err.log"
rm -rf "$scratch"
auq_end 0 done
