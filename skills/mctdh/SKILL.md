---
name: mctdh
description: Wavepacket quantum dynamics with MCTDH-type methods - open engines by default (exact grids, Renormalizer TDVP-MPS; validated) or MCTDH, ML-MCTDH, vMCG and DD-vMCG with the Heidelberg MCTDH package / Quantics if you have them - on linear/quadratic vibronic-coupling (LVC/QVC) models built from OpenMolcas/RASSI data, including spin-orbit coupling and core-excited states with core-hole (Auger) decay. Covers when wavepackets beat surface hopping (few strongly coupled modes, electronic coherence and interference, few-fs core-hole lifetimes, vibronic X-ray absorption, transient XAS, RIXS), how to parametrize the model (energies, gradients, overlap-based couplings, SOC, a separate core block, transition dipoles, lifetime widths), validation against SHARC on the same Hamiltonian and convergence in SPFs and grids, packages and S3DF setup, and a staged plan with smoke tests. Also sub-fs core-hole coherence between core-excited states on different atoms (quantum beats, electronic purity, decoherence by nuclear motion and Auger decay) and their TR-XPS probe (explicit pump, ground-state XPS background, two-centre visibility, lab-frame detection cones). Bundled tools: an ML-MCTDH engine of our own (Heidelberg scheme from the literature) with automatic trees, LVC stencil, exact core-hole grid, sum-of-products fit, Renormalizer TDVP-MPS driver, TR-XPS signal with its detection layer, and a vibronic-model toolkit (Heidelberg operator-file parser with a spectral-moment build gate, an exact HO-DVR propagator, a compact multi-set MCTDH of our own with VMF and CMF integrators, Renormalizer MPS and tree-tensor-network / ML-MCTDH-format drivers). Validated on two published cases with open codes: the N2O core-hole coherence and the classic 4-mode pyrazine S2/S1 conical-intersection benchmark (exact, own MCTDH, MPS and tree TN against published MCTDH/ML-MCTDH populations, autocorrelations and spectra), plus 24-mode pyrazine runs (tree TN, MPS, own MCTDH) against the published ML-MCTDH reference with their convergence stated; the Heidelberg package itself not yet run here. Use it when planning or checking any quantum-dynamics or vibronic-spectrum calculation, or to benchmark a wavepacket engine.
---
# MCTDH and vibronic-coupling models: wavepacket dynamics for valence and core-excited states

**Status:** validated on two published cases with free, open engines (below; for 24-mode pyrazine: results with their stated convergence, not a closed gate); the Heidelberg MCTDH package and Quantics (both distributed on request, not open source) are optional and not yet run here. An ML-MCTDH engine of our own (`scripts/ml_mctdh.py`, the Heidelberg scheme rebuilt from the literature) is validated on 4-mode pyrazine; on 24 modes its ML-8 matches the published ML-8 about as closely as two published runs match each other: [references/ml_mctdh.md](references/ml_mctdh.md). Every statement is tagged:
- **[validated <date, case>]**: held in a real run;
- **[literature]**: recommended or shown in published work (citations in `references/`);
- **[general guidance]**: our judgement or the program documentation, still untested here. Promote a statement to [validated <date, case>] only after it holds in a real run (see the tree README).

**First validation case (done, 18 Nov 2026):** the published N₂O core-hole coherence with nuclear motion (Rodríguez-Cuenca 2024), using open codes only (OpenMolcas + an exact grid + Renormalizer as the MCTDH-type engine). An explicit 300-as pump and the TR-XPS probe were added afterwards, with Dyson orbitals + partial Coulomb waves for the photoelectrons.
- **Results:**
  - stretch purity within 0.02–0.05 of the published curve;
  - bend within 0.03, from the in-plane Renner–Teller component;
  - Renormalizer = exact grid within 2×10⁻³ on the real surface.
- **Validated:** smoke tests T4 and T7–T10, the LVC stencil estimate, the core-excited-PES QC gates, and the bend lesson.
- Statements tagged [validated 18 Nov 2026] come from this case; everything else is still literature/general guidance.

