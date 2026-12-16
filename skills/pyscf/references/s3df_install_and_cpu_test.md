# PySCF on S3DF: the "Illegal instruction" crash, how to test a build, environments that work

`<env>` = a conda/micromamba environment, `<venv>` = a Python virtual environment, `<project>/` = a project directory
in group storage. Context labels: `ukr` = UKRmol+ photoionization project, `cvd` = core–valence dipole project,
`dyn` = heavy-atom dynamics project with grid analysis (all Nov 2026).

## 1. What happened [validated]
- In the `dyn` project a micromamba environment (created Aug 2026 from an `environment.yml` that listed `pyscf`
  without a version or build pin)
  could not be used on S3DF: "Illegal instruction" / core dump on the milano nodes and on the interactive/login nodes
  (AMD EPYC 7713/7713P). Grid analysis was rewritten in numpy instead. [validated 2026-11-13, `dyn`]
- In the `cvd` project the same crash appeared with PySCF 2.13 from that environment; a new venv with the PyPI wheel
  of PySCF 2.15.0 ran. The environment used by running jobs was not modified. [validated 2026-11-15, `cvd`]
- In the `ukr` project a conda-forge environment with PySCF 2.15.0 ran RHF, grids and Molden export on milano and on
  the interactive nodes without problems. [validated 2026-11-10, `ukr`]

## 2. Diagnosis (retest on 2026-11-16, an interactive login node, AMD EPYC 7713P) [validated 2026-11-16]
| | crashing env (`dyn`) | working env (`ukr`) |
|---|---|---|
| PySCF build | `pyscf-2.13.1-py310h50f34b9_1400` | `pyscf-2.15.0-py311h990ede3_1300` |
| microarch metapackage | `_x86_64-microarch-level-4-3_x86_64_v4` (x86-64-v4 = AVX-512) | `_x86_64-microarch-level-3-3_zen3` |
| libcint | `libcint-6.1.3-h64ba90f_2` (zmm instructions: 0) | identical build (0) |
| `pyscf/lib/libcgto.so`, zmm (AVX-512) instructions | 4690 | 0 |
| `import pyscf`, `gto.M(...)` | pass | pass |
| first integral `mol.intor('int1e_ovlp')` | **SIGILL, rc 132**, in `gto/moleintor.py:getints2c` | pass |
| RHF | — | pass |
- The CPU flags show `avx2` but no `avx512f`. The AVX-512 code is in PySCF's own compiled helper library
  (`libcgto.so`), not in libcint, although the crash happens in an integral call and was first reported as "libcint".
- Conclusion: a PySCF build for x86-64 level 4 was installed into an environment used on Zen 3 CPUs.
- How the level-4 build got there is not known. conda-forge publishes microarchitecture-optimised variants; the
  solver chooses the level from the `__archspec` virtual package of the machine that solves the environment and
  prefers the highest compatible level. [literature: conda-forge knowledge base, "microarch"] An environment solved
  on (or for) an AVX-512 host therefore gets level-4 builds that crash on Zen 3. [general guidance]

## 3. Test any compiled Python package before building on it [validated 2026-11-16]
Run on the login node, on the interactive node, and inside a short Slurm job on every partition you will use:
```bash
grep -o -m1 -w avx512f /proc/cpuinfo || echo "no AVX-512 on $(hostname)"
lscpu | grep 'Model name'
conda list -p <env> | grep -E "microarch|pyscf|libcint"          # level 3 / zen3 for milano
objdump -d "$(<env>/bin/python -c 'import pyscf, os; print(os.path.dirname(pyscf.__file__))')/lib/libcgto.so" \
  | grep -c zmm                                                   # must be 0 on a CPU without avx512f
cd /tmp; ulimit -c 0                                              # no core files in the project directory
PYTHONNOUSERSITE=1 <env>/bin/python -X faulthandler - <<'EOF'
from pyscf import gto, scf
m = gto.M(atom='O 0 0 0; H 0 0.76 0.59; H 0 -0.76 0.59', basis='cc-pvdz', verbose=0)
print('int1e_ovlp', m.intor('int1e_ovlp').shape, flush=True)
print('E(RHF) =', scf.RHF(m).kernel())
EOF
echo "rc=$?"                                                      # 132 = SIGILL (illegal instruction)
```
- `-X faulthandler` prints the Python stack at the fatal signal, which shows the failing call.
- The same idea applies to numba, MKL-linked numpy/scipy, h5py and compiled Fortran codes: one real call, on the real
  node type, before anything is built on top. [general guidance; OpenMolcas specifics in ../../openmolcas/SKILL.md]

