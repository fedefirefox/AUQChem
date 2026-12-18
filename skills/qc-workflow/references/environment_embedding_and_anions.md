# Solvated systems, embedding and the electron binding of multiply charged anions

Use this when the measured system is in solution (or any environment), and above all when the solute is a multiply
charged anion. It is distilled from a hydrated transition-metal anion project (Nov 2026: static valence, L-edge XAS
and RIXS of the liquid; a dynamics pilot prepared). Method-level lessons only; numbers are generic or method costs.
Tags as in the README.

## 1. The electron-binding gate comes first
**What happened.** The bare anion was unbound by several eV at the DFT level (VDE < 0: the extra electron is held
only by the Coulomb barrier). Explicit-water clusters of up to a dozen waters were still unbound or bound by much
less than the pump photon energy, so the pumped charge-transfer states of every cluster model were metastable
resonances inside the detachment continuum. A compact basis hid this (bound-looking states); a diffuse basis exposed
the pseudo-continuum. Only a bulk electrostatic environment from an equilibrated liquid bound the electron well
above the pump energy. [validated 20–21 Nov 2026, a hydrated transition-metal anion project]

**The rule (before any spectrum or dynamics of an anion):**
- [ ] Compute the vertical detachment energy, VDE = E(N−1 electrons) − E(N electrons) at the anion geometry, for every
  candidate model (bare, clusters, embedded), with and without diffuse functions.
- [ ] **Pass:** VDE(model) > E(pumped band) + a margin (0.5 eV was used). If 0 < VDE < E(pump), the pump region is a
  resonance: change the embedding, don't force it. Write the criterion down before the numbers exist.
- [ ] Check for continuum-like states below the pump energy: particle ⟨r²⟩ or spread of each excited state ("DIFFUSE"
  flag), and the band position change from a compact to a diffuse basis (≤ 0.2 eV used as the pass).
- [ ] **Use the bare ion as a diagnostic only.** States and spin gaps of an unbound anion are not physical: an SCF on a
  higher spin state of the unbound ion collapsed onto a detached or diffuse configuration and gave a spin gap of the
  wrong sign. [validated 21 Nov 2026, same project]
- [ ] Report the binding of the final model as "sign and scale": point charges carry no Pauli repulsion, so a bulk
  point-charge bath overbinds.

## 2. The model ladder for a solvated solute
| Model | Use | Known limits |
|---|---|---|
| Bare solute (gas phase) | diagnostic; the reference for Δ-corrections (§3) | an anion can be unbound; no solvent shift |
| Explicit-solvent cluster, QM solvent | binding and first-shell effects | small clusters may not bind a multiply charged anion; conformer spread (carry several) |
| Same cluster, solvent as point charges | cheap screen | in a small cluster point charges *underbind* relative to QM solvent (no polarisation, no charge transfer to the solvent); test the QM − MM VDE difference (0.5 eV was the limit used) |
| Bulk point-charge bath from equilibrated MD snapshots (~10³ solvent molecules + counter-ions) | the production environment for spectra | overbinds a little (no Pauli repulsion); the solute is frozen in the MD unless sampled |
| Continuum solvation (PCM) | the cheap cross-check | no specific hydrogen bonds |
| Polarisable embedding | when the QM/MM gate fails | cost, availability in the dynamics interface |

## 3. Embedding practice [validated 21–23 Nov 2026, same project, unless tagged]
- **Counter-ions.** With explicit, mobile counter-ions in the MD box, the number inside the embedding cutoff varies
  per snapshot, and with it the net charge of the embedded region. Report the counter-ion count inside the cutoff and
  the cutoff dependence of the VDE and the band positions; the qualitative conclusion ("bound above the pump") can be
  robust while the absolute VDE is cutoff-dependent.
- **Frozen-solute MD gives solvent-only band widths.** If the solute is rigid in the MD, the snapshot spread is the
  solvent's only. Add solute vibrational (Wigner) sampling on top of the solvent snapshots; it also gives the
  trajectory initial conditions.
- **Point charges in every module** of the electronic-structure chain (integrals, SCF, CASSCF/RASSCF, PT2, RASSI), and
  the same environment for the valence and the core states.
- **Δ-correction for the expensive level.** Run the environment effect at one affordable level: Δ = (embedded −
  bare) at identical settings, on a few snapshots, and add it to the high-level bare-solute result. **Escalate** (one
  snapshot at the full level) if any feature moves by more than 0.2 eV. The same embedded chain serves later as the
  per-geometry probe for the dynamics.
- **QM/MM dynamics (SHARC_QMMM, subtractive scheme):** the QM atoms must carry zero MM charges in the force-field
  topology, otherwise the solute–solvent electrostatics are counted twice (Lennard-Jones and bonded terms stay).
  Finite-difference-test the point-charge gradients before any trajectory (a 1 % check passed in a pilot). → [sharc](../../sharc/SKILL.md)
  [validated 20 Nov 2026 for the gradient test; the full QM/MM smoke test not yet run]
- **DFT/UKS screening in an environment:** SCF solutions of open-shell ions are not unique (reruns landed up to ~0.1–0.2 eV
  higher). Run a stability analysis and keep the lowest solution; give every task variant its own checkpoint and
  scratch names. → [pyscf](../../pyscf/SKILL.md)

