---
name: epolyscat
description: ePolyScat (Lucchese, Gianturco and co-workers; restricted code, optional in AUQChem) for single-channel molecular photoionization and electron scattering with the Schwinger variational method in a single-centre expansion - static-exchange and SECP (correlation-polarization) potentials, orbital-resolved cross sections and asymmetry parameters (σ, β; length, mixed and velocity forms), complex dipole matrix elements (DumpIdy) for MFPADs, photoionization (Wigner) delays and streaking models, elastic scattering, shape-resonance searches. Covers rebuilding E3.x on a current toolchain (gfortran ≥ 10 + OpenMPI 4 + OpenBLAS; two source bugs that crash or fail to compile, as patches), the 32-test suite as build gate, a Slurm wrapper instead of the PBS/LSF ones, the input model (data records + commands: Convert, GetBlms, ExpOrb, GenFormPhIon, DipoleOp, GetPot, PhIon, GetCro, DumpIdy, Scat, ResSearch), orbital files (Molpro Molden layout or Gaussian output; the Molden layout of PySCF/OpenMolcas is refused by the generator because E3.2 reads no orbitals from it), one input per ionized orbital and every dipole-allowed symmetry pair, LMax/LMaxI/EMax convergence, the completion gate (Finalize, no unconverged iterations, no MPI abort) and gate B (σ and β rebuilt from the dumped matrix elements). Bundled, self-tested tools - eps_parse.py (status, parse to HDF5/JSON, gate B) and eps_inputs.py (orbital file + spec → inputs + manifest; 256-character line limit enforced). Use it for ePolyScat inputs, outputs, failures, builds, DumpIdy matrix elements, or an ePolyScat vs UKRmol+ comparison. Not for channel coupling, correlated or core-relaxed ions beyond one SCF, or photoelectrons of hundreds of eV (ukrmolplus).
---
# ePolyScat: single-channel photoionization and electron scattering

ePolyScat solves the one-electron scattering problem in a fixed molecular potential (static exchange, optionally with a
model correlation-polarization term, SECP) by the Schwinger variational method with a single-centre partial-wave
expansion. In AUQChem it is an **optional, restricted code** (licence from its authors; never in the tree): every step
it serves also has a free route ([ukrmolplus](../ukrmolplus/SKILL.md), or Dyson orbitals + Coulomb waves).
Please cite F. A. Gianturco, R. R. Lucchese and N. Sanna, J. Chem. Phys. 100, 6464 (1994) and A. P. P. Natalense and
R. R. Lucchese, J. Chem. Phys. 111, 5344 (1999) (erratum 112, 501 (2000)) for results obtained with it (the program's
own request; qc-workflow literature I22, I23).

**Status tags:** [validated <date, case>] = held in a real run; [literature: E3.2 source, <file>] = read in
the program's own source and documentation; [general guidance]; [pending] = planned check not yet run.

Status (21 Dec 2026): E3.2 rebuilt with gcc 12.2 + OpenMPI 4.1.7 + OpenBLAS 0.3.28 after two source fixes; the
32-test suite reproduces the reference σ, β and integrals except the ill-defined mixed-form β of a plane-wave run
(test08) and the resonance search (test30, not validated) (setup_and_build.md §6); gate B passed on real outputs
(eps_parse.py). Orbitals from PySCF/OpenMolcas Molden files: not yet working (rule 4).

## When to use / when not
- **Use:** orbital-resolved valence (or core, with a frozen/relaxed SCF) photoionization σ and β over an energy scan;
  complex partial-wave dipoles (DumpIdy) for MFPADs, photoionization delays or streaking/RABBITT models; shape
  resonances (ResSearch); elastic electron scattering (Scat, TotalCrossSection, EDCS); an independent cross-check of
  UKRmol+ dipoles (the ukrmolplus benchmarks already use ePolyScat references).
- **Not here:** channel coupling, correlated ion states, interchannel (autoionization) resonances → ukrmolplus;
  photoelectrons of hundreds of eV → ukrmolplus `dyson_coulomb_high_energy.md`; the bound-state SCF itself →
  [pyscf](../pyscf/SKILL.md) or [openmolcas](../openmolcas/SKILL.md); Slurm mechanics → [hpc-s3df](../hpc-s3df/SKILL.md).

## Golden rules
1. **Fix the observable first** (orbital/channel, IPot, frame, gauge form, normalisation, phase convention of the
   dipoles), as in ukrmolplus rule 1. Distinguishable final ion states add as probabilities, never amplitudes.
2. **Build from source on today's toolchain; never run an old binary.** A 2016 build no longer loads (libgfortran 3,
   OpenMPI 1.x gone). The customised E3.2 tree rebuilt here needs two patches with gfortran 12 + OpenMPI 4 (a stock E3.2
   tree was not tried): `MPI_SEND` called with a stray `status`
   argument (compile error under `USE MPI` interface checks), and pointers tested with `ASSOCIATED()` before any
   assignment (SIGSEGV in `free()` right after `GetPGroup`, every rank). [validated 2026-12-21, rebuild + debug build]
   → [setup_and_build.md](references/setup_and_build.md)
