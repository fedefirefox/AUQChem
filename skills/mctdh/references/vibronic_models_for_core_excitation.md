# Vibronic-coupling models for valence and core-excited states, built from OpenMolcas data

**Status:** a literature-based plan; nothing here has been run in our projects yet.
- **[literature]**: shown or recommended in the cited work (list at the end, all DOIs checked against Crossref).
- **[general guidance]**: our judgement, or what the program documentation/source states; untested here.

## 1. The model Hamiltonian [literature: Köppel, Domcke & Cederbaum 1984; Worth et al. 2008]
Use dimensionless normal coordinates Q_i of the ground-state minimum (atomic units, ħ = 1):

Q_i = √ω_i · Σ_j L_ji √m_j (x_j − x_j⁰), where L holds the orthonormal mass-weighted Hessian eigenvectors (Eckart-projected).

H = Σ_i (ω_i/2)(−∂²/∂Q_i² + Q_i²)·𝟙 + W(Q), with

- **Diagonal (state n):** W_nn = E_n + Σ_i κ_i⁽ⁿ⁾ Q_i + Σ_i γ_i⁽ⁿ⁾ Q_i² (+ bilinear γ_ij⁽ⁿ⁾ Q_i Q_j in QVC)
- **Off-diagonal:** W_nm = η_nm + Σ_i λ_i⁽ⁿᵐ⁾ Q_i
  - η_nm: the spin–orbit coupling at the reference geometry (complex in general).
  - Linear SOC terms are optional.

**Probe/pump operator:** μ̂·ε = Σ_{n,m} (ε·d_nm)|n⟩⟨m| (Condon, at Q = 0), optionally + Σ_i (∂d_nm/∂Q_i) Q_i (Herzberg–Teller).

**Symmetry selection rules** [literature: Köppel 1984]:
- κ_i⁽ⁿ⁾ ≠ 0 only for totally symmetric modes (Abelian groups);
- λ_i⁽ⁿᵐ⁾ ≠ 0 only if Γ_i ⊂ Γ_n ⊗ Γ_m.

**Degenerate states** (e.g. E states in non-Abelian groups) need care in the numerical parametrization. [literature: Farkhutdinova 2025]

**From Cartesian data** [general guidance]:
- κ_i⁽ⁿ⁾ = ω_i^(−1/2) Σ_j L_ji m_j^(−1/2) ∂E_n/∂x_j at Q = 0.
- **Huang–Rhys factor:** for a displaced oscillator S_i = (κ_i⁽ⁿ⁾)² / (2ω_i²). It sets the vibrational progression and is the basis of the smoke test in validation_and_staged_plan.md.

## 2. Valence block from OpenMolcas (and SHARC's LVC tools)

| Quantity | Source | Notes |
|---|---|---|
| ω_i, L | Ground-state Hessian (same method as the states, if affordable) | Frequencies vs experiment are a gate |
| E_n | (XMS-)CASPT2 or RASSI energies at Q = 0 | Diabatic = adiabatic at Q = 0 by construction |
| κ_i⁽ⁿ⁾ | Analytic gradients (OpenMolcas has CASPT2 variants incl. XMS/XDW/RMS: Nishimoto 2022), or central differences of energies | Project onto L as above |
| λ_i⁽ⁿᵐ⁾ | (a) NAC vectors, λ = (E_m − E_n)·⟨n\|∂_Q m⟩ at Q = 0, if your version/method provides NACs; (b) overlaps at ±δQ_i; (c) fit of adiabatic energies along the coupling mode (VCHam) | (b) is method-agnostic [literature: Fumanal 2018; Plasser 2019] |
| γ_i⁽ⁿ⁾ | 5-point stencil of the diabatized energies | Needed when excited-state curvature differs |
| η_nm | RASSI-SO with AMFI integrals | All M_S components of each multiplet |
| d_nm | RASSI transition dipoles | Signs must follow the same phase convention as λ |

**Overlap-based diabatization** [literature: Fumanal 2018; Plasser 2019; Farkhutdinova 2025]:
1. Compute the state overlap matrix S between Q = 0 and the displaced geometry.
2. Löwdin-orthonormalize it and fix its phase. This gives U.
3. Form W(±δ) = U H_adiabatic(±δ) Uᵀ.
4. Take λ_i = [W_nm(+δ) − W_nm(−δ)]/(2δ).

