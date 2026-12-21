---
name: ukrmolplus
description: UKRmol+ R-matrix photoionization on S3DF (UKRmol-in 3.3.0, UKRmol-out 3.3.0.1, GBTOlib 4.0.0): conda gfortran + MKL ILP64 + OpenMPI build, static-exchange core-hole models with target-virtual L2 terms, Coulomb-fitted GTO continua and the R-matrix radius, the scatci_integrals > CONGEN/SCATCI > DENPROP/CDENPROP > SWINTERF/RSOLVE > DIPELM chain, complex partial-wave and molecular-frame dipoles with their phase, sign and normalisation conventions, a velocity-gauge extension, localized core holes, orientation averaging, export to TDSE/SFA codes (including what to do about continuum-continuum dipoles in a dressing IR field: MULTIDIP, RMT), and convergence/benchmark gates. Also when not to use it: photoelectrons of hundreds of eV (core XPS of core-excited states), where a validated Dyson-orbital + partial-Coulomb-wave model replaces it, including the two-centre (Cohen-Fano) interference that decides whether a core-hole coherence is visible in TR-XPS. Bundled tools: the ukrphase library (pw-dipole readers, Coulomb phase, MF amplitudes, alias-free OA phase, localized holes), a resumable stage driver (run_core_se.py), the lindep and DIPELM (gate B) checks, post-processing to HDF5, and Dyson + Coulomb-wave dipoles. Use for: photoionization dipoles or phases, continuum or scattering states, R-matrix, MFPAD, beta, photoionization (Wigner) delays, ePolyScat comparison, dipoles for a TDSE, UKRmol, Dyson orbital, Coulomb wave, XPS dipoles. Not for bound-state spectra (openmolcas, pyscf) or Slurm basics (hpc-s3df).
---
# UKRmol+: R-matrix photoionization dipoles on S3DF

UKRmol+ computes molecular continuum (scattering) states with the R-matrix method: an inner region solved by CI in Gaussian (or B-spline) orbitals, matched at radius a to Coulomb functions outside. Here it was used for **complex one-photon photoionization dipoles** ⟨Ψ⁻_k|O|Φ₀⟩ of a core (C 1s) hole, resolved in final ion state, partial wave, polarisation and energy, then summed into molecular-frame dipoles for any photoelectron momentum k. Validated on one production system (a saturated hydrocarbon, C 1s, several equivalent carbons) plus N₂ and CH₄ benchmarks against ePolyScat (Nov 2026).