**Second validation case (4 modes done, 14 Dec 2026; 24 modes: results with stated convergence, 15 Dec 2026):** the pyrazine S2/S1 conical intersection, 4- and 24-mode models of
Raab 1999 (Heidelberg operators `pyr4+.op` / `pyr24+.op`), run with an exact propagator, an MCTDH written from the
guide's equations, Renormalizer MPS and Renormalizer tree tensor networks → [references/benchmark_pyrazine.md](references/benchmark_pyrazine.md);
worked example with prompts and checks: [examples/pyrazine_conical_intersection](../../examples/pyrazine_conical_intersection/README.md)
(dynamics on the published model Hamiltonian; no electronic-structure step).
- **4 modes:** exact (2.3 × 10⁶ amplitudes) vs the MCTDH reference populations shipped with Renormalizer 3.5 × 10⁻³ and vs a
  published ML-MCTDH 1.9 × 10⁻³; our MCTDH at SPF (12,12,8,6) = exact to 9 × 10⁻⁵ in 143 s on one core.
- **24 modes:** the tree TN (ML-MCTDH format) reproduces the published ML-MCTDH autocorrelation to 0.004–0.010 over 20–70 fs (within the range of the published MCTDH-3 and ML-7 runs) and 0.007–0.020 over 70–150 fs (from ML-7 level to slightly worse than MCTDH-3), about MCTDH-3 quality within our own uncertainty, in 1–4 h on one core; the measured S2 band to 4.4–4.6 % after one shift; the bond-dimension ladder is not converged at M = 48 (reference file).
- Statements tagged [validated 14 Dec 2026] come from the 4-mode case; 24-mode statements carry [run 15 Dec 2026] with their convergence status.

**Acronyms:**
- **MCTDH**: multiconfiguration time-dependent Hartree; **ML-**: multilayer.
- **SPF**: single-particle function.
- **(DD-)vMCG**: (direct-dynamics) variational multiconfigurational Gaussians.
- **LVC/QVC**: linear/quadratic vibronic coupling.
- **κ, λ, γ, η**: intrastate gradient, interstate coupling, quadratic and SOC constants.
- **Γ**: core-hole lifetime width (FWHM).
- **SH**: surface hopping.

## When to use / when not
- **Use MCTDH / ML-MCTDH** when the physics sits in a model Hamiltonian:
  - a handful of electronic states coupled through a few strongly active modes (standard MCTDH: about 4–12 degrees of freedom; ML-MCTDH: tens to hundreds) [literature];
  - electronic coherence and nuclear interference matter for the observable, e.g. coherent probes, quantum beats, coherent population oscillations [literature];
  - **core-excited states**, whose few-fs lifetimes (Auger decay) compete with nuclear motion: vibronic K-edge spectra, transient XAS beyond the short-time ("Lorentzian") limit, RIXS and resonant Auger [literature];
  - **coherent superpositions of core-excited states on different atoms** (site-to-site beats with a ~1 fs period from a broadband attosecond X-ray pulse) and their decoherence by nuclear motion and Auger decay → [references §4](references/vibronic_models_for_core_excitation.md) [literature: Rodríguez-Cuenca 2024];
  - a quantum reference for surface-hopping settings on the *same* LVC model [literature].
- **Use DD-vMCG** when no global model is possible but quantum nuclei are still needed: potentials are computed on the fly, and Quantics lists Molcas among its DD-vMCG electronic-structure programs [literature; general guidance].
- **Do not use an LVC/QVC model** for large-amplitude chemistry (bond fission, ring opening, roaming, long-time hot ground-state dynamics): harmonic diabats cannot dissociate.
  - Use SH or multiple spawning on the fly ([sharc](../sharc/SKILL.md)), DD-vMCG, or add anharmonic/dissociative terms along that coordinate and validate them [literature; general guidance].
- **Not here:**
  - the OpenMolcas inputs: [openmolcas](../openmolcas/SKILL.md);
  - X-ray observables along trajectories: [xray-spectroscopy](../xray-spectroscopy/SKILL.md);
  - the overall method choice: [qc-workflow](../qc-workflow/SKILL.md).

