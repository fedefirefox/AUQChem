#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Build ePolyScat E3.x from the licensed source archive into a versioned folder, apply source patches, write a
# GNU/OpenMPI machine file and a Slurm-safe run wrapper, then run the 32-test suite (gate A) and report it.
# Theory: none (build recipe); setup_and_build.md in this skill explains every choice.
#
# Usage (on a compute node, e.g. inside an sbatch job with N tasks; ETH and most sites forbid builds on login nodes):
#   EPS_SRC=<archive.zip|.tar.gz> EPS_PREFIX=<versioned target dir> [EPS_PATCHES=<dir of *.patch>] \
#   [BLAS_DIR=<dir with libopenblas.so>] [CPUFLAGS="-march=x86-64-v3 -mtune=znver3"] [EPS_TESTS=0] \
#     bash build_epolyscat.sh build
#   bash build_epolyscat.sh selftest        (no compiler, no ePolyScat: machine file + wrapper + patch logic, < 5 s)
# Needs on PATH for "build": mpif90 (OpenMPI or MPICH wrapping gfortran >= 10), gfortran, make, m4, patch, perl,
#   unzip or tar; libopenblas in BLAS_DIR or on LD_LIBRARY_PATH/LIBRARY_PATH (load your site's modules first).
# Outputs in EPS_PREFIX: bin/ePolyScat.exe + tools, bin/ePolyScat (wrapper), PATCHES, SOURCE.sha256, build.log,
#   testall.log, tests/testNN.out, gate_a.txt (per test: Finalize, wall time). The numeric comparison with the
#   reference outputs is done separately (setup_and_build.md §6): CompDiff's silence is not a pass.
# Tested 2026-12-21: selftest PASS. The same steps as a site job (an earlier version of this wrapper and build path)
#   built the customised E3.2 with gcc 12.2 + OpenMPI 4.1.7 + OpenBLAS 0.3.28 and ran the 32 tests to Finalize (41 min,
#   8 ranks); this script's own build path has not yet run a real build [pending].
# Provenance: generalized from a site build job (paths, accounts and module names removed).
set -euo pipefail

log() { printf '%s %s\n' "$(date '+%F %T')" "$*"; }
die() { log "ERROR: $*" >&2; exit 1; }

write_machine_file() {   # write_machine_file <tree> <blasdir> <cpuflags>
  local fextra="-fallow-argument-mismatch -fallow-invalid-boz -std=legacy"
  cat > "$1/include/AuqGFortran.mk" <<EOF
   SHELL = /bin/bash

   FORTMPI := mpif90
   FORT := gfortran
   FFLAGSMPI := -O2 $3 $fextra
   FFLAGSMPIO := -O2 $3 $fextra
   FFLAGS := -O2 $3 $fextra
   LFLAGS := -L$2 -Wl,-rpath,$2 -lopenblas
   M4FLAGS :=

   DPRE := OFF
   CRAY := OFF
   DOSF := OFF
   IRIXP := ON
   UAIX := OFF
   UAIXMC := 100
   GEN := OFF
   LAPACKR := D
   LAPACKC := Z
   MPI := ON
   MPIF90 := ON
   RUNBATCH := false
EOF
}

