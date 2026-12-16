#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# run_molcas.sh - robust runner for ONE OpenMolcas input (sourceable function library + CLI + selftest).
#
# Purpose: private node-local WorkDir, explicit memory/threads, success = "Happy landing" AND every file the input
#   copies back to $CurrDir, retry ONLY retryable failures (timeout/stall), keep every log. Stall/time-limit
#   supervision is the job layer's: when the hpc-s3df job wrapper (auqjob_job.sh, function auq_run) is sourced, the run
#   is delegated to it; otherwise an optional plain `timeout` (MOLCAS_TIMEOUT) is the only supervision. No watcher
#   process, never SIGSTOP (an external SIGSTOP watcher once hung two finished jobs for 27 h and 9 h).
# Usage:
#   source run_molcas.sh;  rc=0; run_molcas name.input || rc=$?      # NOT "run_molcas x; rc=$?" under set -e
#   bash run_molcas.sh name.input [--expect FILE ...]                 # same, from a shell
#   bash run_molcas.sh selftest                                       # fake pymolcas, no cluster, ~15 s
# Environment (inputs):
#   MOLCAS            OpenMolcas build or overlay dir containing pymolcas            (required)
#   MOLCAS_ENV        optional conda prefix with the runtime libraries (bin -> PATH, lib -> LD_LIBRARY_PATH)
#   MKLROOT           optional; $MKLROOT/lib/intel64 is added to LD_LIBRARY_PATH
#   AUQ_SCRATCH       node-local scratch root for WorkDirs (site.conf; default ${TMPDIR:-/tmp}); refused under $HOME
#   AUQ_MOLCAS_MEM_MB memory per OpenMolcas process (MB). Under Slurm, default = 75 % of the job memory; an inherited
#                     MOLCAS_MEM is ignored there (reported) unless MOLCAS_MEM_FROM_JOB=1 (set by the job script)
#   MOLCAS_THREADS    under Slurm forced to SLURM_CPUS_PER_TASK (pymolcas resets OMP_NUM_THREADS to it; default 1)
#   AUQ_MKL_THREADS_PT2 (1)  MKL threads for an input with &CASPT2 (OpenMP stays at MOLCAS_THREADS). MKL = OpenMP threads
#                     made many-root XMS-CASPT2 15-50x slower per coupling pair at random (MKL threads spinning on short
#                     ddot calls, worst on loaded nodes); MKL 1 gave ~1 s per pair instead of 30-90 s [validated 27 Nov 2026]
#                     Also every input with &RASSI: a 992-state RASSI-SO ran 15x faster per state pair with MKL 1 than
#                     with MKL 16, same node and same JobIph blocks [validated 27 Nov 2026]
#   MOLCAS_TIMEOUT    optional wall limit per attempt (s); must exceed any legitimate run (PT2: leave unset)
#   RUN_MOLCAS_RETRIES (1)  retries of retryable failures;   RUN_MOLCAS_SKIP_LANDED=1  skip a run that already landed
#   RUN_MOLCAS_EXPECT  extra files that must exist after landing (space separated)
# Outputs: <name>.log/.err/.status next to the input; earlier logs kept as <name>.log.prev_<stamp> / .attempt<k>.
# Return codes (= auqjob job codes): 0 landed + outputs present, 3 missing input/environment, 4 deterministic failure
#   (never retried: same input, same error), 75 retryable failure left after the retries (timeout / stall).
# Tested 23 Nov 2026: selftest with a fake pymolcas (land, landed-but-missing-copy, deterministic error, hang ->
#   timeout + retry, hang once -> retry lands, skip-landed, log preservation, set -e caller trap, MOLCAS_MEM scrub
#   under a fake Slurm env, home-scratch refusal, auq_run delegation, the array template). With the real v26.06 build
#   (local, H2/STO-3G SCF, 1 s): a normal run lands (rc 0, WorkDir removed); an input with a >>> COPY of a missing
#   file still prints "Happy landing", silently skips the next module, and is caught here (rc 4). Under the real
#   hpc-s3df auqjob_job.sh: tests/integration/test_run_molcas_under_auqjob.sh (18 checks: delegation, MOLCAS_MEM
#   scrub, missing COPY -> 4, stall -> TERM never SIGSTOP -> 75, finish-but-hung -> done, USR1 -> 75).
# Provenance: generalised from the run_molcas() of one project's site.sh (copied into four more projects) with the
#   fixes of a later project: `rc=$?` under set -e never reached (array script), MOLCAS_MEM=8000 leaking through
#   --export=ALL into 48 GB jobs (CASPT2 20-100x slower), and the silent end of an input at a failed >>> COPY.

