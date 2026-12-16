# Playbook: solvated static spectroscopy (valence UV-vis and core spectra with bulk embedding)

**Scope:** a solute in solution at fixed geometries (MD snapshots), valence absorption and core spectra (K/L edge, XAS,
RIXS, PFY) compared with solution measurements. Built from a hydrated transition-metal anion project (Nov 2026).
Embedding physics: [environment_embedding_and_anions.md](../environment_embedding_and_anions.md); L-edge observables:
xray-spectroscopy [ledge_rixs_pfy.md](../../../xray-spectroscopy/references/ledge_rixs_pfy.md).

## Decision sequence and gates
| # | Step | Gate (pass criterion → action on FAIL) | Where |
|---|---|---|---|
| 1 | Electron binding of the solvated model (multiply charged anions) | vertical detachment > 0 and states below it → larger/bulk embedding (small clusters failed) | environment_embedding §1 |
| 2 | Model ladder: bare → micro-solvated → bulk point charges (MD box, rigid or sampled solute) | each step changes a decision, else stop climbing | environment_embedding §2–3 |
| 3 | High-symmetry bare-ion reference at the target level (valence and core) | reproduces the published reference calculation where one exists | openmolcas |
| 4 | Valence: the SA holds every state class the observable needs (e.g. LMCT) | character weight of the target class > threshold → restrict competing orbitals (RAS3 ≤ 1 e) | openmolcas methods_soc |
| 5 | Valence PT2 in C1: XMS over GS + the pumped subset, single-state for the rest | per-pair coupling time measured; total ≤ the limit with margin | openmolcas methods_soc ("XMS ... budget it") |
| 6 | Core in C1: one partition for valence and core (equal RAS1 hole counts), CI-only, then RASSI-SO with `EJOB` | CI wavefunction gate (residual, orthonormality) + core-hole gate per structure | rassi_data_and_checks ("Consequence 3"), convergence_remedies #16–17 |
| 7 | Matched dry control: the same C1 chain without charges | reproduces the high-symmetry bare result (step 3) | [lessons_learnt.md](../lessons_learnt.md) |
| 8 | Solvent effect = liquid − dry at matched level, one calibration (dry) applied to all snapshots, equal-weight raw average | pre-registered threshold for running a higher level on one snapshot | this playbook |
| 9 | Convergence: core roots (registered map metric + state density), snapshots (spread), level (PT2 vs CI) | metric computed before any verdict | ledge_rixs_pfy ("Enough intermediate states") |
| 10 | Report: the level of theory of each panel and what was not done | stated next to every result | agent_conduct_checklist §1 |

## Validated defaults
- Bulk point charges in every module (GATEWAY `XFIELD`), RASSI included; the CI energies already contain them (`EJOB`).
- C1 CI-only with many roots: `nActEl n 1 0` for valence and core, `HROOt` ≈ 10 %, `SDAV 1000`, `CIMX 80`,
  `>>> EXPORT MOLCAS_TRAP=OFF`, `CI_Iterations.txt` copied back and gated on the final residual of every stored root.
- PT2 in C1 with point charges is nearly serial: 4 cores per job (CPU efficiency 8–13 % on 16).
- Ensemble: 20 snapshots for valence bands, 3 for a first core comparison (spread ≤ 0.1 eV there).

## Measured costs (16 cores unless stated)
- C1 L-edge CI-only per structure (2p³ + 10 active orbitals, 48–120 roots, 146k–175k CSFs): 0.7–5 h per CI, the four in
  parallel; RASSI-SO (`EJOB`, 344 states) ~2.6 h, mostly serial.
- C1 valence XMS-14 with point charges: ~12 h on 4 cores per snapshot; XMS-32 would need ~2 days (∝ N² pairs).
- D2h bare-ion core XMS-RASPT2 per block: 30 roots < 1 h; 60 roots 1.5–4 h; 120 roots 5–14 h (with MKL 1).

## Failures already seen (→ remedies in the code skills)
A valence RAS1 held full (0 holes) segfaulted and would not have entered RASSI; a parity trick of the high-symmetry model
inflated the C1 CI 6×; many-root CI-only Davidson stalled at its hard-coded threshold; MKL threads spinning made XMS
coupling 15–50× slower at random; an empty account-limit lookup made the core guard requeue running jobs; an unconverged
core-root count was declared converged without the registered metric; active spaces without the pumped state class.
