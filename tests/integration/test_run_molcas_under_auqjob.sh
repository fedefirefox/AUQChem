#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Joint test: openmolcas run_molcas.sh (+ molcas_array.slurm) under the REAL hpc-s3df job wrapper auqjob_job.sh.
# A fake pymolcas stands in for OpenMolcas; no cluster, no Slurm (Slurm variables are set by hand), ~1 min.
#   bash tests/integration/test_run_molcas_under_auqjob.sh        (from the plugin root or tests/integration)
# Cases:
#   1 delegation: the run goes through auq_run (auqjob log line, own session via setsid), rc 0, end.json done,
#     WorkDir removed
#   2 MOLCAS_MEM scrub: an inherited MOLCAS_MEM=8000 is replaced by 75 % of the job memory, threads = cpus-per-task
#   3 missing >>> COPY output: "Happy landing" printed but the $CurrDir file is absent -> job exit 4, end.json rc 4
#   4 deterministic failure: exit 4, pymolcas called once (auq_run --retries 0, run_molcas does not retry it)
#   5 stall -> TERM to the process group (never SIGSTOP: the fake is sampled), retried once by run_molcas, exit 75
#   6 stall once -> the retry lands: exit 0, end.json rc 0, heartbeat still alive during the retry
#   7 finished but hung (Happy landing, process alive) -> TERM after grace, treated as done (exit 0)
#   8 finished but hung and TERM ignored -> KILL after AUQ_KILL_GRACE_S, exit 0
#   9 Slurm USR1 (time limit near) while pymolcas runs -> group stopped, run/<key>.timelimit, exit 75
#  10 no SIGSTOP anywhere in the two scripts (code grep)
# Tested 23 Nov 2026: all cases pass (bash 4.4, GNU coreutils). Provenance: written for the AUQChem 1.0 integration.
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=${AUQ_ROOT:-$(cd "$HERE/../.." && pwd)}
JOB_SH=$ROOT/skills/hpc-s3df/scripts/auqjob/auqjob_job.sh
RUN_MOLCAS=$ROOT/skills/openmolcas/scripts/run_molcas.sh
ARRAY=$ROOT/skills/openmolcas/scripts/molcas_array.slurm
for f in "$JOB_SH" "$RUN_MOLCAS" "$ARRAY"; do [[ -f $f ]] || { echo "FAIL missing $f"; exit 1; }; done
W=$(mktemp -d "${TMPDIR:-/tmp}/auq_molcas_joint.XXXXXX")
trap 'pkill -KILL -f "$W/molcas/pymolcas" 2>/dev/null; rm -rf "$W"' EXIT
mkdir -p "$W/molcas" "$W/scratch" "$W/home"
cat > "$W/molcas/pymolcas" <<'EOF'
#!/usr/bin/env bash
# fake pymolcas -f <input>: behaviour from FAKE_MODE
inp=$2; proj=${inp%.input}
n=$(( $(cat .calls 2>/dev/null || echo 0) + 1 )); echo $n > .calls
echo $$ > .pid; ps -o sid= -p $$ | tr -d ' ' > .sid; date +%s > .t$n
echo "$WorkDir" > .workdir
{ echo "fake OpenMolcas"; echo "MOLCAS_MEM=$MOLCAS_MEM MOLCAS_THREADS=$MOLCAS_THREADS OMP=$OMP_NUM_THREADS"; } > "$proj.log"
copy() { sed -n -E 's/^>>> *COPY +[^ ]+ +\$CurrDir\/([^ ]+).*/\1/p' "$inp" | while read -r f; do echo x > "$f"; done; }
mode=${FAKE_MODE:-land}
if [[ $mode == hang_once ]]; then if (( n == 1 )); then mode=hang; else sleep 1.5; mode=land; fi; fi
case $mode in
  land) copy; echo "    Happy landing!" >> "$proj.log"; exit 0 ;;
  nocopy) echo "    Happy landing!" >> "$proj.log"; exit 0 ;;
  fail) echo " ERROR: fake deterministic failure" >> "$proj.log"; exit 1 ;;
  hang) trap 'echo TERM >> .got_term; exit 143' TERM; sleep 120 & wait $! ;;
  landhang) copy; echo "    Happy landing!" >> "$proj.log"; trap 'echo TERM >> .got_term; exit 143' TERM; sleep 120 & wait $! ;;
  landhang_noterm) copy; echo "    Happy landing!" >> "$proj.log"; trap 'echo TERM-ignored >> .got_term' TERM
    while :; do sleep 0.2; done ;;
esac
EOF
chmod +x "$W/molcas/pymolcas"