_rm_say() { echo "[run_molcas] $*" >&2; }

# MOLCAS_MEM: never inherited silently (sets MOLCAS_MEM and RUN_MOLCAS_MEM_SOURCE)
molcas_mem_resolve() {
  local jobmem=""
  if [[ -n ${AUQ_MOLCAS_MEM_MB:-} ]]; then
    MOLCAS_MEM=$AUQ_MOLCAS_MEM_MB; RUN_MOLCAS_MEM_SOURCE="AUQ_MOLCAS_MEM_MB"
  elif [[ -n ${SLURM_JOB_ID:-} ]]; then
    if [[ -n ${SLURM_MEM_PER_NODE:-} ]]; then jobmem=$SLURM_MEM_PER_NODE
    elif [[ -n ${SLURM_MEM_PER_CPU:-} ]]; then jobmem=$(( SLURM_MEM_PER_CPU * ${SLURM_CPUS_PER_TASK:-1} )); fi
    if [[ -n ${MOLCAS_MEM:-} && ${MOLCAS_MEM_FROM_JOB:-0} == 1 ]]; then
      RUN_MOLCAS_MEM_SOURCE="MOLCAS_MEM set by the job script"
    elif [[ -n $jobmem ]]; then
      [[ -n ${MOLCAS_MEM:-} ]] && _rm_say "ignoring inherited MOLCAS_MEM=$MOLCAS_MEM (submitting shell?); using 75 % of the job memory"
      MOLCAS_MEM=$(( jobmem * 3 / 4 )); RUN_MOLCAS_MEM_SOURCE="75 % of the Slurm job memory ($jobmem MB)"
    elif [[ -n ${MOLCAS_MEM:-} ]]; then
      RUN_MOLCAS_MEM_SOURCE="inherited MOLCAS_MEM (no Slurm memory known: check it)"
    else
      MOLCAS_MEM=2000; RUN_MOLCAS_MEM_SOURCE="default 2000 MB (set AUQ_MOLCAS_MEM_MB)"
    fi
  elif [[ -n ${MOLCAS_MEM:-} ]]; then
    RUN_MOLCAS_MEM_SOURCE="MOLCAS_MEM from the environment"
  else
    MOLCAS_MEM=2000; RUN_MOLCAS_MEM_SOURCE="default 2000 MB (set AUQ_MOLCAS_MEM_MB)"
  fi
  export MOLCAS_MEM
}

molcas_threads_resolve() {
  if [[ -n ${SLURM_CPUS_PER_TASK:-} ]]; then MOLCAS_THREADS=$SLURM_CPUS_PER_TASK   # never the login shell's value
  else MOLCAS_THREADS=${MOLCAS_THREADS:-${OMP_NUM_THREADS:-1}}; fi
  export MOLCAS_THREADS OMP_NUM_THREADS=$MOLCAS_THREADS MKL_NUM_THREADS=$MOLCAS_THREADS OPENBLAS_NUM_THREADS=1
  export HDF5_USE_FILE_LOCKING=FALSE
  if [[ -z ${MKL_DEBUG_CPU_TYPE:-} ]] && grep -q AuthenticAMD /proc/cpuinfo 2>/dev/null; then
    export MKL_DEBUG_CPU_TYPE=5                                           # AVX2 kernels of MKL 2020 on AMD EPYC
  fi
}

# files the input copies back to $CurrDir (a failed >>> COPY ends the input silently and the log still lands)
molcas_expected_outputs() {
  sed -n -E 's/^[[:space:]]*>>>[[:space:]]*[Cc][Oo][Pp][Yy][[:space:]]+[^[:space:]]+[[:space:]]+\$CurrDir\/([^[:space:]]+).*/\1/p' "$1"
}

# 0 if <proj>.log landed and every expected output exists (prints the missing ones otherwise)
molcas_landed() {
  local inp=$1 proj f miss=0
  proj=$(basename "${inp%.input}")
  grep -q "Happy landing" "${proj}.log" 2>/dev/null || return 1
  for f in $(molcas_expected_outputs "$inp") ${RUN_MOLCAS_EXPECT:-}; do
    [[ -e $f ]] || { echo "$f"; miss=1; }
  done
  return $miss
}