## Golden rules
1. **Compare dynamics methods on the same Hamiltonian.** Run SHARC (SHARC_LVC) and MCTDH on one LVC model before you interpret any SH-vs-quantum difference. Otherwise model error and method error mix. [literature: Plasser 2019; Gómez 2019; Xie 2019; Zobel 2021]
2. **Model first, propagate second.** An LVC/QVC model must pass three checks before any dynamics:
   - it reproduces ab initio cuts along every active mode;
   - it reproduces the SOC splittings;
   - it reproduces the static (ground-state) spectrum.
   The dynamics can never be better than the model. [general guidance]
3. **Phases decide the sign of λ.** Overlap-based couplings need a consistent phase convention across all displacements, and enough numerical precision. Spurious couplings change the dynamics. [literature: Farkhutdinova 2025; Fumanal 2018]
   - Check: |S_ii|² ≥ 0.5 for every displaced state; SHARC's script flags violations. [general guidance]
4. **Respect symmetry.**
   - κ is non-zero only for totally symmetric modes, and λ only for modes contained in Γ_n ⊗ Γ_m.
   - A non-zero symmetry-forbidden parameter is numerical noise or a phase error. [literature: Köppel 1984]
5. **The core-excited states are a separate block,** coupled to the valence block only through the probe transition dipole.
   - **Equivalent atoms:** use localized core holes, which removes the strong g/u pair coupling, or keep both members of the pair with their antisymmetric-mode coupling. [literature: Köppel 1997; Domcke & Cederbaum 1977]
6. **Core-hole decay is a constant imaginary term −iΓ/2 on each core diabat** (local approximation).
   - **Use molecular widths:** they are larger than atomic ones (methane ≈ 1.7 × the C atom). [literature: Coville & Thomas 1991]
   - **Same Γ for all core states, no coupling back to the valence block:** damping the correlation function is equivalent. With MCTDH's `autospec`, iexp = 1, τ[fs] = 1.32/Γ[eV]. [general guidance from the MCTDH documentation]
7. **Do not assume the short-time limit for transient XAS.** Neglecting nuclear motion after the probe reproduces the populations but loses vibronic features, even for N 1s lifetimes. [literature: Freibert 2021]
8. **Convergence is part of the result.** Report:
   - SPF numbers, mode combinations and primitive grids;
   - the smallest natural populations, the edge grid populations and the integrator tolerances.
   [literature: Beck 2000; general guidance]
9. **Keep the electronic structure consistent.** Take the frequencies/modes, κ, λ, SOC and dipoles from one method, or document every mix. The electronic structure usually controls the answer more than the dynamics algorithm does. [literature: Janoš & Slavíček 2023]

## Standard procedure (gates in **bold**)
1. **Decide** (with [qc-workflow](../qc-workflow/SKILL.md); the engine by system size: [choosing_an_engine.md](references/choosing_an_engine.md)): which observable needs wavepackets? Write the expected physics down (states, active modes, timescales, the lifetime-limited probe).
   - **Gate:** a stated reason SH is insufficient, or a stated SH-calibration goal.
2. **Install and smoke-test the engine** → [packages_and_setup.md](references/packages_and_setup.md) (what to install per engine: [choosing_an_engine.md](references/choosing_an_engine.md) §4):
   - default (free): `scripts/setup_dynamics_env.sh` (Renormalizer + exact grid + our MCTDH and ML-MCTDH; runs every self-test, incl. the 4-mode pyrazine test T4, the analytic test T9 and the ML-MCTDH checks);
   - with the Heidelberg MCTDH package or Quantics: build on the target node type, run its automatic (Elk) tests and the shipped 4-mode pyrazine model, plus the analytic displaced-oscillator test.
   - **Gate:** published populations/spectrum reproduced; analytic Poisson progression and Lorentzian width reproduced.
   - For a new engine or operator builder: the pyrazine benchmark ([benchmark_pyrazine.md](references/benchmark_pyrazine.md)): the spectral-moment build gate, the full-SPF limit = exact, then 4-mode populations vs exact and the published curves (minutes on one core). [validated 14 Dec 2026]
