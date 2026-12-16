# Example B: valence + two-edge (N 1s, O 1s) states and the complete dipole matrix of an aromatic molecule (Nov 2026)

An anonymized worked example. It covers the pipeline, the decisions, what failed and how it was fixed. On purpose it contains **no** computed state energies, dipoles or other results, and no molecule identity. Status tags: [validated <date>], [pending].

## The problem
- **System:** a small aromatic molecule with N- and O-containing substituents, frozen at one Franck–Condon geometry.
- **Deliverable:** energies and μ[i, j, α] = ⟨Ψ_i|μ_α|Ψ_j⟩ (α = x, y, z, molecular frame) for:
  - S₀;
  - 5 valence excited states;
  - 4 N 1s-hole states;
  - 4 O 1s-hole states.

  That includes every valence↔core and N-core↔O-core block, all in **one orthonormal state basis**.
- **Benchmarks:**
  - published core-spectra calculations (multiconfigurational and TDDFT), replicated before use;
  - CVS/REW-TDA in two codes;
  - valence TDA/CASSCF.

## Pipeline (`<projectB>/`: `launch.sh`, `status.sh`, `commandNOW.sh`, `scripts/pipeline.sh` = one stage)
| Gate | Stage | Method | Status |
|---|---|---|---|
| G1 | Geometry | PySCF 2.15 (pip wheel) + geomeTRIC, B3LYP with Gaussian's VWN-RPA (`b3lypg`, to match the published Gaussian setup)/aug-cc-pVTZ with density fitting, grid level 4, Gaussian `opt=tight` criteria; analytic DF Hessian (0 imaginary modes); conformer search (two rotamers turned out to be mirror images, i.e. one conformer); frame fixed in a JSON; geometry file read-only + SHA256 | validated |
| G2 | Core benchmark | (a) PySCF REW(CVS)-TDA, B3LYP and CAM-B3LYP/cc-pVDZ: the TDA A matrix restricted to the 1s occupied orbital, exactly NWChem's restricted-excitation-window TDA; (b) NWChem 7.3.1 (conda-forge, installed in the project with approval) as the second implementation; (c) replication of the published RASSCF core calculation in OpenMolcas | validated |
| G3 | Valence benchmark | TDA B3LYP / CAM-B3LYP, CASSCF(6,6), the common RAS | validated |
| G4 | Feasibility | common partition with 3+3+3 roots: RASSI accepts VAL + NCORE + OCORE; all checks pass | validated |
| G5 | Production tensor | 10 VAL / 12 N / 12 O SA-RASSCF roots, one 34-state RASSI with TRD1, all validation checks | validated |
| – | Energies | XMS-RASPT2 per manifold on the same JobIphs (IPEA 0, imaginary 0.3, explicit FROZen); states mapped to RASSCF roots by overlap | core done; valence failed → follow-up protocol [pending] |
| – | Sensitivity | RAS3 12 → 16; ANO-RCC-VTZP + DKH2; SA root count | validated (subset RASSIs) |
| – | Orientation | pump ∥ probe orientation maps, lab-frame tensors over SO(3) | validated |
| – | Audit | methodology audit from existing files only (no new calculations) | validated |

Partition, HEXS/CRPR/SUPSYM details: [openmolcas core_hole_states.md](../../openmolcas/references/core_hole_states.md).

## Deliverable schema (what a collaborator receives)
- `states.csv` (target states) and `states_all.csv` (all roots).
- `transitions.csv`: μx, μy, μz, |μ|, ΔE, f for every pair.
- `dipoles.h5`: the target tensor plus a mask, the mapping to source roots, the RASSI eigenvectors, the input overlaps and provenance; `/all_states/` holds the full tensor.
- `core_transitions_all.csv`: every S₀/V → core line with its NTO character.
- `nto_vectors.npz`, `validation.json`, `origin_test.json`.
- Figures: benchmark comparisons, signed xyz dipole matrices, xyz-split excited-state XAS, orientation maps. Plus a notebook (`build_notebook.py --run`) and a generated QC report with the gates.