run_molcas() {
  local inp="" proj wd rc attempt tries root missing stamp t0
  local -a expect=()
  while [[ $# -gt 0 ]]; do
    case $1 in
      --expect) expect+=("$2"); shift 2 ;;
      *) inp=$1; shift ;;
    esac
  done
  [[ ${#expect[@]} -gt 0 ]] && RUN_MOLCAS_EXPECT="${RUN_MOLCAS_EXPECT:-} ${expect[*]}"
  [[ -n $inp && -f $inp ]] || { _rm_say "input '$inp' not found in $PWD"; return 3; }
  [[ -n ${MOLCAS:-} && -x $MOLCAS/pymolcas ]] || { _rm_say "MOLCAS ('${MOLCAS:-}') has no executable pymolcas"; return 3; }
  proj=$(basename "${inp%.input}")
  if [[ ${RUN_MOLCAS_SKIP_LANDED:-0} == 1 && "${proj}.log" -nt "$inp" ]] && molcas_landed "$inp" >/dev/null; then
    _rm_say "$PWD/$inp already landed (outputs present): skipped"
    return 0
  fi
  root=${AUQ_SCRATCH:-${TMPDIR:-/tmp}}
  if [[ -n ${HOME:-} && ${ALLOW_HOME_SCRATCH:-${AUQ_ALLOW_HOME_SCRATCH:-0}} != 1 ]]; then
    case "$(cd "$root" 2>/dev/null && pwd -P || echo "$root")/" in
      "$(cd "$HOME" 2>/dev/null && pwd -P || echo "$HOME")"/*)
        _rm_say "scratch root $root is inside \$HOME (small quota; parallel WorkDirs filled it before): set AUQ_SCRATCH to node-local scratch"
        return 3 ;;
    esac
  fi
  mkdir -p "$root" || { _rm_say "cannot create scratch root $root"; return 3; }
  molcas_mem_resolve
  molcas_threads_resolve
  grep -qiE '^ *&(CASPT2|RASSI)' "$inp" 2>/dev/null && export MKL_NUM_THREADS=${AUQ_MKL_THREADS_PT2:-1}
  stamp=$(date +%Y%m%d_%H%M%S)
  [[ -s ${proj}.log ]] && mv "${proj}.log" "${proj}.log.prev_${stamp}"
  tries=$(( ${RUN_MOLCAS_RETRIES:-1} + 1 ))
  _rm_say "$PWD/$inp on $(hostname -s 2>/dev/null || hostname): threads $MOLCAS_THREADS (MKL $MKL_NUM_THREADS), MOLCAS_MEM $MOLCAS_MEM MB ($RUN_MOLCAS_MEM_SOURCE), scratch $root"
  for (( attempt = 1; attempt <= tries; attempt++ )); do
    rc=0
    [[ -s ${proj}.log ]] && mv "${proj}.log" "${proj}.log.attempt$((attempt - 1))"
    rm -f "${proj}.err" "${proj}.status"
    wd=$(mktemp -d "$root/molcas.${proj}.XXXXXX") || { _rm_say "mktemp failed in $root"; return 3; }
    t0=$SECONDS
    if declare -F auq_run >/dev/null; then                    # the job layer supervises (stall, deadline, finish-hang)
      # In the job shell itself (no subshell: its TERM/USR1 traps and heartbeat must see the run). --retries 0
      # --return: retries are decided here; progress = the stage's glob or this run's .log/.status; finish-hang
      # marker = this run's Happy landing (never the stage marker: an earlier input of the job would "fail" on it).
      auq_run --name "molcas:$proj" --retries 0 --return --progress "${AUQ_PROGRESS:-$PWD/$proj.*}" \
              --marker "$PWD/$proj.log:Happy landing" -- \
        env Project="$proj" WorkDir="$wd" PATH="${MOLCAS_ENV:+$MOLCAS_ENV/bin:}$PATH" \
            LD_LIBRARY_PATH="${MKLROOT:+$MKLROOT/lib/intel64:}${MOLCAS_ENV:+$MOLCAS_ENV/lib:}${LD_LIBRARY_PATH:-}" \
            "$MOLCAS/pymolcas" -f "$inp" || rc=$?
    elif [[ -n ${MOLCAS_TIMEOUT:-} ]]; then
      ( export Project="$proj" WorkDir="$wd" PATH="${MOLCAS_ENV:+$MOLCAS_ENV/bin:}$PATH" \
               LD_LIBRARY_PATH="${MKLROOT:+$MKLROOT/lib/intel64:}${MOLCAS_ENV:+$MOLCAS_ENV/lib:}${LD_LIBRARY_PATH:-}"
        timeout -k 60 "$MOLCAS_TIMEOUT" "$MOLCAS/pymolcas" -f "$inp" ) || rc=$?
    else
      ( export Project="$proj" WorkDir="$wd" PATH="${MOLCAS_ENV:+$MOLCAS_ENV/bin:}$PATH" \
               LD_LIBRARY_PATH="${MKLROOT:+$MKLROOT/lib/intel64:}${MOLCAS_ENV:+$MOLCAS_ENV/lib:}${LD_LIBRARY_PATH:-}"
        "$MOLCAS/pymolcas" -f "$inp" ) || rc=$?
    fi
    rm -rf "$wd"
    if grep -q "Happy landing" "${proj}.log" 2>/dev/null; then
      if missing=$(molcas_landed "$inp"); then
        _rm_say "$PWD/$inp landed in $(( SECONDS - t0 )) s (attempt $attempt)"
        return 0
      fi
      _rm_say "$PWD/$inp landed but expected output(s) missing: $(echo $missing) - a >>> COPY of a missing file ends an input silently; see ${proj}.log"
      return 4
    fi
    if [[ $rc -eq 124 || $rc -eq 137 || $rc -eq 75 ]]; then
      _rm_say "$PWD/$inp: no landing after $(( SECONDS - t0 )) s (rc $rc: timeout/stall; attempt $attempt of $tries)"
      continue
    fi
    break
  done
  if [[ $rc -eq 124 || $rc -eq 137 || $rc -eq 75 ]]; then
    _rm_say "$PWD/$inp: still no landing after $tries attempt(s) (retryable failure): logs kept"
    return 75
  fi
  _rm_say "$PWD/$inp failed (rc=$rc): $(grep -m1 -E 'ERROR|Error|ABEND|not converge|STOP' "${proj}.log" 2>/dev/null | sed 's/^ *//') (logs kept: ${proj}.log, ${proj}.err)"
  return 4
}

# ----------------------------------------------------------------------------- selftest
_rm_selftest() {
  local here td fail=0 rc out
  here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
  td=$(mktemp -d "${TMPDIR:-/tmp}/run_molcas_selftest.XXXXXX")
  mkdir -p "$td/molcas" "$td/work" "$td/scratch" "$td/fakehome"
  cat > "$td/molcas/pymolcas" <<'EOF'
#!/usr/bin/env bash
# fake pymolcas: behaviour from FAKE_MODE (land | nocopy | fail | hang | hang_once)
inp=$2; proj=${inp%.input}
echo "$(( $(cat .calls 2>/dev/null || echo 0) + 1 ))" > .calls
echo "$WorkDir" > .last_workdir
[[ -d $WorkDir ]] || { echo "no WorkDir" > "$proj.log"; exit 9; }
{ echo "fake OpenMolcas"; echo "MOLCAS_MEM=$MOLCAS_MEM MOLCAS_THREADS=$MOLCAS_THREADS OMP=$OMP_NUM_THREADS MKL=$MKL_NUM_THREADS"; } > "$proj.log"
mode=${FAKE_MODE:-land}
if [[ $mode == hang_once && ! -f .hung ]]; then touch .hung; mode=hang; elif [[ $mode == hang_once ]]; then mode=land; fi
case $mode in
  hang) sleep 30 ;;
  fail) echo " ERROR: fake deterministic failure" >> "$proj.log"; exit 1 ;;
  land|nocopy)
    if [[ $mode == land ]]; then
      sed -n -E 's/^>>> *COPY +[^ ]+ +\$CurrDir\/([^ ]+).*/\1/p' "$inp" | while read -r f; do echo x > "$f"; done
    fi
    echo "    Happy landing!" >> "$proj.log"; exit 0 ;;
esac
EOF
  chmod +x "$td/molcas/pymolcas"
  printf '&GATEWAY\n>>> COPY $Project.rassi.h5 $CurrDir/t.rassi.h5\n' > "$td/work/t.input"
  _t() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; fail=1; fi; }
  (
    cd "$td/work" || exit 1
    export MOLCAS=$td/molcas AUQ_SCRATCH=$td/scratch HOME=$td/fakehome
    unset SLURM_JOB_ID SLURM_CPUS_PER_TASK SLURM_MEM_PER_NODE MOLCAS_TIMEOUT AUQ_MOLCAS_MEM_MB MOLCAS_MEM
    f=0
    _c() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; f=1; fi; }
    rc=0; FAKE_MODE=land run_molcas t.input 2>/dev/null || rc=$?
    _c "landed run: rc 0, Happy landing, output copied" '[[ $rc == 0 && -f t.rassi.h5 ]] && grep -q "Happy landing" t.log'
    _c "WorkDir created under the scratch root and removed" '[[ $(cat .last_workdir) == $td/scratch/* && ! -d $(cat .last_workdir) ]]'
    rm -f t.rassi.h5; rc=0; FAKE_MODE=nocopy run_molcas t.input 2>/dev/null || rc=$?
    _c "landed but a \$CurrDir copy missing -> rc 4" '[[ $rc == 4 ]]'
    _c "previous log kept as .prev_*" 'ls t.log.prev_* >/dev/null 2>&1'
    echo 0 > .calls; rc=0; FAKE_MODE=fail run_molcas t.input 2>/dev/null || rc=$?
    _c "deterministic error -> rc 4, not retried, log kept" '[[ $rc == 4 && $(cat .calls) == 1 ]] && grep -q ERROR t.log'
    echo 0 > .calls; rc=0; FAKE_MODE=hang MOLCAS_TIMEOUT=2 run_molcas t.input 2>/dev/null || rc=$?
    _c "hang -> timeout, one retry, rc 75" '[[ $rc == 75 && $(cat .calls) == 2 ]]'
    echo 0 > .calls; rm -f .hung; rc=0; FAKE_MODE=hang_once MOLCAS_TIMEOUT=2 run_molcas t.input 2>/dev/null || rc=$?
    _c "hang once -> retry lands (rc 0), attempt log kept" '[[ $rc == 0 && $(cat .calls) == 2 ]] && ls t.log.attempt1 >/dev/null 2>&1'
    echo 0 > .calls; rc=0; RUN_MOLCAS_SKIP_LANDED=1 FAKE_MODE=land run_molcas t.input 2>/dev/null || rc=$?
    _c "skip a landed run with its outputs" '[[ $rc == 0 && $(cat .calls) == 0 ]]'
    out=$(bash -ec "source '$here/run_molcas.sh'; export MOLCAS='$td/molcas' AUQ_SCRATCH='$td/scratch' FAKE_MODE=fail; run_molcas t.input 2>/dev/null; rc=\$?; echo reached rc=\$rc" || true)
    _c "set -e trap: 'run_molcas x; rc=\$?' never reaches rc (documented bug)" '[[ $out != *reached* ]]'
    out=$(bash -ec "source '$here/run_molcas.sh'; export MOLCAS='$td/molcas' AUQ_SCRATCH='$td/scratch' FAKE_MODE=fail; rc=0; run_molcas t.input 2>/dev/null || rc=\$?; echo reached rc=\$rc")
    _c "set -e safe form 'rc=0; run_molcas x || rc=\$?' gets rc 4" '[[ $out == "reached rc=4" ]]'
    rc=0; ( export SLURM_JOB_ID=1 SLURM_MEM_PER_NODE=64000 SLURM_CPUS_PER_TASK=4 MOLCAS_MEM=8000 MOLCAS_THREADS=1
            FAKE_MODE=land run_molcas t.input 2>/dev/null ) || rc=$?
    _c "Slurm: inherited MOLCAS_MEM=8000 replaced by 75 % of 64000, threads = cpus-per-task" 'grep -q "MOLCAS_MEM=48000 MOLCAS_THREADS=4 OMP=4" t.log'
    ( export SLURM_JOB_ID=1 SLURM_MEM_PER_NODE=64000 AUQ_MOLCAS_MEM_MB=30000; FAKE_MODE=land run_molcas t.input 2>/dev/null ) || true
    _c "AUQ_MOLCAS_MEM_MB wins" 'grep -q "MOLCAS_MEM=30000" t.log'
    cp t.input t.input.keep; printf '&GATEWAY\n&CASPT2\n XMultistate = all\n' > t.input
    ( export SLURM_JOB_ID=1 SLURM_MEM_PER_NODE=64000 SLURM_CPUS_PER_TASK=4; FAKE_MODE=land RUN_MOLCAS_EXPECT= run_molcas t.input 2>/dev/null ) || true
    _c "an input with &CASPT2 runs with MKL 1 and OpenMP 4 (MKL spin in XMS)" 'grep -q "OMP=4 MKL=1" t.log'
    ( export SLURM_JOB_ID=1 SLURM_CPUS_PER_TASK=4 AUQ_MKL_THREADS_PT2=4; FAKE_MODE=land run_molcas t.input 2>/dev/null ) || true
    _c "AUQ_MKL_THREADS_PT2 overrides it" 'grep -q "OMP=4 MKL=4" t.log'
    printf '&GATEWAY\n&RASSI\n Nr of JobIph = 1 all\n' > t.input
    ( export SLURM_JOB_ID=1 SLURM_MEM_PER_NODE=64000 SLURM_CPUS_PER_TASK=4; FAKE_MODE=land RUN_MOLCAS_EXPECT= run_molcas t.input 2>/dev/null ) || true
    _c "an input with &RASSI runs with MKL 1 too (MKL spin in RASSI-SO)" 'grep -q "OMP=4 MKL=1" t.log'
    printf '&GATEWAY\n&SEWARD\n&RASSCF\n' > t.input
    ( export SLURM_JOB_ID=1 SLURM_MEM_PER_NODE=64000 SLURM_CPUS_PER_TASK=4; FAKE_MODE=land RUN_MOLCAS_EXPECT= run_molcas t.input 2>/dev/null ) || true
    _c "other inputs keep MKL = OpenMP threads" 'grep -q "OMP=4 MKL=4" t.log'
    mv t.input.keep t.input
    rc=0; AUQ_SCRATCH=$td/fakehome/scr FAKE_MODE=land run_molcas t.input 2>/dev/null || rc=$?
    _c "scratch inside \$HOME refused (rc 3)" '[[ $rc == 3 && ! -d $td/fakehome/scr ]]'
    auq_run() {   # stand-in (the real wrapper is exercised by tests/integration/test_run_molcas_under_auqjob.sh)
      : > .auq_run
      while [[ $# -gt 0 && $1 != -- ]]; do case $1 in --return) echo return >> .auq_run; shift ;; *) echo "$1 $2" >> .auq_run; shift 2 ;; esac; done
      shift; "$@"; local r=$?; [[ -f .fake75 ]] && { rm -f .fake75; return 75; }; return $r; }
    echo 0 > .calls; touch .fake75; rc=0; FAKE_MODE=fail run_molcas t.input 2>/dev/null || rc=$?
    _c "auq_run (job wrapper) used when present (--return, --retries 0, own marker); its rc 75 is retried" \
       '[[ $rc == 4 && $(cat .calls) == 2 ]] && grep -qx "\-\-name molcas:t" .auq_run && grep -qx return .auq_run && grep -qx "\-\-retries 0" .auq_run && grep -q "^--marker .*/t.log:Happy landing" .auq_run'
    unset -f auq_run
    # array template, run locally with a fake Slurm task id
    mkdir -p a1 a2 && cp t.input a1/ && cp t.input a2/
    printf 'a1 t.input\na2 t.input\n' > tasks.txt
    rc=0; ( export SLURM_ARRAY_TASK_ID=2 SLURM_SUBMIT_DIR=$PWD RUN_MOLCAS_SH=$here/run_molcas.sh FAKE_MODE=land
            bash "$here/molcas_array.slurm" tasks.txt >/dev/null 2>&1 ) || rc=$?
    _c "molcas_array.slurm runs task line 2 only (rc 0)" '[[ $rc == 0 && -f a2/t.rassi.h5 && ! -f a1/t.rassi.h5 ]]'
    rc=0; ( export SLURM_ARRAY_TASK_ID=1 SLURM_SUBMIT_DIR=$PWD RUN_MOLCAS_SH=$here/run_molcas.sh FAKE_MODE=fail
            bash "$here/molcas_array.slurm" tasks.txt >/dev/null 2>&1 ) || rc=$?
    _c "molcas_array.slurm propagates a deterministic failure (exit 4)" '[[ $rc == 4 ]]'
    exit $f
  ) || fail=1
  bash -n "$here/run_molcas.sh" && bash -n "$here/molcas_array.slurm" && echo "PASS bash -n (both scripts)" || { echo "FAIL bash -n"; fail=1; }
  rm -rf "$td"
  echo "run_molcas selftest: $([[ $fail == 0 ]] && echo PASS || echo FAIL)"
  return $fail
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
  case ${1:-} in
    selftest) _rm_selftest; exit $? ;;
    ""|-h|--help) sed -n '2,40p' "$0"; exit 2 ;;
    *) rc=0; run_molcas "$@" || rc=$?; exit $rc ;;
  esac
fi
