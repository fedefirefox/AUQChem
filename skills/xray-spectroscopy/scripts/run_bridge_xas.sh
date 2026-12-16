#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# run_bridge_xas.sh - core-level lines of ONE snapshot (made by xas_bridge.py from-qm / from-traj): stage A, stage B,
#   analysis, pruning. Restartable: finished stages (A/A_ovl.rassi.h5, <variant>/B/B_xas.rassi.h5) are skipped; the
#   analysis always reruns (cheap; picks up --soc-signs from state.npz).
# Usage:
#   run_bridge_xas.sh --snap DIR --config bridge.json --probe NAME --variant V [-- extra input-b options]
#   run_bridge_xas.sh selftest          (fake OpenMolcas and fake Python; no cluster, < 5 s)
# Environment: PY (python with numpy/scipy/h5py), MOLCAS etc. for run_molcas.sh (skills/openmolcas/scripts),
#   MOLCAS_TIMEOUT (optional per-run limit, s), BRIDGE_LOCK_MAX_AGE (s, default 4 x MOLCAS_TIMEOUT or 6 h),
#   BRIDGE_JOB_ALIVE (optional command: "<cmd> <jobid>" exits 0 if that job is still running; default: squeue if present)
# Exit: 0 mapping_ok (or skipped: another live job owns the snapshot), 2 analysed but mapping failed (drop this delay),
#   3/4/75 stage failure (run_molcas codes: missing input / deterministic / retryable).
# Locking: one mkdir lock per snapshot and variant with the owner (Slurm job id or local:<host>:<pid>); a lock whose
#   owner is gone, or that is older than BRIDGE_LOCK_MAX_AGE when the owner cannot be checked, is taken over (two jobs
#   on the same delay crashed each other in production).
# Tested 23 Nov 2026: selftest (first pass runs every stage in order; second pass skips A and B; live-owner lock ->
#   skip; dead-owner lock -> take over; analysis rc 2 passed through without slimming; stage failure rc 4 passed
#   through). The OpenMolcas stages are the production inputs of xas_bridge.py (see its regression).
# Provenance: generalised from the per-snapshot drivers of two bridge projects (lock logic, stage skipping,
#   DM check -> now state.npz dm_stale, pruning); project paths and fixed variants removed.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

_bridge_selftest() {
  local td fail=0 out rc
  td=$(mktemp -d "${TMPDIR:-/tmp}/bridge_selftest.XXXXXX")
  mkdir -p "$td/snap"
  cat > "$td/fake_run_molcas.sh" <<'EOF'
run_molcas() {
  echo "run_molcas $PWD $1" >> "$CALLS"
  [[ -n ${FAKE_STAGE_RC:-} ]] && return "$FAKE_STAGE_RC"
  sed -n -E 's/^>>> *COPY +[^ ]+ +\$CurrDir\/([^ ]+).*/\1/p' "$1" | while read -r f; do echo x > "$f"; done
  return 0
}
EOF
  cat > "$td/fakepy" <<'EOF'
#!/usr/bin/env bash
shift                                    # the script path
echo "py $1" >> "$CALLS"
snap=""; var=""
while [[ $# -gt 0 ]]; do case $1 in --snap) snap=$2; shift 2 ;; --variant) var=$2; shift 2 ;; *) shift ;; esac; done
case ${1:-} in *) ;; esac
cmd=$(tail -1 "$CALLS" | awk '{print $2}')
case $cmd in
  input-a) mkdir -p "$snap/A"; printf '>>> COPY $Project.rassi.h5 $CurrDir/A_props.rassi.h5\n>>> COPY $Project.rassi.h5 $CurrDir/A_ovl.rassi.h5\n' > "$snap/A/xas_A.input" ;;
  input-b) mkdir -p "$snap/$var/B"; printf '>>> COPY $Project.rassi.h5 $CurrDir/B_xas.rassi.h5\n' > "$snap/$var/B/xas_B.input" ;;
  analyze) exit "${FAKE_ANALYZE_RC:-0}" ;;
esac
exit 0
EOF
  chmod +x "$td/fakepy"
  echo '{}' > "$td/cfg.json"
  _t() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; fail=1; fi; }
  export CALLS=$td/calls RUN_MOLCAS_SH=$td/fake_run_molcas.sh PY=$td/fakepy
  run() { rc=0; out=$(bash "$here/run_bridge_xas.sh" --snap "$td/snap" --config "$td/cfg.json" --probe K --variant V "$@" 2>&1) || rc=$?; }
  : > "$CALLS"; run
  _t "first pass: input-a, A, input-b, B, analyze, slim in order (rc 0)" \
     '[[ $rc == 0 ]] && [[ "$(awk "{print \$1, \$2}" "$CALLS" | tr "\n" ";")" == "py input-a;run_molcas $td/snap/A;py input-b;run_molcas $td/snap/V/B;py analyze;py slim;" ]]'
  : > "$CALLS"; run
  _t "second pass: stages skipped, analysis reruns" '[[ $rc == 0 && $(grep -c run_molcas "$CALLS") == 0 && $(grep -c "py analyze" "$CALLS") == 1 ]]'
  mkdir "$td/snap/.lock_V"; echo "local:$(hostname -s 2>/dev/null || hostname):$$" > "$td/snap/.lock_V/jobid"
  : > "$CALLS"; run
  _t "live local owner holds the lock: skipped (rc 0, nothing run)" '[[ $rc == 0 && ! -s $CALLS && $out == *"skipped here"* ]]'
  echo "local:$(hostname -s 2>/dev/null || hostname):999999999" > "$td/snap/.lock_V/jobid"
  : > "$CALLS"; run
  _t "dead owner: lock taken over, analysis runs, lock released" '[[ $rc == 0 && $(grep -c "py analyze" "$CALLS") == 1 && ! -d $td/snap/.lock_V ]]'
  : > "$CALLS"; FAKE_ANALYZE_RC=2 run
  _t "mapping failed: rc 2 passed through, no slim" '[[ $rc == 2 && $(grep -c "py slim" "$CALLS") == 0 ]]'
  rm -rf "$td/snap/A"; : > "$CALLS"; FAKE_STAGE_RC=4 run
  _t "stage A fails deterministically: rc 4, no analysis" '[[ $rc == 4 && $(grep -c "py analyze" "$CALLS") == 0 ]]'
  bash -n "$here/run_bridge_xas.sh" && echo "PASS bash -n" || { echo "FAIL bash -n"; fail=1; }
  rm -rf "$td"
  echo "run_bridge_xas selftest: $([[ $fail == 0 ]] && echo PASS || echo FAIL)"
  return $fail
}