## Decisions (and why)
- **One RAS partition for all three manifolds** (RAS1 = N 1s + O 1s, RAS2 = full π, RAS3 = lowest σ*, ≤ 1 hole / ≤ 1 electron). RASSI requires identical partitions, and this makes every block computable in one state basis.
- **Site-specific core holes:** `HEXS` cannot pick a site, so the O-core states use `CRPR`. It is broken in v26.06 with inactive orbitals, so it was fixed in a private overlay; the shared build is untouched.
- **Both 1s orbitals locked** with `SUPSYM` everywhere, so the projector is exact and the 1s orbitals are identical in every JobIph.
- **Relaxed core holes:** each manifold has its own SA orbitals, and RASSI handles the non-orthogonal sets.
- **Report "RASSCF dipoles + XMS-RASPT2 energies",** plus PT2-mixed dipoles as a second level. Never call the dipoles RASPT2.
- **Targets by CHARACTER** (project decision after the audit): valence = the lowest ππ* and πσ* states, labelled by character, by the rules in [xray line_assignment](../../xray-spectroscopy/references/line_assignment_and_state_character.md); core = the lowest four with n(1s) checked. Keep the energy-ordered set for comparison.
- **Published numbers audited:** compare relative energies and spectra aligned on the first peak, and print every shift.

## What failed, and the fix
| # | What happened | Fix / rule |
|---|---|---|
| 1 | The conda PySCF 2.13.1 (build `_1400`, microarch level 4) died with SIGILL on AMD EPYC: AVX-512 in PySCF's `libcgto.so`, at the first `mol.intor`; import and `gto.M` succeed | PyPI PySCF 2.15.0 wheel in a project venv, or a level-3 conda build; check `conda list \| grep microarch` ([pyscf](../../pyscf/SKILL.md)) |
| 2 | `geometric_solver.optimize()` returns only the Mole | use `kernel()` to get (converged, mol) |
| 3 | The first venv pointed to a `/usr/bin/python3` that exists only in the agent's sandbox; `status.sh` crashed on the user's node | standalone CPython in group storage |
| 4 | NWChem was not on S3DF | PySCF REW-TDA reproduction, then a conda-forge NWChem in the project |
| 5 | `CRPR` returned N-hole roots for the "O-core" run | the mkproj.F90 offset fix in an overlay (pymolcas copied, not linked) |
| 6 | Valence RASSCF oscillated at 1e-3 Eₕ under default thresholds | THRS 1e-6/1e-2/5e-4; restart from the running JobIph (saved ~1 h) |
| 7 | A single-root RASSCF reference diverged (1s rotated out) | CI-only reference |
| 8 | CASPT2 `FROZen` default would have frozen valence σ | explicit FROZen |
| 9 | 10-state valence XMS-RASPT2 stopped on linear dependence after ~9 h; a leftover backup runner restarted it identically | `THREsholds` from the start; deterministic errors stop retry chains |
| 10 | A rerun erased the only failed log of an 11 h run | run_molcas renames old logs; drivers append |
| 11 | OpenMP was silently serial | export `MOLCAS_THREADS` |
| 12 | Three parallel runs filled the 30 GB home (rc 250) | WorkDirs in `/lscratch` |
| 13 | Slurm cap full | login-node drivers with lock + heartbeat via `commandNOW.sh` (`setsid nohup`); Slurm backups skip finished stages and are held by the core guard until needed (today: held submissions with `auqjob submit`, released by `auqjob guard`) |
| 14 | A collaborator's dipole for "the 5th excited state" differed by two orders of magnitude | different state definitions (π-only vs π+σ* space), not an error → targets by character |
| 15 | A bright state sat at the edge of the valence root window and split over two roots | a larger window (follow-up protocol: 16 roots) |
| 16 | cc-pVDZ put the πσ* states far too high and made them falsely bright | basis ladder up to ANO-RCC-VTZP (DKH2); diffuse functions for πσ* |
| 17 | The basis variant changed basis, DKH2 and RICD at once | one change at a time |
| 18 | Near-degenerate core states swapped between RAS3 sizes and SA root counts | match states by NTO character |
| 19 | ipywidgets sliders hung headless notebook execution | a HEADLESS environment switch with static PNGs |
| 20 | `pkill -f` killed the agent's own shell | kill explicit PIDs |
| 21 | The published supplementary table carried an undocumented shift relative to the paper's own figure | digitize the figure; compare relative energies |