**SHARC 4 ships this as open-source scripts** (`setup_LVCparam.py`, `create_LVCparam.py`) [general guidance, read from the SHARC 4 source, not yet run here]:
- they set up the ±δ displacements through the normal SHARC interface (e.g. SHARC_MOLCAS) with overlaps requested;
- they write an LVC template with `epsilon`, `kappa` (analytic or numerical), `lambda` (from Löwdin-orthonormalized overlaps with phase correction), and optionally linear SOC derivatives and `gamma` (five-point stencil);
- they flag "problematic states" when a diagonal overlap² < 0.5, i.e. a state swapped or changed character (reduce δ or extend the state set);
- small parameters are dropped by internal thresholds. Check that nothing you need was cut.

**Converting a SHARC LVC template into an MCTDH operator file:** no converter has been verified here.
- Write one, and test it: evaluate both models at ~20 random Q and compare W(Q) element by element (< 10⁻⁶ eV) [general guidance].
- SHARC's internal coordinate convention must be confirmed on a 1-mode cut before trusting κ and λ.
- **A published alternative:** fit the vibronic Hamiltonian to ab initio points with an ML-assisted tool (PyVCHAM). [literature: Rodríguez-Cuenca 2026]

**Spin–orbit models** [literature: Penfold 2018; Fumanal 2018; general guidance]:
- **States:** include every M_S component (a triplet is three states), or transform to a real-valued spin basis.
- **Complex elements in MCTDH:** parameters are always real, but the imaginary unit `I` may appear in the coefficient column of the Hamiltonian section. Complex SOC elements and −iΓ/2 terms can therefore be entered directly. Test the sign convention on a 2-state model with known eigenvalues.

