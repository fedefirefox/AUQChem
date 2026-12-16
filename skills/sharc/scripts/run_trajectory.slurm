#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#SBATCH --job-name=traj
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=16 --mem=64G --time=2-00:00:00
#SBATCH --output=logs/%x-%A_%a.out
# ----------------------------------------------------------------------------------------------------------------------
# One SHARC trajectory per job or array task (singlet or SOC dynamics; template - copy into the project's slurm/ and
# set the #SBATCH lines, account and partition at submission). Trajectory = $1, or line SLURM_ARRAY_TASK_ID of
# $TRAJ_LIST. Idempotent: resubmitting continues every unfinished trajectory from its restart files (long runs =
# several segments under the walltime); DONE.json / STOPPED.json are final; HANDOFF.json hands over to $HANDOFF_CMD.
#
# What it does (procedure: ../references/running_restarts_and_qm_failures.md, step0_step1_checks.md):
#  - one job per trajectory (.running_job lock checked against squeue);
#  - `restart` is inserted into the input when restart files exist; sharc.x runs in its own process group (setsid);
#  - optional QM wrapper ($QM_WRAPPER, e.g. the remedy wrapper of patches/sharc) swapped into QM/runQM.sh in place
#    (sed -i keeps the execute bit);
#  - step 0: sharc_ctrl_check.py (SHARC 4.1 uninitialised army_ants / phase_correction_algo: stop);
#    check_step0.py when prep/QM.out exists (STEP0_CHECK=auto): sign flips absorbed; a diagonal-basis phase
#    mismatch rewrites coeff (--fix, at most STEP0_MAX_FIX times) and reruns step 0 from prep/restart_seed/;
#  - step 1: check_step1.py (|H1 - S^+ H0 S| < 0.1 eV), stop on FAIL;
#  - energy guard every poll: traj_guard.py $GUARD_ARGS (SHARC diagnostics.py criteria; optional --handoff and
#    --time-cap) -> STOPPED.json with T_use (data kept) or HANDOFF.json (exit 2) -> $HANDOFF_CMD in this job;
#  - pruning: keep the last $KEEP_JOBIPH per-step JobIph files in restart/ (plus every $SNAP_EVERY-th step moved to
#    snap/ when set), or run $PRUNE_CMD instead;
#  - watchdog: no output for $STALL_MIN min -> kill the process group and continue from the restart files;
#  - the OpenMolcas output of failed QM jobs (no "Happy landing") is copied into prep/ before the scratch is wiped;
#  - the same step failing twice (deterministic) -> traj_guard.py --stop -> STOPPED.json (data up to that step kept);
#  - a signal exit (scancel / time limit) ends the job: resubmit to continue.
# Exit codes (those of the hpc-s3df job layer): 0 final (DONE / STOPPED / hand-off command finished), 3 no trajectory
# input, 4 deterministic (bad restart.ctrl, step-0/1 FAIL, crash before any restart file), 75 retryable (signal or
# time limit, repeated failures with restart files: resubmit continues), 1 duplicate job (lock held by a live job).
# Job layer: if $AUQ_JOB_SH (set by `auqjob submit`; or $AUQJOB_SH) points at skills/hpc-s3df/scripts/auqjob/
# auqjob_job.sh it is sourced, and auq_begin (strict mode, run/<key>.json, heartbeat), auq_progress <step> <nsteps>
# and auq_end <rc> <reason> are called; AUQ_PGID is set to SHARC's process group so the wrapper's TERM handler stops
# it. Each call is guarded by `type auq_x`, so the runner works the same without the wrapper.
#
# Environment (all optional except SHARC_X):
#  SHARC_X        patched sharc.x (required)          PY            python with numpy (default python3)
#  SHARC_TOOLS    folder with traj_guard.py, sharc_ctrl_check.py, check_step0/1.py, sharc_io.py
#                 (default: this script's folder if they are there, else $PROJ/tools)
#  AUQ_LIB        AUQChem lib/ (auqlib.sharc_io); default $SHARC_TOOLS/../../../lib when that exists
#  AUQ_COMMON     project shell file sourced first (default slurm/_common.sh if present)
#  TRAJ_LIST      list file for arrays (default work/traj/list.txt)
#  SCRATCH_ROOT   node-local scratch that holds the SHARC_MOLCAS scratchdir (default $TMPDIR/auq_sharc_<job>; only a
#                 default one is deleted at exit)
#  STALL_MIN 45 | STALL_SEC | POLL_SEC 60 | KILL_GRACE 30 | MAX_ATTEMPTS 4 | KEEP_JOBIPH 3 | SNAP_EVERY | PRUNE_CMD
#  STEP0_CHECK auto|on|off | STEP0_MAX_FIX 2 | STEP1_CHECK auto|on|off | GUARD_ARGS | HANDOFF_CMD | QM_WRAPPER
# Tested 2026-11-23: bash -n and tests/test_runner_mock.sh (fake sharc.x and squeue: finish + resubmit no-op, energy
# guard, same step failing twice, stall -> restart -> finish, bad restart.ctrl, step-0 rephase + rerun, hand-off,
# auq_* hooks; 5 cases under the real auqjob_job.sh: 25/25). Provenance: generalised from the trajectory runners of three production SHARC projects.
# ----------------------------------------------------------------------------------------------------------------------
set -uo pipefail
if [[ -n ${AUQ_COMMON:-} ]]; then source "$AUQ_COMMON"; elif [[ -f slurm/_common.sh ]]; then source slurm/_common.sh; fi
type stamp >/dev/null 2>&1 || stamp() { echo "$(date '+%F %T') $*"; }
AUQ_JOB_SH=${AUQ_JOB_SH:-${AUQJOB_SH:-}}
if [[ -n $AUQ_JOB_SH && -f $AUQ_JOB_SH ]]; then source "$AUQ_JOB_SH"; fi
auq() { local f="auq_$1"; shift; if type "$f" >/dev/null 2>&1; then "$f" "$@" || true; fi; return 0; }
auq begin                                # (strict mode, cd to the submit dir, traps) - only with the job layer

