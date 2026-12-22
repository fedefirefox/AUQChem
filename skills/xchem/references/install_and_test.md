# Installing XCHEM and its OpenMolcas fork on S3DF, and the install gate [validated 20–21 Dec 2026]

Placeholders: `<software-root>` = the user's software root (`AUQ_SW`, hpc-s3df software_root.md); `<login-node>` = an
interactive node with internet access and a system gcc. Everything below was done once on S3DF; the numbers are from
that install.

## 1. Sources
| Item | Origin | Version used | Licence |
|---|---|---|---|
| XCHEM (XCHEM-QC `srcQC/`, XCHEM-SCAT `srcScat/`, `pyxchem/`, tutorials, manual) | `gitlab.com/xchem/xchem_public` | tag 2.0.0 = commit bb0846c1 (Nov 2023; MFPADs and β new in 2.0) | LGPL-2.1 |
| OpenMolcas fork | `gitlab.com/xchem/OpenMolcas`, branch `xchemqc` | commit faf92af3 (5 Aug 2020), on OpenMolcas 680340d (authored 6 Jul 2018, committed 9 Sep 2018), run with the EXPCSF patch (step 5) | LGPL-2.1 |
| HDF5 | support.hdfgroup.org (ftp releases tree) | 1.10.11, SHA256 recorded next to the tarball | BSD-style |
| Python env | uv venv on the root's standalone CPython 3.12 | numpy 2.5, h5py 3.16, pyparsing **2.4.7**, six, future, matplotlib (lock file) | BSD/MIT |

The fork differs from its 2018 base mainly in Seward (17 commits, 19 with merges): it writes the one- and two-electron integrals over the
polycentric + monocentric Gaussian basis in the form XCHEM-QC reads, with a two-exponent option and DKH one-electron
integrals. That is why a stock OpenMolcas cannot replace it.

## 2. Toolchain
- Intel Parallel Studio XE 2020 Update 4 from the site software tree: ifort and icc 19.1.3, MKL 2020.4. Set
  `INTEL_LICENSE_FILE` to the site licence directory before `compilervars.sh intel64` (the modulefile does it).
- icc needs a system gcc for headers and libraries: compile on a node that has one (the login node, gcc 8.5). Built on
  RHEL 8 (glibc 2.28), the binaries run on the RHEL 9 milano nodes.
- cmake 3.26: the fork declares `cmake_minimum_required(2.8.11)`, which gives a deprecation warning only. CMake ≥ 4.0
  rejects it; add `-DCMAKE_POLICY_VERSION_MINIMUM=3.5` there [pending].

## 3. Build recipe (one script with steps `hdf5 venv molcas xchem`; build on `<login-node>`, 16 make jobs)
1. **HDF5** (~13 min on group storage):
   `CC=gcc FC=ifort ./configure --prefix=<hdf5> --enable-fortran --enable-shared --disable-tests && make && make install`.
   Check that `h5fc -showconfig` names ifort as the Fortran compiler.
2. **Python env** (seconds): `uv venv -p <software-root>/python/... <software-root>/envs/xchem`, then
   `uv pip install numpy h5py 'pyparsing==2.4.7' six future matplotlib`, then write the lock file.
3. **Fork** (~8 min): `cmake ../src -DCMAKE_Fortran_COMPILER=ifort -DCMAKE_C_COMPILER=icc -DCMAKE_CXX_COMPILER=icpc
   -DCMAKE_BUILD_TYPE=Release -DOPENMP=ON -DLINALG=MKL -DMKLROOT=$MKLROOT -DHDF5=ON -DHDF5_ROOT=<hdf5> && make`.
   Then generate the driver into the build directory:
   `cd ../src/Tools/pymolcas && <env>/bin/python export.py <build>/pymolcas`.
4. **XCHEM** (~7 min, serial): `make all FC=ifort` in `srcQC/`, then `make all HDF5_PATH=<hdf5>` in `srcScat/`. This
   gives 59 executables in `bin/`.
