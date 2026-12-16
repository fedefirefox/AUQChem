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