PY=${PY:-python3}
: "${SHARC_X:?set SHARC_X to the patched sharc.x}"
here=$(cd "$(dirname "$0")" 2>/dev/null && pwd)
if [[ -z ${SHARC_TOOLS:-} ]]; then
  if [[ -f $here/traj_guard.py ]]; then SHARC_TOOLS=$here; else SHARC_TOOLS=${PROJ:-$PWD}/tools; fi
fi
[[ -f $SHARC_TOOLS/traj_guard.py ]] || { echo "traj_guard.py not found in SHARC_TOOLS=$SHARC_TOOLS"; exit 3; }
if [[ -z ${AUQ_LIB:-} && -d $SHARC_TOOLS/../../../lib/auqlib ]]; then AUQ_LIB=$(cd "$SHARC_TOOLS/../../../lib" && pwd); fi
[[ -n ${AUQ_LIB:-} ]] && export AUQ_LIB
STALL_SEC=${STALL_SEC:-$(( ${STALL_MIN:-45} * 60 ))}
POLL_SEC=${POLL_SEC:-60}; KILL_GRACE=${KILL_GRACE:-30}; MAX_ATTEMPTS=${MAX_ATTEMPTS:-4}; KEEP_JOBIPH=${KEEP_JOBIPH:-3}
STEP0_CHECK=${STEP0_CHECK:-auto}; STEP0_MAX_FIX=${STEP0_MAX_FIX:-2}; STEP1_CHECK=${STEP1_CHECK:-auto}
read -r -a GUARD <<< "${GUARD_ARGS:-}"
guard() { "$PY" "$SHARC_TOOLS/traj_guard.py" --traj . "${GUARD[@]}" "$@"; }

L=${TRAJ_LIST:-work/traj/list.txt}
traj=${1:-$(sed -n "${SLURM_ARRAY_TASK_ID:-1}p" "$L" 2>/dev/null)}
[[ -n $traj && -f $traj/input ]] || { echo "no trajectory for task ${SLURM_ARRAY_TASK_ID:-1} in $L"; exit 3; }
traj=$(readlink -f "$traj"); cd "$traj" || exit 3; echo "trajectory $traj"
jobid=${SLURM_JOB_ID:-$$}

