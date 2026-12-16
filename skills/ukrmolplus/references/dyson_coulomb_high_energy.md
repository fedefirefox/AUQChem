# Photoelectrons of hundreds of eV: a Dyson orbital with partial Coulomb waves instead of R-matrix

For core photoionization with fast photoelectrons. A typical case is XPS of a core-excited state into a double-core-hole ion, probed at about twice the edge energy. Tags as in SKILL.md.

## When UKRmol+ is the wrong tool
- **The continuum basis does not reach** [validated 18 Nov 2026, estimate for a ~400 eV photoelectron]:
  - the validated UKRmol+ setups use Coulomb-fitted GTO continua with l ≤ 6 for a = 11–16 bohr, trusted up to ~20 eV ([validation_and_pitfalls.md](validation_and_pitfalls.md));
  - at kinetic energy E the momentum is k = √(2E) a.u.: k ≈ 5.4 at 400 eV, i.e. ~11 wavelengths inside a 13-bohr sphere;
  - a 1s hole at distance d from the expansion centre needs l up to ≈ k·d (≈ 11 for d ≈ 2 bohr).
  - **Too few partial waves overestimate the two-centre interference.** The truncated expansion pulls both emitters toward the centre and loses the e^(ik·R) phase between them. [validated 19 Nov 2026: converged from l ≈ k·d + 3; about 25 % too large at l ≈ k·d, several times too large at l ≈ k·d/2]
  - With one expansion centre per emitting atom, each path converges at low l, but a cross term between two such paths has no inter-atomic phase. Use one common centre for interfering paths.
  - Mixed GTO/B-spline inner regions could reach this in principle [literature: Mašín 2020], but that would be a research project.
- **Unusual states:** the initial state is core-excited and the ion has two core holes. Both would need hand-built target and N+1 configuration lists.
- **The physics is simpler at high energy** [general guidance]:
  - the electron leaves before the ion relaxes (sudden limit);
  - channel coupling and exchange with the ion matter less;
  - the amplitude is set by the bound-state overlap (the Dyson orbital) and by the phase between the emitting atoms.
- **Stay with UKRmol+** below ~30 eV, and for shape resonances, channel coupling and threshold phases.

## The model [literature: Oana & Krylov 2007 (Dyson orbitals), 2009 (partial-wave cross sections); Gozem et al. 2015 (Coulomb vs plane waves)]
- **Amplitude** into ion state f with an electron of energy E along k̂ (length gauge): d(E, k̂) = ⟨ψ⁻_{E,k̂}|ε·r|φ_D⟩.
  - The Dyson orbital φ_D comes from openmolcas RASSI `DYSO` (../../openmolcas/references/core_hole_states.md); its norm² is the Dyson intensity.
- **Energy-normalized incoming Coulomb wave** of charge Z (+1 for a cation formed from a neutral), with η = −Z/k and σ_l = arg Γ(l + 1 + iη):
  - ψ = √k·√(2/π) Σ_lm i^l e^(−iσ_l) [F_l(η, kr)/(kr)] Y_lm(r̂) Y_lm(k̂);
  - real spherical harmonics are fine, since the sum over m is invariant.
- **Hence** d(E, k̂) = √(2k/π) Σ_lm (−i)^l e^(iσ_l) Y_lm(k̂) I_lm, with I_lm = ∫ [F_l/(kr)] Y_lm(r̂) (ε·r) φ_D d³r.
- **Angle-integrated products** (2k/π) Σ_lm I^a\*_lm I^b_lm:
  - the diagonal gives the cross section;
  - the off-diagonal elements give the interference of two paths a, b into the same ion state (next section).
- **Origin** [general derivation, used here]:
  - The Coulomb wave is not orthogonal to φ_D, so the length-gauge amplitude picks up an origin term (ε·O)⟨ψ|φ_D⟩.
  - Orthogonalizing ψ to φ_D is *identical* to measuring ε·r from the Dyson orbital's centroid along ε: ⟨ψ|ε·r − c|φ_D⟩ with c = ⟨φ_D|ε·r|φ_D⟩/⟨φ_D|φ_D⟩. This is origin-independent. Use it.
  - c = 0 by symmetry when ε is perpendicular to a symmetry axis that contains the origin and the orbital's centroid.
