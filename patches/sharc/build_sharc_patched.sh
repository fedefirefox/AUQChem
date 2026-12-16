#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Build a patched SHARC 4.1 sharc.x from an upstream checkout, without touching that checkout.
#   build_sharc_patched.sh <SHARC_SRC> <BUILD_DIR> [--dry-run]
#     SHARC_SRC  SHARC 4.1 checkout (git, commit ec7ae737 expected; a warning otherwise)
#     BUILD_DIR  new folder: source copy + patches applied; the binary goes to BUILD_DIR/bin/sharc.x (atomic mv, so
#                running jobs keep theirs); UPSTREAM_COMMIT, PATCHES and build.log are written next to it
#   env: ENV_PREFIX  conda env with gfortran, lapack/blas, fftw (default $CONDA_PREFIX)
#        F90, CC     compilers (default the conda x86_64-conda-linux-gnu-* if present, else gfortran/gcc)
#        LIBS        link line (default "-L$ENV_PREFIX/lib -Wl,-rpath,$ENV_PREFIX/lib -llapack -lfftw3 -lblas -lgfortran")
#   --dry-run    only check that the patch series applies (patch --dry-run on a temporary copy), exit 0/1
# The make variables USE_PYSHARC=false USE_COMPILER=gnu USE_LIBS=gnu override the Makefile defaults (Intel + MKL +
# pysharc), so the upstream Makefile needs no patch. -finit-local-zero -finit-derived make any field SHARC reads
# without assigning 0, as in upstream's Intel builds. wfoverlap (separate make in wfoverlap/source) needs 0002.
# Tested 2026-11-23: --dry-run on a clean ec7ae737 copy (series applies; result equals the production source).
# Provenance: generalised from the build script of the production patched binary.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
SRC=${1:?usage: build_sharc_patched.sh <SHARC_SRC> <BUILD_DIR> [--dry-run]}
OUT=${2:?usage: build_sharc_patched.sh <SHARC_SRC> <BUILD_DIR> [--dry-run]}
DRY=${3:-}
[[ -d $SRC/source ]] || { echo "no SHARC source tree in $SRC"; exit 1; }
commit=$(git -C "$SRC" rev-parse HEAD 2>/dev/null || echo unknown)
[[ $commit == ec7ae737* ]] || echo "WARNING: $SRC is at $commit, the patches were made for ec7ae737 (SHARC 4.1)"
apply_series() {  # apply_series <tree> [--dry-run]
  local p
  while read -r p; do
    [[ -z $p || $p == \#* ]] && continue
    if [[ ${2:-} == --dry-run ]]; then
      (cd "$1" && patch -p1 --dry-run -s < "$here/$p" > /dev/null) || { echo "FAIL: $p does not apply"; return 1; }
      (cd "$1" && patch -p1 -s < "$here/$p")            # later patches of the series build on earlier ones
    else
      (cd "$1" && patch -p1 < "$here/$p")
    fi
    echo "applies: $p"
  done < "$here/series"
}
if [[ $DRY == --dry-run ]]; then
  t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
  mkdir -p "$t/wfoverlap"; cp -a "$SRC/source" "$t/"; cp -a "$SRC/wfoverlap/source" "$t/wfoverlap/"
  apply_series "$t" --dry-run && echo "patch series OK on $commit"; exit $?
fi
[[ -e $OUT/source ]] && { echo "$OUT/source exists: use a new BUILD_DIR"; exit 1; }
E=${ENV_PREFIX:-${CONDA_PREFIX:?set ENV_PREFIX or activate the build env}}
if [[ -x $E/bin/x86_64-conda-linux-gnu-gfortran ]]; then F90=${F90:-$E/bin/x86_64-conda-linux-gnu-gfortran}; CC=${CC:-$E/bin/x86_64-conda-linux-gnu-gcc}; fi
F90=${F90:-gfortran}; CC=${CC:-gcc}
LIBS=${LIBS:-"-L$E/lib -Wl,-rpath,$E/lib -llapack -lfftw3 -lblas -lgfortran"}
mkdir -p "$OUT/wfoverlap" "$OUT/bin"
cp -a "$SRC/source" "$OUT/"; cp -a "$SRC/wfoverlap/source" "$OUT/wfoverlap/"
apply_series "$OUT"
echo "$commit" > "$OUT/UPSTREAM_COMMIT"; cp "$here/series" "$OUT/PATCHES"
( cd "$OUT/source" && rm -f ./*.o ./*.mod sharc1.x sharc.x
  make sharc USE_PYSHARC=false USE_COMPILER=gnu USE_LIBS=gnu F90="$F90" CC="$CC" \
    F90FLAGS="-O3 -fPIC -g -ffree-line-length-none -finit-local-zero -finit-derived" LD="$LIBS" ) 2>&1 | tee "$OUT/build.log"
cp "$OUT/source/sharc1.x" "$OUT/bin/sharc.x.new" && mv "$OUT/bin/sharc.x.new" "$OUT/bin/sharc.x"
sha1sum "$OUT/bin/sharc.x" | tee -a "$OUT/build.log"
echo "next: SHARC_X=$OUT/bin/sharc.x; run the LVC test (references/keywords_and_lvc_tests.md) and sharc_ctrl_check.py"