handoff() {  # HANDOFF.json: the trajectory continues on the ground state (caller's method), never again in SHARC
  if [[ -z ${HANDOFF_CMD:-} ]]; then echo "HANDOFF.json present; set HANDOFF_CMD to continue on the ground state"; exit 0; fi
  stamp "hand-off: $HANDOFF_CMD"; local rc=0; bash -c "$HANDOFF_CMD" || rc=$?; stamp "hand-off command ended (exit $rc)"; exit $rc
}
[[ -f DONE.json ]] && { echo "finished (DONE.json): nothing to do"; exit 0; }
[[ -f HANDOFF.json ]] && handoff
[[ -f STOPPED.json ]] && { echo "stopped (STOPPED.json): never continued"; cat STOPPED.json; exit 0; }
if [[ -f .running_job ]] && other=$(cat .running_job) && [[ "$other" != "$jobid" ]] && \
   [[ -n "$(squeue -h -j "$other" -o %i 2>/dev/null || true)" ]]; then
  echo "job $other is already running this trajectory - duplicate job $jobid stops"; exit 1
fi
scratch_owned=0
if [[ -z ${SCRATCH_ROOT:-} ]]; then SCRATCH_ROOT=${TMPDIR:-/tmp}/auq_sharc_$jobid; scratch_owned=1; fi
mkdir -p "$SCRATCH_ROOT"
echo "$jobid" > .running_job
on_exit() {
  local rc=$? why
  rm -f .running_job; (( scratch_owned )) && rm -rf "$SCRATCH_ROOT"
  case $rc in
    0) why=done; [[ -f STOPPED.json ]] && why=stopped; [[ -f HANDOFF.json ]] && why=handoff ;;
    3) why=input-missing ;; 4) why=failed-deterministic ;; 75) why=retryable ;; *) why=failed ;;
  esac
  auq end "$rc" "sharc-$why"; exit "$rc"
}
trap on_exit EXIT

ncpu=$(awk '/^ncpu/ {print $2}' QM/MOLCAS.resources 2>/dev/null); th=$(( ${SLURM_CPUS_PER_TASK:-1} / ${ncpu:-1} ))
(( th < 1 )) && th=1
export OMP_NUM_THREADS=$th MOLCAS_THREADS=$th MKL_NUM_THREADS=$th
export PY SHARC_X SCRATCH_ROOT
echo "$SHARC_X $(sha1sum < "$SHARC_X" | cut -c1-12) job $jobid ncpu ${ncpu:-1} x $th threads" >> sharc_binary.txt
if [[ -n ${QM_WRAPPER:-} && -f QM/runQM.sh ]] && ! grep -qF "$QM_WRAPPER" QM/runQM.sh; then
  sed -i "s|\"\$SHARC/bin/SHARC_MOLCAS.py\"|\"$QM_WRAPPER\"|; s|\$SHARC/bin/SHARC_MOLCAS.py|$QM_WRAPPER|" QM/runQM.sh
  echo "QM wrapper: $QM_WRAPPER"
fi

