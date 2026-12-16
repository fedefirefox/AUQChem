# Playbook: excited-state dynamics in solution (QM/MM, point charges, or a vibronic model)

**Scope:** surface hopping (or wavepackets) of a solute in a solvent after a UV pump. **Status:** code reading, small
tests and cost measurements from a hydrated transition-metal anion project (Nov 2026); an LVC/MM paired ensemble (100 launched, 94 in the primary set) with smoke runs and gates (Dec 2026); no on-the-fly production run yet. Tags
mark what was tested. Static prerequisites: [solvated_static_spectroscopy.md](solvated_static_spectroscopy.md);
SHARC interfaces: sharc [keywords_and_lvc_tests.md](../../../sharc/references/keywords_and_lvc_tests.md).

## First decision: on-the-fly or a model?
Measure, on one solvated snapshot at the production level, the cost of one step (energies, the gradients you need, SOC,
overlaps) and multiply by steps × trajectories. Then:
- **On-the-fly SHARC** when bonds break, large-amplitude motion matters, and a step is affordable (minutes).
- **A vibronic (LVC/QVC) model + SHARC_LVC (and MCTDH as a cross-check)** when the solute is rigid over the window, the
  manifold is dense and the accurate level is too expensive per step (e.g. a 3d complex whose charge-transfer band
  needs PT2). [general guidance; mctdh skill]
- Measured example: C1 XMS-RASPT2 over 14 states with point charges took ~12 h per single point (no gradients) → on-the-
  fly PT2 out of reach; an SA-RASSCF gradient in a small test basis took ~3 + 2.5 min (MCLR + ALASKA) [test-model].

## On-the-fly route: gates
| # | Step | Gate | Status |
|---|---|---|---|
| 1 | Embedding scheme: `SHARC_MOLCAS` with `point_charges` (fixed field) or `SHARC_QMMM` (subtractive) + `SHARC_OPENMM` | chosen from the static model ladder | [code reading] |
| 2 | Subtractive QM/MM topology: **QM atoms carry zero MM charges** (else double counting), LJ + bonded kept | one OpenMM energy + force check | [code reading] |
| 3 | Point-charge gradients | analytic vs central finite difference < 2 % (0.9 % in a test) | [test-model 20 Nov 2026] |
| 4 | State set and averaging: every state class of the pump window in the SA (static playbook step 4) | character gate at FC and on the Wigner/MD set | [validated statically] |
| 5 | Gradient selection: active state + a window, not `grad_all`, for 30+ states | cost per step measured | [code reading] |
| 6 | Level: RASSCF forces with PT2 single-point checks along pilot trajectories (bias estimated), or CMS-PDFT (untested here) | bias stated | [general guidance] |
| 7 | Smoke tests as in the gas phase (step 0, step 0→1, energy incl. MM, manifold, probe mapping) | all PASS before the ensemble | [general guidance] |

## Vibronic-model route
- Parameters from the high-level bare-solute calculation (energies, gradients κ by central differences along normal
  modes, couplings λ from symmetry-lowering displacements, SOC and dipoles from RASSI); the solvent as a shift from the
  matched liquid − dry comparison of the static playbook.
- Validity: small displacements over the window, no bond breaking; check by single points along pilot trajectories.
- Then SHARC_LVC ensembles (cheap) and MCTDH on the same Hamiltonian as the cross-check. → [mctdh](../../../mctdh/SKILL.md)
- **LVC/MM (the model in a moving MM solvent)** [validated 5 Dec 2026: gates, smoke runs, a paired ensemble of 100 launched pairs, 94 in the primary set]: SHARC_QMMM with SHARC_LVC as
  the QM child; the solvent couples and shifts the diabatic states through atomic multipole fits of the model's own
  (transition) densities. Recipe, size and equilibration rules, gates and cost (7–12 min per 50 fs per trajectory on one core; 23.5 core-h for 100 launched pairs including droplets and controls; a pair = one 50 fs solvent trajectory started from the initial condition of an existing gas-phase trajectory):
  sharc [keywords_and_lvc_tests.md](../../../sharc/references/keywords_and_lvc_tests.md) "LVC/MM". Main lessons:
  - check the droplet size on the parity-breaking coupling, not only on the shift: a two-layer droplet (moving
    inner shell + frozen outer charges);
  - equilibrate the solvent with the same solute electrostatics as the dynamics;
  - run ground-state controls from the same droplets.

## Failures to expect (from the static work in the same system)
Charge-transfer states missing from an SA that converged cleanly; electron unbound in small clusters; PT2 cost growing
with N² state pairs; C1 cost without symmetry. Budget every phase; project long runs from 1–2 h.
