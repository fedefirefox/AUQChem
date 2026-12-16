# UKRmol+ on S3DF: sources, build, tests, runtime settings

Everything below was done on S3DF in Nov 2026 (login/interactive node AMD EPYC 7713P, RHEL8; batch partition
`milano`, glibc 2.34 on the compute nodes). Paths are placeholders: `<project>/` = project root in group storage,
`<env>/` = the conda environment (`<software-root>/envs/ukrmol`), `<install-prefix>/` = the UKRmol+ install prefix
(`<software-root>/ukrmolplus/3.3/install`; software root: hpc-s3df software_root.md). `slurm/*.slurm`, `log/` and `docs/`
in the tags are the original project's job scripts and logs (pattern, not shipped); the bundled code is in `../scripts/`.

## 1. Sources (pin and checksum) [validated 2026-11-09]

| package | version | source | SHA256 of the archive used |
|---|---|---|---|
| UKRmol-in | 3.3.0 | https://zenodo.org/records/18340340 | `1b81e423b7e2a5a530c336cfc7f7ab50d6f2705abf771c71d6119fc065d9cac2` (`ukrmol-in-3.3.0.tar.gz`) |
| UKRmol-out | 3.3.0.1 | https://zenodo.org/records/18538198 | `6fecd651d1b953004926bcd2485d18a1645f2a13fca93e176458b0d48f556a9b` (`ukrmol-out-3.3.0.1.tar.gz`) |
| GBTOlib | 4.0.0 | Zenodo (also bundled in UKRmol-in) | `588f73bbf515f8efd1aa39ca175d4025734ad3e69c7b5583c08de2665f4ca9f2` (`GBTOLib-4.0.0.zip`) |
| UKRmol-scripts | release 1.0 | https://gitlab.com/Uk-amor/UKRMol/UKRmol-scripts | `ef2593d750a93f20a400328a606e34b63ef99a8a535913c0b108e6c42aca778c` (`UKRmol-scripts-release-1.0.zip`) |

- UKRmol-out 3.3.0.1 requires GBTOlib 4.0.0 (release notes). The GBTOlib inside `ukrmol-in-3.3.0/source/gbtolib` is
  byte-identical to the Zenodo GBTOlib 4.0.0, so the joint build uses the bundled copy. [validated, `docs/ukrmol_source_notes.md`]
- The 3.3.0.1 UKRmol-out tarball unpacks into a directory called `ukrmol-out-3.3.0/`; CMake reports commit "3.3.0".
  Record the archive checksum, not the directory name. [validated 2026-11-10, `log/build-cmake.log`]