progress() { { stat -c %Y output.* QM/QM.log 2>/dev/null || true; } | sort -n | tail -1; }
laststep() { awk '!/^#/ && NF >= 7 {s = $1} END {print (NR ? s + 0 : -1)}' output.lis 2>/dev/null || echo -1; }
tmax=$(awk '/^tmax/ {print $2}' input); dt=$(awk '/^stepsize/ {print $2}' input)
nsteps=$(awk -v tm="$tmax" -v dt="$dt" 'BEGIN {printf "%d", (dt > 0 ? tm / dt + 0.5 : 0)}')
done_check() { awk -v tm="$tmax" -v dt="$dt" '!/^#/ && NF >= 7 {t = $2} END {exit !(t + 0 >= tm - dt / 2)}' output.lis 2>/dev/null; }
step0_wanted() { [[ $STEP0_CHECK == on || ( $STEP0_CHECK == auto && -f prep/QM.out ) ]]; }
step1_wanted() { [[ $STEP1_CHECK == on || ( $STEP1_CHECK == auto && -f step0_check.txt ) ]]; }
has_step() { "$PY" - "$1" <<'EOF' 2>/dev/null
import sys; sys.path.insert(0, __import__("os").environ["SHARC_TOOLS"])
from sharc_io import read_outdat
sys.exit(0 if len(read_outdat("output.dat", max_steps=int(sys.argv[1]) + 1)["steps"]) > int(sys.argv[1]) else 1)
EOF
}
export SHARC_TOOLS
stop_sharc() { kill -- -"$pid" 2>/dev/null || true; sleep "${1:-5}"; kill -9 -- -"$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; }
failed_at() {  # the same step failing twice is deterministic: stop there (STOPPED.json), data kept
  local s; s=$(laststep); mkdir -p prep
  echo "$(date '+%F %T') job $jobid attempt $attempt: $1 after step $s" >> prep/failures.txt
  if (( s >= 0 )) && (( $(grep -c "after step $s\$" prep/failures.txt || true) >= 2 )); then
    guard --stop "$1; second failure after step $s (deterministic)" || true
    echo "-> STOPPED.json (data up to step $s kept)"; [[ -f HANDOFF.json ]] && handoff; exit 0
  fi
}
keep_qm_failure() {  # node-local scratch is wiped at job end: keep the OpenMolcas output of the failed QM jobs
  local d o j; d="prep/qm_failure_after_step$(laststep)_job${jobid}_attempt$attempt"
  while IFS= read -r o; do
    [[ $(tail -n 10 "$o") == *"Happy landing"* ]] && continue
    j=$(basename "$(dirname "$o")"); mkdir -p "$d/$j"
    cp "$o" "${o%.out}.err" "$(dirname "$o")/MOLCAS.input" "$d/$j/" 2>/dev/null || true
  done < <(find "$SCRATCH_ROOT" -maxdepth 4 -name MOLCAS.out 2>/dev/null)
  [[ -d $d ]] && echo "OpenMolcas output of the failed QM job(s) kept in $traj/$d"; return 0
}
prune_restart() {  # keep the last KEEP_JOBIPH per-step JobIph files (+ every SNAP_EVERY-th step in snap/)
  if [[ -n ${PRUNE_CMD:-} ]]; then bash -c "$PRUNE_CMD" || true; return 0; fi
  local f n
  for f in $( { ls restart/MOLCAS.*.JobIph.* 2>/dev/null || true; } | awk -F. '$NF ~ /^[0-9]+$/ {print $NF, $0}' | \
              sort -n | awk -v k="$KEEP_JOBIPH" '{a[NR] = $2} END {for (i = 1; i <= NR - k; i++) print a[i]}'); do
    n=${f##*.}
    if [[ -n ${SNAP_EVERY:-} ]] && (( n % SNAP_EVERY == 0 )); then mkdir -p snap; mv -n "$f" snap/ 2>/dev/null || true; fi
    rm -f "$f"
  done
  return 0
}

start_checks() {  # restart.ctrl, step 0, step 1. Returns 2 when step 0 must be rerun (SHARC stopped); exits on FAIL
  local rc nfix
  if [[ ! -s sharc_ctrl_check.txt && -f restart.ctrl ]]; then
    rc=0; "$PY" "$SHARC_TOOLS/sharc_ctrl_check.py" --traj . > sharc_ctrl_check.txt 2>&1 || rc=$?
    if (( rc == 1 )); then cat sharc_ctrl_check.txt; echo "-> stopping SHARC"; stop_sharc 1; exit 4; fi
    (( rc == 2 )) && rm -f sharc_ctrl_check.txt
  fi
  if step0_wanted && [[ ! -f step0_check.txt ]] && has_step 0; then
    nfix=0; [[ -f prep/coeff_rephased ]] && nfix=$(wc -l < prep/coeff_rephased)
    rc=0; "$PY" "$SHARC_TOOLS/check_step0.py" --traj . $( (( nfix < STEP0_MAX_FIX )) && echo --fix) > step0_check.txt 2>&1 || rc=$?
    cat step0_check.txt
    if (( rc == 2 )); then          # coefficients rewritten in SHARC's own diagonal basis: rerun step 0
      stop_sharc 1; mkdir -p prep; mv step0_check.txt "prep/step0_check_before_rephasing_$((nfix + 1)).txt"
      date >> prep/coeff_rephased
      rm -f output.dat output.lis output.log output.xyz output.dat.ext restart.ctrl restart.traj sharc_ctrl_check.txt
      [[ -d prep/restart_seed ]] && { cp prep/restart_seed/* restart/ 2>/dev/null || true; }
      return 2
    elif (( rc != 0 )); then echo "STEP-0 CHECK FAILED -> stopping SHARC"; stop_sharc 1; exit 4; fi
  fi
  if step1_wanted && [[ ! -s step1_check.txt ]]; then
    rc=0; "$PY" "$SHARC_TOOLS/check_step1.py" --traj . > step1_check.tmp 2>&1 || rc=$?
    if (( rc == 3 )); then rm -f step1_check.tmp
    else
      mv step1_check.tmp step1_check.txt; cat step1_check.txt
      (( rc == 0 )) || { echo "STEP-1 CHECK FAILED -> stopping SHARC"; stop_sharc 1; exit 4; }
    fi
  fi
  return 0
}

for (( attempt = 1; attempt <= MAX_ATTEMPTS; attempt++ )); do
  if [[ -f restart.ctrl && -f output.dat ]] && ! grep -q "^restart" input; then sed -i '1i restart' input; fi
  setsid "$SHARC_X" input > sharc.out 2> sharc.err &
  pid=$!; AUQ_PGID=$pid; t0=$(date +%s); stalled=0; rephase=0; lastrep=-2
  while kill -0 "$pid" 2>/dev/null; do
    start_checks || { rephase=1; break; }
    prune_restart
    gr=0; msg=$(guard) || gr=$?
    if (( gr )); then
      (( gr == 2 )) && echo "HAND-OFF -> HANDOFF.json: $msg" || echo "ENERGY GUARD -> STOPPED.json: $msg"
      stop_sharc 5; [[ -f HANDOFF.json ]] && handoff; exit 0
    fi
    s=$(laststep); (( s != lastrep )) && { auq progress "$s" "$nsteps" "SHARC step"; lastrep=$s; }
    last=$(progress); last=${last:-$t0}; (( last < t0 )) && last=$t0
    if (( $(date +%s) - last > STALL_SEC )); then
      echo "$(date '+%F %T') no progress for $STALL_SEC s - killing the stalled run (attempt $attempt)"
      stop_sharc "$KILL_GRACE"; stalled=1; break
    fi
    sleep "$POLL_SEC"
  done
  rc=0; (( rephase )) || wait "$pid" 2>/dev/null || rc=$?
  (( rephase )) || auq progress "$(laststep)" "$nsteps" "SHARC step"
  (( rephase || stalled )) || start_checks || rephase=1      # a run that ended between two polls is checked too
  (( rephase )) && { attempt=$((attempt - 1)); continue; }
  gr=0; msg=$(guard) || gr=$?
  (( gr == 2 )) && { echo "HAND-OFF (last steps) -> HANDOFF.json: $msg"; handoff; }
  (( gr )) && { echo "ENERGY GUARD (last steps) -> STOPPED.json: $msg"; [[ -f HANDOFF.json ]] && handoff; exit 0; }
  if (( ! stalled && rc == 0 )); then
    if done_check; then
      "$PY" -c "import json,datetime;json.dump(dict(t_fs=float('$tmax'),finished=str(datetime.datetime.now())),open('DONE.json','w'))"
      prune_restart; stamp "trajectory finished (t = $tmax fs)"; exit 0
    fi
    echo "SHARC exited 0 before tmax"; failed_at "SHARC exit 0 before tmax"
  fi
  (( ! stalled && rc >= 128 )) && { echo "SHARC killed from outside (signal $((rc - 128))): resubmit to continue"; exit 75; }
  keep_qm_failure
  if (( stalled )); then failed_at "SHARC stalled"; else tail -5 output.log 2>/dev/null || true; failed_at "SHARC exit $rc"; fi
  [[ -f restart.ctrl ]] || { echo "no restart files yet - cannot continue"; exit 4; }
done
echo "SHARC failed repeatedly - stopping (resubmit continues from the restart files)"; exit 75