if [[ ${1:-} == selftest ]]; then _bridge_selftest; exit $?; fi

snap="" cfg="" probe="" var=""
extra=()
while [[ $# -gt 0 ]]; do
  case $1 in
    --snap) snap=$2; shift 2 ;;
    --config) cfg=$2; shift 2 ;;
    --probe) probe=$2; shift 2 ;;
    --variant) var=$2; shift 2 ;;
    --) shift; extra=("$@"); break ;;
    *) echo "unknown option $1"; exit 3 ;;
  esac
done
[[ -n $snap && -n $cfg && -n $probe && -n $var ]] || { sed -n '2,12p' "$0"; exit 3; }
snap=$(cd "$snap" && pwd -P)
cfg=$(cd "$(dirname "$cfg")" && pwd -P)/$(basename "$cfg")
PY=${PY:-python3}
lib=${RUN_MOLCAS_SH:-$here/../../openmolcas/scripts/run_molcas.sh}
# shellcheck source=../../openmolcas/scripts/run_molcas.sh
source "$lib"
X="$PY $here/xas_bridge.py"
max_age=${BRIDGE_LOCK_MAX_AGE:-$(( ${MOLCAS_TIMEOUT:-5400} * 4 ))}

lock="$snap/.lock_$var"
me="${SLURM_JOB_ID:-local:$(hostname -s 2>/dev/null || hostname):$$}"
if ! mkdir "$lock" 2>/dev/null; then
  owner=$(cat "$lock/jobid" 2>/dev/null || true)
  alive=1
  if [[ -z $owner || $owner == "$me" ]]; then alive=0
  elif [[ $owner == local:* ]]; then
    h=${owner#local:}; h=${h%%:*}; pid=${owner##*:}
    if [[ $h == "$(hostname -s 2>/dev/null || hostname)" ]]; then kill -0 "$pid" 2>/dev/null || alive=0
    elif (( $(date +%s) - $(stat -c %Y "$lock") > max_age )); then alive=0; fi
  elif [[ -n ${BRIDGE_JOB_ALIVE:-} ]]; then $BRIDGE_JOB_ALIVE "$owner" >/dev/null 2>&1 || alive=0
  elif command -v squeue >/dev/null 2>&1 && mine=$(squeue -h -u "${USER:-$(id -un)}" -t R,CG -o %A 2>/dev/null); then
    grep -qx "$owner" <<< "$mine" || alive=0          # Slurm reachable: the owner must be one of my running jobs
  elif (( $(date +%s) - $(stat -c %Y "$lock") > max_age )); then alive=0
  fi
  if (( alive )); then
    echo "$(basename "$snap")/$var: being computed by $owner - skipped here"
    exit 0
  fi
  rm -rf "$lock"; mkdir "$lock"
fi
echo "$me" > "$lock/jobid"
echo "$(hostname -s 2>/dev/null || hostname) ${SLURM_JOB_ID:+job $SLURM_JOB_ID }since $(date '+%F %T')" > "$lock/owner"
trap 'rm -rf "$lock"' EXIT

t0=$(date +%s)
if [[ ! -f $snap/A/A_ovl.rassi.h5 ]]; then
  $X input-a --snap "$snap" --config "$cfg"
  rc=0; ( cd "$snap/A" && run_molcas xas_A.input ) || rc=$?
  (( rc == 0 )) || { echo "$(basename "$snap"): stage A failed (rc $rc)"; exit $rc; }
fi
t1=$(date +%s)
if [[ ! -f $snap/$var/B/B_xas.rassi.h5 ]]; then
  $X input-b --snap "$snap" --config "$cfg" --probe "$probe" --variant "$var" "${extra[@]}"
  rc=0; ( cd "$snap/$var/B" && run_molcas xas_B.input ) || rc=$?
  (( rc == 0 )) || { echo "$(basename "$snap"): stage B failed (rc $rc)"; exit $rc; }
fi
t2=$(date +%s)
mkdir -p "$snap/$var"
echo "$(date '+%F %T') $(hostname -s 2>/dev/null || hostname) A $((t1 - t0)) s B $((t2 - t1)) s threads ${MOLCAS_THREADS:-?}" >> "$snap/$var/timing.txt"
rc=0; $X analyze --snap "$snap" --variant "$var" --config "$cfg" || rc=$?
# drop regenerable OpenMolcas files (orbital copies, molden, Cholesky library, per-root orbitals); keep JobIph/h5/logs
rm -f "$snap"/A/xas_A.{GssOrb,RICDLib,SpdOrb.*,RasOrb.*,rasscf.molden*,guessorb.*} \
      "$snap/$var"/B/xas_B.{GssOrb,RICDLib,SpdOrb.*,RasOrb.*,rasscf.molden*,guessorb.*} 2>/dev/null || true
if (( rc == 0 )); then $X slim --h5 "$snap/$var/B/B_xas.rassi.h5" || true; fi
exit $rc