5. **EXPCSF overlay of the fork** (minutes; [OM-005](../../../reported-bugs/openmolcas/OM-005-expcsf-unset-lex.md)):
   `bash <plugin>/patches/openmolcas/check_patch.sh <fork source root>` must say the EXPCSF patch applies cleanly.
   Then build the overlay as a separate software-root variant (`<fork>-expcsf`) by the recipe in
   [patches/openmolcas/README.md](../../../patches/openmolcas/README.md) (Option B, fork notes):
   - patch a copy of `expcsf.f` and compile it with the build's flags;
   - replace the object in a copy of `libmolcas.a`;
   - relink the 7 executables that contain `EXPCSF` and symlink the rest;
   - copy `pymolcas`.

   Check with the fork's standard tests 000 and 003 and the `hydrogen_tiny` gate, then register the overlay and point
   `MOLCAS` at it (§4). [validated 21 Dec 2026]

Failures met on the way, with their fixes (each in the build script as a comment):
| Symptom | Cause | Fix |
|---|---|---|
| `gcc: error: unrecognized command line option '-qopenmp'` linking `parnell.exe` | the 2018 CMake links C programs with the Fortran compiler's OpenMP flag | C/C++ compilers icc/icpc (upstream's `-compiler intel`) |
| no `pymolcas` after the build; configure says "Some python modules are not available: pyparsing six" | the configure-time python (system) lacks them, so CMake disables the target | generate it with `export.py` (step 3); see the next row before enabling the target |
| (avoided) the CMake `pymolcas` target's post-build `install_pymolcas.sh` | it copies the 2018 driver into `~/bin` or the first writable `PATH` directory, where it shadows the production OpenMolcas driver for every project | never build that target; the driver lives in the fork's build directory, first on `PATH` only inside the XCHEM environment |
| `TypeError: pyparsing_unicode() takes no arguments` from pymolcas | pyparsing 3 turned `pp.unicode` (a py2 alias of `str`) into a namespace class | pin pyparsing 2.4.7; pyxchem 2.0.0 runs with it |
| `ifort: error #10052: could not checkout FLEXlm license` | licence variable unset | export `INTEL_LICENSE_FILE` |
| `&rdm` (first molecular run): CSF2Det "Transformation from CSF 29 is not unitary 0.667" | the fork's `EXPCSF` drops a determinant from the printed CSF expansion that XCHEM reads (OM-005) | the EXPCSF overlay (step 5) |

## 4. Runtime environment (`env.sh` next to the build)
`INTEL_LICENSE_FILE`; `compilervars.sh intel64` (Intel and MKL runtime libraries); `XCHEM=<xchem>/src`;
`MOLCAS=<fork>-expcsf` (the overlay of step 5; `<fork>/build` without it); `HDF5_ROOT`, `HDF5_USE_FILE_LOCKING=FALSE`, `LD_LIBRARY_PATH += <hdf5>/lib`;
`PATH = <env>/bin:$MOLCAS:$MOLCAS/sbin:<hdf5>/bin:$PATH`; unset `PYTHONPATH PYTHONHOME VIRTUAL_ENV CONDA_PREFIX`.
Run: `python3 -W ignore::SyntaxWarning $XCHEM/pyxchem/pyxchem.py <input>`. Python 3.12 warns about invalid `\.`
escapes in pyxchem's regex strings; harmless, but a future Python may make them errors.
- On compute nodes without gcc, `compilervars.sh` prints `WARNING: 'gcc' was not found` twice: harmless at run time.
- **Memory:** the 2018 OpenMolcas allocates all of `MOLCAS_MEM` at start. In a 2 GB job, `MOLCAS_MEM=1000` was
  SIGKILLed (exit 137); pymolcas reported only `/rc=-1` after the Gateway banner, with no message. Keep `MOLCAS_MEM`
  well below the job's memory. pyxchem sets it from `&env molcas_mem`, overriding the environment; without the
  keyword it keeps the environment's value, or 400 MB if there is none [code fact, `pyxchem/steps/env.py`].
- srcScat programs print `WARNING: Unrecognized Parameter <name>` for keys of the shared parameter file that they do
  not use, and skip them (`ModuleParameterList.f90`). Harmless: e.g. `loadLocStates` is read by the box-eigenstate
  program and ignored by the others.
- `parnell` does not create the parent of `MOLCAS_WORKDIR`: create it first.

