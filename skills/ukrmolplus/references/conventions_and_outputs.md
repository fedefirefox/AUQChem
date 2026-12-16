# Conventions: what UKRmol+ stores, how to build a defined dipole and phase

Source locations refer to the unpacked UKRmol-in 3.3.0 / UKRmol-out 3.3.0.1 releases. Everything in §1–§3 was checked
numerically against DIPELM on the bundled `C2v_photoionization_PCCHF_A` test and on every production run
(σ to ≤ 5e-5, limited by DIPELM's text output; coherent MF amplitude to ~1e-14 relative, ~1e-13 rad).
[validated 2026-11-10, `scripts/validate_against_dipelm.py`; the conventions fixed in code: [scripts_ukrmolplus.md](scripts_ukrmolplus.md) §4]
For orientation-averaged phases use the alias-free `effective_phase` v2 of `scripts/ukrphase/orientation.py`: the plain
cumulative phase (v1) aliases by multiples of 2π near threshold and on coarse grids (scripts_ukrmolplus.md §4). [validated 23 Nov 2026]

## 1. The RSOLVE pw-dipole file
- Writer: `compak/photo_outerio.f90:44-138` (`write_pw_dipoles`). UNFORMATTED records:
  `keydip(24), nset, lmax_property` | `title` | `mgvn, stot, gutot, nchan, nbound, ntarg, nesc, dip_comp_present(3)` |
  `target_energy(1) [Ha], bound_state_energies(nbound) [Ha]` | `starg, mtarg, gtarg` |
  `ichl, lvchl, mvchl, evchl [Ry, rel. ion 1], escat [Ha]` | `re(nbound,nchan,3,nesc)` | `im(same)`.
  Integers are 8-byte (`-fdefault-integer-8`). **Component order iq = 1, 2, 3 is y, z, x.**
- FORMATTED output keeps only 8 significant digits: use UNFORMATTED for phases.
- Stored quantity (`dipelm/dipelm_types.f90:875-923`): the **ket** ⟨Φ_n|Σ_e r_q|Ψ⁻_{i,lm}(E)⟩, energy-normalised
  (√(2/π) scaling), ψ⁻ boundary condition (`ibctyp = 1`), electron position operator (UKRmol+ multipoles are +Σr; nuclei
  enter with −Z R; checked: DENPROP ion dipoles = +Σ⟨z⟩ from PySCF to 1e-10), **no Coulomb phase, not conjugated**.
- Channel m (`mvchl`) is a **real** spherical-harmonic index: X_l0 = Y_l0, X_l,m>0 = √2(−1)^m Re Y_lm,
  X_l,m<0 = √2(−1)^m Im Y_l|m| (Condon–Shortley Y; `special_functions.f90:5019-5031`). X_1,−1 ∝ y, X_10 ∝ z, X_11 ∝ x.

## 2. Coherent molecular-frame amplitude (DIPELM convention)
`dipelm_procs.f90:589-658, 1686-1741`:
```
bra_coulomb[i, lm, q, E] = (−i)^l · e^{iσ_l} · conj(ket[i, lm, q, E]),  σ_l = arg Γ(l + 1 + iη),  η = −Z/k,  Z = 1
A_i(E, k̂, ε) = Σ_lm X_lm(k̂) Σ_q ε_q · bra_coulomb[i, lm, q, E]
MFPAD [Mb/sr] = 4π² α ω |A|² a₀²          (ω = photon energy in Ha)
σ_i = 4π² α ω (1/3) Σ_{lm,q} |bra|² a₀²   (orientation-averaged partial cross section)
```
- k is the channel momentum from the channel KE, E − (E_ion,i − E_ion,1).
- ε is the polarisation vector, **not conjugated** (absorption); complex ε for circular light, e.g. (x̂ ± iŷ)/√2.
- Integrating the MFPAD over k̂ and averaging over ε = x, y, z returns σ (checked to 1e-5).
- **Momentum normalisation** (⟨Ψ⁻_k|Ψ⁻_k′⟩ = δ³(k − k′)): d = A/√k. Then dσ/dΩ = 4π² α ω k |ε·d|² a₀², and a first-order
  amplitude built from d is directly a momentum-space amplitude.
- Partial-wave form actually exported: d_q(k) = k^(−1/2) Σ_lm X_lm(k̂) c_lmq(E), c = bra_coulomb. Interpolate only the
  smooth Coulomb-free part in energy and apply the Coulomb factor exactly at each k.
- The phase of d contains (−i)^l, the Coulomb phase σ_l (logarithmically divergent at threshold), and the molecular
  short-range phase (multiple scattering, interference between atoms, channel coupling). Show the Coulomb-free part
  separately when interpreting. [validated]

## 3. Mapping to ePolyScat [validated 2026-11-10, N₂ 3σg benchmark, `benchmark/n2_3sg/compare_eps.py`]
- Six candidate conventions were tested against ePolyScat partial-wave phases (ket, conj(ket), each with/without
  i^{±l} e^{∓iσ}); the best match was **ket · i^{+l} · e^{−iσ_l}**, i.e. the complex conjugate of DIPELM's bra. The
  remaining differences were model differences (basis, continuum), not convention.
- The exported "ePolyScat form" uses the `DumpIdy` convention: complex Y_lm, spherical photon components μ = −1, 0, +1,
  √Mb units, σ = (1/3) Σ|I|². It is readable like ePSproc matrix elements. Establish such a mapping on a small
  benchmark before comparing phases between codes.

## 4. Signs of the final states (the "absolute" phase)
- The CI vectors of ion states, N+1 states and the initial state have arbitrary signs, so each final ion channel
  carries an undetermined ±1. Only phase differences within one channel and their k-dependence are meaningful until a
  convention is fixed. [validated, source]
- **Convention used:** the Dyson orbital ⟨Θ_s|Φ₀⟩ of each final state (CDENPROP, `dyson_orbitals.ukrmolp0`) is made
  **+√2 × its hole orbital** (for a localized hole: positive at its own nucleus). Then the matrix element behaves like
  an atomic ⟨φ⁻_k|ε·r|1s⟩ and arg d is a definite number. In the production run the raw Dyson orbitals were −√2 × hole
  for all channels, i.e. one common factor −1. [validated 2026-11-11]
- **Relative channel signs** independently from the signed ion–ion transition dipoles printed by DENPROP:
  ⟨i⁻¹|Σr|j⁻¹⟩ = −s_i s_j ⟨φ_j|r|φ_i⟩, with ⟨φ_j|r|φ_i⟩ from PySCF (agreement ~1e-12). Both routes must agree.
  [validated, `scripts/ukrphase/localize.py`]
- Across geometries, UKRmol+ provides `PHASE_MATCH` / `PHASE_MATCH_ORBITALS` to fix arbitrary phases. [literature, CPC 2020]
- A global constant matters only if this amplitude interferes with another pathway to the same final state, which must
  then use the same convention.

## 5. Localized holes for equivalent atoms [validated 2026-11-10; literature: Marante et al., PRA 102, 012815 (2020)]
- Frozen-orbital 1s holes of equivalent atoms are delocalized, symmetry-adapted, nearly degenerate and strongly
  dipole-coupled. A single-channel calculation with delocalized holes can fail seriously; coupled channels or
  localized holes are required.
- Hole on atom a: χ_a = Σ_i U_ai φ_i, U = Löwdin-orthonormalised projection of the hole MOs onto the atomic 1s
  functions (real orthogonal). Ion state |a⁻¹⟩ = Σ_i U_ai s_i |i⁻¹⟩_UKRmol; dipole d_a = Σ_i U_ai s_i d_i.
- Combine the channels at **equal kinetic energy**. Their thresholds differ by meV to tens of meV, so below roughly the
  threshold spread not all channels are open and the construction is approximate: quote localized-hole results only
  above it. Combining at equal photon energy instead changes the phase only through the Coulomb phase near threshold.
- Checks: weight of each localized hole on its own atom (≈ 1), symmetry-partner holes are exact images
  (d_s′(k) = R d_s(R⁻¹k) to ~1e-15), orientation-averaged total over all holes is invariant (channels vs localized).
- Different holes are distinguishable final states: add probabilities.

## 6. Phase analysis rules [validated 2026-11-10/12]
- φ_raw = atan2(Im, Re). Mask closed channels (KE ≤ 0) and |amp| < 1e-6 × max of the series; unwrap only inside
  contiguous valid segments; flag steps > π/2 after unwrapping (`jump_flag`).
- Relative phase φ(E) − φ(E_ref) only where E_ref is well defined; retain raw complex amplitudes always.
- Derivatives: τ = ħ dφ/dE with ħ = 0.6582119569 eV·fs, local fits on a refined grid. For a positive ion the raw
  derivative contains the Wigner–Coulomb term, which diverges at threshold and dominates near threshold: report the
  Coulomb-corrected derivative (subtract ħ dσ_l/dE analytically) next to the total, and do not call either a measured
  streaking/RABBITT delay. [literature: handoff specification; validated in the audit]
- **Accumulated phases:** never sum wrapped increments where the analytic phase changes by > π per step. The l = 1
  Coulomb phase changes by ~170 rad per 2 meV step at 2 meV, ~18 rad at 10 meV, ~2.4 rad at 30 meV and ~1 rad at
  50 meV (analytic). Remove the analytic Coulomb increment from each step, accumulate, then add σ_l back. Test by
  doubling the energy step. [validated 2026-11-12]

## 7. Random orientation and several final states [validated 2026-11-11/12]
- The complex dipole of a randomly oriented ensemble with distinguishable final states does not exist. Average
  probabilities: P(p_lab) = Σ_s ∫ dR/(8π²) |a_{s,R}(p_lab)|².
- SO(3) quadrature: R = Rz(α) Ry(β) Rz(γ) with 8 Gauss–Legendre points in cos β × 15 uniform α × 15 uniform γ
  (1800 rotations) integrates products of two amplitudes exactly for l ≤ 6 (Wigner-D degree ≤ 14). Symmetry-partner
  holes give identical ensemble results (compute half, × 2).
- **Ensemble correlation** C(k₁, k₂) = Σ_s ⟨M*_{s,R}(k₁) M_{s,R}(k₂)⟩_R is the exact averaged object for codes that
  write the yield as a double time integral; C(k, k) is the lab-frame momentum distribution.
- **Effective spectral phase** of the ensemble: φ_eff = Σ_i arg C(E_i, E_i+1) along a fixed lab geometry (k ∥ ε,
  k ⊥ ε azimuth-averaged, angle-integrated), referenced to an energy (defined only up to a constant). The complex
  correlation is averaged over orientations and summed over holes **before** taking the argument. Call it "an
  effective spectral phase extracted from ensemble-averaged interference correlations", not the phase of an averaged
  dipole.
- One effective dipole M_eff = |M|_RMS e^{iφ_eff} reproduces the ensemble only over energy spans where the ensemble
  coherence γ(E, E+ΔE) = |C| / √(C(E,E) C(E+ΔE,E+ΔE)) stays close to 1. Compute and report γ for the spans used.
- Audit checks that held: independent full Euler-angle quadrature vs direction quadrature (~1e-14), holes added
  without cross terms, angle-integrated column vs explicit integration (~1e-15), quadrature refinement (~1e-15),
  energy-step doubling (exposed the threshold aliasing). [validated 2026-11-12]

## 8. Output schema used [validated, `scripts/postprocess.py`, `scripts/ukrphase/export.py`]
```
dipoles.h5
  energy/escat_ha, escat_ev                   (nE)    electron energy relative to ion state 1
  ion_states/threshold_ha, energy_ha          (nI)
  ion_states/kinetic_energy_ev                (nI,nE)
  ion_states/irrep, spin_multiplicity         (nI)
  neutral/energy_ha; ip_calc_ha, ip_used_ha, charge
  partial_waves/lm (nLM,2); present, scattering_irrep (nI,nLM)
  dipoles/ket_rsolve, dipoles/bra_coulomb     (nN,nI,nLM,3,nE) complex128, components y,z,x
  attrs: metadata_json (model, basis, geometry hash, versions, gauge, conventions)
phases.csv   ion_state,l,m,component,E_kin_eV,E_scat_eV,re,im,abs,phase_raw,phase_unwrapped,segment,phase_rel,
             E_ref_eV,valid,jump_flag,dphi_dE_rad_per_eV,tau_fs
dipoles_kspace.h5   d[i, q, E, θ, φ] momentum-normalised, q = x,y,z; k_au, E_kin, E_total_ha, khat_xyz, ω
mf_matrix_elements.h5   cartesian_real/c, cartesian_complex/a, epolyscat/I (per hole, energy, lm, component)
```
Write every file atomically, record SHA256 of native inputs/outputs in a manifest, keep native UKRmol+ outputs next to
the processed data, and mark partial results `INCOMPLETE` with the blocking stage. [validated / handoff specification]
