# L-edges, RIXS and partial-fluorescence yield (PFY)

The K-edge recipe ([kedge_along_trajectories.md](kedge_along_trajectories.md)) carries over to L-edges; what changes is the
core orbital set (2s or three 2p), spin-orbit coupling in the core, per-edge lifetimes, and often the detection (PFY, total
electron yield, RIXS). Evidence: a hydrated transition-metal anion at the metal L-edges (static XAS, RIXS, PFY) and a
thio-nucleobase at the S L1 and L2,3 edges along trajectories (Nov 2026). Tags as in SKILL.md. The OpenMolcas inputs
(partition, HEXS per irrep, SUPSYM locks, core gates) are in
[../../openmolcas/references/core_hole_states.md](../../openmolcas/references/core_hole_states.md).

## 1. The model [validated 21–22 Nov 2026, a hydrated transition-metal anion project; recipe after the published RAS-RIXS literature]
- **Replicate the published partition first** (same geometry, basis, active space, imaginary shift, broadening), then change
  one thing at a time. A difference to a published spectrum is then interpretable.
- **One partition for every state** (so RASSI can combine valence and core):
  - RAS1 = the three metal 2p (or the ligand-atom 2s / 2p for an L1 / L2,3 edge), **at most one hole**;
  - RAS2 = the metal d shell plus the ligand σ-donor / π-acceptor orbitals that the observable needs;
  - RAS3 = virtuals chosen by character (kedge_along_trajectories.md, "probe virtuals").
- **Valence states:** CI-only in common orbitals, per irrep. **Core states:** HEXS per irrep (core irreps differ from the
  valence ones in centrosymmetric point groups), either relaxed (SA-RASSCF per irrep with the core locked by SUPSYM) or CI-only.
- **Spin-orbit:** RASSI-SO over valence + core (AMFI, DKH2, all-electron basis), or for 2p edges of light atoms the spin-free
  probe + atomic 2p SO model (kedge_along_trajectories.md; statistical 2/3 : 1/3 at the atomic splitting).
- **Relaxed vs CI-only core: test both and decide by the ground-state gate.** For a metal L3 edge and for an S L1 edge the
  CI-only (frozen) core gave better splittings and intensity ratios than the relaxed one, despite a larger absolute shift; for
  a carbon K-edge relaxed was better. It is case-specific. [validated 21 Nov 2026, two projects]
- **Gate every core block at every level (RASSCF and PT2) before RASSI:** RAS1 orbital energies deep (e.g. < −20 Eh for a 3d
  metal 2p), exactly one hole per root, the lowest core root hundreds of eV above the ground state. What happened: a PT2 stage
  restarted from another orbital file kept the SUPSYM indices of the old orbital order; 7 of 8 core blocks silently became
  valence states (lowest root a few eV above S₀) and ~1.5k core-h ran before an audit caught it. Index-based keywords refer to
  the orbital file actually read (openmolcas core_hole_states.md). [validated 22 Nov 2026]
- **Dynamic correlation:** RASSCF overestimates ligand-field-type splittings (e.g. 2p→t2g vs 2p→eg) and misses
  ligand-π*-derived features; a (X)MS-RASPT2 stage is the usual next step [literature: the RAS-PT2 L-edge literature;
  general guidance]. Budget its XMS coupling per state pair (openmolcas methods_soc_and_benchmarks.md).

## 2. Lifetimes and broadening per edge [literature: Campbell & Papp 2001]
- Use one Lorentzian width **per edge**: L3 is the narrowest; L2 is broader (extra L2 → L3 Coster–Kronig decay); L1 (2s) is
  much broader still (L1 → L2,3 Coster–Kronig). Take the widths from atomic tables (Campbell & Papp 2001) or from the published
  model you replicate, and state them. A single K-edge-style width for all L sub-shells is wrong.
- RIXS adds a Gaussian for the incident bandwidth, one for the spectrometer (loss axis) and, if used, an inhomogeneous one;
  give all three.