## 2b. λ by frozen-orbital CI diabatization (no NACs, no wfoverlap, no state tracking) [validated 1–3 Dec 2026, a 3d-metal complex in a 76-SO-state LVC model for SHARC; frozen-orbital quasi-diabatic couplings, orbital response not included]
A cheap route when one CI-only RASCI/CASCI defines the model states and the orbitals can be carried with the atoms:
1. **Reference:** one CI at Q = 0 on fixed orbitals (C1 if the dynamics needs it; desymmetrised orbitals from the
   symmetry-adapted run, checked by a C1 CASCI that reproduces the symmetric roots). Gate: every expected irrep is
   present (openmolcas convergence_remedies.md #19: a C1 Davidson at a symmetric point can stay in one sector).
2. **Displaced points** (one step per mode, 0.2 in dimensionless Q here): integrals at the new geometry, the reference
   orbitals transported with the atoms and **orthonormalised blockwise** (Löwdin inside inactive + active, secondary
   projected out and orthonormalised; a full-space Löwdin put the CI 1.42 Eₕ too high), CI seeded from the reference
   (the seed must really be read: openmolcas #20), RASSI with `EJOB` (same orbitals).
3. **Diabatic H:** S = C₀·C_kᵀ between the reference and displaced CI vectors, its unitary (polar) part U, then
   H_diab(Q_k) = U H_ad(Q_k) Uᵀ in the fixed reference basis; λ per model mode by least squares (pseudoinverse) over the
   point displacements, so points along symmetry-pure displacements map onto the model's own modes.
4. **Mapping to the model's states** (the template holds XMS states): full per-orbital occupation vectors (a
   5-number character could not separate ligand-field states), characters of the **XMS** states from the "In terms of
   the input states" weights (XMS reorders roots), plus a cost term from the |dipole| / |AMFI| patterns to the
   ground-state components. Report the margin (second best − best) per irrep.
5. **Phases:** union-find with parity over dipole and AMFI (`SFS_AMFIINT`, needs AMFI + SpinOrbit) edges with
   |cos| > 0.8; all states must end in one component (here 23 doublets, 115 / 118 edges consistent). A single-pass
   spanning tree left states unsigned.
6. **Validation:**
   - symmetry on the point Hamiltonians, not on λ per model mode: degenerate mode pairs of the model were rotated by
     3.6° inside the pair, so "forbidden" λ = tan θ × allowed (physical in that mode basis; kept);
   - the LVC code (SHARC_LVC) against an independent evaluator of the same template at a displaced geometry
     (1.5e-9 Eₕ);
   - the Wigner absorption band: λ widened it from 0.47 to 0.62 eV FWHM against 0.50 eV measured, so the frozen-orbital
     λ is probably too large. Bracket the dynamics with λ × 0.7 rather than tuning: pumped-state population at 50 fs
     0.57 (full) vs 0.74 (× 0.7).
7. **Cost:** ~3,000 core-h, 5× the estimate: the first 31 points ran unseeded (silently), a RASSI without `EJOB`, one
   slow node. Time one seeded point first.

## 3. Core-excited block [literature: Köppel 1997; Freibert 2021; Segatta 2024; Yaghoubi Jouybari 2025]
- **Separate block.** The core-excited states sit ~10² eV above the valence states. They couple to the valence block only through the probe dipole, not through vibronic terms. [literature; this is how the cited MCTDH X-ray works partition the problem]
- **Include all core-excited states in the probe window that couple vibronically**, not just the bright ones.
  - One study needed 24–27 C K-edge states below the ionization potential for small molecules.
  - It also showed that vertical energies + oscillator strengths alone misplace the measured peak maxima. [literature: Yaghoubi Jouybari 2025]
- **States from OpenMolcas** [general guidance; recipes in [openmolcas](../../openmolcas/SKILL.md) `core_hole_states.md`]:
  - put the core orbital in RAS1 (max. 1 hole) and use `HEXS` for the core-excited roots;
  - keep the same partition at Q = 0 and at every displaced geometry, and keep the core orbital localized on the same atom;
  - **κ_c:** central differences of the core-state energies, unless analytic gradients for your RAS/HEXS setup are confirmed in the manual;
  - **λ within the block:** fit the adiabatic core-state energies along the symmetry-allowed modes (VCHam-style), or use overlaps if you can export the core CI vectors for an overlap code [option, untested].
- **Equivalent atoms** (two C, two N, …): the delocalized g/u core-hole states are nearly degenerate and couple strongly through antisymmetric modes. A localized core-hole representation removes most of this intrapair coupling and separates in-plane from out-of-plane modes. [literature: Köppel 1997; Domcke & Cederbaum 1977]
- **Valence → core dipoles:**
  - run one RASSI over the valence states computed in the core partition (CI-only, core orbital in RAS1, no projection) plus the core states;
  - then map those valence states onto the valence-model diabats by overlaps: a signed permutation, energy-checked.
  - RASSI only combines wavefunctions with the same orbital partition. [general guidance; see openmolcas `rassi_data_and_checks.md`]
- **Energy offset:** subtract a reference energy ω_ref (e.g. the probe centre) from every core diagonal element. Spectra then come out relative to ω_ref, and the propagation avoids ~300 eV phase oscillations. [general guidance]
- **Lifetime width Γ:**
  - molecular 1s widths exceed the atomic ones (one-centre model: methane ≈ 1.7 × the C atom) [literature: Coville & Thomas 1991];
  - atomic tables give a lower reference [literature: Krause & Oliver 1979; Campbell & Papp 2001];
  - C/N/O 1s widths are of order 0.1–0.2 eV (τ = ħ/Γ ≈ 3–7 fs; ħ = 0.6582 eV fs). Confirm the value for your molecule. [general guidance]
- **Decay term:** a constant −iΓ_c/2 |c⟩⟨c| on every core diabat (local approximation). [literature: Cederbaum & Tarantelli 1993; Pahl, Meyer & Cederbaum 1996]
  - If all core states share Γ and the Hamiltonian does not couple them back to the valence block, multiplying the correlation function by e^(−Γt/2ħ) is equivalent and simpler.
  - For MCTDH's `autospec` (weight exp(−(t/τ)^iexp)), FWHM = 1.32 eV fs/τ for iexp = 1, so τ[fs] = 1.32/Γ[eV]. [general guidance from the MCTDH analysis documentation]
- **Ultrafast dissociation in the core-excited state:** when the core-excited state is dissociative, nuclear motion during the lifetime is visible in the spectra, e.g. atomic-like Auger lines from the fragment (HBr). Then the decay must sit in the Hamiltonian together with a grid long enough or a CAP along the dissociative coordinate. [literature: Morin & Nenner 1986; Pahl 1996; Riss & Meyer 1993]

## 4. Observables
**Static XAS (pump-off)** [literature: Beck 2000 for autocorrelation spectra; general guidance for the core case]:
1. Relax to the vibrational ground state of S₀.
2. φ = (ε·μ̂)Ψ₀, put onto the core block (MCTDH `operate` in the initial-wavefunction section).
3. Propagate on the core block: c(t) = ⟨φ|e^(−iH_c t)|φ⟩.
4. σ(ω) ∝ ω·Re∫₀^∞ c(t) e^(i(ω+E₀)t) e^(−Γt/2) dt (MCTDH `autospec`).
5. Orientation average: the three ε directions.

**Transient XAS**, three published levels:
- **Short-time ("Lorentzian") limit:** spectrum from the instantaneous valence wavepacket and vertical core energies, no core propagation. It is close to what trajectory-based K-edge pipelines do. It reproduces the populations but misses vibronic features. [literature: Freibert 2021]
- **Time-scale separation** between the short core-hole lifetime and the slower population/nuclear dynamics, with linear and pump–probe response expressions for MCTDH, compared with full quantum dynamics. [literature: Segatta 2024]
- **Explicit pump and probe pulses** in one Hamiltonian over the valence and core manifolds, with the X-ray-induced polarization computed in the time domain. This is the reference. [literature: Freibert 2021]
- **MCTDH tools for this** [general guidance]: `crosscorr` computes cross-correlations between two propagated wavefunctions, and time-dependent (pulse) operators are supported (Quantics documentation).

**RIXS:**
- **Theory:** the time-dependent Kramers–Heisenberg formulation. The core-excited wavepacket decays during propagation, and the emission dipole projects it onto the final valence manifold. Detuning shortens the effective scattering duration. [literature: Gel'mukhanov & Ågren 1999; Gel'mukhanov 2021]
- **MCTDH implementations:** steady-state and time-resolved RIXS, including non-adiabatic transfer *within* the core-excited manifold during the lifetime, and explicit probe pulses beyond Kramers–Heisenberg–Dirac. [literature: Freibert 2024a, 2024b]
- **Vibrational selectivity of RIXS:** a model case. [literature: Couto 2017]

**Core-hole coherence between two sites (sub-fs quantum beats)** [literature: Rodríguez-Cuenca 2024 for the scheme and the N₂O numbers; general guidance for the formulas]:
- **Setup:**
  - an attosecond X-ray pulse whose bandwidth covers two site-specific resonances A and B (different atoms, chemical shift ΔE) creates a superposition with beat period T = 2πħ/ΔE;
  - Condon: the S₀ vibrational ground state goes onto both core surfaces, weighted by the ground→core dipoles.
- **Uncoupled core states** (the published N₂O case found negligible non-adiabatic coupling between them):
  - ρ_AB(t) = c_A* c_B e^{iΔE t/ħ} e^{−(Γ_A+Γ_B)t/4ħ} S(t), with the nuclear overlap S(t) = ⟨χ_A(t)|χ_B(t)⟩;
  - with normalized weights p_A, p_B: Tr ρ² = p_A² + p_B² + 2 p_A p_B |S(t)|² (= 0.5 when fully decohered and p_A = p_B).
- **LVC limit, a first estimate from FC gradients alone:**
  - |S(t)|² = Π_i exp[−(Δκ_i/ω_i)²(1 − cos ω_i t)] with Δκ_i = κ_i⁽ᴬ⁾ − κ_i⁽ᴮ⁾;
  - short-time 1/e decoherence time √2 ħ/|Δκ|;
  - the formula is the smoke test T7 in validation_and_staged_plan.md.
  - **[validated 18 Nov 2026, N₂O replication]** A 9-point stencil at the FC point (~15 core-min of XMS-CASPT2) gave the S₀ stretch
    frequencies within ~2 % of experiment and an LVC purity within 0.02–0.04 of the published full-PES curve over 1–7 fs.
    - It is a one-day first estimate for any molecule.
    - **The full 2D XMS-CASPT2 surface (437 points) confirmed it:** the purity agrees with the LVC estimate within 0.007 over 1–7 fs and with the published curve within 0.02–0.05.
    - What the LVC misses is mainly the slow lengthening of the beat period; even the full surface gave less of it (1.15 → 1.25 fs) than published (→ ~1.6 fs). The beat period is the most sensitive comparison, more so than the purity.
    - **Core-state protocol sensitivity is small:** SA-2 XMS vs site-selective state-specific CASPT2 changed |Δκ| by ~2 % and the purity by less than 0.01.
      - So the stencil is a cheap way to test a protocol before building a grid.
      - A ~10 % residual against a published curve then points to details the paper does not specify (basis contraction, active-orbital choice, S₀ level of the initial packet).
- **Bend of a linear molecule: compute both Renner–Teller components** [validated 18 Nov 2026, N₂O replication].
  - The Π core-excited states split on bending.
  - Here the in-plane component (A′) had negative bending curvature for both holes, with the two holes bending at different rates; it alone produced the published bend decoherence (purity 0.887 vs 0.863 at 7 fs).
  - The out-of-plane component (A″) stayed harmonic and parallel, giving purity 1.000.
  - A one-component bend model must say which component it uses.
  - Build the bend surfaces with site-selective state-specific core states (openmolcas core_hole_states.md): in Cₛ the in-plane π\* shares its irrep with 1s → σ\* states.
- **Coupled core states** (Renner–Teller components, near-degenerate or equivalent sites): propagate the full multi-state model and take ρ_AB from the state-projected packets of the MCTDH wavefunction.
- **Viability:** ΔE ≳ 1 eV, so that T is shorter than both the Auger lifetimes and the nuclear decoherence time. [literature: Rodríguez-Cuenca 2024]
- **Published reference (N₂O, Nt/Nc 1s → π\*):**
  - XMS-CASPT2(16,12)/ANO-L energies 400.96/404.59 eV (exp. 401.1/404.7), T ≈ 1.14 fs;
  - lifetimes 4.3/5.6 fs;
  - a 2D stretch PES and a separate 1D bend;
  - the coherence survives ≈ 7 fs under the stretching motion, and the bend matters little in the first few fs.
  - This is a small benchmark for any new MCTDH setup: 2 states, 2–4 modes, plus an exact-grid cross-check.
- **Explicit attosecond pump instead of the impulsive launch** [validated 18 Nov 2026, N₂O replication]:
  - three-state (S₀ + both core-excited states) grid propagation in the RWA, rotating at the carrier ω₀;
  - split operator with a per-point 3×3 exponential for the field coupling, Condon dipoles, Gaussian envelope (state whether the FWHM refers to the intensity or the field);
  - bisect ω₀ for equal core-excited populations. The optimum need not be the midpoint of the two resonances, because the dipoles and FC overlaps differ.
  - A pulse much shorter than the beat period left the purity indistinguishable from the impulsive result: the impulsive Condon launch is adequate when the pulse is well below the beat period.
  - Add −iΓ/2 on the core-excited states for the Auger decay, and report the purity both with and without it (SKILL.md pitfall).
- **TR-XPS probe (published scheme: SM Eq. 12 of Rodríguez-Cuenca 2024)** [general guidance; validated recipe 18 Nov 2026]:
  - first order in the probe;
  - per final ion f and partial-wave channel: a_f(E, τ) ∝ Σ_k d_k^f(E) A_k(E, τ), with A_k = ∫ dt f_p(t − τ) c_k(t) e^(iΔ_f t);
  - P_f = Σ_kk′ A_k\* A_k′ M_f^kk′, with M the dipole products. The k ≠ k′ terms carry the beat.
  - Nuclear motion enters the cross term through s(τ) = χ_AB(τ)/(c_A\* c_B)_el(τ) from the wavepacket run.
    - **Damp the beat term linearly in the overlap (χ_AB), not with the purity's coherent part 2|ρ_AB|², which is quadratic in |S|.** [general guidance: a derivation, valid for a Condon probe with geometry-independent final-ion energies (SM Eq. 27 of Rodríguez-Cuenca 2024 is linear in χ_AB); the comparison that motivated it was formed post hoc, after seeing a published curve; implemented in `trxps_signal.py`]
      - The quadratic choice makes the beats die much earlier.
      - Check by plotting the beat contrast ratio (nuclear/fixed) against |S| and |S|².
      - **Untested alternative that produces a similar extra damping:** the final-ion – core-excited energy gap changing along the nuclear path (each path's photoelectron energy then moves with geometry, which dephases at fixed detected energy). The decisive test is the double-core-hole energy on the same nuclear grid, with the probe energy denominators taken inside the nuclear overlap. Until it is run, attribute a faster published decay to the quadratic damping only as a hypothesis.
  - Take the final ions (the two spin couplings of the two-site double core hole) and the Dyson orbitals from openmolcas core_hole_states.md, and the dipoles from ../../ukrmolplus/references/dyson_coulomb_high_energy.md.
  - **Signs:** the pump dipoles must carry their signs, from the same CE vectors as the Dyson orbitals (openmolcas core_hole_states.md). With |µ| the beat phase can be off by π.
  - **Two final spin couplings** can interfere with opposite signs and partly cancel where their lines overlap. Keep both.
  - **Include the ground-state XPS of the unexcited molecules.** [validated 19 Nov 2026]
    - The probe ionises the same 1s orbitals of every molecule left in S₀. Their lines nearly coincide with the core-excited → double-core-hole lines: the π\* electron screens the extra core hole, so the binding energies stay close to the ground-state ones.
    - Changing the probe energy does not separate them.
    - They do not interfere (different final ion) but dominate the signal, roughly as (1 − p)/p × the Dyson-intensity ratio × the line-width ratio. They set the shot noise even after pump-off subtraction.
    - Quote beat modulations relative to all electrons in the window, and state the counts needed.
    - **Counting rule:** shots per delay bin for a 3σ beat = 9/(m²·f·n).
      - m = |beat| / all electrons in the energy bin; f = the bin's share of the window's electrons; n = detected electrons per shot in the window, which can be read off the measured pump-off spectrum.
      - Choose the bin by m²·f (signal-to-noise), not by m.
      - A wide acceptance cone integrates the two-centre phase away: compute m for the real cone.
    - **Model the depletion in time:** c₀(β,t) = 1 − sin²β·[1 − c₀(90°,t)] (second order in the pump field). Applying the after-pump depletion at all delays puts a fake bleach before the pump. [validated 19 Nov 2026]
      - The shipped detection layer (`scripts/trxps_detection.py`, see [scripts_mctdh.md](scripts_mctdh.md)) solves the pump exactly per orientation instead; the second-order form above is its weak-field approximation and gave a slightly different modulation in the validated case. Use the exact form when the pump depletes noticeably; state which one you used. [validated 23 Nov 2026, regression of the detection layer]
  - **M decides the visibility:** angle-integrated, the cross term is reduced by the two-centre factor (Cohen–Fano), which falls off with k·R_AB (formulas in ../../ukrmolplus/references/dyson_coulomb_high_energy.md). Compute M for the real detection geometry.
    - **Direction-resolved orientation sums need the full cos β range:** β and 180° − β put the two emitters in swapped places relative to the detector, so the two-centre phase changes sign; only the total yield is symmetric in β. [validated 23 Nov 2026, `trxps_detection.py selftest` T3]
- **Visibility:** not in the charge density, and in TR-XPS only where the two-centre factor allows; see the SKILL.md pitfall.

**Normal Auger and non-resonant XES with wavepackets:** [literature: Savchenko 2023]

**Resonant Auger with explicit final ionic states:** [literature: Cederbaum & Tarantelli 1993; Pahl 1996]

## 5. Checks before dynamics [general guidance unless tagged]
- **Cuts:** model vs ab initio along each active mode for |Q| ≤ 2–3. RMS ≲ 0.1 eV in the region the wavepacket visits.
- **Symmetry:** symmetry-forbidden parameters ≈ 0. **Phases:** no sign flips of λ between neighbouring displacements. [literature: Farkhutdinova 2025]
- **FC point:** SOC splittings and oscillator strengths at Q = 0 equal the RASSI values.
- **Static XAS:** the model spectrum in the Condon limit equals the RASSI stick spectrum convolved with Γ. With vibronic structure, it is compared with the measured pump-off spectrum after one global energy shift (the xray-spectroscopy skill's fitting rules).
- **Double counting:** no valence–core vibronic terms, and no Γ applied twice (once in H and again in the damping).

## References (verified against Crossref, 16–17 Nov 2026)
- H. Köppel, W. Domcke, L. S. Cederbaum, "Multimode Molecular Dynamics Beyond the Born-Oppenheimer Approximation," *Adv. Chem. Phys.* **57**, 59–246 (1984). [doi:10.1002/9780470142813.ch2](https://doi.org/10.1002/9780470142813.ch2)
- G. A. Worth, H.-D. Meyer, H. Köppel, L. S. Cederbaum, I. Burghardt, "Using the MCTDH wavepacket propagation method to describe multimode non-adiabatic dynamics," *Int. Rev. Phys. Chem.* **27**, 569–606 (2008). [doi:10.1080/01442350802137656](https://doi.org/10.1080/01442350802137656)
- M. H. Beck, A. Jäckle, G. A. Worth, H.-D. Meyer, "The multiconfiguration time-dependent Hartree (MCTDH) method: a highly efficient algorithm for propagating wavepackets," *Phys. Rep.* **324**, 1–105 (2000). [doi:10.1016/S0370-1573(99)00047-2](https://doi.org/10.1016/S0370-1573%2899%2900047-2)
- M. Fumanal, F. Plasser, S. Mai, C. Daniel, E. Gindensperger, "Interstate vibronic coupling constants between electronic excited states for complex molecules," *J. Chem. Phys.* **148**, 124119 (2018). [doi:10.1063/1.5022760](https://doi.org/10.1063/1.5022760)
- F. Plasser, S. Gómez, M. F. S. J. Menger, S. Mai, L. González, "Highly efficient surface hopping dynamics using a linear vibronic coupling model," *Phys. Chem. Chem. Phys.* **21**, 57–69 (2019). [doi:10.1039/C8CP05662E](https://doi.org/10.1039/C8CP05662E)
- D. Farkhutdinova, S. Polonius, P. Karrer, S. Mai, L. González, "Parametrization of Linear Vibronic Coupling Models for Degenerate Electronic States," *J. Phys. Chem. A* **129**, 2655–2666 (2025). [doi:10.1021/acs.jpca.4c07472](https://doi.org/10.1021/acs.jpca.4c07472)
- E. Rodríguez-Cuenca, A. I. Kuleff, O. Vendrell, "Enhancing Vibronic-Coupling Hamiltonian Parameterization with Machine Learning: The PyVCHAM Tool," *J. Chem. Theory Comput.* **22**, 5388–5398 (2026). [doi:10.1021/acs.jctc.6c00058](https://doi.org/10.1021/acs.jctc.6c00058)
- T. J. Penfold, E. Gindensperger, C. Daniel, C. M. Marian, "Spin-Vibronic Mechanism for Intersystem Crossing," *Chem. Rev.* **118**, 6975–7025 (2018). [doi:10.1021/acs.chemrev.7b00617](https://doi.org/10.1021/acs.chemrev.7b00617)
- Y. Nishimoto, S. Battaglia, R. Lindh, "Analytic First-Order Derivatives of (X)MS, XDW, and RMS Variants of the CASPT2 and RASPT2 Methods," *J. Chem. Theory Comput.* **18**, 4269–4281 (2022). [doi:10.1021/acs.jctc.2c00301](https://doi.org/10.1021/acs.jctc.2c00301)
- W. Domcke, L. S. Cederbaum, "Vibronic coupling and symmetry breaking in core electron ionization," *Chem. Phys.* **25**, 189–196 (1977). [doi:10.1016/0301-0104(77)87075-4](https://doi.org/10.1016/0301-0104%2877%2987075-4)
- H. Köppel, F. X. Gadea, G. Klatt, J. Schirmer, L. S. Cederbaum, "Multistate vibronic coupling effects in the K-shell excitation spectrum of ethylene: Symmetry breaking and core-hole localization," *J. Chem. Phys.* **106**, 4415–4429 (1997). [doi:10.1063/1.473488](https://doi.org/10.1063/1.473488)
- M. Yaghoubi Jouybari, S. P. Neville, M. S. Schuurman, "The simulation of X-ray absorption spectra including vibronic coupling: application of the QD-DFT/MRCI(2) method," *Phys. Chem. Chem. Phys.* **27**, 25811–25824 (2025). [doi:10.1039/D5CP02832A](https://doi.org/10.1039/D5CP02832A)
- M. Coville, T. D. Thomas, "Molecular effects on inner-shell lifetimes: Possible test of the one-center model of Auger decay," *Phys. Rev. A* **43**, 6053–6056 (1991). [doi:10.1103/PhysRevA.43.6053](https://doi.org/10.1103/PhysRevA.43.6053)
- M. O. Krause, J. H. Oliver, "Natural widths of atomic K and L levels, Kα X-ray lines and several KLL Auger lines," *J. Phys. Chem. Ref. Data* **8**, 329–338 (1979). [doi:10.1063/1.555595](https://doi.org/10.1063/1.555595)
- J. L. Campbell, T. Papp, "Widths of the atomic K–N7 levels," *At. Data Nucl. Data Tables* **77**, 1–56 (2001). [doi:10.1006/adnd.2000.0848](https://doi.org/10.1006/adnd.2000.0848)
- L. S. Cederbaum, F. Tarantelli, "Nuclear dynamics of decaying states: A time-dependent formulation," *J. Chem. Phys.* **98**, 9691–9706 (1993). [doi:10.1063/1.464348](https://doi.org/10.1063/1.464348)
- E. Pahl, H.-D. Meyer, L. S. Cederbaum, "Competition between excitation and electronic decay of short-lived molecular states," *Z. Phys. D* **38**, 215–232 (1996). [doi:10.1007/s004600050086](https://doi.org/10.1007/s004600050086)
- P. Morin, I. Nenner, "Atomic Autoionization Following Very Fast Dissociation of Core-Excited HBr," *Phys. Rev. Lett.* **56**, 1913–1916 (1986). [doi:10.1103/PhysRevLett.56.1913](https://doi.org/10.1103/PhysRevLett.56.1913)
- U. V. Riss, H.-D. Meyer, "Calculation of resonance energies and widths using the complex absorbing potential method," *J. Phys. B* **26**, 4503–4535 (1993). [doi:10.1088/0953-4075/26/23/021](https://doi.org/10.1088/0953-4075/26/23/021)
- A. Freibert, D. Mendive-Tapia, N. Huse, O. Vendrell, "Femtosecond x-ray absorption spectroscopy of pyrazine at the nitrogen K-edge: on the validity of the Lorentzian limit," *J. Phys. B* **54**, 244003 (2021). [doi:10.1088/1361-6455/ac3846](https://doi.org/10.1088/1361-6455/ac3846)
- F. Segatta, D. Aranda, F. Aleotti, F. Montorsi, S. Mukamel, M. Garavelli, F. Santoro, A. Nenov, "Time-Resolved X-ray Absorption Spectroscopy: An MCTDH Quantum Dynamics Protocol," *J. Chem. Theory Comput.* **20**, 307–322 (2024). [doi:10.1021/acs.jctc.3c00953](https://doi.org/10.1021/acs.jctc.3c00953)
- S. Tsuru, M. L. Vidal, M. Pápai, A. I. Krylov, K. B. Møller, S. Coriani, "Time-resolved near-edge X-ray absorption fine structure of pyrazine from electronic structure and nuclear wave packet dynamics simulations," *J. Chem. Phys.* **151**, 124114 (2019). [doi:10.1063/1.5115154](https://doi.org/10.1063/1.5115154) (CVS-EOM-CCSD core states + MCTDH valence dynamics.)
- F. Gel'mukhanov, H. Ågren, "Resonant X-ray Raman scattering," *Phys. Rep.* **312**, 87–330 (1999). [doi:10.1016/S0370-1573(99)00003-4](https://doi.org/10.1016/S0370-1573%2899%2900003-4)
- F. Gel'mukhanov, M. Odelius, S. P. Polyutov, A. Föhlisch, V. Kimberg, "Dynamics of resonant x-ray and Auger scattering," *Rev. Mod. Phys.* **93**, 035001 (2021). [doi:10.1103/RevModPhys.93.035001](https://doi.org/10.1103/RevModPhys.93.035001)
- A. Freibert, D. Mendive-Tapia, N. Huse, O. Vendrell, "Time-Dependent Resonant Inelastic X-ray Scattering of Pyrazine at the Nitrogen K-Edge: A Quantum Dynamics Approach," *J. Chem. Theory Comput.* **20**, 2167–2180 (2024). [doi:10.1021/acs.jctc.3c01259](https://doi.org/10.1021/acs.jctc.3c01259) (= Freibert 2024a)
- A. Freibert, D. Mendive-Tapia, O. Vendrell, N. Huse, "A fully dynamical description of time-resolved resonant inelastic X-ray scattering of pyrazine," *Phys. Chem. Chem. Phys.* **26**, 22572–22581 (2024). [doi:10.1039/D4CP00914B](https://doi.org/10.1039/D4CP00914B) (= Freibert 2024b)
- R. C. Couto, V. V. Cruz, E. Ertan, S. Eckert, M. Fondell, M. Dantz, et al., A. Föhlisch, "Selective gating to vibrational modes through resonant X-ray scattering," *Nat. Commun.* **8**, 14165 (2017). [doi:10.1038/ncomms14165](https://doi.org/10.1038/ncomms14165)
- V. Savchenko, M. Odelius, A. Banerjee, N. Ignatova, A. Föhlisch, F. Gelmukhanov, V. Kimberg, "Wave packet theory for non-resonant x-ray emission and non-resonant Auger electron emission in molecules," *J. Chem. Phys.* **159**, 044110 (2023). [doi:10.1063/5.0159474](https://doi.org/10.1063/5.0159474)
- E. Rodríguez-Cuenca, A. Picón, S. Oberli, A. I. Kuleff, O. Vendrell, "Core-Hole Coherent Spectroscopy in Molecules," *Phys. Rev. Lett.* **132**, 263202 (2024). [doi:10.1103/PhysRevLett.132.263202](https://doi.org/10.1103/PhysRevLett.132.263202); arXiv:2406.19387 (verified against Crossref, 18 Nov 2026)
