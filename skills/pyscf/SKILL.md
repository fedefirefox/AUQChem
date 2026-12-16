---
name: pyscf
description: PySCF on S3DF as the lightweight Python quantum-chemistry layer: RHF/RKS with point-group symmetry, Molden export for UKRmol+/GBTOlib, AO integrals and orbitals or gradients on grids, ghost-atom overlap tricks, quick SCF/CASSCF/TDA checks including core-valence-separated (REW) TDA, geometry optimisation with geomeTRIC, and cross-checks of OpenMolcas, NWChem or UKRmol+ numbers. Covers the 'Illegal instruction' crash of AVX-512 (x86-64-v4) conda builds on the AMD EPYC 7713 milano and login nodes, and how to test any compiled Python package on the target node. Also open-shell UKS/UHF stability analysis (non-unique SCF solutions) and unique checkpoint names per task. Use for: pyscf, quick SCF, Molden for UKRmol, CVS/REW-TDA, orbitals on a grid, Becke grid, UKS stability, Illegal instruction, libcint, core dump, conda env on milano. Not for production multireference or spin-orbit work (openmolcas) or continuum states (ukrmolplus).
---
# PySCF: quick SCF, integrals, grids and cross-checks on S3DF

PySCF is the Python layer of this ecosystem: it makes target orbitals and Molden files for UKRmol+, evaluates orbitals,
gradients and integrals on grids for custom analyses, optimises DFT geometries, and provides independent TDA/CVS-TDA
cross-checks of OpenMolcas or NWChem numbers. In these projects OpenMolcas was the production code for multireference, spin–orbit and dynamics
work. On S3DF the main risk is a compiled build that does not match the CPU.

Tags (kept strictly apart):
- **[validated <date>, <context>]** = ran on S3DF in one of the Nov 2026 projects: UKRmol+ photoionization (`ukr`),
  core–valence dipoles of an aromatic molecule (`cvd`), heavy-atom dynamics with grid analysis (`dyn`).
- **[general guidance]** = PySCF documentation or common practice; not tested here.
- **[literature]** = published method.

## When to use / when not
- **Use:** SCF orbitals/energies for another code (Molden), AO integrals (overlap, dipole, gradients), orbitals or
  densities on Becke grids, leakage/containment checks, ghost-atom basis overlaps, DFT geometry optimisation and
  Hessians, TDA and REW/CVS-TDA benchmarks, quick CASSCF active-space prototyping.
- **Not here:** CASSCF/CASPT2/RASSI production, SOC, core-hole RASSCF → [openmolcas](../openmolcas/SKILL.md);
  continuum states → [ukrmolplus](../ukrmolplus/SKILL.md); environment, Slurm, storage → [hpc-s3df](../hpc-s3df/SKILL.md).

## Golden rules
1. **Test the build on the node type you will run on, with an integral call, not just `import pyscf`.** A conda
   PySCF 2.13.1 build passed `import` and `gto.M` but died with SIGILL (rc 132, "Illegal instruction") at the first
   `mol.intor('int1e_ovlp')`. [validated 2026-11-16, `dyn` env on an interactive login node, AMD EPYC 7713P]
2. **On milano/EPYC 7713 (Zen 3: AVX2, no AVX-512) avoid x86-64-v4 builds.** The crashing env has
   `_x86_64-microarch-level=4` and pyscf build `*_1400`; its `pyscf/lib/libcgto.so` contains AVX-512 (zmm)
   instructions, while `libcint` (same 6.1.3 build in both envs) has none. Working: conda-forge pyscf 2.15.0 build
   `*_1300` with `_x86_64-microarch-level=3` (zen3), and the PyPI wheel 2.15.0. [validated 2026-11-16, `ukr` + `cvd`]
3. **Never "fix" an environment that running jobs use;** build a new one in group storage. [validated 2026-11-15, `cvd`]
4. **Use interpreters under group storage** (conda env or a standalone CPython + venv), `PYTHONNOUSERSITE=1` and an
   explicit `PYTHONPATH`; the assistant's sandbox `/usr/bin/python3` is not the user's. [validated 2026-11-15, `cvd`]
5. **Record and check frames and conventions:** spherical basis (`cart=False`), units, origin of dipole integrals
   (`mol.with_common_orig`), electron position operator +Σr. Cross-code sign checks agreed to ~1e-10. [validated 2026-11-10, `ukr`]
6. **Identify core orbitals by Mulliken population and orbital energy, never by index.** [validated 2026-11-15, `cvd`]
7. **Match the reference functional exactly:** Gaussian-style B3LYP (VWN-RPA local correlation) is `b3lypg`; it
   matched a Gaussian/NWChem-based benchmark. [validated 2026-11-15, `cvd`] Plain `b3lyp` uses a different VWN
   parametrisation in recent PySCF versions: check the warning/definition of your version. [general guidance]
8. **Every grid quantity gets a closure check** (norms, ⟨i|j⟩, an integral against the analytic AO matrix, electron
   count). [validated 2026-11-11, `ukr`; 2026-11-13, `dyn`]

