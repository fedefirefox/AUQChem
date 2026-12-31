# SPDX-License-Identifier: Apache-2.0
# auqjob_job.sh - job-side wrapper, sourced first by every .slurm file submitted with `auqjob submit`
# (which exports AUQ_JOB_SH=<this file> and AUQ_ENV_FILE=<per-submission settings>). Bash >= 4.
#
#   source "${AUQ_JOB_SH:?submit with auqjob}"
#   auq_begin                         strict mode, cd project, run/<key>.json, heartbeat (dies with the job)
#   auq_set_unit; unit=$AUQ_UNIT_VALUE   this task's unit (index map line or AUQ_UNIT); auq_unit prints it
#   auq_need <file>...                missing input -> exit 3 (resume never retries it blindly)
#   auq_run [--stall-min N] [--grace-min N] [--retries N] [--progress GLOB] [--marker FILE[:TEXT]]
#           [--check CMD] [--before CMD] [--name X] [--return] -- cmd ...   (--before runs before every attempt)
#                                     --return: a stall left after the retries returns 75 and a failure returns its rc
#                                     to the caller instead of ending the job (callers with their own retry policy,
#                                     e.g. openmolcas run_molcas.sh); time limit, deadline, check-stop still end it.
#                                     Call auq_run in the job shell itself, not in a ( subshell ): the TERM/USR1 traps
#                                     and the heartbeat live there.
#   auq_progress <i> <n> [msg]        "state 9 of 16" for status (WILL-TIMEOUT estimate)
#   auq_end [rc] [reason]             run/<key>.end.json (rc, reason, wall, core-h); exits rc
#
# auq_run: cmd runs in its own session (setsid). Stall = none of the declared progress files (and run/<key>.progress)
# changed for stall_min -> TERM to the process GROUP, AUQ_KILL_GRACE_S (60) later KILL; retried `retries` times.
# Finish-hang: marker present while cmd is still alive after grace_min -> TERM/KILL the group, treated as done.
# Deadline: run/<key>.deadline (epoch seconds, re-read every poll) -> stop, exit 75. Slurm --signal=B:USR1@<s> (submit:
# 600 s, rerun 300 s, at most a quarter of the time limit, at least 60 s) -> run/<key>.timelimit, stop the group (AUQ_USR1_ACTION=term|forward|wait), exit 75; restart=none logs TIMELIMIT-LOST.
# NEVER SIGSTOP: a stopped process holds its cores and ignores TERM (audit F5). No external watcher signals the job.
# Exit codes: 0 done | 3 missing input | 4 deterministic failure (failed again after the retries) | 75 retryable.
# Tested 2026-11-23: auqjob/tests/test_jobwrapper.py (fake programs: hang after the marker, stall, crash, USR1).

