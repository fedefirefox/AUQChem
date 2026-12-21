# Building ePolyScat E3.x on a current cluster toolchain

Tags as in [SKILL.md](../SKILL.md). Everything here was learned rebuilding a customised E3.2 tree (Dec 2026; a stock E3.2 tree was not tried) on an
Ubuntu 22.04 Slurm cluster with a Spack stack: gcc 12.2, OpenMPI 4.1.7 (UCX), OpenBLAS 0.3.28, AMD EPYC compute nodes.

## 1. Sources
- ePolyScat is distributed by its authors under their own terms; obtain it from them and keep the archive and its
  SHA256 in the build folder (`SOURCE.sha256`). Never copy sources or binaries into AUQChem.
- Layout: `src/` (Fortran 90 + `.for` + `.m4`), `include/<MACH>.mk` (compiler settings), `include/<MACH>.mpiwrapper.gen`
  (writes the run wrapper `bin/ePolyScat`), `include/<MACH>.batch.com`, `tests/` (32 tests in E3.2: `.inp`, the SCF
  output they read, and the reference standard output `.ostnd`), `extras/compare.sh`, `manual/`.
- Environment: `pe` = tree root (inputs use `'$pe/tests/...'`), `MACH` = machine file name, `TMPDIR` = scratch.
  `make` builds into `$pe/TMPDIR` and `obj/`.
- Newer test suites (e.g. the C 1s test34 the ukrmolplus benchmarks use) belong to later E3 releases, not E3.2.

## 2. Machine file
Start from the GNU one shipped (`DebianGFortran.mk`) and change [validated 2026-12-21]:
- `SHELL = /bin/bash` (the shipped `/bin/csh` breaks `make testall`: its recipe is a bash `for` loop);
- `FORTMPI := mpif90`, `FORT := gfortran`;
- flags `-O2 -march=x86-64-v3 -mtune=znver3 -fallow-argument-mismatch -fallow-invalid-boz -std=legacy` (the code
  passes scalars and arrays of different shapes through implicit interfaces; gfortran ≥ 10 rejects that without
  `-fallow-argument-mismatch`). `x86-64-v3` runs on Zen2–Zen4 and recent Intel; never `-march=native` on mixed clusters;
- `LFLAGS := -L<openblas>/lib -Wl,-rpath,<openblas>/lib -lopenblas` (rpath: jobs need no module for the BLAS);
- keep `LAPACKR := D`, `LAPACKC := Z`, `MPI := ON`, `MPIF90 := ON`; `RUNBATCH` is unused by AUQChem.
Some distributed trees hard-code `export MACH=<name>` in the Makefile: override it with `make MACH=<yours> ...`.
Serial `make` (module dependencies are not declared for parallel make): about 5 min for 53 executables.

## 3. Source bugs that surface with modern compilers [validated 2026-12-21]
| Symptom | Cause | Fix (patch) |
|---|---|---|
| Compile error `There is no specific subroutine for the generic 'mpi_send'` in `Vposfit.f90`, `Vpos.f90` | `CALL MPI_SEND(..., MPI_COMM_WORLD, status, ierr)`: MPI_SEND has no status argument. With OpenMPI ≤ 1.6 `USE MPI` did not check interfaces and `status` silently took the place of `ierr` | drop `status,` (0001) |
| Every rank: `free(): invalid pointer` / SIGSEGV right after `End GetPGroup`, in `SymGen` → `GetBasisRep` (`IF (ASSOCIATED(rep)) DEALLOCATE (rep)`) | `rep`, `Trans` (SymGen) and `ntypep`, `ntypepab` (main program) are pointers tested with `ASSOCIATED()` before any assignment: undefined behaviour; old compilers happened to leave them null | initialise `=> NULL()` at declaration (0002) |
How the second one was found: a debug build (`-O0 -g -fbacktrace -fcheck=all`) of the same tree, one test on 2 ranks;
the backtrace names the line. Keep that recipe for the next crash. The debug build also reports array-temporary
warnings (harmless) and the bounds issues listed in SKILL.md "Pitfalls".