3. **Reference data at the ground-state minimum** (OpenMolcas, same level as the dynamics):
   - frequencies and normal modes;
   - vertical energies, gradients, SOC, transition dipoles;
   - state characters and symmetry labels.
   - **Gate:** frequencies vs experiment; vertical energies vs the UV band (see qc-workflow benchmarks).
4. **Valence LVC/QVC parametrization**: κ from gradients, λ from overlaps at ±δQ (or NACs, or fits to adiabatic energies), γ from 5-point stencils, η from RASSI-SO → [vibronic_models_for_core_excitation.md](references/vibronic_models_for_core_excitation.md) §2.
   - **Gate:** model energies within ~0.1 eV of ab initio cuts along each active mode up to |Q| ≈ 2; symmetry-forbidden parameters ≈ 0.
5. **SH on the model + mode/state reduction**: SHARC_LVC on the full model, then shrink the active space until the populations change. This is the SH ↔ MCTDH feedback loop. [literature: Gómez 2019]
   - **Gate:** a reduced model whose SH populations match the full model.
6. **MCTDH (ML-MCTDH) propagation and convergence** → [validation_and_staged_plan.md](references/validation_and_staged_plan.md):
   - **Gate:** observables stable when SPFs and grids are increased; smallest natural populations ≲ 10⁻³; edge grid populations negligible.
7. **SH vs MCTDH on the same model**:
   - **Gate:** differences explained (decoherence, frustrated hops, coherence) and, if needed, SH settings recalibrated before any on-the-fly SH production.
8. **Core block**: core-excited energies and gradients (RAS1 core hole + HEXS), couplings within the block, valence → core dipoles from one RASSI in the core partition, and Γ per core hole → references §3.
   - **Gate:** the static XAS (ground vibrational state → core block) matches the RASSI stick spectrum in the Condon limit and the measured pump-off spectrum after one global shift.
9. **Transient XAS / RIXS**:
   - choose the treatment: short-time limit, time-scale-separated response (Segatta 2024), or explicit pump and probe (Freibert 2021, 2024) → references §4;
   - compare with the trajectory-based transient XAS on the same model.
   - **Gate:** the decompositions add back to the total; the effect of the lifetime and of the short-time limit is quantified.
10. **Report** with the qc-workflow checklist: model parameters (tables + files), convergence data, the SH comparison, and the validity limits of the model.

## Pitfalls
- **Mixed conventions for coordinates and factors:**
  - dimensionless vs mass-weighted coordinates;
  - the factor ½ in γ and the 2× in bilinear terms (the shipped pyrazine operator writes `2.0*kb`: with 1·kb the exact 4-mode populations miss the published MCTDH curve by 0.10, and a published open transcription uses 1·kb for its interstate bilinears) [validated 14 Dec 2026];
  - eV vs hartree.
  The 1-mode displaced-oscillator test catches most of these; the exact ⟨H⟩ and σ of the initial state from the term list (`scripts/vc_wavepacket.py moments`) catch the rest in seconds. [general guidance; moments validated 14 Dec 2026]