# The environment is not inherited: submit scrubs EXPORT_SCRUB from the exported shell, and the same names
# (AUQ_SCRUB, ':'-separated) are cleared here again, because some sites set them in every job (ETH Euler:
# OMP_NUM_THREADS = the allocated cores). The stage's own `export =` values (the env file, sourced next) and the
# values the stage script sets after this file are kept. auq_begin logs what was cleared.
AUQ_SCRUBBED=""
_auq_s=${AUQ_SCRUB:-}                # callers may source this file under `set -u` (run_trajectory.slurm does)
for _auq_v in ${_auq_s//:/ }; do
  if [[ $_auq_v =~ ^[A-Za-z_][A-Za-z0-9_]*$ && -n ${!_auq_v+x} ]]; then
    AUQ_SCRUBBED+="${AUQ_SCRUBBED:+ }$_auq_v=${!_auq_v}"
    unset "$_auq_v"
  fi
done
unset _auq_v _auq_s

if [[ -n ${AUQ_ENV_FILE:-} && -f ${AUQ_ENV_FILE} ]]; then
  # shellcheck disable=SC1090
  source "$AUQ_ENV_FILE"
fi

auq_log() { printf '%s auqjob[%s] %s\n' "$(date '+%F %T')" "${AUQ_KEY:-?}" "$*"; }

auq_key() {
  if [[ -n ${SLURM_ARRAY_JOB_ID:-} && -n ${SLURM_ARRAY_TASK_ID:-} ]]; then
    echo "${SLURM_ARRAY_JOB_ID}_${SLURM_ARRAY_TASK_ID}"
  elif [[ -n ${SLURM_JOB_ID:-} ]]; then
    echo "$SLURM_JOB_ID"
  else
    echo "local-$$"
  fi
}

_auq_json_str() { local s=${1//\\/\\\\}; s=${s//\"/\\\"}; printf '"%s"' "$s"; }

auq_begin() {
  set -euo pipefail
  shopt -s inherit_errexit 2>/dev/null || true
  AUQ_PROJECT_DIR=${AUQ_PROJECT_DIR:-${SLURM_SUBMIT_DIR:-$PWD}}
  cd "$AUQ_PROJECT_DIR"
  AUQ_KEY=$(auq_key)
  AUQ_RUN_DIR=${AUQ_RUN_DIR:-$AUQ_PROJECT_DIR/run}
  mkdir -p "$AUQ_RUN_DIR"
  AUQ_T0=$(date +%s)
  AUQ_ENDED=0
  AUQ_GOT_USR1=0
  AUQ_GOT_TERM=0
  AUQ_CHILD=""
  AUQ_PGID=""
  local tl=${AUQ_TIME_LIMIT:-}
  {
    printf '{"start": %s, "host": %s, "job": %s, "stage": %s, "unit": %s, "time_limit": %s, "pid": %s, ' \
      "$AUQ_T0" "$(_auq_json_str "$(hostname)")" "$(_auq_json_str "$AUQ_KEY")" "$(_auq_json_str "${AUQ_STAGE:-}")" \
      "$(_auq_json_str "${AUQ_UNIT:-}")" "$(_auq_json_str "$tl")" "$$"
    printf '"cpus": %s, "restart": %s}\n' "${SLURM_CPUS_PER_TASK:-1}" "$(_auq_json_str "${AUQ_RESTART:-none}")"
  } > "$AUQ_RUN_DIR/$AUQ_KEY.json.new"
  mv -f "$AUQ_RUN_DIR/$AUQ_KEY.json.new" "$AUQ_RUN_DIR/$AUQ_KEY.json"
  auq_log "begin stage=${AUQ_STAGE:-?} host=$(hostname) restart=${AUQ_RESTART:-none} limit=${tl:-?}"
  auq_log "env MOLCAS_MEM=${MOLCAS_MEM:-unset} MOLCAS_THREADS=${MOLCAS_THREADS:-unset} OMP_NUM_THREADS=${OMP_NUM_THREADS:-unset} MKL_NUM_THREADS=${MKL_NUM_THREADS:-unset} PYTHONPATH=${PYTHONPATH:-unset}"
  if [[ -n ${AUQ_SCRUBBED:-} ]]; then
    auq_log "cleared from the job environment (EXPORT_SCRUB, set by the site; the stage sets its own): $AUQ_SCRUBBED"
  fi
  local hb="$AUQ_RUN_DIR/$AUQ_KEY.hb" me=$$ every=${AUQ_HB_S:-60}
  # heartbeat: a plain loop tied to this shell (kill -0 $me); it has no signal powers over the job
  ( trap - USR1 TERM EXIT; while kill -0 "$me" 2>/dev/null; do touch "$hb"; sleep "$every"; done ) &
  AUQ_HB_PID=$!
  trap '_auq_on_usr1' USR1
  trap '_auq_on_term' TERM
  trap '_auq_on_exit' EXIT
}

_auq_on_usr1() {
  AUQ_GOT_USR1=1
  date +%s > "$AUQ_RUN_DIR/$AUQ_KEY.timelimit"
  auq_log "USR1: the Slurm time limit is near (run/$AUQ_KEY.timelimit)"
}

_auq_on_term() {
  AUQ_GOT_TERM=1
  auq_log "TERM received (scancel, requeue or preemption)"
  if [[ -n ${AUQ_PGID:-} ]]; then _auq_stop_group "$AUQ_PGID" "${AUQ_CHILD:-}"; fi
  auq_end 75 signal-term
}

_auq_on_exit() {
  local rc=$? e="$AUQ_RUN_DIR/$AUQ_KEY.end.json"
  # an auq_end inside a subshell (e.g. unit=$(auq_unit)) already wrote the precise reason: keep it
  if [[ -f $e ]] && (( $(stat -c %Y "$e" 2>/dev/null || echo 0) >= ${AUQ_T0:-0} )); then AUQ_ENDED=1; fi
  if [[ ${AUQ_ENDED:-1} == 0 ]]; then
    _auq_write_end "$rc" "$([[ $rc == 0 ]] && echo done || echo script-error)"
  fi
  if [[ -n ${AUQ_HB_PID:-} ]]; then kill "$AUQ_HB_PID" 2>/dev/null || true; fi
}

auq_unit() {
  if [[ -n ${AUQ_UNIT:-} ]]; then echo "$AUQ_UNIT"; return 0; fi
  if [[ -n ${AUQ_INDEX_MAP:-} && -f ${AUQ_INDEX_MAP} ]]; then
    local n=$(( ${SLURM_ARRAY_TASK_ID:-0} + ${AUQ_OFFSET:-0} + 1 )) u
    u=$(sed -n "${n}p" "$AUQ_INDEX_MAP")
    if [[ -n $u ]]; then echo "$u"; return 0; fi
  fi
  auq_log "no unit for task ${SLURM_ARRAY_TASK_ID:-?} (AUQ_UNIT / AUQ_INDEX_MAP)"
  auq_end 3 input-missing
}

auq_set_unit() {
  # like auq_unit, but sets AUQ_UNIT_VALUE in the calling shell (no subshell, so a failure ends the job cleanly)
  if [[ -n ${AUQ_UNIT:-} ]]; then AUQ_UNIT_VALUE=$AUQ_UNIT; return 0; fi
  if [[ -n ${AUQ_INDEX_MAP:-} && -f ${AUQ_INDEX_MAP} ]]; then
    local n=$(( ${SLURM_ARRAY_TASK_ID:-0} + ${AUQ_OFFSET:-0} + 1 ))
    AUQ_UNIT_VALUE=$(sed -n "${n}p" "$AUQ_INDEX_MAP")
    if [[ -n $AUQ_UNIT_VALUE ]]; then return 0; fi
  fi
  auq_log "no unit for task ${SLURM_ARRAY_TASK_ID:-?} (AUQ_UNIT / AUQ_INDEX_MAP)"
  auq_end 3 input-missing
}

auq_need() {
  local f
  for f in "$@"; do
    if [[ ! -e $f ]]; then
      auq_log "MISSING INPUT $f"
      auq_end 3 input-missing
    fi
  done
}

auq_progress() {
  local p="$AUQ_RUN_DIR/$AUQ_KEY.progress"
  printf '%s %s %s\n' "$1" "$2" "${3:-}" > "$p.new"
  mv -f "$p.new" "$p"
}

_auq_abs() { if [[ $1 == /* ]]; then echo "$1"; else echo "$AUQ_PROJECT_DIR/$1"; fi; }

_auq_newest() {
  # newest mtime (epoch) among the files matching the glob $1 (0 if none)
  local m=0 f t
  for f in $1; do
    if [[ -e $f ]]; then
      t=$(stat -c %Y "$f" 2>/dev/null || echo 0)
      if (( t > m )); then m=$t; fi
    fi
  done
  echo "$m"
}

_auq_marker_ok() {
  local spec=$1 f t=""
  [[ -n $spec ]] || return 1
  f=${spec%%:*}
  if [[ $spec == *:* ]]; then t=${spec#*:}; fi
  f=$(_auq_abs "$f")
  [[ -f $f ]] || return 1
  [[ -z $t ]] && return 0
  grep -qF -- "$t" "$f"
}

_auq_stop_group() {
  # TERM the process group, wait up to AUQ_KILL_GRACE_S, then KILL. Never STOP.
  local pg=$1 pid=${2:-} i
  kill -TERM -- "-$pg" 2>/dev/null || true
  for (( i = 0; i < ${AUQ_KILL_GRACE_S:-60}; i++ )); do
    if ! kill -0 -- "-$pg" 2>/dev/null; then return 0; fi
    sleep 1
  done
  auq_log "process group $pg still alive after TERM: KILL"
  kill -KILL -- "-$pg" 2>/dev/null || true
  return 0
}

auq_run() {
  local stall=${AUQ_STALL_MIN:-0} grace=${AUQ_GRACE_MIN:-10} retries=${AUQ_RETRIES:-1}
  local progress=${AUQ_PROGRESS:-} marker=${AUQ_MARKER:-} check=${AUQ_CHECK:-} name=main before="" ret=0
  while [[ $# -gt 0 ]]; do
    case $1 in
      --stall-min) stall=$2; shift 2 ;;
      --grace-min) grace=$2; shift 2 ;;
      --retries) retries=$2; shift 2 ;;
      --progress) progress=$2; shift 2 ;;
      --marker) marker=$2; shift 2 ;;
      --check) check=$2; shift 2 ;;
      --name) name=$2; shift 2 ;;
      --before) before=$2; shift 2 ;;
      --return) ret=1; shift ;;
      --) shift; break ;;
      *) break ;;
    esac
  done
  [[ $# -gt 0 ]] || { auq_log "auq_run: no command"; auq_end 4 failed-deterministic; }
  local unit=${AUQ_UNIT_VALUE:-${AUQ_UNIT:-}}
  progress=${progress//\{unit\}/$unit}
  marker=${marker//\{unit\}/$unit}
  local pglob="" poll=${AUQ_POLL_S:-60} dl="$AUQ_RUN_DIR/$AUQ_KEY.deadline" pgf="$AUQ_RUN_DIR/$AUQ_KEY.$name.pgid"
  if [[ -n $progress ]]; then pglob=$(_auq_abs "$progress"); fi
  local stall_s grace_s
  stall_s=$(awk -v m="$stall" 'BEGIN { printf "%d", m * 60 }')
  grace_s=$(awk -v m="$grace" 'BEGIN { printf "%d", m * 60 }')
  local attempt=0 rc reason now last t seen pid
  while :; do
    attempt=$(( attempt + 1 ))
    if [[ -n $before ]]; then eval "$before"; fi
    auq_log "run $name attempt $attempt: $*"
    rm -f "$pgf"
    setsid -w bash -c 'echo $$ > "$0"; exec "$@"' "$pgf" "$@" &
    pid=$!
    AUQ_CHILD=$pid
    for (( t = 0; t < 50; t++ )); do [[ -s $pgf ]] && break; sleep 0.1; done
    AUQ_PGID=$(cat "$pgf" 2>/dev/null || echo "$pid")
    local t0
    t0=$(date +%s)
    seen=0
    reason=""
    while kill -0 "$pid" 2>/dev/null; do
      now=$(date +%s)
      if [[ -n $marker ]] && _auq_marker_ok "$marker"; then
        if (( seen == 0 )); then
          seen=$now
        elif (( now - seen >= grace_s )); then
          auq_log "HUNG-AFTER-DONE: marker present for $(( (now - seen) / 60 )) min while $name still runs: TERM group"
          _auq_stop_group "$AUQ_PGID" "$pid"; reason=hung-after-done; break
        fi
      fi
      if (( stall_s > 0 )) && (( seen == 0 )); then
        last=$t0
        if [[ -n $pglob ]]; then
          t=$(_auq_newest "$pglob"); if (( t > last )); then last=$t; fi
        fi
        if [[ -f $AUQ_RUN_DIR/$AUQ_KEY.progress ]]; then
          t=$(stat -c %Y "$AUQ_RUN_DIR/$AUQ_KEY.progress"); if (( t > last )); then last=$t; fi
        fi
        if (( now - last > stall_s )); then
          auq_log "STALLED: no progress for $(( (now - last) / 60 )) min (stall_min $stall): TERM group"
          _auq_stop_group "$AUQ_PGID" "$pid"; reason=stalled; break
        fi
      fi
      if [[ -f $dl ]]; then
        t=$(cat "$dl" 2>/dev/null || echo 0)
        if [[ $t =~ ^[0-9]+$ ]] && (( t > 0 && now > t )); then
          auq_log "DEADLINE $(date -d "@$t" '+%F %T' 2>/dev/null || echo "$t") passed: TERM group"
          _auq_stop_group "$AUQ_PGID" "$pid"; reason=deadline; break
        fi
      fi
      if [[ -n $check ]] && ! ( cd "$AUQ_PROJECT_DIR" && eval "$check" ) >/dev/null 2>&1; then
        auq_log "CHECK-STOP: '$check' failed: TERM group"
        _auq_stop_group "$AUQ_PGID" "$pid"; reason=check-stop; break
      fi
      if (( AUQ_GOT_USR1 )); then
        case ${AUQ_USR1_ACTION:-term} in
          forward) kill -USR1 -- "-$AUQ_PGID" 2>/dev/null || true; AUQ_USR1_ACTION=wait ;;
          wait) : ;;
          *) _auq_stop_group "$AUQ_PGID" "$pid"; reason=timelimit; break ;;
        esac
      fi
      sleep "$poll" &
      wait $! 2>/dev/null || true
    done
    rc=0
    wait "$pid" 2>/dev/null || rc=$?
    AUQ_PGID=""
    if [[ -z $reason ]] && (( AUQ_GOT_USR1 )); then reason=timelimit; fi
    case $reason in
      hung-after-done) auq_log "$name treated as done (marker present)"; return 0 ;;
      timelimit|deadline)
        if [[ ${AUQ_RESTART:-none} == none ]]; then auq_log "TIMELIMIT-LOST: restart=none, the work of this run is lost"; fi
        auq_end 75 timelimit ;;
      check-stop) auq_end "${AUQ_CHECK_RC:-0}" check-stop ;;
      stalled)
        if (( attempt <= retries )); then auq_log "retry after stall ($attempt of $retries)"; continue; fi
        if (( ret )); then auq_log "$name stalled after $attempt attempt(s): rc 75 to the caller"; return 75; fi
        auq_end 75 stalled ;;
    esac
    if (( rc == 0 )); then
      if [[ -n $marker ]] && ! _auq_marker_ok "$marker"; then
        auq_log "$name exited 0 but the marker ($marker) is missing"
        rc=1
      else
        auq_log "$name finished rc=0"
        return 0
      fi
    fi
    if (( rc >= 128 )); then
      auq_log "$name killed by signal $(( rc - 128 )) from outside"
      if (( ret )); then return 75; fi
      auq_end 75 signal
    fi
    if (( attempt <= retries )); then auq_log "$name failed rc=$rc: retry ($attempt of $retries)"; continue; fi
    auq_log "$name failed rc=$rc after $attempt attempt(s): deterministic"
    if (( ret )); then return "$rc"; fi
    auq_end 4 failed-deterministic
  done
}

_auq_write_end() {
  local rc=$1 reason=$2 now wall
  now=$(date +%s)
  wall=$(( now - ${AUQ_T0:-$now} ))
  local coreh
  coreh=$(awk -v w="$wall" -v c="${SLURM_CPUS_PER_TASK:-1}" 'BEGIN { printf "%.3f", w * c / 3600 }')
  printf '{"rc": %s, "reason": "%s", "end": %s, "wall_s": %s, "core_h": %s, "host": "%s"}\n' \
    "$rc" "$reason" "$now" "$wall" "$coreh" "$(hostname)" > "$AUQ_RUN_DIR/$AUQ_KEY.end.json.new"
  mv -f "$AUQ_RUN_DIR/$AUQ_KEY.end.json.new" "$AUQ_RUN_DIR/$AUQ_KEY.end.json"
  AUQ_ENDED=1
}

auq_end() {
  local rc=${1:-0} reason=${2:-}
  if [[ -z $reason ]]; then reason=$([[ $rc == 0 ]] && echo done || echo failed); fi
  if [[ ${AUQ_ENDED:-0} == 0 ]]; then
    _auq_write_end "$rc" "$reason"
    auq_log "end rc=$rc reason=$reason wall=$(( $(date +%s) - ${AUQ_T0:-0} ))s"
  fi
  if [[ -n ${AUQ_HB_PID:-} ]]; then kill "$AUQ_HB_PID" 2>/dev/null || true; fi
  exit "$rc"
}
