---
name: xchem
description: XCHEM 2.0.0 (hybrid Gaussian–B-spline "GABS" close-coupling, LGPL-2.1) for correlated one-electron photoionization of small molecules, with its OpenMolcas fork (branch xchemqc), on S3DF. Covers what it computes (box eigenstates, multichannel scattering states and eigenphases, total and ion-resolved cross sections, length/velocity gauge, beta, MFPADs, autoionizing (Feshbach) resonances via complex absorbing potentials or partial widths, bound–continuum and continuum–continuum dipoles and TDSE matrices for attosecond models), when to prefer it over UKRmol+, the ifort + MKL + HDF5 (ifort modules) build of XCHEM and the 2018-based fork, the pyxchem module chain (&basis &integrals &orbitals &rdm &qci &bsplines &ccm &boxstates &scatteringstates &dta &mfpad &beta &preptdse &plot), running it inside an auqjob stage (never pyxchem's raw sbatch submission), the install gate on the bundled H2 tutorials (xchem_gate.py) and the convergence checks (box radius, B-spline density, monocentric l/k, channels, gauge, threshold windows). Use for: XCHEM, GABS, B-spline continuum, close coupling with CASSCF parent ions, autoionization, Fano profiles, resonance widths, eigenphases, photoionization delays near resonances, box states or continuum–continuum dipoles for a TDSE (RABBITT, streaking, pump–probe). Not for bound-state spectra (openmolcas), photoelectrons of hundreds of eV or large molecules (ukrmolplus), Slurm basics (hpc-s3df).
---
# XCHEM: correlated photoionization with a hybrid Gaussian–B-spline continuum

XCHEM (Universidad Autónoma de Madrid; method paper: literature I15) builds the molecular continuum by close coupling: parent-ion states from CASSCF/
RASSCF CI (OpenMolcas), each augmented with one electron in the active orbitals, in monocentric Gaussians at the centre of
mass, or in B-splines that start at r = rmin, where the polycentric Gaussians have vanished, and run to rmax (tens to
hundreds of a.u.). B-splines and polycentric Gaussians do not overlap, so the integrals stay quantum-chemistry
integrals plus one-centre ones. That gives correlated ion states, interchannel coupling and autoionizing resonances
with correct Coulomb asymptotics in a large box. Theory and validation: [literature I14–I21](../qc-workflow/references/literature.md).
Installed and gated on two of the three bundled H₂ tutorials (Dec 2026). First molecule: water, photoionization into the
X, A and B ion states with three windows and both gauges, `&basis` through `&dta` and `&plot` (Dec 2026,
[workflow_and_inputs.md](references/workflow_and_inputs.md) §5); not yet a benchmark. `&mfpad` and `&beta` ran only
on `hydrogen_tiny`; `&preptdse` has not been run.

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
   OpenMolcas. [validated 20 Dec 2026, install] **Run the fork with the EXPCSF patch**
   ([OM-005](../../reported-bugs/openmolcas/OM-005-expcsf-unset-lex.md),
   [patches/openmolcas](../../patches/openmolcas/README.md)). Without it, `&rdm` can stop with "Transformation from
   CSF … is not unitary" once the CI has open-shell CSFs, as water's did. The H₂ tutorial gates passed without it, so they
   cannot show the patch is missing. [validated 21 Dec 2026, water]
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
   **`&dta` projects window 1 only, whatever its `scatLabel`** ([XC-001](../../reported-bugs/xchem/XC-001-dta-scatlabel-ignored.md)).
   Compute the amplitudes of every window with one direct `ComputeProjections -scatlabellist 1:2:…` call per gauge and
   axis ([workflow_and_inputs.md](references/workflow_and_inputs.md) §2). [validated 21 Dec 2026, water]
6. **Signs and phases are arbitrary.** Compare amplitudes up to a global sign, eigenphases mod π, and eigenchannel
   vectors up to a sign per column [code fact]. Observables (cross sections, β, MFPAD shapes) are sign-free.
7. **Converge one parameter at a time:** rmax (a few photoelectron wavelengths beyond rmin), B-spline density (about 2
   nodes per a.u. at low kinetic energy, more at higher [manual]), `lMonocentric`/`kMonocentric`, channel l_max,
   parent-ion count, the CAP onset and strength for widths; then length vs velocity gauge. A resonance that moves with
   rmax or the CAP is not physical. [manual + general guidance]
8. **`cm = spec` only** (pyxchem's default). `&dta` with `cm = hsle` stops with "insufficient virtual memory" in 2.0.0
   ([XC-002](../../reported-bugs/xchem/XC-002-hsle-dta-unformatted-read.md)); `invm` takes the same path and was not
   run. The `spec` amplitudes are energy-normalized:
   - [scripts/xchem_xs.py](scripts/xchem_xs.py) turns them into absolute cross sections;
   - `xchem_xs.py boxcheck` compares them with the box states. On a fine energy grid (80 energies per window) the
     sums over axes agree to 1–6 % on water in both gauges. On `hydrogen_small` (one channel, 20 energies) they agree
     to 5 %. With 20 energies the water model gives 0.46 ([workflow_and_inputs.md](references/workflow_and_inputs.md) §4).
   [validated 21 Dec 2026, hydrogen_small + water]

## Standard procedure
1. **Observable spec** ([qc-workflow](../qc-workflow/SKILL.md)): target state, ion states and thresholds, channels (l, m
   per ion symmetry), photon-energy windows, gauge, frame (lab, β, MFPAD), the measured reference.
2. **Orbitals:** CASSCF/RASSCF orbitals for both the parent ions and the source state, written as INPORB
   (`orbitalFile`), plus a Gateway-format basis + geometry file (`gatewayFile`); D2h subgroups only. Candidates:
   neutral orbitals and state-averaged ion orbitals.
   - **Pre-screen:** ion CI minus the neutral CASSCF, against the measured IPs. For water the neutral orbitals were
     closer on all three ions (see the pitfalls).
   - **Decision:** the step-3 gate, one smoke run per candidate set (water: about 3.6 core-h at `l ≤ 1`).
   - The active space holds every ion state the channels need.
3. **Smoke run** from the closest tutorial input (`tutorials/hydrogen_*`), small settings (`lMonocentric 0` or 1,
   few nodes, one window), inside an auqjob stage. Gates:
   - every module ends;
   - `scat*.info` thresholds equal the ion CI energies;
   - the lowest box state lies at or below the source-state energy: the neutral CI on the given orbitals, which is the
     neutral CASSCF only for neutral orbitals (variational in a larger space).
   - **the IP gate that counts:** threshold minus the lowest box state (the photon-energy origin) against the measured
     IPs.
4. **Convergence** (rule 7) on the observable itself, with `xchem_gate.py summary` per run. Gate: positions, widths and
   cross-section shapes stable.
5. **Production** windows and gauges; `&dta` (default `trans = cb`) with the window workaround (rule 5), `&beta`, `&mfpad`;
   `&preptdse` or `&dta trans=cc` for time-dependent models.
6. **Compare and deliver:** cross sections from `xchem_xs.py`; measured or published cross sections (qc-workflow
   comparison rules, with the metric fixed before looking); the gauge spread as model uncertainty; the files with
   their conventions ([workflow_and_inputs.md](references/workflow_and_inputs.md)).

## Pitfalls [validated 20–21 Dec 2026; the install ones with details and fixes in [install_and_test.md](references/install_and_test.md), the run ones tagged]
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

- **A too-small channel set can zero a whole polarization.** Water with channel and monocentric `l ≤ 1` (6 exponents)
  had identically zero y amplitudes, and a median X-channel cross section of 0.60 Mb. With `l ≤ 2` (8 exponents)
  the median rose to 6.6 Mb, the measured order. Check every axis is non-zero before reading an orientation average.
  [validated 21 Dec 2026, water]
- **The photon-energy thresholds are not the CASSCF IPs.** They are the ion CI energies minus the lowest box state.
  That state is variational in the whole close-coupling space, so it lies below the source state. For water on
  neutral orbitals it lies below the neutral CASSCF by 0.50 eV (CAS(8,6)/cc-pVDZ, `l ≤ 1`), 0.63 eV (the same at
  `l ≤ 2`) and 0.16 eV (CAS(8,8)/cc-pVTZ, `l ≤ 2`). Every threshold moves up by that amount, and the amount depends
  on the orbitals, the basis and the continuum.
  - CAS(8,6)/cc-pVDZ: CI-minus-CASSCF IPs off by −0.87, +0.55, +0.25 eV (X, A, B), photon-energy IPs by −0.24,
    +1.17, +0.88 eV. CAS(8,8)/cc-pVTZ: −0.09, +0.04, +0.52 eV, and A then agreed with measurement in the length gauge
    ([workflow_and_inputs.md](references/workflow_and_inputs.md) §5).
  - Gate the IPs as threshold minus the lowest box state (procedure step 3), not from the orbital step alone.
  [validated 21 Dec 2026, water]
- **State-averaged cation orbitals can be worse than neutral ones.** For water, SA-3 CASSCF(7,6) cation orbitals (C1)
  were compared at the orbital step only; no XCHEM run used them.
  - Their ion CI minus the neutral CASSCF is off by −1.67, −1.21 and −0.52 eV (X, A, B). Neutral orbitals give −0.87,
    +0.55 and +0.25 eV, closer on all three ions.
  - The neutral CI on the SA-3 orbitals, which would be XCHEM's source state, lies 1.11 eV above the neutral CASSCF.
  [validated 21 Dec 2026, water, orbital step]

## Scripts [tested 20–21 Dec 2026]
- [scripts/xchem_gate.py](scripts/xchem_gate.py) `compare RUN REF | summary RUN | selftest`: the install and regression
  gate (rule 3) and a one-screen summary of a run (thresholds, lowest box states, energies, largest amplitudes).
- [scripts/xchem_xs.py](scripts/xchem_xs.py) `RUN [--gauge Len|Vel] [--boxi 1] [--merged LABEL] [--csv OUT] | boxcheck RUN
  ... | selftest`: partial cross sections per ion (Mb) from the amplitudes of every window, orientation-averaged over
  x, y and z; `boxcheck` compares them with the box-state estimate, per window and axis (rule 8).

## References in this skill
- [references/install_and_test.md](references/install_and_test.md): sources and versions, the build recipe (HDF5,
  fork, XCHEM, Python env), the runtime environment, the tutorial gate and its numbers, costs.
- [references/workflow_and_inputs.md](references/workflow_and_inputs.md): the pyxchem module chain, the inputs and key
  parameters per module, several windows, output files and their columns, the conventions and cross sections, and the
  water runs (settings, costs, what they showed).
- [references/scripts_xchem.md](references/scripts_xchem.md): the gate and cross-section tools, their validation records
  and the file formats they rely on.
- Bugs found: [reported-bugs/xchem](../../reported-bugs/xchem/README.md) (XC-001, XC-002) and
  [OM-005](../../reported-bugs/openmolcas/OM-005-expcsf-unset-lex.md) in the fork.

## Related skills
- [openmolcas](../openmolcas/SKILL.md): CASSCF orbitals (neutral or state-averaged ion), active spaces, HEXS.
- [ukrmolplus](../ukrmolplus/SKILL.md): R-matrix cross-check, larger molecules, high-energy photoelectrons, TDSE export.
- [qc-workflow](../qc-workflow/SKILL.md): observable spec, benchmarks, comparison with measurement.
- [hpc-s3df](../hpc-s3df/SKILL.md): auqjob stages, software root and registry.
