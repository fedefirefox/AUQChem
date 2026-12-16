#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# SHARC trajectory stage on the auqjob job wrapper: one array task per trajectory directory (unit = directory).
# Hooks for the full runner in skills/sharc/scripts/run_trajectory.slurm (step-0 control check, energy guard,
# QM-failure capture, restart pruning). The wrapper adds: heartbeat, progress-based stall on output.* (TERM group,
# then KILL; never SIGSTOP), USR1 time-limit trap (exit 75 -> `auqjob resume` resubmits), end record, retries with
# the restart files (--before re-inserts `restart`).
# Manifest example:   [traj] script = slurm/sharc_trajectory.slurm  restart = resume  array = work/traj/list.txt
#                     marker = {unit}/DONE.json  progress = {unit}/output.*  stall_min = 45  est_h = 90  retries = 2
#                     gate = tools/traj_gate.py {unit}
# Env: SHARC_X (patched sharc.x), PY; optional config/sharc_hooks.sh redefines the hooks below.
#SBATCH --nodes=1 --ntasks=1

source "${AUQ_JOB_SH:?submit this script with auqjob submit}"
auq_begin
auq_set_unit; traj=$AUQ_UNIT_VALUE
auq_need "$traj/input"
[[ -f $traj/DONE.json ]] && { auq_log "finished (DONE.json)"; auq_end 0 done; }
[[ -f $traj/STOPPED.json ]] && { auq_log "stopped (STOPPED.json): never continued"; auq_end 0 stopped; }
cd "$traj"
tmax=$(awk '/^tmax/ {print $2}' input)
dt=$(awk '/^stepsize/ {print $2}' input)

# ---- hooks (redefine them in config/sharc_hooks.sh) -----------------------------------------------------------------
pre_attempt()  { if [[ -f restart.ctrl && -f output.dat ]] && ! grep -q "^restart" input; then sed -i '1i restart' input; fi; }
in_run_check() { [[ ! -e STOPPED.json ]]; }   # e.g. && "$PY" "$AUQ_ROOT/skills/sharc/scripts/traj_guard.py" --traj . (energy guard)
reached_tmax() { awk -v tm="$tmax" -v dt="$dt" '!/^#/ && NF >= 7 {t = $2} END {exit !(t + 0 >= tm - dt / 2)}' output.lis 2>/dev/null; }
post_run()     { if reached_tmax; then printf '{"t_fs": %s, "finished": "%s"}\n' "$tmax" "$(date '+%F %T')" > DONE.json; fi; }
[[ -f "$AUQ_PROJECT_DIR/config/sharc_hooks.sh" ]] && source "$AUQ_PROJECT_DIR/config/sharc_hooks.sh"
# ---------------------------------------------------------------------------------------------------------------------

ncpu=$(awk '/^ncpu/ {print $2}' QM/MOLCAS.resources 2>/dev/null || echo 1)
th=$(( ${SLURM_CPUS_PER_TASK:-16} / ${ncpu:-1} ))
export OMP_NUM_THREADS=$th MOLCAS_THREADS=$th MKL_NUM_THREADS=$th
AUQ_PROJECT_DIR=$PWD                          # progress/check paths relative to the trajectory from here on
# no --marker: DONE.json is written by post_run after the program exits (a marker would count exit 0 as failed)
auq_run --name sharc --marker "" --progress "output.*" --check in_run_check --before pre_attempt -- "${SHARC_X:?set SHARC_X}" input
post_run
[[ -f STOPPED.json ]] && { auq_log "stopped by the in-run check (STOPPED.json)"; auq_end 0 stopped; }
[[ -f DONE.json ]] && auq_end 0 done
auq_log "SHARC exited before tmax: resubmit continues from the restart files"
auq_end 75 incomplete
