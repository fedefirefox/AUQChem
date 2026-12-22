#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# check_patch.sh - test the OpenMolcas patches of this directory (no build, no install).
# Usage:
#   check_patch.sh selftest          rebuild each hunk's pre-image from the patch itself, apply, compare the post-image
#                                    (no OpenMolcas sources needed)
#   check_patch.sh <OpenMolcas src>  dry-run every patch against a COPY of the files it touches; says whether each
#                                    patch applies, is already applied, or conflicts (the tree is never modified); a
#                                    patch whose file the tree lacks is written for another tree (README) and SKIPs,
#                                    and a tree that no patch matches fails
# Tested 23 Nov 2026: selftest; dry-run against an OpenMolcas v26.06 (b65003763) checkout: applies cleanly, and the
#   patched routine equals the production overlay's (comments aside).
# Tested 21 Dec 2026: the XCHEM fork (xchemqc faf92af3) expcsf.f as shipped: the EXPCSF patch applies cleanly and the
#   CRPR patch skips; the overlay's patched copy: already applied.
set -uo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
mode=${1:-selftest}
rc=0
checked=0
td=$(mktemp -d "${TMPDIR:-/tmp}/check_patch.XXXXXX")
trap 'rm -rf "$td"' EXIT
for p in "$here"/*.patch; do
  name=$(basename "$p")
  grep -q "LGPL-2.1" "$p" || { echo "FAIL $name: no LGPL-2.1 notice"; rc=1; }
  files=$(sed -n 's#^--- a/\(.*\)#\1#p' "$p")
  if [[ $mode == selftest ]]; then
    for f in $files; do
      mkdir -p "$td/pre/$(dirname "$f")" "$td/want/$(dirname "$f")"
      # pre-image / post-image of each hunk (blank filler before the hunk start, as the hunk header says)
      awk -v F="$f" -v OUT="$td" '
        /^--- a\// { cur = substr($0, 7); next }
        /^\+\+\+ / { next }
        /^@@/ { if (cur != F) next; split($2, a, ","); s = -a[1]; while (n < s - 1) { print "" > OUT "/pre/" F; print "" > OUT "/want/" F; n++ } ; inh = 1; next }
        inh && cur == F && /^ / { print substr($0, 2) > OUT "/pre/" F; print substr($0, 2) > OUT "/want/" F; n++; next }
        inh && cur == F && /^-/ { print substr($0, 2) > OUT "/pre/" F; n++; next }
        inh && cur == F && /^\+/ { print substr($0, 2) > OUT "/want/" F; next }
      ' "$p"
    done
    if (cd "$td/pre" && patch -s -p1 < "$p") && diff -r "$td/pre" "$td/want" >/dev/null; then
      echo "PASS $name: hunks apply to their pre-image and give the post-image"
    else
      echo "FAIL $name: does not apply to its own pre-image"; rc=1
    fi
    rm -rf "$td/pre" "$td/want"
  else
    src=$mode
    for f in $files; do
      [[ -f $src/$f ]] || { echo "SKIP $name: $src/$f not found (a patch for another tree, or the file moved upstream: see README.md)"; rm -rf "$td/t"; continue 2; }
      mkdir -p "$td/t/$(dirname "$f")"; cp "$src/$f" "$td/t/$f"
    done
    checked=$((checked+1))
    if (cd "$td/t" && patch -s -p1 --dry-run < "$p" >/dev/null 2>&1); then
      echo "PASS $name: applies cleanly to $src"
    elif (cd "$td/t" && patch -s -p1 -R --dry-run < "$p" >/dev/null 2>&1); then
      echo "PASS $name: already applied in $src"
    else
      echo "FAIL $name: conflicts with $src (upstream changed the routine: check whether it is already fixed)"; rc=1
    fi
    rm -rf "$td/t"
  fi
done
if [[ $mode != selftest ]] && (( checked == 0 )); then
  echo "FAIL no patch of this directory matches $mode (not an OpenMolcas source root?)"; rc=1
fi
exit $rc
