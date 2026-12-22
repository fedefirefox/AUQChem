#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Build an isolated Python environment for the AUQChem dynamics / TR-XPS scripts and run their self-tests.
#   setup_dynamics_env.sh <venv_dir> [base_python] [--with-pyscf]
# <venv_dir>: where to create the venv (group storage, never the 30 GB home); base_python: a CPython 3.10-3.12 under group
# storage (conda env or standalone CPython; NOT the sandbox /usr python, see hpc-s3df). --with-pyscf adds the PySCF wheel
# for dyson_coulomb_dipoles.py and an integral smoke test (see the pyscf skill, s3df_install_and_cpu_test.md, for the
# SIGILL / AVX-512 issue on milano: test integrals on the node type you will run on).
# What it installs (tested 18 Nov 2026 on S3DF, Python 3.11):
#   numpy<2.3 scipy<1.16 h5py matplotlib pillow + Renormalizer from GitHub (PyPI only had 0.0.11), pinned to the tested
#   commit, with its dependencies (sympy opt_einsum pyyaml qutip print-tree2 pytest).
# Self-tests run at the end (~8 min on one core): core_coherence_grid.py test, renormalizer_coherence.py test (T9),
# trxps_signal.py selftest (incl. the detection layer), fit_sop_model.py test, lvc_stencil.py selftest,
# vc_wavepacket.py selftest and vc_renormalizer.py selftest (vibronic-coupling models, ~15 s), ml_mctdh.py selftest
# and ml_autotree.py selftest (ML-MCTDH, ~1-2.5 min on a shared node). Each prints
# PASS/FAIL; the script exits non-zero on any FAIL.
set -euo pipefail
VENV=${1:?usage: setup_dynamics_env.sh <venv_dir> [base_python] [--with-pyscf]}
BASE=${2:-python3}
PYSCF=0
for x in "$@"; do [[ "$x" == "--with-pyscf" ]] && PYSCF=1; done
[[ "$BASE" == "--with-pyscf" ]] && BASE=python3
RENORM_COMMIT=3507afde83fd6f408c1c2198aad4dfe455d88312
HERE="$(cd "$(dirname "$0")" && pwd)"
export PYTHONNOUSERSITE=1
"$BASE" -c 'import sys; assert (3, 10) <= sys.version_info[:2] <= (3, 12), sys.version' || { echo "need Python 3.10-3.12"; exit 1; }
[[ -x "$VENV/bin/python" ]] || "$BASE" -m venv "$VENV"
P="$VENV/bin/python"
"$P" -m pip install -q --upgrade pip
"$P" -m pip install -q "numpy<2.3" "scipy<1.16" h5py matplotlib pillow sympy opt_einsum pyyaml pytest qutip print-tree2
"$P" -m pip install -q "git+https://github.com/shuaigroup/Renormalizer.git@${RENORM_COMMIT}"
if [[ $PYSCF == 1 ]]; then
  "$P" -m pip install -q "pyscf==2.15.0"
  "$P" - <<'PY'
from pyscf import gto, scf, dft
mol = gto.M(atom="N 0 0 0; N 0 0 1.1", basis="cc-pvdz", verbose=0)
e = scf.RHF(mol).run().e_tot
g = dft.gen_grid.Grids(mol); g.build()
print(f"pyscf integral smoke test: E(RHF) = {e:.6f} Eh, {len(g.weights)} grid points -> OK")
PY
fi
"$P" - <<'PY'
import numpy, scipy, renormalizer
print("numpy", numpy.__version__, "scipy", scipy.__version__, "renormalizer", renormalizer.__file__)
PY
fail=0
cd "$(mktemp -d)"
"$P" "$HERE/core_coherence_grid.py" test || fail=1
"$P" "$HERE/renormalizer_coherence.py" test 2>/dev/null || fail=1
"$P" "$HERE/trxps_signal.py" selftest || fail=1
"$P" "$HERE/fit_sop_model.py" test || fail=1
"$P" "$HERE/lvc_stencil.py" selftest || fail=1
"$P" "$HERE/vc_wavepacket.py" selftest || fail=1
"$P" "$HERE/vc_renormalizer.py" selftest 2>/dev/null || fail=1
"$P" "$HERE/ml_mctdh.py" selftest || fail=1
"$P" "$HERE/ml_autotree.py" selftest || fail=1
[[ $fail == 0 ]] && echo "ALL SELF-TESTS PASS: use $P" || { echo "SELF-TEST FAILURE"; exit 1; }