Tags: **[validated <date>, <file>]** = held in a real run of the original project (`scripts/...` = the bundled code; other paths are that project's evidence files, not shipped); **[literature]** = published; **[general guidance]** = judgement, not tested here.

Acronyms: SE = static exchange; L² = square-integrable configurations (hole × target virtual); MF = molecular frame; KE = photoelectron kinetic energy; OA = orientation-averaged; pw = partial wave.

## When to use / when not
- **Use:** photoionization cross sections, β, MFPADs, complex dipoles and their phases/delays; continuum states for a TDSE or SFA-type code; core- or valence-hole channels with channel coupling; electron scattering on the same inner region; RMT preparation.
- **Not UKRmol+, but covered here:** photoelectrons of hundreds of eV, e.g. TR-XPS of core-excited states. The GTO continua do not reach them; use a Dyson orbital with partial Coulomb waves ([dyson_coulomb_high_energy.md](references/dyson_coulomb_high_energy.md)). [validated 18 Nov 2026]
- **Not here:** bound core-excited/valence spectra and SOC → [openmolcas](../openmolcas/SKILL.md); quick SCF, Molden, grids → [pyscf](../pyscf/SKILL.md); Slurm accounts, storage, launch/status scripts → [hpc-s3df](../hpc-s3df/SKILL.md); K-edge absorption along trajectories → [xray-spectroscopy](../xray-spectroscopy/SKILL.md).

## Golden rules
1. **Fix the observable before any run:** charge/multiplicity, initial state, ion channel(s) and thresholds, frame, polarisation, gauge, partial-wave vs directional amplitude, normalisation. Distinguishable final states and random orientations are added as **probabilities, never amplitudes**. [validated 2026-11-12, audit note]
2. **Portable build:** conda-forge gfortran + `-fdefault-integer-8` + MKL ILP64 + OpenMPI, with `sysroot_linux-64=2.28` so binaries need ≤ GLIBC_2.27 (RHEL8 interactive/login nodes 2.28, milano 2.34). Gate on the bundled photoionization tests run on a compute node. [validated 2026-11-10, build logs + a compute-node verification job (project files, not shipped)]
3. **Target orbitals must fit inside the sphere and stay linearly independent of the continuum:** compact target basis (e.g. cc-pVDZ; any basis that passes the containment and lin-dep gates), virtual leakage outside r = a below ~1e-5, and a hard stop if any N+1 eigenvalue falls below E_HF. Large or diffuse target bases (cc-pVQZ, aug-cc-pVQZ) with all virtuals kept collapsed variationally. [validated 2026-11-10, `scripts/run_core_se.py`, N₂ benchmark]
4. **Core holes need hole × target-virtual L² configurations**; pure SE with a one-centre GTO continuum badly misses the CH₄ C 1s benchmark. [validated 2026-11-10, CH₄ vs ePolyScat test34]
5. **Continuum = Coulomb-fitted (q = 1) GTO set made for the chosen radius** (UKRmol-scripts `swmol3.continuum.q1.r<a>.L<l>`). To change a, refit with the NUMCBAS/GTOBAS recipe; never reuse a set at another radius. [validated 2026-11-11, `work/continuum_basis/README.md`]
6. **Read dipoles from UNFORMATTED RSOLVE pw files** (8-byte integers; components ordered **y, z, x**; real-harmonic m; ket without Coulomb phase). Reproduce DIPELM's σ and MF amplitudes to machine precision before doing physics. [validated 2026-11-10, `scripts/ukrphase/parsers.py`; conventions in [scripts_ukrmolplus.md](references/scripts_ukrmolplus.md) §4]
7. **Every CI sign is arbitrary.** Fix each final state by a physical convention (Dyson orbital = +√2 × hole orbital) and recover relative channel signs from the signed DENPROP ion–ion transition dipoles. [validated 2026-11-11, `scripts/ukrphase/localize.py`]
8. **Equivalent atoms:** compute the coupled delocalized-hole channels, then transform to holes localized on each atom (Löwdin projection on atomic 1s). [literature: Marante et al., PRA 102, 012815 (2020)] [validated 2026-11-10]
9. **Near threshold the Coulomb phase σ_l = arg Γ(l+1−i/k) jumps by > π per grid step** (2 meV grid below ~0.04 eV): never accumulate wrapped phase increments there; subtract the analytic Coulomb increment first. ħ dφ/dE with the Coulomb part is not a measured delay. [validated 2026-11-12, audit]
10. **UKRmol+ 3.3 is length-gauge only** (no ∇ anywhere in the sources); velocity gauge needs an extension ([velocity_gauge_extension.md](references/velocity_gauge_extension.md)). Report the gauge difference as model uncertainty. [validated 2026-11-11]

## Standard procedure
1. **Recon (read-only).** Compilers, MPI, MKL, Slurm account/partition, scratch, glibc of login vs compute nodes. Gate: environment written down; no computation on the login node.
2. **Sources + build.** Zenodo archives with SHA256; build in an isolated prefix ([setup_and_build_s3df.md](references/setup_and_build_s3df.md)). **Gate A:** `ctest -R "photoionization.*parallel"` passes on a compute node; a small own run gives the same dipoles (~1e-8) on the interactive and compute nodes.
3. **Geometry.** Strict XYZ parse, centre of mass at origin, symmetry axes on x/y/z (D2h subgroups only), exact symmetrisation; record SHA256 and max displacement. Gate: GBTOlib accepts the Molden symmetry.
4. **Target SCF** (PySCF RHF with symmetry → Molden fixed for GBTOlib). Gate: Koopmans ion energies from CONGEN/SCATCI equal E_HF − ε_hole to ~1e-8 Ha.
5. **Radius + continuum + virtual space.** Containment table (fraction of each orbital outside a), predicted continuum deletions and minimum overlap eigenvalue (`scripts/lindep_check.py`, needs PySCF). Gate: occupied ≪ 1e-6, virtuals < 1e-5 outside; no near-singular continuum.
6. **Integrals** (`scatci_integrals`; 2 MPI ranks × 16 threads, 128 GB on milano). Gate: target orbital counts per irrep equal the request; no stale `moints`.
7. **Targets, DENPROP, N+1 CONGEN/SCATCI, CDENPROP.** Gate: no N+1 eigenvalue below E_HF (tolerance 0.02 Ha in the initial-state irrep, 1e-3 Ha elsewhere).
8. **SWINTERF + RSOLVE** (energies relative to the lowest ion state; fine grid near threshold; `calcdip`, UNFORMATTED) and **DIPELM** as native cross-check ([workflow_photoionization_dipoles.md](references/workflow_photoionization_dipoles.md)).
9. **Post-process.** Complex pw dipoles → Coulomb phase → MF amplitudes, momentum normalisation, Dyson signs, localized holes. **Gate B:** σ vs DIPELM < 1e-3 relative, MF amplitude < 1e-8 relative; symmetry-partner holes are exact images.
10. **Convergence, one parameter at a time** (radius scan with refitted continua, l_max + 1, deletion threshold, virtual cut-off, other continuum family, energy step ×2) + gauge comparison + external benchmark. **Gate C:** physical features do not move; structures that do are pseudo-resonances ([validation_and_pitfalls.md](references/validation_and_pitfalls.md)).
11. **Deliver** a data package (HDF5 + loader + self-check script), the conventions, the trusted energy range and an uncertainty budget; export for TDSE/SFA users ([using_dipoles_in_tdse_sfa.md](references/using_dipoles_in_tdse_sfa.md)). **Gate E:** benchmark cost, then ask before production sweeps.

## Pitfalls
- `scatci_integrals` replicates AO/MO integral arrays on every MPI rank: 8 ranks (production) and 16 ranks (benchmarks) on one node were killed (rc 137, OOM); 2 ranks × 16 OpenMP threads worked. [validated 2026-11-10, run `timings.txt`, `log/bench-*.out`]
- A retry after a failed integrals run aborts if `moints` from the old attempt exists: delete `moints`, `fort.16`, `log_file.*` first. [validated 2026-11-10]
- gfortran writes "Note: ... IEEE_INVALID_FLAG" to unbuffered stderr at STOP; it can land inside an `EIGEN-ENERGIES` block and break parsers. Set `GFORTRAN_UNBUFFERED_PRECONNECTED=y`; parse robustly. The note is harmless. [validated 2026-11-11]
- "ERROR" appears in every UKRmol+ output (the "ERROR AND WARNING MESSAGE COUNTS" footer). Check the counts, MPI_ABORT and return codes instead. [validated 2026-11-10]
- Serial and parallel ctest stages share directories; interleaved runs gave spurious serial failures. Run ctest without `-j`, one mode at a time. [validated 2026-11-10, project ctest job (not shipped)]
- `target.properties` differences of exactly 2 (relative) against reference outputs are sign flips of arbitrary CI vectors, not errors. [validated 2026-11-10]
- RSOLVE `ieunit=2` (eV) converts with an approximate Rydberg constant (0.0735): keep your own energy bookkeeping in hartree. [validated, `rsolve_compak.f`]
- The 3.3.0.1 UKRmol-out tarball unpacks into `ukrmol-out-3.3.0/`; GBTOlib 4.0.0 is bundled inside UKRmol-in 3.3.0. [validated 2026-11-09]
- The library continuum file `swmol3.continuum.q0.r13.L6` declares more exponents in `jco` than it contains: read it with a parser that checks block lengths. [validated 2026-11-10, `scripts/ukrphase/inputs.py`]
- Inner-region SCATCI eigenvalues above threshold are box states that move with a; they are not continuum energies. E = I_p + k²/2 is exact for the scattering state. [validated 2026-11-12]
- Do not interpret narrow structures in the last few eV below the top of the energy window without l_max, virtual-space and radius tests. [validated 2026-11-11]

## Scripts [tested 23 Nov 2026: self-tests without UKRmol+ binaries; regressions vs the production tools]
Usage, environment (`UKRMOL_BIN`, `UKRMOL_MPIRUN`), `model.json`, conventions and the validation record: [references/scripts_ukrmolplus.md](references/scripts_ukrmolplus.md).
- [scripts/run_core_se.py](scripts/run_core_se.py) `RUN_DIR STAGE... [--bin DIR] [--dry-run] | selftest`: resumable stage driver for the core-hole SE + target-virtual L² model (Molden fix → integrals → targets → DENPROP → N+1 → CDENPROP → SWINTERF/RSOLVE → DIPELM); binaries from `--bin` or `UKRMOL_BIN`.
- [scripts/lindep_check.py](scripts/lindep_check.py) `RUN_DIR | selftest`: containment, predicted continuum deletions and conditioning from the Molden file before the integrals (step 5 gate; needs PySCF).
- [scripts/validate_against_dipelm.py](scripts/validate_against_dipelm.py) `RUN_DIR | selftest`: gate B, rebuilds DIPELM σ, photon energies and MF amplitudes from the pw files; exit 1 on failure.
- [scripts/postprocess.py](scripts/postprocess.py) `RUN_DIR | selftest`: finished run → `dipoles.h5`, k-space file, phases, validation and manifest; Dyson signs, localized holes.
- [scripts/ukrphase/](scripts/ukrphase/__init__.py) `python -m ukrphase selftest` (25 checks): parsers, amplitudes, phases, orientation averages (use the alias-free `effective_phase` v2), observables, k-space, export, inputs, geometry, orbitals, localize.
- [scripts/dyson_coulomb_dipoles.py](scripts/dyson_coulomb_dipoles.py) `test | run`: core photoionization dipoles from OpenMolcas Dyson orbitals (RASSI `DYSExport` Molden files) with partial Coulomb waves, for photoelectrons of tens to hundreds of eV.
  - `test` runs gates G1/G2 (~7 min).
  - `run` writes partial-wave integrals per channel and energy, plus the gates on the real orbitals (G2, l_max, Coulomb centre, Dyson centroids).
  - Run once per probe polarisation.
  - Needs PySCF (pyscf skill; `mctdh/scripts/setup_dynamics_env.sh --with-pyscf`).
  - Method: [dyson_coulomb_high_energy.md](references/dyson_coulomb_high_energy.md).

## References in this skill
- [setup_and_build_s3df.md](references/setup_and_build_s3df.md): sources, conda environment, CMake, tests, runtime settings, Slurm resources and memory scaling.
- [workflow_photoionization_dipoles.md](references/workflow_photoionization_dipoles.md): program chain, files, namelists per stage, energies, initial state, outputs.
- [conventions_and_outputs.md](references/conventions_and_outputs.md): amplitude definitions, Coulomb phase, normalisation, ePolyScat mapping, sign fixing, localized holes, orientation averages, data schema.
- [velocity_gauge_extension.md](references/velocity_gauge_extension.md): how a momentum-operator gauge was added without modifying the installed code.
- [using_dipoles_in_tdse_sfa.md](references/using_dipoles_in_tdse_sfa.md): first-order and SFA-type formulas, discrete-state export, energies, canonical momentum, orientation; continuum–continuum dipoles (singular at k = k′) and the options d(k + A), MULTIDIP, molecular_data + K-matrices, RMT.
- [dyson_coulomb_high_energy.md](references/dyson_coulomb_high_energy.md): when UKRmol+ cannot reach (photoelectrons of hundreds of eV); the Dyson + partial-Coulomb-wave model, its numerics and gates; two-centre interference and core-hole-coherence visibility, including the full orientation range for direction-resolved detection.
- [scripts_ukrmolplus.md](references/scripts_ukrmolplus.md): the bundled scripts and the `ukrphase` library, `model.json`, conventions fixed in code, validation record.
- [validation_and_pitfalls.md](references/validation_and_pitfalls.md): gates A–E, checks, convergence protocol, benchmarks, full pitfall table with sources, open questions.
- [case_saturated_hydrocarbon_C1s.md](references/case_saturated_hydrocarbon_C1s.md): worked project (decisions, failures, fixes; no results).

## Related skills
- [qc-workflow](../qc-workflow/SKILL.md): staged plan and scientific gates.
- [pyscf](../pyscf/SKILL.md): target SCF, Molden export, grids, compiled-package test on AMD EPYC.
- [hpc-s3df](../hpc-s3df/SKILL.md): accounts, Slurm, storage, status scripts.
- [openmolcas](../openmolcas/SKILL.md): correlated bound and core-excited states (below-edge resonances, relaxed holes).
- [xray-spectroscopy](../xray-spectroscopy/SKILL.md): core-level observables and assignments.
- [epolyscat](../epolyscat/SKILL.md): the ePolyScat side of the benchmarks (build, inputs, DumpIdy reader, gate B).