3. **Gate A = the shipped test suite** (`make testall`) on a compute node, compared value by value with
   `tests/*.ostnd`. `CompDiff`'s silence is not a pass (it said nothing about test08's β or test30's poles): use
   your own numeric comparison and read every difference. The make shell must be bash: with the shipped
   `SHELL = /bin/csh` the testall loop fails at once ("for: Command not found"). [validated 2026-12-21, E3.2 rebuild]
4. **Orbitals:** E3.2's Molden readers take Molpro's layout with fixed Fortran formats: `'molden'` reads `Ene=`,
   `Spin=`, `Occup=` with no `Sym=` line, `'molden2012'` a numeric `Sym=` (`1.1`). PySCF and OpenMolcas write a
   symmetry label first, so `Convert ... 'molden'` finds no orbitals. [literature: E3.2 source, MoldenCnv*.f90] Until a converter
   is tested, use Molpro's Molden or Gaussian output (`'g03'`, commercial). Gate: the orbital energies, occupations and
   point group ePolyScat echoes equal the source program's. [pending: a free-code route]
5. **One input per ionized orbital group, every dipole-allowed (ScatSym, ScatContSym) pair, one combined GetCro.**
   `OrbOcc` = `OrbOccInit` minus one electron in the hole group. A missing symmetry pair silently lowers σ and changes β;
   β of the combined GetCro is **not** the σ-weighted mean of the per-symmetry β (interference).
   [literature: E3.2 source, CrossSection.f90 sums the dipoles coherently] → `eps_inputs.py`
6. **Converge one parameter at a time:** LMax (wave functions), LMaxI (angular grids), EMax (grid), ScatEng density;
   report σ and β changes. Low-symmetry (C1) systems are expensive: cost grows steeply with LMax. [general guidance]
7. **"Done" = Finalize reached, no "Iterations did not converge", no ABSTOP or MPI abort, every symmetry block present.**
   Scheduler state is not completion: MPI aborts, runs ending after `SolveHomo` at the time or memory limit and
   non-converged iterations all leave an output. [general guidance] → `eps_parse.py status` (completion), then
   `eps_parse.py parse` lists the symmetry blocks of each GetCro to check against the plan
8. **Gate B before physics:** rebuild σ and β (L, M, V) from the DumpIdy matrix elements and match ePolyScat's own
   GetCro values; only then use the dipoles (MFPADs, phases, delays). [validated 2026-12-21, tests 12 (N₂),
   15 (CH₄, triply degenerate target) and 31 (atom, 4 energies) with DumpIdy added: 105/105 rows (σ and β each), including
   coherent sums over symmetry blocks and target components]
9. **Inputs are copied, never shell-expanded.** The shipped PBS wrapper and older site wrappers `eval` the input through
   a here-document (any `$`, backquote or `$(...)` in a comment runs); the AUQChem wrapper expands only `$pe`. Jobs go
   through `auqjob` (hpc-s3df), not a wrapper that calls `bsub`/`sbatch` itself.
10. **Phases:** DumpIdy elements carry the √Mb scale and the Coulomb phase **for Z = 1** (RawPhse), while GetCro uses
    the target charge: for a target charge ≠ 1 (ionizing a cation) the dumped phases are wrong and gate B warns.
    [literature: E3.2 source, ModuleSubs.f90 RawPhse] Compare phases with other codes only after establishing the mapping on a small benchmark (ukrmolplus
    conventions §3).

## Standard procedure (gates in bold)
1. Recon: compilers, MPI, BLAS/LAPACK, node CPU types (no AVX-512 for mixed clusters; hpc-s3df / site skill).
2. Build in a versioned folder with the patches; **gate A** (test suite) on a compute node.
3. Geometry + closed-shell SCF → an orbital file ePolyScat E3.2 reads (rule 4). `eps_inputs.py orbitals` lists the
   occupied groups.
4. Spec → inputs (`eps_inputs.py make`): orbitals, IPot (Koopmans or measured), FegeEng, LMax/LMaxI/EMax, ScatEng,
   symmetry pairs. **Gate:** the generator's occupation, IPot, symmetry and EMax checks.
5. Smoke run (one orbital, one energy, low LMax): **gate:** echoed orbitals/point group as expected; status DONE;
   wall time and memory per rank recorded → wall-time budget.
6. Production through auqjob (one task per orbital; split energies for long runs).
7. `eps_parse.py status` (**completion gate**) → `parse --h5` → `check` (**gate B**).
8. Convergence (LMax, LMaxI, EMax) and, where it matters, the UKRmol+ cross-check (**gate C**: features stable).

