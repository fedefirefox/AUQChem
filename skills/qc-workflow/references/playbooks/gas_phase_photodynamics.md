# Playbook: gas-phase photodynamics with SHARC (UV pump; core-level or UED probe)

**Scope:** an isolated molecule (up to ~15 atoms here), a UV pump, on-the-fly surface hopping with spin–orbit coupling,
and a time-resolved observable (core-level absorption, UED). Template: [case-studies](../../../case-studies/SKILL.md)
Example C (UED, blind prediction).

## Decision sequence and gates
| # | Step | Gate (pass criterion → action on FAIL) | Where |
|---|---|---|---|
| 1 | Observable spec: pump spectrum, polarization, probe windows, IRF, time zero, the experiment's processing | written and restated to the experimentalists → ask, don't guess | [best_practice_workflow.md](../best_practice_workflow.md) |
| 2 | Build + smoke tests of OpenMolcas / SHARC (patched 4.1) | `test/standard` 000/003; SHARC keyword test → rebuild / patch | openmolcas, sharc |
| 3 | Heavy atom: atomic SOC splitting | within ~10 % of experiment → change basis/Hamiltonian (no ECP + AMFI) | [method_selection.md](../method_selection.md) |
| 4 | SCF + active space by computed character; S0 optimisation + parallel numerical Hessian | every intended orbital present → rebuild the space | openmolcas |
| 5 | FC states through SHARC_MOLCAS with the dynamics settings, plus one step's timing | bright states where the band is; t_step measured → cost sheet | sharc |
| 6 | Wigner ensemble (~200 geometries): UV band vs the measured cross section | band-shape fit above a pre-set R² → pump shift δ; else revisit the level | [benchmarking_and_smoke_tests.md](../benchmarking_and_smoke_tests.md) |
| 7 | Ground-state probe vs the measured pump-off spectrum (on the ensemble) | shift + width fit → the probe model | xray-spectroscopy |
| 8 | State set from the pump window; launch type | pump-window populations computed; coherent launch only if the bandwidth spans the state spacing | [lessons_learnt.md](../lessons_learnt.md) |
| 9 | Rehearsal / smoke: one fully checked trajectory + 3–4 short ones from different classes | step 0 = IC single point; step 0→1 overlaps; energy; no state leaves the manifold; probe mapping → fix before the ensemble | §C of benchmarking |
| 10 | Pre-registered stop/hand-off policies (solution switches, ground-state continuation) | written before production | [blind_prediction_protocol.md](../blind_prediction_protocol.md) |
| 11 | Production: importance-sampled ICs, N_eff ~30; energy guard; interim observables | N(t) shown; per-time and fixed-set averages agree | sharc |
| 12 | Analysis: decompositions < 2 %, labels by computable physics, same-window fits | [lessons_learnt.md](../lessons_learnt.md) |

## Validated defaults
- SO-XMS-CASPT2/ANO-RCC-VDZP (DKH2 + AMFI), IPEA 0, imaginary shift 0.3, RICD 10⁻⁴; `MKL_NUM_THREADS=1`, OpenMP N.
  - Valence active space by computed character: the orbitals of the pumped excitation + σ/σ* of the bond that breaks; enough singlets and triplets to cover the pump band and every state the dissociation curves cross (5 singlets + 4 triplets = 17 SO states in production); all electrons, no symmetry in the calculations (point-group labels for analysis only).
  - Forces: analytic XMS-CASPT2 gradients of all 9 spin-free states (MCLR + ALASKA), in parallel.
- Couplings from step-to-step overlaps (RASSI `STOVERLAPS`); `grad_all` for ≲ 10 spin-free states.
- `surf sharc`, 0.2 fs, 25 substeps, `nogradcorrect`, `ekincorrect parallel_enac`, EDC 0.1; the patched SHARC 4.1.
- Probe along trajectories: CI-only bridge + core-hole RAS with `EJOB` RASSI per snapshot (xray-spectroscopy).

## Measured costs
- SO-XMS-CASPT2 with a small valence active space, 5 S + 4 T: one analytic gradient ~100 s, one single point ~90 s.
- 30 trajectories × 1 ps on 16 cores each (Example C); per-snapshot K-edge RASSI ~1 + 3 min on 8 cores.

## Approximations to state in METHOD.md (SO-XMS-CASPT2 surface hopping + core-level probe, Nov 2026)
- **Basis:** double-ζ with no diffuse functions, so core-Rydberg finals are missing at the probed K-edge.
- **Core states:** RASSCF level with one energy shift; IPEA 0.
- **Valence:** a limited set of valence states (covers the pump band); some product channels are only within the active space.
- **Dynamics:** classical nuclei from a harmonic Wigner distribution; EDC; SO-basis forces without the NAC term; impulsive pump and probe.
- **Statistics:** a single smoke-test trajectory has one orientation; quantitative comparisons need the weighted ensemble with the experiment's polarization.

## Failures already seen (→ the code skill holds the remedy)
SHARC 4.1 uninitialised controls (no hops, hangs) and dipoles dropped at restarts; step-0 "samestep" restart
double-applying phases; CASSCF solution switches inside an SA set; MCLR non-convergence late in trajectories; analysis
jobs chained `afterok` on the dynamics hiding running work; time-step errors at hops; RASSI "orbital spaces too
dissimilar" in a step overlap. → [sharc](../../../sharc/SKILL.md), [openmolcas](../../../openmolcas/SKILL.md),
[lessons_learnt.md](../lessons_learnt.md).