## Validation and audit method (reusable)
- **Integrity:** hermiticity, printed vs recomputed f, eigenvector orthonormality, the TRD × AO-dipole contraction, an origin test (translate the molecule), manifold purity, core occupations, no NaN. Tolerances: [openmolcas rassi_data_and_checks.md](../../openmolcas/references/rassi_data_and_checks.md).
- **Quality (free, from existing logs):** the f_velocity/f_length gauge ratio, and the XMS mixing → PT2-mixed dipoles.
- **Audit verdict per result class:**
  - "trustworthy": tensor integrity, the lowest valence state, the excited→core 1s→π(hole) lines, selection-rule patterns;
  - "recalculate": higher valence identities and energies, near-degenerate core pairs, all absolute energies.

  Each verdict comes with its evidence and a cost estimate for the fix.
- **Convergence tests listed for the follow-up** [pending]:
  - root window (VAL 16 vs 10, core 12 vs 16);
  - basis ladder;
  - RAS3 size and ≤ 2 electrons (shake-up);
  - IPEA 0 vs 0.25, imaginary shift 0.1 vs 0.3, THREsholds;
  - orbital rotation threshold 1e-2 → 1e-3;
  - gauge ratios;
  - an origin test on the final run;
  - an independent benchmark (EOM-CCSD / CVS-EOM-CCSD or CVS-ADC(2)) for selected S₀→V and S₀→core moments.
- **Follow-up protocol (prepared, not launched):** a 16/12/12-root basis ladder (cc-pVDZ, ANO-RCC-VDZP, ANO-RCC-VTZP), XMS-RASPT2 with THREsholds, and a PT2-mixed RASSI. Results land next to the old ones, so all variants stay comparable.

## Cost (method-level numbers, ~96k CSFs)
- **SA-RASSCF:** VAL ~40 iterations × ~1 min; core ~55–80 iterations × ~40 s.
- **RASSI:** 34 states ~9 h (~40–50 s per pair + ~1 h writing densities); basis-independent; doubles with RAS3 12 → 16.
- **XMS-RASPT2:** ~1 h per state; a 12-root core manifold ~17 h on 8 threads.
- **Geometry:** DFT/aug-cc-pVTZ ~1 min per step on 8 threads; analytic DF Hessian ~45 min.

## Method references used
- **OpenMolcas manuals:** RASSCF (`HEXS`, `CRPR`, `SUPSYM`), RASSI (`NROF`, `TRD1`, `MEES`, `DIPR`, `EJOB`), CASPT2 (`XMULtistate`, `FROZen`, `IPEA`, `IMAGinary`, `THREsholds`).
- **HEXS core states:** Delcey et al., J. Comput. Chem. 40, 1789 (2019).
- **Valence states with the core orbital in RAS1, then RASSI valence↔core:** Nam et al., JCTC (2022), doi 10.1021/acs.jctc.2c00064.
- **CVS/REW-TDA:** Stener, Fronzoni, de Simone, Chem. Phys. Lett. 373, 115 (2003); Besley, Asmuruf, PCCP 12, 12024 (2010).
- **Codes:** PySCF, Sun et al., J. Chem. Phys. 153, 024109 (2020); geomeTRIC, Wang & Song, J. Chem. Phys. 144, 214108 (2016).
- **πσ* Rydberg character:** Sobolewski et al., PCCP 4, 1093 (2002).
- **IPEA choice:** Zobel, Nogueira, González, Chem. Sci. 8, 1482 (2017).