- **Test the equations of motion apart from the truncation:** an MCTDH whose SPFs span the whole primitive basis must reproduce the exact propagation (here 2 × 10⁻¹⁰); only then read SPF ladders. [validated 14 Dec 2026]
- **Initially empty states and the regularization:** when a state starts unpopulated its SPFs are unoccupied and ρ + ε e^{−ρ/ε} steers them; at small SPF numbers the early-time error went 4 × 10⁻⁴ / 8 × 10⁻⁵ / 7 × 10⁻⁶ for ε = 10⁻⁶ / 10⁻⁸ / 10⁻¹⁰. Check ε = 10⁻⁸ vs 10⁻¹⁰ on a short window. [validated 14 Dec 2026]
- **Fixed-bond-dimension TDVP (projector splitting):** a distance to a reference does not show convergence; report run-to-run changes along M, dt and basis. 24-mode pyrazine, tree TN: over 70–150 fs, dt 0.25 vs 0.125 fs changes \|a(t)\| by 0.010 at M = 20 and 0.004 at M = 32, while M = 32 → 48 changes it by 0.017 (and M = 48 lands farther from the reference than M = 32). [run 15 Dec 2026, 24-mode pyrazine]
- **Tree shape by system size:** a tree tensor network with the electronic node at the root (`vc_renormalizer.py --tree elroot`, the default and the tree run at 24 modes) is poor for a few modes: 4-mode pyrazine at M = 20 is 5.5 × 10⁻³ from exact with it and 3.2 × 10⁻⁴ with `--tree binary`; the a(t)-vs-a(2t) self-consistency (0.019 vs 8 × 10⁻⁴) flags it. At 24 modes only elroot was run. [validated 15 Dec 2026, 4-mode pyrazine, M = 20]
- **Self-consistency of an approximate wavefunction:** compute \|a(t)\| both directly and by the a(2t) trick; they are equal only for the exact wavefunction. In 24-mode pyrazine they differed by 0.011–0.016 (20–70 fs) and 0.013–0.023 (70–150 fs) for converged-looking tree / MPS runs, more than the differences being judged. [run 15 Dec 2026]
- **Reference curves have errors too:** the machine-readable MCTDH 4-mode pyrazine populations shipped with Renormalizer's tests deviate from the exact answer by up to 3.5 × 10⁻³ (near 100 fs; ≤ 2 × 10⁻⁴ before 30 fs); published MCTDH-1 vs ML-8 autocorrelations differ by 0.03 of a 0.08 peak. Compare against the best converged reference, quote its own uncertainty, and check a target against a second independent result before relying on it. [validated 14 Dec 2026; MCTDH-1 vs ML-8 from the digitized published curves]
- **Different frequencies in different states:** LVC uses the ground-state frequencies everywhere, so excited-state curvature needs γ (QVC). Check the curvature along high-amplitude modes. [literature: Köppel 1984]
- **Too few electronic states:** a missing state above the window can still couple strongly (e.g. to Rydberg or core-excited partners). For core edges, include every core-excited state that is vibronically coupled within the probe window. [literature: Yaghoubi Jouybari 2025]
- **Probe dipoles with signs inconsistent with the diabatic phases of both blocks:** map the RASSI valence states onto the model diabats by overlaps (signed permutation). [general guidance; see openmolcas `rassi_data_and_checks.md`]
- **Huge core energies in the Hamiltonian:** subtract a reference energy (e.g. the probe centre) from the core block, or the phase oscillates at ~300 eV. [general guidance]
- **A complex absorbing potential (CAP) is not the same thing as the core-hole decay:**
  - a CAP absorbs flux at the grid edge along a dissociative coordinate;
  - the decay is a constant −iΓ/2 per electronic state;
  - you may need both. [literature: Riss & Meyer 1993; Cederbaum & Tarantelli 1993]
- **Pure states are 0 K.** Finite temperature needs density-operator propagation or thermal sampling. The initial vibrational state must come from a relaxation run, not a guessed Gaussian. [general guidance; Quantics documentation]
- **Spectral resolution is limited by the propagation time T** (ΔE ≈ 2πħ/T). Damping or filter functions change the line shapes, so state which ones you used. [general guidance; MCTDH autospec documentation]
- **Core-hole coherence is not a charge beat.** Two core-excited states that differ by moving the hole from atom A to atom B have a transition density ∝ φ₁ₛ(A)φ₁ₛ(B) ≈ 0, so the density and dipole hardly oscillate.
  - The coherence shows only in a probe that maps both states onto a common final state: XPS into a two-site core-hole state, or resonant Auger into common cationic states.
  - Check |μ_AB| ≈ 0 with one RASSI over both core-excited states before you model a probe.
  - **In XPS the two paths emit the electron from different atoms**, so integrating over emission directions or over molecular orientations multiplies the beat term by a two-centre (Cohen–Fano) factor that falls off with x = k·R_AB (∝ 1/x² for ε ⊥ bond, ∝ 1/x for ε ∥ bond); for 1s holes about an ångström apart and photoelectrons of a few hundred eV it leaves only a small fraction of the beat.
    - A scalar few-level model (one dipole per path) sets this factor to 1, i.e. it describes aligned molecules with molecular-frame detection.
    - Compute the factor for the actual detection geometry before predicting a contrast ([ukrmolplus dyson_coulomb_high_energy.md](../ukrmolplus/references/dyson_coulomb_high_energy.md)).
  - [general guidance; probe scheme: literature Rodríguez-Cuenca 2024; two-centre factor: literature Cohen & Fano 1966, formulas checked 18 Nov 2026]
