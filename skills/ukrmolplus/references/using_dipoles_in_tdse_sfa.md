# Using R-matrix photoionization dipoles in TDSE and SFA-type codes

Lessons from handing UKRmol+ dipoles to time-dependent (TDSE, discrete-state basis) and strong-field-approximation
(SFA-type) modellers, and from the questions they asked. Atomic units throughout. [validated 2026-11-11/12, project
handoff notes and the project's TDSE export tools `export_tdse.py`, `ukdipole.py` (pattern, not shipped; `scripts/ukrphase/export.py`
and `kspace.py` are the shipped building blocks)]

## 1. What to hand over
- **Molecular-frame quantities only.** The user's code handles orientation; do not orientation-average for a TDSE.
- State 0 = neutral ground state; states j ≥ 1 = (final ion state s, photoelectron momentum k_j) on a k grid.
- Per state: energy E_j and the complex dipole d_j,q = ⟨j|Σ_e r_q|Φ₀⟩ (q = x, y, z), both gauges, plus a loader that
  evaluates d(k) at any k (so users can regenerate any grid in seconds).
- Always give: frame (geometry file, origin, axes), units, operator sign (+Σr, no charge factor: the length-gauge
  coupling is ⟨j|H_int|0⟩ = F(t)·d_j; multiply by −1 for μ = −Σr), bra/ket convention (⟨0|r|j⟩ = conj(d_j)), boundary
  condition (incoming wave ψ⁻), normalisation, phase convention, valid KE range and the uncertainty budget.

## 2. Discrete-state normalisation
- Continuum states are momentum-normalised; a grid point becomes a normalised discrete state through the quadrature
  weight: |j⟩ = √w_j |Ψ⁻_{k_j}⟩ with w_j = k_j² Δk w_θ Δφ (Gauss–Legendre in cos θ, uniform φ), so that
  Σ_j w_j f(k_j) ≈ ∫ d³k f(k).
- Export both `d_continuum` (no √w) and `d_discrete` (with √w) and say which one the text files contain.
- Angular grid: ≥ 7 Gauss–Legendre points in cos θ and ≥ 13 φ points make angular integrals of one-photon quantities
  exact for l ≤ 6; a 4 × 8 grid gave a cross section off by several percent. [validated]
- For a momentum distribution of one orientation: |c_j|²/w_j at k_j, summed over final ion states.
- A full i < j dipole triangle is impossible for ~10⁵ states; give only the (0, j) pairs and a small full-triangle demo
  file to test the reader. Agree up front on: complex-number layout, partial pair lists, bra/ket and sign convention,
  normalisation, where energies go.

## 3. Energies: E[k] = I_p + k²/2, with no extra potential term
- The scattering state Ψ⁻_k is an eigenstate of the full (N+1)-electron Hamiltonian with E = E_ion + k²/2; k is the
  asymptotic momentum (at the detector). This holds exactly for a structured continuum; the molecular potential is in
  the wavefunction (scattering phase, resonances, Coulomb phase) and therefore in d[k], not in E[k]. Adding a "v_eff"
  to E[k] would count the potential twice. Hydrogen analogy: E = k²/2 exactly; −1/r gives Coulomb functions and
  σ_l = arg Γ(l+1−i/k) plus the logarithmic phase (1/k) ln 2kr, not an energy shift. [validated reasoning, project notes]
- A plane-wave continuum has the same E[k] but its dipole is essentially the Fourier transform of the 1s orbital: no
  scattering phase, no resonances, no Coulomb phase. What makes the continuum structured is d[k].
- Inner-region box eigenvalues are not continuum energies (they move with the R-matrix radius); see
  [workflow_photoionization_dipoles.md](workflow_photoionization_dipoles.md) §8.
- The model I_p (frozen orbitals) is too high for core holes; users may shift all E_j (j ≥ 1) by a constant to the
  experimental I_p. The dipoles do not change, but ω in M = iωd stays the model value used to store d_V.

## 4. Velocity gauge in a TDSE
- H(t) = H₀ + A(t)·p + A(t)²/2. In the state basis: diagonal E_j (field-free, gauge independent); ground ↔ continuum
  A(t)·⟨j|p|0⟩ = A(t)·(i ω_j d_j); continuum ↔ continuum ⟨j|p|j′⟩ is the user's part (its diagonal piece A·k turns
  k²/2 into (k + A)²/2 for a free electron).