- **Coulomb centre:** the ion's nuclear-charge centre; test against an atom (below).

## Numerics that held [validated 18 Nov 2026]
- **Radial functions:** Numerov per l with k·h ≈ 0.02, out to R = 60 bohr.
  - **High l is unstable near the origin** (h²·l(l+1)/r² ≫ 1). Start each l where h²·l(l+1)/r² < 0.1, from the exact Frobenius series u = r^(l+1) Σ aₙrⁿ with aₙ₊₁ = −(2Z aₙ + k² aₙ₋₁)/((n+1)(n+2l+2)), which also fills the inner points.
- **Normalization:** with q(r) = √(k² + 2Z/r − l(l+1)/r²), the WKB invariant u² + (u′/q)² equals A²·k/q at finite r. So A = √(invariant·q/k); without the q/k factor the cross section was 2 % off at 10 eV.
- **Quadrature:** PySCF atom-centred Becke grid, **unpruned** (150 radial × 590 angular). Partial waves to l_max = 30; 24 → 30 changed the angle-integrated products by 10⁻⁹ at ~395 eV, for emitters ~2 bohr from the centre.
- **Do not validate by brute-force e^(−ik·r) quadrature:** it is erratic (2×10⁻² … 2×10⁻¹) for diffuse Gaussian tails.
  - Instead compare the Z = 0 partial-wave sum with the analytic Fourier transform: PySCF `ft_ao` (convention e^(−iG·r)), with d = i ε·∇_k FT[φ](k) by central differences.
- **Cost:** evaluate the real harmonics one degree at a time (computing all degrees ≤ l at each l makes it ~10× slower). The script ran 4 channels × 2 energies, l ≤ 30, triatomic, gates included, in 3.4 min on one core.

## Gates
- **G1 Coulomb waves and normalization:** hydrogenic 1s cross sections vs the analytic Stobbe formula.
  - Use H at 10 eV and **Z = 7 at ~400 eV** (k/Z ≈ 0.8, the N 1s regime): ≤ 3×10⁻⁴ here.
  - H at 400 eV is no test: it is dominated by the nuclear cusp, which atom-centred grids do not resolve.
- **G2 partial-wave machinery:** the plane-wave limit vs the analytic transform, on an off-centre 1s and on the real Dyson orbitals: ≤ 10⁻² (10⁻³ on the Dyson orbitals).
- **Convergence:** l_max + 6; Coulomb centre (charge centre vs atom: 2–7×10⁻³ here); energy step.
- **Bound side:** each Dyson orbital sits on the atom ionized, and the intensities are sensible.

## Two-centre interference decides whether a core-hole coherence is visible [literature: Cohen & Fano 1966; formulas: general derivation, checked by numerical sphere integration]
- **The mechanism:** two interfering paths eject the electron from different atoms A and B, e.g. XPS of a superposition of core holes on A and B into a common two-site double-core-hole ion. The cross term then carries e^(ik·R_AB), and integrating over emission directions averages it down.
- **Two p-wave emitters along ε** (1s Dyson orbitals), with x = k·R_AB, ratio of the cross term to the diagonal:
  - ε ⊥ R_AB: 3·j₁(x)/x;
  - ε ∥ R_AB: 3·[j₀(x) − 2j₁(x)/x];
  - random orientation, pump transition ⊥ R_AB (orientation weight sin²β), probe ∥ pump: 0.8·(⊥) + 0.2·(∥).
  - **Evaluate them at your x before anything else.** For x ≫ 1 the ⊥ factor falls off like 1/x² and the ∥ factor like 1/x, so for 1s holes about an ångström apart and photoelectrons of a few hundred eV (x of order 10) the angle-integrated cross term is a small fraction of the diagonal.
  - Random orientation is *not* the same as the aligned angle-integrated case: molecules lying along ε contribute a much larger factor. Compute the probe dipoles for ε ⊥ and ∥ to the bond and average (the pump weights the orientations).
