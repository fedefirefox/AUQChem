# What recent community perspectives recommend, and how our practice compares

## Sources
- **[E]** M. Barbatti, S. Bonella, B. F. E. Curchod, T. J. Martínez, P. Slavíček, T. J. A. Wolf, G. A. Worth, "Prediction Challenge: Cyclobutanone Photochemistry", *J. Chem. Phys.* **165**, 040401 (2026), doi:10.1063/5.0344957 (editorial of the special topic).
- **[P]** J. Janoš, N. H. List, A. J. Orr-Ewing, J. Suchan, …, G. A. Worth, B. F. E. Curchod, "Perspective on a challenge: Predicting the photochemistry of cyclobutanone", *J. Chem. Phys.* **165**, 020902 (2026), doi:10.1063/5.0338792. Data: doi:10.5281/zenodo.20559411.
- **[B]** A. Prlj, J. T. Taylor, J. Janoš, E. Lognon, D. Hollas, P. Slavíček, F. Agostini, B. F. E. Curchod, "Best practices for nonadiabatic molecular dynamics simulations", arXiv:2508.05263; *Living J. Comp. Mol. Sci.* **7**(1), 4157 (2026). Living document: github.com/ispg-group/best-practices-namd. **Its §6 checklist is the community standard: use it.**

The section numbers below refer to these papers. None of the three covers core-excited-state methods, X-ray broadening/shifts or orientation averaging. For those, see the xray-spectroscopy skill and literature.md.

## 1. Electronic structure
- Benchmark beyond the Franck–Condon region:
  - optimize minima and MECIs;
  - compare methods along LIIC/geodesic paths [P §II B; B §4.1.2];
  - a cheap method "does not guarantee even a qualitatively correct outcome" [B §4.1].
- Correlation matters qualitatively [P §II C–D].
  - Static only (SA-CASSCF): the ring opened too fast.
  - Dynamic only (LR-TDDFT, EOM-CCSD): the molecule was trapped in S₂(3s).
  - Both (XMS-CASPT2): best timescales.
- Basis sets shift barriers by several kJ/mol [P §II B]. About 4 kJ/mol of barrier changes a rate about threefold: "photochemical accuracy" [P §II C].
- Active spaces [B §4.1.3]:
  - start from CIS natural orbitals or Kohn–Sham orbitals;
  - "check your orbitals" after every step;
  - validate along interpolated paths: a discontinuity or hysteresis means an unstable active space, and therefore energy non-conservation in the dynamics; a cusp means a missing state, so change the state averaging;
  - "bigger is not always better";
  - reuse the validated orbitals as the guess for every later calculation.
- Report the active orbitals as figures and molden files at the critical geometries. "(n,m) is not enough" [B §4.1.1; P §II B].
- SOC: benchmark state ordering per multiplicity and the SOC operator [B §5]. Spin-adiabatic gradients omit the d(SOC)/dR force term, which affects energy conservation [B §5; P §II C].
- Vertical vs band maximum: maxima sit 0.1–0.4 eV below vertical energies, and 0–0 transitions are the true observables. Absorption alone hides dark states [B §4.1.1].

## 2. Dynamics
- **Initial conditions** [B §4.2.1; P §II A]:
  - harmonic Wigner sampling is fine for rigid molecules; be careful below 500 cm⁻¹ and with torsions; use the quantum thermostat for floppy systems;
  - include all conformers with Boltzmann weights (a 0.5 % conformer can dominate a yield);
  - validate the sampling with a nuclear-ensemble absorption spectrum;
  - if sampling and dynamics use different levels, test the effect.
- **Excitation** [B §4.2.3]:
  - starting everything in one state is "not justified" for a finite pulse;
  - use PDA/PDAW (the promdens code: pulse parameters + TDM weights), or an f-biased energy window;
  - "No contribution included the temporal profile of the pump rigorously" [P §II A].
- **Testing:** run about 10 test trajectories, then production in small batches [B §4.3.1].
- **Energy conservation:** < 10 % of the nuclear kinetic energy is only a rule of thumb. Analysing every discontinuity is mandatory: orbital rotations, or a state missing from the average [B §4.3.1].
- **Time step:** 5 a.u. (0.12 fs) usually suffices; 10–20 a.u. risks missing crossings [B §7.3.1].
  - NAC threshold about 1–1.5 eV; the distribution of gaps at hops must decay before the threshold [B §7.3.2].
