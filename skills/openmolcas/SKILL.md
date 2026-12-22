---
name: openmolcas
description: OpenMolcas v26.06 on S3DF for multireference excited states with heavy atoms and core holes. Covers SA-CASSCF/RASSCF, XMS-CASPT2/RASPT2, spin-orbit coupling (ANO-RCC + DKH2 + AMFI through RASSI), core-hole states (1s in RAS1, HEXS, SUPSYM, CRPR; one partition for valence + two edges; L-edge 2p/2s core holes with SO multiplets; index-based keywords rebuilt on restart and a per-stage core gate), RASSI dipoles/densities/overlaps with their ordering, phase and validation rules (SO dipoles from rassi.h5, EJOB, SUBSets), convergence failures with tested remedies (CASPT2 SIGMA, MCLR, RASSCF oscillation or divergence, linear dependence, intruders and the imaginary shift), XMS cost per state pair and wall-time budgets, state averages that must hold every state class, and the MKL ILP64 build. Bundled tools: run_molcas.sh (landing + output check, MOLCAS_MEM/threads, supervised by the auqjob job wrapper), a core-hole gate before RASSI, one rassi.h5/rasscf.h5 reader with quirk detection (SOS_COEFFICIENTS = U^H) plus SF/SO spectra and signed dipole tables, orbital-file partition/#INDEX/ALTER helpers, TR-XPS input generation and the CRPR patch. Use it to write or debug OpenMolcas inputs, choose basis, active space, roots and thresholds, combine JobIph files in RASSI, read .h5 data, or run OpenMolcas under SHARC or Slurm. Not for DFT/TDDFT (pyscf) or electron scattering (ukrmolplus).
---
# OpenMolcas: multireference states, spin–orbit coupling and core holes

Lessons from the Nov 2026 production projects on S3DF. The anonymized template is in [case-studies](../case-studies/SKILL.md):
- **Example A:** a fixed-geometry valence + two-edge dipole matrix.

Later lessons come from a metal L-edge/RIXS project (a hydrated transition-metal anion), a sulfur L-edge dynamics project (a thio-nucleobase), Example C and the published N₂O case (Example B). Status claims and gate tables: [agent_conduct_checklist.md](../qc-workflow/references/agent_conduct_checklist.md).

**Placeholder:** `<software-root>/openmolcas/v26.06-mkl-omp` = the shared build (git b65003763), registered in the software root (hpc-s3df software_root.md); `MOLCAS=` in `site.conf`.

**Acronyms:** SA state-averaged; CASSCF/RASSCF complete/restricted active-space SCF (RAS1/RAS2/RAS3 = holes/full CI/particles); XMS-CASPT2 extended multistate PT2; RASSI state interaction between JobIph files; SOC spin–orbit coupling, AMFI atomic mean-field SOC integrals, DKH2 2nd-order Douglas–Kroll–Hess; HEXS highly-excited-state projection, CRPR core projector, SUPSYM orbital locking; MCLR gradient response module; NTO natural transition orbital; FC Franck–Condon.

**Status tags:** **[validated <date>]** production data; **[test-model]** small test system; **[mock]** fake programs only; **[pending]** not yet confirmed.

## When to use / when not
- **Use:** OpenMolcas inputs for valence or core-excited states; SOC with heavy atoms; RASSI dipole/overlap/density matrices and `rasscf.h5`/`rassi.h5`; analytic-gradient failures inside SHARC; thresholds, roots and active spaces; building or patching OpenMolcas.
- **Not here:**
  - surface hopping itself: [sharc](../sharc/SKILL.md);
  - spectra along trajectories, line assignment, ELF: [xray-spectroscopy](../xray-spectroscopy/SKILL.md);
  - Slurm, accounts, storage: [hpc-s3df](../hpc-s3df/SKILL.md);
  - DFT/TDA cross-checks: [pyscf](../pyscf/SKILL.md);
  - continuum states: [ukrmolplus](../ukrmolplus/SKILL.md);
  - the staged plan and scientific gates: [qc-workflow](../qc-workflow/SKILL.md).