## 5. Checks before registering (hpc-s3df software_root.md rule 6)
| Check | Result |
|---|---|
| `ldd` on all 99 executables (40 fork + 59 XCHEM), clean `env -i` shell + `env.sh` | 0 missing libraries |
| CPU target | `%zmm` instructions only in Intel's dispatched `__intel_mic_avx512f_memcpy/memset` and libm `_b3` variants, which run only on CPUs that report AVX-512; every test below ran on AMD EPYC 7713 (milano) |
| fork `test/standard/000` (H₂ SCF/RASSCF/CASPT2) with `MOLCAS_TEST=CHECK` | all checks pass: energies to ≤ 1e-12 (tolerance 1e-8), quadrupoles 6.6e-8 (1e-5); 8 s |
| fork `test/standard/003` (Seward, SCF, SA-RASSCF, MS-CASPT2, RASSI) | all checks pass: energies ≤ 2.3e-11 (tolerance 1e-8), Seward integrals 2.9e-11 (1e-5); one check block runs with its tolerance raised 10× by the test itself; 19 s |
| `hydrogen_tiny` (1 core, `molcas_mem=400` from the input): all 14 modules incl. `&mfpad`, `&beta`, `&plot` | 84 s; **gate PASS 4/4** vs the shipped Results: 29 box eigenvalues to 1.1e-12 Eh, 20 eigenphases to 1.0e-12 rad, threshold −0.5671136420 Eh identical, z dipoles 2e-15 (zero by symmetry) |
| EXPCSF overlay (7 relinked executables) | `nm` finds `expcsf_` in all 7 relinked executables (none left unrelinked); fork `test/standard/000` and `003` pass with `MOLCAS_TEST=CHECK`; `hydrogen_tiny` gate PASS 4/4; the water CAS(8,6) `&rdm` that stopped before now passes, CSF 29 printing all 6 determinants |
| `hydrogen_small` (one auqjob stage, 8 cores, 16 GB; input as shipped, so `MOLCAS_MEM=400` from its `&env molcas_mem`, which overrides the job's own export) | 20 min wall, of which `&integrals` took 14 min (serial over the 22 × 22 monocentric exponent pairs) and `&ccm` 1.5 min, about 2.7 core-h; **gate PASS 4/4** (§6) |

## 6. The tutorial gate
`scripts/xchem_gate.py compare <run> <tutorial>/Results` compares every gated file the reference has (rules in the
script header). Notes:
- **The 2.0.0 file names differ from the 2020 tutorial results:**
  - `ScatteringStates/<method>/scat1.{dat,info,bin}` (label from `scatLabel`, default 1) instead of `scat_box.*`;
  - `&dta` writes `DipoleTransAmp<gauge>_<axis>_FromBoxState_<i>_1` (label appended). The unsuffixed name appears only
    when `&mfpad`/`&beta` run, as in `hydrogen_tiny`.

  The gate maps a missing reference name to the 2.0.0 one and prints which file it used.
- **Two `hydrogen_small` references that disagree:**
  - the repository's top-level README lists 723 retained box states with E₁ = −1.153749382 Eh and E₂ = −0.911900640 Eh;
  - the tutorial's `Results.tar.bz2` has 743 states with E₁ = −1.153749710 Eh and E₂ = −0.911922029 Eh.

  The likelier cause is a different input, not a different build. The tutorial README describes `multighost = t`;
  the shipped `h2.input` omits the keyword, and pyxchem's default is False. Gate against the tarball, which belongs to
  the shipped input. Use `--nbox N` when two runs keep different numbers of states; without it the gate fails on the
  count.

**Result of `hydrogen_small` on this install** (against `Results.tar.bz2`), gate PASS 4/4:
- box eigenvalues: all 743 states to 1.5e-7 Eh; E₁ = −1.1537497102 Eh to 1e-10. This build reproduces the tarball.
- scattering states: 20 energies, 2 open channels (ion 1 with s and p₀), eigenphases to 3.3e-10 rad, eigenchannel
  vectors to 1.4e-10 (up to one sign per column), thresholds identical (−0.5671136420 Eh);
- z-dipole amplitudes (length gauge, from the ground box state): max |amp| = 0.086, max |Δ| = 6.7e-11 (relative
  8e-10), after the global sign −1 the gate removes. That is the arbitrary sign of the box state (rule 6) seen in
  practice.

The auqjob stage reported `gate:FAIL` at first: the gate script then lacked the `_1` name mapping above. The cached
result is keyed on the marker's mtime, so after fixing the gate tool, move `logs/auqjob/gates.json` aside (keep it)
and run `auqjob status` again to re-evaluate.