- **Hops:**
  - rescale velocities along the NACV or the gradient difference, not isotropically;
  - detect trivial crossings;
  - after a restart, check that energies and NAC signs are continuous [B §4.3.1].
- **Decoherence:** EDC is the usual default but fails for Tully model 2. Check that the fraction of trajectories in each state matches the average |c|² [B §3.3.2, §4.3.2]. Whether decoherence matters could not be decided in the challenge [P §II C].
- **Same nominal level, different dynamics** through the interface/coupling scheme (NACVs vs overlaps vs TDBA). Report it [P §II C].
- **Failed trajectories:** do not just discard them. Compare discarding vs truncating, report the fraction [B §5; P §II C].
- **Statistics:** tens of trajectories at least for populations. Error bars from the multinomial formula σ = Z√(P(1−P)/N), or bootstrap [B §5].
- **Energy windowing** changed a lifetime (1089 ± 74 vs 822 ± 45 fs) but not the product ratios [P §II C].

## 3. Observables
- **Compute what was measured.** Populations are representation-dependent and "per se not an experimental observable" [B §3.2.1, §4.4].
- **Each observable adds a layer of approximations**: TDMs between excited states for transient absorption, ionization energies for TRPES, and so on [B §4.4].
- **The IAM missed the low-s inelastic electronic feature in UED** [P §II D]. Electronic contributions to observables matter.
- **"A correct timescale for a feature does not mean a correct prediction."** Normalized traces hid large differences in absolute intensity [P §II D].
- **One observable is not enough to discriminate predictions** [P §II D].
- **Treat the instrument the way the experiment does**: one code for all signals, the same IRF (130 fs FWHM there) and the same integration as the experimental analysis [P §II D].

## 4. Reporting and reproducibility
- Report:
  - the decoherence scheme and its parameters;
  - the number of frustrated hops, and whether momentum is reversed;
  - the velocity-rescaling scheme;
  - the exact code versions and inputs [P §II C; B §6].
- Add a **"validity and limitations"** paragraph [P §IV].
- Blind prediction is the real test: post-hoc work risks being adjusted, consciously or not, to the known outcome [E].

## 5. Our practice vs these recommendations (one production project, Nov 2026)
| Recommendation | Our practice | Action |
|---|---|---|
| Model the pump explicitly (PDA/PDAW) | Measured pump spectrum × TDMs → importance weights + coherent superposition launch + photoselection ✔ | Compare with promdens PDAW on the same ensemble |
| ~10 test trajectories before production | 1 smoke-test trajectory with full checks ✔ (partial) | Use **≥ 5–10 test trajectories** for the gate in future projects |
| Benchmark beyond FC (MECIs, LIIC paths) | FC states, UV band, atomic SOC, static K-edge, rigid bond scan | Add **LIIC/scan continuity checks of the active space** along the dissociation coordinate (discontinuity → energy drift) |
| Report orbitals as molden files | not yet | Export molden files of the active orbitals at the FC geometry and at stretched geometries |
| Analyse each energy discontinuity | energy guard + drift attributed to the omitted d(SOC)/dR + NAC terms ✔ | Also classify stops as orbital rotation vs missing state |
| Time step 0.12 fs | 0.2 fs (8.3 a.u.) | Check the gap-at-hop distribution; test 0.1 fs on a few trajectories |
| Failed trajectories: discard vs truncate | truncated at T_use (per-time averaging), N(t) shown ✔ | Report the fixed-set (discard) vs per-time (truncate) difference |
| Decoherence check | EDC 0.1 Ha | Compare the active-state fractions with the mean |c|² per group |
| Report frustrated hops, rescaling | not yet tabulated | Add to the methods table |
| Absolute, not only normalized, signals | scale factor fitted once (stated) ✔; some panels normalized | Always show absolute ΔA next to normalized traces |
| More than one observable | several K-edge windows, densities/ELF interpretation | Add TRPES or UED from the same trajectories (extensions.md) |
| Validity-and-limitations paragraph | physics.md caveats ✔ | Keep it in every report |