- **Purity with unequal lifetimes:** if Γ_A ≠ Γ_B, renormalizing the decaying density matrix changes Tr ρ² even without nuclear motion. Report the nuclear overlap |S(t)| and the decay separately, and say which purity you plot. [general guidance]
- **Linear molecules:** Π core-excited states split on bending (Renner–Teller), and the bend is doubly degenerate.
  - Compute both components: in the validated case only the in-plane one decohered.
  - A 1D, one-component bend model is an approximation to state.
  - [validated 18 Nov 2026; vibronic theory: Köppel 1984]
- **Gate the core-excited PES before any dynamics:** CASPT2 reference weight per point (intruders), a local-quartic smoothness residual, and the edge population over the analysed time window. One bad point under the initial packet changes the purity at early times. [validated 18 Nov 2026]

## Scripts [tested 23 Nov 2026: self-tests; regressions vs the production tools of case-studies Example B to machine precision]
Order of use, usage, self-tests and regressions: [references/scripts_mctdh.md](references/scripts_mctdh.md). Call them in place or copy them into a project.
1. [scripts/setup_dynamics_env.sh](scripts/setup_dynamics_env.sh) `<venv> <python> [--with-pyscf]`: isolated venv (numpy < 2.3, scipy < 1.16, Renormalizer at the tested commit, optional PySCF 2.15), then every self-test (~8 min, one core).
2. [scripts/lvc_stencil.py](scripts/lvc_stencil.py) `points | analyse | selftest`: the first parameter step; energy stencil → ω, κ, γ, Δκ, LVC purity and 1/e time.
3. [scripts/core_coherence_grid.py](scripts/core_coherence_grid.py) `test [--quick] | impulsive | pump`: exact 2D split-operator grid for two core-excited surfaces (impulsive Condon launch or explicit attosecond pump with Auger widths) → χ_AB(t), populations, purity. `test --quick` ~30 s.
4. [scripts/fit_sop_model.py](scripts/fit_sop_model.py) `--pes ... | test`: sum-of-products polynomial in S₀ normal coordinates (input of MCTDH-type engines) with fit errors; then [scripts/renormalizer_coherence.py](scripts/renormalizer_coherence.py) `test | run` (TDVP-MPS; T9 analytic; on the identical polynomial it matches the grid).
5. [scripts/trxps_signal.py](scripts/trxps_signal.py) `selftest | run config.json`: TR-XPS from a pump + probe TDSE (aligned/molecular frame, angle-integrated, random orientation; `lmax_truncate`), with the lab-frame detection layer [scripts/trxps_detection.py](scripts/trxps_detection.py) (`detection` block): cones about ε or any axis with the exact pump per orientation over the **full** cos β range, fixed orientations, an ion-coincidence axis cut, the ground-state XPS background, the detector modulation m and the bin by m²f. Dipoles from [ukrmolplus/scripts/dyson_coulomb_dipoles.py](../ukrmolplus/scripts/dyson_coulomb_dipoles.py), states from [openmolcas/scripts/core_xps_inputs.py](../openmolcas/scripts/core_xps_inputs.py).
6. [scripts/vc_wavepacket.py](scripts/vc_wavepacket.py) `selftest | parse-op | moments | exact | mctdh | spectrum` [tested 15 Dec 2026]: vibronic-coupling model JSON (any number of states and modes, terms up to q² products), Heidelberg operator-file parser, the spectral-moment build gate, an exact HO-DVR Chebyshev propagator, and a compact multi-set MCTDH written from the guide's equations (combined modes, VMF or CMF, regularization ε, term compression); populations, a(t), a(2t), spectra. Self-test ~10 s.
7. [scripts/vc_renormalizer.py](scripts/vc_renormalizer.py) `selftest | run model.json --engine mps|ttns` [tested 15 Dec 2026]: the same model in Renormalizer as TDVP-MPS or a tree tensor network (electronic node at the root above a binary tree of contracted single-mode SPFs: the ML-MCTDH format), with basis-edge diagnostics and the a(t)-vs-a(2t) self-consistency. Self-test ~5 s vs the exact engine (incl. the self-consistency).
8. [scripts/ml_mctdh.py](scripts/ml_mctdh.py) `selftest | model.json --tree t.json ... | auto ...` and [scripts/ml_autotree.py](scripts/ml_autotree.py) `selftest | model.json ... | pyrazine-vm2011 --rung k` [tested 21 Dec 2026]: multilayer MCTDH of our own (the Heidelberg scheme rebuilt from the literature: single-set with `el` as a coordinate, VMF, regularized densities; signature caching, streaming outputs, checkpoint/resume, natural populations per node) and its trees (from the Hamiltonian by the published rules, or the published pyrazine ML-1 … ML-8, counts = Vendrell & Meyer Table I). Automatic SPF growth (`auto`, inspired by the Heidelberg dynamicWF option) cannot recover correlation lost before a node grows (4-mode pyrazine, 0–30 fs: 3.6e-4 vs 1.9e-5 for the same final tree from t = 0): use it as a probe, then run the grown tree from t = 0 [validated 21 Dec 2026, 4-mode pyrazine]. Self-tests ~1–2.5 min / ~13 s on a shared S3DF node, 21 Dec 2026 (incl. a Dirac–Frenkel check on truncated trees and a coefficient-cap scan).

