#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Mock-run test of ../run_trajectory.slurm: fake sharc.x (mock_sharc.py), fake squeue, no cluster, ~1 min.
#   PY=<python with numpy> bash tests/test_runner_mock.sh        (from skills/sharc/scripts)
# Cases: finish -> DONE.json + resubmit no-op; duplicate-job lock; energy jump -> STOPPED.json; the same step failing
# twice -> STOPPED.json + kept QM output; stall -> watchdog -> restart -> finish; bad restart.ctrl -> exit 4;
# step-0 diagonal-basis phases -> coeff rewritten, step 0 rerun, PASS + step-1 PASS; hand-off -> HANDOFF_CMD;
# auq_* hooks (fake wrapper); five cases again under the real hpc-s3df auqjob_job.sh (strict mode, run/<key> records).
# Tested 2026-11-23: all cases pass. Provenance: written for AUQChem 1.0.
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); S=$(dirname "$HERE")
PY=${PY:-python3}
W=$(mktemp -d "${TMPDIR:-/tmp}/auq_runner_test.XXXXXX")
trap 'rm -rf "$W"' EXIT
mkdir -p "$W/bin"
printf '#!/usr/bin/env bash\nexec "%s" "%s" "$@"\n' "$PY" "$HERE/mock_sharc.py" > "$W/bin/sharc.x"
cat > "$W/bin/squeue" <<'EOF'
#!/usr/bin/env bash
# fake squeue: job 999 is "running", every other job is gone
for a in "$@"; do [[ $a == 999 ]] && echo 999; done; exit 0
EOF
chmod +x "$W/bin/sharc.x" "$W/bin/squeue"
cat > "$W/auqjob_fake.sh" <<'EOF'
auq_begin() { echo "begin $*" >> "$AUQ_LOG"; }
auq_progress() { echo "progress $*" >> "$AUQ_LOG"; }
auq_end() { echo "end $*" >> "$AUQ_LOG"; }
EOF
export PATH="$W/bin:$PATH" PY SHARC_X="$W/bin/sharc.x" SHARC_TOOLS="$S" POLL_SEC=1 KILL_GRACE=1 STALL_SEC=4
export MOCK_STEP_SEC=0.25 TMPDIR="$W"
fails=0; n=0
mk() {  # mk <name>: a trajectory directory
  local d="$W/$1"; mkdir -p "$d/QM" "$d/restart"
  printf 'tmax 3.0\nstepsize 0.5\n' > "$d/input"; printf 'ncpu 1\n' > "$d/QM/MOLCAS.resources"
  printf '#!/bin/bash\n"$SHARC/bin/SHARC_MOLCAS.py" QM.in\n' > "$d/QM/runQM.sh"; chmod +x "$d/QM/runQM.sh"
  echo "$d"
}
run() {  # run <dir> [env assignments...]: the runner as a job; output in <dir>/job.log
         # -u SLURM_SUBMIT_DIR: inside a real Slurm job the wrapper would take it as the project dir and write
         # run/<key>.end.json there instead of $W/run (6 FAILs under run_all.sh in an Euler batch job, 2026-12)
  local d=$1; shift
  ( cd "$W" && env -u SLURM_SUBMIT_DIR SLURM_JOB_ID=$((RANDOM + 1000)) "$@" bash "$S/run_trajectory.slurm" "$d" ) > "$d/job.log" 2>&1
}
ok() {  # ok <description> <condition...>
  local what=$1; shift; n=$((n + 1))
  if "$@"; then echo "ok   $what"; else echo "FAIL $what"; fails=$((fails + 1)); fi
}
has() { grep -q -- "$2" "$1" 2>/dev/null; }

bash -n "$S/run_trajectory.slurm"; ok "bash -n run_trajectory.slurm" test $? -eq 0

d=$(mk finish); export AUQ_LOG="$d/auq.log"
run "$d" MOCK_MODE=finish AUQJOB_SH="$W/auqjob_fake.sh" QM_WRAPPER=/opt/wrapper/SHARC_MOLCAS_remedies.py; rc=$?
ok "finish: exit 0 and DONE.json" test $rc -eq 0 -a -f "$d/DONE.json"
ok "finish: restart/ pruned to the last 3 JobIph" test "$(ls "$d"/restart/MOLCAS.1.JobIph.* | wc -l)" -eq 3
ok "finish: sharc_ctrl_check ok" has "$d/sharc_ctrl_check.txt" "ok"
ok "finish: QM wrapper swapped into runQM.sh (exec bit kept)" bash -c "grep -q SHARC_MOLCAS_remedies '$d/QM/runQM.sh' && test -x '$d/QM/runQM.sh'"
ok "finish: auq hooks begin / progress <step> <nsteps> / end 0 sharc-done" bash -c "grep -q '^begin' '$AUQ_LOG' && grep -q '^progress 6 6 SHARC step' '$AUQ_LOG' && grep -q '^end 0 sharc-done' '$AUQ_LOG'"
ok "finish: lock removed" test ! -e "$d/.running_job"
run "$d" MOCK_MODE=finish; rc=$?
ok "resubmit of a finished trajectory is a no-op" bash -c "test $rc -eq 0 && grep -q 'nothing to do' '$d/job.log' && test \$(cat '$d/.mock_runs') -eq 1"