## 3. Calibration [validated 21 Nov 2026, both projects]
- All files keep **raw, unshifted energies**.
- **One global rigid shift per edge × core model × basis × Hamiltonian**, set on the **first pre-edge ground-state feature with
  f ≥ 0.3·max** in the *same projection* as the measurement (PFY on PFY, absorption on absorption). Fixed once, **never refitted
  for excited states, conformers, geometries or times**. What happened: a routine that aligned the strongest S₀ line instead
  picked the second band and shifted a whole edge by several eV.
- **Resonances and ionisation edges get separate shifts:** resonances from the measured static XAS, edges from the measured
  ground-state XPS (core binding energy). In a small test molecule the RASSCF errors of lines and of IPs differed by eV, so one
  shift cannot serve both. The same two numbers are used for every state, geometry and time.
- A bridge run on a different Hamiltonian from the static probe (e.g. no DKH, as in the dynamics) gets its own shift.

## 4. Probe windows on an ionisation edge (total-electron-yield detection) [validated 20–22 Nov 2026, a thio-nucleobase project]
- **Total electron yield (TEY) also counts above-IP ionisation.** A measured bleach sitting at the core IP is not only a bound
  resonance: the forward model needs **state-specific core-ionisation edges** — the (N−1)-electron core-hole cation energies and
  the Dyson norms (RASSI `DYSO`) for each valence state — next to the bound lines.
- Test the alternative explicitly (an excited-state core binding-energy shift vs a "2p → Rydberg" resonance assignment), with
  measured TR-XPS if it exists.
- **A coarse probe bandwidth** (an eV or more) **cannot separate lines a few tenths of an eV apart.** State which state
  populations each window actually tracks, and remember that a window can rise from geometry change before any population
  transfer. [validated 22 Nov 2026]

## 5. RIXS: coherent Kramers–Heisenberg [validated 21 Nov 2026, a hydrated transition-metal anion project; theory: literature, Gel'mukhanov & Ågren 1999]
- **Amplitude** from initial state i to final valence state f through all core SO states n:
  F_fi(ω) = Σ_n ⟨f|D|n⟩⟨n|D|i⟩ / (ω − (E_n − E_i) + iΓ_n/2), a 3×3 tensor per (f, ω); loss = E_f − E_i.
- **Rotational average, analytic, for any pair of real linear polarisations** with c = e·e′ (general derivation, checked):
  ⟨|e′·F·e|²⟩ = (1/30)[(3c² − 1)(|Tr F|² + Σ_ab F_ab F_ba*) + (4 − 2c²) Σ_ab |F_ab|²].
  - Default geometry: horizontal 90° scattering, π-polarised incident beam, both outgoing polarisations summed. Then e lies
    along k′, so both outgoing polarisations have c = 0 (depolarised channel only). State the geometry in every caption.
- **Compute the incoherent variant too** (Σ_n of the squared single-n terms) to measure the interference. Pre-register a
  threshold (we used 15 % of the map maximum in the regions of interest): above it, coherent KH is required, also along
  trajectories. In the validated case the interference exceeded the threshold, so the incoherent sum often used in the
  literature would not have been adequate.
- **Cuts at the measured incident energies** after the single global shift, not at the computed resonance maxima; show the
  own-resonance cut dashed if useful.