## 4. Environments that worked
### 4.1 conda-forge environment with a level-3 build [validated 2026-11-10/16, `ukr`]
Spec (abridged): `python=3.11, compilers, cmake, openmpi, mkl, mkl-devel, arpack, hdf5, pyscf, numpy, scipy,
matplotlib, h5py` from conda-forge, created in group storage. It received `_x86_64-microarch-level=3` (zen3),
pyscf 2.15.0 (`*_1300`), libcint 6.1.3. Ran RHF/cc-pVDZ with symmetry, Becke grids (`dft.gen_grid`), `eval_ao` with
gradients, Molden export, on milano batch nodes and the interactive node.

### 4.2 PyPI wheel in a venv on a standalone CPython [validated 2026-11-15, `cvd`]
```bash
# software root: hpc-s3df software_root.md (interpreter and caches from the root; the venv may be per project)
UV_PYTHON_INSTALL_DIR=<software-root>/python UV_CACHE_DIR=<software-root>/cache/uv uv python install 3.12
uv venv --python <software-root>/python/cpython-3.12*/bin/python3.12 <venv>   # <venv> = <project>/env/pyscf or a shared env
uv pip install --python <venv>/bin/python pyscf==2.15.0 geometric numpy scipy h5py matplotlib
rm -f ~/.local/bin/python3.12          # uv drops this link into the home directory
```
- PySCF 2.15.0 (wheel) + geomeTRIC 1.1.1 + numpy 2.5 / scipy 1.18 / h5py 3.16 on CPython 3.12.13 ran DFT geometry
  optimisations, analytic Hessians and TDA on EPYC. Keep `requirements.lock.txt`.
- Use a standalone interpreter under group storage: the assistant's sandbox has its own `/usr/bin/python3` (3.12)
  while the RHEL8 login node has 3.6; a venv built on the sandbox interpreter broke the user's scripts.
- In launcher/site scripts: `PYTHONNOUSERSITE=1`, an explicit `PYTHONPATH`, and do not inherit the user's own
  `PYTHONPATH` (a site-wide conda put python3.13 packages there). [validated 2026-11-15, `cvd`]

## 5. Fixes, in order of preference
1. **New environment, tested on the target CPU** (PyPI wheel, or a conda-forge environment that received level 3).
   [validated]
2. **Solve conda environments on the oldest CPU you will run on**, and check the microarch package afterwards.
   [general guidance]
3. **Pin the level** in the environment spec, e.g. `_x86_64-microarch-level=3`, or override the detected
   architecture while solving (`CONDA_OVERRIDE_ARCHSPEC=<arch>`; check that your conda/mamba honours it, and confirm
   with `conda info`, which lists `__archspec`). [general guidance, not tested here]
4. **Never repair in place an environment that running jobs use** (a change mid-run can break them); create a new one
   and switch new jobs to it. [validated 2026-11-15, `cvd`]
5. If no working PySCF is available, the specific task can often be done in numpy: GTO evaluation from the
   OpenMolcas HDF5 basis datasets (verify by reproducing `AO_OVERLAP_MATRIX`), Becke cells with
   `scipy.integrate.lebedev_rule` ([recipes_validated_here.md](recipes_validated_here.md) §8). [validated 2026-11-13, `dyn`]