d=$(mk dup); echo 999 > "$d/.running_job"; run "$d" MOCK_MODE=finish; rc=$?
ok "duplicate job (lock held by a queued job) stops" bash -c "test $rc -eq 1 && grep -q 'already running' '$d/job.log'"

d=$(mk jump); run "$d" MOCK_MODE=jump; rc=$?
ok "energy jump: exit 0, STOPPED.json with T_use 2.0 fs" bash -c "test $rc -eq 0 && grep -q '\"T_use_fs\": 2.0' '$d/STOPPED.json'"

d=$(mk failat); run "$d" MOCK_MODE=failat; rc=$?
ok "same step failing twice: STOPPED.json (kind stop)" bash -c "test $rc -eq 0 && grep -q '\"kind\": \"stop\"' '$d/STOPPED.json' && test \$(grep -c 'after step 3' '$d/prep/failures.txt') -eq 2"
ok "failed QM output kept in prep/" bash -c "ls '$d'/prep/qm_failure_after_step3_job*_attempt1/master/MOLCAS.out >/dev/null"

d=$(mk stall); run "$d" MOCK_MODE=stall; rc=$?
ok "stall: watchdog kill, restart, finish" bash -c "test $rc -eq 0 -a -f '$d/DONE.json' && grep -q 'SHARC stalled after step 2' '$d/prep/failures.txt' && grep -q '^restart' '$d/input'"

d=$(mk badctrl); run "$d" MOCK_MODE=badctrl; rc=$?
ok "uninitialised army_ants in restart.ctrl: exit 4 (deterministic)" bash -c "test $rc -eq 4 && grep -q 'army_ants=21845' '$d/sharc_ctrl_check.txt'"

d=$(mk step0); "$PY" "$HERE/mock_sharc.py" --setup-step0 "$d"; run "$d" MOCK_MODE=step0; rc=$?
ok "step 0: phases fixed once, rerun, PASS, DONE" bash -c "test $rc -eq 0 -a -f '$d/DONE.json' && test \$(wc -l < '$d/prep/coeff_rephased') -eq 1 && grep -q PASS '$d/step0_check.txt' && grep -q FIXED '$d'/prep/step0_check_before_rephasing_1.txt"
ok "step 1 check PASS" has "$d/step1_check.txt" "PASS"
ok "step 0 rerun from scratch (one step 0, 7 steps, input not marked restart)" bash -c "test \$(grep -v '^#' '$d/output.lis' | wc -l) -eq 7 && test \$(awk '\$1 == 0' '$d/output.lis' | wc -l) -eq 1 && ! grep -q '^restart' '$d/input'"

d=$(mk handoff); run "$d" MOCK_MODE=handoff GUARD_ARGS="--handoff 1.0,3" HANDOFF_CMD="echo ran > handoff_ran.txt"; rc=$?
ok "hand-off: HANDOFF.json and HANDOFF_CMD ran" bash -c "test $rc -eq 0 -a -f '$d/HANDOFF.json' -a -f '$d/handoff_ran.txt' -a ! -f '$d/STOPPED.json'"
run "$d" MOCK_MODE=handoff HANDOFF_CMD="echo again > handoff_again.txt"; rc=$?
ok "resubmit of a handed-off trajectory goes to HANDOFF_CMD, not SHARC" bash -c "test $rc -eq 0 -a -f '$d/handoff_again.txt' && test \$(cat '$d/.mock_runs') -eq 1"

# --- the same runner under the real hpc-s3df job wrapper (strict mode, traps, run/<key>.* records), if shipped
J=$(cd "$S/../.." && pwd)/hpc-s3df/scripts/auqjob/auqjob_job.sh
if [[ -f $J ]]; then
  export AUQ_HB_S=1 AUQ_KILL_GRACE_S=2
  k=4240
  for mode in finish jump failat badctrl step0; do
    k=$((k + 1)); d=$(mk "wrap_$mode")
    [[ $mode == step0 ]] && "$PY" "$HERE/mock_sharc.py" --setup-step0 "$d"
    run "$d" MOCK_MODE=$mode AUQ_JOB_SH="$J" SLURM_JOB_ID=$k; rc=$?
    case $mode in
      finish|step0) want_rc=0; want=sharc-done ;; jump|failat) want_rc=0; want=sharc-stopped ;;
      badctrl) want_rc=4; want=sharc-failed-deterministic ;;
    esac
    ok "job wrapper, $mode: exit $want_rc, run/$k.end.json reason $want" \
      bash -c "test $rc -eq $want_rc && grep -q '\"rc\": $want_rc' '$W/run/$k.end.json' && grep -q '\"reason\": \"$want\"' '$W/run/$k.end.json'"
  done
  ok "job wrapper: progress record <step> <nsteps>" bash -c "grep -q '^6 6 ' '$W/run/4241.progress'"
else
  echo "skip: job wrapper not found ($J)"
fi

echo "run_trajectory mock test: $((n - fails))/$n passed"
if (( fails )); then for f in "$W"/*/job.log; do echo "== $f"; tail -15 "$f"; done; exit 1; fi
