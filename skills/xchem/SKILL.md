---
name: xchem
description: XCHEM 2.0.0 (hybrid Gaussian–B-spline "GABS" close-coupling, LGPL-2.1) for correlated one-electron photoionization of small molecules, with its OpenMolcas fork (branch xchemqc), on S3DF. Covers what it computes (box eigenstates, multichannel scattering states and eigenphases, total and ion-resolved cross sections, length/velocity gauge, beta, MFPADs, autoionizing (Feshbach) resonances via complex absorbing potentials or partial widths, bound–continuum and continuum–continuum dipoles and TDSE matrices for attosecond models), when to prefer it over UKRmol+, the ifort + MKL + HDF5 (ifort modules) build of XCHEM and the 2018-based fork, the pyxchem module chain (&basis &integrals &orbitals &rdm &qci &bsplines &ccm &boxstates &scatteringstates &dta &mfpad &beta &preptdse &plot), running it inside an auqjob stage (never pyxchem's raw sbatch submission), the install gate on the bundled H2 tutorials (xchem_gate.py) and the convergence checks (box radius, B-spline density, monocentric l/k, channels, gauge, threshold windows). Use for: XCHEM, GABS, B-spline continuum, close coupling with CASSCF parent ions, autoionization, Fano profiles, resonance widths, eigenphases, photoionization delays near resonances, box states or continuum–continuum dipoles for a TDSE (RABBITT, streaking, pump–probe). Not for bound-state spectra (openmolcas), photoelectrons of hundreds of eV or large molecules (ukrmolplus), Slurm basics (hpc-s3df).
---
# XCHEM: correlated photoionization with a hybrid Gaussian–B-spline continuum

XCHEM (Universidad Autónoma de Madrid; method paper: literature I15) builds the molecular continuum by close coupling: parent-ion states from SA-CASSCF/
RASSCF (OpenMolcas), each augmented with one electron in the active orbitals, in monocentric Gaussians at the centre of
mass, or in B-splines that start at r = rmin, where the polycentric Gaussians have vanished, and run to rmax (tens to
hundreds of a.u.). B-splines and polycentric Gaussians do not overlap, so the integrals stay quantum-chemistry
integrals plus one-centre ones. That gives correlated ion states, interchannel coupling and autoionizing resonances
with correct Coulomb asymptotics in a large box. Theory and validation: [literature I14–I21](../qc-workflow/references/literature.md).
Installed and gated on two of the three bundled H₂ tutorials (Dec 2026); not yet used in a project or benchmarked on a
molecule.

Tags: **[validated <date>, <case>]** = held in a real run here; **[code fact]** = read in the XCHEM 2.0.0 sources;
**[manual]** = the XCHEM manual (`manual/` in the repository); **[pending]** = not yet run here.

## When to use / when not
- **Use:** photoionization of small molecules (diatomics, H₂O, small polyatomics) where correlation in the continuum
  matters: resonance series converging to excited ion states, Feshbach/shape resonances (positions, widths, Fano
  profiles), interchannel coupling, ion-resolved cross sections, β, MFPADs, eigenphases, photoionization delays near
  resonances; a box-eigenstate basis with bound–continuum and **continuum–continuum** dipoles (`&dta trans=cc`) and
  TDSE matrices (`&preptdse`) for attosecond pump–probe, RABBITT or streaking models.
- **Prefer [ukrmolplus](../ukrmolplus/SKILL.md)** for larger molecules, electron scattering, a mature R-matrix toolchain,
  or core-level photoelectrons of hundreds of eV (its Dyson + Coulomb-wave route). XCHEM's cost grows steeply with the
  monocentric l/k and the number of channels. Both codes on one small system is the natural cross-check.
- **Not here:** spin–orbit coupling (not implemented [manual]); double ionization (one ejected electron only);
  bound-state and core-excited spectra ([openmolcas](../openmolcas/SKILL.md)); Slurm practice ([hpc-s3df](../hpc-s3df/SKILL.md)).
- **Core holes:** `&rdm coreHoleParentIon` applies Molcas' HEXS to the parent ions [manual]. [pending] Not run here.

## Golden rules
1. **Two builds, one registry entry each.** XCHEM (XCHEM-QC `srcQC/` + XCHEM-SCAT `srcScat/`) and the XCHEM fork of
   OpenMolcas (branch `xchemqc`, Aug 2020, on OpenMolcas of 2018). A stock OpenMolcas does not replace the fork.
   pyxchem calls `pymolcas` from `PATH`, so the fork must come first there. Keep it apart from the production
   OpenMolcas. [validated 20 Dec 2026, install]
2. **Toolchain = classic ifort + MKL + an HDF5 whose Fortran modules were built by the same ifort.** `srcScat/` compiles
   through `h5fc`; gfortran `.mod` files from conda do not load in ifort. Use HDF5 1.10, because the fork predates the
   1.12 API. *Free by default:* XCHEM is LGPL-2.1, but classic ifort is gone from oneAPI 2025. Use a site licence or an
   older free oneAPI (≤ 2024.2). The Makefiles' gfortran branches are untested. [validated 20 Dec 2026, install]
3. **The install gate is the bundled tutorials, compared with their shipped `Results/` by
   [scripts/xchem_gate.py](scripts/xchem_gate.py).** It checks box eigenvalues, eigenphases mod π, ion thresholds, and
   dipole amplitudes up to one global sign. No project run before `GATE: PASS`. [validated 20–21 Dec 2026, see
   [install_and_test.md](references/install_and_test.md)]
4. **Slurm only through auqjob.** pyxchem's `defer=T` + `--submit` calls raw `sbatch` with `--dependency=afterany`
   chains. Those jobs are untagged and invisible to the guard, and a failed job still starts its dependants [code fact,
   upstream `pyxchem/submission_tools.py`]. Run small cases non-deferred inside one auqjob stage. For large ones use
   `--submit <module> --only_inputs`: it writes the job scripts and an upstream-format `tosend.sh` (with `wait`
   barriers) and submits nothing. Then submit those scripts as auqjob stages. [pending]
5. **One `&scatteringstates` block per window between consecutive ion thresholds.** emin–emax must not straddle a
   threshold, where channels open [manual]. Read the thresholds from `scat*.info` before choosing the windows.
6. **Signs and phases are arbitrary.** Compare amplitudes up to a global sign, eigenphases mod π, and eigenchannel
   vectors up to a sign per column [code fact]. Observables (cross sections, β, MFPAD shapes) are sign-free.
7. **Converge one parameter at a time:** rmax (a few photoelectron wavelengths beyond rmin), B-spline density (about 2
   nodes per a.u. at low kinetic energy, more at higher [manual]), `lMonocentric`/`kMonocentric`, channel l_max,
   parent-ion count, the CAP onset and strength for widths; then length vs velocity gauge. A resonance that moves with
   rmax or the CAP is not physical. [manual + general guidance]

## Standard procedure
1. **Observable spec** ([qc-workflow](../qc-workflow/SKILL.md)): target state, ion states and thresholds, channels (l, m
   per ion symmetry), photon-energy windows, gauge, frame (lab, β, MFPAD), the measured reference.
2. **Parent-ion orbitals:** SA-CASSCF/RASSCF over the ion states you need, written as INPORB (`orbitalFile`), plus a
   Gateway-format basis + geometry file (`gatewayFile`); D2h subgroups only. Gate: ion energies (IPs) against
   measurement; the active space holds every ion state the channels need.
3. **Smoke run** from the closest tutorial input (`tutorials/hydrogen_*`), small settings (`lMonocentric 0`, few nodes,
   one channel), inside an auqjob stage. Gate: every module ends; `scat*.info` thresholds equal the CASSCF ion
   energies; the lowest box state is near the neutral CASSCF energy.
4. **Convergence** (rule 7) on the observable itself, with `xchem_gate.py summary` per run. Gate: positions, widths and
   cross-section shapes stable.
5. **Production** windows and gauges; `&dta` (bc), `&beta`, `&mfpad`; `&preptdse` or `&dta trans=cc` for time-dependent models.
6. **Compare and deliver:** measured or published cross sections (qc-workflow comparison rules), the gauge spread as
   model uncertainty, the files with their conventions ([workflow_and_inputs.md](references/workflow_and_inputs.md)).

## Pitfalls [all validated 20–21 Dec 2026, install; details and fixes in [install_and_test.md](references/install_and_test.md)]
- **A silent `/rc=-1` right after a module's banner is a memory kill.** The 2018 OpenMolcas allocates all of
  `MOLCAS_MEM` at start. In a 2 GB job, `MOLCAS_MEM=1000` was SIGKILLed (exit 137) with no message. Keep
  `&env molcas_mem` well below the job's memory.
- **Never build the fork's CMake `pymolcas` target.** Its upstream `install_pymolcas.sh` copies the 2018 driver into
  `~/bin` or the first writable `PATH` directory, where it shadows the production OpenMolcas driver. Generate the driver
  with the upstream `Tools/pymolcas/export.py` into the fork's build directory.
- **pyparsing 2.4.7, not 3.x:** the 2018 pymolcas fails under 3.x with `TypeError: pyparsing_unicode() takes no
  arguments`; pyxchem 2.0.0 runs with 2.4.7. pymolcas also needs `six` and `future`; pyxchem needs `numpy`, `h5py`, and
  `matplotlib` for `&plot`.
- **The fork needs icc/icpc for C/C++:** with gcc, the 2018 CMake passes ifort's `-qopenmp` to the C link of
  `parnell.exe`.
- **Intel compiler licence:** `ifort: error #10052` means `INTEL_LICENSE_FILE` is unset
  (Intel's upstream `compilervars.sh` does not set it). `WARNING: 'gcc' was not found` on compute nodes is harmless at run time.
- **AVX-512 instructions in the binaries are fine on AMD EPYC (milano):** they sit only in Intel's runtime-dispatched
  memcpy/memset/libm variants. A plain grep for `zmm` gives a false alarm.
- **The 2.0.0 output names differ from the 2020 tutorial results** (`scat1.*` vs `scat_box.*`; `&dta` appends `_1`),
  and those results predate `&mfpad`/`&beta`. The gate maps the names. The tiny case's z dipoles are zero by symmetry (~1e-15): they test bookkeeping, not
  physics. `hydrogen_small` has non-zero dipoles, and two references (README vs tarball) that differ at 1e-5 Eh.

## Scripts [tested 20–21 Dec 2026]
- [scripts/xchem_gate.py](scripts/xchem_gate.py) `compare RUN REF | summary RUN | selftest`: the install and regression
  gate (rule 3) and a one-screen summary of a run (thresholds, lowest box states, energies, largest amplitudes).

## References in this skill
- [references/install_and_test.md](references/install_and_test.md): sources and versions, the build recipe (HDF5,
  fork, XCHEM, Python env), the runtime environment, the tutorial gate and its numbers, costs.
- [references/workflow_and_inputs.md](references/workflow_and_inputs.md): the pyxchem module chain, the inputs and key
  parameters per module, output files and their columns, the conventions.
- [references/scripts_xchem.md](references/scripts_xchem.md): the gate tool, its validation record and the file formats
  it relies on.

## Related skills
- [openmolcas](../openmolcas/SKILL.md): parent-ion SA-CASSCF orbitals, active spaces, HEXS.
- [ukrmolplus](../ukrmolplus/SKILL.md): R-matrix cross-check, larger molecules, high-energy photoelectrons, TDSE export.
- [qc-workflow](../qc-workflow/SKILL.md): observable spec, benchmarks, comparison with measurement.
- [hpc-s3df](../hpc-s3df/SKILL.md): auqjob stages, software root and registry.