## Golden rules
1. **Heavy atoms in OpenMolcas: all-electron ANO-RCC (DKH2 + AMFI switch on automatically); AMFI needs all-electron bases** (def2/ECP + AMFI gave iodine's SOC ~100x too small). Spin-orbit ECPs in other codes are valid if the atomic-SOC benchmark passes.
   - For iodine's ²P₃/₂–²P₁/₂ splitting (7603 cm⁻¹ ≈ 0.943 eV, NIST), ANO-RCC-VDZP came within ~10 %, while def2/ECP + AMFI was ~100× too small.
   - Benchmark the atomic SOC before anything else. [validated 12 Nov 2026]
2. **RASSI combines only JobIphs with identical partitions:** inactive count, RAS1/2/3 sizes, hole/electron limits (`rassi/rdjob.F90`).
   - Several edges: one common partition (every 1s in RAS1, valence runs included).
   - Along trajectories: a CI-only bridge. [validated]
3. **Link an ILP64 BLAS**: Intel MKL (free of charge, ISSL; `mkl_gf_ilp64`, validated here) or OpenBLAS built with ILP64 (BSD; untested here). The default conda OpenBLAS is LP64. `MKL_DEBUG_CPU_TYPE=5` on AMD was used here; recent MKL versions may ignore it.
   - Export `MOLCAS_THREADS`: pymolcas resets `OMP_NUM_THREADS` to it, and the default is 1. [validated 15 Nov 2026]
4. **Success = "Happy landing" in the log, not the return code, plus every expected output file, plus the stage's gate.**
   - A `>>> COPY` of a missing file ends the input silently and the log still lands happily; this build writes no `caspt2.h5` [validated 17 and 22 Nov 2026]. `run_molcas.sh` checks both (a `>>> COPY` of a missing file returns 4) [validated 23 Nov 2026, local v26.06 run].
   - Timeout + one retry against sporadic ~100× slow runs, **for short restartable stages only**. Long PT2/RASSI runs get no stall timeout below the Slurm limit, or a progress-based one (`auq_run` under the job wrapper; a fixed timeout killed a PT2 with all states solved, ~70 h lost); their stages are `restart = none`.
   - Retry only timeouts; a deterministic error stops the chain. Move a failed run directory aside before resubmitting, so an idempotent pipeline never reuses a broken landing.
   - Never delete a failed log. [validated 16–19 Nov 2026] → [build_and_run.md](references/build_and_run.md)
5. **WorkDirs go on node-local scratch (`AUQ_SCRATCH`, e.g. `/lscratch/$USER`), never in the 30 GB home.** Three parallel runs filled it and died with rc 250. [validated 15 Nov 2026]
6. **Core orbitals in RAS1 (one or two sites, K or L edge):**
   - `HEXS` acts on a whole RAS space, so a second site needs `CRPR`.
   - **`CRPR` silently does nothing when NISH > 0 in v26.06.** Apply `patches/openmolcas/crpr_mkproj_nish.patch` (overlay or rebuild).
   - Lock every 1s with `SUPSYM` in every run. [validated 15 Nov 2026]
   - **Index-based keywords (`SUPSYM`, `ALTER`, `CIROOT`, `CRPR` positions) refer to the orbital file actually read:** rebuild them on every restart from another file. A copied `SUPSYM` index turned 7 of 8 L-edge core blocks into valence states (≈ 1.5k core-h). Gate every core stage at RASSCF *and* PT2 level before RASSI (`core_hole_gate.py`): RAS1 energies (or orbital identity) below a threshold, one hole per root, lowest core root far above the valence window; the bad blocks still had the right RAS1 occupation, so occupation alone is not a gate. [validated 22–23 Nov 2026] → [core_hole_states.md](references/core_hole_states.md)
7. **Set CASPT2 `FROZen` explicitly when core orbitals are active.** The default freezes valence σ.
   - Set `THREsholds` (e.g. `1.0e-8 1.0e-6`) from the start on large RAS references: a ~9 h run died on linear dependence. [validated 16 Nov 2026]
8. **`TRD1` is required for transition densities.** Without it the dataset exists but is all zeros, and only i ≤ j is stored. [validated]
9. **Phases are arbitrary per state and per run;** XMS flipped 5 of 9 signs between runs on the same JobIph. Recover the signs from dipole/SOC edges; never assume them. [validated 12 Nov 2026]
10. **Define and match states by character** (NTO, occupations, polarization), never by energy rank. Labels swap with roots, basis and RAS3 size. [validated 16 Nov 2026]
11. **Convergence failures:** diagnose the module, then:
    - stuck → loosen its threshold (CASPT2 `THRESHOLD` ×10, explicit `&MCLR THREshold`);
    - oscillating → `LEVShift` / `NOQUne`. [validated 13–14 Nov 2026]
12. **Active and probe spaces by computed character, never by orbital energy:** σ* = valence p of the bonded heteroatom > 0.3 and H < 0.5 (a σ* can have a *negative* C population) [validated 12 Nov 2026]. The SA must contain every state class the observable needs (e.g. charge-transfer states); restrict competing orbitals (RAS3 ≤ 1 e) and gate on a symmetry-aware character weight. Probe RAS3 by character (an energy-picked RAS3 missed a σ\* of the probed atom); rerun the ground-state probe gate after *any* probe change. [validated 21–22 Nov 2026] → [methods_soc_and_benchmarks.md](references/methods_soc_and_benchmarks.md)

## Standard procedure
1. **Environment.** Set `MOLCAS`/`AUQ_SCRATCH` (site.conf) and source `scripts/run_molcas.sh` (threads, memory, private WorkDir). Run `test/standard/000` and `003`.
   - Gate: both "Happy landing", and 003 reproduces its check file.
2. **Heavy-atom SOC benchmark** (atomic splitting in two bases).
   - Gate: within ~10 % of experiment. Otherwise change the basis/Hamiltonian, not the dynamics.
3. **SCF + automatic active-space selection** by Mulliken character; record the core-orbital index.
   - Gate: every active orbital has the intended character.
4. **Geometry and frequencies.** S₀ optimisation, then a parallel 6N+1 gradient Hessian (central differences, one-sided fallback, Eckart) → Molden for `wigner.py`.
   - Gate: no imaginary modes; frequencies vs experiment.
5. **Valence states (validated default).** SA-CASSCF → XMS-CASPT2 (IPEA 0, imaginary shift 0.3 for valence states) → RASSI `EJOB` + `SPINORBIT`. Other levels (XDW/RMS-CASPT2, NEVPT2, MRCI, X2C) are fine after the same benchmark.
   - The imaginary shift is a per-variant choice: re-gate the reference weights for every new basis, active space or core-excited PES (0.3 reused for larger bases brought intruders back; 0.5 fixed them).
   - **Budget every phase, the last one included:** the XMS coupling costs minutes per state *pair* for a ~27e/16o RAS (∝ N²). Measure it on one geometry; if XMS over all roots does not fit, XMS over the bright/target subset + SS-PT2 (`NOMUlt`) for the rest, reported as an approximation.
   - Gate: FC energies and oscillator strengths vs high-level literature; characters and symmetry labels printed; reference weights balanced.
6. **Core-hole states.** 1s (K) or 2p/2s (L) in RAS1 (max 1 hole), `HEXS 1/1`, `SUPSYM` indices from the orbital file read; patched `CRPR` for a second site. Identify each core orbital by overlap with the SCF one. **Relaxed vs CI-only core orbitals: test both** (relaxed won at a C K-edge, CI-only at a metal L₃ and an S L₁ edge).
   - Gate (RASSCF and PT2): `core_hole_gate.py` PASS on every core block (energy or identity test, not occupation alone): n(core) = N − 1 in every selected root, RAS1 energies and the lowest core root in range; the ground-state edge matches experiment or published spectra after a single shift (judge splittings and ratios, not the size of the shift).
   - L edges, RIXS, PFY: [core_hole_states.md](references/core_hole_states.md) "L-edge" + [xray-spectroscopy](../xray-spectroscopy/SKILL.md).
7. **RASSI over all manifolds with `TRD1`.** Run the validation table in [rassi_data_and_checks.md](references/rassi_data_and_checks.md): hermiticity, printed vs recomputed f, TRD contraction, origin test, purity, gauge ratio. In this build `SOS_EDIPMOM` is zero and `SOS_COEFFICIENTS` = U^H: build SO dipoles from `SFS_EDIPMOM` + the SO vectors (`auqlib.molcas_h5` detects both).
   - Gate: integrity checks ≲ 1e-8 relative, origin test ≲ 1e-10 a.u., recomputed SO f = printed SO f.
8. **Sensitivity**, one change at a time: root window, RAS3 size, basis ladder, PT2-mixed dipoles. Match states by NTO character.
   - Gate: targets stable to ~0.05 eV and ~5–10 % in |μ|, or flagged.
9. **Write METHOD.md** with the exact level of theory, thresholds and every energy shift used.

## Pitfalls
- **RasOrb `#INDEX`:** exactly one `* 1234567890` ruler per symmetry; one per row aborts with "Type=4 is UNKNOWN".
- **GATEWAY `Coord`** [validated 18 Nov 2026]:
  - the title line must not contain `=`, otherwise "Error reading geometry";
  - atom labels must be an element symbol plus digits (`N1`, `N2`; `Nt` is read as an element and rejected).
- **`FileOrb` is opened relative to the WorkDir** (node scratch), but `Coord` is read relative to CurrDir.
  - Relative orbital paths therefore pass local tests and fail in Slurm.
  - Write absolute paths, and make a stage exit 1 when any case fails: an exit 0 started the next stage on missing input. [validated 17 Nov 2026, Example C]
- **`AMFI`, `RICD` and `CDThreshold` go in &GATEWAY** when GATEWAY is used. RICD in &SEWARD killed the job in 1 s, and its `afterok` dependents could never start. [validated 17 and 20 Nov 2026]
- **MKL threads in XMS-CASPT2: `run_molcas.sh` runs every `&CASPT2` input with `MKL_NUM_THREADS=1`** (OpenMP at N; `AUQ_MKL_THREADS_PT2` overrides). MKL = OpenMP threads made coupling pairs 15–50× slower at random. [validated 27 Nov 2026]
- **`MOLCAS_MEM`: set it in every Slurm script; never inherit it through `--export=ALL`** (a leaked 8000 MB made 48 GB CASPT2 jobs 20–100× slower); check "GB of memory" in the log. `molcas_array.slurm`/`run_molcas.sh` implement it. [validated 22 Nov 2026]
- **`SOS_COEFFICIENTS` is stored as U^H** (not Uᵀ): Uᵀ gives the right |μ| and f but conjugated phases. Compare printed SO f in RASSI's file order (re-sorting by energy permutes Kramers/M_S partners). `auqlib.molcas_h5` detects the convention. [validated 23 Nov 2026] → [rassi_data_and_checks.md](references/rassi_data_and_checks.md)
- **`MaxAlter` = 16:** more `ALTER` pairs crash in the error path ("End of record"). Use minimal swap lists. [validated 22 Nov 2026; enforce the limit where the swap list is used: a selector whose list the next step rebuilds should only warn (a pre-launch review found one that would have stopped a valid stage, 18 Dec 2026)]
- **XMS-RASPT2 with ~20+ active orbitals:** MKL threads spin in HEFVAL/MKTG3; `MKL_NUM_THREADS=1` + OpenMP N was 1.8× faster. [validated 19 Nov 2026]
- **Exactly planar molecule, conventional integrals:** 6–9 min per RASSCF iteration vs 7 s for a near-identical one; RICD fixed it. [validated 18 Nov 2026]
- **Geometry convergence:** parse SLAPAF's "Geometry is converged in N iterations". A generic `converged` grep matches RASSCF's "Convergence after". [validated 20 Nov 2026]
- **Two core sites in one RAS1:** balance the state average by hole site, or the site gap is off by ~1 eV: [core_hole_states.md](references/core_hole_states.md). [validated 18 Nov 2026]
- **XMS-CASPT2 intruders on a core-excited PES:** gate every point on its *minimum* CE reference weight (typical − 0.03); if a grid fails, raise the imaginary shift for the whole grid (0.3 → 0.5). [validated 18 Nov 2026]
- **Only the last RASSCF of an input survives** in `$Project.rasscf.h5`. Copy it after each.
- **Default RASSCF THRS is unreachable** with a weakly occupied RAS3. Use `1.0e-6 1.0e-2 5.0e-4`, and restart from the running JobIph (`JOBOLD`).
- **A single-root RASSCF with an almost empty RAS3 diverges** (the 1s rotates into the secondary space). Use CI-only.
- **Number of SA roots:** it reorders near-degenerate core states. A bright state at the window edge splits over two roots. Converge the **core-root count** by a numeric criterion before you interpret the upper manifold ([xray-spectroscopy](../xray-spectroscopy/SKILL.md), ledge_rixs_pfy.md). [validated 25 Nov 2026]
- **Core-hole RAS in C1:**
  - valence JobIphs need the core runs' RAS1 hole count (`n 1 0`); `n 0 0` is refused by RASSI and segfaults;
  - many-root CI-only Davidson stalls at its hard-coded 1e-9 Eₕ → `HROOt` + `SDAV` + `CIMX` + `MOLCAS_TRAP=OFF` + a residual gate, then RASSI `EJOB` ([convergence_remedies.md](references/convergence_remedies.md) #16–17). [validated 23–25 Nov 2026]
- **C1 CI at an exactly symmetric geometry can stay in one symmetry sector** (32 gerade roots, no ungerade ones): identify every root by irrep and gate on the expected set; seed from a symmetry-broken point. **`CIRestart` with an HDF5 `FileOrb` reads the vectors from that `.h5`, not JobOld** (silently from scratch otherwise): write `CI_VECTORS` into a copy of the orbital file. ([convergence_remedies.md](references/convergence_remedies.md) #19–20) [validated 2 Dec 2026]
- **`SFS_AMFIINT` is zero without `AMFI` + RASSI `SPINORBIT`; XMS reorders near-degenerate roots** (take characters from the XMS weights); **purpose-built RASSIs over same-orbital roots need `EJOB`** (14 h → 10 min). → [rassi_data_and_checks.md](references/rassi_data_and_checks.md) [validated 2 Dec 2026]
- **Orbitals transported to a displaced geometry: orthonormalise blockwise** (Löwdin inside inactive + active, then project the secondary space out). A full-space Löwdin at a 0.2 step mixed diffuse virtuals into the occupied space (CI 1.42 Eₕ too high). → [mctdh vibronic_models_for_core_excitation.md](../mctdh/references/vibronic_models_for_core_excitation.md) §2b [validated 1 Dec 2026]
- **Explicit QM solvent shell:** the solute's canonical virtuals (metal eg*) mix with the solvent's, so population-based active-orbital picks fail; rotate among the virtuals carrying the target character (occupied space untouched) and scale the selection windows with the solvent. The log's `Host name` line is the build host (configuration info), not the node: take the node from `sacct`. → [qc-workflow environment_embedding_and_anions.md](../qc-workflow/references/environment_embedding_and_anions.md) §3b [validated 18 Dec 2026]
- **No diffuse functions:** πσ* states sit ~2 eV too high and turn falsely bright, and K-edge Rydberg finals are missing. ANO-RCC-VTZP lowers core states by ~2 eV vs cc-pVDZ.
- **XMS-RASPT2 mixes near-degenerate core states by tens of percent.** RASSCF-state dipoles are then not those of the PT2 states; report both levels.
- **Serial SLAPAF numerical frequencies:** ~1.7 h per point. Use the parallel array.
- **Under `set -e`:** use `rc=0; run_molcas x || rc=$?` (or `( … ) || rc=$?`), or the script dies before printing the error; `molcas_array.slurm` does.
- **SHARC_MOLCAS's code-96 retry** reruns the identical input. Only an input-editing wrapper helps.
- **Late MCLR failures** that survive `THREshold` 1e-3 are deterministic. Stop there. They are not rare after bond fission (more than half of one ensemble) and channel-biased: report per-channel stop statistics. [validated 21 Nov 2026]
- **RASSI "orbital spaces too dissimilar"** in a step overlap: an active orbital left the active space; deterministic → pause the trajectory; prevent with an active-space continuity check. [validated; convergence_remedies.md]
- **Huge SA-RASSCF that never converges** (~2·10⁵ CSFs) → CI-only in RHF/partition orbitals, as its own stage. **Per-irrep optimisation with always-full RAS1 donors** → common orbitals + CI-only per irrep. [validated 20–22 Nov 2026]
- **Toy test systems:** the CASPT2 gradient aborts ("AixRd LUSBT") with zero secondary orbitals; use a basis with virtuals. [validated 17 Nov 2026]
- **Suspected:** CASPT2 `PROPerties` in a 10-root XMS-RASPT2 that died after 11 h [pending].
- **PySCF from conda can die with SIGILL on milano** (AVX-512 in `libcgto.so`, at the first `mol.intor`): [pyscf](../pyscf/SKILL.md).

## Scripts [tested 23 Nov 2026]
Details, usage and pitfalls: [references/scripts_openmolcas.md](references/scripts_openmolcas.md). Every tool has a `selftest` (registry `tests/registry.d/molcas_xray.txt`).
- [scripts/xms_progress.py](scripts/xms_progress.py): projected end of running XMS-CASPT2 and RASSI runs vs the wall limit or wrapper timeout (WILL-TIMEOUT); run it from every long-run watcher.
- [scripts/run_molcas.sh](scripts/run_molcas.sh) (+ [molcas_array.slurm](scripts/molcas_array.slurm)): one input with a private node-local WorkDir, explicit memory/threads, success = "Happy landing" AND every `$CurrDir` output, retry of timeouts only; under the hpc-s3df job wrapper the run is supervised there (`auq_run`; joint test `tests/integration/test_run_molcas_under_auqjob.sh`). `bash run_molcas.sh selftest`.
- [scripts/core_hole_gate.py](scripts/core_hole_gate.py): before RASSI, every core block holds the hole (RAS1 electrons, RAS1 orbital energies, gap to the GS, optional orbital identity) [validated 23 Nov 2026].
- [scripts/verify_check.py](scripts/verify_check.py): the build check. `VERIFY PASS` only on fresh OK results of `pymolcas verify --path <fresh dir> --keep standard:000,003` plus the 003 check-file energies; the exit status of `verify` and `$MOLCAS/test/result` never count (an empty selection exits 0) [test-model, 18 Dec 2026].
- [scripts/optical_spectrum.py](scripts/optical_spectrum.py), [scripts/rassi_h5_table.py](scripts/rassi_h5_table.py): SF/SO spectra and signed/complex dipoles from rassi.h5, validated against the log.
- [scripts/core_xps_inputs.py](scripts/core_xps_inputs.py): TR-XPS inputs in one partition, plus the ground-state XPS background (gs1/ip1/gsdys).
- [scripts/inporb.py](scripts/inporb.py), [scripts/rasorb_index.py](scripts/rasorb_index.py), [scripts/alter_min.py](scripts/alter_min.py): partitions by reordered orbital files, #INDEX relabelling, ALTEr lists (max 16 pairs).
- `lib/auqlib/molcas_h5.py`: the one h5 reader (quirks detected: SOS_EDIPMOM zeros, SOS_COEFFICIENTS = U^H, HSO diagonal, SFS orientation/signs, TRD i <= j); `lib/auqlib/molcas_orb.py`: INPORB with symmetry.
- `patches/openmolcas/crpr_mkproj_nish.patch`: the CRPR fix (golden rule 6), LGPL-2.1, with `check_patch.sh`. The same
  directory holds the EXPCSF fix for the XCHEM fork (xchem skill, OM-005).

## References in this skill
- [references/build_and_run.md](references/build_and_run.md): the build, the CRPR overlay pattern, `run_molcas.sh` (timeouts by stage class, progress-based stall under the job wrapper, restart class, phase budgets, no reuse of broken landings), threads, memory, disk, numerical frequencies, COPY/caspt2.h5/MaxAlter traps.
- [references/scripts_openmolcas.md](references/scripts_openmolcas.md): every bundled tool (usage, return codes, checks, regressions) and the h5 quirks it detects.
- [references/methods_soc_and_benchmarks.md](references/methods_soc_and_benchmarks.md): basis/relativity, the SOC benchmark, CASPT2 settings and the imaginary shift per variant, XMS cost per state pair, active-space rules (state classes in the SA, symmetry-aware character gates, probe RAS3 by character), Rydberg identification, correlation and basis lessons, two dipole levels, the benchmark chain.
- [references/rassi_data_and_checks.md](references/rassi_data_and_checks.md): the partition rule, keywords, h5 contents (SO dipoles, U^H, basis renormalisation), ordering and phases, validation table, gauge and XMS-mixing checks, cost (EJOB, SUBSets).
- [references/core_hole_states.md](references/core_hole_states.md): one edge along trajectories, relaxed vs CI-only core, index-based keywords + the core-stage gate, L-edge (2p/2s) states, two edges with HEXS + CRPR + SUPSYM, RASSCF convergence, root windows, double core holes and Dyson orbitals, replicating a published calculation.
- [references/convergence_remedies.md](references/convergence_remedies.md): the failure table (CASPT2 SIGMA, MCLR, RASSCF oscillation or divergence, huge SA-RASSCF, per-irrep redundancy, linear dependence, core-hole stalls, RASSI step overlap) with remedies and status.

## Related skills
- [auger](../auger/SKILL.md): normal Auger spectra from a localized core hole (RASSI `TDYS` + `DYSON`, AugerOca).
- [qc-workflow](../qc-workflow/SKILL.md): the staged plan, scientific gates, benchmarks and smoke tests.
- [sharc](../sharc/SKILL.md): SHARC_MOLCAS dynamics, sign/step checks, deploying the QM wrapper.
- [xray-spectroscopy](../xray-spectroscopy/SKILL.md): K- and L-edge spectra along trajectories, RIXS/PFY, NTO/direction line labels, densities and ELF.
- [hpc-s3df](../hpc-s3df/SKILL.md): Slurm, core caps, login-node drivers, storage.
- [case-studies](../case-studies/SKILL.md): anonymized worked example A.
- [pyscf](../pyscf/SKILL.md): DFT geometries, CVS/REW-TDA benchmarks.
- [ukrmolplus](../ukrmolplus/SKILL.md): continuum and photoionization dipoles.