fails=0; n=0
ok() { n=$((n + 1)); if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; fails=$((fails + 1)); fi; }
P=""   # current project dir
new_project() {  # one project with one task dir; the input copies a file back to $CurrDir
  P="$W/p$1"; mkdir -p "$P/calc"
  printf '&GATEWAY\n>>> COPY $Project.rassi.h5 $CurrDir/t.rassi.h5\n' > "$P/calc/t.input"
  printf 'calc t.input\n' > "$P/tasks.txt"
}
# job [VAR=value ...]: molcas_array.slurm as Slurm would run it (batch shell = bash), under the real wrapper
job() {
  ( cd "$P" && exec env -u MOLCAS_MEM -u AUQ_STALL_MIN -u AUQ_PROGRESS -u AUQ_MARKER \
      HOME="$W/home" AUQ_JOB_SH="$JOB_SH" RUN_MOLCAS_SH="$RUN_MOLCAS" MOLCAS="$W/molcas" AUQ_SCRATCH="$W/scratch" \
      SLURM_JOB_ID=501 SLURM_ARRAY_JOB_ID=500 SLURM_ARRAY_TASK_ID=1 SLURM_SUBMIT_DIR="$P" SLURM_CPUS_PER_TASK=2 \
      SLURM_MEM_PER_NODE=8000 AUQ_POLL_S=0.2 AUQ_HB_S=0.3 AUQ_KILL_GRACE_S=2 AUQ_GRACE_MIN=0.05 AUQ_RESTART=none \
      AUQ_STAGE=molcas_test "$@" bash "$ARRAY" tasks.txt ) > "$P/job.out" 2>&1
}
endjson() { cat "$P/run/500_1.end.json" 2>/dev/null; }
# sample the fake's process state while it lives; any 'T' (stopped) is recorded
sampler() {
  local pf=$1 out=$2 pid st i
  for (( i = 0; i < 300; i++ )); do
    pid=$(cat "$pf" 2>/dev/null || true)
    if [[ -n $pid && -r /proc/$pid/stat ]]; then
      st=$(awk '{print $3}' "/proc/$pid/stat" 2>/dev/null || true)
      [[ $st == T || $st == t ]] && echo "$pid $st" >> "$out"
    fi
    sleep 0.1
  done
}

# 1 delegation
new_project 1
rc=0; FAKE_MODE=land job || rc=$?
ok "1 delegation: exit 0, output copied, end.json done" '[[ $rc == 0 && -f $P/calc/t.rassi.h5 ]] && endjson | grep -q "\"rc\": 0, \"reason\": \"done\""'
ok "1 delegation: auq_run ran it (auqjob log line)" 'grep -q "run molcas:t attempt 1" "$P/job.out"'
ok "1 delegation: own session (setsid; the wrapper can TERM the whole group)" '[[ $(cat "$P/calc/.sid") == $(cat "$P/calc/.pid") ]]'
ok "1 delegation: private WorkDir under AUQ_SCRATCH, removed" 'wd=$(cat "$P/calc/.workdir"); [[ $wd == $W/scratch/* && ! -d $wd ]]'

# 2 MOLCAS_MEM scrub
new_project 2
rc=0; FAKE_MODE=land job MOLCAS_MEM=8000 SLURM_MEM_PER_NODE=64000 SLURM_CPUS_PER_TASK=4 || rc=$?
ok "2 MOLCAS_MEM: inherited 8000 replaced by 75 % of 64000; threads 4" '[[ $rc == 0 ]] && grep -q "MOLCAS_MEM=48000 MOLCAS_THREADS=4 OMP=4" "$P/calc/t.log"'
new_project 2b
rc=0; FAKE_MODE=land job MOLCAS_MEM=8000 SLURM_MEM_PER_NODE=64000 AUQ_MOLCAS_MEM_MB=30000 || rc=$?
ok "2 MOLCAS_MEM: the stage's AUQ_MOLCAS_MEM_MB wins" '[[ $rc == 0 ]] && grep -q "MOLCAS_MEM=30000" "$P/calc/t.log"'

# 3 missing COPY ("Happy landing" trap)
new_project 3
rc=0; FAKE_MODE=nocopy job || rc=$?
ok "3 missing \$CurrDir COPY after Happy landing -> exit 4, end.json rc 4" '[[ $rc == 4 ]] && grep -q "expected output(s) missing" "$P/job.out" && endjson | grep -q "\"rc\": 4"'

# 4 deterministic failure
new_project 4
rc=0; FAKE_MODE=fail job || rc=$?
ok "4 deterministic failure -> exit 4, pymolcas called once" '[[ $rc == 4 && $(cat "$P/calc/.calls") == 1 ]] && endjson | grep -q "\"rc\": 4"'

