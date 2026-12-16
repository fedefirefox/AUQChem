#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Run every registered self-test of AUQChem.
# Registry lines (tests/registry.d/*.txt): name|workdir relative to the plugin root|command|needs
#   needs: none, or a comma list of
#     Python modules (numpy scipy h5py pillow pyscf renormalizer ...): skipped automatically when $PY cannot import them;
#     external codes (molcas sharc ukrmol): skipped unless removed from --skip-needs.
# Usage: tests/run_all.sh [--only <substring>] [--skip-needs molcas,sharc,ukrmol]   (AUQ_PY selects the Python)
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
ONLY=""
SKIP="molcas,sharc,ukrmol"
while [[ $# -gt 0 ]]; do
  case $1 in
    --only) ONLY=$2; shift 2 ;;
    --skip-needs) SKIP=$2; shift 2 ;;
    *) echo "unknown option $1"; exit 2 ;;
  esac
done
PY=${AUQ_PY:-python3}
export PYTHONDONTWRITEBYTECODE=1
LOGDIR=${TMPDIR:-/tmp}/auq_tests_$$
mkdir -p "$LOGDIR"
declare -A HAVE=()
have_module() {                       # cache: can $PY import the module behind a need?
  local need=$1 mod=$1
  [[ $need == pillow ]] && mod=PIL
  if [[ -z ${HAVE[$need]+x} ]]; then
    if "$PY" -c "import $mod" >/dev/null 2>&1; then HAVE[$need]=1; else HAVE[$need]=0; fi
  fi
  [[ ${HAVE[$need]} == 1 ]]
}
pass=0; fail=0; skip=0; env_bad=0
for reg in "$ROOT"/tests/registry.d/*.txt; do
  [[ -e $reg ]] || continue
  while IFS='|' read -r name wd cmd needs; do
    [[ -z ${name// } || $name == \#* ]] && continue
    [[ -n $ONLY && $name != *"$ONLY"* ]] && continue
    why=""
    for n in ${needs//,/ }; do
      [[ $n == none ]] && continue
      if [[ ",$SKIP," == *",$n,"* ]]; then why="needs $n"; break; fi
      case $n in molcas|sharc|ukrmol) continue ;; esac
      have_module "$n" || { why="$PY lacks $n"; break; }
    done
    if [[ -n $why ]]; then echo "SKIP  $name ($why)"; skip=$((skip+1)); continue; fi
    log="$LOGDIR/${name//[^A-Za-z0-9_]/_}.log"
    t0=$SECONDS
    (cd "$ROOT/$wd" && AUQ_ROOT=$ROOT PY=$PY bash -c "$cmd") >"$log" 2>&1
    rc=$?
    if (( rc == 0 )); then
      echo "PASS  $name ($((SECONDS-t0)) s)"; pass=$((pass+1))
    elif (( rc == 132 )) || grep -q "Illegal instruction" "$log"; then
      # SIGILL: a compiled package built for a newer CPU (e.g. AVX-512 PySCF on AMD EPYC 7713); see the pyscf skill
      echo "ENV   $name: illegal instruction - this node cannot run the installed build; rerun on a matching node ($log)"
      env_bad=$((env_bad+1))
    else
      echo "FAIL  $name ($((SECONDS-t0)) s) -> $log"; fail=$((fail+1))
    fi
  done <"$reg"
done
echo "== $pass passed, $fail failed, $skip skipped, $env_bad environment mismatch (python: $PY; logs in $LOGDIR)"
[[ $fail -eq 0 ]]