- **Angle-resolved detection** [validated 19 Nov 2026, full Dyson + Coulomb-wave TR-XPS of the published Example D system]:
  - In the molecular frame **every single emission direction keeps the interference** (one direction is one channel, so the factor is 1). Only the beat phase moves, ≈ kR·cos γ with γ measured from the A–B axis; the full calculation followed this two-point estimate closely.
  - **Acceptance cone around a direction ⊥ the bond:** a half-angle ≲ 2/(kR) rad keeps more than half the single-direction contrast; near 4/(kR) rad nothing is left.
  - **Laser-aligned samples** need the same angular tightness of the axis: ⟨cos²θ⟩ ≳ 1 − (2/kR)², tighter than typical impulsive alignment.
  - **Randomly oriented, lab-frame angle-resolved:** a few % at most, largest for detection near 90° from ε, where a 1s → p emitter has almost no count rate.
  - **Pump photoselection does not align enough.** A one-photon transition ⊥ the bond gives excited axes ∝ sin²β (⟨cos²β⟩ = 0.2): a broad disk ⊥ ε, not one orientation.
    - For an electron detected along ε, only the polar angle β of the axis enters (phase kR·cos β); the azimuth is free.
    - A 1D coincidence cut on the fragment-ion direction (axis ⊥ ε within ≲ 1/(kR) rad) therefore restores most of the contrast while keeping a sizeable fraction of the events. [validated 19 Nov 2026, same calculation; axial recoil assumed]
  - **Integrate the full emitter-orientation range for direction-resolved detection.** What happened: an ensemble average reused the half range cos β > 0 from the total-yield code; for a fixed detector β and 180° − β swap the two emitters relative to the detector, so the half range inflated the single-direction contrast by an order of magnitude. Total yield may use the symmetry; direction-resolved detection may not. Check: the full-sphere ensemble must equal the random-orientation result of the total-yield path. [validated 19 Nov 2026]
  - **In practice:** the electron direction must be known relative to the molecular axis per event (ion–electron coincidence / molecular-frame imaging) or the sample must be very tightly aligned. Compute the TR-XPS for the actual acceptance by summing single-direction dipole products over the detector's directions.
- **Scalar few-level models** (one real dipole per path) set this factor to 1. They describe molecular-frame detection only: aligned molecules, with the electron detected along a fixed direction.
- **Rule:** before predicting a TR-XPS beat contrast, compute the factor for the actual detection geometry (aligned or random, angle-resolved or total yield). Use the full Dyson + Coulomb-wave dipoles; the two-point formulas are the order-of-magnitude check [validated 18 Nov 2026: the full calculation agreed with the two-point formulas within a factor of ~2 in all three geometries].

## References (verified against Crossref, 18 Nov 2026)
- C. M. Oana, A. I. Krylov, "Dyson orbitals for ionization from the ground and electronically excited states within equation-of-motion coupled-cluster formalism: Theory, implementation, and examples," *J. Chem. Phys.* **127**, 234106 (2007). [doi:10.1063/1.2805393](https://doi.org/10.1063/1.2805393)
- C. M. Oana, A. I. Krylov, "Cross sections and photoelectron angular distributions in photodetachment from negative ions using equation-of-motion coupled-cluster Dyson orbitals," *J. Chem. Phys.* **131**, 124114 (2009). [doi:10.1063/1.3231143](https://doi.org/10.1063/1.3231143)
- S. Gozem, A. O. Gunina, T. Ichino, D. L. Osborn, J. F. Stanton, A. I. Krylov, "Photoelectron Wave Function in Photoionization: Plane Wave or Coulomb Wave?," *J. Phys. Chem. Lett.* **6**, 4532–4540 (2015). [doi:10.1021/acs.jpclett.5b01891](https://doi.org/10.1021/acs.jpclett.5b01891)
- H. D. Cohen, U. Fano, "Interference in the Photo-Ionization of Molecules," *Phys. Rev.* **150**, 30–33 (1966). [doi:10.1103/PhysRev.150.30](https://doi.org/10.1103/PhysRev.150.30)
- Z. Mašín et al., UKRmol+ (*Comput. Phys. Commun.* **249**, 107092 (2020)): see [I1] in ../../qc-workflow/references/literature.md.