# 5 stall -> TERM, retried once by run_molcas, then 75
new_project 5
sampler "$P/calc/.pid" "$W/stopped5" & sp=$!
t0=$SECONDS; rc=0; FAKE_MODE=hang job AUQ_STALL_MIN=0.05 RUN_MOLCAS_RETRIES=1 || rc=$?
kill "$sp" 2>/dev/null; wait "$sp" 2>/dev/null
ok "5 stall -> exit 75 after two attempts (TERM to the group each time)" '[[ $rc == 75 && $(cat "$P/calc/.calls") == 2 && $(grep -c TERM "$P/calc/.got_term") == 2 ]]'
ok "5 stall: STALLED logged, end.json rc 75, done in < 40 s" '[[ $(grep -c STALLED "$P/job.out") == 2 && $((SECONDS - t0)) -lt 40 ]] && endjson | grep -q "\"rc\": 75"'
ok "5 stall: the fake was never in state T (SIGSTOP)" '[[ ! -s $W/stopped5 ]]'

# 6 stall once -> retry lands; heartbeat alive during the retry
new_project 6
rc=0; FAKE_MODE=hang_once job AUQ_STALL_MIN=0.05 RUN_MOLCAS_RETRIES=1 || rc=$?
ok "6 stall once -> retry lands: exit 0, end.json done" '[[ $rc == 0 && $(cat "$P/calc/.calls") == 2 ]] && endjson | grep -q "\"rc\": 0, \"reason\": \"done\""'
ok "6 heartbeat still beating during the retry" '(( $(stat -c %Y "$P/run/500_1.hb") >= $(cat "$P/calc/.t2") ))'

# 7 finished but hung
new_project 7
sampler "$P/calc/.pid" "$W/stopped7" & sp=$!
t0=$SECONDS; rc=0; FAKE_MODE=landhang job || rc=$?
kill "$sp" 2>/dev/null; wait "$sp" 2>/dev/null
ok "7 Happy landing but still running -> HUNG-AFTER-DONE, TERM, exit 0 in < 30 s" '[[ $rc == 0 && $((SECONDS - t0)) -lt 30 ]] && grep -q HUNG-AFTER-DONE "$P/job.out" && grep -q TERM "$P/calc/.got_term"'
ok "7 the hung process is gone, never stopped" '! kill -0 "$(cat "$P/calc/.pid")" 2>/dev/null && [[ ! -s $W/stopped7 ]]'

# 8 finished but hung, TERM ignored -> KILL
new_project 8
rc=0; FAKE_MODE=landhang_noterm job || rc=$?
ok "8 TERM ignored -> KILL after the grace, exit 0, process gone" '[[ $rc == 0 ]] && grep -q "still alive after TERM: KILL" "$P/job.out" && ! kill -0 "$(cat "$P/calc/.pid")" 2>/dev/null'

# 9 USR1 from Slurm (--signal=B:USR1@...) while pymolcas runs
new_project 9
( cd "$P" && exec env -u MOLCAS_MEM -u AUQ_STALL_MIN HOME="$W/home" AUQ_JOB_SH="$JOB_SH" RUN_MOLCAS_SH="$RUN_MOLCAS" \
    MOLCAS="$W/molcas" AUQ_SCRATCH="$W/scratch" SLURM_JOB_ID=501 SLURM_ARRAY_JOB_ID=500 SLURM_ARRAY_TASK_ID=1 \
    SLURM_SUBMIT_DIR="$P" SLURM_CPUS_PER_TASK=2 SLURM_MEM_PER_NODE=8000 AUQ_POLL_S=0.2 AUQ_HB_S=0.3 \
    AUQ_KILL_GRACE_S=2 AUQ_RESTART=none FAKE_MODE=hang bash "$ARRAY" tasks.txt ) > "$P/job.out" 2>&1 &
jp=$!
for (( i = 0; i < 100; i++ )); do [[ -s $P/calc/.pid ]] && break; sleep 0.1; done
sleep 1; kill -USR1 "$jp" 2>/dev/null
rc=0; wait "$jp" || rc=$?
ok "9 USR1 -> exit 75, run/<key>.timelimit, group TERMed, TIMELIMIT-LOST (restart none)" '[[ $rc == 75 && -f $P/run/500_1.timelimit ]] && grep -q TERM "$P/calc/.got_term" && grep -q TIMELIMIT-LOST "$P/job.out" && [[ $(cat "$P/calc/.calls") == 1 ]]'

# 10 no SIGSTOP in the code
ok "10 no SIGSTOP in auqjob_job.sh / run_molcas.sh / molcas_array.slurm" '! grep -nE "kill +-(STOP|19|s +STOP|SIGSTOP)|SIGSTOP\)|pkill +-STOP" "$JOB_SH" "$RUN_MOLCAS" "$ARRAY" | grep -v "^[^:]*:[0-9]*: *#"'

echo "run_molcas under auqjob_job.sh: $((n - fails))/$n passed"
[[ $fails == 0 ]]