## References in this skill
- [vibronic_models_for_core_excitation.md](references/vibronic_models_for_core_excitation.md): the model Hamiltonian, parametrization from OpenMolcas/SHARC data (valence, SOC, core block, dipoles, widths) and the X-ray observables (XAS, transient XAS, RIXS, Auger).
- [packages_and_setup.md](references/packages_and_setup.md): Heidelberg MCTDH and Quantics (features, how to obtain, citations), open-source alternatives with checked licences (Renormalizer, PyTDSCF, PyVCHAM, QDng, …), the operator/input structure from the shipped examples, analysis tools, S3DF notes.
- [validation_and_staged_plan.md](references/validation_and_staged_plan.md): smoke tests with expected results, convergence protocol, SH-vs-MCTDH comparison, staged plan with gates.
- [scripts_mctdh.md](references/scripts_mctdh.md): the bundled scripts (order of use, usage, self-tests, regressions, the detection layer in one paragraph).
- [choosing_an_engine.md](references/choosing_an_engine.md): which engine for which job (with the evidence AUQChem has for each), decay, SOC and temperature, what to install, and the chains with openmolcas, ukrmolplus, xchem and sharc.
- [benchmark_pyrazine.md](references/benchmark_pyrazine.md): the classic pyrazine S2/S1 benchmark (4 and 24 modes): where the operator comes from and the conventions that decide the answer, published and measured reference data, results and costs with open engines (exact, own MCTDH, MPS, tree TN), lessons; ML-MCTDH with open code (the Heidelberg scheme from the literature, the published trees, validation, the probe-then-fix lesson): [ml_mctdh.md](references/ml_mctdh.md).
- Verified reading list: [qc-workflow literature.md](../qc-workflow/references/literature.md), section Q.

## Related skills
[qc-workflow](../qc-workflow/SKILL.md) · [openmolcas](../openmolcas/SKILL.md) · [sharc](../sharc/SKILL.md) · [xray-spectroscopy](../xray-spectroscopy/SKILL.md) · (cluster patterns: [hpc-s3df](../hpc-s3df/SKILL.md))