- The label k is the **canonical** momentum; during the pulse the kinetic momentum is k + A(t); after the pulse they
  coincide, so the final population of state k is the probability of measuring momentum k.
- k·A + A²/2 during the pulse comes from the laser coupling, not from the molecular potential.

## 5. SFA-type use of the exact field-free dipole
Velocity gauge, X-ray field A_X(t) = ε Re[Ã_X(t) e^{−iωt}] (absorption keeps the e^{−iωt} part).
- No other field (first order, exact): a_s(p) = −i ∫ dt ½ Ã_X(t) e^{i(E_p + I_p − ω)t} M_{s,ε}(p), E_p = p²/2,
  M = ⟨Ψ⁻_{s,p}|ε·p̂|Φ₀⟩.
- With a dressing field A_L(t): evaluate M at the kinetic momentum at the moment of ionization and keep the code's own
  Volkov/eikonal phase S_p(t): a_s(p) = −i ∫ dt ½ Ã_X(t) e^{−iωt} e^{iI_p t} M_{s,ε}(p + A_L(t)) e^{iS_p(t)}. This
  replaces the SFA plane wave by the exact field-free continuum state and reduces to the first-order result for
  A_L = 0. Sign conventions of A and S must follow the user's code. [general guidance, derived for the project]
- Keep |p + A_L(t)| inside the trusted KE range (the loader returns NaN outside the computed range).
- Use the experimental I_p in the phase factor; M depends on KE only.

## 6. Orientation and several final states
- For a molecule with orientation R (v_lab = R v_mf): F_lab·(R d) = (Rᵀ F_lab)·d — rotate the field into the
  molecular frame and use the files unchanged; the final lab momentum of state j is R k_j.
- Average **probabilities** over orientations and sum them over distinguishable final ion states; never average
  amplitudes. Exact options: explicit SO(3) quadrature, or the ensemble correlation C(k₁, k₂) for codes that write the
  yield as a double time integral ([conventions_and_outputs.md](conventions_and_outputs.md) §7).

## 7. What such a package does not contain
- Continuum–continuum couplings between structured states. With free-electron couplings (A·k) the near-molecule
  interaction of the laser-driven electron is neglected at that stage. The established tool for the full problem is
  **RMT** (R-matrix with time dependence), which starts from the same UKRmol+ inner region (`rmt_interface` is built
  with UKRmol-out). [literature, general guidance]
- **Continuum–continuum dipoles are singular at k = k′** (an i∇_k δ(k − k′) term from the free motion at large r, plus Coulomb singularities): they exist only as distributions, and on a discrete k grid the result depends on the regularisation. The singular part (the plain momentum shift k → k + A) must be treated analytically; the molecular structure is in the regular part. Options, by effort [general guidance; codes: literature]:
  - (a) **d(k + A(t))** from the existing loader: the plane-wave-limit dressing (exp(iA·r) is the length ↔ velocity gauge transformation); no Coulomb–laser coupling near the molecule;
  - (b) **UKRmol+ MULTIDIP**: multiphoton (X-ray + IR) elements with continuum–continuum transitions in the full molecular potential, perturbative in the IR (a few IR photons), less accurate very close to threshold; needs CDENPROP_ALL + RMT_INTERFACE + RSOLVE with full K-matrices from the same inner region;
  - (c) **data for the user's own dressing**: export `molecular_data` (inner eigenstates, boundary amplitudes, all-to-all inner dipoles), the K-matrices on the energy grid and the ion-state dipoles; the user builds R = R_inner + R_outer with the singular outer part analytic;
  - (d) **RMT**: non-perturbative TDSE with the molecular inner region and a grid outer region, which avoids the singular free–free elements altogether.
  - Rule of thumb: weak IR (streaking, sidebands) → (b); strong IR or the user's own propagation → (c) or (d).
- Permanent dipoles of the neutral and ion states; other ionization channels (valence, shake-up); Auger decay of the
  core hole (lifetime broadening of order 0.1 eV for C 1s); core-hole relaxation; nuclear motion; post-collision
  interaction. State them in the handoff. [general guidance]