- UKRmol-scripts provides the continuum GTO library (`basis.sets/swmol3.continuum.q<q>.r<a>.L<l>`) and the
  exponent-optimisation recipe (UKRmol-scripts' own `tools/continuum.basis/optimize_l*_exponents`). [validated]
- Method paper: Z. Mašín, J. Benda, J. D. Gorfinkiel, A. G. Harvey, J. Tennyson, Comput. Phys. Commun. 249, 107092
  (2020). Container (development fallback only, not proof of multi-node MPI on S3DF): `zdenekmasin/ukrmol_plus` on
  Docker Hub. [literature]

## 2. Conda environment (conda-forge) [validated 2026-11-10, `env/environment.yml`, `env/ukrmol.lock.txt`]

```yaml
name: ukrmol
channels: [conda-forge]
dependencies:
  - python=3.11
  - compilers          # gcc/gfortran 15.3 at the time
  - cmake              # 4.4.5
  - make
  - git
  - openmpi            # 5.0.11
  - openmpi-mpifort
  - mkl                # 2026.1, provides ILP64 BLAS/LAPACK/ScaLAPACK
  - mkl-devel
  - arpack             # 3.9.1
  - hdf5
  - pyscf              # 2.15.0: target SCF + Molden (see ../../pyscf/SKILL.md)
  - numpy
  - scipy
  - matplotlib
  - h5py
```
- Create it under the software root (`CONDA_PKGS_DIRS=<software-root>/cache/conda-pkgs conda env create -p <env> -f environment.yml`), keep the explicit lock file
  (`conda list --explicit`) next to it.
- **Then pin the sysroot:** `conda install -p <env> sysroot_linux-64=2.28` (this also downgrades `kernel-headers` to
  4.18). The default sysroot (2.39) produces binaries that need newer glibc than the RHEL8 login nodes (2.28). After the
  rebuild, `objdump -T <install-prefix>/bin/scatci | grep -o 'GLIBC_[0-9.]*' | sort -V | tail -1` gave `GLIBC_2.27`,
  and the same binaries ran on the RHEL8 interactive node (glibc 2.28) and on milano (2.34). [validated 2026-11-10,
  `log/env_sysroot228.log`, `log/verify-*.out`]
- The environment received the `_x86_64-microarch-level=3` (zen3) metapackage and the matching PySCF build; that
  build runs on EPYC 7713. An environment that received level 4 (AVX-512) builds crashed with "Illegal instruction"
  ([pyscf](../../pyscf/SKILL.md)). Check `conda list -p <env> | grep microarch` before building on an environment.
  [validated 2026-11-16]

`activate.sh` (source it; do not execute):
```bash
export UKR_ENV=<env>  UKR_PREFIX=<install-prefix>
export PATH=$UKR_PREFIX/bin:$UKR_ENV/bin:$PATH
export LD_LIBRARY_PATH=$UKR_PREFIX/lib:$UKR_ENV/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
export CC=$UKR_ENV/bin/mpicc CXX=$UKR_ENV/bin/mpicxx FC=$UKR_ENV/bin/mpifort
export OMPI_CC=$UKR_ENV/bin/x86_64-conda-linux-gnu-gcc OMPI_CXX=$UKR_ENV/bin/x86_64-conda-linux-gnu-g++
export OMPI_FC=$UKR_ENV/bin/x86_64-conda-linux-gnu-gfortran
export MKLROOT=$UKR_ENV
ulimit -s unlimited 2>/dev/null || true
```

## 3. Joint build of UKRmol-in + UKRmol-out [validated 2026-11-10, `slurm/10_build.slurm`]

The recipe follows `ukrmol-in-3.3.0/conda/build_with_conda_sca_elpa.sh` (flags, GBTOlib MPI defines), but links MKL
ILP64 BLAS/LAPACK/ScaLAPACK from the environment instead of building ScaLAPACK/ELPA.
```bash
L=$UKR_ENV/lib
BLAS="$L/libmkl_gf_ilp64.so;$L/libmkl_gnu_thread.so;$L/libmkl_core.so;$L/libgomp.so;-lpthread;-lm;-ldl"
SCALAPACK="$L/libmkl_scalapack_ilp64.so;$L/libmkl_blacs_openmpi_ilp64.so"
cmake -S ukrmol-in-3.3.0 -B <software-root>/ukrmolplus/3.3/build/double_mkl \
  -D CMAKE_BUILD_TYPE=Release -D CMAKE_INSTALL_PREFIX=$UKR_PREFIX \
  -D CMAKE_C_COMPILER=$CC -D CMAKE_Fortran_COMPILER=$FC \
  -D CMAKE_Fortran_FLAGS="-fdefault-integer-8 -std=f2018 -O3 -fopenmp" \
  -D GBTOlib_Fortran_FLAGS="-Dusempi;-Dsplitreduce;-Dmpithree" \
  -D UKRMOL_OUT_DIR=<src>/ukrmol-out-3.3.0 \
  -D BLAS_LIBRARIES="$BLAS" -D LAPACK_LIBRARIES="$BLAS" \
  -D WITH_SCALAPACK=ON -D SCALAPACK_LIBRARIES="$SCALAPACK" \
  -D ARPACK_LIBRARIES=$L/libarpack.so \
  -D MPIEXEC_EXECUTABLE=$UKR_ENV/bin/mpiexec -D MPIEXEC_PREFLAGS="--oversubscribe" \
  -D CMAKE_EXE_LINKER_FLAGS="-Wl,-rpath,$L" -D CMAKE_SHARED_LINKER_FLAGS="-Wl,-rpath,$L"
cmake --build <software-root>/ukrmolplus/3.3/build/double_mkl -j 16 && cmake --install <software-root>/ukrmolplus/3.3/build/double_mkl
```
- CMake must report "Detected 8-byte integer LAPACK interface", "CDENPROP will be built with ScaLAPACK", "SCATCI will
  be built with Arpack", "MULTIDIP will be built with ScaLAPACK". `-fdefault-integer-8` must match ILP64 MKL
  (`mkl_gf_ilp64`); the LP64 OpenBLAS of conda does not match. [validated]
- "No quantum chemistry program will be used for testing" is expected: the tests use stored Molden files. [validated]
- The build took a few minutes on 8–16 cores (interactive node or `slurm/10_build.slurm`, 16 CPUs, 32 GB, 2 h limit).
- Executables installed (subset that matters here): `scatci_integrals`, `congen`, `scatci`, `mpi-scatci`, `denprop`,
  `cdenprop`, `swinterf`, `rsolve`, `mpi_rsolve`, `dipelm`, `multidip`, `photodelays`, `numcbas`, `gtobas`,
  `orbitals_to_cube`, `phase_match`, `phase_match_orbitals`, `rmt_interface`, `timedel`, `reson`. [validated, `log/build-executables.txt`]

## 4. Tests (Gate A) [validated 2026-11-10, `slurm/25_verify_compute_node.slurm`, `slurm/20_ctest.slurm`]

- Run tests inside a Slurm job, not on the login node:
  ```bash
  export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
  cd build/double_mkl
  ctest -R "photoionization.*parallel" --output-on-failure
  ctest -R "photoionization.*serial"   --output-on-failure    # separately, never with -j
  ```
- Each test runs integrals → UKRmol-in → UKRmol-out in a shared directory. In the verification job the parallel
  photoionization tests passed (18/18) while 6 serial UKRmol-out tests failed because the stages did not run in
  order. Run one mode at a time and without `-j`. [validated 2026-11-10]
- Compare test outputs with a numeric diff (a project `compare_test_outputs.py`; pattern, not shipped): a relative difference of exactly 2.0 in
  `target.properties` is a sign flip of an arbitrary CI vector; small differences (1e-3 to 1e-2 relative) appeared in a
  few `photoionization.beta0.dat` points of some tests. Note them; do not suppress failures.
- Smallest photoionization test: `D2h_photoionization_CC_atomic` (He). Closest template for core holes:
  `tests/suite/C2v_photoionization_PCCHF_{A,B}` (single-hole HF-like ion targets with a GTO continuum). No test
  exercises the pw-dipole files or MF dipoles directly, so add your own DIPELM cross-check (Gate B). [validated]
- The full bundled suite (338 tests, ~1–6 h) is `slurm/20_ctest.slurm`; it was listed as optional and no log of a
  complete run was kept. [open item]
- Also rerun one small own calculation from scratch on a compute node and compare with the interactive run:
  pw dipoles agreed to ~2e-8 relative. [validated 2026-11-10]

## 5. Runtime settings [validated 2026-11-10/11, `config/site_config.sh`]

```bash
export OMP_NUM_THREADS=${SLURM_CPUS_PER_TASK:-1}  MKL_NUM_THREADS=$OMP_NUM_THREADS
export HDF5_USE_FILE_LOCKING=FALSE
export GFORTRAN_UNBUFFERED_PRECONNECTED=y      # keep stdout/stderr in program order
ulimit -s unlimited
```
- MPI was used only inside one node, through the environment's `mpirun --oversubscribe -np N` (not `srun`).
  Multi-node runs were not tested. [validated single node]
- gfortran prints "Note: The following floating-point exceptions are signalling: IEEE_INVALID_FLAG" at the end of
  almost every program. It is harmless, but it went to unbuffered stderr while stdout was block-buffered, landed
  between "EIGEN-ENERGIES" and the value, and crashed a parser. `GFORTRAN_UNBUFFERED_PRECONNECTED=y` fixes the order;
  parsers should also skip non-numeric lines. [validated 2026-11-11, `work/continuum_basis/README.md`]
- Every output ends with "***ERROR AND WARNING MESSAGE COUNTS"; grepping for "ERROR" flags every run. Check
  "NUMBER OF ERROR MESSAGES: 0", `MPI_ABORT`, `FATAL ERROR` and return codes. [validated]

## 6. Slurm resources that worked (milano, one node) [validated 2026-11-10/11, `slurm/*.slurm`]

| stage | layout | memory / time | notes |
|---|---|---|---|
| `scatci_integrals` | 2 MPI ranks × 16 OpenMP threads | 128 GB, 8 h limit | ~46 min for ~150 target + ~390 continuum GTOs (l ≤ 6, a = 13 bohr); `fort.16` ≈ 17 GB |
| CONGEN/SCATCI/DENPROP/CDENPROP/SWINTERF/RSOLVE/DIPELM | serial programs, `OMP_NUM_THREADS=32` | same job | minutes in total for ~1300 configurations per irrep |
| l_max + 1 continuum | 2 × 16 | 256 GB, 16 h | estimated 30–45 GiB per rank |
| velocity-gauge extension | 1 task × 16 threads | 96 GB, 5 h | reuses the inner region |

- **OOM rule:** `scatci_integrals` replicates the AO and MO integral arrays on every rank, plus a
  `max_ijrs_size` buffer (MiB per rank) for the 2-electron transformation. 8 ranks (one run) and 16 ranks (benchmark
  runs) on one node were OOM-killed (rc 137, "oom_kill events"). Use few ranks × many threads. [validated 2026-11-10]
- **Memory/size scaling** fitted to this project's runs (within ~3 %; use only as a first estimate):
  AO integrals MiB/rank ≈ 704 + 0.0706 N_cAO², MO integrals MiB/rank ≈ 610 + 0.0733 N_ckept²,
  `fort.16` GB ≈ 2.18 + 1.455e-4 N_ckept² (N_cAO = continuum GTO functions, N_ckept = continuum orbitals kept after
  deletion, all irreps); time grows steeply (~N_AO^5–7.5) and ×~1.3 per extra high-l shell. [validated 2026-11-11,
  `work/continuum_basis/README.md`]
- **Stale files:** if an integrals run dies, the next attempt aborts at once (rc 1) because `moints` exists. Delete
  `moints`, `fort.16` and `log_file.*` of the unfinished attempt before retrying (the stage driver does it). [validated 2026-11-10]
- Keep a resumable stage driver with `stage_<name>.done` markers, so a resubmission skips finished stages
  ([workflow_photoionization_dipoles.md](workflow_photoionization_dipoles.md)).
- Log every submission (`log/submitted_jobs.txt`) and write `sacct` accounting into the run directory. When the
  assistant's shell has no Slurm client, give the user a one-line `submit.sh` command; see [hpc-s3df](../../hpc-s3df/SKILL.md).
