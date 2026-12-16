#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# augeroca_step.sh NAME FLAG DEST - run AugerOca in the OpenMolcas WorkDir right after a RASSI with TDYS + DYSON.
#   NAME singlet|triplet   FLAG --s|--t   DEST $CurrDir (results go to DEST/auger_NAME/)
# Called from the state input written by auger_mol.py:  >> SHELL bash <scripts>/augeroca_step.sh singlet --s $CurrDir
# (EMIL refuses "SHELL rm", so the clean-up lives here.)
# AugerOca (upstream: $MOLCAS/Tools/AugerOca/auger_main.py --spec) collects auger.spectrum.out in a background shell it
# does not wait for: wait until tmp.spectrum.out is gone, copy r2TM_* (Auger densities), auger_outputs/ and
# auger.spectrum.out, then clear them so the next RASSI starts clean.
# Environment: MOLCAS (required); python3 on PATH with numpy + h5py; AUQ_AUGEROCA_TABLE=<OCA.dat> optional (runs a
#   temporary copy of AugerOca with that integral table; the install is never modified; see reported-bugs OM-001).
# Usage: augeroca_step.sh NAME FLAG DEST | augeroca_step.sh selftest
# Tested 2026-12-11: selftest (mock AugerOca with a delayed background collection; table override copy) and the N2
#   KLL production run of Example F. Provenance: generalized from a project step script.
set -euo pipefail

run_oca() {   # run_oca FLAG LOG: AugerOca in the current directory, optional table override
  local flag=$1 log=$2 code=$MOLCAS/Tools/AugerOca tmp=""
  if [[ -n ${AUQ_AUGEROCA_TABLE:-} ]]; then
    [[ -f $AUQ_AUGEROCA_TABLE ]] || { echo "augeroca_step: table $AUQ_AUGEROCA_TABLE not found" >&2; return 3; }
    tmp=$(mktemp -d "${TMPDIR:-/tmp}/augeroca_XXXX")
    cp "$code/auger_main.py" "$tmp/"; cp -r "$code/auger_oca" "$tmp/"
    cp "$AUQ_AUGEROCA_TABLE" "$tmp/auger_oca/OCA.dat"
    code=$tmp
  fi
  python3 "$code/auger_main.py" -d . --aes "$flag" --spec > "$log" 2>&1 || { [[ -n $tmp ]] && rm -rf "$tmp"; return 1; }
  for _ in $(seq 1 120); do
    [[ -s auger.spectrum.out && ! -e tmp.spectrum.out ]] && break
    sleep 1
  done
  [[ -n $tmp ]] && rm -rf "$tmp"
  [[ -s auger.spectrum.out && ! -e tmp.spectrum.out ]] || { echo "augeroca_step: no auger.spectrum.out" >&2; return 1; }
}

step() {
  local name=$1 flag=$2 dest=$3
  # explicit checks: set -e is suspended when the caller tests our exit status (e.g. inside "( ... ) && ...")
  [[ -n ${MOLCAS:-} ]] || { echo "augeroca_step: MOLCAS not set" >&2; exit 3; }
  compgen -G "r2TM_*" > /dev/null || { echo "augeroca_step: no r2TM_* (RASSI without TDYS?)" >&2; exit 1; }
  run_oca "$flag" "$dest/augeroca_$name.out" || exit 1
  rm -rf "$dest/auger_$name" && mkdir -p "$dest/auger_$name" || exit 1
  cp -r r2TM_* auger_outputs auger.spectrum.out "$dest/auger_$name/" || exit 1
  rm -rf r2TM_* auger_outputs auger.spectrum.out
  echo "augeroca_step: $name: $(wc -l < "$dest/auger_$name/auger.spectrum.out") lines -> $dest/auger_$name"
}

selftest() {
  local td; td=$(mktemp -d "${TMPDIR:-/tmp}/augeroca_selftest_XXXX"); trap 'rm -rf "$td"' RETURN
  mkdir -p "$td/molcas/Tools/AugerOca/auger_oca" "$td/wd" "$td/dest"
  echo "# shipped table" > "$td/molcas/Tools/AugerOca/auger_oca/OCA.dat"
  echo "# replacement table" > "$td/repl.dat"
  # mock AugerOca: writes outputs and collects the spectrum in a delayed background shell, like the real --spec
  cat > "$td/molcas/Tools/AugerOca/auger_main.py" <<'EOF'
import os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__))
table = open(os.path.join(here, 'auger_oca', 'OCA.dat')).read().strip()
os.makedirs('auger_outputs', exist_ok=True)
open('auger_outputs/Auger_OCA.r2TM_SDA_002_001.out', 'w').write('# Spectrum: BE(eV) and Intensity from OCA: 366.0 0.001\n')
open('table_used.txt', 'w').write(table)
subprocess.Popen('echo x > tmp.spectrum.out; sleep 2; echo "366.0 0.001" > auger.spectrum.out; rm -f tmp.spectrum.out', shell=True)
EOF
  local ok=1
  ( cd "$td/wd" && touch r2TM_SDA_002_001 && MOLCAS=$td/molcas step singlet --s "$td/dest" > /dev/null ) || ok=0
  [[ -s $td/dest/auger_singlet/auger.spectrum.out && ! -e $td/wd/r2TM_SDA_002_001 ]] || ok=0
  grep -q shipped "$td/wd/table_used.txt" || ok=0
  echo "$([[ $ok == 1 ]] && echo OK || echo FAIL)   waits for the background collection, copies and cleans (shipped table)"
  local ok2=1
  ( cd "$td/wd" && rm -f table_used.txt && touch r2TM_SDA_002_001 && \
    MOLCAS=$td/molcas AUQ_AUGEROCA_TABLE=$td/repl.dat step triplet --t "$td/dest" > /dev/null ) || ok2=0
  grep -q replacement "$td/wd/table_used.txt" 2>/dev/null || ok2=0
  grep -q shipped "$td/molcas/Tools/AugerOca/auger_oca/OCA.dat" || ok2=0
  echo "$([[ $ok2 == 1 ]] && echo OK || echo FAIL)   AUQ_AUGEROCA_TABLE runs a copy with the replacement table; install untouched"
  local ok3=1
  ( cd "$td/wd" && rm -f r2TM_* && MOLCAS=$td/molcas step singlet --s "$td/dest" > /dev/null 2>&1 ) && ok3=0
  echo "$([[ $ok3 == 1 ]] && echo OK || echo FAIL)   no r2TM_* (TDYS missing) -> non-zero exit"
  [[ $ok == 1 && $ok2 == 1 && $ok3 == 1 ]] && { echo "SELFTEST PASS"; return 0; } || { echo "SELFTEST FAIL"; return 1; }
}

if [[ ${1:-} == selftest ]]; then selftest; else step "$@"; fi