## 4. Patches and the licence question
The two fixes are kept as unified diffs against the E3.2 tree (`patch -p1` from the tree root), applied in order by the
build job and listed in `PATCHES` inside the build. They contain a few lines of upstream source as context. Whether
they may go into `patches/epolyscat/` (which needs the upstream licence text, as for `patches/sharc/`) is the
maintainer's decision; until then they live with the site's software root. Report both bugs upstream
(`reported-bugs/epolyscat/`). [pending]

## 5. Run wrapper (replaces the PBS/LSF wrappers)
`include/<MACH>.mpiwrapper.gen` writes `bin/ePolyScat`; `make all` calls it and then `chmod`s `bin/ePolyScat_custom`,
so the generator must create that name too (a symlink), or `make all` ends with an error after a complete build.
The AUQChem wrapper, inside a Slurm allocation:
```bash
ePolyScat input.inp > output.out 2>&1   # EPS_NP ranks, default $SLURM_NTASKS; 2>&1 keeps mpirun's abort text
```
It sets `pe` to its own tree (a `pe` from your environment is ignored, so an old build never runs by accident), makes a
fresh folder under `$TMPDIR`, writes `inp.dat` with only `$pe` expanded (as `envsubst '$pe'`, done with perl), runs
`mpirun -np N $pe/bin/ePolyScat.exe` there and removes the folder. The program writes `.idy` and other named files into
that folder: give `FileName` absolute paths, or copy what you need, if files beyond stdout must be kept. [general
guidance] The shipped wrapper (and site wrappers derived from it) `eval`s the input through a shell here-document; do
not use it.

## 6. Gate A: the test suite [validated 2026-12-21, E3.2 + patches 0001-0002, 8 MPI ranks]
`make MACH=<yours> testall` runs the 32 tests one after the other through `bin/ePolyScat` (inside a Slurm job with N
tasks) and writes `tests/testNN.out`; all 32 reached `Finalize` in 41 min (0.7 s to 10 min each; test15 and test20 are
the longest). `extras/compare.sh` (`CompDiffStnd`) prints only values that differ by more than 1e-6 relative, and it
printed nothing even where values differed: do not read its silence as a pass. Compare yourself:
- the key lines (`MaxIter =`, `alcoef`, `EPhi`, `SelcRoots`, `CalcInt(L) value`), value by value: 28 of the 30 tests with key lines agree to
  ≤ 2e-7 relative (the last printed digit; most exactly), test30 to 1.6e-5;
- tests without key lines (09: orbital views; 23): every number, ignoring lines that depend on the run (time, host,
  paths, `Proc id ... Last grid point` = the per-rank grid split; the references used 16 ranks);
- this customised tree prints orbital energies ("Orig n Eng =") and a different grid index (`irg`) in the orbital
  summary: format, not physics (the radii agree).
Read every difference that remains. In E3.2 they were:
| Test | Difference | Verdict |
|---|---|---|
| test08 | β MIX of the plane-wave GetCros ±Infinity at three energies (reference 0.53, −7.13, 2.00); CalcIntL values of 1e-17 to 1e-24 | β MIX ill-defined there (A0 < 0 in `MAX(A0, TINY)`); integrals are noise around zero. All σ and β L/V agree |
| test30 | ResSearch: 15 of 16 reference poles reproduced to ~1e-7, one missing, two extra | resonance search not reproducible; not validated |

## 7. The shipped build script
`scripts/build_epolyscat.sh build` does §1–6 in one job (archive, patches, machine file, wrapper, make, testall) from
environment variables; load the compiler, MPI and OpenBLAS modules of your site first. The numeric comparison of §6
stays a separate, read-every-difference step.

## 8. Housekeeping
- Versioned build folders (`E3.2-<variant>`), never overwritten; a failed build is renamed, not reused.
- One row per build in the software registry, with toolchain, flags, patches, gate A result; mark broken builds
  explicitly so nobody picks up an earlier "built" row.