write_wrapper_gen() {    # write_wrapper_gen <tree>: the generator make calls; it writes bin/ePolyScat
  cat > "$1/include/AuqGFortran.mpiwrapper.gen" <<'EOG'
#!/bin/bash
[ -d "$1" ] || { echo "usage: ${0##*/} bin_path"; exit 1; }
cat > "$1/ePolyScat" <<'EOW'
#!/bin/bash
# ePolyScat <input.inp> [mpirun options...]: runs in a fresh folder under $TMPDIR; inp.dat = input with only $pe expanded
set -eu
[ $# -ge 1 ] && [ -r "$1" ] || { echo "usage: ePolyScat input.inp" >&2; exit 2; }
here=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
export pe=$here                      # always this tree: never an old $pe from the caller's environment
inp=$(readlink -f "$1"); shift
np=${EPS_NP:-${SLURM_NTASKS:-2}}
w=$(mktemp -d "${TMPDIR:-/tmp}/eps.XXXXXX")
perl -pe 's/\$(?:\{pe\}|pe(?![A-Za-z0-9_]))/$ENV{pe}/g' < "$inp" > "$w/inp.dat"   # = envsubst '$pe' (gettext is not on every node)
[ -n "${EPS_DRYRUN:-}" ] && { cat "$w/inp.dat"; rm -rf "$w"; exit 0; }
cd "$w"
rc=0; ${EPS_MPIRUN:-mpirun} -np "$np" "$@" "$pe/bin/ePolyScat.exe" || rc=$?
cd /; rm -rf "$w"; exit $rc
EOW
chmod +x "$1/ePolyScat"
ln -sfn ePolyScat "$1/ePolyScat_custom"     # the Makefile's permissions target expects this name
EOG
  chmod +x "$1/include/AuqGFortran.mpiwrapper.gen"
}

apply_patches() {        # apply_patches <tree> <patchdir>: in name order, -p1, listed in <tree>/PATCHES
  : > "$1/PATCHES"
  [[ -n $2 && -d $2 ]] || return 0
  local pf
  for pf in "$2"/*.patch; do
    [[ -e $pf ]] || continue
    (cd "$1" && patch -p1 --forward --batch < "$pf" > /dev/null) || die "patch $(basename "$pf") does not apply"
    basename "$pf" >> "$1/PATCHES"
  done
}

find_blas() {
  local d
  for d in ${BLAS_DIR:-} ${LD_LIBRARY_PATH:+${LD_LIBRARY_PATH//:/ }} ${LIBRARY_PATH:+${LIBRARY_PATH//:/ }}; do
    [[ -e $d/libopenblas.so ]] && { echo "$d"; return 0; }
  done
  return 1
}

build() {
  [[ -n ${SLURM_JOB_ID:-} || ${LOCAL_OK:-0} == 1 ]] || die "not in a Slurm job: builds belong on a compute node (LOCAL_OK=1 to override)"
  local src=${EPS_SRC:?set EPS_SRC} dest=${EPS_PREFIX:?set EPS_PREFIX} cpu=${CPUFLAGS:--march=x86-64-v3 -mtune=znver3}
  [[ -r $src ]] || die "no archive $src"
  [[ -e $dest ]] && die "$dest exists: versioned builds are never overwritten"
  local blas; blas=$(find_blas) || die "libopenblas.so not found: set BLAS_DIR or load the module"
  command -v mpif90 >/dev/null || die "mpif90 not on PATH"
  log "gfortran $(gfortran -dumpfullversion)  mpif90 $(command -v mpif90)  openblas $blas"
  local tmp; tmp=$(mktemp -d "${TMPDIR:-/tmp}/epsbuild.XXXXXX")
  case $src in
    *.zip) unzip -q "$src" -d "$tmp" ;;
    *.tar.gz|*.tgz) tar -xzf "$src" -C "$tmp" ;;
    *) die "unknown archive type: $src" ;;
  esac
  local top; top=$(find "$tmp" -mindepth 1 -maxdepth 1 -type d | head -n 1)
  [[ -f $top/Makefile && -d $top/src ]] || die "no ePolyScat tree (Makefile + src/) in $src"
  mkdir -p "$(dirname "$dest")"; mv "$top" "$dest"; rm -rf "$tmp"
  BUILD_OK=0; BUILD_DEST=$dest      # globals: the EXIT trap runs after build() has returned
  trap '[[ ${BUILD_OK:-0} == 1 ]] || { [[ -d ${BUILD_DEST:-} ]] && mv "$BUILD_DEST" "$BUILD_DEST.failed-$$"; log "FAILED: tree kept as ${BUILD_DEST:-?}.failed-$$"; echo "RESULT epolyscat-build: FAIL"; }' EXIT
  sha256sum "$src" | awk '{print $1}' > "$dest/SOURCE.sha256"
  apply_patches "$dest" "${EPS_PATCHES:-}"
  log "patches: $(tr '\n' ' ' < "$dest/PATCHES")"
  write_machine_file "$dest" "$blas" "$cpu"
  write_wrapper_gen "$dest"
  export pe=$dest MACH=AuqGFortran
  (cd "$dest" && make MACH=AuqGFortran clean > build.log 2>&1 || true)
  if ! (cd "$dest" && make MACH=AuqGFortran all >> build.log 2>&1); then
    (cd "$dest" && make -k MACH=AuqGFortran all > build_k.log 2>&1 || true)
    { grep -B4 -E "Error:|undefined reference" "$dest/build_k.log" | grep -E "^\.\./src/|Error|undefined" | head -n 60; } || true
    die "build failed: $dest/build.log (all errors: build_k.log)"
  fi
  ldd "$dest/bin/ePolyScat.exe" | grep -q "not found" && die "unresolved libraries: $(ldd "$dest/bin/ePolyScat.exe" | grep 'not found')"
  log "built $(ls "$dest"/bin/*.exe | wc -l) executables"
  if [[ ${EPS_TESTS:-1} == 1 ]]; then
    log "make testall"
    (cd "$dest" && make MACH=AuqGFortran testall > testall.log 2>&1) || log "testall returned non-zero (testall.log)"
    local t o n=0
    for t in "$dest"/tests/test??.inp; do
      o=${t%.inp}.out
      if [[ -s $o ]] && grep -q "Finalize" "$o"; then
        n=$((n + 1)); echo "$(basename "${t%.inp}") Finalize $(grep 'Finalize' "$o" | awk '{print $4}' | tail -n 1) s"
      else
        echo "$(basename "${t%.inp}") NOT FINISHED"
      fi
    done > "$dest/gate_a.txt"
    local nt; nt=$(ls "$dest"/tests/test??.inp | wc -l)
    log "tests finished: $n / $nt (gate_a.txt; compare the numbers next)"
    if (( n < nt )); then
      BUILD_OK=1                                   # keep the built tree; the tests are what failed
      echo "RESULT epolyscat-build: FAIL (built, but only $n of $nt tests reached Finalize; gate_a.txt)"
      exit 1
    fi
  fi
  BUILD_OK=1
  echo "RESULT epolyscat-build: PASS (built; tests to Finalize unless EPS_TESTS=0); gate A numeric comparison still to do"
}

selftest() {
  local td fail=0; td=$(mktemp -d); trap 'rm -rf "$td"' RETURN
  chk() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; fail=1; fi; }
  mkdir -p "$td/tree/include" "$td/tree/bin" "$td/tree/src"
  printf 'a\nline with status\n' > "$td/tree/src/x.f90"
  write_machine_file "$td/tree" /opt/blas "-march=x86-64-v3"
  chk "machine file: bash shell" "grep -q '^   SHELL = /bin/bash' '$td/tree/include/AuqGFortran.mk'"
  chk "machine file: argument-mismatch flag + rpath" "grep -q 'fallow-argument-mismatch' '$td/tree/include/AuqGFortran.mk' && grep -q 'rpath,/opt/blas' '$td/tree/include/AuqGFortran.mk'"
  write_wrapper_gen "$td/tree"
  (cd "$td/tree" && include/AuqGFortran.mpiwrapper.gen bin)
  chk "wrapper + ePolyScat_custom link written" "[[ -x '$td/tree/bin/ePolyScat' && -L '$td/tree/bin/ePolyScat_custom' ]]"
  cat > "$td/in.inp" <<'EOF'
Convert '$pe/tests/a.g03' 'g03'
# comment with $(touch PWNED) and `touch PWNED2` and $HOME
EOF
  local out; out=$(cd "$td" && pe=/X EPS_DRYRUN=1 TMPDIR="$td" bash "$td/tree/bin/ePolyScat" in.inp 2>&1 || true)
  chk "wrapper expands \$pe to its own tree (ignores the caller's \$pe)" "grep -q \"Convert '$td/tree/tests/a.g03'\" <<< \"\$out\""
  chk "wrapper does not run \$(...) or backquotes, keeps \$HOME literal" "[[ ! -e '$td/PWNED' && ! -e '$td/PWNED2' ]] && grep -q 'and \\\$HOME' <<< \"\$out\""
  mkdir -p "$td/p" "$td/a/src" "$td/b/src"; cp "$td/tree/src/x.f90" "$td/a/src/"; sed 's/status/fixed/' "$td/tree/src/x.f90" > "$td/b/src/x.f90"
  (cd "$td" && diff -u a/src/x.f90 b/src/x.f90 > p/0001-test.patch || true)
  apply_patches "$td/tree" "$td/p"
  chk "patch applied and listed" "grep -q fixed '$td/tree/src/x.f90' && grep -qx '0001-test.patch' '$td/tree/PATCHES'"
  : > "$td/src.zip"
  local msg; msg=$(unset SLURM_JOB_ID; LOCAL_OK=0 EPS_SRC="$td/src.zip" EPS_PREFIX="$td/new" bash "$0" build 2>&1; echo "rc=$?")
  chk "refuses a build outside a job (job guard, not a later check)" "grep -q 'not in a Slurm job' <<< \"\$msg\" && grep -q 'rc=1' <<< \"\$msg\""
  printf '#!/bin/bash\nbuild_ok_probe() { BUILD_OK=0; trap %s EXIT; BUILD_OK=1; }\nbuild_ok_probe\n' "'[[ \${BUILD_OK:-0} == 1 ]] || exit 3'" > "$td/trap.sh"
  chk "EXIT trap sees the success flag after the function returned (set -u)" "bash -u '$td/trap.sh'"
  local fake="$td/other"; mkdir -p "$fake/bin"; printf '#!/bin/bash\necho WRONG-TREE\n' > "$fake/bin/ePolyScat.exe"; chmod +x "$fake/bin/ePolyScat.exe"
  printf '#!/bin/bash\necho OWN-TREE\n' > "$td/tree/bin/ePolyScat.exe"; chmod +x "$td/tree/bin/ePolyScat.exe"
  printf '#!/bin/bash\nshift 2; exec "$@"\n' > "$td/fakempirun"; chmod +x "$td/fakempirun"     # drops "-np N"
  out=$(cd "$td" && pe="$fake" EPS_MPIRUN="$td/fakempirun" EPS_NP=1 TMPDIR="$td" bash "$td/tree/bin/ePolyScat" in.inp 2>&1 || true)
  chk "wrapper runs its own tree's binary even if \$pe is set" "grep -q OWN-TREE <<< \"\$out\" && ! grep -q WRONG-TREE <<< \"\$out\""
  [[ $fail == 0 ]] && echo "selftest PASS" || echo "selftest FAIL"
  return $fail
}

case ${1:-} in
  build) build ;;
  selftest) selftest ;;
  *) sed -n '2,20p' "$0"; exit 2 ;;
esac