## 3b. An explicit QM first shell inside the point-charge bath [validated 18 Dec 2026, same project: SCF, binding and orbital gates on one snapshot; RASSCF and the spectra pending]
The test of whether point charges are enough: the solute plus every solvent molecule H-bonded to it (here H···acceptor < 2.4 Å:
17–22 waters, mean 19, ~3.2 per acceptor atom) in the QM region, the rest of the same MD sphere as point charges.
- **Matched pair per snapshot.** The same snapshot, chain, roots, thresholds and orbital-selection rules as the
  point-charge run; the only change is that the shell's charges become QM atoms. Check that the removed charges are
  exactly the shell atoms (net charge 0) and regenerate the point-charge input byte-identical from the same tools.
- **Binding gate at no extra cost: the Koopmans HOMO of the SCF that runs anyway.** The closed-shell (N+1-electron)
  reference had its HOMO at −7.33 eV with the QM shell against −6.48 eV with point charges: the QM shell binds the extra
  electron more, as the small clusters had predicted (§1, QM vs point-charge waters). Pass: HOMO below −(pump + 0.5 eV)
  and within 1.5 eV of the point-charge twin. The explicit DFT VDE (300–600 core-h per snapshot at this size) was
  waived with that written reason (Principle 3).
- **Canonical virtuals of the solute mix with the solvent's.** The metal eg* (σ*) virtuals lie in the same energy range
  as the water virtuals (0.45–0.6 Eₕ): the eg* character was spread over ~10 near-degenerate canonical orbitals
  (0.06–0.22 metal eg each, 55–78 % water), and every population-based active-orbital pick failed (best pair 0.22 / 0.18
  against 0.51 / 0.49 in the point-charge twin; donors, t2g, σ and ligand π* were unaffected). Canonical virtuals inside a
  near-degenerate band are arbitrary. Fix: a unitary rotation among the low virtuals that carry the target character
  (here 32 with metal eg > 0.01 below 1 Eₕ; π* not touched), keeping the 2 eigenvectors of the symmetrized Mulliken
  eg form and semi-canonicalizing the rest: eg* 0.70 / 0.69 with 2 % water. Occupied orbitals stay bit-identical (same
  determinant, energy, density), so only the starting guess changes; keep the canonical copy, and judge the converged
  active space by its character against the point-charge twin and by its solvent share (≤ 0.15 per orbital used here).
  The selection gates stopped both chains within 5 s; no compute was lost.
- **Selection windows scale with the solvent.** "The 30 highest occupied / 40 lowest virtuals" holds ~95 more occupied
  orbitals (38 water lone pairs near the top) and many low solvent virtuals with 19 waters: widen to 30 + 5 / 40 + 4
  per molecule, with an energy cap (1.5 Eₕ) so a wide window never reaches the metal 3d′ shell (~2 Eₕ). On the
  point-charge twins the widened windows reproduced the delivered picks exactly.
- **Cost scales with the basis and the inactive space, not with the CI.** Solute ANO-RCC-VTZP + water VDZP: 873 vs 419
  basis functions, 135 vs 40 inactive orbitals: SEWARD 53 min, SCF 18.6 vs 1.6 min per iteration (11.6×), 26 iterations,
  8.8 h / 141 core-h on 16 cores for one snapshot. Pre-launch estimates of the factor ranged 9–30×: time one SCF before
  submitting the others. The CI-only steps scale little (CSF count unchanged).
- **The dynamics cannot carry the QM shell on the fly** (one point-charge XMS-RASPT2 point took ~12 h): it enters as a
  calibration of the moving point-charge solvent model (sharc keywords_and_lvc_tests.md "LVC/MM"), from paired
  QM-shell vs point-charge quantities fixed in code before the QM-shell numbers existed (lessons_learnt.md).

## 4. Electronic-structure choices for charge-transfer bands in solution
- **TDDFT on charge-transfer bands is qualitative.** The functional dependence of the pumped band exceeded 0.5 eV
  (hybrid vs range-separated), and the solvent did not remove it. A functional that "agrees" can do so by error
  cancellation. Multireference results decide which states exist; TDDFT/TDA is the cheap screen and the simplest
  theory shown next to them. [validated 21–22 Nov 2026, same project]
- **The state average must contain the charge-transfer states.** In a metal complex the ligand-to-metal CT states lie
  above all d–d states; an SA without them converged to states with zero CT weight. Gate the state average on the CT
  character weight. → [openmolcas](../../openmolcas/SKILL.md) (active space, RAS restrictions)
- **One graphical shift at most** in valence figures, labelled, with the unshifted curve shown; the pump of the
  dynamics is placed on the model's own band (the same band and relative position as in the experiment), never from a
  shifted model. → [agent_conduct_checklist.md](agent_conduct_checklist.md) §4

## 5. Pump and dynamics in solution
- The pump excites the same band in the model as in the experiment, at the same position within that band
  (E_pump(model) = E_band(model) + (E_pump(exp) − E_band(exp))); pumping at the band centre is a labelled variant.
- A narrow-band pump on an inhomogeneously broadened band selects the resonant solvent configurations: the excited
  ensemble is weighted per geometry and state by f · S_pump(E) · ⟨(μ̂·ê)²⟩. A pulse whose bandwidth spans the state
  spacing gives a coherent multi-state launch; otherwise start from single states ([sharc](../../sharc/SKILL.md)
  initial conditions). [general guidance, 22 Nov 2026]
- X-ray observables of the solute (L-edge, RIXS, PFY): [xray-spectroscopy ledge_rixs_pfy.md](../../xray-spectroscopy/references/ledge_rixs_pfy.md).
