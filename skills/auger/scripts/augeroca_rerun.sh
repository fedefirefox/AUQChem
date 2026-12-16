#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# augeroca_rerun.sh --table OCA.dat --name NAME STATEDIR - rerun only AugerOca (no OpenMolcas) on the Auger densities
# saved by augeroca_step.sh (STATEDIR/auger_{singlet,triplet}/r2TM_* + STATEDIR/*_{singlet,triplet}.rassi.h5), with
# another one-centre integral table, e.g. the McGuire table of PyPI auger-oca 2.0.0 (reported-bugs OM-001).
# Output: STATEDIR/oca_NAME/auger_{singlet,triplet}/; then `auger_mol.py collect SPEC STATEDIR --oca NAME`.
# Environment: MOLCAS (AugerOca code is taken from $MOLCAS/Tools/AugerOca), python3 with numpy + h5py on PATH.
# Getting the PyPI table:  python3 -m pip download auger-oca==2.0.0 --no-deps -d <dir>; unzip auger_oca/OCA.dat
# Usage: augeroca_rerun.sh --table FILE --name NAME STATEDIR | augeroca_rerun.sh selftest
# Tested 2026-12-11: selftest (mock AugerOca) and the N2 run of Example F (shipped vs McGuire table: identical KEs,
#   Gamma_total 2.90 eV vs 94.7 meV). Provenance: generalized from a project rerun script.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)

rerun() {
  local table="" name="" sdir=""
  while [[ $# -gt 0 ]]; do
    case $1 in --table) table=$2; shift 2 ;; --name) name=$2; shift 2 ;; *) sdir=$1; shift ;; esac
  done
  [[ -f $table && -n $name && -d $sdir ]] || { echo "usage: augeroca_rerun.sh --table FILE --name NAME STATEDIR" >&2; exit 3; }
  sdir=$(cd "$sdir" && pwd); table=$(cd "$(dirname "$table")" && pwd)/$(basename "$table")
  local spin flag src tmp h5
  for spin in singlet triplet; do
    flag=--s; [[ $spin == triplet ]] && flag=--t
    src=$sdir/auger_$spin
    [[ -d $src ]] || continue
    h5=$(ls "$sdir"/*_"$spin".rassi.h5 | head -1)
    tmp=$(mktemp -d "${TMPDIR:-/tmp}/oca_rerun_XXXX")
    cp "$src"/r2TM_* "$tmp"/; cp "$h5" "$tmp/run.rassi.h5"
    mkdir -p "$sdir/oca_$name"
    ( cd "$tmp" && AUQ_AUGEROCA_TABLE=$table bash "$here/augeroca_step.sh" "$spin" "$flag" "$sdir/oca_$name" )
    rm -rf "$tmp"
  done
}

selftest() {
  local td; td=$(mktemp -d "${TMPDIR:-/tmp}/oca_rerun_selftest_XXXX"); trap 'rm -rf "$td"' RETURN
  mkdir -p "$td/molcas/Tools/AugerOca/auger_oca" "$td/st/auger_singlet"
  echo "# shipped" > "$td/molcas/Tools/AugerOca/auger_oca/OCA.dat"; echo "# other" > "$td/other.dat"
  cat > "$td/molcas/Tools/AugerOca/auger_main.py" <<'EOF'
import os
here = os.path.dirname(os.path.abspath(__file__))
os.makedirs('auger_outputs', exist_ok=True)
open('auger_outputs/table.txt', 'w').write(open(os.path.join(here, 'auger_oca', 'OCA.dat')).read())
open('auger.spectrum.out', 'w').write('366.0 0.001\n')
EOF
  touch "$td/st/auger_singlet/r2TM_SDA_002_001" "$td/st/x_singlet.rassi.h5"
  MOLCAS=$td/molcas rerun --table "$td/other.dat" --name other "$td/st" > /dev/null
  if grep -q other "$td/st/oca_other/auger_singlet/auger_outputs/table.txt" && \
     [[ -f $td/st/auger_singlet/r2TM_SDA_002_001 ]]; then
    echo "OK   rerun with the other table; saved densities kept"; echo "SELFTEST PASS"; return 0
  fi
  echo "FAIL rerun"; echo "SELFTEST FAIL"; return 1
}

if [[ ${1:-} == selftest ]]; then selftest; else rerun "$@"; fi
