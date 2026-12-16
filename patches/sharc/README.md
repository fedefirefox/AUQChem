# SHARC 4.1 patches used in production (GPL-3.0-or-later)

SHARC (https://github.com/sharc-md/sharc4) is Copyright (c) University of Vienna and licensed under the GNU General
Public License v3 or later. Every patch, script and interface file in this folder is a derivative of SHARC and is
distributed under the same licence (SPDX tag in each file). The full licence text is [COPYING](COPYING): the
FSF-distributed 2007 GPL-3.0 file. The current copy at https://www.gnu.org/licenses/gpl-3.0.html differs only in
https URLs. AUQChem ships **no SHARC source and no binaries**:
only these patch files, a build script and an interface subclass that loads the unchanged upstream
`SHARC_MOLCAS.py` at run time.

Upstream base: SHARC 4.1, commit `ec7ae73723ff710f4fa3f2fbfb2b798a53b6976d` ("Merge pull request #31 from
sharc-md/release_4.1"). The series below, applied to that commit, reproduces the source tree of the patched binary
used for the production SO-XMS-CASPT2 surface-hopping ensembles (0001-0003; identical except for reworded comments;
checked 2026-11-23 with `diff -r`). 0004 (5 Dec 2026) changes nothing unless the input sets `nowrite_restart_files`; 0005 (5 Dec 2026) changes only hops with a zero-norm hopping direction, which the unpatched code turned into NaN.

| File | Fixes | Symptom without it |
|---|---|---|
| `0001-restart-lpzpe-write.patch` | `restart.f90`: write the LP-ZPE counts/arrays only when LP-ZPE is active | gfortran build: crash or unreadable `restart.ctrl` at the first restart write when LP-ZPE is off |
| `0002-wfoverlap-perl-foreach-qw.patch` | `wfoverlap/source/write_allocmod.pl`: `foreach $type (qw(...))` | wfoverlap does not build with Perl ≥ 5.18 |
| `0003-uninitialised-controls-zhou-cap-calc-dipole.patch` | `input.F90`: `army_ants = 0`, `phase_correction_algo` always defined (Akimov); `qm.f90`: Zhou loop capped at 100 sweeps; `restart.f90`: `calc_dipole = 1` after a restart | no surface hops at all (garbage `army_ants`), hangs (Zhou), no phase correction; after any restart the dipoles are stale (`output.dat` repeats the last DM) |
| `0004-integrators-honour-nowrite-restart-files.patch` | `integrators.f90`: the three velocity-Verlet integrators write `restart.traj` only if `write_restart_files` (the keyword `nowrite_restart_files` was ignored there) | `restart.traj` (∝ nstates² × natom) rewritten every step: 837 MB and ~20 s per step for 76 states × 229 atoms |
| `0005-zero-hopping-direction-velocity-fallback.patch` | `electronic.f90` + `nuclear.F90`: if the hopping direction has zero norm (no coupling vector between the two MCH states: different multiplicity or M_S, reached through SOC), frustration test and rescaling use the masked velocity (ekincorrect 1) | with `ekincorrect` ≥ 2 such a hop passes the test for any gap (Δ = 0) and the rescaling factor is 0/0: Ekin = NaN, the next QM call crashes |
| `qmmm-static-point-charges.patch` | interface, **not in `series`**: `bin/SHARC_QMMM.py` appends frozen point charges (`SHARC_QMMM_STATIC_PC=<file>`, x y z q in bohr) to the QM child's charge field; no MM energy or gradient for them | a large moving droplet is unaffordable (sharc.x ∝ nstates² × natom) while a small one misses the long-range field |
| `openmm-energy-on-gradient-only-calls.patch` | interface, **not in `series`**: `bin/SHARC_OPENMM.py` always requests the energy | every SHARC_QMMM + SHARC_OPENMM trajectory crashes at its first surface hop (gradient-only call, `getPotentialEnergy()` on a State without energies) |
| `lvc-multipole-rotation.patch` | interface, **not in `series`**: `bin/SHARC_LVC.py` rotates the multipolar-fit quadrupoles correctly (full off-diagonals; upstream 0.5 × in, 2 × out) in `rotate_multipoles` and its derivative | LVC with a `Multipolar Density Fit` block and `do_kabsch`: quadrupole terms wrong at any non-zero solute orientation (1.6e-4 Eh in MCH energies at 2.4°) |
| `series` | order of application | |
| `build_sharc_patched.sh` | copy source → apply series → `make sharc` with gnu/no-pysharc overrides and `-finit-local-zero -finit-derived` → atomic install | |
| `SHARC_MOLCAS_remedies.py` | interface subclass: OpenMolcas v26.06 `_get_overlaps` regex fix (every NACDR request otherwise fails), QM remedy ladder (CASPT2 THRESHOLD, MCLR threshold/EXPDimension, RASSCF level shift/restart), samestep step-0 JobIph save | |

## Apply and build

```bash
# 1. check the series against your checkout (no build)
patches/sharc/build_sharc_patched.sh "$SHARC_SRC" /tmp/unused --dry-run
# 2. build into a new folder (your checkout stays untouched); ENV_PREFIX = conda env with gfortran, lapack, blas, fftw
ENV_PREFIX=<conda env> patches/sharc/build_sharc_patched.sh "$SHARC_SRC" <build dir>
export SHARC_X=<build dir>/bin/sharc.x
```
The series needs pristine upstream sources. A checkout that already carries local edits (an earlier manual patch, a
modified `Makefile`) fails at `0001` ("does not apply"); check with `git status --short` and test on a clean export
instead: `git -C "$SHARC_SRC" archive ec7ae737 source wfoverlap/source | tar -x -C <clean dir>` (the commit warning
"at unknown" is then expected). [validated 4 Dec 2026: dirty checkout FAIL at 0001, clean export of the same commit
applies 0001-0003]
Manual alternative from the top of a SHARC 4.1 checkout: `for p in $(cat <AUQChem>/patches/sharc/series); do patch -p1 < <AUQChem>/patches/sharc/$p; done`
(or `git apply`), then build as upstream with `USE_COMPILER=gnu USE_LIBS=gnu USE_PYSHARC=false` and
`F90FLAGS="-O3 -fPIC -g -ffree-line-length-none -finit-local-zero -finit-derived"`.

After building:
- run the LVC test of `skills/sharc/references/keywords_and_lvc_tests.md`;
- run `skills/sharc/scripts/sharc_ctrl_check.py --traj <dir>` after step 0. It must report army_ants 0 and phase_correction_algo 0;
- restart check for 0003: restart a copy past tmax with a fake `QM/runQM.sh` that saves QM.in and exits 1. The patched binary
  asks for `DM`; the unpatched one does not. For runs made before the fix, `skills/sharc/scripts/dm_check.py` lists the
  stale-DM steps.

QM/MM interface patches (Python overlay; the upstream tree stays untouched) [validated 5 Dec 2026, LVC/MM smoke runs]:
```bash
O=<software-root>/sharc/4.1-qmmm-<variant>; mkdir -p $O/bin
cp $SHARC/bin/SHARC_QMMM.py $SHARC/bin/SHARC_OPENMM.py $SHARC/bin/SHARC_LVC.py $O/bin/ && (cd $O && for f in $O/bin/*.py; do cp $f $f.orig; done)
for p in qmmm-static-point-charges openmm-energy-on-gradient-only-calls lvc-multipole-rotation; do (cd $O && patch -p1 < <AUQChem>/patches/sharc/$p.patch); done
# QM/runQM.sh: export PYTHONPATH=$O/bin:$SHARC/lib:$SHARC/bin   (overlay first: SHARC_HYBRID imports the children by name)
#              [export SHARC_QMMM_STATIC_PC=$PWD/static_pc.txt]; python $O/bin/SHARC_QMMM.py QM.in
```
Check that the overlay is the one imported (`python -c "import SHARC_OPENMM, SHARC_LVC; print(SHARC_OPENMM.__file__, SHARC_LVC.__file__)"` with that
PYTHONPATH), then run a trajectory through its first hop. The recipe and gates: `skills/sharc/references/keywords_and_lvc_tests.md`
(LVC/MM).

Interface subclass: set `QM_WRAPPER=<AUQChem>/patches/sharc/SHARC_MOLCAS_remedies.py` for
`skills/sharc/scripts/run_trajectory.slurm`. It replaces `$SHARC/bin/SHARC_MOLCAS.py` in `QM/runQM.sh` in place
(`sed -i` keeps the execute bit), and needs `$SHARC` at run time.

## Tests
- `python3 SHARC_MOLCAS_remedies.py selftest` checks the remedy edits, failure detection and the RASSI overlap
  parser in both layouts. It needs no SHARC.
- `build_sharc_patched.sh <checkout> /tmp/x --dry-run` checks that the series applies. It needs a SHARC 4.1
  checkout (registry `needs=sharc`, with `SHARC_SRC` set).

Provenance: the build fixes of the production SHARC 4.1 gfortran/conda build, the uninitialised-field and
calc_dipole patch of the production patched binary (13 and 16 Nov 2026), the interface wrappers of two
production projects, and the restart-write and QM/MM fixes of an LVC/MM (vibronic model in a moving MM solvent)
project (5 Dec 2026). The comments were reworded and paths removed.