## Standard procedure
1. **Environment.** Create or choose an env in group storage; check `conda list | grep -E "microarch|pyscf|libcint"`
   (level 3 / zen3 for milano) or use the wheel ([s3df_install_and_cpu_test.md](references/s3df_install_and_cpu_test.md)).
   Gate: no `zmm` instructions in `pyscf/lib/libcgto.so` when the target CPU lacks `avx512f`.
2. **Smoke test on each node type** (login, interactive, a Slurm job on every partition you use): build water/cc-pVDZ,
   call `int1e_ovlp`, run RHF. Gate: rc 0 and the expected energy; rc 132 = SIGILL → stop.
3. **Geometry and frame.** Strict XYZ, explicit `unit`, `charge`, `spin`; decide symmetry handling (pre-orient and
   symmetrise if another code needs exact symmetry). Gate: printed coordinates are the intended frame.
4. **SCF.** `conv_tol` 1e-10 to 1e-11, symmetry labels if needed, save `mo_coeff`, `mo_energy`, `mo_occ`, labels and
   E to `.npz` + chkfile. Gate: converged, expected occupations per irrep.
5. **Export / analysis** (Molden for GBTOlib, integrals, grids, TDA) with closure checks
   ([recipes_validated_here.md](references/recipes_validated_here.md)). Gate: checks at stated tolerance.
6. **Cross-check** against the production code (OpenMolcas, NWChem, UKRmol+) on one quantity with a known answer
   (Koopmans energies, dipole signs, overlap matrix, published benchmark). Gate: agreement or an explained difference.
7. **Record versions** (PySCF, geomeTRIC, numpy, build string, microarch level, threads) in the results JSON.

## Pitfalls
- `import pyscf` and `gto.M` can succeed on a wrong-CPU build; the crash comes at the first integral. Earlier notes
  reported it "already in `gto.M`": test integrals and an SCF, not imports. [validated 2026-11-16]
- The error is attributed to "libcint" in older notes, but the AVX-512 code sits in PySCF's own `libcgto.so`.
  [validated 2026-11-16]
- An env solved on a host with AVX-512 gets level-4 builds that crash on Zen 3 nodes; S3DF partitions have different
  CPU generations. [general guidance; consistent with the conda-forge microarch mechanism]
- GBTOlib reads PySCF Molden files only after fixing the spherical flags to upper case (`[5D7F]`, `[9G]`) and writing
  labels as `Sym= <n>.<irrep>`. [validated 2026-11-10, `ukr`]
- `geometric_solver.optimize()` returns only the Mole; use `geometric_solver.kernel()` for `(converged, mol)`.
  [validated 2026-11-15, `cvd`]
- `scipy.integrate.lebedev_rule(n)` takes the polynomial degree, not the point count (29 → 302, 41 → 590, 53 → 974),
  for grid code written without PySCF. [validated 2026-11-13, `dyn`]
- `mol.ao_labels(fmt=False)` labels p functions `x`/`y`/`z`, not `px`: a π-fraction test silently gave 0. [validated 2026-11-18, Example E]
- In the PySCF 2.15 env, D3 was unavailable, while VV10 functionals (wB97X-V/M-V) ran. [validated 2026-11-18, Example E]
- Open-shell UKS/UHF solutions are not unique: reruns of one task landed 0.06–0.16 eV higher. Run `mf.stability()`,
  keep the lowest solution, record ⟨S²⟩; give every task variant its own chkfile/scratch name (shared names crashed
  array tasks). [validated 2026-11-20, a hydrated transition-metal anion project; recipe §10]
- With symmetry on, PySCF may place the molecule in its own standard orientation; dipoles and orbitals are then in that
  frame. Pre-orient, or compare `mol.atom_coords()` with the input. [general guidance]
- Thread oversubscription in envs that also carry MKL/OpenMPI: set `OMP_NUM_THREADS` and check `lib.num_threads()`.
  [general guidance]

## References in this skill
- [s3df_install_and_cpu_test.md](references/s3df_install_and_cpu_test.md): the SIGILL diagnosis, test commands,
  environments that work, fixes.
- [recipes_validated_here.md](references/recipes_validated_here.md): Molden for UKRmol+, leakage on grids, ghost-atom
  linear-dependence check, gradient integrals on Becke grids, dipole integrals and sign checks, REW/CVS-TDA,
  geomeTRIC optimisation, numpy fallbacks, broken-symmetry UKS MD, UKS stability analysis.
- [general_guidance.md](references/general_guidance.md): CASSCF and other quick checks, interfaces to OpenMolcas and
  UKRmol+, performance, what is not validated here.

## Related skills
- [qc-workflow](../qc-workflow/SKILL.md): where cross-checks and smoke tests sit in the staged plan.
- [ukrmolplus](../ukrmolplus/SKILL.md): target orbitals, containment and velocity-gauge integrals made with PySCF.
- [openmolcas](../openmolcas/SKILL.md): production multireference states that PySCF cross-checks.
- [hpc-s3df](../hpc-s3df/SKILL.md): interpreters, envs, partitions and the assistant-vs-user shell difference.
- [xray-spectroscopy](../xray-spectroscopy/SKILL.md): core-level observables benchmarked with CVS-TDA.