- **Enough intermediate states:** a convergence run with ~25 % more core roots per irrep must change the region of interest by
  ≤ 5 % (map norm).
  - **Compute the metric before writing a verdict** [validated 25 Nov 2026, a hydrated transition-metal anion project].
    - What happened: a cost-sized first guess of 30 doublets + 24 quartets per dipole-active block (624 core SO states) was 4–5× below the published calculation's state count.
    - Both it and a 2× run lacked a feature of the measured map, and the verdict "not a root-count artifact" was written from that.
    - The registered metric, computed later: 2× vs 1× changed the map ~30 % overall and ~90 % around that feature, and flipped the dominant loss of the cut through it.
    - The 1× core manifold thinned out ~1 eV above the feature: the state density per eV fell ~4×.
    - **Outcome at 4×** [validated 27 Nov 2026] (the published count): 4× vs 2× changed the map 12 % overall and 8 % around the feature. That still fails ≤ 5 %, but it is converging (31 % → 12 %). The feature was still absent, so only now is "not a root-count artifact" backed by the metric. What still moved was a first-peak intensity (0.31 → 0.39 of the main peak, measured 0.52) and the global calibration shift (−4.2 → −3.7 → −3.2 eV, the published one −3.3 eV).
    - Keep the metric as a script, not an inline snippet, so the next comparison uses the identical definition (alignment, grid, windows).
  - **Rules:**
    - match the reference calculation's state count, or show convergence by the metric;
    - histogram the core SO energies, and require a flat density ≥ 2–3 eV above the highest feature you interpret;
    - quote a cut whose dominant loss moves with the root count as root-sensitive.
  - **Cost seen** (XMS-RASPT2, 30 → 60 core roots per block): RASSCF 9–25 min; CASPT2 0.7 → 1.5–4 h per block, RASSI ×3. At 120/96 roots, the relaxed-core RASSCF alone took ~25 min per macro-iteration, against 0.2–2 min at 60/48. CASPT2 at 120/96 took 3.7–6.6 h per block with MKL 1, and the 992-state SO-RASSI (EJOB) took 1.6 h with MKL 1.

### 5b. Small environment effects: show the difference, not two maps [validated 4 Dec 2026, a hydrated transition-metal anion project]
- **What happened:** the solvated-snapshot RIXS map (three snapshots) and the bare-ion map looked identical side by side,
  and the user read it as a missing solvent model. The effect was real but small: the difference stayed ≤ 0.065 of the
  map maximum (rms 0.007; snapshot spread 0.002). Loss positions moved by −190 to +60 meV depending on the feature, and a
  rigid −24 meV shift explained none of it.
- **Rules:**
  - plot liquid − bare on the same calibrated axes (diverging colour map, symmetric limits), with cuts at the measured
    incident energies;
  - quantify the loss shifts per feature and the snapshot spread, and say what a rigid shift explains;
  - state in the caption why the effect is small (here: weak electrostatic perturbation of a metal-centred spectrum;
    no explicit charge transfer to the solvent in the model).

## 6. PFY [validated 21 Nov 2026]
- PFY = the RIXS map integrated over the experiment's emission/loss window (say which, e.g. "PFY, loss a–b eV"). It is not
  the absorption: keep it separate and label any total-absorption curve as such.
- Compare PFY only with PFY. If the experiment's PFY window is not stated, integrate over all losses, say so, and test the
  sensitivity to the window.

## 7. A pre-registered static benchmark (template) [validated 21–22 Nov 2026]
Fix these before the first production spectrum, and never move them afterwards (a FAIL is reported, not re-defined):
1. peak positions after the one shift (each within a stated tolerance, e.g. ±0.5 eV) and the gap between the first two features;
2. a peak-height ratio within ±30 % of the digitised measurement;
3. the L3–L2 centroid separation within ±0.5 eV;
4. RIXS loss peaks at the named incident energies;
5. coherent vs incoherent difference (section 5);
6. core-root convergence (section 5).
- If 1–4 fail at RASSCF, the PT2 stage is next; nothing is tuned against the transient data.
- Report a gate table per model (relaxed / CI-only / PT2): criterion, measured, computed, verdict.

## References
- J. L. Campbell, T. Papp, "Widths of the atomic K–N7 levels," *At. Data Nucl. Data Tables* **77**, 1–56 (2001). [doi:10.1006/adnd.2000.0848](https://doi.org/10.1006/adnd.2000.0848) (verified against Crossref, 23 Nov 2026)
- F. Gel'mukhanov, H. Ågren, "Resonant X-ray Raman scattering," *Phys. Rep.* **312**, 87–330 (1999). [doi:10.1016/S0370-1573(99)00003-4](https://doi.org/10.1016/S0370-1573%2899%2900003-4) (wavepacket RIXS: ../../mctdh/references/vibronic_models_for_core_excitation.md §4)