## Pitfalls
- Old wrappers hard-code `$TMPDIR` inside the program tree and expect PBS (`$PBS_NODEFILE`) or LSF; replace them.
- `make testall` runs `bin/ePolyScat` (the wrapper) of the tree it is called in, and the wrapper sets `pe` to that
  tree, so the test inputs' `'$pe/tests/...'` resolve there.
- Makefile of the distributed E3.2 tree may hard-code `export MACH=<name>`: pass `MACH=` on the make command line.
- ePolyScat groups orbitals by symmetry type after rotating them (RotOrb), not by consecutive energy as
  `eps_inputs.py orbitals` does: check its group table against ePolyScat's echo before trusting `OrbOcc`. [literature:
  E3.2 source, RotOrb.f90; pending: first run]
- **Input lines longer than 256 characters are cut off silently** (`InpLineL = 256`): a long `GetCro` file list
  loses symmetry pairs, a long `ScatEng` loses energies. A record or command continues on the following lines that
  start with a non-letter (a number or `'`). `eps_inputs.py` wraps `ScatEng` and writes one `GetCro` file per line;
  `eps_parse.py status` flags echoed lines near 256 characters (FAILED-INPUT), and gate B fails on GetCro values it
  cannot rebuild. [literature: E3.2 source, ePolyScat.f90 + GetRecords; pending: wrapped lines in a real run]
- Paths in inputs must be absolute: the wrapper runs in a temporary folder and deletes it (`eps_inputs.py` writes
  absolute `.idy` paths and refuses a relative orbital file).
- **Mixed-form β can be ±Infinity** (or an arbitrary finite number on another compiler) when the mixed A0 =
  Re Σ D_L D_V* is ≤ 0, as in plane-wave (`PhIonPlaneWv`) runs: EVCRO2 divides by `MAX(A0, TINY)`. Use the length and
  velocity forms there. [validated 2026-12-21, test08; literature: E3.2 source, CrossSection.f90]
- **ResSearch pole lists are not reproducible across builds:** test30 found 15 of the 16 reference poles to ~1e-7,
  missed one and found two others. Treat resonance positions from one search as candidates; confirm each by a σ scan
  across it. [validated 2026-12-21, test30]
- Under `-fcheck=all` the code also trips on zero-size or unallocated array sections in `ScatStabA.f90` and an
  out-of-bounds read of an empty array in `Resonance.f90` (resonance search). Not seen to matter in optimised builds
  so far; re-check if a resonance test disagrees. [validated 2026-12-21, debug build]

## Scripts [tested 21 Dec 2026: self-tests; gate B on real E3.2 outputs]
Details: [references/scripts_epolyscat.md](references/scripts_epolyscat.md).
- [scripts/eps_parse.py](scripts/eps_parse.py) `status | parse | check | selftest`: completion gate; DumpIdy and
  GetCro to HDF5/JSON; gate B (σ, β rebuilt with ePolyScat's own EVCRO2 formula, coherent over symmetry blocks).
- [scripts/eps_inputs.py](scripts/eps_inputs.py) `orbitals | make | selftest`: Molden + JSON spec → one input per
  orbital (all symmetry pairs, combined GetCro, DumpIdy) + `manifest.json`.
- [scripts/build_epolyscat.sh](scripts/build_epolyscat.sh) `build | selftest`: archive → versioned tree, patches,
  machine file (bash, gfortran ≥ 10 flags, rpath BLAS), Slurm-safe wrapper (only `$pe` expanded), make, testall.
- Not shipped: ePolyScat itself; the patches live under `patches/epolyscat/` only if the maintainer accepts them
  (licence of the upstream source, [setup_and_build.md](references/setup_and_build.md) §4).

## References in this skill
- [references/setup_and_build.md](references/setup_and_build.md): sources, machine file, patches, Slurm wrapper, gate A.
- [references/input_reference.md](references/input_reference.md): records and commands, the photoionization,
  scattering and resonance chains, defaults with reasons.
- [references/conventions_and_outputs.md](references/conventions_and_outputs.md): DumpIdy layout, units, Coulomb phase,
  σ and β formulas, GetCro output, mapping to UKRmol+.
- [references/validation_and_pitfalls.md](references/validation_and_pitfalls.md): completion classes, gate B,
  completion and convergence gates, silent errors, benchmarks.
- [references/scripts_epolyscat.md](references/scripts_epolyscat.md): the tools.

## Related skills
- [ukrmolplus](../ukrmolplus/SKILL.md): the free photoionization route; its benchmarks against ePolyScat and the phase
  mapping (conventions §3).
- [pyscf](../pyscf/SKILL.md) / [openmolcas](../openmolcas/SKILL.md): SCF; their Molden files need conversion to a
  layout E3.2 reads (rule 4).
- [hpc-s3df](../hpc-s3df/SKILL.md): auqjob, status columns, wall-time budgets.
- [qc-workflow](../qc-workflow/SKILL.md): observable spec, gates, reporting; [hostility-review](../hostility-review/SKILL.md)
  before a "validated" claim.
